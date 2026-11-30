"""Байесовское уточнение параметров по наблюдениям (3.6)–(3.10).

λ_k = θ_g·λ_k(лит) для группы g (3.6); априорно θ_g ~ Gamma(a, a) (среднее 1) (3.7); наблюдения — число отказов
по группам или в целом за T лет, закон Пуассона (3.8); апостериорное распределение — выборка по значимости
(3.9); прогнозное распределение показателей — усреднение по выборкам θ (3.10).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

from .failures import GROUP_LABELS, FailureMode

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class Observation:
    """Число отказов ``count`` в группах ``groups`` за период наблюдения."""

    groups: frozenset[str]
    count: int


@dataclass(frozen=True)
class ObservationSet:
    years: float
    items: tuple[Observation, ...]

    @staticmethod
    def from_counts(years: float, total: int, by_group: Mapping[str, int], all_groups: Sequence[str]
                    ) -> ObservationSet:
        """«Всего N отказов за T лет, из них по группам …»: остальные группы — одним наблюдением."""
        known = {g: c for g, c in by_group.items() if g in all_groups}
        if years <= 0 or total < 0 or any(c < 0 for c in known.values()):
            raise ValueError("Число лет наблюдения должно быть больше нуля, числа отказов — не меньше нуля")
        if sum(known.values()) > total:
            raise ValueError(f"Отказов по группам ({sum(known.values())}) больше, чем всего ({total})")
        rest = frozenset(g for g in all_groups if g not in known)
        items = [Observation(frozenset({g}), c) for g, c in known.items()]
        if rest:
            items.append(Observation(rest, total - sum(known.values())))
        return ObservationSet(years, tuple(items))


@dataclass(frozen=True)
class GroupPosterior:
    group: str
    lam_lit: float
    mean: float
    q05: float
    q95: float

    @property
    def lam_post(self) -> float:
        return self.lam_lit * self.mean


@dataclass(frozen=True)
class BayesResult:
    groups: dict[str, GroupPosterior]
    samples: dict[str, FloatArray]  # выборка θ_g из апостериорного распределения
    ess: float  # эффективный объём выборки по значимости
    lam_total: tuple[float, float, float]  # суммарная λ: среднее, 5 %, 95 %


def group_lambdas(modes: Sequence[FailureMode]) -> dict[str, float]:
    """Λ_g(лит) — суммарная литературная интенсивность отказов группы (порядок групп — как в табл. 3.7)."""
    out: dict[str, float] = {}
    for fm in modes:
        if fm.group is not None:
            out[fm.group] = out.get(fm.group, 0.0) + fm.lam
    order = list(GROUP_LABELS)
    return dict(sorted(out.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order)))


def posterior(lam_lit: Mapping[str, float], obs: ObservationSet, a_prior: float = 2.0, n_draw: int = 400000,
              n_post: int = 4000, seed: int = 11) -> BayesResult:
    """(3.9): выборка по значимости из априорного распределения с весами — правдоподобием (3.8)."""
    rng = np.random.default_rng(seed)
    groups = list(lam_lit)
    th = {g: rng.gamma(a_prior, 1 / a_prior, n_draw) for g in groups}
    logw = np.zeros(n_draw)
    for o in obs.items:
        mu = obs.years * sum(th[g] * lam_lit[g] for g in o.groups if g in th)
        logw += stats.poisson.logpmf(o.count, mu)
    w = np.exp(logw - logw.max())
    w /= w.sum()
    idx = rng.choice(n_draw, size=n_post, p=w)
    post = {g: th[g][idx] for g in groups}
    tot = sum(lam_lit[g] * post[g] for g in groups)
    res = {g: GroupPosterior(g, lam_lit[g], float(post[g].mean()), float(np.quantile(post[g], 0.05)),
                             float(np.quantile(post[g], 0.95))) for g in groups}
    return BayesResult(res, post, float(1 / np.sum(w**2)),
                       (float(np.mean(tot)), float(np.quantile(tot, 0.05)), float(np.quantile(tot, 0.95))))


def prior_pdf(lam_lit: float, a_prior: float, x: FloatArray) -> FloatArray:
    """(3.7): априорная плотность интенсивности группы λ = θ·Λлит при θ ~ Gamma(a, a)."""
    return np.asarray(stats.gamma(a_prior, scale=lam_lit / a_prior).pdf(x), dtype=float)
