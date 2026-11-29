"""Фоновые расчёты: очередь в отдельных потоках, прогресс и результат сохраняются в запуске расчёта (calc_run)."""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from .context import UowFactory

Progress = Callable[[float, str], None]
JobFn = Callable[[Progress], tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]]

log = logging.getLogger(__name__)


class JobRunner:
    """Выполняет расчёт ``fn(progress) -> (результат, строки узлов, строки сети)`` и записывает итог в БД.

    ``sync=True`` — выполнять сразу в вызывающем потоке (тесты).
    """

    def __init__(self, uow: UowFactory, workers: int = 2, sync: bool = False) -> None:
        self.uow = uow
        self.sync = sync
        self._pool = None if sync else ThreadPoolExecutor(max_workers=workers, thread_name_prefix="calc")
        self.futures: dict[int, Future[None]] = {}

    def _progress(self, run_id: int) -> Progress:
        def report(fraction: float, message: str) -> None:
            with self.uow() as u:
                u.runs.set_status(run_id, "running", min(max(fraction, 0.0), 0.99), message)
                u.commit()
        return report

    def _run(self, run_id: int, fn: JobFn) -> None:
        try:
            with self.uow() as u:
                u.runs.set_status(run_id, "running", 0.0, "Расчёт начат")
                u.commit()
            result, nodes, system = fn(self._progress(run_id))
            with self.uow() as u:
                u.runs.finish(run_id, result, nodes, system)
                u.commit()
        except Exception as exc:  # noqa: BLE001 — ошибка расчёта сохраняется в запуске
            log.exception("Ошибка расчёта %s", run_id)
            with self.uow() as u:
                u.runs.fail(run_id, f"{exc}\n{traceback.format_exc(limit=5)}")
                u.commit()

    def submit(self, run_id: int, fn: JobFn) -> None:
        if self._pool is None:
            self._run(run_id, fn)
            return
        self.futures[run_id] = self._pool.submit(self._run, run_id, fn)

    def shutdown(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
