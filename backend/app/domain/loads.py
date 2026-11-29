"""Графики нагрузки (2.9): нормированные суточные графики трёх групп потребителей, сезонность, выходные,
приведение к P_ср и P_max узла линейным преобразованием. Графики синтетические (до загрузки данных АСКУЭ)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .entities import LoadGroup, LoadPoint

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class GroupProfile:
    """Суточный график группы: зимний рабочий день (24 значения), летний множитель, множитель выходных.
    Летний график — зимний, сдвинутый на ``summer_shift_h`` часов (вечерний пик позже)."""

    winter: tuple[float, ...]
    summer_factor: float
    weekend_factor: float
    summer_shift_h: int = 1


@dataclass(frozen=True)
class LoadProfileSet:
    name: str
    groups: Mapping[LoadGroup, GroupProfile]


def dissertation_profiles() -> LoadProfileSet:
    """Графики главы 2 (glava2.py, daily_profiles): синтетика."""
    return LoadProfileSet(
        name="Синтетические графики главы 2",
        groups={
            LoadGroup.DOMESTIC: GroupProfile(
                (.45, .40, .38, .37, .38, .45, .60, .75, .70, .60, .55, .55,
                 .55, .55, .55, .60, .70, .85, .95, 1.0, .98, .90, .75, .55), .72, 1.05),
            LoadGroup.COMMUNAL: GroupProfile(
                (.35, .33, .32, .32, .33, .40, .55, .70, .90, .95, 1.0, 1.0,
                 .95, .95, 1.0, .95, .90, .80, .80, .75, .65, .55, .45, .40), .80, .80),
            LoadGroup.RURAL: GroupProfile(
                (.30, .30, .30, .30, .32, .40, .60, .85, .95, 1.0, 1.0, .95,
                 .90, .95, 1.0, .95, .85, .70, .55, .50, .45, .40, .35, .32), 1.05, .60),
        },
    )


def kappa(profile: GroupProfile, hours: int = 8760) -> FloatArray:
    """Нормированный почасовой график года: смешение зимнего и летнего (1 — январь, 0 — июль), выходные."""
    wi = np.asarray(profile.winter, dtype=float)
    su = np.roll(wi, profile.summer_shift_h) * profile.summer_factor
    day = np.arange(hours) // 24
    hour = np.arange(hours) % 24
    s = 0.5 * (1 + np.cos(2 * np.pi * (day - 15) / 365))
    k = s * wi[hour] + (1 - s) * su[hour]
    return np.asarray(np.where(day % 7 >= 5, k * profile.weekend_factor, k), dtype=float)


def load_curve(lp: LoadPoint, profiles: LoadProfileSet, hours: int = 8760) -> FloatArray:
    """(2.9): P(h) = a + b·κ(h), сохраняет P_ср и P_max узла, МВт."""
    k = kappa(profiles.groups[lp.group], hours)
    b = (lp.p_peak_mw - lp.p_avg_mw) / (k.max() - k.mean())
    a = lp.p_avg_mw - b * k.mean()
    return a + b * k


def profiles_to_dict(ps: LoadProfileSet) -> dict[str, object]:
    return {"name": ps.name, "groups": {g.value: {"winter": list(p.winter), "summer_factor": p.summer_factor,
                                                  "weekend_factor": p.weekend_factor,
                                                  "summer_shift_h": p.summer_shift_h}
                                        for g, p in ps.groups.items()}}


def profiles_from_dict(d: dict[str, object]) -> LoadProfileSet:
    groups = d["groups"]
    assert isinstance(groups, dict)
    return LoadProfileSet(str(d.get("name", "")), {
        LoadGroup(g): GroupProfile(tuple(float(x) for x in v["winter"]), float(v["summer_factor"]),
                                   float(v["weekend_factor"]), int(v.get("summer_shift_h", 1)))
        for g, v in groups.items()})
