"""Анализ чувствительности риска R к параметрам модели («торнадо», п. 3.3, рис. 3.6)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .assessment import assess
from .entities import Network
from .k3_intensity import IntArray
from .params import MethodParams


@dataclass(frozen=True)
class Variation:
    """Нижнее и верхнее значение одного параметра: изменения параметров метода и/или множителей θ групп."""

    name: str
    low_params: Mapping[str, Any] = field(default_factory=dict)
    high_params: Mapping[str, Any] = field(default_factory=dict)
    low_theta: Mapping[str, float] = field(default_factory=dict)
    high_theta: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class SensitivityRow:
    name: str
    r_low: float
    r_high: float

    @property
    def spread(self) -> float:
        return abs(self.r_high - self.r_low)


def dissertation_variations() -> tuple[Variation, ...]:
    """Диапазоны п. 3.3 (θ — 90 % апостериорные интервалы табл. 3.7)."""
    return (
        Variation("θ ВЛ (0,07–0,49)", low_theta={"lines": 0.068}, high_theta={"lines": 0.494}),
        Variation("θ выключателей (0,15–2,17)", low_theta={"breakers": 0.152}, high_theta={"breakers": 2.167}),
        Variation("q (0,3–0,7)", {"q_bad": 0.3}, {"q_bad": 0.7}),
        Variation("m (1,5–3,0)", {"m_bad": 1.5}, {"m_bad": 3.0}),
        Variation("ν ремонта ВЛ (0,5–1,5)", {"line_repair_cv": 0.5}, {"line_repair_cv": 1.5}),
        Variation("τ, ч (0,5–2,0)", {"t_switch_h": 0.5}, {"t_switch_h": 2.0}),
        Variation("U шин 10 кВ (1,00–1,10 о.е.)", {"u_bus_pu": 1.00}, {"u_bus_pu": 1.10}),
    )


def tornado(network: Network, params: MethodParams, weather: IntArray, theta: Mapping[str, float],
            variations: Sequence[Variation]) -> tuple[float, list[SensitivityRow]]:
    """R при базовых значениях и при нижнем/верхнем значении каждого параметра."""
    base = assess(network, params, weather, theta).k4.saidi.r
    rows = []
    for v in variations:
        rs = []
        for pch, tch in ((v.low_params, v.low_theta), (v.high_params, v.high_theta)):
            th = dict(theta)
            th.update(tch)
            rs.append(assess(network, params.with_(**pch), weather, th).k4.saidi.r)
        rows.append(SensitivityRow(v.name, rs[0], rs[1]))
    return base, rows
