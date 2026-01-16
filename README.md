# LLM Proxy

FastAPI proxy that exposes **both** OpenAI-style APIs to clients:

- `POST /v1/chat/completions` (Chat Completions API)
- `POST /v1/responses` (Responses API)

It routes requests to upstream providers through `litellm`.

## Endpoints

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| GET | `/healthz` | - | Health check |
| POST | `/v1/chat/completions` | Bearer | Chat Completions; SSE streaming when `stream=true` |
| POST | `/v1/responses` | Bearer | Responses API; SSE streaming when `stream=true` |
| GET | `/v1/models` | Bearer | List model IDs (aliases + resolved IDs) |
| GET | `/docs` | - | Swagger UI (FastAPI) |
| GET | `/redoc` | - | ReDoc (FastAPI) |
| GET | `/openapi.json` | - | OpenAPI schema (FastAPI) |

## Architecture / behavior

- **Client-facing APIs**: This service supports both Chat Completions and Responses API formats.
- **Backend behavior**: Per provider, the proxy can call upstreams via either:
  - **Chat Completions backend** (`litellm.completion()`, default), or
  - **Responses backend** (`litellm.responses()`) for native Responses features (reasoning, richer tool outputs, structured outputs, etc.).
- **Format conversion (depends on backend API type)**:
  - If the backend is `chat_completions`:
    - `POST /v1/chat/completions` passes through to `litellm.completion()`
    - `POST /v1/responses` converts → `litellm.completion()` → converts back
  - If the backend is `responses`:
    - `POST /v1/responses` passes through to `litellm.responses()` (no conversion)
    - `POST /v1/chat/completions` converts → `litellm.responses()` → converts back

## Configuration

Copy `.env.example` to `.env` and fill in values.

### Authentication

Set one or more bearer tokens:

```bash
LLM_PROXY_API_KEYS=sk-proxy-1,sk-proxy-2
```

All requests must include:

```bash
Authorization: Bearer sk-proxy-1
```

### Model aliasing

`LLM_PROXY_MODEL_ALIASES_JSON` maps friendly model names to `litellm` provider model IDs:

```bash
LLM_PROXY_MODEL_ALIASES_JSON='{
  "gpt-4o": "openai/gpt-4o",
  "gemini-pro": "gemini/gemini-pro"
}'
```

If a requested model is not in the mapping and doesn’t already include a provider prefix (`provider/model`), the proxy uses:

```bash
LLM_PROXY_DEFAULT_PROVIDER=openai
```

### Backend API type

Configure which upstream API style `litellm` uses per provider:

```bash
LLM_PROXY_BACKEND_OPENAI_API_TYPE=chat_completions   # or: responses
LLM_PROXY_BACKEND_GEMINI_API_TYPE=chat_completions   # or: responses
```

Use `responses` when your upstream supports the Responses API (via `litellm.responses()`), and you want native Responses features.

### Backend base URLs

You can override provider base URLs (useful for OpenAI-compatible gateways / custom endpoints):

```bash
OPENAI_API_BASE=http://localhost:8001/v1
GEMINI_API_BASE=http://localhost:8002
```

The proxy passes these through to `litellm` as `api_base` when the resolved provider is `openai/*` or `gemini/*`.

## Example setups

### Basic OpenAI

```bash
LLM_PROXY_API_KEYS=sk-proxy-1
OPENAI_API_KEY=sk-your-openai-key
LLM_PROXY_DEFAULT_PROVIDER=openai
```

### OpenAI using Responses API backend

```bash
LLM_PROXY_API_KEYS=sk-proxy-1
OPENAI_API_KEY=sk-your-openai-key
LLM_PROXY_DEFAULT_PROVIDER=openai
LLM_PROXY_BACKEND_OPENAI_API_TYPE=responses
```

### Basic Gemini

```bash
LLM_PROXY_API_KEYS=sk-proxy-1
GEMINI_API_KEY=your-gemini-key
LLM_PROXY_DEFAULT_PROVIDER=gemini
```

### Custom OpenAI-compatible endpoint (local models / gateways)

If your backend speaks the OpenAI Chat Completions API, point `OPENAI_API_BASE` at it:

```bash
LLM_PROXY_API_KEYS=sk-proxy-1
OPENAI_API_BASE=http://localhost:8001/v1
OPENAI_API_KEY=dummy
LLM_PROXY_MODEL_ALIASES_JSON='{"local-llm":"openai/local-llm"}'
```

### Azure OpenAI (notes)

Azure OpenAI is not always a drop-in `OPENAI_API_BASE` replacement because the URL shape differs. The most reliable approach is to use `litellm`’s Azure support (e.g. `azure/<deployment>`) and Azure-specific environment variables. If you have an **OpenAI-compatible gateway** in front of Azure that exposes `/v1/chat/completions`, you can instead set `OPENAI_API_BASE` to that gateway URL.

## Running

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Testing

Install test dependencies:

```bash
pip install -r tests/requirements-test.txt
```

Run scenario tests (starts/stops `docker-compose` by default):

```bash
./test_scenarios.py
```

Common commands:

```bash
./test_scenarios.py --list
./test_scenarios.py basic_chat
./test_scenarios.py --backend openai:responses
./test_scenarios.py --no-docker --url http://localhost:8000
```

Coverage includes basic requests (`/v1/chat/completions`, `/v1/responses`), streaming (SSE), and format conversion between Chat/Responses APIs (both directions).

## Testing with curl

### Chat Completions

```bash
curl -sS http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-proxy-1" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'
```

### Chat Completions (streaming)

```bash
curl -N http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-proxy-1" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "stream": true,
    "messages": [{"role": "user", "content": "Stream a short poem."}]
  }'
```

### Responses API

```bash
curl -sS http://localhost:8000/v1/responses \
  -H "Authorization: Bearer sk-proxy-1" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "input": "Hello!"
  }'
```

### Responses API (streaming)

```bash
curl -N http://localhost:8000/v1/responses \
  -H "Authorization: Bearer sk-proxy-1" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o",
    "stream": true,
    "input": "Stream a short poem."
  }'
```
