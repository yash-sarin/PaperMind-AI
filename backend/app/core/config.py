from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str
    API_VERSION: str
    DEBUG: bool

    DATABASE_URL: str

    REDIS_URL: str

    QDRANT_URL: str
    QDRANT_COLLECTION: str

    EMBEDDING_MODEL: str

    OLLAMA_API_KEY: str
    OLLAMA_BASE_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()