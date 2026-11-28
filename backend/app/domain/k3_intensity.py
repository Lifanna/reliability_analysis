"""К3 — нестационарная интенсивность отказов (2.24)–(2.28).

λ_k(h) = λ̄_k · A(y) · g(w(h)) / C (2.24); A = 1 + α(y − y₀) — старение; двухсостоянийная погода:
g = q/p в непогоду, (1 − q)/(1 − p) иначе (2.25); C нормирует среднее к λ̄. Ремонт в непогоду в m раз дольше,
r₀ = r̄/(1 − q + q·m) (2.26). Погода влияет только на ВЛ.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from .failures import FailureMode
from .params import MethodParams

IntArray = NDArray[np.int8]
FloatArray = NDArray[np.float64]


def synthetic_weather(params: MethodParams, d_bad_h: float | None = None, seed: int | None = None,
                      years: int | None = None) -> IntArray:
    """Синтетический почасовой ряд w(h) ∈ {0, 1} (1 — непогода): двухсостоянийная марковская цепь с сезонностью
    (максимум — зима). Заменяется реальным рядом (ERA5) в версии 2."""
    years = years or params.weather_years
    d = d_bad_h or params.d_bad_h
    p = params.p_bad
    hy = params.hours_per_year
    rng = np.random.default_rng(params.weather_seed if seed is None else seed)
    n = years * hy
    day = (np.arange(n) // 24) % 365
    season = 1 + params.season_amplitude * np.cos(2 * np.pi * (day - params.season_peak_day) / 365)
    a = (p / ((1 - p) * d) * season).tolist()  # вероятность входа в непогоду за час
    b = 1.0 / d  # вероятность выхода
    u = rng.random(n).tolist()
    w = [0] * n
    prev = 0
    for h in range(1, n):
        prev = int(u[h] < a[h]) if prev == 0 else int(u[h] >= b)
        w[h] = prev
    return np.asarray(w, dtype=np.int8)


def g_two_state(w: IntArray, p: float, q: float) -> FloatArray:
    """(2.25): погодный множитель."""
    return np.where(w == 1, q / p, (1 - q) / (1 - p))


def aging(params: MethodParams, year: int | None) -> float:
    """A(y) = 1 + α(y − y₀)."""
    return 1.0 if year is None else 1 + params.alpha * (year - params.base_year)


def lam_hourly(fm: FailureMode, w: IntArray, params: MethodParams, year: int | None = None,
               q: float | None = None) -> FloatArray:
    """(2.24): λ_k(h), 1/ч, по всему ряду погоды."""
    hy = params.hours_per_year
    a = aging(params, year)
    if not fm.weather_sensitive:
        return np.full(w.shape[0], fm.lam / hy * a)
    g = g_two_state(w, float(w.mean()), params.q_bad if q is None else q)
    return np.asarray(fm.lam / hy * a * g / g.mean(), dtype=float)


def repair_means(fm: FailureMode, params: MethodParams) -> tuple[float, float]:
    """(2.26): среднее время восстановления в нормальную погоду и в непогоду."""
    if not fm.weather_sensitive:
        return fm.t_repair_h, fm.t_repair_h
    q, m = params.q_bad, params.m_bad
    r0 = fm.t_repair_h / (1 - q + q * m)
    return r0, r0 * m
