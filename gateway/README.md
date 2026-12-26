# AutoGenesis gateway

One address for several AI providers, using your own keys. It speaks the OpenAI chat format, picks a provider for every request, and keeps going when one fails.

**Step 2 of 5.** The routing, the server, the failure tests and the [live demo](https://auto-genesis.vercel.app) work. Tested against fake providers only; real providers come in step 3.

```sh
cp autogenesis.example.toml autogenesis.toml   # then edit it
cargo run --release -- autogenesis.toml
```

Point any OpenAI client at `http://127.0.0.1:8787/v1`. Send the same `session_id` or `prompt_cache_key` for one conversation so its prompt cache is kept. Every reply carries `x-autogenesis-decision`; open `/v1/decisions/<number>` to see why it went where it went.

| Folder | What it is |
|---|---|
| `crates/core` | The routing brain. No network, no clock, no dependencies |
| `crates/server` | The gateway, a fake provider that can be told to fail, and a load tester |
| `crates/sim` | Ten minutes of traffic replayed in milliseconds, using the same brain |
| `crates/web` | The same brain and simulation for the website. `sh crates/web/build.sh` builds it |
| `bench` | Scripts and raw results |

- [DESIGN.md](DESIGN.md): why it is built this way, and how it compares with OpenRouter
- [RESULTS.md](RESULTS.md): what was measured, including what got worse

```sh
cargo test                       # 29 tests, 8 of them break real servers
cargo run --release -p ag-sim    # the policy tables
bench/run.sh                     # the load test (Linux or WSL)
```
