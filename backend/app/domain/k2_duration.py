"""К2 — длительность перерыва и недоотпуск (2.8), (2.17)–(2.21).

τ (время переключений) и D (время восстановления) — логнормальные: σ² = ln(1 + ν²), μ = ln X̄ − σ²/2 (2.17).
E[min(τ, D)] = ∫ S_τ(t)·S_D(t) dt (2.18). Недоотпуск — свёртка распределения длительности с почасовым
графиком нагрузки (2.20)–(2.21).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray
from scipy import integrate, stats

FloatArray = NDArray[np.float64]


@lru_cache(maxsize=4096)
def lognorm(mean: float, cv: float) -> Any:
    """Логнормальный закон по среднему и коэффициенту вариации (2.17)."""
    s2 = np.log(1 + cv**2)
    return stats.lognorm(s=np.sqrt(s2), scale=np.exp(np.log(mean) - s2 / 2))


@lru_cache(maxsize=4096)
def e_min(tau_mean: float, tau_cv: float, d_mean: float, d_cv: float) -> float:
    """(2.18): E[min(τ, D)] = ∫₀^∞ S_τ(t)·S_D(t) dt, ч."""
    tau, d = lognorm(tau_mean, tau_cv), lognorm(d_mean, d_cv)
    val = integrate.quad(lambda t: tau.sf(t) * d.sf(t), 0, np.inf, limit=200)[0]
    return float(val)


def survival_grid(mean: float, cv: float, horizon_h: int) -> FloatArray:
    """S(t) в серединах часов t = 0,5; 1,5; … — для свёртки с графиком нагрузки."""
    return np.asarray(lognorm(mean, cv).sf(np.arange(horizon_h) + 0.5), dtype=float)


def ens_by_hour(p_mw: FloatArray, sf: FloatArray) -> FloatArray:
    """(2.20): E ∫₀^X P(h + t) dt для каждого часа отказа h, МВт·ч; ``sf`` — S_X на сетке часов.
    График повторяется по кругу (год → следующий год)."""
    hours, horizon = p_mw.shape[0], sf.shape[0]
    pc = np.concatenate([p_mw, p_mw[:horizon]])
    return np.asarray(sliding_window_view(pc, horizon)[:hours] @ sf, dtype=float)
