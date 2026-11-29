"""Сборка зависимостей: подключение к БД, единица работы, кэш моделей, фоновые расчёты, сценарии."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import Engine

from app.application.calculations import Calculations
from app.application.context import ModelCache, UowFactory
from app.application.export import ExportReport
from app.application.jobs import JobRunner
from app.application.networks import GetNetwork, ImportNetwork, ListProjects, SaveNetworkVersion, SavePositions
from app.application.parameters import ParamSets
from app.application.project_data import ProjectData
from app.application.simulation import SimulateFailure
from app.infrastructure.db.uow import uow_factory
from app.infrastructure.export.workbook import MatplotlibFigures, OpenpyxlWriter


@dataclass
class Container:
    engine: Engine
    uow: UowFactory
    runner: JobRunner
    cache: ModelCache
    import_network: ImportNetwork
    list_projects: ListProjects
    get_network: GetNetwork
    save_positions: SavePositions
    save_network: SaveNetworkVersion
    param_sets: ParamSets
    project_data: ProjectData
    simulate: SimulateFailure
    calculations: Calculations
    export: ExportReport


def build_container(engine: Engine, workers: int = 2, sync_jobs: bool = False) -> Container:
    uow = uow_factory(engine)
    cache = ModelCache()
    runner = JobRunner(uow, workers=workers, sync=sync_jobs)
    return Container(engine, uow, runner, cache, ImportNetwork(uow), ListProjects(uow), GetNetwork(uow),
                     SavePositions(uow), SaveNetworkVersion(uow), ParamSets(uow), ProjectData(uow),
                     SimulateFailure(uow, cache), Calculations(uow, cache, runner),
                     ExportReport(uow, MatplotlibFigures(), OpenpyxlWriter()))


def get_container(request: Request) -> Container:
    c: Container = request.app.state.container
    return c
