//! A day at the gateway in virtual time. Uses the real routing code against made-up providers whose
//! outages, slow replies and rate limits are written in the scenario. Same seed, same result.

use ag_core::{Backup, Engine, Mode, Ms, Outcome, Plan, Policy, Price, Request, Target, MAX_TRIES};
mod live;
pub use live::{Done, Live, Router};

use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashMap};

pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Self {
        Self(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1)
    }
    pub fn unit(&mut self) -> f64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        (self.0.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 11) as f64 / (1u64 << 53) as f64
    }
    fn normal(&mut self) -> f64 {
        (-2.0 * self.unit().max(1e-12).ln()).sqrt() * (std::f64::consts::TAU * self.unit()).cos()
    }
}

#[derive(Clone, Copy, PartialEq)]
pub enum Fault {
    /// Answers at once with a 503.
    Errors,
    /// Accepts the request and says nothing.
    Hangs,
    /// Every reply takes this many times longer.
    Slow(f64),
}

#[derive(Clone)]
pub struct Provider {
    pub target: Target,
    pub ttft: f64,
    /// Share of replies that take eight times longer for no visible reason.
    pub tail: f64,
    pub per_second: f64,
    pub faults: Vec<(Ms, Ms, Fault)>,
}

#[derive(Clone)]
pub struct Scenario {
    pub providers: Vec<Provider>,
    pub sessions: u64,
    pub length: Ms,
    /// Average pause between two turns of one conversation.
    pub think: f64,
}

fn provider(id: &str, input: f64, ttft: f64, tail: f64, per_second: f64, faults: Vec<(Ms, Ms, Fault)>) -> Provider {
    Provider { target: Target { id: id.into(), price: Price { input, cached: input * 0.1, output: input * 4.0 }, ttft_guess: 400.0, max_in_flight: 10_000 }, ttft, tail, per_second, faults }
}

impl Scenario {
    /// Ten minutes in which the cheapest provider fails, the second hangs, and one slows down.
    pub fn hard_day() -> Self {
        const M: Ms = 60_000;
        Self {
            providers: vec![
                provider("cheap", 0.60, 420.0, 0.04, 60.0, vec![(2 * M, 4 * M, Fault::Errors)]),
                provider("middle", 0.75, 350.0, 0.02, 80.0, vec![(5 * M, 6 * M, Fault::Hangs)]),
                provider("steady", 1.10, 260.0, 0.01, 200.0, vec![(7 * M, 8 * M, Fault::Slow(4.0))]),
            ],
            sessions: 400,
            length: 10 * M,
            think: 12_000.0,
        }
    }

    /// Every provider returns errors for a minute: the case where retries make things worse.
    pub fn total_outage() -> Self {
        let mut s = Self::calm_day();
        for p in &mut s.providers {
            p.faults = vec![(120_000, 180_000, Fault::Errors)];
        }
        s
    }

    /// Prices, speeds, faults and traffic drawn at random, so the design is not judged only on a day
    /// that its author made up.
    pub fn random_day(seed: u64) -> Self {
        let mut r = Rng::new(seed ^ 0xD1CE);
        let mut between = |a: f64, b: f64| a + (b - a) * r.unit();
        let n = between(2.0, 5.99) as usize;
        let base = between(0.15, 3.0);
        let providers = (0..n)
            .map(|i| {
                let faults = (0..between(0.0, 2.99) as usize)
                    .map(|_| {
                        let from = between(0.0, 540_000.0) as Ms;
                        let kind = match between(0.0, 3.0) as u32 {
                            0 => Fault::Errors,
                            1 => Fault::Hangs,
                            _ => Fault::Slow(between(2.0, 8.0)),
                        };
                        (from, from + between(10_000.0, 120_000.0) as Ms, kind)
                    })
                    .collect();
                provider(&format!("p{i}"), base * between(1.0, 2.0), between(150.0, 900.0), between(0.0, 0.06), between(15.0, 200.0), faults)
            })
            .collect();
        Self { providers, sessions: between(50.0, 600.0) as u64, length: 600_000, think: between(5_000.0, 30_000.0) }
    }

    pub fn calm_day() -> Self {
        let mut s = Self::hard_day();
        for p in &mut s.providers {
            p.faults.clear();
        }
        s
    }
}

#[derive(Clone, Debug, Default)]
pub struct Report {
    pub asked: u64,
    pub answered: u64,
    pub sent: u64,
    /// Millionths of a dollar.
    pub cost: f64,
    pub waits: Vec<f64>,
}

impl Report {
    pub fn success(&self) -> f64 {
        100.0 * self.answered as f64 / self.asked as f64
    }
    pub fn wait(&self, q: f64) -> f64 {
        self.waits.get(((self.waits.len() as f64 * q) as usize).min(self.waits.len().saturating_sub(1))).copied().unwrap_or(0.0)
    }
    /// Dollars per thousand answers.
    pub fn dollars(&self) -> f64 {
        self.cost / 1000.0 / self.answered.max(1) as f64
    }
    pub fn extra(&self) -> f64 {
        100.0 * (self.sent as f64 / self.asked as f64 - 1.0)
    }
}

const TIMEOUT: Ms = 10_000;
const GIVE_UP: Ms = 30_000;

#[derive(PartialEq, Eq, PartialOrd, Ord)]
enum Event {
    Turn { session: u64, turn: u32 },
    Reply { call: usize, try_no: usize, ok: bool, limited: bool },
    Check { call: usize },
}

struct Call {
    req: Request,
    start: Ms,
    plan: Plan,
    next: usize,
    /// (provider, sent at, still waiting)
    tries: Vec<(usize, Ms, bool)>,
    turn: u32,
    over: bool,
    cost: f64,
    end: Ms,
    answered: bool,
    winner: Option<usize>,
}

struct World {
    engine: Engine,
    sc: Scenario,
    rng: Rng,
    queue: BinaryHeap<Reverse<(Ms, u64, Event)>>,
    tick: u64,
    calls: Vec<Call>,
    /// What each provider really has cached, which the engine can only guess.
    cached: HashMap<(usize, u64), (u32, Ms)>,
    load: Vec<(Ms, f64)>,
    out: Report,
    /// Conversations above this number stop at their next turn.
    active: u64,
}

impl World {
    fn new(sc: &Scenario, policy: Policy, seed: u64) -> Self {
        let targets: Vec<_> = sc.providers.iter().map(|p| p.target.clone()).collect();
        let mut w = Self { load: vec![(0, 0.0); targets.len()], engine: Engine::new(targets, policy), sc: sc.clone(), rng: Rng::new(seed), queue: BinaryHeap::new(), tick: 0, calls: vec![], cached: HashMap::new(), out: Report::default(), active: sc.sessions };
        for session in 1..=sc.sessions {
            let t = (w.rng.unit() * sc.think) as Ms;
            w.at(t, Event::Turn { session, turn: 0 });
        }
        w
    }

    fn at(&mut self, t: Ms, e: Event) {
        self.tick += 1;
        self.queue.push(Reverse((t, self.tick, e)));
    }

    fn pay(&mut self, call: usize, i: usize, r: &Request, now: Ms, output: u32) {
        let warm = self.cached.get(&(i, r.session)).filter(|(_, t)| now < t + 300_000).map_or(0, |w| w.0);
        let cost = self.engine.cost(i, r.prompt_tokens, warm, output);
        self.out.cost += cost;
        self.calls[call].cost += cost;
        self.cached.insert((i, r.session), (r.prompt_tokens, now));
    }

    fn send(&mut self, now: Ms, call: usize) -> bool {
        let c = &mut self.calls[call];
        if c.next >= c.plan.order.len() || c.tries.len() >= MAX_TRIES || now >= c.start + GIVE_UP {
            return false;
        }
        let i = c.plan.order[c.next].target;
        c.next += 1;
        let try_no = c.tries.len();
        c.tries.push((i, now, true));
        self.engine.sent(now, i);
        self.out.sent += 1;
        let p = &self.sc.providers[i];
        let fault = p.faults.iter().find(|(a, b, _)| (*a..*b).contains(&now)).map(|f| f.2);
        let second = &mut self.load[i];
        if second.0 != now / 1000 {
            *second = (now / 1000, 0.0);
        }
        second.1 += 1.0;
        let limited = second.1 > p.per_second;
        let mut wait = p.ttft * (0.35 * self.rng.normal()).exp();
        if self.rng.unit() < p.tail {
            wait *= 8.0;
        }
        let (after, ok) = match fault {
            _ if limited => (40.0, false),
            Some(Fault::Errors) => (60.0, false),
            Some(Fault::Hangs) => (f64::MAX, false),
            Some(Fault::Slow(x)) => (wait * x, true),
            None => (wait, true),
        };
        let (after, ok) = if after >= TIMEOUT as f64 { (TIMEOUT, false) } else { (after as Ms, ok) };
        self.at(now + after.max(1), Event::Reply { call, try_no, ok, limited });
        true
    }

    fn finish(&mut self, now: Ms, call: usize, answered: bool) {
        let c = &mut self.calls[call];
        c.over = true;
        (c.end, c.answered) = (now, answered);
        let (start, session, turn) = (c.start, c.req.session, c.turn);
        if answered {
            self.out.answered += 1;
            self.out.waits.push((now - start) as f64);
        }
        let pause = -self.rng.unit().max(1e-9).ln() * self.sc.think;
        self.at(now + 2_000 + pause as Ms, Event::Turn { session, turn: if answered { turn + 1 } else { turn } });
    }
}

impl World {
    fn next_at(&self) -> Option<Ms> {
        self.queue.peek().map(|e| e.0.0)
    }

    fn step(&mut self) {
        let Some(Reverse((now, _, e))) = self.queue.pop() else { return };
        match e {
            Event::Turn { session, .. } if now >= self.sc.length || session > self.active => {}
            Event::Turn { session, turn } => {
                // Like a coding agent: the whole conversation is sent again and grows every turn.
                let req = Request { session, prompt_tokens: 6_000 + 1_200 * (turn % 25), expected_output: 250 };
                self.out.asked += 1;
                let World { engine, rng, .. } = self;
                let plan = engine.plan(now, &req, || rng.unit());
                let check = plan.check_after;
                self.calls.push(Call { req, start: now, plan, next: 0, tries: vec![], turn, over: false, cost: 0.0, end: 0, answered: false, winner: None });
                let call = self.calls.len() - 1;
                if !self.send(now, call) {
                    self.finish(now, call, false);
                } else if let Some(h) = check {
                    self.at(now + h, Event::Check { call });
                }
            }
            Event::Check { call } => {
                let c = &self.calls[call];
                if c.over || c.tries.len() != 1 || !c.tries[0].2 || c.next >= c.plan.order.len() {
                    return;
                }
                let (req, first, second, waited) = (c.req, c.tries[0].0, c.plan.order[c.next].target, now - c.tries[0].1);
                if self.engine.backup_now(now, &req, first, second, waited) {
                    self.send(now, call);
                } else {
                    self.at(now + 250, Event::Check { call });
                }
            }
            Event::Reply { call, try_no, ok, limited } => {
                let (i, sent, _) = self.calls[call].tries[try_no];
                if !std::mem::take(&mut self.calls[call].tries[try_no].2) {
                    return;
                }
                let req = self.calls[call].req;
                if ok {
                    self.calls[call].winner = Some(i);
                    self.engine.done(now, i, &req, Outcome::Ok { ttft: (now - sent) as f64 });
                    self.pay(call, i, &req, now, req.expected_output);
                    // The slower attempt is cancelled, but its prompt was already read and is billed.
                    for k in 0..self.calls[call].tries.len() {
                        if std::mem::take(&mut self.calls[call].tries[k].2) {
                            let loser = self.calls[call].tries[k].0;
                            self.engine.done(now, loser, &req, Outcome::Cancelled);
                            self.pay(call, loser, &req, now, 0);
                        }
                    }
                    self.finish(now, call, true);
                } else {
                    self.engine.done(now, i, &req, Outcome::Failed { retry_after: limited.then_some(1000) });
                    let waiting = self.calls[call].tries.iter().any(|t| t.2);
                    if !waiting && !(self.engine.retry_now(now) && self.send(now, call)) {
                        self.finish(now, call, false);
                    }
                }
            }
        }
    }
}

pub fn run(sc: &Scenario, policy: Policy, seed: u64) -> Report {
    let mut w = World::new(sc, policy, seed);
    while w.next_at().is_some() {
        w.step();
    }
    w.out.waits.sort_by(f64::total_cmp);
    w.out
}

/// Every step adds one idea to the step before it.
pub fn steps() -> Vec<(&'static str, Policy)> {
    let mut p = Policy::NAIVE;
    let mut v = vec![("1 cheapest first, retry the next", p)];
    p.breaker = true;
    v.push(("2 + circuit breakers", p));
    p.mode = Mode::Expected;
    v.push(("3 + count waiting and risk", p));
    p.cache_aware = true;
    v.push(("4 + count the prompt cache", p));
    p.look_ahead = true;
    v.push(("5 + spread the cost of moving", p));
    p.notice_silence = true;
    v.push(("6 + treat silence as failure", p));
    p.backup = Backup::AtP95;
    v.push(("7 + backup request, always", p));
    p.backup = Backup::WhenWorth;
    v.push(("8 + backup only when worth it", p));
    p.retry_budget = true;
    v.push(("9 + limit on extra requests", p));
    v
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_same_seed_gives_the_same_day() {
        let s = Scenario::hard_day();
        let (a, b) = (run(&s, Policy::FULL, 3), run(&s, Policy::FULL, 3));
        assert_eq!((a.asked, a.answered, a.sent, a.waits), (b.asked, b.answered, b.sent, b.waits));
    }

    #[test]
    fn nobody_waits_when_nothing_is_wrong() {
        assert!(run(&Scenario::calm_day(), Policy::FULL, 1).success() > 99.9);
    }
}
