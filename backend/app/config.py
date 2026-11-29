"""Настройки программы из переменных окружения и файла .env (пример — .env.example). Паролей в коде нет."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = ""  # postgresql+psycopg://пользователь:пароль@localhost:5432/reliability
    test_database_url: str = ""  # отдельная база для интеграционных тестов (очищается тестами)
    data_dir: Path = ROOT / "data"
    frontend_dir: Path = ROOT / "frontend" / "dist"
    workers: int = 2  # параллельных фоновых расчётов


@lru_cache
def get_settings() -> Settings:
    return Settings()
