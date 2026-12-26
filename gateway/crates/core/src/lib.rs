//! The routing brain. No network, no clock, no randomness of its own: time and random numbers are
//! passed in. The server, the simulator and the browser demo all run this same code, so any failure
//! can be replayed exactly.

mod health;
mod ledger;
mod limit;
mod route;

pub use health::{Breaker, Health, Histogram};
pub use ledger::{Denied, Ledger};
pub use limit::Bucket;
pub use route::{Backup, Engine, Mode, Outcome, Plan, Policy, Price, Request, Score, Target, MAX_TRIES};

/// Milliseconds on whatever clock the caller uses.
pub type Ms = u64;
