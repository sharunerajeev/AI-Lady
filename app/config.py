"""
Main configuration module for AI Insurance Assistant.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "AI Insurance Assistant"
    app_version: str = "1.0.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "*"

    # Model Provider Selection: "fallback", "ollama", "azure"
    model_provider: str = "fallback"

    # Ollama Settings (local)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "phi3:mini"

    # Azure OpenAI Settings (supports GPT-4 and DeepSeek R1 deployments)
    azure_openai_api_key: str = ""
    azure_openai_endpoint: str = ""
    azure_openai_deployment: str = ""  # GPT-4 deployment name
    azure_deepseek_deployment: str = ""  # DeepSeek R1 deployment name
    azure_openai_api_version: str = "2024-02-15-preview"
    azure_model_type: str = "gpt-4"  # "gpt-4", "gpt-4-turbo", or "deepseek-r1"

    # Database
    database_url: str = "sqlite+aiosqlite:///./insurance_assistant.db"

    # AI Generation Settings
    max_tokens: int = 2000
    temperature: float = 0.7
    strip_reasoning_tags: bool = True  # Remove <think> tags from DeepSeek R1 responses

    @property
    def azure_configured(self) -> bool:
        """Return True when minimum Azure OpenAI credentials and deployment are set."""
        has_deployment = bool(
            self.azure_deepseek_deployment
            if self.azure_model_type == "deepseek-r1"
            else self.azure_openai_deployment
        )
        return bool(
            self.azure_openai_api_key
            and self.azure_openai_endpoint
            and has_deployment
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["*"]


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
