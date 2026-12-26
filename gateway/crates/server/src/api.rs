use crate::body::{self, Usage};
use crate::config::{Config, Model, Preset};
use crate::race::{self, Lost, Try};
use ag_core::{Bucket, Engine, Ledger, Plan, Policy, Request, Target};
use axum::body::Body;
use axum::extract::{DefaultBodyLimit, Path, State};
use axum::http::{header, HeaderMap, HeaderName, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use bytes::Bytes;
use futures_util::Stream;
use serde_json::json;
use std::collections::{HashMap, VecDeque};
use std::pin::Pin;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::task::{Context, Poll};
use std::time::Instant;

const REMEMBERED: usize = 1_000;
const TAIL: usize = 4_096;

/// One model name with its providers and its own routing brain.
pub struct Lane {
    pub model: Model,
    engine: Mutex<Engine>,
    pub urls: Vec<reqwest::Url>,
    pub keys: Vec<Option<String>>,
    pub key_headers: Vec<HeaderName>,
}

impl Lane {
    /// Held for well under a microsecond, and never across a network call.
    pub fn engine(&self) -> MutexGuard<'_, Engine> {
        self.engine.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

struct Client {
    name: String,
    key: String,
    tokens: Option<Mutex<Bucket>>,
}

#[derive(Clone)]
struct Decision {
    id: u64,
    lane: Arc<Lane>,
    plan: Plan,
    tries: Vec<Try>,
    ttft: Option<u64>,
    usage: Option<Usage>,
    micro_usd: f64,
    ended: &'static str,
}

#[derive(Default)]
struct Counts {
    asked: AtomicU64,
    answered: AtomicU64,
    failed: AtomicU64,
    turned_away: AtomicU64,
    retries: AtomicU64,
    backups: AtomicU64,
    broken_off: AtomicU64,
}

pub struct App {
    pub config: Config,
    pub http: reqwest::Client,
    lanes: HashMap<String, Arc<Lane>>,
    clients: Vec<Client>,
    ledger: Mutex<Ledger>,
    decisions: Mutex<VecDeque<Decision>>,
    counts: Counts,
    next_id: AtomicU64,
    born: Instant,
}

fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
    m.lock().unwrap_or_else(PoisonError::into_inner)
}

impl App {
    pub fn new(config: Config) -> Result<Arc<Self>, String> {
        let policy = if config.policy == Preset::Naive { Policy::NAIVE } else { Policy::FULL };
        let mut lanes = HashMap::new();
        for m in &config.models {
            let targets = m.targets.iter().map(|t| Target { id: t.provider.clone(), price: t.price(), ttft_guess: 500.0, max_in_flight: t.max_in_flight }).collect();
            let mut lane = Lane { model: m.clone(), engine: Mutex::new(Engine::new(targets, policy)), urls: vec![], keys: vec![], key_headers: vec![] };
            for t in &m.targets {
                lane.urls.push(format!("{}/chat/completions", t.base_url.trim_end_matches('/')).parse().map_err(|e| format!("{}: {e}", t.base_url))?);
                lane.keys.push(t.key_env.as_ref().and_then(|k| std::env::var(k).ok()));
                lane.key_headers.push(format!("x-key-{}", t.provider.to_lowercase()).parse().map_err(|_| format!("`{}` cannot be a provider name", t.provider))?);
            }
            lanes.insert(m.name.clone(), Arc::new(lane));
        }
        let mut ledger = Ledger::default();
        let mut clients = vec![];
        for c in &config.clients {
            ledger.set_limit(&c.name, c.budget_usd * 1e6);
            let key = std::env::var(&c.key_env).ok().filter(|k| k.len() >= 16).ok_or(format!("{} must hold a key of at least 16 characters", c.key_env))?;
            clients.push(Client { name: c.name.clone(), key, tokens: c.tokens_per_minute.map(|t| Mutex::new(Bucket::per_minute(t))) });
        }
        let local = config.listen.parse::<std::net::SocketAddr>().is_ok_and(|a| a.ip().is_loopback());
        if clients.is_empty() && !local {
            return Err("Add at least one [[client]] before listening on a public address, or anyone could spend your money.".into());
        }
        let http = reqwest::Client::builder().tcp_nodelay(true).pool_max_idle_per_host(1024).redirect(reqwest::redirect::Policy::none()).connect_timeout(std::time::Duration::from_secs(3)).build().map_err(|e| e.to_string())?;
        Ok(Arc::new(Self { config, http, lanes, clients, ledger: Mutex::new(ledger), decisions: Mutex::default(), counts: Counts::default(), next_id: AtomicU64::new(1), born: Instant::now() }))
    }

    pub fn now(&self) -> u64 {
        self.born.elapsed().as_millis() as u64
    }

    fn who(&self, h: &HeaderMap) -> Result<Option<&Client>, Response> {
        if self.clients.is_empty() {
            return Ok(None);
        }
        let given = h.get(header::AUTHORIZATION).and_then(|v| v.to_str().ok()?.strip_prefix("Bearer ")).unwrap_or_default();
        self.clients.iter().find(|c| same(&c.key, given)).map(Some).ok_or_else(|| problem(StatusCode::UNAUTHORIZED, "invalid_api_key", "This gateway key is not known."))
    }

    fn remember(&self, d: Decision) {
        let mut all = lock(&self.decisions);
        if all.len() >= REMEMBERED {
            all.pop_front();
        }
        all.push_back(d);
    }
}

/// Takes the same time however much of the key is right.
fn same(a: &str, b: &str) -> bool {
    a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0, |x, (p, q)| x | (p ^ q)) == 0
}

fn problem(status: StatusCode, kind: &str, message: &str) -> Response {
    (status, Json(json!({ "error": { "type": kind, "message": message } }))).into_response()
}

pub fn router(app: Arc<App>) -> Router {
    Router::new()
        .route("/v1/chat/completions", post(chat))
        .route("/v1/models", get(models))
        .route("/v1/decisions/{id}", get(decision))
        .route("/health", get(|| async { "ok" }))
        .route("/metrics", get(metrics))
        .layer(DefaultBodyLimit::max(32 * 1024 * 1024))
        .with_state(app)
}

async fn chat(State(app): State<Arc<App>>, headers: HeaderMap, sent: Bytes) -> Response {
    app.counts.asked.fetch_add(1, Relaxed);
    let client = match app.who(&headers) {
        Ok(c) => c,
        Err(r) => return r,
    };
    let asked = match body::read(&sent) {
        Ok(a) => a,
        Err(e) => return problem(StatusCode::BAD_REQUEST, "invalid_request_error", &e),
    };
    let Some(lane) = app.lanes.get(&asked.model).cloned() else {
        return problem(StatusCode::NOT_FOUND, "model_not_found", &format!("No model called `{}` here. See /v1/models.", asked.model));
    };
    let req = Request { session: asked.session, prompt_tokens: asked.prompt_tokens, expected_output: asked.max_output.unwrap_or(500).min(500) };
    let id = app.next_id.fetch_add(1, Relaxed);

    if let Some(c) = client {
        if let Some(b) = &c.tokens
            && !lock(b).take(app.now(), f64::from(asked.prompt_tokens))
        {
            app.counts.turned_away.fetch_add(1, Relaxed);
            let mut r = problem(StatusCode::TOO_MANY_REQUESTS, "rate_limit_exceeded", "This key has used its tokens for the minute.");
            r.headers_mut().insert("retry-after", 5.into());
            return r;
        }
        // Hold the worst case: the dearest provider, nothing cached, the longest answer allowed.
        let most = {
            let e = lane.engine();
            (0..e.targets.len()).map(|i| e.cost(i, asked.prompt_tokens, 0, asked.max_output.unwrap_or(4_096))).fold(0.0, f64::max)
        };
        if let Err(d) = lock(&app.ledger).hold(app.now(), id, &c.name, most) {
            app.counts.turned_away.fetch_add(1, Relaxed);
            return problem(StatusCode::PAYMENT_REQUIRED, "budget_exceeded", &format!("This request could cost ${:.4} and the budget has ${:.4} left.", most / 1e6, d.left.max(0.0) / 1e6));
        }
    }

    let plan = {
        let mut seed = id.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ app.born.elapsed().subsec_nanos() as u64;
        lane.engine().plan(app.now(), &req, || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        })
    };
    // From here on, dropping `bill` settles the hold, even if the caller hangs up.
    let mut bill = Bill { app: app.clone(), d: Some(Decision { id, lane: lane.clone(), plan, tries: vec![], ttft: None, usage: None, micro_usd: 0.0, ended: "caller left" }), target: 0, asked: asked.prompt_tokens, tail: vec![], bytes: 0 };
    let Some(d) = bill.d.as_mut() else { return StatusCode::INTERNAL_SERVER_ERROR.into_response() };
    let plan = d.plan.clone();
    let result = race::run(&app, &lane, &plan, req, &asked, &sent, &headers, &mut d.tries).await;
    app.counts.backups.fetch_add(d.tries.iter().filter(|t| t.backup).count() as u64, Relaxed);
    app.counts.retries.fetch_add(d.tries.iter().skip(1).filter(|t| !t.backup).count() as u64, Relaxed);

    let mut r = match result {
        Err(Lost::Refused { status, body }) => {
            d.ended = "refused";
            (status, [(header::CONTENT_TYPE, "application/json")], body).into_response()
        }
        Err(Lost::Everyone) => {
            d.ended = "nobody answered";
            app.counts.failed.fetch_add(1, Relaxed);
            let mut r = problem(StatusCode::SERVICE_UNAVAILABLE, "no_provider_available", "No provider could answer. See /v1/decisions for what was tried.");
            r.headers_mut().insert("retry-after", 2.into());
            r
        }
        Ok(won) => {
            app.counts.answered.fetch_add(1, Relaxed);
            d.ttft = Some(won.ttft);
            let provider = lane.model.targets[won.target].provider.clone();
            bill.target = won.target;
            bill.saw(&won.first);
            let mut r = if let Some(rest) = won.rest {
                let first = if app.config.reparse { body::chunk_slow(&won.first) } else { won.first };
                let relay = Relay { first: Some(first), rest: Box::pin(rest.bytes_stream()), bill: Some(bill), slow: app.config.reparse };
                ([(header::CONTENT_TYPE, "text/event-stream"), (header::CACHE_CONTROL, "no-cache")], Body::from_stream(relay)).into_response()
            } else {
                bill.end("finished");
                ([(header::CONTENT_TYPE, "application/json")], won.first).into_response()
            };
            if let Ok(v) = provider.parse() {
                r.headers_mut().insert("x-autogenesis-provider", v);
            }
            r
        }
    };
    r.headers_mut().insert("x-autogenesis-decision", id.into());
    r
}

/// Settles the money and files the decision exactly once, when it is ended or dropped.
struct Bill {
    app: Arc<App>,
    d: Option<Decision>,
    target: usize,
    asked: u32,
    tail: Vec<u8>,
    bytes: usize,
}

impl Bill {
    fn saw(&mut self, chunk: &[u8]) {
        self.bytes += chunk.len();
        if chunk.len() >= TAIL {
            self.tail.clear();
            self.tail.extend_from_slice(&chunk[chunk.len() - TAIL..]);
        } else {
            if self.tail.len() + chunk.len() > 2 * TAIL {
                self.tail.drain(..self.tail.len() - TAIL);
            }
            self.tail.extend_from_slice(chunk);
        }
    }

    fn end(&mut self, how: &'static str) {
        if let Some(d) = &mut self.d {
            d.ended = how;
        }
        self.file();
    }

    fn file(&mut self) {
        let Some(mut d) = self.d.take() else { return };
        if d.ttft.is_some() {
            // Without a usage report (the caller left, or never asked for one) estimate from the bytes.
            let real = body::usage(&self.tail);
            let u = real.unwrap_or(Usage { prompt: self.asked, cached: 0, output: (self.bytes / 180) as u32 });
            d.usage = real;
            d.micro_usd = d.lane.engine().cost(self.target, u.prompt, u.cached, u.output);
        }
        lock(&self.app.ledger).settle(d.id, d.micro_usd);
        self.app.remember(d);
    }
}

impl Drop for Bill {
    fn drop(&mut self) {
        self.file();
    }
}

struct Relay {
    first: Option<Bytes>,
    rest: Pin<Box<dyn Stream<Item = reqwest::Result<Bytes>> + Send>>,
    bill: Option<Bill>,
    slow: bool,
}

impl Stream for Relay {
    type Item = Result<Bytes, std::convert::Infallible>;

    fn poll_next(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Self::Item>> {
        if let Some(f) = self.first.take() {
            return Poll::Ready(Some(Ok(f)));
        }
        if self.bill.is_none() {
            return Poll::Ready(None);
        }
        match self.rest.as_mut().poll_next(cx) {
            Poll::Pending => Poll::Pending,
            Poll::Ready(Some(Ok(c))) => {
                if let Some(b) = &mut self.bill {
                    b.saw(&c);
                }
                Poll::Ready(Some(Ok(if self.slow { body::chunk_slow(&c) } else { c })))
            }
            Poll::Ready(None) => {
                if let Some(mut b) = self.bill.take() {
                    b.end("finished");
                }
                Poll::Ready(None)
            }
            // Half an answer has been read. Another model would not continue the same sentence, so say
            // clearly that it broke instead of gluing two answers together.
            Poll::Ready(Some(Err(_))) => {
                if let Some(mut b) = self.bill.take() {
                    b.app.counts.broken_off.fetch_add(1, Relaxed);
                    b.end("broke off half way");
                }
                Poll::Ready(Some(Ok(Bytes::from_static(b"\n\ndata: {\"error\":{\"type\":\"provider_disconnected\",\"message\":\"The provider stopped in the middle of the answer.\"}}\n\n"))))
            }
        }
    }
}

async fn models(State(app): State<Arc<App>>, headers: HeaderMap) -> Response {
    if let Err(r) = app.who(&headers) {
        return r;
    }
    let mut names: Vec<_> = app.lanes.keys().collect();
    names.sort();
    Json(json!({ "object": "list", "data": names.iter().map(|n| json!({ "id": n, "object": "model" })).collect::<Vec<_>>() })).into_response()
}

/// Why did my request go there? The numbers are turned into words only when somebody asks.
async fn decision(State(app): State<Arc<App>>, headers: HeaderMap, Path(id): Path<u64>) -> Response {
    if let Err(r) = app.who(&headers) {
        return r;
    }
    let Some(d) = lock(&app.decisions).iter().find(|d| d.id == id).cloned() else {
        return problem(StatusCode::NOT_FOUND, "not_found", "Only the last 1,000 finished requests are kept.");
    };
    let usd = |micro: f64| micro / 1e6;
    Json(json!({
        "id": d.id, "model": d.lane.model.name, "ended": d.ended, "first_word_ms": d.ttft, "cost_usd": usd(d.micro_usd),
        "cost_is_estimate": d.usage.is_none(),
        "resting_providers": d.plan.resting, "last_resort": d.plan.last_resort,
        "ranking": d.plan.order.iter().map(|s| json!({
            "provider": d.lane.model.targets[s.target].provider, "warm_tokens": s.warm_tokens,
            "money_usd": usd(s.money), "waiting_usd": usd(s.waiting), "risk_usd": usd(s.risk), "total_usd": usd(s.total()),
        })).collect::<Vec<_>>(),
        "tries": d.tries,
    }))
    .into_response()
}

async fn metrics(State(app): State<Arc<App>>, headers: HeaderMap) -> Response {
    if let Err(r) = app.who(&headers) {
        return r;
    }
    let c = &app.counts;
    let mut out = String::new();
    for (name, v) in [("requests", &c.asked), ("answered", &c.answered), ("failed", &c.failed), ("turned_away", &c.turned_away), ("retries", &c.retries), ("backups", &c.backups), ("broken_off", &c.broken_off)] {
        out += &format!("# TYPE autogenesis_{name}_total counter\nautogenesis_{name}_total {}\n", v.load(Relaxed));
    }
    out += "# TYPE autogenesis_in_flight gauge\n";
    for (name, lane) in &app.lanes {
        let e = lane.engine();
        for (i, t) in lane.model.targets.iter().enumerate() {
            out += &format!("autogenesis_in_flight{{model={name:?},provider={:?}}} {}\n", t.provider, e.in_flight(i));
        }
    }
    out.into_response()
}
