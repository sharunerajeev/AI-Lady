# AI Insurance Assistant

An insurance Q&A and product recommendation web application built with FastAPI, async SQLAlchemy (SQLite), and a standalone HTML/CSS/JS chat interface.

Supports three interchangeable AI providers:
- **Fallback** (default) — built-in weighted keyword matching over the FAQ and JSON knowledge base (no API key or local LLM required).
- **Ollama** — local LLM inference via Ollama's HTTP API.
- **Azure OpenAI** — cloud inference supporting GPT-4 / GPT-4 Turbo and DeepSeek R1 deployments (with optional `<think>` tag stripping).

## Features

- **Multi-provider chat API** with automatic fallback to FAQ responses if an upstream LLM fails or times out.
- **Insurance guardrails** that reject common prompt-injection patterns and redirect off-topic questions.
- **Weighted keyword knowledge base** loaded from `data/insurance_faq.py` and `knowledge_base/**/*.json`, hot-reloadable via API.
- **Guided product recommendations** for health, life, auto, and home insurance using multi-turn questionnaires and rule-based scoring.
- **Conversation persistence** in SQLite (history, ratings, user preferences, recommendation history, and feedback).
- **Standalone web UI** with light/dark theme, Markdown rendering (marked.js + DOMPurify), quick-action prompts, new-chat reset, and live health status.

## Project Structure

```text
.
├── main.py                      # FastAPI entry point, lifespan hooks, CORS, static hosting
├── requirements.txt             # Python dependencies
├── .env.example                 # Environment configuration template
├── Dockerfile                   # Container image definition
├── docker-compose.yml           # Single-service deployment with persistent DB volume
├── start.sh / start.bat         # Local dev startup scripts
├── app/
│   ├── config.py                # Pydantic settings loaded from .env
│   ├── api/
│   │   ├── routes.py            # /api/v1 REST endpoints
│   │   └── schemas.py           # Request/response Pydantic models
│   ├── models/
│   │   └── database.py          # SQLAlchemy ORM models
│   └── services/
│       ├── ai_service.py        # Provider orchestration, guardrails, recommendation flow
│       ├── vector_service.py    # Weighted keyword search over FAQs & JSON knowledge base
│       ├── recommendation_service.py # Rule-based product scoring engine
│       └── database_service.py  # Async SQLAlchemy CRUD operations
├── data/
│   ├── insurance_domain_knowledge.py # Modular system prompt sections
│   ├── insurance_faq.py         # Default baseline FAQ entries
│   └── product_catalog.py       # Product catalog and recommendation questionnaires
├── knowledge_base/              # Editable JSON knowledge files (company, products, policies)
├── static/                      # Standalone web UI (index.html, script.js, styles.css, assets/)
├── tests/                       # Pytest suite
└── docs/                        # Detailed documentation
    ├── architecture.md
    ├── configuration.md
    └── deployment.md
```

## Quick Start

### Prerequisites

- Python 3.11+
- Optional: [Ollama](https://ollama.com) (for local models) or an Azure OpenAI resource
- Optional: Docker & Docker Compose

### Option 1: Local Development

```bash
cp .env.example .env
# Edit .env if you want to switch MODEL_PROVIDER to "ollama" or "azure"

python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

python main.py
```

Or run `./start.sh` (`start.bat` on Windows), which creates `.env` and `venv` if missing.

Open:
- **Web UI:** http://localhost:8000
- **API Docs (Swagger):** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/api/v1/health

### Option 2: Docker Compose

```bash
cp .env.example .env
docker compose up --build -d
```

See [docs/deployment.md](docs/deployment.md) for production settings and volume details.

## API Overview

All endpoints are prefixed with `/api/v1`:

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Service status, active provider/model, and provider availability |
| `POST` | `/chat` | Send a message (`message`, optional `session_id` and `provider`) |
| `GET` | `/conversations/{session_id}` | Fetch conversation history (`limit`, 1–100) |
| `POST` | `/conversations/{conversation_id}/rate` | Rate a response (`rating`, 1–5) |
| `GET` | `/recommendations/{session_id}` | Fetch saved product recommendations (optional `insurance_type`, `limit`) |
| `POST` | `/recommendations/{recommendation_id}/feedback` | Record feedback (`accepted`, `rejected`, or `pending`) |
| `GET` | `/preferences/{session_id}` | Fetch saved recommendation questionnaire answers |
| `GET` | `/admin/knowledge/stats` | Count loaded knowledge base items by category and priority |
| `POST` | `/admin/knowledge/reload` | Reload JSON knowledge base files without restarting |

Example:

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is term life insurance?"}'
```

To trigger a guided product recommendation, send a message such as `"Can you recommend a health insurance plan?"`. Type `cancel` (or `stop`, `exit`, `quit`) at any step to exit the flow.

## Dependencies

| Package | Purpose |
|---------|---------|
| `fastapi` | REST API framework and static file serving |
| `uvicorn[standard]` | ASGI server |
| `pydantic` / `pydantic-settings` | Schema validation and `.env` configuration |
| `sqlalchemy` / `aiosqlite` | Async ORM and SQLite driver |
| `httpx` | Async HTTP client for Ollama and API tests |
| `openai` | Async Azure OpenAI SDK (`AsyncAzureOpenAI`) |
| `pytest` / `pytest-asyncio` | Test runner |

## Testing

```bash
pytest
```

The test suite covers configuration loading, Azure credential detection, prompt-injection detection, DeepSeek tag stripping, keyword search scoring, API endpoints in fallback mode, and all four product recommendation engines.

## Documentation

- [Architecture](docs/architecture.md) — request flow, services, data model, and guardrails
- [Configuration](docs/configuration.md) — environment variables and provider setup
- [Deployment](docs/deployment.md) — Docker Compose, security checklist, and scaling notes
- [Knowledge Base Guide](knowledge_base/README.md) — adding or updating JSON FAQ entries
