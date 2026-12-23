# AutoGenesis

[![Live demo](https://img.shields.io/badge/demo-auto--genesis.vercel.app-black)](https://auto-genesis.vercel.app/agent)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)](https://www.python.org)
[![Next.js](https://img.shields.io/badge/next.js-16-black)](https://nextjs.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

AutoGenesis is an agentic software development platform. Describe a project, and specialised AI agents plan it, write the code, review it, and retry until it passes a quality gate.

It has two parts:

- **Agent Lab** (`/agent`): a self-correcting coding agent that runs entirely on Vercel. [Try it live](https://auto-genesis.vercel.app/agent).
- **Project pipeline** (`/app`): a multi-agent FastAPI backend that generates complete projects with tests, CI configuration and a Dockerfile.

![Landing page](assets/landing.png)

## Agent Lab

The agent plans, writes code, runs tests, and learns from failures. It can only finish once the tests pass.

![Agent Lab: the first draft fails three tests, then the agent reflects, fixes the code and passes](assets/agent_lab.png)

```mermaid
flowchart LR
    G[Goal] --> D[Decide next action<br/>Next.js API route + Gemini]
    D --> T[Run tool<br/>browser sandbox]
    T --> O[Observation]
    O -->|next step| D
    O -->|tests failed| R[Reflect and save lesson]
    R --> D
    D -->|finish| V{Tests passed after<br/>the last write?}
    V -->|no| D
    V -->|yes| E[Done]
```

| Agentic behaviour | Implementation | Code |
|---|---|---|
| ReAct loop | The model picks one tool per turn and sees the real result before choosing the next | [`page.tsx`](frontend/src/app/agent/page.tsx) |
| Tool use | Six validated tools. Unknown tools and paths are refused | [`core.mjs`](frontend/src/lib/agent/core.mjs) |
| Reflection and memory | Failures become short lessons, stored in the browser and read on later runs | [`core.mjs`](frontend/src/lib/agent/core.mjs) |
| Verification | `finish` is rejected unless tests passed after the last write | [`core.mjs`](frontend/src/lib/agent/core.mjs) |
| Guardrails | 14-step budget, repeated-action check, rate limit, optional human approval | [`route.ts`](frontend/src/app/api/agent/route.ts) |
| Safe execution | Generated code runs in a Worker inside a sandboxed iframe, with no network and a 4-second timeout | [`sandbox.ts`](frontend/src/lib/agent/sandbox.ts) |

Without `GEMINI_API_KEY`, Agent Lab runs one built-in task with scripted decisions. The code and tests still run for real, and the page shows which mode is active.

## Project pipeline

```mermaid
flowchart LR
    P[Prompt] --> A[Architect<br/>project plan]
    A --> C[Coder<br/>source files]
    C --> R[Reviewer<br/>score and issues]
    R --> D[DevOps<br/>tests, CI, Dockerfile]
    D --> Q{Quality gate}
    Q -->|below threshold| A
    Q -->|passed| O[Generated project]
```

![Project pipeline dashboard](assets/pipeline.png)

- **Quality gate:** combines review score, syntax, tests, artifact checks and a runtime check. With `TOP_TIER_MODE` on, failed attempts are retried with the reviewer's feedback.
- **Provider failover:** routes between CCAPI, Gemini and Groq, with exponential backoff, rate-limit cooldown and telemetry.
- **Memory:** past projects and review errors are added to later prompts.
- **Feedback data:** user ratings are stored and exported as a preference dataset for Oumi.
- **Streaming:** progress reaches the UI through server-sent events.

| Provider | Default model | Variable |
|---|---|---|
| Gemini | `gemini-helium` | `GEMINI_MODEL` |
| Groq | `llama-3.3-70b-versatile` | `GROQ_MODEL` |
| CCAPI | `minimax/MiniMax-M2.5` | `CCAPI_MODEL` |

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design.

## Tech stack

| Layer | Tools |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic, server-sent events |
| Models | Gemini, Groq, CCAPI |
| Tooling | Docker, GitHub Actions, Vercel, Kestra |

## Getting started

You need Python 3.10 or later, Node.js 20 or 22, and a Gemini or Groq API key.

**Backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then add your API keys
uvicorn api:app --reload --port 8000
```

**Frontend**

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). To use live model decisions in Agent Lab, add `GEMINI_API_KEY` to `frontend/.env.local`.

To run both with Docker, use `docker-compose up --build`.

## Configuration

| Variable | Used by | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Frontend and backend | Gemini access. Keep it server-side |
| `GEMINI_MODEL` | Frontend and backend | Overrides the default Gemini model |
| `GROQ_API_KEY` | Backend | Groq access |
| `NEXT_PUBLIC_API_URL` | Frontend | Backend URL used by `/app` |
| `TOP_TIER_MODE` | Backend | Enables quality-gated retries |
| `CORS_ALLOWED_ORIGINS`, `ALLOWED_HOSTS` | Backend | Domains allowed to call the API |

[`backend/.env.example`](backend/.env.example) lists the backend options.

## Deployment

1. Import the repository into Vercel.
2. Set `GEMINI_API_KEY`. Agent Lab needs nothing else.
3. To use `/app`, host the Python backend separately and set `NEXT_PUBLIC_API_URL` on Vercel. Add your Vercel domain to `CORS_ALLOWED_ORIGINS` and the backend's own domain to `ALLOWED_HOSTS`.

## API

| Endpoint | Method | Purpose |
|---|---|---|
| `/run`, `/run-stream` | POST | Generate a project, with optional streaming |
| `/optimize`, `/fix`, `/explain` | POST | Improve a prompt, fix code, explain code |
| `/ingest` | POST | Extract requirements from a document |
| `/preview/start`, `/preview/stop` | POST | Control the live preview |
| `/deploy` | POST | Deploy to Vercel or build a Docker image |
| `/feedback` | POST | Rate a generated project |
| `/status`, `/metrics` | GET | Pipeline status and provider telemetry |

With the backend running, the full reference is at `http://localhost:8000/docs`.

## Testing

```bash
cd frontend
npm run lint && npm run test:smoke && npm run build

cd ../backend
pytest -q agent
```

## Project structure

```
backend/
  api.py                  FastAPI endpoints
  agent/orchestrator.py   Multi-pass pipeline
  agent/quality_gate.py   Scoring and pass criteria
  agent/agent.py          Provider routing and retries
  agent/memory.py         Project memory
frontend/src/
  app/agent/              Agent Lab interface
  app/api/agent/          Agent decision endpoint
  app/app/                Project pipeline interface
  lib/agent/              Agent logic, guardrails and sandbox
kestra/flows/             Memory summarisation workflow
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). AutoGenesis was first built for the WeMakeDevs Hackathon 2025.

## License

[MIT](LICENSE)
