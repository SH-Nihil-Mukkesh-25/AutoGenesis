# AutoGenesis

**Your app keeps working when an AI company goes down.**

AutoGenesis is a small program that sits between your app and the AI companies you use, such as Groq, Together, OpenAI or Ollama on your own computer. Every question goes through it. If one company fails or gets slow, it asks another. You use your own keys.

**[See how it works and set it up](https://auto-genesis.vercel.app)** or **[break it yourself](https://auto-genesis.vercel.app/engineers.html)** in a live demo that runs the real routing code.

![Groq is switched off, so Together answers and the app does not change](site/share.png)

## What it does

- Scores every provider by price, waiting and risk, all counted in dollars, and picks the lowest
- Notices a provider that has gone silent, not only one that returns errors
- Asks a second provider when the time saved is worth the second bill
- Keeps a conversation where its prompt is already cached, unless moving is cheaper
- Sets money aside before a call, so many requests at once cannot pass a budget together
- Tells you why each request went where it went

## Measured

| 50 requests a second, one two-core machine, a fake provider | Delay added to the first word | Processor time per request |
|---|---|---|
| **AutoGenesis** | under 1 ms | 0.46 ms |
| LiteLLM 1.115.1, two workers | about 25 ms | 31.5 ms |

LiteLLM does far more than AutoGenesis; this compares only the job both do. All numbers, including the bad ones, are in [RESULTS.md](gateway/RESULTS.md).

## Status

An early version. The routing, the server and the failure tests work, against fake providers only. Real providers and Ollama are next, then shared budgets and a dashboard.

## Run it

You need [Rust](https://rustup.rs). The [setup guide](https://auto-genesis.vercel.app/#setup) writes the settings file for you.

```sh
cd gateway
cp autogenesis.example.toml autogenesis.toml   # then edit it
cargo run --release
```

Then point any OpenAI client at `http://127.0.0.1:8787/v1`.

## What is where

| Folder | What it is |
|---|---|
| [`gateway`](gateway) | The gateway, its tests and the simulator, in Rust. Start with [DESIGN.md](gateway/DESIGN.md) |
| [`site`](site) | The website. Plain HTML, plus the routing code compiled to WebAssembly |
| `backend`, `frontend`, `cli`, `kestra`, `tools` | The first AutoGenesis, an AI app builder. The complete old project is tagged [`v1`](https://github.com/SH-Nihil-Mukkesh-25/AutoGenesis/tree/v1) |

[MIT license](LICENSE)
