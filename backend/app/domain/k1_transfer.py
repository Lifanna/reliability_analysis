"""К1 — режимная допустимость перевода на резерв (2.12)–(2.14).

Для каждого отказа с узлами C2 и каждого часа года считается режим схемы после перевода. Частичный перевод —
по участкам между аппаратами, начиная с ближайшего к точке подключения резерва: берётся наибольшее допустимое
число участков. δ_ik(h) = 1, если узел i переведён в час h (2.13); π_ik — взвешенное среднее δ (2.14).

Нарушением считается выход за пределы, которого нет в нормальном режиме в тот же час, или его усиление
(допущение программы: нормальный режим считается допустимым, как и для узлов C0/C1). Для перевода по перемычке
это совпадает с проверкой всего пути резервного питания (glava2.py): добавочная нагрузка ухудшает режим
всех узлов пути. Для перевода через СВ подстанции режим фидеров не меняется (шины держит РПН) — проверяется
загрузка оставшегося трансформатора.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .entities import ElementKind
from .params import MethodParams
from .powerflow import FlowResult, RadialFeeder, sweep
from .topology import TopologyModel, TransferPlan, Vertex

BoolArray = NDArray[np.bool_]
Parents = Mapping[Vertex, tuple[Vertex, str] | None]


def _slack_of(tm: TopologyModel, parent: Parents, v: Vertex, memo: dict[Vertex, Vertex]) -> Vertex:
    """Шины ЦП, от которых питается вершина: вывод НН ближайшего трансформатора выше по схеме, иначе источник."""
    path: list[Vertex] = []
    x = v
    res: Vertex | None = None
    while True:
        if x in memo:
            res = memo[x]
            break
        path.append(x)
        p = parent.get(x)
        if p is None:
            res = x
            break
        e = tm.edges[p[1]]
        if e.kind == "elem" and e.element is not None and tm.network.element(e.element).kind is ElementKind.TRAFO:
            res = x
            break
        x = p[0]
    for y in path:
        memo[y] = res
    return res


Feeder = tuple[RadialFeeder, list[Vertex], list[str]]


def build_feeders(tm: TopologyModel, parent: Parents, energized: set[Vertex], focus: set[Vertex],
                  ) -> list[Feeder]:
    """Радиальные схемы (от шин ЦП) всех питающих центров, к которым относятся вершины ``focus``."""
    memo: dict[Vertex, Vertex] = {}
    slacks = {_slack_of(tm, parent, v, memo) for v in focus}
    groups: dict[Vertex, list[Vertex]] = {s: [] for s in slacks}
    for v in energized:
        s = _slack_of(tm, parent, v, memo)
        if s in groups:
            groups[s].append(v)
    out: list[Feeder] = []
    net = tm.network
    for s, vs in groups.items():
        depth: dict[Vertex, int] = {s: 0}

        def dep(x: Vertex, s: Vertex = s, depth: dict[Vertex, int] = depth) -> int:
            if x in depth:
                return depth[x]
            p = parent[x]
            assert p is not None
            d = dep(p[0]) + 1
            depth[x] = d
            return d

        order = sorted(vs, key=dep)
        idx = {v: j for j, v in enumerate(order)}
        n = len(order)
        par = np.full(n, -1, dtype=np.int64)
        z = np.zeros(n, dtype=np.complex128)
        imax = np.full(n, np.inf)
        gain = np.ones(n)
        ekeys = [""] * n
        for v in order[1:]:
            p = parent[v]
            assert p is not None
            par[idx[v]] = idx[p[0]]
            ekeys[idx[v]] = p[1]
            e = tm.edges[p[1]]
            if e.kind == "elem" and e.element is not None:
                el = net.element(e.element)
                if el.kind is ElementKind.LINE:
                    if el.line is None or el.length_km is None:
                        raise ValueError(
                            f"Для расчёта режима (К1) нужны параметры провода линии [{el.id}] (r₀, x₀, Iдоп). Задайте "
                            "их в «Исходных данных» или выберите набор параметров без проверки режима (например, "
                            "«RBTS Bus 2: классический расчёт»)")
                    z[idx[v]] = complex(el.line.r0_ohm_km, el.line.x0_ohm_km) * el.length_km
                    imax[idx[v]] = el.line.i_max_a / 1000.0
                    gain[idx[v]] = 1.0 + el.voltage_boost_pu
        bus = s[-1]  # вывод НН трансформатора ("e", ТР, шины) или вершина ("v", шины)
        u_nom = net.vertex_kv(bus)
        if u_nom is None:
            raise ValueError(f"Не задано номинальное напряжение шин {bus}")
        root_imax = float("inf")
        if s[0] == "e":
            tr = net.element(s[1])
            if tr.trafo is not None and tr.trafo.sn_mva > 0:
                root_imax = tr.trafo.sn_mva / (np.sqrt(3.0) * u_nom)
        loads = {idx[cv]: node for node, cv in tm.customer.items() if cv in idx}
        out.append((RadialFeeder(par, z, imax, gain, loads, u_nom, root_imax,
                                 tuple(str(v) for v in order)), order, ekeys))
    return out


def run_flow(feeders: list[Feeder], curves: Mapping[int, NDArray[np.float64]], params: MethodParams,
             hours: NDArray[np.int64] | None = None) -> list[FlowResult]:
    """Режим для всех часов года (или выбранных ``hours``)."""
    tg = np.tan(np.arccos(params.cos_phi))
    out = []
    for f, _, _ in feeders:
        h = next(iter(curves.values())).shape[0] if hours is None else hours.shape[0]
        s = np.zeros((h, f.size), dtype=np.complex128)
        for j, node in f.loads.items():
            p = curves[node] if hours is None else curves[node][hours]
            s[:, j] = p * (1 + 1j * tg)
        out.append(sweep(f, s, params.u_bus_pu * f.u_nom_kv, params.pf_iterations))
    return out


@dataclass(frozen=True)
class NormalRegime:
    """Нормальный режим: |U| узлов, о.е., и |I| ветвей, кА, по часам — база для сравнения при переводе."""

    v_pu: dict[Vertex, NDArray[np.float64]]
    i_ka: dict[str, NDArray[np.float64]]
    root_ka: dict[Vertex, NDArray[np.float64]]


def normal_regime(tm: TopologyModel, curves: Mapping[int, NDArray[np.float64]], params: MethodParams
                  ) -> NormalRegime:
    tree = tm.supplied_tree(frozenset(), frozenset())
    focus = {cv for n, cv in tm.customer.items() if cv in tree}
    feeders = build_feeders(tm, tree, set(tree), focus)
    v: dict[Vertex, NDArray[np.float64]] = {}
    i: dict[str, NDArray[np.float64]] = {}
    root: dict[Vertex, NDArray[np.float64]] = {}
    for (f, order, ekeys), fl in zip(feeders, run_flow(feeders, curves, params), strict=True):
        vm = np.abs(fl.v) / f.u_nom_kv
        im = np.abs(fl.i)
        for j, x in enumerate(order):
            v[x] = vm[:, j]
            if j:
                i[ekeys[j]] = im[:, j]
        root[order[0]] = im[:, 0]
    return NormalRegime(v, i, root)


def regime_ok(feeder: Feeder, flow: FlowResult, normal: NormalRegime | None, params: MethodParams
              ) -> NDArray[np.bool_]:
    """Допустим ли режим после перевода в каждый час: нет новых или усиленных нарушений (2.12)."""
    f, order, ekeys = feeder
    hours = flow.v.shape[0]
    vm = np.abs(flow.v) / f.u_nom_kv
    im = np.abs(flow.i)
    eps = 1e-9

    def base_v(x: Vertex) -> NDArray[np.float64] | None:
        return None if normal is None else normal.v_pu.get(x)

    ok = np.ones(hours, dtype=bool)
    for j in range(1, f.size):
        u = vm[:, j]
        b = base_v(order[j])
        low = u < params.u_min_pu
        high = u > params.u_max_pu
        if b is not None:
            low &= u < b - eps
            high &= u > b + eps
        ok &= ~(low | high)
        if np.isfinite(f.i_max[j]):
            over = im[:, j] > f.i_max[j]
            bi = None if normal is None else normal.i_ka.get(ekeys[j])
            if bi is not None:
                over &= im[:, j] > bi + eps
            ok &= ~over
    if np.isfinite(f.root_i_max):
        over = im[:, 0] > f.root_i_max
        br = None if normal is None else normal.root_ka.get(order[0])
        if br is not None:
            over &= im[:, 0] > br + eps
        ok &= ~over
    return ok


@dataclass(frozen=True)
class TransferResult:
    """δ_ik(h) узлов перевода и число включённых участков по часам."""

    delta: dict[int, BoolArray]
    m_star: NDArray[np.int64]


def transfer_delta(tm: TopologyModel, plan: TransferPlan, curves: Mapping[int, NDArray[np.float64]],
                   params: MethodParams, hours_per_year: int, normal: NormalRegime | None = None
                   ) -> TransferResult:
    """δ_ik(h) по (2.13) с частичным переводом."""
    m_total = len(plan.sections)
    if not params.check_power_flow:
        return TransferResult({n: np.ones(hours_per_year, dtype=bool) for n in plan.nodes},
                              np.full(hours_per_year, m_total, dtype=np.int64))
    parent: dict[Vertex, tuple[Vertex, str] | None] = dict(plan.base_parent)
    parent.update(plan.parent)
    base = set(plan.base_parent)
    prefixes = range(1, m_total + 1) if plan.partial else [m_total]
    m_star = np.zeros(hours_per_year, dtype=np.int64)
    last_ok: NDArray[np.bool_] | None = None
    for m in prefixes:
        added = plan.sections[m - 1]
        if m > 1 and not added.nodes and last_ok is not None:  # участок без нагрузки не меняет режим
            ok = last_ok
        else:
            extra = set().union(*(s.vertices for s in plan.sections[:m]))
            feeders = build_feeders(tm, parent, base | extra, extra)
            ok = np.ones(hours_per_year, dtype=bool)
            for fd, fl in zip(feeders, run_flow(feeders, curves, params), strict=True):
                ok &= regime_ok(fd, fl, normal, params)
        m_star = np.where(ok, m, m_star)  # наибольшее допустимое m
        last_ok = ok
    delta: dict[int, BoolArray] = {}
    for j, sec in enumerate(plan.sections):
        for n in sec.nodes:
            delta[n] = m_star > j
    return TransferResult(delta, m_star)


def pi_value(delta: BoolArray, weights: NDArray[np.float64] | None = None) -> float:
    """(2.14): π_ik = Σ w(h)·δ_ik(h) / Σ w(h); при ``weights`` = None — равные веса."""
    if weights is None:
        return float(delta.mean())
    w = weights.reshape(-1, delta.shape[0])
    return float((w * delta).sum() / w.sum())
