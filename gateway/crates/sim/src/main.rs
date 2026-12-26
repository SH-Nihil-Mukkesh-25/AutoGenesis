use ag_core::{Mode, Policy};
use ag_sim::{run, steps, Report, Scenario};

fn mean(v: &[Report], f: impl Fn(&Report) -> f64) -> (f64, f64) {
    let x: Vec<_> = v.iter().map(f).collect();
    let m = x.iter().sum::<f64>() / x.len() as f64;
    (m, (x.iter().map(|a| (a - m).powi(2)).sum::<f64>() / (x.len() - 1) as f64).sqrt())
}

fn main() {
    let seeds: u64 = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(20);
    for (name, sc) in [("Hard day", Scenario::hard_day()), ("Calm day", Scenario::calm_day()), ("Every provider down for a minute", Scenario::total_outage())] {
        println!("\n{name}, average of {seeds} runs (± standard deviation)\n");
        println!("| Policy | Answered | Wait p50 | Wait p95 | Wait p99 | $ per 1,000 answers | Extra requests |\n|---|---|---|---|---|---|---|");
        let mut all = steps();
        all.push(("price-weighted + sticky (OpenRouter's published rule before Oct 2026)", Policy { mode: Mode::PriceWeighted, ..Policy::NAIVE }));
        for (label, p) in all {
            let r: Vec<_> = (1..=seeds).map(|s| run(&sc, p, s)).collect();
            let c = |f: &dyn Fn(&Report) -> f64, d: usize| {
                let (m, s) = mean(&r, f);
                format!("{m:.d$} ± {s:.d$}")
            };
            println!("| {label} | {}% | {} ms | {} ms | {} ms | {} | {}% |", c(&|r| r.success(), 2), c(&|r| r.wait(0.5), 0), c(&|r| r.wait(0.95), 0), c(&|r| r.wait(0.99), 0), c(&|r| r.dollars(), 2), c(&|r| r.extra(), 1));
        }
    }

    let days: u64 = 300;
    let others = [("cheapest first", Policy::NAIVE), ("price-weighted + sticky", Policy { mode: Mode::PriceWeighted, ..Policy::NAIVE })];
    println!("\n{days} random days, final policy against others on the same day\n");
    println!("| Compared with | Answered, median change | Wait p50 | Wait p99 | Cost | Days p99 was better | Days cost was lower |\n|---|---|---|---|---|---|---|");
    for (label, other) in others {
        let pairs: Vec<_> = (1..=days).map(Scenario::random_day).enumerate().map(|(d, sc)| (run(&sc, Policy::FULL, d as u64 + 1), run(&sc, other, d as u64 + 1))).collect();
        let median = |f: &dyn Fn(&(Report, Report)) -> f64| {
            let mut v: Vec<_> = pairs.iter().map(f).collect();
            v.sort_by(f64::total_cmp);
            v[v.len() / 2]
        };
        let change = |f: fn(&Report) -> f64| median(&|(a, b)| 100.0 * (f(a) / f(b) - 1.0));
        let better = |f: fn(&Report) -> f64| 100 * pairs.iter().filter(|(a, b)| f(a) < f(b)).count() / pairs.len();
        let worst = |k: usize| pairs.iter().map(|p| if k == 0 { p.0.success() } else { p.1.success() }).fold(100.0, f64::min);
        println!("| {label} | {:+.2} points (worst day {:.1}% vs {:.1}%) | {:+.0}% | {:+.0}% | {:+.0}% | {}% | {}% |", median(&|(a, b)| a.success() - b.success()), worst(0), worst(1), change(|r| r.wait(0.5)), change(|r| r.wait(0.99)), change(Report::dollars), better(|r| r.wait(0.99)), better(Report::dollars));
    }
}
