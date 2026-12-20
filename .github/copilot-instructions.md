# AI Insurance Assistant — Coding Agent Instructions

## Overview
- Entry point: `main.py` (FastAPI app, lifespan init, CORS, static UI served at `/`).
- API routes & schemas: `app/api/routes.py`, `app/api/schemas.py`.
- Config: `app/config.py` (`pydantic-settings`, reads `.env`).
- Services:
  - `app/services/ai_service.py`: provider orchestration (`fallback`, `ollama`, `azure`), prompt injection guardrails, multi-turn recommendation flow.
  - `app/services/vector_service.py`: weighted keyword search over `data/insurance_faq.py` and `knowledge_base/**/*.json`.
  - `app/services/recommendation_service.py`: rule-based product scoring against `data/product_catalog.py`.
  - `app/services/database_service.py` + `app/models/database.py`: async SQLAlchemy 2.x + SQLite.
- Frontend: standalone HTML/CSS/JS app in `static/` calling relative `/api/v1` endpoints.

## Common Commands
- Run locally: `python main.py` (or `./start.sh`)
- Run with Docker: `docker compose up --build`
- Run tests: `pytest`
- Reload knowledge base at runtime: `POST /api/v1/admin/knowledge/reload`

## Conventions
- Preserve fallback behavior: provider errors in `AIService.get_response()` must log and fall back to FAQ-based responses rather than raising 500s.
- Keep prompt injection checks running before recommendation flow continuation.
- Use `datetime.now(timezone.utc)` (do not use deprecated `datetime.utcnow()`).
- Add or update pytest tests under `tests/` when changing endpoints, scoring logic, or search behavior.
- Never commit `.env` or local SQLite databases (`*.db`).
