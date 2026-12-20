# Architecture

## High-Level Flow

```mermaid
flowchart TD
    UI["Web UI (static/)"] -->|POST /api/v1/chat| API["FastAPI Router (app/api/routes.py)"]
    API --> DB["DatabaseService (SQLite)"]
    API --> AI["AIService (app/services/ai_service.py)"]
    AI -->|1. Prompt-injection check| Guard["Guardrails"]
    AI -->|2. Active/new flow| Rec["RecommendationEngine"]
    AI -->|3. Retrieve FAQs| KB["VectorStoreService (keyword match)"]
    AI -->|4. Generate answer| Prov{"Provider"}
    Prov -->|fallback| FB["Best FAQ match"]
    Prov -->|ollama| OL["Ollama HTTP API"]
    Prov -->|azure| AZ["Azure OpenAI (GPT-4 / DeepSeek R1)"]
    KB --> Data["data/insurance_faq.py + knowledge_base/**/*.json"]
    Rec --> Cat["data/product_catalog.py"]
```

## Components

### API Layer (`main.py`, `app/api/`)
- `main.py` initializes SQLite tables and the knowledge base during FastAPI lifespan startup, configures CORS from `CORS_ORIGINS`, mounts `static/` at `/static`, and serves `static/index.html` at `/`.
- `app/api/routes.py` exposes chat, history, rating, recommendation, preference, health, and knowledge-base admin endpoints.
- `app/api/schemas.py` defines Pydantic request/response contracts.

### AI Orchestration (`app/services/ai_service.py`)
Requests to `AIService.get_response()` run through this sequence:
1. **Prompt-injection check** — rejects known injection patterns regardless of conversation state.
2. **Recommendation flow check** — continues an active multi-turn questionnaire stored in `conversation_contexts`, allows cancelling via `cancel`/`stop`/`exit`/`quit`, or starts a new flow when intent and insurance type are detected.
3. **Topic validation** — allows greetings and insurance-related queries; politely redirects off-topic questions.
4. **Knowledge retrieval** — fetches top matching FAQs from `VectorStoreService`.
5. **Generation with fallback** — routes to `fallback`, `ollama`, or `azure` (`AsyncAzureOpenAI`). Any provider exception is logged and gracefully falls back to FAQ-based answers.

### Knowledge Base Search (`app/services/vector_service.py`)
Despite the legacy class name (`VectorStoreService`), retrieval currently uses **weighted keyword matching** rather than vector embeddings—keeping runtime dependencies lightweight with no external vector DB required.

Scoring combines:
- Question word overlap (50%)
- Single-word and multi-word keyword overlap (40%)
- Answer prefix overlap (10% × 0.5)
- Phrase and priority boosts (`high` +0.15, `medium` +0.05, `low` +0.0), applied **only** when base overlap is greater than zero.

Data is loaded from `data/insurance_faq.py` plus all JSON files under `knowledge_base/` (`company_info.json`, `products/*.json`, `policies/*.json`).

### Recommendation Engine (`app/services/recommendation_service.py`)
- Reads questionnaires and products from `data/product_catalog.py` across four lines: `health_insurance`, `life_insurance`, `auto_insurance`, and `home_insurance`.
- Validates user answers (numeric min/max ranges and case-insensitive choice matching).
- Safely coerces stringified numeric inputs from chat sessions before scoring.
- Persists top 3 recommendations and user preferences to SQLite when a questionnaire completes.

### Persistence (`app/models/database.py`, `app/services/database_service.py`)
Async SQLAlchemy 2.x with four tables:
- `conversations` — user/assistant message pairs, timestamps (UTC), ratings, flow metadata.
- `conversation_contexts` — per-session multi-turn questionnaire state.
- `user_preferences` — completed questionnaire answers stored as JSON.
- `recommendations` — generated product matches, scores, reasons, and user feedback.

## Frontend (`static/`)
Standalone single-page chat UI using vanilla HTML/CSS/JS, Google Material Icons, `marked.js` for bot Markdown rendering, and `DOMPurify` for sanitization. User messages are rendered strictly as plain text. All API requests use the relative `/api/v1` base URL.

## Upgrading to Semantic Search (Future)
To swap keyword matching for vector embeddings later:
1. Add an embedding client (e.g., Azure OpenAI embeddings or a local model) and vector index (e.g., `pgvector` or Qdrant).
2. Keep `VectorStoreService.search_similar(query, n_results)` returning the same list of `{question, answer, category, similarity_score}` dicts so `AIService` requires no changes.
