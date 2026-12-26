//! How long does one routing decision take? cargo run --release -p ag-core --example speed
use ag_core::{Engine, Outcome, Policy, Price, Request, Target};

fn main() {
    for n in [3, 10] {
        let targets = (0..n).map(|i| Target { id: format!("p{i}"), price: Price { input: 1.0 + f64::from(i) / 10.0, cached: 0.1, output: 4.0 }, ttft_guess: 300.0, max_in_flight: 1000 }).collect();
        let mut e = Engine::new(targets, Policy::FULL);
        let total = 1_000_000u64;
        let t = std::time::Instant::now();
        for k in 0..total {
            let r = Request { session: k % 50_000 + 1, prompt_tokens: 8_000, expected_output: 300 };
            let p = e.plan(k / 10, &r, || 0.5);
            let i = p.order[0].target;
            e.sent(k / 10, i);
            e.done(k / 10, i, &r, Outcome::Ok { ttft: 250.0 + (k % 100) as f64 });
        }
        println!("{n} providers: {:.2} microseconds per request", t.elapsed().as_secs_f64() * 1e6 / total as f64);
    }
}
