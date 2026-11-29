"""Роутеры REST API: приём запроса → вызов сценария → ответ. Бизнес-логики здесь нет."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.application.dto import (
    MeasureCostIn,
    MeasureOut,
    NetworkIn,
    NetworkOut,
    ObservationIn,
    ObservationOut,
    ParamSetIn,
    ParamSetOut,
    PositionIn,
    ProjectOut,
    RunIn,
    RunOut,
    SimulationIn,
    SimulationOut,
    VersionOut,
)
from app.application.serialize import APP_VERSION

from .container import Container, get_container

C = Annotated[Container, Depends(get_container)]
router = APIRouter(prefix="/api")


@router.get("/health", tags=["служебное"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": APP_VERSION}


# ------------------------------------------------------------------ проекты и сети
@router.get("/projects", response_model=list[ProjectOut], tags=["сеть"])
def projects(c: C) -> list[ProjectOut]:
    return c.list_projects()


@router.post("/projects/import", response_model=VersionOut, tags=["сеть"],
             summary="Загрузить сеть из файлов CSV/TOML (новый проект или новая версия)")
async def import_files(c: C, name: Annotated[str, Form()], files: Annotated[list[UploadFile], File()],
                       description: Annotated[str, Form()] = "") -> VersionOut:
    data = {f.filename or "": await f.read() for f in files}
    return c.import_network.from_files(data, name, description)


@router.get("/versions/{version_id}/network", response_model=NetworkOut, tags=["сеть"])
def network(c: C, version_id: int, auto_layout: bool = False) -> NetworkOut:
    return c.get_network(version_id, auto_layout)


@router.put("/versions/{version_id}/positions", tags=["сеть"], summary="Сохранить расположение вершин на схеме")
def positions(c: C, version_id: int, data: list[PositionIn]) -> dict[str, int]:
    c.save_positions(version_id, data)
    return {"saved": len(data)}


@router.post("/versions/{version_id}/network", response_model=VersionOut, tags=["сеть"],
             summary="Сохранить исправленные данные сети новой версией")
def save_network(c: C, version_id: int, data: NetworkIn) -> VersionOut:
    return c.save_network(version_id, data)


@router.get("/projects/{project_id}/measures", response_model=list[MeasureOut], tags=["мероприятия"])
def measures(c: C, project_id: int) -> list[MeasureOut]:
    return c.project_data.measures(project_id)


@router.put("/measures/{measure_id}", response_model=MeasureOut, tags=["мероприятия"],
            summary="Изменить количество и цену единицы")
def measure_cost(c: C, measure_id: int, data: MeasureCostIn) -> MeasureOut:
    return c.project_data.set_cost(measure_id, data)


@router.get("/projects/{project_id}/observations", response_model=list[ObservationOut], tags=["байес"])
def observations(c: C, project_id: int) -> list[ObservationOut]:
    return c.project_data.observations(project_id)


@router.post("/projects/{project_id}/observations", response_model=ObservationOut, tags=["байес"])
def add_observation(c: C, project_id: int, data: ObservationIn) -> ObservationOut:
    return c.project_data.add_observation(project_id, data)


# ------------------------------------------------------------------ параметры метода
@router.get("/param-sets", response_model=list[ParamSetOut], tags=["параметры"])
def param_sets(c: C) -> list[ParamSetOut]:
    return c.param_sets.list()


@router.get("/param-sets/dissertation", response_model=ParamSetOut, tags=["параметры"],
            summary="Значения диссертации")
def param_set_dissertation(c: C) -> ParamSetOut:
    return c.param_sets.dissertation()


@router.get("/param-sets/{set_id}", response_model=ParamSetOut, tags=["параметры"])
def param_set(c: C, set_id: int) -> ParamSetOut:
    return c.param_sets.get(set_id)


@router.post("/param-sets", response_model=ParamSetOut, tags=["параметры"])
def create_param_set(c: C, data: ParamSetIn) -> ParamSetOut:
    return c.param_sets.create(data)


@router.put("/param-sets/{set_id}", response_model=ParamSetOut, tags=["параметры"])
def update_param_set(c: C, set_id: int, data: ParamSetIn) -> ParamSetOut:
    return c.param_sets.update(set_id, data)


@router.delete("/param-sets/{set_id}", tags=["параметры"])
def delete_param_set(c: C, set_id: int) -> dict[str, bool]:
    c.param_sets.delete(set_id)
    return {"deleted": True}


# ------------------------------------------------------------------ имитация отказа и расчёты
@router.post("/versions/{version_id}/simulate", response_model=SimulationOut, tags=["имитация"],
             summary="Имитация отказа: защита → локализация → перевод на резерв → ремонт")
def simulate(c: C, version_id: int, data: SimulationIn) -> SimulationOut:
    return c.simulate(version_id, data)


@router.post("/runs", response_model=RunOut, tags=["расчёты"],
             summary="Запустить расчёт (показатели, К4, чувствительность, мероприятия, байес)")
def start_run(c: C, data: RunIn) -> RunOut:
    return c.calculations.start(data)


@router.get("/runs", response_model=list[RunOut], tags=["расчёты"])
def runs(c: C, version_id: int | None = None, kind: str | None = None) -> list[RunOut]:
    return c.calculations.recent(version_id, kind)


@router.get("/runs/{run_id}", response_model=RunOut, tags=["расчёты"], summary="Состояние и результат расчёта")
def run(c: C, run_id: int, full: bool = True) -> RunOut:
    return c.calculations.get(run_id, full)


@router.get("/runs/{run_id}/figures/{name}.png", tags=["выгрузка"], response_class=Response,
            summary="Рисунок PNG 300 dpi: node_u, exceedance, delta_r, forecast, tornado, transfer_map")
def figure(c: C, run_id: int, name: str, failure: str | None = None, node: int | None = None) -> Response:
    png = c.export.figure(run_id, name, failure, node)
    return Response(png, media_type="image/png",
                    headers={"Content-Disposition": f'attachment; filename="{name}_{run_id}.png"'})


@router.get("/report.xlsx", tags=["выгрузка"], response_class=Response,
            summary="Отчёт по расчётам одним файлом Excel (таблицы и рисунки); table — только одна таблица")
def report(c: C, runs: str, table: str | None = None) -> Response:
    ids = [int(x) for x in runs.split(",") if x.strip()]
    data = c.export.workbook(ids, table)
    name = "report" if table is None else "table"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}_{"_".join(map(str, ids))}.xlsx"'})


@router.get("/runs/{run_id}/tables", tags=["расчёты"], summary="Таблицы показателей узлов и сети (для сравнения)")
def run_tables(c: C, run_id: int) -> dict[str, Any]:
    nodes, system = c.calculations.node_rows(run_id)
    return {"nodes": nodes, "system": system}
