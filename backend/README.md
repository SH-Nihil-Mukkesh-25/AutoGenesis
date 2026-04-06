# Autogenesis Backend

## Setup

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Run

```bash
uvicorn api:app --reload --host 0.0.0.0 --port 8000
```

## Core Environment Variables

- `GEMINI_API_KEY`
- `GROQ_API_KEY`
- `PREFERRED_AI_PROVIDER` (`gemini` or `groq`)
- `MOCK_MODE`
- `TOP_TIER_MODE`
- `TOP_TIER_MAX_ATTEMPTS`
- `TOP_TIER_QUALITY_THRESHOLD`
- `AGENT_PROVIDER_MAP`
- `ALLOW_MOCK_FALLBACK`
- `ENABLE_ADAPTER_INFERENCE`
- `PREVIEW_PORT`
- `CORS_ALLOWED_ORIGINS`
- `ALLOWED_HOSTS`
- `ADMIN_RESET_TOKEN`
- `VERCEL_TOKEN`
- `ALLOW_DEPLOY_EXTERNAL_PATHS`
- `LOG_LEVEL`
- `KESTRA_ENABLED`

See [`backend/.env.example`](./.env.example) for the full list.
