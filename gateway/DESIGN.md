# Why it is built this way

## The shape

```mermaid
flowchart LR
  A[Your app] -->|OpenAI format| G[Gateway]
  G --> L[Hold the worst-case cost]
  L --> R[Routing brain]
  R -->|best first| P1[Provider A]
  R -.->|backup or retry| P2[Provider B]
  P1 --> F{First word?}
  P2 -.-> F
  F -->|stream as is| A
  F --> S[Settle the real cost, file the reason]
```

The brain is a plain library: time and random numbers are passed in. So the server, the simulator and the browser demo run the same code, and any failure can be replayed exactly.

## Decisions

| Decision | Why | What we gave up |
|---|---|---|
| **One unit for everything.** Money, waiting and risk are added up in dollars | "Cheapest", "fastest" and "safest" stop being separate modes. One number to tune: what a second of waiting is worth (default $18 an hour) | You must choose that number |
| **The prompt cache has a price.** Moving a conversation means paying to read its whole prompt again, spread over the turns it probably has left | Always staying is wrong when the current provider is dear. Never staying is wrong when the prompt is long | Turns left is a guess: as many as so far |
| **Silence counts as failure** | A provider that hangs sends no errors, so normal circuit breakers learn nothing until requests time out | A very quiet service notices later |
| **Backup requests only when worth it.** The waiting saved must be worth more than the second bill | Always sending one made the slowest waits shortest, but cost 21% more on a hard day | Our slowest waits are longer than they could be |
| **Never refuse everybody.** If every breaker is open, try once with whoever is due back first | Our first version answered 3% fewer requests than having no breakers at all | One wasted request per call in a real outage |
| **Fail over only before the first word** | Another model would not finish the same sentence. After the first word we report the break clearly | The caller must retry that case |
| **Hold, then settle.** The worst-case cost is held before the call; a hold can be settled once | Many requests at once cannot pass a budget together, and a crash cannot charge twice | A tight budget refuses some requests that would have fitted |
| **Do not read what we do not need.** Find the model name, replace those bytes, pass the rest through | 39% less processor time on long prompts than parsing and rewriting | Changing the request itself will need more work |
| **Rust** | No garbage-collection pauses, one 7 MB file to run, and the brain can run in a browser | Slower to write than Python |
| **One lock per model** | A decision takes 0.3 microseconds, so the lock is never the slow part | State is per process until Redis arrives in step 4 |

## Compared with OpenRouter

OpenRouter is a hosted service. This is a program you run. We cannot see inside OpenRouter, so nothing here says we are faster than it.

| | OpenRouter | AutoGenesis |
|---|---|---|
| Path of a request | Your app → OpenRouter → provider | Your app → provider, through a program beside your app |
| Who sees your prompts | OpenRouter and the provider | The provider |
| Fee | About 5% (5.5% on credits; 5% for your own keys after 1M free requests a month) | None |
| Keeping the prompt cache | Stays with the provider that served the conversation, moves if it is unavailable | Stays or moves, whichever is expected to cost less |
| Local models | No route to your own machine | Ollama is one more provider |
| Why did it go there? | Shows which provider answered | Shows every provider's score and every try |
| **Where OpenRouter is better** | Hundreds of models with one account and one bill, health data from everyone's traffic, nothing to run, years of real use | |

Sources, read December 2026: [prompt caching](https://openrouter.ai/docs/guides/best-practices/prompt-caching), [model routing](https://openrouter.ai/blog/insights/model-routing/), [failover](https://openrouter.ai/blog/insights/reliability-failover/), [fees, reported by Ry Walker Research](https://rywalker.com/research/openrouter). OpenRouter [changed its default routing around October 2026](https://explainx.ai/blog/openrouter-default-routing-quality-over-price-fewer-fallbacks-429s-open-weight-models-claimed-vs-verified-2026); the simulation uses the older rule because that one was published in enough detail to copy.

## Not done yet

- **Overload.** Past about 4,000 requests a second on the test machine it slows down badly instead of refusing early.
- Budgets and health live in memory: one process, and a restart forgets them. Postgres and Redis come in step 4.
- Real providers have not been tested. Only the OpenAI chat format is supported.
- Tokens are estimated from bytes for routing. The provider's own count is used for the bill when it sends one.
