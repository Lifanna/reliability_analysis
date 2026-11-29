"""Мероприятия по повышению надёжности и их оценка (3.11)–(3.13).

Мероприятие — набор изменений данных сети (новый аппарат, замена вида аппарата, множитель λ, вольтодобавка,
время переключения). Эффект: ΔSAIDI и ΔR по К4; удельная эффективность E_R = ΔR/c, E_S = ΔSAIDI/c (3.11);
κ = ΔR/ΔSAIDI (3.12); программа при бюджете B — min R(x) при Σ c_j·x_j ≤ B (3.13).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from .assessment import assess
from .entities import FailureParams, Network, SwitchDevice, SwitchKind, SwitchPlace
from .failures import element_rate, switch_rate
from .k3_intensity import IntArray
from .k4_risk import K4Stats
from .params import MethodParams


@dataclass(frozen=True)
class AddSwitch:
    switch: SwitchDevice


@dataclass(frozen=True)
class ChangeSwitchKind:
    switch_id: int
    kind: SwitchKind


@dataclass(frozen=True)
class ScaleFailureRate:
    factor: float
    element: int | None = None
    switch: int | None = None


@dataclass(frozen=True)
class SetVoltageBoost:
    element: int
    boost_pu: float


@dataclass(frozen=True)
class SetSwitchTime:
    switch_id: int
    t_switch_h: float


Modification = AddSwitch | ChangeSwitchKind | ScaleFailureRate | SetVoltageBoost | SetSwitchTime


@dataclass(frozen=True)
class Measure:
    code: str
    name: str
    quantity: float
    unit_cost: float
    modifications: tuple[Modification, ...]
    unit: str = ""

    @property
    def cost(self) -> float:
        return self.quantity * self.unit_cost


def apply_measures(network: Network, measures: Sequence[Measure]) -> Network:
    """Сеть после мероприятий (исходная сеть не меняется)."""
    elements = {e.id: e for e in network.elements}
    switches = {s.id: s for s in network.switches}
    for ms in measures:
        for mod in ms.modifications:
            if isinstance(mod, AddSwitch):
                switches[mod.switch.id] = mod.switch
            elif isinstance(mod, ChangeSwitchKind):
                switches[mod.switch_id] = replace(switches[mod.switch_id], kind=mod.kind)
            elif isinstance(mod, SetSwitchTime):
                switches[mod.switch_id] = replace(switches[mod.switch_id], t_switch_h=mod.t_switch_h)
            elif isinstance(mod, SetVoltageBoost):
                elements[mod.element] = replace(elements[mod.element], voltage_boost_pu=mod.boost_pu)
            elif isinstance(mod, ScaleFailureRate):
                tmp = replace(network, elements=tuple(elements.values()), switches=tuple(switches.values()))
                if mod.element is not None:
                    rate = element_rate(tmp, mod.element)
                    if rate is not None:
                        elements[mod.element] = replace(
                            elements[mod.element], failure=FailureParams(rate[0] * mod.factor, rate[1]))
                if mod.switch is not None:
                    rate = switch_rate(tmp, mod.switch)
                    if rate is not None:
                        switches[mod.switch] = replace(
                            switches[mod.switch], failure=FailureParams(rate[0] * mod.factor, rate[1]))
    return replace(network, elements=tuple(elements.values()), switches=tuple(switches.values()))


def _sw(network: Network, kind: SwitchKind, vertex: int, element: int) -> int:
    for s in network.switches:
        if s.kind is kind and s.vertex == vertex and s.element == element:
            return s.id
    raise KeyError((kind, vertex, element))


def dissertation_measures(network: Network) -> tuple[Measure, ...]:
    """Мероприятия M1–M6 для тестового фрагмента (п. 3.4, табл. 3.12). Стоимости — как в диссертации."""
    nid = max(s.id for s in network.switches) + 1
    tie_ids = tuple(s.id for s in network.switches if s.kind is SwitchKind.TIE)
    q10 = tuple(s.id for s in network.switches
                if s.kind is SwitchKind.BREAKER and (network.vertex_kv(s.vertex) or 0) <= 20)
    return (
        Measure("M1", "Разъединители у перемычки на участках [9], [13]", 2, 1.0, (
            AddSwitch(SwitchDevice(nid, "QS у КТП-102 на [9]", SwitchKind.DISCONNECTOR, 10, SwitchPlace.BRANCH_END, 9)),
            AddSwitch(SwitchDevice(nid + 1, "QS у КТП-202 на [13]", SwitchKind.DISCONNECTOR, 14,
                                   SwitchPlace.BRANCH_END, 13)),
        )),
        Measure("M2", "Вольтодобавочный трансформатор 10 кВ на перемычке", 1, 20.0, (SetVoltageBoost(15, 0.1),)),
        Measure("M3", "Реклоузеры вместо разъединителей у КТП-101, КТП-201", 2, 10.0, (
            ChangeSwitchKind(_sw(network, SwitchKind.DISCONNECTOR, 8, 9), SwitchKind.RECLOSER),
            ChangeSwitchKind(_sw(network, SwitchKind.DISCONNECTOR, 12, 13), SwitchKind.RECLOSER),
        )),
        Measure("M4", "Пункт АВР в точке размыкания перемычки", 1, 12.0,
                tuple(SetSwitchTime(t, 0.05) for t in tie_ids)),
        Measure("M5", "Защищённый провод (ВЛЗ) на головных участках [7], [11], 9,5 км", 9.5, 4.0,
                (ScaleFailureRate(0.3, element=7), ScaleFailureRate(0.3, element=11)), unit="км"),
        Measure("M6", "Вакуумные выключатели 10 кВ", 5, 6.0, tuple(ScaleFailureRate(0.4, switch=s) for s in q10)),
    )


@dataclass(frozen=True)
class MeasureEffect:
    codes: tuple[str, ...]
    cost: float
    stats: K4Stats
    d_saidi: float
    d_r: float

    @property
    def e_s(self) -> float:
        """(3.11): E_S = ΔSAIDI / c."""
        return self.d_saidi / self.cost if self.cost else 0.0

    @property
    def e_r(self) -> float:
        """(3.11): E_R = ΔR / c."""
        return self.d_r / self.cost if self.cost else 0.0

    @property
    def kappa(self) -> float:
        """(3.12): κ = ΔR / ΔSAIDI."""
        return self.d_r / self.d_saidi if self.d_saidi else 0.0


class MeasureEvaluator:
    """Оценка мероприятий и программ по К4 при общих параметрах и погоде."""

    def __init__(self, network: Network, params: MethodParams, weather: IntArray,
                 multipliers: Mapping[str, float] | None = None) -> None:
        self.network, self.params, self.weather = network, params, weather
        self.multipliers = dict(multipliers or {})
        self.base = self._stats(())

    def _stats(self, measures: Sequence[Measure]) -> K4Stats:
        net = apply_measures(self.network, measures)
        return assess(net, self.params, self.weather, self.multipliers).k4.saidi

    def effect(self, measures: Sequence[Measure]) -> MeasureEffect:
        s = self._stats(measures)
        return MeasureEffect(tuple(m.code for m in measures), sum(m.cost for m in measures), s,
                             self.base.mean - s.mean, self.base.r - s.r)

    def best_program(self, measures: Sequence[Measure], budget: float) -> MeasureEffect:
        """(3.13): перебор сочетаний с затратами не выше бюджета, минимум R."""
        best = self.effect(())
        for k in range(1, len(measures) + 1):
            for combo in combinations(measures, k):
                if sum(m.cost for m in combo) <= budget + 1e-9:
                    e = self.effect(combo)
                    if e.stats.r < best.stats.r:
                        best = e
        return best


# ---------------------------------------------------------------- хранение изменений мероприятия
def modification_to_dict(m: Modification) -> dict[str, object]:
    if isinstance(m, AddSwitch):
        s = m.switch
        return {"type": "add_switch", "id": s.id, "name": s.name, "kind": s.kind.value, "vertex": s.vertex,
                "place": s.place.value, "element": s.element, "normally_closed": s.normally_closed, "abr": s.abr}
    if isinstance(m, ChangeSwitchKind):
        return {"type": "change_switch_kind", "switch_id": m.switch_id, "kind": m.kind.value}
    if isinstance(m, ScaleFailureRate):
        return {"type": "scale_failure_rate", "factor": m.factor, "element": m.element, "switch": m.switch}
    if isinstance(m, SetVoltageBoost):
        return {"type": "set_voltage_boost", "element": m.element, "boost_pu": m.boost_pu}
    return {"type": "set_switch_time", "switch_id": m.switch_id, "t_switch_h": m.t_switch_h}


def modification_from_dict(d: dict[str, object]) -> Modification:
    t = d["type"]

    def i(k: str) -> int:
        v = d[k]
        assert isinstance(v, int | float | str)
        return int(v)

    def f(k: str) -> float:
        v = d[k]
        assert isinstance(v, int | float | str)
        return float(v)

    def oi(k: str) -> int | None:
        return None if d.get(k) is None else i(k)

    if t == "add_switch":
        return AddSwitch(SwitchDevice(i("id"), str(d["name"]), SwitchKind(str(d["kind"])), i("vertex"),
                                      SwitchPlace(str(d["place"])), i("element"), bool(d.get("normally_closed", True)),
                                      bool(d.get("abr", False))))
    if t == "change_switch_kind":
        return ChangeSwitchKind(i("switch_id"), SwitchKind(str(d["kind"])))
    if t == "scale_failure_rate":
        return ScaleFailureRate(f("factor"), oi("element"), oi("switch"))
    if t == "set_voltage_boost":
        return SetVoltageBoost(i("element"), f("boost_pu"))
    if t == "set_switch_time":
        return SetSwitchTime(i("switch_id"), f("t_switch_h"))
    raise ValueError(f"Неизвестное изменение мероприятия: {t}")
