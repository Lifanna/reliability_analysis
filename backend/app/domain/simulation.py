"""Имитация отказа «что, если»: пошаговый разбор одного отказа в заданный час и погоду.

Шаги: (1) действие защиты — зона Z_Q, сработавшие аппараты, АВР; (2) локализация — участок Z_S, отключённые
аппараты, восстановленные узлы (C1); (3) перевод на резерв — включаемые аппараты и расчёт режима в этот час
(напряжения узлов, загрузка ветвей, нарушенное ограничение); (4) узлы, ждущие ремонта. Итог по каждому узлу:
категория, ожидаемая длительность перерыва и недоотпуск при этом отказе.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .failures import FailureKey
from .k1_transfer import NormalRegime, build_feeders, regime_ok, run_flow
from .k2_duration import e_min, ens_by_hour, survival_grid
from .k3_intensity import repair_means
from .model import ReliabilityModel
from .topology import Category, FailureTopology, TransferPlan, Vertex, element_of


@dataclass(frozen=True)
class RegimeSnapshot:
    """Режим после перевода в заданный час: |U| узлов схемы (о.е.), загрузка ветвей I/Iдоп, нарушения."""

    voltages: dict[int, float]  # номер элемента (шины, КТП) -> U, о.е.
    loadings: dict[int, float]  # номер линии -> I/Iдоп
    violations: tuple[str, ...]
    admissible: bool


@dataclass(frozen=True)
class NodeOutcome:
    node: int
    category: Category
    transferred: bool | None  # для C2 — допустим ли перевод в этот час
    expected_h: float  # ожидаемая длительность перерыва, ч (0 — кратковременный)
    ens_mwh: float


@dataclass(frozen=True)
class SimulationResult:
    failure: FailureKey
    hour: int
    bad_weather: bool
    topo: FailureTopology
    zone_q_elements: tuple[int, ...]
    zone_s_elements: tuple[int, ...]
    restored_c1: tuple[int, ...]
    abr_regime: RegimeSnapshot | None
    tie_regime: RegimeSnapshot | None
    nodes: dict[int, NodeOutcome] = field(default_factory=dict)


def _elements(vs: frozenset[Vertex]) -> tuple[int, ...]:
    return tuple(sorted({e for v in vs if (e := element_of(v)) is not None}))


def _snapshot(model: ReliabilityModel, plan: TransferPlan, hour: int) -> RegimeSnapshot:
    tm, p = model.topology, model.params
    parent: dict[Vertex, tuple[Vertex, str] | None] = dict(plan.base_parent)
    parent.update(plan.parent)
    extra = set().union(*(s.vertices for s in plan.sections))
    feeders = build_feeders(tm, parent, set(plan.base_parent) | extra, extra)
    hrs = np.array([hour])
    flows = run_flow(feeders, model.curves, p, hrs)
    normal: NormalRegime | None = None
    if model.normal is not None:
        normal = NormalRegime({k: v[hrs] for k, v in model.normal.v_pu.items()},
                              {k: v[hrs] for k, v in model.normal.i_ka.items()},
                              {k: v[hrs] for k, v in model.normal.root_ka.items()})
    volt: dict[int, float] = {}
    load: dict[int, float] = {}
    viol: list[str] = []
    ok = True
    for fd, fl in zip(feeders, flows, strict=True):
        f, order, ekeys = fd
        vm = np.abs(fl.v[0]) / f.u_nom_kv
        for j, x in enumerate(order):
            if x[0] in ("v", "lp"):
                volt[x[1]] = float(vm[j])
            if j and np.isfinite(f.i_max[j]):
                el = tm.edges[ekeys[j]].element
                if el is not None:
                    load[el] = float(abs(fl.i[0, j]) / f.i_max[j])
        ok &= bool(regime_ok(fd, fl, normal, p)[0])
    for n, u in volt.items():
        if u < p.u_min_pu:
            viol.append(f"U({n}) = {u:.3f} < {p.u_min_pu:g} о.е.")
        if u > p.u_max_pu:
            viol.append(f"U({n}) = {u:.3f} > {p.u_max_pu:g} о.е.")
    for e, ld in load.items():
        if ld > 1.0:
            viol.append(f"I[{e}] = {100 * ld:.0f} % Iдоп")
    return RegimeSnapshot(volt, load, tuple(viol), ok)


def simulate(model: ReliabilityModel, failure: FailureKey, hour: int, bad_weather: bool = False,
             out: tuple[FailureKey, ...] = ()) -> SimulationResult:
    """Разбор отказа ``failure`` в час года ``hour``; ``out`` — объекты, уже находящиеся в ремонте."""
    p = model.params
    case = model.cases.get(failure)
    if case is None:
        raise KeyError(f"Объект {failure} не отказывает в этой модели")
    topo = model.topology.analyze(failure, out=out) if out else case.topo
    fm = case.mode
    rn, rb = repair_means(fm, p)
    d_mean = rb if (bad_weather and fm.weather_sensitive) else rn

    def delta_at(node: int) -> bool | None:
        if out:  # при наложении — режим проверяется заново в этот час
            plan = topo.tie_plan if topo.categories[node] is Category.C2 else topo.abr_plan
            return None if plan is None else _snapshot(model, plan, hour).admissible
        d = case.delta(node)
        return None if d is None else bool(d[hour])

    nodes: dict[int, NodeOutcome] = {}
    for node, cat in topo.categories.items():
        tau = case.tau_tie.get(node, p.t_switch_h) if cat is Category.C2 else p.t_switch_h
        if p.deterministic_times:
            t_min, t_d = min(tau, d_mean), d_mean
        else:
            t_min, t_d = e_min(tau, p.t_switch_cv, d_mean, fm.cv), d_mean
        ok: bool | None = None
        if cat is Category.C0:
            r = 0.0
        elif cat is Category.C1:
            r = t_min
        elif cat is Category.C2:
            ok = delta_at(node)
            r = t_min if ok else t_d
        elif cat is Category.C2_ABR:
            ok = delta_at(node)
            fb = topo.abr_fallback.get(node, Category.C3)
            r = 0.0 if ok else (t_min if fb is Category.C1 else t_d)
        else:
            r = t_d
        ens = 0.0
        if r > 0:
            s_d = survival_grid(d_mean, fm.cv, p.ens_horizon_h)
            s = s_d if r == t_d else survival_grid(tau, p.t_switch_cv, p.ens_horizon_h) * s_d
            ens = float(ens_by_hour(model.curves[node], s)[hour])
        nodes[node] = NodeOutcome(node, cat, ok, r, ens)

    restored = tuple(n for n, c in topo.categories.items() if c is Category.C1)
    abr = _snapshot(model, topo.abr_plan, hour) if (topo.abr_plan and p.check_power_flow) else None
    tie = _snapshot(model, topo.tie_plan, hour) if (topo.tie_plan and p.check_power_flow) else None
    return SimulationResult(failure, hour, bad_weather, topo, _elements(topo.zone_q), _elements(topo.zone_s),
                            restored, abr, tie, nodes)
