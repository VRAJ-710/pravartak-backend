"""
Pravartak Backend — Application Configuration
Loads all settings from environment variables with sensible defaults.
"""

from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application configuration loaded from .env file."""

    # Database
    DATABASE_URL: str = "sqlite:///./pravartak.db"

    # AI / LLM
    LLM_PROVIDER: str = "anthropic"  # "anthropic" or "openai"
    ANTHROPIC_API_KEY: Optional[str] = None

    # Frontend
    FRONTEND_URL: str = "http://localhost:5173"

    # Server
    PORT: int = 8000
    HOST: str = "0.0.0.0"

    # RAG
    VECTOR_STORE_PATH: str = "./rag/chroma_db"
    KNOWLEDGE_BASE_PATH: str = "./rag/model_training_final.xlsx"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
