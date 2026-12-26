use crate::Ms;
use std::collections::HashMap;

#[derive(Debug, PartialEq)]
pub struct Denied {
    pub left: f64,
}

#[derive(Default, Debug)]
struct Account {
    limit: f64,
    spent: f64,
    held: f64,
}

/// Spending limits that hold under concurrency. The worst-case cost is held before the call and the
/// real cost replaces it after. A hold can be settled once only, so a retry or a crash handler that
/// settles again cannot charge twice.
#[derive(Default, Debug)]
pub struct Ledger {
    accounts: HashMap<String, Account>,
    holds: HashMap<u64, (String, f64, Ms)>,
}

impl Ledger {
    pub fn set_limit(&mut self, who: &str, limit: f64) {
        self.accounts.entry(who.into()).or_default().limit = limit;
    }

    pub fn hold(&mut self, now: Ms, id: u64, who: &str, most: f64) -> Result<(), Denied> {
        let Some(a) = self.accounts.get_mut(who) else { return Ok(()) };
        let left = a.limit - a.spent - a.held;
        if most > left || self.holds.contains_key(&id) {
            return Err(Denied { left });
        }
        a.held += most;
        self.holds.insert(id, (who.into(), most, now));
        Ok(())
    }

    /// Returns false if this hold was already settled or never existed.
    pub fn settle(&mut self, id: u64, real: f64) -> bool {
        let Some((who, most, _)) = self.holds.remove(&id) else { return false };
        if let Some(a) = self.accounts.get_mut(&who) {
            a.held = (a.held - most).max(0.0);
            a.spent += real;
        }
        true
    }

    pub fn spent(&self, who: &str) -> f64 {
        self.accounts.get(who).map_or(0.0, |a| a.spent)
    }

    pub fn held(&self, who: &str) -> f64 {
        self.accounts.get(who).map_or(0.0, |a| a.held)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_hold_is_charged_once() {
        let mut l = Ledger::default();
        l.set_limit("nm", 10.0);
        l.hold(0, 1, "nm", 4.0).unwrap();
        assert!(l.settle(1, 1.5));
        assert!(!l.settle(1, 1.5));
        assert_eq!((l.spent("nm"), l.held("nm")), (1.5, 0.0));
    }

    #[test]
    fn parallel_calls_cannot_pass_the_limit_together() {
        let mut l = Ledger::default();
        l.set_limit("nm", 10.0);
        let ok = (0..100).filter(|i| l.hold(0, *i, "nm", 3.0).is_ok()).count();
        assert_eq!(ok, 3);
    }

    #[test]
    fn random_orders_always_balance() {
        let mut x = 7u64;
        let mut r = || {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            x
        };
        let mut l = Ledger::default();
        l.set_limit("nm", 1000.0);
        let (mut open, mut real) = (vec![], 0.0);
        for id in 0..20_000 {
            if r() % 2 == 0 && l.hold(0, id, "nm", (1 + r() % 9) as f64).is_ok() {
                open.push(id);
            } else if !open.is_empty() {
                let k = open.swap_remove(r() as usize % open.len());
                assert!(l.settle(k, 0.25));
                real += 0.25;
            }
            assert!(l.spent("nm") + l.held("nm") <= 1000.0);
        }
        for k in open {
            l.settle(k, 0.25);
            real += 0.25;
        }
        assert_eq!((l.spent("nm"), l.held("nm")), (real, 0.0));
    }
}
