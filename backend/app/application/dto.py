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


class ElementData(BaseModel):
    """Элемент сети: данные для редактирования (индивидуальные λ и r — если не по типу)."""

    id: int
    name: str
    kind: Literal["ext_grid", "bus", "trafo", "line", "load_node"]
    from_vertex: int | None = None
    to_vertex: int | None = None
    normally_closed: bool = True
    length_km: float | None = Field(None, ge=0)
    vn_kv: float | None = Field(None, gt=0)
    bus: int | None = None
    wire: str | None = None
    r0_ohm_km: float | None = Field(None, ge=0)
    x0_ohm_km: float | None = Field(None, ge=0)
    i_max_a: float | None = Field(None, gt=0)
    trafo_type: str | None = None
    sn_mva: float | None = Field(None, gt=0)
    uk_percent: float | None = Field(None, ge=0)
    pk_kw: float | None = Field(None, ge=0)
    own_lam_per_year: float | None = Field(None, ge=0, description="индивидуальная λ, 1/год (иначе — по типу)")
    own_t_repair_h: float | None = Field(None, gt=0, description="индивидуальное время восстановления, ч")
    voltage_boost_pu: float = 0.0


class ElementOut(ElementData):
    lam_per_year: float | None = None  # действующая λ (индивидуальная или по типу)
    t_repair_h: float | None = None


class SwitchData(BaseModel):
    id: int
    name: str
    kind: Literal["breaker", "fuse", "recloser", "disconnector", "tie"]
    vertex: int
    place: Literal["branch_end", "bus_coupler", "load_tap"]
    element: int
    normally_closed: bool = True
    abr: bool = False
    own_lam_per_year: float | None = Field(None, ge=0)
    own_t_repair_h: float | None = Field(None, gt=0)
    q_stuck: float = Field(0.0, ge=0, le=1)
    t_switch_h: float | None = Field(None, gt=0)


class SwitchOut(SwitchData):
    lam_per_year: float | None = None  # λ как отказывающего элемента (выключатели, глава 3)
    t_repair_h: float | None = None


class LoadPointData(BaseModel):
    element: int
    feeder: str = ""
    group: Literal["быт", "кб", "сх"]
    customers: int = Field(ge=0)
    p_avg_mw: float = Field(ge=0)
    p_peak_mw: float = Field(ge=0)
    customer_type: str = ""


LoadPointOut = LoadPointData


class TypeReliabilityData(BaseModel):
    kind: str
    lam_per_year: float = Field(ge=0)
    t_repair_h: float = Field(gt=0)


TypeReliabilityOut = TypeReliabilityData


class VertexOut(BaseModel):
    """Вершина схемы и её положение (сохранённое или автоматическое)."""

    id: int
    kind: str  # ext_grid / bus / load_node / junction (точка отпайки без своего элемента)
    name: str
    vn_kv: float | None
    x: float
    y: float
    bar: bool = False  # шины подстанции — рисуются полосой


class NetworkOut(BaseModel):
    version: VersionOut
    name: str
    source_vertex: int
    elements: list[ElementOut]
    switches: list[SwitchOut]
    load_points: list[LoadPointOut]
    type_reliability: list[TypeReliabilityOut]
    vertices: list[VertexOut]
    layout_saved: bool


class NetworkIn(BaseModel):
    """Исправленные данные сети — сохраняются новой версией."""

    label: str = "изменено в интерфейсе"
    name: str
    source_vertex: int
    elements: list[ElementData]
    switches: list[SwitchData]
    load_points: list[LoadPointData]
    type_reliability: list[TypeReliabilityData]


class PositionIn(BaseModel):
    vertex: int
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


class RegimeOut(BaseModel):
    """Режим в заданный час: напряжения вершин, о.е.; загрузка линий I/Iдоп; нарушенные ограничения."""

    voltages: dict[str, float]
    loadings: dict[str, float]
    violations: list[str]
    admissible: bool


class StepOut(BaseModel):
    """Шаг имитации: положение аппаратов, состояние элементов (on/off/fault/zone/restored/reserve/repair),
    состояние узлов (supplied/off/restored/reserve/momentary), режим на шаге перевода."""

    key: str
    title: str
    actions: list[str]
    closed: dict[str, bool]
    changed: list[int]
    elements: dict[str, str]
    switches: dict[str, str]
    nodes: dict[str, str]
    regime: RegimeOut | None = None
    regime_full: RegimeOut | None = None


class NodeResultOut(BaseModel):
    node: int
    name: str
    category: str
    transferred: bool | None
    expected_h: float
    ens_mwh: float
    customers: int


class SimTotalsOut(BaseModel):
    customers_interrupted: int
    customer_hours: float
    saidi_contribution_h: float
    ens_mwh: float
    momentary_nodes: list[int]


class SimulationOut(BaseModel):
    failure: str
    failure_name: str
    month: int
    day: int
    hour: int
    hour_of_year: int
    bad_weather: bool
    out_of_service: list[str]
    repair_h: float
    switch_h: float
    zone_q: list[int]
    zone_s: list[int]
    steps: list[StepOut]
    nodes: list[NodeResultOut]
    totals: SimTotalsOut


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
