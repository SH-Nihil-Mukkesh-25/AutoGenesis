//! The same simulation, but steered while it runs: this is what the website plays with.

use crate::{Event, Fault, Scenario, World};
use ag_core::{Breaker, Mode, Ms, Policy, Score};

#[derive(Clone, Copy, PartialEq)]
pub enum Router {
    Ours,
    CheapestFirst,
    /// The default rule OpenRouter published before October 2026.
    PriceWeighted,
}

pub struct Done {
    pub start: Ms,
    pub end: Ms,
    pub answered: bool,
    /// Providers asked, first and last.
    pub first: usize,
    pub last: usize,
    pub tries: usize,
    /// Millionths of a dollar, including cancelled backups.
    pub cost: f64,
}

pub struct Live {
    w: World,
    open: Vec<usize>,
    seen: usize,
    running: Vec<bool>,
}

impl Live {
    pub fn new(router: Router, conversations: u64, seed: u64) -> Self {
        let mut sc = Scenario::calm_day();
        sc.length = Ms::MAX;
        sc.sessions = conversations;
        let policy = match router {
            Router::Ours => Policy::FULL,
            Router::CheapestFirst => Policy::NAIVE,
            Router::PriceWeighted => Policy { mode: Mode::PriceWeighted, ..Policy::NAIVE },
        };
        Self { w: World::new(&sc, policy, seed), open: vec![], seen: 0, running: vec![true; conversations as usize] }
    }

    /// Runs up to `now` and returns the requests that ended on the way.
    pub fn advance(&mut self, now: Ms) -> Vec<Done> {
        while self.w.next_at().is_some_and(|t| t <= now) {
            if let Some(e) = self.w.queue.peek()
                && let Event::Turn { session, .. } = e.0.2
                && session > self.w.active
            {
                self.running[session as usize - 1] = false;
            }
            self.w.step();
        }
        self.open.extend(self.seen..self.w.calls.len());
        self.seen = self.w.calls.len();
        let calls = &self.w.calls;
        let mut out = vec![];
        self.open.retain(|&i| {
            let c = &calls[i];
            if let (true, Some(first), Some(last)) = (c.over, c.tries.first(), c.tries.last()) {
                out.push(Done { start: c.start, end: c.end, answered: c.answered, first: first.0, last: c.winner.unwrap_or(last.0), tries: c.tries.len(), cost: c.cost });
            }
            !c.over
        });
        out
    }

    /// When each unfinished request was asked.
    pub fn waiting(&self) -> impl Iterator<Item = Ms> {
        self.open.iter().map(|&i| self.w.calls[i].start)
    }

    pub fn set_fault(&mut self, now: Ms, provider: usize, fault: Option<Fault>) {
        let f = &mut self.w.sc.providers[provider].faults;
        f.clear();
        f.extend(fault.map(|x| (now, Ms::MAX, x)));
    }

    pub fn set_conversations(&mut self, now: Ms, n: u64) {
        self.w.active = n;
        self.running.resize(self.running.len().max(n as usize), false);
        for i in 0..n as usize {
            if !std::mem::replace(&mut self.running[i], true) {
                let pause = (self.w.rng.unit() * self.w.sc.think) as Ms;
                self.w.at(now + pause, Event::Turn { session: i as u64 + 1, turn: 0 });
            }
        }
    }

    pub fn resting(&self, provider: usize) -> bool {
        self.w.engine.health(provider).breaker != Breaker::Closed
    }

    /// How the newest request was decided, best first.
    pub fn newest(&self) -> &[Score] {
        self.w.calls.last().map_or(&[], |c| &c.plan.order)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn slowest(router: Router) -> Ms {
        let mut l = Live::new(router, 100, 5);
        l.advance(60_000);
        l.set_fault(60_000, 0, Some(Fault::Hangs));
        // Leave out the first ten seconds: requests that were already on their way.
        l.advance(70_000);
        let mut w: Vec<_> = l.advance(100_000).iter().map(|d| d.end - d.start).collect();
        w.sort_unstable();
        w[w.len() / 2]
    }

    #[test]
    fn a_silent_provider_hurts_the_simple_router_and_not_ours() {
        assert!(slowest(Router::Ours) < 1_000);
        assert!(slowest(Router::CheapestFirst) >= 10_000);
    }

    #[test]
    fn more_conversations_mean_more_requests_and_the_reverse() {
        let mut l = Live::new(Router::Ours, 100, 5);
        l.advance(30_000);
        let calm = l.advance(60_000).len();
        l.set_conversations(60_000, 1_000);
        l.advance(80_000);
        let busy = l.advance(110_000).len();
        l.set_conversations(110_000, 100);
        l.advance(200_000);
        let after = l.advance(230_000).len();
        assert!(busy > calm * 7, "{calm} {busy}");
        assert!(after < calm * 2, "{calm} {after}");
        // And up again, with nobody counted twice.
        l.set_conversations(230_000, 1_000);
        l.advance(250_000);
        assert!(l.advance(280_000).len() < busy * 5 / 4);
    }
}
