"""Configuración central de la aplicación cargada desde el archivo .env (pydantic-settings)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Ruta absoluta al .env en la raíz del proyecto, para que funcione
# sin importar desde qué directorio se lance `python app/main.py`.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Servidor web local
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    # Segmento de URL "secreto" del panel de administración:
    # el admin entra por http://HOST:PORT/<ADMIN_SECRET_PATH>/
    ADMIN_SECRET_PATH: str = "admin-cambiame"

    # Embeddings — modelo local (sentence-transformers), sin API externa
    EMBEDDING_MODEL: str = "intfloat/multilingual-e5-large"
    EMBEDDING_DIMENSION: int = 1024
    EMBEDDING_DEVICE: str = "auto"  # auto | cpu | cuda

    # Supabase (Postgres + pgvector)
    SUPABASE_URL: str
    SUPABASE_KEY: str
    SUPABASE_DB_PASSWORD: str = ""

    # Groq (LLM de generación)
    GROQ_API_KEY: str
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # Chunking y RAG
    CHUNK_SIZE_TOKENS: int = 500
    CHUNK_OVERLAP_TOKENS: int = 75
    MAX_PAGE_TOKENS_BEFORE_SPLIT: int = 800
    TOP_K_RESULTS: int = 8
    SCORE_THRESHOLD: float = 0.5
    MAX_FILE_SIZE_MB: int = 20


settings = Settings()
