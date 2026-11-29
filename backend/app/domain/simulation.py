"""Имитация отказа «что, если»: пошаговый разбор одного отказа в заданный час и погоду.

Шаги (стадии G⁽¹⁾–G⁽³⁾, п. 2.1): нормальная схема → отказ и действие защиты (зона Z_Q, сработавшие выключатели) →
АВР секционного выключателя (если есть) → локализация (участок Z_S отделён разъединителями, остальное включено
обратно, узлы C1 восстановлены) → перевод на резерв в этот час (включение перемычек, расчёт режима: напряжения,
загрузка, нарушенное ограничение; частичный перевод) → ремонт (узлы, ждущие ремонта) → нормальная схема. Для каждого
шага — положение всех аппаратов, состояние элементов и узлов. Итог по каждому узлу: категория, ожидаемая длительность
перерыва и недоотпуск при этом отказе.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from .failures import FailureKey
from .k1_transfer import NormalRegime, build_feeders, regime_ok, run_flow
from .k2_duration import e_min, ens_by_hour, survival_grid
from .k3_intensity import repair_means
from .model import ReliabilityModel
from .topology import Category, FailureTopology, TopologyModel, TransferPlan, Vertex, element_of

Look = Literal["on", "off", "fault", "zone", "restored", "reserve", "repair"]
NodeState = Literal["supplied", "off", "restored", "reserve", "momentary"]


@dataclass(frozen=True)
class RegimeSnapshot:
    """Режим после перевода в заданный час: |U| узлов схемы (о.е.), загрузка ветвей I/Iдоп, нарушения."""

    voltages: dict[int, float]  # номер элемента (шины, КТП, точки) -> U, о.е.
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
class StageState:
    """Состояние сети на шаге имитации."""

    key: str  # normal / protection / abr / localization / transfer / repair / restored
    title: str
    actions: tuple[str, ...]
    closed: dict[int, bool]  # положение всех аппаратов
    changed: tuple[int, ...]  # аппараты, переключённые на этом шаге
    elements: dict[int, Look]
    switches: dict[int, Look]
    nodes: dict[int, NodeState]
    regime: RegimeSnapshot | None = None
    regime_full: RegimeSnapshot | None = None  # режим полного перевода, если принят частичный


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
    steps: tuple[StageState, ...] = ()
    repair_h: float = 0.0  # среднее время восстановления отказавшего объекта при этой погоде, ч
    switch_h: float = 0.0  # среднее время переключений τ, ч


def _n(x: float, digits: int = 1) -> str:
    """Число с десятичной запятой."""
    return f"{x:.{digits}f}".replace(".", ",")


def short_name(name: str, n: int) -> str:
    """«Узел 2 (КТП-102)» → «КТП-102 [10]»."""
    m = re.match(r"^Узел \d+ \((.*)\)$", name)
    return f"{m.group(1) if m else name} [{n}]"


def _elements(vs: frozenset[Vertex]) -> tuple[int, ...]:
    return tuple(sorted({e for v in vs if (e := element_of(v)) is not None}))


def _snapshot(model: ReliabilityModel, plan: TransferPlan, hour: int, m: int | None = None) -> RegimeSnapshot:
    """Режим в час ``hour`` после перевода первых ``m`` участков плана (None — всех)."""
    tm, p = model.topology, model.params
    parent: dict[Vertex, tuple[Vertex, str] | None] = dict(plan.base_parent)
    parent.update(plan.parent)
    secs = plan.sections if m is None else plan.sections[:m]
    extra: set[Vertex] = set().union(*(s.vertices for s in secs)) if secs else set()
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
            if x[0] == "v" or (x[0] == "lp" and x[1] not in volt):
                volt[x[1]] = float(vm[j])
            if j and np.isfinite(f.i_max[j]):
                el = tm.edges[ekeys[j]].element
                if el is not None:
                    load[el] = float(abs(fl.i[0, j]) / f.i_max[j])
        ok &= bool(regime_ok(fd, fl, normal, p)[0])
    names = {e.id: e.name for e in model.network.elements}
    for n, u in volt.items():
        if u < p.u_min_pu:
            viol.append(f"Напряжение {short_name(names.get(n, str(n)), n)}: {_n(u, 3)} о.е. < {_n(p.u_min_pu, 2)}")
        if u > p.u_max_pu:
            viol.append(f"Напряжение {short_name(names.get(n, str(n)), n)}: {_n(u, 3)} о.е. > {_n(p.u_max_pu, 2)}")
    for e, ld in load.items():
        if ld > 1.0:
            viol.append(f"Ток участка [{e}] = {100 * ld:.0f} % Iдоп")
    return RegimeSnapshot(volt, load, tuple(viol), ok)


class _Stager:
    """Построение шагов имитации: положение аппаратов и состояние элементов на каждой стадии."""

    def __init__(self, model: ReliabilityModel, failure: FailureKey, topo: FailureTopology,
                 out: tuple[FailureKey, ...]) -> None:
        self.m = model
        self.tm: TopologyModel = model.topology
        self.net = model.network
        self.failure = failure
        self.topo = topo
        _, own_v, own_e = self.tm.failure_start(failure)
        self.out_elements: set[int] = set()
        for o in out:
            _, ov, oe = self.tm.failure_start(o)
            own_v, own_e = own_v | ov, own_e | oe
            if o[0] == "element":
                self.out_elements.add(o[1])
        self.fail_v, self.fail_e = own_v, own_e  # отказавший объект и объекты, уже находящиеся в ремонте
        out_v: frozenset[Vertex] = frozenset()
        out_e: frozenset[str] = frozenset()
        for o in out:
            _, ov, oe = self.tm.failure_start(o)
            out_v, out_e = out_v | ov, out_e | oe
        self.out_v, self.out_e = out_v, out_e
        self.failed_sw = failure[1] if failure[0] == "switch" else None
        self.normal = {s.id: s.normally_closed for s in self.net.switches}
        self.names = {s.id: s.name for s in self.net.switches}
        self.enames = {e.id: e.name for e in self.net.elements}
        self.prev: dict[int, bool] = dict(self.normal)

    def energize(self, open_sw: set[int], closed_sw: set[int], failed: bool = True) -> frozenset[Vertex]:
        """Вершины под напряжением; ``failed`` — отказавший объект выведен из работы."""
        if failed:
            return self.tm.energized(open_sw, closed_sw, self.fail_v, self.fail_e)
        return self.tm.energized(open_sw, closed_sw, self.out_v, self.out_e)

    def closed_map(self, open_sw: set[int], closed_sw: set[int], failed: bool) -> dict[int, bool]:
        c = dict(self.normal)
        for s in open_sw:
            c[s] = False
        for s in closed_sw:
            c[s] = True
        if failed and self.failed_sw is not None:
            c[self.failed_sw] = False
        return c

    def node_name(self, n: int) -> str:
        return short_name(self.enames.get(n, str(n)), n)

    def node_names(self, nodes: list[int]) -> str:
        return ", ".join(self.node_name(n) for n in nodes) or "—"

    def sw_names(self, ids: list[int] | tuple[int, ...]) -> str:
        return ", ".join(self.names[s] for s in ids) or "—"

    def stage(self, key: str, title: str, actions: list[str], open_sw: set[int], closed_sw: set[int],
              energized: frozenset[Vertex], zone: frozenset[Vertex], reserve: frozenset[Vertex],
              restored: frozenset[Vertex], node_state: dict[int, NodeState] | None = None,
              repair: bool = False, regime: RegimeSnapshot | None = None,
              regime_full: RegimeSnapshot | None = None) -> StageState:
        tm = self.tm
        failed = key not in ("normal", "restored")
        closed = self.closed_map(open_sw, closed_sw, failed)
        changed = tuple(sorted(s for s in closed if closed[s] != self.prev[s]))
        self.prev = closed
        failed_el = self.failure[1] if self.failure[0] == "element" else None
        looks: dict[int, Look] = {}
        for e in self.net.elements:
            v = tm.representative(e.id)
            lk: Look
            if e.id == failed_el and failed:
                lk = "repair" if repair else "fault"
            elif e.id in self.out_elements:
                lk = "repair"
            elif v in zone and failed:
                lk = "repair" if repair else "zone"
            elif v in energized:
                lk = "reserve" if v in reserve else "restored" if v in restored else "on"
            else:
                lk = "off"
            looks[e.id] = lk
        sw_looks: dict[int, Look] = {}
        for s in self.net.switches:
            if s.id == self.failed_sw and failed:
                sw_looks[s.id] = "repair" if repair else "fault"
                continue
            edge = tm.edges[f"S{s.id}"]
            live = edge.u in energized or edge.v in energized
            res = edge.u in reserve and edge.v in reserve
            sw_looks[s.id] = ("reserve" if res else "on") if (closed[s.id] and live) else "off"
        if node_state is None:
            node_state = {}
            for node, cv in tm.customer.items():
                if cv not in energized:
                    node_state[node] = "off"
                elif cv in reserve:
                    node_state[node] = "reserve"
                elif cv in restored:
                    node_state[node] = "restored"
                else:
                    node_state[node] = "supplied"
        return StageState(key, title, tuple(actions), closed, changed, looks, sw_looks, node_state, regime,
                          regime_full)


def _admitted_sections(plan: TransferPlan, ok_nodes: set[int]) -> int:
    """Число участков частичного перевода: до последнего участка с допущенным узлом включительно."""
    m = 0
    for j, sec in enumerate(plan.sections):
        if any(n in ok_nodes for n in sec.nodes):
            m = j + 1
    return m


def _separators(tm: TopologyModel, plan: TransferPlan, m: int) -> set[int]:
    """Аппараты, отделяющие включённые участки перевода от остальных (их надо отключить)."""
    on = set().union(*(s.vertices for s in plan.sections[:m])) if m else set()
    off = set().union(*(s.vertices for s in plan.sections[m:])) if m < len(plan.sections) else set()
    out: set[int] = set()
    for v in off:
        pv = plan.parent.get(v)
        if pv is not None and (pv[0] in on or pv[0] in plan.base_parent):
            e = tm.edges[pv[1]]
            if e.switch is not None:
                out.add(e.switch)
    return out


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
    cats = topo.categories
    tie_nodes = [n for n, c in cats.items() if c is Category.C2]
    abr_nodes = [n for n, c in cats.items() if c is Category.C2_ABR]

    # режим в этот час и допущенные к переводу узлы
    abr = _snapshot(model, topo.abr_plan, hour) if (topo.abr_plan and abr_nodes and p.check_power_flow) else None
    tie_full = _snapshot(model, topo.tie_plan, hour) if (topo.tie_plan and tie_nodes and p.check_power_flow) else None

    def admitted(node: int) -> bool:
        if not p.check_power_flow:
            return True
        if out:  # при наложении — проверка режима заново, без частичного перевода
            snap = abr if cats[node] is Category.C2_ABR else tie_full
            return bool(snap and snap.admissible)
        d = case.delta(node)
        return bool(d is not None and d[hour])

    ok_tie = {n for n in tie_nodes if admitted(n)}
    ok_abr = {n for n in abr_nodes if admitted(n)}

    nodes: dict[int, NodeOutcome] = {}
    for node, cat in cats.items():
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
            ok = node in ok_tie
            r = t_min if ok else t_d
        elif cat is Category.C2_ABR:
            ok = node in ok_abr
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

    # ---- шаги
    st = _Stager(model, failure, topo, out)
    tm = model.topology
    empty: frozenset[Vertex] = frozenset()
    steps: list[StageState] = []
    e0 = st.energize(set(), set(), failed=False)
    steps.append(st.stage("normal", "Нормальная схема", ["Все аппараты в нормальном положении."], set(), set(), e0,
                          empty, empty, empty))

    tripped = set(topo.tripped)
    e1 = st.energize(tripped, set())
    lost = [n for n, cv in tm.customer.items() if cv in e0 and cv not in e1]
    fail_name = fm.name
    a1 = [f"Отказ: {fail_name}.", f"Защита отключает: {st.sw_names(topo.tripped)}.",
          f"Без напряжения: {st.node_names(lost)}."]
    steps.append(st.stage("protection", "1. Отказ и действие защиты", a1, tripped, set(), e1, topo.zone_q, empty,
                          empty))

    abr_closed: set[int] = set()
    if abr_nodes and topo.abr_plan is not None:
        if ok_abr:
            abr_closed = set(topo.abr_plan.closed)
            e1a = st.energize(tripped, abr_closed)
            a = [f"АВР: включён {st.sw_names(sorted(abr_closed))} — за секунды.",
                 f"Питание восстановлено от резерва (кратковременный перерыв, MAIFI): {st.node_names(sorted(ok_abr))}."]
        else:
            e1a = e1
            a = ["АВР не допустим по режиму в этот час: перевод не выполняется, узлы ждут ремонта."]
            if abr:
                a += list(abr.violations)
        r1a = e1a - e1
        ns: dict[int, NodeState] = {n: ("momentary" if n in ok_abr else ("supplied" if tm.customer[n] in e1 else "off"))
              for n in tm.customer}
        steps.append(st.stage("abr", "1а. Автоматический ввод резерва", a, tripped, abr_closed, e1a, topo.zone_q,
                              r1a, empty, node_state=ns, regime=abr))

    def on_zs_boundary(sw: int) -> bool:
        e = tm.edges[f"S{sw}"]
        return (e.u in topo.zone_s) != (e.v in topo.zone_s)

    zs_boundary = {sw for sw in tripped if on_zs_boundary(sw)}
    open2 = set(topo.opened) | zs_boundary
    reclosed = sorted(tripped - zs_boundary)
    e2 = st.energize(open2, abr_closed)
    e2_nr = st.energize(open2, set())
    restored2 = e2_nr - e1
    c1 = [n for n, c in cats.items() if c is Category.C1]
    a2 = [f"Отключены для отделения повреждённого участка Z_S: {st.sw_names(sorted(set(topo.opened)))}."
          if topo.opened else "Повреждённый участок отделён выключателями защиты.",
          f"Включены обратно: {st.sw_names(reclosed)}." if reclosed else "",
          f"Восстановлено питание (C1, через τ ≈ {_n(p.t_switch_h)} ч): {st.node_names(c1)}."
          if c1 else "Узлов, восстановленных после локализации, нет."]
    steps.append(st.stage("localization", "2. Локализация", [x for x in a2 if x], open2, abr_closed, e2,
                          topo.zone_s, e2 - e2_nr, restored2))

    open3, closed3 = set(open2), set(abr_closed)
    regime = regime_full = None
    if tie_nodes and topo.tie_plan is not None:
        plan = topo.tie_plan
        m_star = _admitted_sections(plan, ok_tie)
        if m_star:
            seps = _separators(tm, plan, m_star)
            closed3 |= set(plan.closed) - seps
            open3 |= seps
            e3 = st.energize(open3, closed3)
            moved = sorted(ok_tie)
            left = sorted(set(tie_nodes) - ok_tie)
            a3 = [f"Включены: {st.sw_names(sorted(set(plan.closed) - seps))}.",
                  f"Переведены на резерв: {st.node_names(moved)}."]
            if left:
                a3.append(f"Частичный перевод: не переведены (ждут ремонта) — {st.node_names(left)}.")
                cut = sorted(seps - set(plan.closed))
                if cut:
                    a3.append(f"Отключены для частичного перевода: {st.sw_names(cut)}.")
            if p.check_power_flow:
                regime = _snapshot(model, plan, hour, m_star) if m_star < len(plan.sections) else tie_full
                regime_full = tie_full if m_star < len(plan.sections) else None
                a3.append("Режим в этот час допустим (0,9 ≤ U ≤ 1,1 о.е., I ≤ Iдоп).")
        else:
            e3 = e2
            a3 = ["Перевод на резерв в этот час недопустим по режиму (нарушены ограничения ниже); ждут ремонта: "
                  f"{st.node_names(tie_nodes)}."]
            if tie_full:
                a3 += list(tie_full.violations)
            regime = tie_full
        e3_nr = st.energize(open3, set())
        steps.append(st.stage("transfer", "3. Перевод на резерв", a3, open3, closed3, e3, topo.zone_s,
                              e3 - e3_nr, restored2, regime=regime, regime_full=regime_full))
    else:
        e3 = e2

    waiting = [n for n, o in nodes.items()
               if o.category is Category.C3 or (o.category in (Category.C2, Category.C2_ABR) and not o.transferred)]
    weather = "в непогоду" if bad_weather and fm.weather_sensitive else "при нормальной погоде"
    a4 = [f"Ремонт: {fail_name}; среднее время восстановления {_n(d_mean)} ч ({weather}).",
          f"Ждут ремонта: {st.node_names(waiting)}." if waiting else "Все узлы получают питание."]
    e4_nr = st.energize(open3, set())
    steps.append(st.stage("repair", "4. Ремонт", a4, open3, closed3, e3, topo.zone_s, e3 - e4_nr, restored2,
                          repair=True))
    steps.append(st.stage("restored", "5. Нормальная схема восстановлена",
                          ["Отказавший объект отремонтирован, аппараты возвращены в нормальное положение."],
                          set(), set(), e0, empty, empty, empty))

    return SimulationResult(failure, hour, bad_weather, topo, _elements(topo.zone_q), _elements(topo.zone_s),
                            tuple(c1), abr, tie_full, nodes, tuple(steps), d_mean, p.t_switch_h)

