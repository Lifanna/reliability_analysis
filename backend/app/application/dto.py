"""DTO (Pydantic-схемы) входа и выхода прикладных сценариев и API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProjectOut(BaseModel):
    id: int
    name: str
    description: str
    created_at: datetime
    versions: list[VersionOut] = []


class VersionOut(BaseModel):
    id: int
    project_id: int
    number: int
    label: str
    frozen: bool
    created_at: datetime


class ElementOut(BaseModel):
    id: int
    name: str
    kind: str
    from_vertex: int | None
    to_vertex: int | None
    normally_closed: bool
    length_km: float | None
    vn_kv: float | None
    bus: int | None
    wire: str | None = None
    r0_ohm_km: float | None = None
    x0_ohm_km: float | None = None
    i_max_a: float | None = None
    trafo_type: str | None = None
    sn_mva: float | None = None
    lam_per_year: float | None = None  # действующая λ (индивидуальная или по типу)
    t_repair_h: float | None = None
    x: float | None = None
    y: float | None = None


class SwitchOut(BaseModel):
    id: int
    name: str
    kind: str
    vertex: int
    place: str
    element: int
    normally_closed: bool
    abr: bool
    lam_per_year: float | None = None
    t_repair_h: float | None = None
    t_switch_h: float | None = None
    x: float | None = None
    y: float | None = None


class LoadPointOut(BaseModel):
    element: int
    feeder: str
    group: str
    customers: int
    p_avg_mw: float
    p_peak_mw: float
    customer_type: str


class TypeReliabilityOut(BaseModel):
    kind: str
    lam_per_year: float
    t_repair_h: float


class NetworkOut(BaseModel):
    version: VersionOut
    name: str
    source_vertex: int
    elements: list[ElementOut]
    switches: list[SwitchOut]
    load_points: list[LoadPointOut]
    type_reliability: list[TypeReliabilityOut]


class PositionIn(BaseModel):
    kind: Literal["element", "switch"]
    number: int
    x: float
    y: float


class ParamSetOut(BaseModel):
    id: int
    name: str
    is_dissertation: bool
    params: dict[str, Any]


class ParamSetIn(BaseModel):
    name: str
    params: dict[str, Any]


class CalcInput(BaseModel):
    """Общие входные данные расчёта: набор параметров (по умолчанию — значения диссертации) и изменения к нему."""

    param_set_id: int | None = None
    params: dict[str, Any] = Field(default_factory=dict, description="изменения параметров метода к набору")
    theta: dict[str, float] = Field(default_factory=dict, description="множители θ по группам (байес)")


class FailureRef(BaseModel):
    kind: Literal["element", "switch"]
    id: int


class SimulationIn(CalcInput):
    failure: FailureRef
    month: int = Field(1, ge=1, le=12)
    day: int = Field(15, ge=1, le=31)
    hour: int = Field(18, ge=0, le=23)
    bad_weather: bool = False
    out_of_service: list[FailureRef] = Field(default_factory=list, description="объекты, уже находящиеся в ремонте")


class RunIn(CalcInput):
    kind: Literal["indices", "k4", "sensitivity", "measures", "bayes"]
    version_id: int
    options: dict[str, Any] = Field(default_factory=dict)


class RunOut(BaseModel):
    id: int
    kind: str
    status: str
    progress: float
    message: str
    network_version_id: int | None
    created_at: datetime | None = None
    duration_s: float | None = None
    error: str | None = None
    cached: bool = False
    inputs: dict[str, Any] | None = None
    result: dict[str, Any] | None = None


class MeasureOut(BaseModel):
    id: int
    code: str
    name: str
    quantity: float
    unit_cost: float
    unit: str
    cost: float
    modifications: list[dict[str, Any]]


class MeasureCostIn(BaseModel):
    quantity: float = Field(ge=0)
    unit_cost: float = Field(ge=0)


class ObservationOut(BaseModel):
    id: int
    name: str
    years: float
    total: int
    by_group: dict[str, int]
    source: str


class ObservationIn(BaseModel):
    name: str
    years: float = Field(gt=0)
    total: int = Field(ge=0)
    by_group: dict[str, int] = Field(default_factory=dict)
    source: str = ""


ProjectOut.model_rebuild()
