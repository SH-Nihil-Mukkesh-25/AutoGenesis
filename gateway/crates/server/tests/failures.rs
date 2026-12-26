//! Real servers on real ports. Every test breaks something on purpose.

use autogenesis::fake::{self, Fake, Mood};
use autogenesis::{api, config::Config};
use serde_json::{json, Value};
use std::sync::atomic::Ordering::Relaxed;
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Gateway keys come from environment variables. Cargo always sets this one, so its value is the test key.
const KEY: &str = env!("CARGO_MANIFEST_DIR");

struct Setup {
    url: String,
    http: reqwest::Client,
    fakes: Vec<Arc<Fake>>,
}

async fn listen(r: axum::Router) -> String {
    let l = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let a = l.local_addr().unwrap();
    tokio::spawn(async move { axum::serve(l, r).await.unwrap() });
    format!("http://{a}")
}

async fn setup(moods: &[Mood], extra: &str) -> Setup {
    let (mut fakes, mut targets) = (vec![], String::new());
    for (i, m) in moods.iter().enumerate() {
        let f = Arc::new(Fake::default());
        *f.mood.lock().unwrap() = m.clone();
        let url = listen(fake::router(f.clone())).await;
        fakes.push(f);
        targets += &format!("[[model.target]]\nprovider = \"p{i}\"\nbase_url = \"{url}/v1\"\nmodel = \"real-{i}\"\ninput = {}.0\noutput = 4.0\n", i + 1);
    }
    let c: Config = toml::from_str(&format!("try_timeout_ms = 1500\ndeadline_ms = 4000\n{extra}\n[[model]]\nname = \"fast\"\n{targets}")).unwrap();
    Setup { url: listen(api::router(api::App::new(c).unwrap())).await, http: reqwest::Client::new(), fakes }
}

impl Setup {
    async fn ask(&self) -> reqwest::Response {
        self.http.post(format!("{}/v1/chat/completions", self.url)).bearer_auth(KEY).json(&json!({ "model": "fast", "stream": true, "max_tokens": 100, "messages": [{ "role": "user", "content": "hi" }] })).send().await.unwrap()
    }
    async fn why(&self, id: &str) -> Value {
        for _ in 0..50 {
            let r = self.http.get(format!("{}/v1/decisions/{id}", self.url)).bearer_auth(KEY).send().await.unwrap();
            if r.status() == 200 {
                return r.json().await.unwrap();
            }
            tokio::time::sleep(Duration::from_millis(10)).await;
        }
        panic!("decision {id} was never filed");
    }
}

fn id(r: &reqwest::Response) -> String {
    r.headers()["x-autogenesis-decision"].to_str().unwrap().into()
}

fn ok() -> Mood {
    Mood::default()
}

#[tokio::test]
async fn errors_dead_streams_and_role_only_streams_are_invisible_to_the_caller() {
    for bad in [Mood { status: Some(503), ..ok() }, Mood { status: Some(429), ..ok() }, Mood { status: Some(401), ..ok() }, Mood { cut_after: Some(0), ..ok() }] {
        let s = setup(&[bad.clone(), ok()], "").await;
        let r = s.ask().await;
        assert_eq!((r.status().as_u16(), r.headers()["x-autogenesis-provider"].to_str().unwrap()), (200, "p1"), "{bad:?}");
        let i = id(&r);
        let text = r.text().await.unwrap();
        assert!(text.contains("word20") && text.ends_with("data: [DONE]\n\n") && !text.contains("error"));
        assert_eq!(text.matches("\"role\"").count(), 1, "nothing from the failed provider leaks through");
        let d = s.why(&i).await;
        assert_eq!((d["tries"].as_array().unwrap().len(), d["ended"].as_str()), (2, Some("finished")));
    }
}

#[tokio::test]
async fn a_break_in_the_middle_is_reported_and_never_glued_to_another_answer() {
    let s = setup(&[Mood { cut_after: Some(5), gap_ms: 5, ..ok() }, ok()], "").await;
    let r = s.ask().await;
    let i = id(&r);
    let text = r.text().await.unwrap();
    assert!(text.contains("word5 ") && !text.contains("word6 ") && text.contains("provider_disconnected") && !text.contains("[DONE]"));
    assert_eq!(s.fakes[1].hits.load(Relaxed), 0);
    assert_eq!(s.why(&i).await["ended"], "broke off half way");
}

#[tokio::test]
async fn a_wrong_request_is_not_sent_to_everybody() {
    let s = setup(&[Mood { status: Some(400), ..ok() }, ok()], "").await;
    assert_eq!(s.ask().await.status(), 400);
    assert_eq!(s.fakes[1].hits.load(Relaxed), 0);
}

#[tokio::test]
async fn a_silent_provider_is_rescued_and_then_avoided() {
    let s = setup(&[ok(), ok()], "").await;
    for _ in 0..40 {
        s.ask().await.text().await.unwrap();
    }
    s.fakes[0].mood.lock().unwrap().hang = true;
    let t = Instant::now();
    let all = futures_util::future::join_all((0..20).map(|_| s.ask())).await;
    assert!(all.iter().all(|r| r.status() == 200));
    assert!(t.elapsed() < Duration::from_millis(1_400), "rescued before the 1.5 s timeout: {:?}", t.elapsed());
    // Until a full second of silence each request is rescued one by one. After that it is avoided.
    tokio::time::sleep(Duration::from_millis(1_100)).await;
    let before = s.fakes[0].hits.load(Relaxed);
    for _ in 0..20 {
        assert_eq!(s.ask().await.status(), 200);
    }
    assert!(s.fakes[0].hits.load(Relaxed) - before <= 1);
}

#[tokio::test]
async fn an_outage_does_not_multiply_traffic() {
    let down = Mood { status: Some(500), ..ok() };
    let s = setup(&[down.clone(), down.clone(), down], "").await;
    for _ in 0..300 {
        assert_eq!(s.ask().await.status(), 503);
    }
    let hits: u64 = s.fakes.iter().map(|f| f.hits.load(Relaxed)).sum();
    assert!(hits < 330, "300 requests became {hits}");
}

#[tokio::test]
async fn money_is_held_settled_once_and_the_limit_survives_a_crowd() {
    let env = "[[client]]\nname = \"nm\"\nkey_env = \"CARGO_MANIFEST_DIR\"\nbudget_usd = 0.01\n";
    let s = setup(&[Mood { status: Some(500), ..ok() }, Mood { tokens: 50, ..ok() }], env).await;
    let codes: Vec<_> = futures_util::future::join_all((0..400).map(|_| async {
        let r = s.ask().await;
        let c = r.status().as_u16();
        let i = r.headers().get("x-autogenesis-decision").map(|_| id(&r));
        r.bytes().await.unwrap();
        (c, i)
    }))
    .await;
    let mut spent = 0.0;
    for (c, i) in &codes {
        assert!([200, 402, 503].contains(c), "{c}");
        if let Some(i) = i {
            spent += s.why(i).await["cost_usd"].as_f64().unwrap();
        }
    }
    assert!(codes.iter().any(|c| c.0 == 200) && codes.iter().any(|c| c.0 == 402));
    assert!(spent > 0.0 && spent <= 0.01, "{spent}");
    let r = s.http.post(format!("{}/v1/chat/completions", s.url)).bearer_auth("wrong").json(&json!({"model":"fast"})).send().await.unwrap();
    assert_eq!(r.status(), 401);
}

#[tokio::test]
async fn when_the_caller_leaves_the_provider_is_stopped_and_the_seat_is_freed() {
    let s = setup(&[Mood { tokens: 1000, gap_ms: 20, ..ok() }], "").await;
    let mut r = s.ask().await;
    let i = id(&r);
    r.chunk().await.unwrap();
    drop(r);
    assert_eq!(s.why(&i).await["ended"], "caller left");
    tokio::time::sleep(Duration::from_millis(100)).await;
    assert_eq!(s.fakes[0].finished.load(Relaxed), 0);
    let m = s.http.get(format!("{}/metrics", s.url)).send().await.unwrap().text().await.unwrap();
    assert!(m.contains("provider=\"p0\"} 0"), "{m}");
}

#[tokio::test]
async fn a_public_address_without_keys_is_refused() {
    let c: Config = toml::from_str("listen = \"0.0.0.0:0\"\nmodel = []").unwrap();
    assert!(api::App::new(c).is_err());
}
