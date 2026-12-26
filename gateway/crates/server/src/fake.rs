//! A fake provider that speaks the OpenAI streaming format and can be told to misbehave.

use axum::body::Body;
use axum::extract::State;
use axum::http::{header, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use bytes::Bytes;
use serde::{Deserialize, Serialize};
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, Mutex};
use std::time::Duration;

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Mood {
    pub ttft_ms: u64,
    pub tokens: u32,
    pub gap_ms: u64,
    /// Answer with this status instead.
    pub status: Option<u16>,
    /// Accept the request and say nothing.
    pub hang: bool,
    /// Cut the connection after this many tokens. 0 means after the role, before any word.
    pub cut_after: Option<u32>,
}

impl Default for Mood {
    fn default() -> Self {
        Self { ttft_ms: 20, tokens: 20, gap_ms: 0, status: None, hang: false, cut_after: None }
    }
}

#[derive(Default)]
pub struct Fake {
    pub mood: Mutex<Mood>,
    pub hits: AtomicU64,
    pub finished: AtomicU64,
}

pub fn router(f: Arc<Fake>) -> Router {
    Router::new()
        .route("/v1/chat/completions", post(answer))
        .route("/mood", post(|State(f): State<Arc<Fake>>, Json(m): Json<Mood>| async move { *f.mood.lock().unwrap() = m }))
        .route("/hits", get(|State(f): State<Arc<Fake>>| async move { f.hits.load(Relaxed).to_string() }))
        .layer(axum::extract::DefaultBodyLimit::max(32 << 20))
        .with_state(f)
}

async fn answer(State(f): State<Arc<Fake>>, sent: Bytes) -> Response {
    f.hits.fetch_add(1, Relaxed);
    let m = f.mood.lock().unwrap().clone();
    if m.hang {
        tokio::time::sleep(Duration::from_secs(3600)).await;
    }
    if let Some(s) = m.status {
        return (StatusCode::from_u16(s).unwrap(), "{\"error\":{\"message\":\"told to fail\"}}").into_response();
    }
    let prompt = sent.len() / 4;
    let usage = format!("\"usage\":{{\"prompt_tokens\":{prompt},\"completion_tokens\":{},\"total_tokens\":{}}}", m.tokens, prompt + m.tokens as usize);
    if !sent.windows(13).any(|w| w == b"\"stream\":true") && !sent.windows(14).any(|w| w == b"\"stream\": true") {
        tokio::time::sleep(Duration::from_millis(m.ttft_ms)).await;
        f.finished.fetch_add(1, Relaxed);
        let body = format!("{{\"id\":\"f\",\"object\":\"chat.completion\",\"created\":1,\"model\":\"fake\",\"choices\":[{{\"index\":0,\"message\":{{\"role\":\"assistant\",\"content\":\"hello\"}},\"finish_reason\":\"stop\"}}],{usage}}}");
        return ([(header::CONTENT_TYPE, "application/json")], body).into_response();
    }
    let line = |delta: &str, end: &str| format!("data: {{\"id\":\"f\",\"object\":\"chat.completion.chunk\",\"created\":1,\"model\":\"fake\",\"choices\":[{{\"index\":0,\"delta\":{delta},\"finish_reason\":{end}}}]}}\n\n");
    let stream = futures_util::stream::unfold((0u32, f), move |(i, f)| {
        let (m, usage) = (m.clone(), usage.clone());
        async move {
            if m.cut_after.is_some_and(|c| i == c + 1) {
                // Let the last word leave before the line is cut.
                tokio::time::sleep(Duration::from_millis(30)).await;
                return Some((Err(std::io::Error::other("cut")), (u32::MAX, f)));
            }
            let text = match i {
                0 => line("{\"role\":\"assistant\",\"content\":\"\"}", "null"),
                n if n <= m.tokens => {
                    let wait = if n == 1 { m.ttft_ms } else { m.gap_ms };
                    if wait > 0 {
                        tokio::time::sleep(Duration::from_millis(wait)).await;
                    }
                    line(&format!("{{\"content\":\"word{n} \"}}"), "null")
                }
                n if n == m.tokens + 1 => {
                    f.finished.fetch_add(1, Relaxed);
                    format!("{}data: {{\"id\":\"f\",\"object\":\"chat.completion.chunk\",\"created\":1,\"model\":\"fake\",\"choices\":[],{usage}}}\n\ndata: [DONE]\n\n", line("{}", "\"stop\""))
                }
                _ => return None,
            };
            Some((Ok(Bytes::from(text)), (i + 1, f)))
        }
    });
    ([(header::CONTENT_TYPE, "text/event-stream")], Body::from_stream(stream)).into_response()
}
