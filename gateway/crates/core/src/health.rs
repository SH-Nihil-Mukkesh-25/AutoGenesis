use crate::Ms;

const BUCKETS: usize = 56;
const STEP: f64 = 1.18;
const LOW: f64 = 5.0;

/// First-token times in log-spaced buckets: 224 bytes, no allocation, about 9% error. Old samples
/// fade because every count is halved once 128 are held.
#[derive(Clone, Debug)]
pub struct Histogram {
    n: [u32; BUCKETS],
    total: u32,
}

impl Default for Histogram {
    fn default() -> Self {
        Self { n: [0; BUCKETS], total: 0 }
    }
}

impl Histogram {
    pub fn add(&mut self, ms: f64) {
        let i = ((ms.max(LOW) / LOW).ln() / STEP.ln()) as usize;
        self.n[i.min(BUCKETS - 1)] += 1;
        self.total += 1;
        if self.total >= 128 {
            self.total = 0;
            for c in &mut self.n {
                *c /= 2;
                self.total += *c;
            }
        }
    }

    pub fn quantile(&self, q: f64) -> Option<f64> {
        if self.total < 20 {
            return None;
        }
        let want = (q * f64::from(self.total)).ceil() as u32;
        let mut seen = 0;
        for (i, c) in self.n.iter().enumerate() {
            seen += c;
            if seen >= want {
                return Some(LOW * STEP.powf(i as f64 + 0.5));
            }
        }
        None
    }

    /// After `waited` ms of silence, how much longer do such replies usually take?
    pub fn left(&self, waited: f64) -> f64 {
        let (mut n, mut sum) = (0.0, 0.0);
        for (i, c) in self.n.iter().enumerate() {
            let v = LOW * STEP.powf(i as f64 + 0.5);
            if v > waited {
                n += f64::from(*c);
                sum += f64::from(*c) * v;
            }
        }
        // Nothing was ever this slow: assume we are half way.
        if n < 1.0 { waited } else { sum / n - waited }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Breaker {
    Closed,
    Open { until: Ms },
    /// One request is out, testing whether the provider is back.
    Probing { since: Ms },
}

#[derive(Clone, Debug)]
pub struct Health {
    pub breaker: Breaker,
    fail_rate: f64,
    ttft_guess: f64,
    last_seen: Ms,
    pub times: Histogram,
    pub last_failure: Option<Ms>,
    in_a_row: u32,
    trips: u32,
    /// Requests sent since the last sign of life, and when the first of them left.
    unanswered: u32,
    quiet_since: Ms,
}

const TRIP_IN_A_ROW: u32 = 5;
const TRIP_RATE: f64 = 0.5;
const COOL_MS: Ms = 2_000;
/// A probe is one request, so there is little to gain from waiting longer.
const COOL_MAX_MS: Ms = 10_000;
const RETRY_AFTER_MAX_MS: Ms = 60_000;
const PROBE_LOST_MS: Ms = 15_000;

impl Health {
    pub fn new(ttft_guess: f64) -> Self {
        Self { breaker: Breaker::Closed, fail_rate: 0.0, ttft_guess, last_seen: 0, times: Histogram::default(), last_failure: None, in_a_row: 0, trips: 0, unanswered: 0, quiet_since: 0 }
    }

    /// Old news loses half its weight every 30 seconds, so a provider that nobody is using gets
    /// another chance instead of being remembered as slow for ever.
    fn fresh(&self, now: Ms) -> f64 {
        0.5f64.powf(now.saturating_sub(self.last_seen) as f64 / 30_000.0)
    }

    pub fn fail_rate(&self, now: Ms) -> f64 {
        self.fail_rate * self.fresh(now)
    }

    /// Typical first-token time. The middle value, not the average: with an average, one slow reply
    /// is enough to push conversations away from a warm cache.
    pub fn ttft(&self, now: Ms) -> f64 {
        let seen = self.times.quantile(0.5).unwrap_or(self.ttft_guess);
        self.ttft_guess + (seen - self.ttft_guess) * self.fresh(now)
    }

    /// Can this provider take a request now? Does not change anything.
    pub fn usable(&self, now: Ms) -> bool {
        match self.breaker {
            Breaker::Closed => true,
            Breaker::Open { until } => now >= until,
            Breaker::Probing { since } => now >= since + PROBE_LOST_MS,
        }
    }

    /// When it may be tried again.
    pub fn due(&self, now: Ms) -> Ms {
        match self.breaker {
            Breaker::Closed => now,
            Breaker::Open { until } => until,
            Breaker::Probing { since } => since + PROBE_LOST_MS,
        }
    }

    /// Call when a request is really sent. Turns an expired "open" into a single probe.
    pub fn sent(&mut self, now: Ms) {
        if self.breaker != Breaker::Closed && self.usable(now) {
            self.breaker = Breaker::Probing { since: now };
        }
        if self.unanswered == 0 {
            self.quiet_since = now;
        }
        self.unanswered += 1;
    }

    /// A provider that hangs sends no errors, so a normal breaker learns nothing until requests time
    /// out. Silence is evidence too: several requests out and no reply for far longer than usual.
    pub fn notice_silence(&mut self, now: Ms) {
        let usual = self.times.quantile(0.95).unwrap_or(self.ttft_guess * 3.0);
        let quiet = (usual * 3.0).clamp(1_000.0, 8_000.0) as Ms;
        if self.breaker == Breaker::Closed && self.unanswered >= TRIP_IN_A_ROW && now > self.quiet_since + quiet {
            self.trip(now);
        }
    }

    fn trip(&mut self, now: Ms) {
        self.breaker = Breaker::Open { until: now + (COOL_MS << self.trips.min(4)).min(COOL_MAX_MS) };
        self.trips += 1;
        self.unanswered = 0;
    }

    pub fn ok(&mut self, now: Ms, ttft: f64) {
        self.unanswered = 0;
        self.quiet_since = now;
        self.fail_rate = self.fail_rate(now) * 0.9;
        self.last_seen = now;
        self.times.add(ttft);
        self.in_a_row = 0;
        if self.breaker != Breaker::Closed {
            self.breaker = Breaker::Closed;
            self.trips = 0;
            self.fail_rate = self.fail_rate.min(0.2);
        }
    }

    /// `wait` is the provider's own Retry-After, if it sent one.
    pub fn failed(&mut self, now: Ms, wait: Option<Ms>) {
        self.fail_rate = self.fail_rate(now) * 0.9 + 0.1;
        self.last_seen = now;
        self.in_a_row += 1;
        self.last_failure = Some(now);
        let probing = matches!(self.breaker, Breaker::Probing { .. });
        if let Some(w) = wait {
            self.breaker = Breaker::Open { until: now + w.min(RETRY_AFTER_MAX_MS) };
        } else if probing || (self.breaker == Breaker::Closed && (self.in_a_row >= TRIP_IN_A_ROW || self.fail_rate >= TRIP_RATE)) {
            self.trip(now);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn trips_waits_probes_once_and_recovers() {
        let mut h = Health::new(300.0);
        for _ in 0..TRIP_IN_A_ROW {
            assert!(h.usable(1000));
            h.failed(1000, None);
        }
        assert!(!h.usable(2_999));
        assert!(h.usable(3_000));
        h.sent(3_000);
        assert!(!h.usable(3_001), "only one probe at a time");
        h.failed(3_100, None);
        assert!(!h.usable(7_099), "a failed probe waits twice as long");
        assert!(h.usable(7_100));
        h.sent(7_100);
        h.ok(7_300, 250.0);
        assert_eq!(h.breaker, Breaker::Closed);
    }

    #[test]
    fn a_lost_probe_does_not_lock_the_provider_out() {
        let mut h = Health::new(300.0);
        h.failed(0, Some(100));
        h.sent(100);
        assert!(!h.usable(200));
        assert!(h.usable(100 + PROBE_LOST_MS));
    }

    #[test]
    fn silence_opens_the_breaker_before_any_timeout() {
        let mut h = Health::new(300.0);
        for t in 0..5 {
            h.sent(t * 10);
        }
        h.notice_silence(2_600);
        assert!(h.usable(2_600), "still within normal waiting time");
        h.notice_silence(2_800);
        assert!(!h.usable(2_800));
    }

    #[test]
    fn quantiles_are_close() {
        let mut h = Histogram::default();
        for i in 1..=100 {
            h.add(f64::from(i * 5));
        }
        for (q, want) in [(0.5, 250.0), (0.95, 475.0)] {
            let got = h.quantile(q).unwrap();
            assert!((got - want).abs() / want < 0.1, "{q}: {got}");
        }
    }
}
