"""Наложения отказов n−2 (2.29)–(2.34).

P_j(h) — вероятность нахождения элемента j в ремонте (свёртка λ_j(h) с функцией выживания D_j) (2.29);
f_jk = Σ_h [λ_k(h)·P_j(h) + λ_j(h)·P_k(h)] / Y (2.30); классика f⁰ = λ_j·λ_k·(r_j + r_k)/8760 (2.31);
длительность — до окончания ремонта любого из двух, с остаточным временем ремонта первого (2.32);
коэффициент общей причины K_w = f/f⁰ (2.33), аналитически (2.34).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.signal import fftconvolve

from .failures import FailureMode
from .k2_duration import lognorm
from .k3_intensity import IntArray, lam_hourly, repair_means
from .params import MethodParams

FloatArray = NDArray[np.float64]


def p_in_repair(fm: FailureMode, w: IntArray, params: MethodParams, horizon_h: int = 600) -> FloatArray:
    """(2.29): вероятность нахождения элемента в ремонте в час h."""
    lam = lam_hourly(fm, w, params)
    rn, rb = repair_means(fm, params)
    t = np.arange(horizon_h) + 0.5
    n = w.shape[0]
    sn = lognorm(rn, fm.cv).sf(t)
    sb = lognorm(rb, fm.cv).sf(t)
    return np.asarray(fftconvolve(lam * (w == 0), sn)[:n] + fftconvolve(lam * (w == 1), sb)[:n], dtype=float)


@dataclass(frozen=True)
class OverlapResult:
    """Наложение пары отказов: частота с учётом погоды и классическая, их отношение, длительности."""

    f: float  # 1/год
    f0: float
    k_w: float
    r_h: float | None = None  # средняя длительность с учётом погоды
    r0_h: float | None = None  # классическая
    share_bad: float | None = None  # доля наложений, начавшихся в непогоду


def overlap_freq(a: FailureMode, b: FailureMode, w: IntArray, params: MethodParams) -> OverlapResult:
    """(2.30)–(2.31)."""
    years = w.shape[0] / params.hours_per_year
    f = float((np.sum(lam_hourly(b, w, params) * p_in_repair(a, w, params))
               + np.sum(lam_hourly(a, w, params) * p_in_repair(b, w, params))) / years)
    f0 = a.lam * b.lam * (a.t_repair_h + b.t_repair_h) / params.hours_per_year
    return OverlapResult(f, f0, f / f0)


def _residual_min(dj_mean: float, dj_cv: float, dk_mean: float, dk_cv: float, t_max: float = 400.0) -> float:
    """E[min(R_j, D_k)] = ∫ S_Rj(t)·S_Dk(t) dt; S_R — выживание остаточного времени ремонта j (2.32)."""
    t = np.linspace(0, t_max, 4001)
    dt = t[1] - t[0]
    dj, dk = lognorm(dj_mean, dj_cv), lognorm(dk_mean, dk_cv)
    sj = dj.sf(t)
    sr = (np.cumsum(sj[::-1])[::-1] * dt) / dj.mean()
    return float(np.sum(sr * dk.sf(t)) * dt)


def overlap(a: FailureMode, b: FailureMode, w: IntArray, params: MethodParams) -> OverlapResult:
    """Частота и средняя длительность наложения (2.30)–(2.32)."""
    fr = overlap_freq(a, b, w, params)
    an, ab = repair_means(a, params)
    bn, bb = repair_means(b, params)
    lam_b = lam_hourly(b, w, params)
    pa = p_in_repair(a, w, params)
    x = lam_b * pa
    share = float(np.sum(x[w == 1]) / np.sum(x))
    r_w = share * _residual_min(ab, a.cv, bb, b.cv) + (1 - share) * _residual_min(an, a.cv, bn, b.cv)
    r0 = _residual_min(a.t_repair_h, a.cv, b.t_repair_h, b.cv)
    return OverlapResult(fr.f, fr.f0, fr.k_w, r_w, r0, share)


def kw_analytic(p: float, q: float, m: float) -> float:
    """(2.34): K_w = [q²m/p + (1 − q)²/(1 − p)] / (1 − q + q·m)."""
    return (q * q * m / p + (1 - q) ** 2 / (1 - p)) / (1 - q + q * m)
