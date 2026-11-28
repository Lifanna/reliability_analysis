"""Показатели узлов и сети: λ, U, r (2.8), (2.19), Кр (2.22)–(2.23), ENS (2.20)–(2.21), IEEE 1366
(SAIFI, SAIDI, CAIDI, ASAI, ENS, MAIFI).

Три варианта: U⁰ — резерв не работает (π ≡ 0), U — по режиму (π по К1), U¹ — идеальный резерв (π ≡ 1).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from .failures import FailureKey
from .k2_duration import e_min, ens_by_hour, survival_grid
from .model import FailureCase, ReliabilityModel
from .topology import Category


class Variant(StrEnum):
    PI0 = "U0"  # π ≡ 0
    FACT = "U"  # по режиму
    PI1 = "U1"  # π ≡ 1


@dataclass(frozen=True)
class NodeIndices:
    node: int
    lam: float  # 1/год
    u_h: float  # ч/год
    r_h: float  # ч
    maifi: float  # 1/год
    ens_mwh: float | None  # по (2.20)–(2.21), МВт·ч/год
    ens_classic_mwh: float  # U·P_ср


@dataclass(frozen=True)
class SystemIndices:
    saifi: float
    saidi: float
    caidi: float
    asai: float
    maifi: float
    ens_mwh: float | None
    ens_classic_mwh: float


@dataclass(frozen=True)
class FailureNodeRow:
    """Строка таблицы «отказ × узел»: категория, π, ожидаемая длительность перерыва r_ik (2.8)."""

    failure: FailureKey
    failure_name: str
    node: int
    category: Category
    pi: float
    r_h: float
    lam: float


@dataclass(frozen=True)
class IndicesResult:
    nodes: dict[Variant, dict[int, NodeIndices]]
    system: dict[Variant, SystemIndices]
    kr_node: dict[int, float | None]
    kr_system: float | None
    kr_ens_node: dict[int, float | None]
    kr_ens_system: float | None
    rows: tuple[FailureNodeRow, ...]


def _kr(u0: float, u: float, u1: float) -> float | None:
    """(2.22): Кр = (U⁰ − U)/(U⁰ − U¹)."""
    den = u0 - u1
    return (u0 - u) / den if den > 1e-9 else None


class IndicesCalculator:
    """Показатели по модели сети (без К4)."""

    def __init__(self, model: ReliabilityModel, with_ens: bool = True) -> None:
        self.m = model
        self.p = model.params
        self.with_ens = with_ens and not model.params.deterministic_times

    # ---------------------------------------------------------------- длительности (2.8)
    def _times(self, case: FailureCase, tau_mean: float) -> tuple[float, float]:
        """(E[min(τ, D)], E[D]) — либо постоянные τ и r̄ (классический расчёт)."""
        fm = case.mode
        if self.p.deterministic_times:
            return tau_mean, fm.t_repair_h
        return e_min(tau_mean, self.p.t_switch_cv, fm.t_repair_h, fm.cv), fm.t_repair_h

    def contribution(self, case: FailureCase, node: int, pi: float) -> tuple[float, float, float]:
        """Вклад отказа в (λ_i, U_i, MAIFI_i) узла при вероятности перевода π."""
        c = case.category(node)
        lam = case.mode.lam
        cnt = self.p.count_switching_in_lambda
        if c is Category.C0:
            return 0.0, 0.0, 0.0
        if c is Category.C1:
            t, _ = self._times(case, self.p.t_switch_h)
            return (lam if cnt else 0.0), lam * t, 0.0
        if c is Category.C2:
            t, d = self._times(case, case.tau_tie.get(node, self.p.t_switch_h))
            lam_i = lam if cnt else lam * (1 - pi)
            return lam_i, lam * (pi * t + (1 - pi) * d), 0.0
        if c is Category.C2_ABR:  # кратковременный при допустимом переводе, иначе — как запасной вариант
            fb = case.topo.abr_fallback.get(node, Category.C3)
            t, d = self._times(case, self.p.t_switch_h)
            r_fb = t if fb is Category.C1 else d
            return lam * (1 - pi), lam * (1 - pi) * r_fb, lam * pi
        _, d = self._times(case, self.p.t_switch_h)
        return lam, lam * d, 0.0

    def _pi(self, case: FailureCase, node: int, variant: Variant) -> float:
        if variant is Variant.PI0:
            return 0.0
        if variant is Variant.PI1:
            return 1.0
        return self.m.pi(case.mode.key, node)

    # ---------------------------------------------------------------- недоотпуск (2.20)–(2.21)
    def _ens(self, node: int, variant: Variant) -> float:
        p = self.p
        hy = p.hours_per_year
        curve = self.m.curves[node]
        tot = 0.0
        for case in self.m.cases.values():
            c = case.category(node)
            if c is Category.C0:
                continue
            fm = case.mode
            w = fm.lam / hy  # равные веса часов (как в табл. 2.8)
            s_d = survival_grid(fm.t_repair_h, fm.cv, p.ens_horizon_h)
            e_d = ens_by_hour(curve, s_d)
            if c is Category.C3:
                tot += w * e_d.sum()
                continue
            tau = case.tau_tie.get(node, p.t_switch_h) if c is Category.C2 else p.t_switch_h
            s_t = survival_grid(tau, p.t_switch_cv, p.ens_horizon_h) * s_d
            e_t = ens_by_hour(curve, s_t)
            if c is Category.C1:
                tot += w * e_t.sum()
                continue
            if variant is Variant.PI0:
                d = np.zeros(hy)
            elif variant is Variant.PI1:
                d = np.ones(hy)
            else:
                dd = case.delta(node)
                d = dd.astype(float) if dd is not None else np.zeros(hy)
            if c is Category.C2:
                tot += w * float((d * e_t + (1 - d) * e_d).sum())
            else:  # C2 (АВР): при допустимом переводе — без недоотпуска
                fb = case.topo.abr_fallback.get(node, Category.C3)
                tot += w * float(((1 - d) * (e_t if fb is Category.C1 else e_d)).sum())
        return tot

    # ---------------------------------------------------------------- итог
    def compute(self) -> IndicesResult:
        m, p = self.m, self.p
        nodes: dict[Variant, dict[int, NodeIndices]] = {}
        system: dict[Variant, SystemIndices] = {}
        rows: list[FailureNodeRow] = []
        n_tot = m.network.total_customers
        for var in Variant:
            per: dict[int, NodeIndices] = {}
            for node in m.node_ids:
                lam_i = u_i = maifi = 0.0
                for case in m.cases.values():
                    pi = self._pi(case, node, var)
                    dl, du, dm = self.contribution(case, node, pi)
                    lam_i += dl
                    u_i += du
                    maifi += dm
                    if var is Variant.FACT and case.category(node) is not Category.C0:
                        r = du / case.mode.lam if case.mode.lam > 0 else 0.0
                        rows.append(FailureNodeRow(case.mode.key, case.mode.name, node, case.category(node),
                                                   pi, r, case.mode.lam))
                lp = m.network.load_point(node)
                ens = self._ens(node, var) if self.with_ens else None
                per[node] = NodeIndices(node, lam_i, u_i, u_i / lam_i if lam_i > 0 else 0.0, maifi, ens,
                                        u_i * lp.p_avg_mw)
            nodes[var] = per
            saifi = sum(per[n].lam * m.customers(n) for n in per) / n_tot
            saidi = sum(per[n].u_h * m.customers(n) for n in per) / n_tot
            system[var] = SystemIndices(
                saifi=saifi, saidi=saidi, caidi=saidi / saifi if saifi > 0 else 0.0,
                asai=1 - saidi / p.hours_per_year,
                maifi=sum(per[n].maifi * m.customers(n) for n in per) / n_tot,
                ens_mwh=sum(x.ens_mwh for x in per.values() if x.ens_mwh is not None) if self.with_ens else None,
                ens_classic_mwh=sum(x.ens_classic_mwh for x in per.values()),
            )
        u0, u, u1 = nodes[Variant.PI0], nodes[Variant.FACT], nodes[Variant.PI1]
        kr_node = {n: _kr(u0[n].u_h, u[n].u_h, u1[n].u_h) for n in u}
        kr_ens: dict[int, float | None] = {}
        for n in u:
            e0, e, e1 = u0[n].ens_mwh, u[n].ens_mwh, u1[n].ens_mwh
            kr_ens[n] = _kr(e0, e, e1) if e0 is not None and e is not None and e1 is not None else None
        s0, s, s1 = system[Variant.PI0], system[Variant.FACT], system[Variant.PI1]
        kr_ens_sys = (_kr(s0.ens_mwh, s.ens_mwh, s1.ens_mwh)
                      if s0.ens_mwh is not None and s.ens_mwh is not None and s1.ens_mwh is not None else None)
        return IndicesResult(nodes, system, kr_node, _kr(s0.saidi, s.saidi, s1.saidi), kr_ens, kr_ens_sys,
                             tuple(rows))
