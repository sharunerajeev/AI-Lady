# Configuration

Settings are managed by `app/config.py` using `pydantic-settings`. Copy `.env.example` to `.env` and adjust values as needed. Environment variables override `.env` entries (case-insensitive).

## Environment Variables

### Application

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | `AI Insurance Assistant` | Display name in FastAPI docs and health check |
| `APP_VERSION` | `1.0.0` | Version reported by `/api/v1/health` |
| `DEBUG` | `false` | Enables Uvicorn auto-reload and SQLAlchemy SQL logging |
| `HOST` | `0.0.0.0` | Bind host |
| `PORT` | `8000` | Bind port |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins (when not `*`, credentials are enabled) |

### AI Provider

| Variable | Default | Description |
|----------|---------|-------------|
| `MODEL_PROVIDER` | `fallback` | Active provider: `fallback`, `ollama`, or `azure` |
| `MAX_TOKENS` | `2000` | Maximum tokens requested from LLM providers |
| `TEMPERATURE` | `0.7` | Sampling temperature |
| `STRIP_REASONING_TAGS` | `true` | Removes `<think>...</think>` blocks from DeepSeek R1 outputs |

### Ollama (Local LLM)

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server base URL |
| `OLLAMA_MODEL` | `phi3:mini` | Model tag to invoke via `/api/generate` |

### Azure OpenAI

| Variable | Default | Description |
|----------|---------|-------------|
| `AZURE_OPENAI_API_KEY` | `""` | Azure OpenAI API key |
| `AZURE_OPENAI_ENDPOINT` | `""` | Resource endpoint URL (e.g. `https://<resource>.openai.azure.com/`) |
| `AZURE_OPENAI_API_VERSION` | `2024-02-15-preview` | API version |
| `AZURE_OPENAI_DEPLOYMENT` | `""` | Deployment name for GPT-4 / GPT-4 Turbo |
| `AZURE_DEEPSEEK_DEPLOYMENT` | `""` | Deployment name for DeepSeek R1 |
| `AZURE_MODEL_TYPE` | `gpt-4` | Active Azure model: `gpt-4`, `gpt-4-turbo`, or `deepseek-r1` |

### Database

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite+aiosqlite:///./insurance_assistant.db` | Async SQLAlchemy connection string |

## Provider Setup Examples

### 1. Fallback (Default — Zero Setup)
```env
MODEL_PROVIDER=fallback
```

### 2. Ollama (Local)
```bash
ollama pull phi3:mini
ollama serve
```
```env
MODEL_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=phi3:mini
```
Inside Docker, use `OLLAMA_BASE_URL=http://host.docker.internal:11434`.

### 3. Azure OpenAI (GPT-4)
```env
MODEL_PROVIDER=azure
AZURE_OPENAI_API_KEY=your-key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4
AZURE_MODEL_TYPE=gpt-4
```

### 4. Azure OpenAI (DeepSeek R1)
```env
MODEL_PROVIDER=azure
AZURE_OPENAI_API_KEY=your-key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_DEEPSEEK_DEPLOYMENT=deepseek-r1
AZURE_MODEL_TYPE=deepseek-r1
STRIP_REASONING_TAGS=true
```
