"""Application configuration using Pydantic Settings."""
import os
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # App settings
    APP_NAME: str = "Appian AI Doc Chat"
    APP_VERSION: str = "1.0.0"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    APP_API_KEY: str
    APP_CORS_ORIGINS: str = "*"

    # Database settings
    APP_DB_PATH: str = "./data/app.db"
    APP_CHROMA_PATH: str = "./data/chroma"

    # OpenAI settings
    OPENAI_API_KEY: str
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_EMBED_MODEL: str = "text-embedding-3-small"

    # Google Cloud Document AI settings
    GCP_PROJECT_ID: str
    DOCUMENT_AI_LOCATION: str
    DOCUMENT_AI_PROCESSOR_ID: str
    GOOGLE_APPLICATION_CREDENTIALS: str

    # Chunking settings
    CHUNK_MIN_SIZE: int = 800
    CHUNK_MAX_SIZE: int = 1200
    CHUNK_OVERLAP: int = 150

    # Timeout settings (seconds)
    DOWNLOAD_TIMEOUT: int = 120
    OPENAI_TIMEOUT: int = 60
    DOCUMENT_AI_TIMEOUT: int = 120

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    @property
    def cors_origins(self) -> List[str]:
        """Parse CORS origins from comma-separated string."""
        if self.APP_CORS_ORIGINS == "*":
            return ["*"]
        return [origin.strip() for origin in self.APP_CORS_ORIGINS.split(",")]

    def validate_google_credentials(self) -> None:
        """Validate that Google credentials file exists."""
        if not os.path.exists(self.GOOGLE_APPLICATION_CREDENTIALS):
            raise ValueError(
                f"Google credentials file not found: {self.GOOGLE_APPLICATION_CREDENTIALS}"
            )


# Global settings instance
settings = Settings()
