"""Проверки метода (глава 3, п. 3.1): хронологическое моделирование (3.2) и строгий вариант К1 (3.3)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .failures import FailureKey
from .k2_duration import lognorm
from .model import FailureCase, ReliabilityModel
from .topology import Category

FloatArray = NDArray[np.float64]


def _event_saidi(model: ReliabilityModel, case: FailureCase, d: FloatArray) -> FloatArray:
    """Вклад отказа в SAIDI при длительности ремонта d (τ постоянно, перевод допустим) — как в glava3.py."""
    p = model.params
    n_tot = model.network.total_customers
    s = np.zeros_like(d)
    for node, cat in case.topo.categories.items():
        if cat is Category.C0 or cat is Category.C2_ABR:
            continue
        r = np.minimum(p.t_switch_h, d) if cat in (Category.C1, Category.C2) else d
        s += model.customers(node) * r / n_tot
    return s


def chronological_saidi(model: ReliabilityModel, years: int = 20000, seed: int = 7) -> FloatArray:
    """(3.2): чередование работы (экспоненциальный закон) и ремонта (логнормальный) каждого элемента;
    элемент не отказывает во время своего ремонта. Возвращает годовые SAIDI."""
    rng = np.random.default_rng(seed)
    hy = model.params.hours_per_year
    t_end = years * hy
    saidi = np.zeros(years)
    for case in model.cases.values():
        fm = case.mode
        if fm.lam <= 0:
            continue
        mtbf = hy / fm.lam
        dist = lognorm(fm.t_repair_h, fm.cv)
        t0 = 0.0
        while t0 < t_end:
            n = int(1.3 * (t_end - t0) / (mtbf + fm.t_repair_h)) + 50
            up = rng.exponential(mtbf, n)
            dd = np.asarray(dist.rvs(n, random_state=rng), dtype=float)
            start = t0 + np.cumsum(up) + np.concatenate([[0.0], np.cumsum(dd)[:-1]])
            keep = start < t_end
            np.add.at(saidi, (start[keep] // hy).astype(np.int64), _event_saidi(model, case, dd[keep]))
            t0 = float(start[-1] + dd[-1]) if keep.all() else t_end
    return saidi


@dataclass(frozen=True)
class StrictCheck:
    """Табл. 3.5: средняя длительность перерыва узла при допущении п. 2.2.1 и в строгом варианте."""

    node: int
    pi: float
    basic: float
    strict: float
    lam: float

    @property
    def rel_diff(self) -> float:
        return self.strict / self.basic - 1

    @property
    def du(self) -> float:
        return self.lam * (self.strict - self.basic)


def strict_vs_basic(model: ReliabilityModel, key: FailureKey, node: int, n: int = 200000,
                    rng: np.random.Generator | None = None) -> StrictCheck:
    """(3.3): строгий вариант — после переключений узел питается только в часы с δ = 1."""
    case = model.cases[key]
    d_ser = case.delta(node)
    if d_ser is None:
        raise ValueError("Узел не переводится на резерв при этом отказе")
    p = model.params
    hy = p.hours_per_year
    rng = rng or np.random.default_rng(3)
    fm = case.mode
    d = np.asarray(lognorm(fm.t_repair_h, fm.cv).rvs(n, random_state=rng), dtype=float)
    tau = np.asarray(lognorm(p.t_switch_h, p.t_switch_cv).rvs(n, random_state=rng), dtype=float)
    h0 = rng.integers(0, hy, n)
    basic = np.where(d_ser[h0], np.minimum(tau, d), d)
    off = 1.0 - np.tile(d_ser.astype(float), 3)  # часы без допустимого перевода, с запасом на переход года
    cum = np.concatenate([[0.0], np.cumsum(off)])

    def integral(t: FloatArray) -> FloatArray:
        k = np.floor(t).astype(np.int64)
        return np.asarray(cum[k] + (t - k) * off[k], dtype=float)

    t0, t1 = h0.astype(float) + tau, h0.astype(float) + d
    extra = np.where(d > tau, integral(np.minimum(t1, 3 * hy - 1)) - integral(t0), 0.0)
    strict = np.minimum(tau, d) + extra
    return StrictCheck(node, float(d_ser.mean()), float(basic.mean()), float(strict.mean()), fm.lam)
