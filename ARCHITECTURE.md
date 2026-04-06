# Autogenesis — System Architecture

## Overview

Autogenesis is a **multi-agent autonomous AI developer platform** that generates full-stack software projects from natural language descriptions. It uses a quality-gated multi-pass pipeline with four specialized agents.

## Agent Architecture

```mermaid
graph TB
    subgraph "User Interface"
        UI["Next.js Frontend"]
    end

    subgraph "API Layer"
        API["FastAPI Backend<br/>/run-stream, /metrics, /status"]
    end

    subgraph "Orchestrator (Multi-Pass Pipeline)"
        ORCH["Orchestrator<br/>Quality-Gated Loop"]
    end

    subgraph "Agent Layer"
        ARCH["🏗️ Architect Agent<br/>Project Planning"]
        CODE["💻 Coder Agent<br/>File Generation"]
        REV["🔍 Reviewer Agent<br/>Code Analysis"]
        DEV["⚙️ DevOps Agent<br/>Tests, CI/CD, Docker"]
    end

    subgraph "Provider Layer"
        PROV["Provider Router<br/>Retry + Telemetry"]
        CCAPI["CCAPI Gateway"]
        GEM["Gemini API"]
        GROQ["Groq API"]
    end

    subgraph "Quality & Observability"
        QG["Quality Gate<br/>Multi-Signal Scoring"]
        TEL["Provider Telemetry"]
        SAND["Sandbox Runner"]
    end

    subgraph "Persistence"
        MEM["Memory Store"]
        RLHF["RLHF Feedback"]
        XP["Intelligence / XP"]
    end

    UI --> API
    API --> ORCH
    ORCH --> ARCH
    ORCH --> CODE
    ORCH --> REV
    ORCH --> DEV
    ORCH --> QG
    ARCH --> PROV
    CODE --> PROV
    REV --> PROV
    DEV --> PROV
    PROV --> CCAPI
    PROV --> GEM
    PROV --> GROQ
    PROV --> TEL
    QG --> SAND
    ORCH --> MEM
    ORCH --> RLHF
    ORCH --> XP
```

## Pipeline Flow

```mermaid
sequenceDiagram
    participant U as User
    participant O as Orchestrator
    participant A as Architect
    participant C as Coder
    participant R as Reviewer
    participant D as DevOps
    participant Q as Quality Gate

    U->>O: Submit idea
    O->>A: Generate project plan
    A-->>O: Plan (files, tech stack, phases)
    
    loop For each file in plan
        O->>C: Generate code for file
        C-->>O: Generated file content
    end

    O->>R: Review all generated code
    R-->>O: Review (score, issues, errors)
    
    O->>D: Generate tests, CI/CD, Dockerfile
    D-->>O: DevOps artifacts

    O->>Q: Evaluate quality gate
    Q-->>O: Quality score + pass/fail

    alt Quality Gate Failed & attempts remaining
        O->>C: Fix files with review issues
        C-->>O: Fixed code
        O->>R: Re-review
        Note over O: Retry loop with per-file fixes
    end

    O-->>U: Generated project + results
```

## Provider Routing Strategy

| Priority | Provider | Model | Use Case |
|----------|----------|-------|----------|
| 1 | CCAPI | MiniMax-M2.5 | Primary gateway |
| 2 | Gemini | gemini-2.5-flash | Google's API |
| 3 | Groq | llama-3.3-70b | Fast inference |

Each provider call includes:
- **Exponential backoff retry** (1s, 2s, 4s, max 3 attempts)
- **Rate limit detection** with cooldown period
- **Telemetry recording** (latency, tokens, success/fail)
- **Automatic failover** to next provider

## Quality Gate Scoring

```
Quality Score = Σ(weight_i × component_score_i)

Components:
  dependency_install  (0.18)  — npm install / pip install
  build               (0.22)  — npm run build / Python syntax
  runtime             (0.15)  — Server starts + port opens
  tests               (0.15)  — Test files exist / tests pass
  review              (0.15)  — AI reviewer score
  ui_quality          (0.10)  — Semantic HTML, CSS signals
  artifact_validity   (0.05)  — Dockerfile, YAML validation
```

## Key Files

| File | Purpose |
|------|---------|
| `api.py` | FastAPI endpoints, middleware, SSE streaming |
| `agent/agent.py` | Provider routing with retry + telemetry |
| `agent/orchestrator.py` | Multi-pass quality-gated pipeline |
| `agent/agents.py` | Agent class definitions |
| `agent/coder.py` | Language-aware code generation + fix |
| `agent/reviewer.py` | Structured code review with scoring |
| `agent/quality_gate.py` | Multi-signal quality evaluation |
| `agent/sandbox.py` | Subprocess-based execution sandbox |
| `agent/preview.py` | Runtime preview server management |
| `agent/provider_telemetry.py` | Centralized call telemetry |
| `agent/memory.py` | Learning context persistence |
| `agent/feedback.py` | RLHF feedback loop |
| `agent/intelligence.py` | XP/progression tracking |

## Configuration

All configuration via environment variables — see `.env.example` for the full list.

| Category | Key Variables |
|----------|--------------|
| **Providers** | `CCAPI_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `PREFERRED_AI_PROVIDER` |
| **Quality** | `TOP_TIER_MODE`, `TOP_TIER_MAX_ATTEMPTS`, `TOP_TIER_QUALITY_THRESHOLD` |
| **Security** | `API_AUTH_TOKEN`, `ADMIN_RESET_TOKEN`, `CORS_ALLOWED_ORIGINS` |
| **Rate Limits** | `API_RATE_LIMIT_PER_MINUTE`, `RATE_LIMIT_COOLDOWN_SECONDS`, `MAX_RETRIES_PER_PROVIDER` |
| **RLHF** | `RLHF_AUTO_TRAIN`, `ENABLE_ADAPTER_INFERENCE` |
