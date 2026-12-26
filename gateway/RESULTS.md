# What we measured

Measured on 26 December 2026. Raw output is in [`bench/`](bench). Run it yourself: `cargo run --release -p ag-sim` and `bench/run.sh`.

## 1. Speed of the gateway

A real load test with a fake provider that answers after 20 ms. Everything, including the load tester, shares one machine with two processor cores (Xeon 2.1 GHz). 4,000-byte prompts.

| 50 requests a second | First word, p50 | p99 | Processor time per request |
|---|---|---|---|
| Straight to the provider | 22.2 ms | 23.3 ms | |
| **AutoGenesis** | **22.9 ms** | **24.0 ms** | **0.46 ms** |
| LiteLLM 1.115.1, two workers | 47.5 ms | 71.6 ms | 31.5 ms |

| Most requests a second it kept up with | |
|---|---|
| **AutoGenesis** | **about 4,000** |
| LiteLLM, two workers | about 57 |

LiteLLM is a Python program that does far more than this one: many more providers, guardrails, a dashboard. This compares only the job both do, with LiteLLM's default settings. A real model takes hundreds of milliseconds to answer, so for one user the difference is small. It matters for the size of the machine you need.

### What made it faster

| Change | Before | After |
|---|---|---|
| Send small packets at once (`TCP_NODELAY`) | whole reply 86.6 ms | 22.8 ms |
| Replace the model name in place instead of parsing and rewriting, 4 KB prompt | 0.51 ms of processor time | 0.41 ms |
| The same, 400 KB prompt | 1.14 ms | 0.70 ms |

The first one was our own bug. Direct calls also dropped from 43 to 23 ms because the fake provider had it too, so about 43 ms of that saving belongs to the gateway.

## 2. Quality of the routing

A simulation, not real traffic: 400 conversations that resend a growing prompt, three providers, ten minutes. On the hard day the cheapest provider fails for two minutes, the second hangs for one, and the third slows down for one. Average of 20 runs.

| Hard day, each row adds one idea | Slowest 1% wait longer than | $ per 1,000 answers | Extra requests |
|---|---|---|---|
| 1. Cheapest first, retry the next | 4.1 s | 2.91 | 19.9% |
| 2. + circuit breakers | 4.0 s | 2.93 | 0.3% |
| 3. + count waiting and risk | 4.0 s | 2.93 | 0.1% |
| 4. + count the prompt cache | **10.3 s, worse** | 3.10 | 1.4% |
| 5. + spread the cost of moving | 7.2 s | 3.01 | 0.8% |
| 6. + treat silence as failure | 4.9 s | 3.02 | 0.5% |
| 7. + backup request, always | 1.2 s | **3.81, too dear** | 9.7% |
| 8. + backup only when worth it | 2.8 s | 3.16 | 2.7% |
| 9. + limit on extra requests | 2.8 s | 3.16 | 2.7% |
| OpenRouter's older published rule | 10.1 s | 3.64 | 1.2% |

Step 9 changes nothing here. It is there for bad retry storms, and the breakers already prevent most of them.

### On days we did not design

300 random days: two to five providers, random prices, speeds and faults.

| Final policy compared with | Slowest waits, median change | Cost, median change | Days with shorter slowest waits | Cheaper days |
|---|---|---|---|---|
| Cheapest first | 31% shorter | **4% dearer** | 80% | 12% |
| OpenRouter's older published rule | 45% shorter | 14% lower | 91% | 91% |

- "Cheapest first" is hard to beat on cost, because always using one provider also keeps the cache warm. We pay about 4% more to avoid its slow waits.
- On a calm day the older OpenRouter rule has a shorter typical wait than ours (370 against 420 ms), because it spreads traffic to faster, dearer providers.
- On the worst random day we answered 88.4% of requests. The other two answered 89.6% and 90.6%.

## 3. What our first design got wrong

The first try is kept in [`bench/simulation-first-try.txt`](bench/simulation-first-try.txt).

| What happened | Why | Fix |
|---|---|---|
| Slowest waits went from 4 to 10 s | Conversations stayed loyal to a provider that had gone silent | Silence counts as failure |
| Backups cost 35% more on a calm day | The loser of the race still bills its whole prompt | Send one only when the time saved is worth the bill |
| Answers failed on the hard day (99.3%) | Backups used up the budget meant for retries | Backups may use only half of it |
| Conversations jumped between providers | One slow reply moved the average speed | Use the middle value |
| Fewer answers in a total outage (87% against 90%) | Every breaker stayed open after providers had recovered | Always try one, and check again sooner |
