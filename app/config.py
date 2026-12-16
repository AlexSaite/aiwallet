from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"

    YOOMONEY_TOKEN: str = ""
    YOOMONEY_CLIENT_ID: str = ""
    YOOMONEY_CLIENT_SECRET: str = ""
    YOOMONEY_REDIRECT_URI: str = ""
    YOOMONEY_SCOPE: str = "account-info operation-history operation-details payment-p2p.limit(30,40000) payment-shop.limit(30,40000)"
    TINKOFF_CLIENT_ID: str = ""
    TINKOFF_CLIENT_SECRET: str = ""
    TINKOFF_REDIRECT_URI: str = ""

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:0.5b"

    AGENT_FEE_PERCENT: float = 2.0
    AGENT_FEE_MIN_RUB: float = 10.0

    CORS_ORIGINS: str = ""
    ADMIN_USER_IDS: str = ""

    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    DEBUG: bool = False

    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def admin_user_ids(self) -> set[int]:
        ids: set[int] = set()
        for part in self.ADMIN_USER_IDS.split(","):
            part = part.strip()
            if part.isdigit():
                ids.add(int(part))
        return ids


settings = Settings()
