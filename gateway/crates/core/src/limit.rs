use crate::Ms;

/// A token bucket. Used for requests, for tokens, and as the retry budget.
#[derive(Clone, Debug)]
pub struct Bucket {
    cap: f64,
    per_ms: f64,
    level: f64,
    at: Ms,
}

impl Bucket {
    pub fn per_minute(cap: f64) -> Self {
        Self { cap, per_ms: cap / 60_000.0, level: cap, at: 0 }
    }

    pub fn per_second(cap: f64, rate: f64) -> Self {
        Self { cap, per_ms: rate / 1000.0, level: cap, at: 0 }
    }

    pub fn take(&mut self, now: Ms, n: f64) -> bool {
        self.level = (self.level + now.saturating_sub(self.at) as f64 * self.per_ms).min(self.cap);
        self.at = self.at.max(now);
        let ok = self.level >= n;
        if ok {
            self.level -= n;
        }
        ok
    }

    pub fn give(&mut self, n: f64) {
        self.level = (self.level + n).min(self.cap);
    }

    pub fn level(&self) -> f64 {
        self.level
    }
}
