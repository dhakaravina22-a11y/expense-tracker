from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Expense Tracker"
    secret_key: str = "dev-secret-change-me"
    access_token_expire_minutes: int = 60 * 24 * 7
    database_url: str = f"sqlite:///{ROOT / 'expense_tracker.db'}"
    upload_dir: Path = ROOT / "uploads"
    review_reminder_days: int = 3
    transfer_window_days: int = 3
    budget_thresholds: tuple[float, ...] = (0.5, 0.8, 1.0)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    return settings
