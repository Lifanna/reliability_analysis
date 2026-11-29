# Серверная часть — инструкция для разработчика

Python 3.12+ (в проекте — `.venv` в корне, Python 3.14). Docker не используется.

## Структура
- `app/domain/` — методика (К1–К4, категории C0–C3, байес, мероприятия): чистый Python + NumPy/SciPy;
- `app/application/` — сценарии и DTO; `app/infrastructure/` — БД (SQLAlchemy 2.0, Alembic), импорт CSV;
- `app/api/` — FastAPI; `alembic/` — миграции; `tests/domain` — контрольные числа (раздел 8 ТЗ), `tests/api` — API.

## Команды (из папки `backend`)
```
..\.venv\Scripts\python -m pytest              # быстрые тесты (~20 с)
..\.venv\Scripts\python -m pytest -m slow      # долгие: мероприятия, «торнадо» (~1,5 мин)
..\.venv\Scripts\python -m ruff check app tests scripts
..\.venv\Scripts\python -m mypy app
..\.venv\Scripts\python -m alembic revision --autogenerate -m "описание"   # новая миграция
..\.venv\Scripts\python -m uvicorn app.api.main:app --reload               # сервер для разработки
..\.venv\Scripts\python scripts\sverka.py [--vse]                          # сверка с диссертацией
```

## Настройки (`.env` в корне проекта, пример — `.env.example`)
`DATABASE_URL` — рабочая база PostgreSQL; `TEST_DATABASE_URL` — база для тестов API (тесты её очищают);
без `TEST_DATABASE_URL` тесты API идут на SQLite в памяти. Файл `.env` создаёт `nastroika_bd.bat`.

## Зависимости
`numpy scipy fastapi uvicorn sqlalchemy alembic psycopg[binary] pydantic-settings python-multipart`;
для разработки — `pytest httpx ruff mypy scipy-stubs`.
