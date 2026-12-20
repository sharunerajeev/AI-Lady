# Deployment

## Docker Compose

1. Create your environment file:
   ```bash
   cp .env.example .env
   ```
2. Set `MODEL_PROVIDER`, credentials (if using Azure), `DEBUG=false`, and `CORS_ORIGINS`.
3. Build and start:
   ```bash
   docker compose up --build -d
   ```
4. Verify health:
   ```bash
   curl http://localhost:8000/api/v1/health
   ```

### Volumes
- `app_storage` persists the SQLite database at `/app/storage/insurance_assistant.db`.
- `./knowledge_base` is mounted read-only into `/app/knowledge_base`. After editing JSON files, reload without restarting:
  ```bash
  curl -X POST http://localhost:8000/api/v1/admin/knowledge/reload
  ```

### Container Health Check
`docker-compose.yml` uses Python's standard library `urllib.request` to probe `http://localhost:8000/api/v1/health` every 30 seconds (no `curl` package needed in the image).

## Production Checklist

- Set `DEBUG=false` (disables auto-reload and verbose SQL query logging).
- Restrict `CORS_ORIGINS` to your actual frontend origin(s), e.g., `https://chat.example.com`.
- Keep `.env` out of version control and inject secrets via your orchestrator or secret manager.
- Put the app behind a reverse proxy (Caddy, Nginx, or cloud load balancer) for TLS termination.
- Protect or restrict `/api/v1/admin/*` endpoints before exposing the service publicly (they do not include authentication out of the box).
- If running multiple replicas or high write volume, switch `DATABASE_URL` from SQLite to PostgreSQL (e.g., `postgresql+asyncpg://...`) and add `asyncpg` to `requirements.txt`.
