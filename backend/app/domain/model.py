"""Расчётная модель сети: отказы, категории C0–C3, δ и π по К1. Строится из данных и параметров, без
глобального состояния; основа для показателей узлов, К4, имитации отказа и мероприятий."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from .entities import Network
from .failures import FailureKey, FailureMode, failure_modes
from .k1_transfer import NormalRegime, normal_regime, pi_value, transfer_delta
from .k3_intensity import IntArray, lam_hourly
from .loads import LoadProfileSet, dissertation_profiles, load_curve
from .params import MethodParams, PiWeighting
from .topology import Category, FailureTopology, TopologyModel

BoolArray = NDArray[np.bool_]


@dataclass(frozen=True)
class FailureCase:
    """Один отказ: показатели, топология, δ(h) узлов C2 (перемычки, СВ вручную) и C2 (АВР)."""

    mode: FailureMode
    topo: FailureTopology
    delta_tie: Mapping[int, BoolArray] = field(default_factory=dict)
    delta_abr: Mapping[int, BoolArray] = field(default_factory=dict)
    tau_tie: Mapping[int, float] = field(default_factory=dict)  # E[τ] перевода узла, ч

    def category(self, node: int) -> Category:
        return self.topo.categories[node]

    def delta(self, node: int) -> BoolArray | None:
        c = self.topo.categories[node]
        if c is Category.C2:
            return self.delta_tie.get(node)
        if c is Category.C2_ABR:
            return self.delta_abr.get(node)
        return None


class ReliabilityModel:
    """Сеть + параметры метода → отказы и их последствия."""

    def __init__(self, network: Network, params: MethodParams, profiles: LoadProfileSet | None = None,
                 multipliers: Mapping[str, float] | None = None, weather: IntArray | None = None) -> None:
        self.network = network
        self.params = params
        self.multipliers = dict(multipliers or {})
        self.topology = TopologyModel(network)
        self.modes = failure_modes(network, params, self.multipliers)
        hy = params.hours_per_year
        self.profiles = profiles or dissertation_profiles()
        self.curves = {lp.element: load_curve(lp, self.profiles, hy) for lp in network.load_points}
        self.weather = weather
        self.normal: NormalRegime | None = (
            normal_regime(self.topology, self.curves, params) if params.check_power_flow else None)
        self.cases: dict[FailureKey, FailureCase] = {fm.key: self._case(fm) for fm in self.modes}

    def _case(self, fm: FailureMode) -> FailureCase:
        topo = self.topology.analyze(fm.key)
        hy = self.params.hours_per_year
        tie: dict[int, BoolArray] = {}
        abr: dict[int, BoolArray] = {}
        tau: dict[int, float] = {}
        cats = topo.categories
        if topo.tie_plan is not None and any(cats[n] is Category.C2 for n in topo.tie_plan.nodes):
            r = transfer_delta(self.topology, topo.tie_plan, self.curves, self.params, hy, self.normal)
            tie = {n: d for n, d in r.delta.items() if cats[n] is Category.C2}
            for n in tie:
                times = [self.network.switch(s).t_switch_h for s in topo.tie_plan.via.get(n, ())]
                tau[n] = max((t if t is not None else self.params.t_switch_h) for t in times) if times \
                    else self.params.t_switch_h
        if topo.abr_plan is not None and any(cats[n] is Category.C2_ABR for n in topo.abr_plan.nodes):
            r = transfer_delta(self.topology, topo.abr_plan, self.curves, self.params, hy, self.normal)
            abr = {n: d for n, d in r.delta.items() if cats[n] is Category.C2_ABR}
        return FailureCase(fm, topo, tie, abr, tau)

    # ------------------------------------------------------------------ π (2.14)
    def pi(self, key: FailureKey, node: int, weighting: PiWeighting | None = None) -> float:
        """π_ik; для узлов не C2 — 0."""
        d = self.cases[key].delta(node)
        if d is None:
            return 0.0
        w = None
        if (weighting or self.params.pi_weighting) is PiWeighting.INTENSITY:
            if self.weather is None:
                raise ValueError("Для весов К3 нужен погодный ряд")
            w = lam_hourly(self.cases[key].mode, self.weather, self.params)
        return pi_value(d, w)

    @property
    def node_ids(self) -> tuple[int, ...]:
        return tuple(lp.element for lp in self.network.load_points)

    def customers(self, node: int) -> int:
        return self.network.load_point(node).customers
