use autogenesis::{api, config::Config};
use axum::serve::ListenerExt;

#[tokio::main]
async fn main() {
    if let Err(e) = serve().await {
        eprintln!("{e}");
        std::process::exit(1);
    }
}

async fn serve() -> Result<(), String> {
    let path = std::env::args().nth(1).unwrap_or("autogenesis.toml".into());
    let text = std::fs::read_to_string(&path).map_err(|e| format!("{path}: {e}"))?;
    let config: Config = toml::from_str(&text).map_err(|e| format!("{path}: {e}"))?;
    let listen = config.listen.clone();
    let app = api::App::new(config)?;
    let l = tokio::net::TcpListener::bind(&listen).await.map_err(|e| format!("{listen}: {e}"))?;
    // Without this, the end of every reply waits about 40 ms: the system holds back small packets.
    let l = l.tap_io(|io| drop(io.set_nodelay(true)));
    println!("AutoGenesis is listening on http://{listen}/v1");
    // Stop taking new requests, finish the ones that are running.
    axum::serve(l, api::router(app)).with_graceful_shutdown(async { drop(tokio::signal::ctrl_c().await) }).await.map_err(|e| e.to_string())
}
