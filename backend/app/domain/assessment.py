"""Оценка варианта сети: модель → показатели узлов и сети → К4 (R, SAIDI₉₀). Общая основа для мероприятий,
анализа чувствительности и прогноза."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .entities import Network
from .indices import IndicesCalculator, IndicesResult
from .k3_intensity import IntArray
from .k4_risk import K4Engine, K4Result
from .loads import LoadProfileSet
from .model import ReliabilityModel
from .params import MethodParams


@dataclass(frozen=True)
class Assessment:
    model: ReliabilityModel
    k4: K4Result
    indices: IndicesResult | None = None


def assess(network: Network, params: MethodParams, weather: IntArray, multipliers: Mapping[str, float] | None = None,
           year: int | None = None, with_indices: bool = False, profiles: LoadProfileSet | None = None
           ) -> Assessment:
    model = ReliabilityModel(network, params, profiles=profiles, multipliers=multipliers, weather=weather)
    k4 = K4Engine(model, weather).result(year=year)
    ind = IndicesCalculator(model).compute() if with_indices else None
    return Assessment(model, k4, ind)
