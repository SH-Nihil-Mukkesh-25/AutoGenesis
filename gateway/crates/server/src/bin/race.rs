//! Load test. race URL MODEL REQUESTS_PER_SECOND SECONDS [prompt bytes] [key]
//! Requests leave on a fixed timetable, so a slow server cannot hide its delays by slowing us down.

use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[tokio::main]
async fn main() {
    let a: Vec<_> = std::env::args().collect();
    let (url, model, rps, secs) = (a[1].clone(), a[2].clone(), a[3].parse::<f64>().unwrap(), a[4].parse::<f64>().unwrap());
    let size: usize = a.get(5).and_then(|s| s.parse().ok()).unwrap_or(4_000);
    let key = a.get(6).cloned().unwrap_or("none".into());
    let body: bytes::Bytes = format!("{{\"model\":\"{model}\",\"stream\":true,\"messages\":[{{\"role\":\"user\",\"content\":\"{}\"}}]}}", "word ".repeat(size / 5)).into();
    let http = reqwest::Client::builder().tcp_nodelay(true).pool_max_idle_per_host(2048).build().unwrap();
    let out = Arc::new(Mutex::new((vec![], vec![], 0u32)));
    let start = Instant::now();
    let mut jobs = vec![];
    for i in 0..(rps * secs) as u32 {
        let due = start + Duration::from_secs_f64(f64::from(i) / rps);
        tokio::time::sleep_until(due.into()).await;
        let (http, url, body, out, key) = (http.clone(), url.clone(), body.clone(), out.clone(), key.clone());
        jobs.push(tokio::spawn(async move {
            let r = async {
                let mut r = http.post(url).header("content-type", "application/json").bearer_auth(key).body(body).send().await.ok().filter(|r| r.status() == 200)?;
                let mut first = None;
                let mut last = false;
                while let Ok(Some(c)) = r.chunk().await {
                    if first.is_none() && c.windows(5).any(|w| w == b"word1") {
                        first = Some(due.elapsed());
                    }
                    last |= c.windows(6).any(|w| w == b"[DONE]");
                }
                last.then_some((first?, due.elapsed()))
            }
            .await;
            let mut o = out.lock().unwrap();
            match r {
                Some((f, t)) => {
                    o.0.push(f.as_secs_f64() * 1e3);
                    o.1.push(t.as_secs_f64() * 1e3);
                }
                None => o.2 += 1,
            }
        }));
    }
    for j in jobs {
        let _ = j.await;
    }
    let mut o = out.lock().unwrap();
    let took = start.elapsed().as_secs_f64();
    o.0.sort_by(f64::total_cmp);
    o.1.sort_by(f64::total_cmp);
    let q = |v: &[f64], q: f64| v.get((v.len() as f64 * q) as usize).copied().unwrap_or(f64::NAN);
    println!("asked {rps}/s, answered {:.0}/s, failed {} | first word p50 {:.2} p95 {:.2} p99 {:.2} ms | whole reply p50 {:.2} p99 {:.2} ms", o.0.len() as f64 / took, o.2, q(&o.0, 0.5), q(&o.0, 0.95), q(&o.0, 0.99), q(&o.1, 0.5), q(&o.1, 0.99));
}
