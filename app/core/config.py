from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Universal Intelligence Engine"
    environment: str = "development"
    database_url: str = "sqlite:///./data/uie.sqlite3"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 25
    ocr_enabled: bool = False
    ocr_languages: str = "ara+eng"
    ocr_dpi: int = 200
    ocr_max_pages: int = 20

    model_config = SettingsConfigDict(env_file=".env", env_prefix="UIE_", extra="ignore")


settings = Settings()
