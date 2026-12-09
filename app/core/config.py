from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Universal Intelligence Engine"
    environment: str = "development"
    database_url: str = "sqlite:///./uie.db"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 50

    model_config = SettingsConfigDict(env_file=".env", env_prefix="UIE_", extra="ignore")


settings = Settings()
