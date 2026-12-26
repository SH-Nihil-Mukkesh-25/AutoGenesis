//! Reading as little of the request and the reply as possible.

use bytes::{Bytes, BytesMut};
use serde::Deserialize;
use serde_json::value::RawValue;
use std::hash::{DefaultHasher, Hash, Hasher};

/// The few fields routing needs. Everything else is skipped, not copied.
#[derive(Deserialize)]
struct Peek<'a> {
    #[serde(borrow)]
    model: &'a RawValue,
    #[serde(default)]
    stream: bool,
    max_tokens: Option<u32>,
    max_completion_tokens: Option<u32>,
    #[serde(borrow)]
    prompt_cache_key: Option<&'a RawValue>,
    #[serde(borrow)]
    session_id: Option<&'a RawValue>,
}

pub struct Asked {
    pub model: String,
    pub stream: bool,
    pub max_output: Option<u32>,
    pub session: u64,
    /// About four bytes to a token. Good enough to choose a route; the real count comes back later.
    pub prompt_tokens: u32,
    at: (usize, usize),
}

pub fn read(body: &[u8]) -> Result<Asked, String> {
    let p: Peek = serde_json::from_slice(body).map_err(|e| format!("The request is not valid: {e}"))?;
    let model: String = serde_json::from_str(p.model.get()).map_err(|_| "`model` must be text")?;
    // The raw value borrows from the body, so its address tells us where to write the new name.
    let from = p.model.get().as_ptr() as usize - body.as_ptr() as usize;
    let session = p.session_id.or(p.prompt_cache_key).map_or(0, |k| {
        let mut h = DefaultHasher::new();
        k.get().hash(&mut h);
        h.finish() | 1
    });
    Ok(Asked { model, stream: p.stream, max_output: p.max_completion_tokens.or(p.max_tokens), session, prompt_tokens: (body.len() / 4).max(1) as u32, at: (from, from + p.model.get().len()) })
}

/// The same request with another model name. One copy, no JSON tree.
pub fn rename(body: &Bytes, a: &Asked, model: &str) -> Bytes {
    let name = serde_json::to_string(model).unwrap_or_default();
    let mut out = BytesMut::with_capacity(body.len() + name.len());
    out.extend_from_slice(&body[..a.at.0]);
    out.extend_from_slice(name.as_bytes());
    out.extend_from_slice(&body[a.at.1..]);
    out.freeze()
}

/// How the first version did it: build the whole tree and write it out again.
pub fn rename_slow(body: &Bytes, model: &str) -> Bytes {
    let mut v: serde_json::Value = serde_json::from_slice(body).unwrap_or_default();
    v["model"] = model.into();
    serde_json::to_vec(&v).unwrap_or_default().into()
}

pub fn chunk_slow(chunk: &Bytes) -> Bytes {
    let mut out = Vec::with_capacity(chunk.len());
    for line in chunk.split_inclusive(|b| *b == b'\n') {
        match line.strip_prefix(b"data: ").and_then(|d| serde_json::from_slice::<serde_json::Value>(d).ok()) {
            Some(v) => {
                out.extend_from_slice(b"data: ");
                out.extend(serde_json::to_vec(&v).unwrap_or_default());
                out.push(b'\n');
            }
            None => out.extend_from_slice(line),
        }
    }
    out.into()
}

fn find(hay: &[u8], needle: &[u8]) -> Option<usize> {
    hay.windows(needle.len()).position(|w| w == needle)
}

#[derive(Debug, PartialEq)]
pub enum Start {
    /// Only headers, comments or a role so far. Failing over is still invisible to the caller.
    NotYet,
    Speaking,
    Error,
}

/// Has the model started to say something?
pub fn started(seen: &[u8]) -> Start {
    if find(seen, b"data: {\"error\"").is_some() {
        return Start::Error;
    }
    let mut from = 0;
    while let Some(i) = find(&seen[from..], b"\"content\":\"") {
        from += i + 11;
        match seen.get(from) {
            Some(b'"') => {}
            Some(_) => return Start::Speaking,
            None => return Start::NotYet,
        }
    }
    let other: [&[u8]; 4] = [b"\"tool_calls\":[", b"\"reasoning", b"\"finish_reason\":\"", b"[DONE]"];
    if other.iter().any(|n| find(seen, n).is_some()) { Start::Speaking } else { Start::NotYet }
}

#[derive(Default, Debug, PartialEq, Clone, Copy)]
pub struct Usage {
    pub prompt: u32,
    pub cached: u32,
    pub output: u32,
}

/// Usage sits at the end of a reply, so the last few kilobytes are enough.
pub fn usage(tail: &[u8]) -> Option<Usage> {
    #[derive(Deserialize)]
    struct U {
        prompt_tokens: u32,
        #[serde(default)]
        completion_tokens: u32,
        prompt_tokens_details: Option<D>,
    }
    #[derive(Deserialize)]
    struct D {
        cached_tokens: Option<u32>,
    }
    let key = b"\"usage\":";
    let i = tail.windows(key.len()).rposition(|w| w == key)? + key.len();
    let u = serde_json::Deserializer::from_slice(&tail[i..]).into_iter::<U>().next()?.ok()?;
    Some(Usage { prompt: u.prompt_tokens, cached: u.prompt_tokens_details.and_then(|d| d.cached_tokens).unwrap_or(0), output: u.completion_tokens })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_model_name_changes() {
        let b = Bytes::from_static(br#"{ "messages":[{"content":"the \"model\": \"x\" said"}], "model" : "fast","temperature":0.10}"#);
        let a = read(&b).unwrap();
        assert_eq!(a.model, "fast");
        assert_eq!(&rename(&b, &a, "vendor/big")[..], br#"{ "messages":[{"content":"the \"model\": \"x\" said"}], "model" : "vendor/big","temperature":0.10}"#);
    }

    #[test]
    fn a_role_is_not_an_answer() {
        assert_eq!(started(br#"data: {"choices":[{"delta":{"role":"assistant","content":""},"finish_reason":null}]}"#), Start::NotYet);
        assert_eq!(started(br#"data: {"choices":[{"delta":{"content":""}}]} data: {"choices":[{"delta":{"content":"Hi"}}]}"#), Start::Speaking);
        assert_eq!(started(br#"data: {"error":{"message":"overloaded"}}"#), Start::Error);
    }

    #[test]
    fn usage_is_found_in_a_cut_off_tail() {
        let t = br#"lta":{}}]} data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":3,"prompt_tokens_details":{"cached_tokens":8}}} data: [DONE]"#;
        assert_eq!(usage(t), Some(Usage { prompt: 10, cached: 8, output: 3 }));
    }
}
