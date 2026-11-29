"""Приложение FastAPI: REST API и раздача собранного интерфейса. Запуск: start.bat (uvicorn app.api.main:app)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine

from app.application.bootstrap import bootstrap
from app.application.context import NotFound
from app.config import Settings, get_settings
from app.infrastructure.db.migrate import upgrade
from app.infrastructure.db.uow import make_engine

from .container import build_container
from .routers import router

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, engine: Engine | None = None, sync_jobs: bool = False,
               init_db: bool = True) -> FastAPI:
    st = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        eng = engine or make_engine(st.database_url)
        if init_db:
            upgrade(eng)  # миграции Alembic
        container = build_container(eng, st.workers, sync_jobs)
        if init_db and bootstrap(container.uow, st.data_dir):
            log.info("БД заполнена данными диссертации")
        app.state.container = container
        yield
        container.runner.shutdown()

    app = FastAPI(title="Надёжность распределительных сетей до 110 кВ",
                  description="Режимно-вероятностный метод оценки надёжности (К1–К4), главы 2–3 диссертации",
                  version="0.2.0", lifespan=lifespan)

    @app.exception_handler(NotFound)
    async def not_found(_: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def bad_value(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(PermissionError)
    async def forbidden(_: Request, exc: PermissionError) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    app.include_router(router)
    index = st.frontend_dir / "index.html"
    if index.exists():  # собранный интерфейс (frontend/dist); адреса разделов открываются напрямую
        if (st.frontend_dir / "assets").exists():
            app.mount("/assets", StaticFiles(directory=st.frontend_dir / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise NotFound(f"Нет такого запроса: /{path}")
            f = (st.frontend_dir / path).resolve()
            if path and f.is_file() and st.frontend_dir.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(index)
    else:  # интерфейс ещё не собран (этап 3) — открыть описание API

        @app.get("/", include_in_schema=False)
        def root() -> RedirectResponse:
            return RedirectResponse("/docs")

    return app


app = create_app()
