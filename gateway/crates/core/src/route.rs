use crate::{Bucket, Health, Ms};
use std::collections::HashMap;

pub const MAX_TRIES: usize = 4;
/// Providers keep a prompt prefix warm for about five minutes.
const WARM_MS: Ms = 300_000;
const EXTRA_CAP: f64 = 100.0;
const MAX_SESSIONS: usize = 100_000;

/// US dollars per million tokens, which is the same number as millionths of a dollar per token.
#[derive(Clone, Copy, Debug, Default)]
pub struct Price {
    pub input: f64,
    pub cached: f64,
    pub output: f64,
}

#[derive(Clone, Debug)]
pub struct Target {
    pub id: String,
    pub price: Price,
    /// Used until real first-token times arrive.
    pub ttft_guess: f64,
    pub max_in_flight: u32,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Mode {
    /// Lowest list price first.
    Cheapest,
    /// Random, weighted by 1/price squared, recent failures last. This is the default rule OpenRouter
    /// published before October 2026, together with its cache stickiness.
    PriceWeighted,
    /// Lowest expected cost of the whole request: money, waiting and risk in one unit.
    Expected,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Backup {
    Never,
    /// Always at the 95th percentile, whatever it costs.
    AtP95,
    /// Only when the waiting it should save is worth more than the second bill.
    WhenWorth,
}

/// Each part can be switched off, so its effect can be measured on its own.
#[derive(Clone, Copy, Debug)]
pub struct Policy {
    pub mode: Mode,
    pub breaker: bool,
    pub retry_budget: bool,
    pub cache_aware: bool,
    /// Spread the cost of moving a conversation over the turns it probably has left.
    pub look_ahead: bool,
    pub notice_silence: bool,
    pub backup: Backup,
    /// What a second of waiting is worth, in millionths of a dollar. 5,000 is $18 an hour.
    pub second_worth: f64,
}

impl Policy {
    pub const NAIVE: Self = Self { mode: Mode::Cheapest, breaker: false, retry_budget: false, cache_aware: false, look_ahead: false, notice_silence: false, backup: Backup::Never, second_worth: 5_000.0 };
    pub const FULL: Self = Self { mode: Mode::Expected, breaker: true, retry_budget: true, cache_aware: true, look_ahead: true, notice_silence: true, backup: Backup::WhenWorth, ..Self::NAIVE };
}

#[derive(Clone, Copy, Debug)]
pub struct Request {
    /// Hash of the conversation, or 0 if unknown.
    pub session: u64,
    pub prompt_tokens: u32,
    pub expected_output: u32,
}

/// Why a provider got its place. Kept as numbers; turned into text only when somebody asks.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Score {
    pub target: usize,
    pub money: f64,
    pub waiting: f64,
    pub risk: f64,
    pub warm_tokens: u32,
}

impl Score {
    pub fn total(&self) -> f64 {
        self.money + self.waiting + self.risk
    }
}

#[derive(Clone, Debug, Default)]
pub struct Plan {
    /// Best first.
    pub order: Vec<Score>,
    /// Start asking `backup_now` once nothing has arrived for this long.
    pub check_after: Option<Ms>,
    pub resting: u32,
    /// Every provider was resting and this is a single hopeful try.
    pub last_resort: bool,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Outcome {
    /// First token arrived after this many milliseconds.
    Ok { ttft: f64 },
    Failed { retry_after: Option<Ms> },
    /// We dropped it because another attempt won, or the caller left. Not the provider's fault.
    Cancelled,
}

#[derive(Clone, Copy)]
struct Warm {
    target: u32,
    tokens: u32,
    at: Ms,
}

#[derive(Clone, Copy)]
struct Session {
    /// A backup request can leave a conversation warm in two places.
    warm: [Option<Warm>; 2],
    turns: u32,
}

pub struct Engine {
    pub targets: Vec<Target>,
    pub policy: Policy,
    health: Vec<Health>,
    in_flight: Vec<u32>,
    sessions: HashMap<u64, Session>,
    extra: Bucket,
}

impl Engine {
    pub fn new(targets: Vec<Target>, policy: Policy) -> Self {
        Self { health: targets.iter().map(|t| Health::new(t.ttft_guess)).collect(), in_flight: vec![0; targets.len()], targets, policy, sessions: HashMap::new(), extra: Bucket::per_second(EXTRA_CAP, 10.0) }
    }

    pub fn health(&self, i: usize) -> &Health {
        &self.health[i]
    }

    pub fn in_flight(&self, i: usize) -> u32 {
        self.in_flight[i]
    }

    fn warm_tokens(&self, now: Ms, r: &Request, i: usize) -> u32 {
        let Some(s) = self.sessions.get(&r.session) else { return 0 };
        s.warm.iter().flatten().find(|w| w.target as usize == i && now < w.at + WARM_MS).map_or(0, |w| w.tokens.min(r.prompt_tokens))
    }

    pub fn cost(&self, i: usize, prompt: u32, warm: u32, output: u32) -> f64 {
        let p = self.targets[i].price;
        f64::from(prompt - warm.min(prompt)) * p.input + f64::from(warm.min(prompt)) * p.cached + f64::from(output) * p.output
    }

    /// `random` returns a number from 0 to 1.
    pub fn plan(&mut self, now: Ms, r: &Request, mut random: impl FnMut() -> f64) -> Plan {
        // Every request pays a little into the budget that retries and hedges are paid from.
        self.extra.give(0.2);
        let p = self.policy;
        let mut plan = Plan::default();
        // A conversation that has lasted n turns will probably last about n more.
        let turns = self.sessions.get(&r.session).map_or(1, |s| s.turns.clamp(1, 20));
        let warmest = (0..self.targets.len()).map(|i| self.warm_tokens(now, r, i)).max().unwrap_or(0);
        for i in 0..self.targets.len() {
            if p.notice_silence {
                self.health[i].notice_silence(now);
            }
            if self.in_flight[i] >= self.targets[i].max_in_flight || (p.breaker && !self.health[i].usable(now)) {
                plan.resting += 1;
                continue;
            }
            let h = &self.health[i];
            let warm = self.warm_tokens(now, r, i);
            let counted = if p.cache_aware || p.mode == Mode::PriceWeighted { warm } else { 0 };
            plan.order.push(Score {
                target: i,
                money: if p.cache_aware && p.look_ahead {
                    let price = self.targets[i].price;
                    let move_here = f64::from(warmest - counted.min(warmest)) * (price.input - price.cached);
                    self.cost(i, r.prompt_tokens, warmest, r.expected_output) + move_here / f64::from(turns)
                } else {
                    self.cost(i, r.prompt_tokens, counted, r.expected_output)
                },
                waiting: h.ttft(now) / 1000.0 * p.second_worth,
                // A failed try costs about three more seconds.
                risk: h.fail_rate(now) * 3.0 * p.second_worth,
                warm_tokens: counted,
            });
        }
        // Every breaker is open. Refusing would be worse than having no breakers at all, so make one
        // try with the provider that is due back first.
        if plan.order.is_empty() && p.breaker {
            let due = |i: &usize| self.health[*i].due(now);
            if let Some(i) = (0..self.targets.len()).filter(|&i| self.in_flight[i] < self.targets[i].max_in_flight).min_by_key(due) {
                plan.order.push(Score { target: i, money: self.cost(i, r.prompt_tokens, 0, r.expected_output), ..Score::default() });
                plan.last_resort = true;
            }
        }
        match p.mode {
            Mode::Cheapest => plan.order.sort_by(|a, b| a.money.total_cmp(&b.money)),
            Mode::Expected => plan.order.sort_by(|a, b| a.total().total_cmp(&b.total())),
            Mode::PriceWeighted => {
                let mut keyed: Vec<_> = plan
                    .order
                    .iter()
                    .map(|s| {
                        let price = self.targets[s.target].price.input.max(1e-6);
                        let bad = self.health[s.target].last_failure.is_some_and(|t| now < t + 30_000);
                        // Weighted order without replacement: u^(1/weight), largest first.
                        let key = random().max(1e-12).powf(price * price);
                        (bad, s.warm_tokens == 0, -key, *s)
                    })
                    .collect();
                keyed.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1)).then(a.2.total_cmp(&b.2)));
                plan.order = keyed.into_iter().map(|k| k.3).collect();
            }
        }
        plan.order.truncate(MAX_TRIES);
        if p.backup != Backup::Never && plan.order.len() > 1 {
            let h = &self.health[plan.order[0].target];
            plan.check_after = Some(h.times.quantile(0.95).unwrap_or(h.ttft(now) * 3.0) as Ms);
        }
        plan
    }

    /// May we retry after a failure? Extra requests are limited to 20% of traffic plus ten a second,
    /// so an outage cannot turn into a storm of our own making.
    pub fn retry_now(&mut self, now: Ms) -> bool {
        !self.policy.retry_budget || self.extra.take(now, 1.0)
    }

    /// Nothing has arrived from `first` for `waited` ms. Is it time to ask `second` as well?
    pub fn backup_now(&mut self, now: Ms, r: &Request, first: usize, second: usize, waited: Ms) -> bool {
        let p = self.policy;
        if p.notice_silence {
            self.health[first].notice_silence(now);
        }
        let waited = waited as f64;
        // Its breaker opened while we were waiting, so this is a rescue, not a gamble.
        let rescue = p.breaker && self.health[first].breaker != crate::Breaker::Closed;
        let worth = match p.backup {
            Backup::Never => false,
            Backup::AtP95 => true,
            Backup::WhenWorth => {
                let saved = self.health[first].times.left(waited) - self.health[second].ttft(now);
                let bill = self.cost(second, r.prompt_tokens, self.warm_tokens(now, r, second), 0);
                rescue || saved / 1000.0 * p.second_worth > bill
            }
        };
        // Gambles may use only the upper half of the budget. The rest is kept for real failures.
        worth && (!p.retry_budget || ((rescue || self.extra.level() > EXTRA_CAP / 2.0) && self.extra.take(now, 1.0)))
    }

    pub fn sent(&mut self, now: Ms, i: usize) {
        self.in_flight[i] += 1;
        self.health[i].sent(now);
    }

    pub fn done(&mut self, now: Ms, i: usize, r: &Request, o: Outcome) {
        self.in_flight[i] = self.in_flight[i].saturating_sub(1);
        match o {
            Outcome::Ok { ttft } => {
                self.health[i].ok(now, ttft);
                if r.session != 0 {
                    self.remember(now, i as u32, r);
                }
            }
            Outcome::Failed { retry_after } => self.health[i].failed(now, retry_after),
            Outcome::Cancelled => {}
        }
    }

    fn remember(&mut self, now: Ms, target: u32, r: &Request) {
        if self.sessions.len() >= MAX_SESSIONS && !self.sessions.contains_key(&r.session) {
            self.sessions.retain(|_, s| s.warm.iter().flatten().any(|w| now < w.at + WARM_MS));
            if self.sessions.len() >= MAX_SESSIONS {
                self.sessions.clear();
            }
        }
        let s = self.sessions.entry(r.session).or_insert(Session { warm: [None; 2], turns: 0 });
        s.turns += 1;
        if s.warm[0].is_some_and(|w| w.target != target) {
            s.warm.swap(0, 1);
        }
        s.warm[0] = Some(Warm { target, tokens: r.prompt_tokens, at: now });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn t(id: &str, input: f64) -> Target {
        Target { id: id.into(), price: Price { input, cached: input / 10.0, output: input * 4.0 }, ttft_guess: 300.0, max_in_flight: 1000 }
    }
    const R: Request = Request { session: 9, prompt_tokens: 20_000, expected_output: 200 };

    #[test]
    fn a_warm_cache_beats_a_lower_list_price() {
        let mut e = Engine::new(vec![t("cheap", 0.6), t("dear", 0.9)], Policy::FULL);
        assert_eq!(e.plan(0, &R, || 0.5).order[0].target, 0);
        e.sent(0, 1);
        e.done(10, 1, &R, Outcome::Ok { ttft: 300.0 });
        let p = e.plan(20, &R, || 0.5);
        assert_eq!((p.order[0].target, p.order[0].warm_tokens), (1, 20_000));
        assert_eq!(e.plan(10 + WARM_MS, &R, || 0.5).order[0].target, 0, "a cold cache is worth nothing");
    }

    #[test]
    fn a_dead_provider_is_left_alone() {
        let mut e = Engine::new(vec![t("a", 0.6), t("b", 0.9)], Policy::FULL);
        for _ in 0..5 {
            e.sent(0, 0);
            e.done(0, 0, &R, Outcome::Failed { retry_after: None });
        }
        let p = e.plan(1, &R, || 0.5);
        assert_eq!((p.order.len(), p.order[0].target, p.resting), (1, 1, 1));
    }

    #[test]
    fn retries_stay_limited_in_a_total_outage() {
        let mut e = Engine::new(vec![t("a", 0.6), t("b", 0.9)], Policy::FULL);
        let mut extra = 0;
        for now in 0..10_000 {
            e.plan(now, &R, || 0.5);
            extra += u32::from(e.retry_now(now)) + u32::from(e.retry_now(now));
        }
        // 20% of 10,000 requests, plus ten a second for ten seconds, plus the 100 saved up.
        assert!((2_100..=2_210).contains(&extra), "{extra}");
    }

    #[test]
    fn a_long_conversation_moves_to_a_cheaper_provider_and_a_short_one_stays() {
        let mut e = Engine::new(vec![t("cheap", 0.6), t("dear", 1.2)], Policy::FULL);
        let mut first = vec![];
        for turn in 0..20 {
            e.sent(turn, 1);
            e.done(turn, 1, &R, Outcome::Ok { ttft: 300.0 });
            first.push(e.plan(turn, &R, || 0.5).order[0].target);
        }
        assert_eq!((first[0], first[19]), (1, 0));
    }

    #[test]
    fn a_backup_is_sent_for_a_short_prompt_but_not_a_long_one() {
        let mut e = Engine::new(vec![t("a", 0.6), t("b", 0.9)], Policy::FULL);
        for i in 0..100 {
            e.sent(i, 0);
            e.done(i, 0, &R, Outcome::Ok { ttft: if i % 20 == 0 { 3_000.0 } else { 300.0 } });
        }
        e.extra.give(100.0);
        let short = Request { session: 1, prompt_tokens: 2_000, expected_output: 200 };
        let long = Request { session: 2, prompt_tokens: 60_000, expected_output: 200 };
        assert!(e.backup_now(200, &short, 0, 1, 600));
        assert!(!e.backup_now(200, &long, 0, 1, 600));
    }

    #[test]
    fn with_every_breaker_open_it_still_tries_once() {
        let mut e = Engine::new(vec![t("a", 0.6), t("b", 0.9)], Policy::FULL);
        e.sent(0, 0);
        e.done(0, 0, &R, Outcome::Failed { retry_after: Some(9_000) });
        e.sent(0, 1);
        e.done(0, 1, &R, Outcome::Failed { retry_after: Some(2_000) });
        let p = e.plan(100, &R, || 0.5);
        assert!(p.last_resort);
        assert_eq!((p.order.len(), p.order[0].target), (1, 1));
    }

    #[test]
    fn a_cancelled_request_does_not_hurt_the_provider() {
        let mut e = Engine::new(vec![t("a", 0.6)], Policy::FULL);
        e.sent(0, 0);
        e.done(5, 0, &R, Outcome::Cancelled);
        assert_eq!((e.health(0).fail_rate(5), e.in_flight(0)), (0.0, 0));
    }
}
