use autogenesis::fake;
use axum::serve::ListenerExt;
use std::sync::Arc;

/// fake-provider PORT [first word ms] [words] [ms between words]
#[tokio::main]
async fn main() {
    let n = |i, d| std::env::args().nth(i).and_then(|s| s.parse().ok()).unwrap_or(d);
    let f = Arc::new(fake::Fake::default());
    *f.mood.lock().unwrap() = fake::Mood { ttft_ms: n(2, 20), tokens: n(3, 20) as u32, gap_ms: n(4, 0), ..Default::default() };
    let l = tokio::net::TcpListener::bind(("127.0.0.1", n(1, 9001) as u16)).await.expect("port is free").tap_io(|io| drop(io.set_nodelay(true)));
    axum::serve(l, fake::router(f)).await.expect("server runs");
}
