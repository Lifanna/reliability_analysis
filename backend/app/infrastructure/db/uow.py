"""Подключение к БД и единица работы (Unit of Work) на SQLAlchemy."""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .repositories import (
    SqlCalcRunRepository,
    SqlLoadProfileRepository,
    SqlMeasureRepository,
    SqlNetworkRepository,
    SqlObservationRepository,
    SqlParamSetRepository,
)


def make_engine(url: str) -> Engine:
    if not url:
        raise RuntimeError("Не задано подключение к базе данных (DATABASE_URL в файле .env). "
                           "Запустите nastroika_bd.bat.")
    if url.startswith("sqlite"):
        kw: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url == "sqlite://":
            kw["poolclass"] = StaticPool
        eng = create_engine(url, **kw)

        @event.listens_for(eng, "connect")
        def _fk(dbapi_conn, _rec):  # type: ignore[no-untyped-def]
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return eng
    return create_engine(url, pool_pre_ping=True)


class SqlUnitOfWork:
    """Единица работы: репозитории на одной сессии; без commit изменения отменяются."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._factory = session_factory

    def __enter__(self) -> SqlUnitOfWork:
        self.session = self._factory()
        s = self.session
        self.networks = SqlNetworkRepository(s)
        self.params = SqlParamSetRepository(s)
        self.profiles = SqlLoadProfileRepository(s)
        self.observations = SqlObservationRepository(s)
        self.measures = SqlMeasureRepository(s)
        self.runs = SqlCalcRunRepository(s)
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None:
        if exc_type is not None:
            self.session.rollback()
        self.session.close()

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()


def uow_factory(engine: Engine) -> Callable[[], SqlUnitOfWork]:
    sf = sessionmaker(bind=engine, expire_on_commit=False)
    return lambda: SqlUnitOfWork(sf)
