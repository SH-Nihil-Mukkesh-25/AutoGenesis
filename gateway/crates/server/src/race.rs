//! Getting the first word out of somebody, and nobody noticing how many tries it took.

use crate::api::{App, Lane};
use crate::body::{self, Asked, Start};
use ag_core::{Outcome, Plan, Request, MAX_TRIES};
use axum::http::{HeaderMap, StatusCode};
use bytes::{Bytes, BytesMut};
use futures_util::{future::BoxFuture, stream::FuturesUnordered, FutureExt, StreamExt};
use std::sync::Arc;
use std::time::Duration;

pub struct Won {
    pub target: usize,
    pub first: Bytes,
    pub rest: Option<reqwest::Response>,
    pub ttft: u64,
}

pub enum Lost {
    /// The provider says the request itself is wrong. Another provider would say the same.
    Refused { status: StatusCode, body: Bytes },
    Everyone,
}

enum Miss {
    Refused(StatusCode, Bytes),
    Failed { retry_after: Option<u64>, why: String },
}

/// Which try, which provider, how long it took, and what came of it.
type Runner = (usize, usize, u64, Result<(Bytes, Option<reqwest::Response>), Miss>);

#[derive(Clone, Debug, serde::Serialize)]
pub struct Try {
    pub provider: String,
    pub sent_at_ms: u64,
    pub backup: bool,
    pub result: String,
}

/// Counts the request out when it is dropped, whatever the reason: an answer, an error, a lost race,
/// or a caller who closed the tab.
struct Seat {
    lane: Arc<Lane>,
    app: Arc<App>,
    target: usize,
    req: Request,
    open: bool,
}

impl Seat {
    fn close(mut self, o: Outcome) {
        self.open = false;
        self.lane.engine().done(self.app.now(), self.target, &self.req, o);
    }
}

impl Drop for Seat {
    fn drop(&mut self) {
        if self.open {
            self.lane.engine().done(self.app.now(), self.target, &self.req, Outcome::Cancelled);
        }
    }
}

#[expect(clippy::too_many_arguments, reason = "one caller, and every part is needed")]
pub async fn run(app: &Arc<App>, lane: &Arc<Lane>, plan: &Plan, req: Request, asked: &Asked, sent: &Bytes, headers: &HeaderMap, tries: &mut Vec<Try>) -> Result<Won, Lost> {
    let start = app.now();
    let mut order = plan.order.iter().map(|s| s.target);
    let mut racing: FuturesUnordered<BoxFuture<'static, Runner>> = FuturesUnordered::new();

    let launch = |target: usize, backup: bool, tries: &mut Vec<Try>| {
        let t = &lane.model.targets[target];
        let at = app.now();
        lane.engine().sent(at, target);
        let seat = Seat { lane: lane.clone(), app: app.clone(), target, req, open: true };
        tries.push(Try { provider: t.provider.clone(), sent_at_ms: at - start, backup, result: "dropped: another try answered first".into() });
        let n = tries.len() - 1;
        let payload = if app.config.reparse { body::rename_slow(sent, &t.model) } else { body::rename(sent, asked, &t.model) };
        let mut call = app.http.post(lane.urls[target].clone()).header("content-type", "application/json").body(payload);
        // The caller's own key wins over ours, and is never stored or logged.
        if let Some(k) = headers.get(&lane.key_headers[target]).and_then(|v| v.to_str().ok()).or(lane.keys[target].as_deref()) {
            call = call.bearer_auth(k);
        }
        let (stream, limit, app) = (asked.stream, Duration::from_millis(app.config.try_timeout_ms), app.clone());
        async move {
            let r = tokio::time::timeout(limit, first_word(call, stream)).await;
            let took = app.now() - at;
            let r = r.unwrap_or_else(|_| Err(Miss::Failed { retry_after: None, why: "no answer in time".into() }));
            match &r {
                Ok(_) => seat.close(Outcome::Ok { ttft: took as f64 }),
                Err(Miss::Refused(..)) => drop(seat),
                Err(Miss::Failed { retry_after, .. }) => seat.close(Outcome::Failed { retry_after: *retry_after }),
            }
            (n, target, took, r)
        }
        .boxed()
    };

    let Some(first) = order.next() else { return Err(Lost::Everyone) };
    let mut second = order.next();
    racing.push(launch(first, false, tries));
    let deadline = tokio::time::sleep(Duration::from_millis(app.config.deadline_ms));
    let check = tokio::time::sleep(Duration::from_millis(plan.check_after.unwrap_or(u64::MAX / 4).min(3_600_000)));
    tokio::pin!(deadline, check);

    loop {
        tokio::select! {
            biased;
            Some((n, target, took, r)) = racing.next() => match r {
                Ok((first, rest)) => {
                    tries[n].result = format!("answered after {took} ms");
                    return Ok(Won { target, first, rest, ttft: app.now() - start });
                }
                Err(Miss::Refused(status, body)) => {
                    tries[n].result = format!("refused the request: {status}");
                    return Err(Lost::Refused { status, body });
                }
                Err(Miss::Failed { why, .. }) => {
                    tries[n].result = format!("failed after {took} ms: {why}");
                    if racing.is_empty() {
                        match second.take() {
                            Some(t) if tries.len() < MAX_TRIES && lane.engine().retry_now(app.now()) => {
                                racing.push(launch(t, false, tries));
                                second = order.next();
                            }
                            _ => return Err(Lost::Everyone),
                        }
                    }
                }
            },
            () = &mut check, if racing.len() == 1 && tries.len() == 1 && second.is_some() => {
                let t = second.unwrap_or(first);
                let now = app.now();
                if lane.engine().backup_now(now, &req, first, t, now - start) {
                    racing.push(launch(t, true, tries));
                    second = order.next();
                } else {
                    check.as_mut().reset(tokio::time::Instant::now() + Duration::from_millis(250));
                }
            }
            () = &mut deadline => {
                for t in tries.iter_mut().filter(|t| t.result.starts_with("dropped")) {
                    t.result = "gave up waiting".into();
                }
                return Err(Lost::Everyone);
            }
        }
    }
}

async fn first_word(call: reqwest::RequestBuilder, stream: bool) -> Result<(Bytes, Option<reqwest::Response>), Miss> {
    let fail = |why: String| Miss::Failed { retry_after: None, why };
    // reqwest errors can contain the address, never the key.
    let mut r = call.send().await.map_err(|e| fail(if e.is_connect() { "could not connect".into() } else { "connection broke".into() }))?;
    let status = r.status();
    if !status.is_success() {
        let retry_after = r.headers().get("retry-after").and_then(|v| v.to_str().ok()?.parse::<f64>().ok()).map(|s| (s * 1000.0) as u64);
        // 401, 403, 404, 408 and 429 are about this provider or this key. Other 4xx are about the request.
        if status.is_client_error() && ![401, 402, 403, 404, 408, 409, 429].contains(&status.as_u16()) {
            return Err(Miss::Refused(status, r.bytes().await.unwrap_or_default()));
        }
        return Err(Miss::Failed { retry_after: retry_after.or((status == 429).then_some(1000)), why: format!("status {}", status.as_u16()) });
    }
    if !stream {
        return Ok((r.bytes().await.map_err(|_| fail("the reply broke off".into()))?, None));
    }
    let mut seen = BytesMut::new();
    loop {
        match r.chunk().await {
            Ok(Some(c)) => {
                if seen.is_empty() && body::started(&c) == Start::Speaking {
                    return Ok((c, Some(r)));
                }
                seen.extend_from_slice(&c);
                match body::started(&seen) {
                    Start::Error => return Err(fail("error inside the stream".into())),
                    Start::NotYet if seen.len() < 64 * 1024 => {}
                    _ => return Ok((seen.freeze(), Some(r))),
                }
            }
            Ok(None) => return Err(fail("the stream ended before any answer".into())),
            Err(_) => return Err(fail("the stream broke before any answer".into())),
        }
    }
}
