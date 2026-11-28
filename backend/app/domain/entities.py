"""Доменные сущности: сеть, элементы, коммутационные аппараты, узлы нагрузки.

Модель сети — граф G = (V, E) (2.1): вершины — шины, узлы присоединения КТП, источник; ветви — линии и
трансформаторы. Отказывают все элементы, в том числе шины и КТП. Коммутационные аппараты — не ветви, а
атрибуты конца ветви (2.3): Q — выключатель, предохранитель, реклоузер (отключают ток КЗ); QS — разъединитель;
T — нормально разомкнутая перемычка.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class ElementKind(StrEnum):
    """Тип элемента сети (столбец ``type`` в elements.csv)."""

    EXT_GRID = "ext_grid"
    BUS = "bus"
    TRAFO = "trafo"
    LINE = "line"
    LOAD_NODE = "load_node"

    @property
    def is_branch(self) -> bool:
        """Ветвь графа (линия, трансформатор) — в отличие от точечных элементов (шины, КТП, источник)."""
        return self in (ElementKind.TRAFO, ElementKind.LINE)


class SwitchKind(StrEnum):
    """Вид коммутационного аппарата (2.3)."""

    BREAKER = "breaker"
    FUSE = "fuse"
    RECLOSER = "recloser"
    DISCONNECTOR = "disconnector"
    TIE = "tie"

    @property
    def is_protective(self) -> bool:
        """Аппарат класса Q: отключает ток короткого замыкания и ограничивает зону выключателей Z_Q (2.4)."""
        return self in (SwitchKind.BREAKER, SwitchKind.FUSE, SwitchKind.RECLOSER)


class SwitchPlace(StrEnum):
    """Где стоит аппарат."""

    BRANCH_END = "branch_end"  # на конце ветви (линии, трансформатора) у вершины ``vertex``
    BUS_COUPLER = "bus_coupler"  # между двумя вершинами: ``vertex`` и ``element`` (секционный выключатель)
    LOAD_TAP = "load_tap"  # между вершиной присоединения и самой КТП ``element`` (предохранитель КТП)


class LoadGroup(StrEnum):
    """Группа потребителей для суточного графика нагрузки (2.9)."""

    DOMESTIC = "быт"  # бытовые
    COMMUNAL = "кб"  # коммунально-бытовые и социальные
    RURAL = "сх"  # сельскохозяйственные и производственные


@dataclass(frozen=True)
class LineParams:
    """Параметры провода ВЛ (табл. 2.5)."""

    r0_ohm_km: float
    x0_ohm_km: float
    i_max_a: float
    wire: str = ""


@dataclass(frozen=True)
class TrafoParams:
    """Параметры трансформатора (табл. 2.5)."""

    sn_mva: float
    uk_percent: float = 0.0
    pk_kw: float = 0.0
    type_name: str = ""


@dataclass(frozen=True)
class FailureParams:
    """Индивидуальные показатели надёжности: λ, 1/год, и среднее время восстановления, ч."""

    lam_per_year: float
    t_repair_h: float


@dataclass(frozen=True)
class Element:
    """Элемент сети. Для ветви заданы вершины начала и конца (номера точечных элементов)."""

    id: int
    name: str
    kind: ElementKind
    from_vertex: int | None = None
    to_vertex: int | None = None
    normally_closed: bool = True
    length_km: float | None = None
    vn_kv: float | None = None
    bus: int | None = None  # для источника — шины, к которым он присоединён
    line: LineParams | None = None
    trafo: TrafoParams | None = None
    failure: FailureParams | None = None  # если не задано — по типу элемента
    voltage_boost_pu: float = 0.0  # вольтодобавочный трансформатор на ветви (мероприятие)


@dataclass(frozen=True)
class SwitchDevice:
    """Коммутационный аппарат на конце ветви, между шинами или перед КТП."""

    id: int
    name: str
    kind: SwitchKind
    vertex: int
    place: SwitchPlace
    element: int
    normally_closed: bool = True
    abr: bool = False  # с автоматическим вводом резерва (АВР)
    failure: FailureParams | None = None  # если не задано — по типу (только выключатели)
    q_stuck: float = 0.0  # вероятность отказа срабатывания q_s (3.5)
    t_switch_h: float | None = None  # собственное время переключения (например, пункт АВР в сети)


@dataclass(frozen=True)
class LoadPoint:
    """Узел нагрузки (КТП): число потребителей и нагрузка."""

    element: int
    feeder: str
    group: LoadGroup
    customers: int
    p_avg_mw: float
    p_peak_mw: float
    customer_type: str = ""


@dataclass(frozen=True)
class TypeReliability:
    """Показатели надёжности по типу оборудования. Для ВЛ λ — на 1 км в год."""

    kind: str
    lam_per_year: float
    t_repair_h: float


@dataclass(frozen=True)
class Network:
    """Сеть: элементы, аппараты, узлы нагрузки, показатели по типам, вершина источника."""

    name: str
    elements: tuple[Element, ...]
    switches: tuple[SwitchDevice, ...]
    load_points: tuple[LoadPoint, ...]
    type_reliability: tuple[TypeReliability, ...]
    source_vertex: int
    _by_id: dict[int, Element] = field(init=False, repr=False, compare=False)
    _sw_by_id: dict[int, SwitchDevice] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_id", {e.id: e for e in self.elements})
        object.__setattr__(self, "_sw_by_id", {s.id: s for s in self.switches})
        if len(self._by_id) != len(self.elements):
            raise ValueError("Номера элементов повторяются")
        if len(self._sw_by_id) != len(self.switches):
            raise ValueError("Номера аппаратов повторяются")

    def element(self, element_id: int) -> Element:
        return self._by_id[element_id]

    def switch(self, switch_id: int) -> SwitchDevice:
        return self._sw_by_id[switch_id]

    def has_element(self, element_id: int) -> bool:
        return element_id in self._by_id

    def load_point(self, element_id: int) -> LoadPoint:
        for lp in self.load_points:
            if lp.element == element_id:
                return lp
        raise KeyError(element_id)

    def vertex_kv(self, vertex: int) -> float | None:
        """Номинальное напряжение вершины (по точечному элементу с этим номером)."""
        e = self._by_id.get(vertex)
        return e.vn_kv if e is not None else None

    def type_rel(self, kind: str) -> TypeReliability | None:
        for t in self.type_reliability:
            if t.kind == kind:
                return t
        return None

    @property
    def total_customers(self) -> int:
        return sum(lp.customers for lp in self.load_points)
