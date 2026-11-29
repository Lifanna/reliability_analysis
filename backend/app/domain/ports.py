"""Интерфейсы хранилищ (репозиториев) и единицы работы. Реализация — в слое доступа к данным
(infrastructure/db); доменный слой и сценарии зависят только от этих абстракций."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from types import TracebackType
from typing import Any, Literal, Protocol

from .entities import Network
from .loads import LoadProfileSet
from .measures import Measure
from .params import MethodParams


@dataclass(frozen=True)
class ProjectInfo:
    id: int
    name: str
    description: str
    created_at: datetime


@dataclass(frozen=True)
class VersionInfo:
    id: int
    project_id: int
    number: int
    label: str
    frozen: bool
    created_at: datetime
    parent_id: int | None = None


@dataclass(frozen=True)
class Position:
    """Положение элемента или аппарата на схеме."""

    kind: Literal["element", "switch"]
    number: int
    x: float
    y: float


@dataclass(frozen=True)
class ParamSetInfo:
    id: int
    name: str
    is_dissertation: bool
    params: MethodParams


@dataclass(frozen=True)
class ObservationInfo:
    id: int
    project_id: int
    name: str
    years: float
    total: int
    by_group: dict[str, int]
    source: str = ""


@dataclass(frozen=True)
class MeasureInfo:
    id: int
    project_id: int
    measure: Measure


@dataclass
class CalcRunInfo:
    id: int
    kind: str
    status: str
    progress: float
    message: str
    input_hash: str
    network_version_id: int | None
    param_set_id: int | None
    inputs: dict[str, Any]
    result: dict[str, Any] | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_s: float | None = None
    error: str | None = None
    node_rows: list[dict[str, Any]] = field(default_factory=list)
    system_rows: list[dict[str, Any]] = field(default_factory=list)


class NetworkRepository(Protocol):
    def add_project(self, name: str, description: str = "") -> ProjectInfo: ...
    def list_projects(self) -> list[ProjectInfo]: ...
    def get_project(self, project_id: int) -> ProjectInfo | None: ...
    def find_project(self, name: str) -> ProjectInfo | None: ...
    def delete_project(self, project_id: int) -> None: ...
    def add_version(self, project_id: int, network: Network, label: str = "", parent_id: int | None = None,
                    positions: list[Position] | None = None) -> VersionInfo: ...
    def list_versions(self, project_id: int) -> list[VersionInfo]: ...
    def get_version(self, version_id: int) -> VersionInfo | None: ...
    def get_network(self, version_id: int) -> Network: ...
    def freeze(self, version_id: int) -> None: ...
    def get_positions(self, version_id: int) -> list[Position]: ...
    def save_positions(self, version_id: int, positions: list[Position]) -> None: ...


class ParamSetRepository(Protocol):
    def all(self) -> list[ParamSetInfo]: ...
    def get(self, set_id: int) -> ParamSetInfo | None: ...
    def get_dissertation(self) -> ParamSetInfo | None: ...
    def add(self, name: str, params: MethodParams, is_dissertation: bool = False) -> ParamSetInfo: ...
    def update(self, set_id: int, name: str, params: MethodParams) -> ParamSetInfo: ...
    def delete(self, set_id: int) -> None: ...


class LoadProfileRepository(Protocol):
    def get_default(self) -> LoadProfileSet | None: ...
    def add(self, profiles: LoadProfileSet, source: str = "") -> int: ...


class ObservationRepository(Protocol):
    def for_project(self, project_id: int) -> list[ObservationInfo]: ...
    def get(self, obs_id: int) -> ObservationInfo | None: ...
    def add(self, project_id: int, name: str, years: float, total: int, by_group: dict[str, int],
            source: str = "") -> ObservationInfo: ...


class MeasureRepository(Protocol):
    def for_project(self, project_id: int) -> list[MeasureInfo]: ...
    def add(self, project_id: int, measure: Measure) -> MeasureInfo: ...
    def update_cost(self, measure_id: int, quantity: float, unit_cost: float) -> MeasureInfo: ...
    def delete(self, measure_id: int) -> None: ...


class CalcRunRepository(Protocol):
    def add(self, kind: str, input_hash: str, inputs: dict[str, Any], network_version_id: int | None,
            param_set_id: int | None, app_version: str) -> CalcRunInfo: ...
    def get(self, run_id: int, with_rows: bool = False) -> CalcRunInfo | None: ...
    def find_done(self, kind: str, input_hash: str) -> CalcRunInfo | None: ...
    def recent(self, network_version_id: int | None = None, kind: str | None = None, limit: int = 50
               ) -> list[CalcRunInfo]: ...
    def set_status(self, run_id: int, status: str, progress: float | None = None, message: str | None = None
                   ) -> None: ...
    def finish(self, run_id: int, result: dict[str, Any], node_rows: list[dict[str, Any]] | None = None,
               system_rows: list[dict[str, Any]] | None = None) -> None: ...
    def fail(self, run_id: int, error: str) -> None: ...


class UnitOfWork(Protocol):
    """Единица работы: все изменения одной операции сохраняются вместе (commit) или отменяются."""

    @property
    def networks(self) -> NetworkRepository: ...
    @property
    def params(self) -> ParamSetRepository: ...
    @property
    def profiles(self) -> LoadProfileRepository: ...
    @property
    def observations(self) -> ObservationRepository: ...
    @property
    def measures(self) -> MeasureRepository: ...
    @property
    def runs(self) -> CalcRunRepository: ...

    def __enter__(self) -> UnitOfWork: ...
    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
