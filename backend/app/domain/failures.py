"""Отказывающие объекты сети и их показатели: λ, среднее время восстановления, ν, чувствительность к погоде."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from .entities import ElementKind, Network, SwitchKind
from .params import MethodParams

FailureKey = tuple[Literal["element", "switch"], int]
"""Отказ элемента ("element", номер) или коммутационного аппарата ("switch", номер)."""

# Группы для байесовского уточнения (3.6): λ_k = θ_g · λ_k(лит)
GROUP_LINES = "lines"
GROUP_BREAKERS = "breakers"
GROUP_TRAFOS = "trafos"
GROUP_OTHER = "other"
GROUP_LABELS: dict[str, str] = {
    GROUP_LINES: "ВЛ",
    GROUP_BREAKERS: "Выключатели",
    GROUP_TRAFOS: "Трансформаторы",
    GROUP_OTHER: "Прочие (шины, источник, КТП)",
}


@dataclass(frozen=True)
class FailureMode:
    """Отказ одного объекта: средняя частота λ̄, 1/год; E[D], ч; ν(D); влияет ли погода (только ВЛ)."""

    key: FailureKey
    name: str
    kind: str  # тип оборудования: line, trafo, bus, ext_grid, load_node, breaker
    lam: float
    t_repair_h: float
    cv: float
    weather_sensitive: bool
    group: str | None


def failure_modes(
    network: Network, params: MethodParams, multipliers: Mapping[str, float] | None = None
) -> tuple[FailureMode, ...]:
    """Перечень отказов сети. ``multipliers`` — множители θ_g по группам (3.6).

    Нормально отключённые элементы (резервные перемычки) в группы наблюдений не входят: их отказ не вызывает
    отключения потребителей и не попадает в статистику отключений (допущение, как в табл. 3.7).
    """
    mult = dict(multipliers or {})
    out: list[FailureMode] = []
    for e in network.elements:
        if e.failure is not None:
            lam, r = e.failure.lam_per_year, e.failure.t_repair_h
        else:
            t = network.type_rel(e.kind.value)
            if t is None:
                continue
            lam = t.lam_per_year * (e.length_km or 0.0) if e.kind is ElementKind.LINE else t.lam_per_year
            r = t.t_repair_h
        if lam <= 0:
            continue
        group: str | None
        if e.kind is ElementKind.LINE:
            group = GROUP_LINES if e.normally_closed else None
        elif e.kind is ElementKind.TRAFO:
            group = GROUP_TRAFOS
        else:
            group = GROUP_OTHER
        if group is not None:
            lam *= mult.get(group, 1.0)
        out.append(
            FailureMode(
                key=("element", e.id),
                name=e.name,
                kind=e.kind.value,
                lam=lam,
                t_repair_h=r,
                cv=params.repair_cv(e.kind.value),
                weather_sensitive=e.kind is ElementKind.LINE,
                group=group,
            )
        )
    if params.switches_fail:
        for s in network.switches:
            if s.failure is not None:
                lam, r = s.failure.lam_per_year, s.failure.t_repair_h
            elif s.kind is SwitchKind.BREAKER:
                kv = network.vertex_kv(s.vertex)
                t = network.type_rel(f"breaker_{kv:g}kv") if kv is not None else None
                if t is None:
                    continue
                lam, r = t.lam_per_year, t.t_repair_h
            else:
                continue
            if lam <= 0:
                continue
            out.append(
                FailureMode(
                    key=("switch", s.id),
                    name=s.name,
                    kind="breaker",
                    lam=lam * mult.get(GROUP_BREAKERS, 1.0),
                    t_repair_h=r,
                    cv=params.other_repair_cv,
                    weather_sensitive=False,
                    group=GROUP_BREAKERS,
                )
            )
    return tuple(out)
