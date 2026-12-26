//! What the website calls. Three routers face the same faults: ours, and two to compare with.
//! Numbers go out through one shared buffer, so there is no glue code.
#![allow(unsafe_code)] // only for `no_mangle`; nothing here is an unsafe block

use ag_sim::{Fault, Live, Router};
use std::cell::RefCell;

#[derive(Default)]
struct State {
    routers: Vec<Live>,
    out: Vec<f64>,
}

thread_local! {
    static STATE: RefCell<State> = RefCell::default();
}

fn with<T>(f: impl FnOnce(&mut State) -> T) -> T {
    STATE.with_borrow_mut(f)
}

#[unsafe(no_mangle)]
pub extern "C" fn start(conversations: f64, seed: f64) {
    with(|s| s.routers = [Router::Ours, Router::CheapestFirst, Router::PriceWeighted].map(|r| Live::new(r, conversations as u64, seed as u64)).into());
}

/// 0 fine, 1 slow, 2 silent, 3 errors.
#[unsafe(no_mangle)]
pub extern "C" fn fault(now: f64, provider: usize, kind: u32) {
    let f = match kind {
        1 => Some(Fault::Slow(6.0)),
        2 => Some(Fault::Hangs),
        3 => Some(Fault::Errors),
        _ => None,
    };
    with(|s| s.routers.iter_mut().for_each(|r| r.set_fault(now as u64, provider, f)));
}

#[unsafe(no_mangle)]
pub extern "C" fn traffic(now: f64, conversations: f64) {
    with(|s| s.routers.iter_mut().for_each(|r| r.set_conversations(now as u64, conversations as u64)));
}

/// Seven numbers for every request that ended: start, end, answered, first, last, tries, cost.
/// Returns how many numbers were written.
#[unsafe(no_mangle)]
pub extern "C" fn advance(router: usize, now: f64) -> usize {
    with(|s| {
        s.out.clear();
        for d in s.routers[router].advance(now as u64) {
            s.out.extend([d.start as f64, d.end as f64, f64::from(u8::from(d.answered)), d.first as f64, d.last as f64, d.tries as f64, d.cost]);
        }
        s.out.len()
    })
}

/// When each unfinished request was asked.
#[unsafe(no_mangle)]
pub extern "C" fn waiting(router: usize) -> usize {
    with(|s| {
        s.out.clear();
        s.out.extend(s.routers[router].waiting().map(|t| t as f64));
        s.out.len()
    })
}

/// For each provider: is it resting, its place in the newest decision (0 = not considered), money,
/// waiting, risk.
#[unsafe(no_mangle)]
pub extern "C" fn decision() -> usize {
    with(|s| {
        s.out.clear();
        for i in 0..3 {
            let at = s.routers[0].newest().iter().position(|x| x.target == i);
            let c = at.map(|k| s.routers[0].newest()[k]).unwrap_or_default();
            s.out.extend([f64::from(u8::from(s.routers[0].resting(i))), at.map_or(0.0, |k| k as f64 + 1.0), c.money, c.waiting, c.risk]);
        }
        s.out.len()
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn buffer() -> *const f64 {
    with(|s| s.out.as_ptr())
}
