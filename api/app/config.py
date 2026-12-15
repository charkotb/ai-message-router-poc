from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "AI Message Router PoC"
    app_version: str = "1.0.0"

    ollama_base_url: str = "http://ollama:11434/v1"
    ollama_model: str = "qwen2.5:3b"

    smtp_host: str = "mailhog"
    smtp_port: int = 1025
    smtp_from: str = "ai-router@example.com"

    log_level: str = "INFO"


settings = Settings()
