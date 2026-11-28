"""К4 — распределение годовых показателей (2.35)–(2.42).

Для каждого погодного года — составной пуассоновский закон: интенсивность Λ(y), «тяжесть» отказа — смесь по
элементам (вклад одного отказа в SAIDI или SAIFI). Закон вычисляется через БПФ на сетке (2.38):
ψ = exp(Λ(φ_Z − 1)), затем усредняется по годам (2.36). Выход: распределения SAIFI и SAIDI, R = P(SAIDI > Sн)
(2.40), SAIDI₉₀ (2.41), ΔR_k = R − R(λ_k = 0) (2.42), прогноз со старением A(y).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .failures import FailureKey
from .k2_duration import lognorm
from .k3_intensity import IntArray, aging, lam_hourly, repair_means
from .model import FailureCase, ReliabilityModel
from .topology import Category

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class K4Stats:
    mean: float
    sd: float
    q90: float  # SAIDI₉₀ (2.41)
    r: float  # P(X > норматив) (2.40)


def stats_from_pmf(pmf: FloatArray, dx: float, norm: float | None = None) -> K4Stats:
    x = np.arange(pmf.shape[0]) * dx
    cdf = np.cumsum(pmf)
    mean = float((x * pmf).sum())
    sd = float(np.sqrt(((x - mean) ** 2 * pmf).sum()))
    q90 = float(x[min(int(np.searchsorted(cdf, 0.9)), x.shape[0] - 1)])
    r = float(1 - cdf[int(round(norm / dx))]) if norm is not None else float("nan")
    return K4Stats(mean, sd, q90, r)


def compound_pmf(lams: FloatArray, sev: list[FloatArray], dx: float, ng: int) -> FloatArray:
    """(2.38): составной пуассоновский закон через БПФ; ``lams`` — годовые интенсивности, ``sev`` — выборки."""
    total = float(lams.sum())
    fz = np.zeros(ng)
    if total <= 0:
        fz[0] = 1.0
        return fz
    for lam_k, s in zip(lams, sev, strict=True):
        if lam_k <= 0:
            continue
        idx = np.minimum(np.round(s / dx).astype(np.int64), ng - 1)
        fz += lam_k / total * np.bincount(idx, minlength=ng) / s.shape[0]
    pmf = np.real(np.fft.ifft(np.exp(total * (np.fft.fft(fz) - 1))))
    return np.asarray(np.clip(pmf, 0, None), dtype=float)


@dataclass(frozen=True)
class K4Result:
    saidi_pmf: FloatArray
    saifi_pmf: FloatArray
    saidi: K4Stats
    saifi: K4Stats
    dx_saidi: float
    dx_saifi: float
    lam_years: FloatArray  # Λ(y) по погодным годам


class K4Engine:
    """Выборки «тяжести» отказов по погодным годам (2.35) и законы годовых SAIDI/SAIFI.

    Выборки строятся один раз; расчёт при исключении элемента (ΔR), множителях θ (байес) и старении
    использует те же выборки (общие случайные числа). Генератор случайных чисел — свой для каждого отказа и
    года (по номеру элемента), поэтому при сравнении вариантов сети (мероприятия) выборки неизменившихся
    отказов совпадают.
    """

    def __init__(self, model: ReliabilityModel, weather: IntArray | None, use_weather: bool = True,
                 samples: int | None = None, seed: int | None = None) -> None:
        self.m = model
        p = model.params
        self.p = p
        self.use_weather = use_weather and weather is not None
        hy = p.hours_per_year
        self.years = (weather.shape[0] // hy) if (self.use_weather and weather is not None) else 1
        n = samples or p.k4_samples
        seed0 = p.k4_seed if seed is None else seed
        self.keys: list[FailureKey] = []
        lam_y: list[FloatArray] = []
        sd_all: list[list[FloatArray]] = []
        sf_all: list[list[FloatArray]] = []
        n_tot = model.network.total_customers
        cases = [c for c in model.cases.values()
                 if any(cat is not Category.C0 for cat in c.topo.categories.values())]
        lam_full = {c.mode.key: (lam_hourly(c.mode, weather, p) if self.use_weather and weather is not None
                                 else np.full(hy, c.mode.lam / hy)) for c in cases}
        for c in cases:
            self.keys.append(c.mode.key)
            lam_y.append(lam_full[c.mode.key].reshape(self.years, hy).sum(axis=1))
            sd_all.append([])
            sf_all.append([])
        for y in range(self.years):
            w_year = weather[y * hy:(y + 1) * hy] if (self.use_weather and weather is not None) else None
            for j, c in enumerate(cases):
                lam = lam_full[c.mode.key][y * hy:(y + 1) * hy] if self.use_weather else np.ones(hy)
                kind_code = 0 if c.mode.key[0] == "element" else 1
                rng = np.random.default_rng([seed0, kind_code, c.mode.key[1], y])
                sd, sf = self._severity(c, lam, w_year, n, rng, n_tot)
                sd_all[j].append(sd)
                sf_all[j].append(sf)
        self.lam_y = np.array(lam_y) if lam_y else np.zeros((0, self.years))
        self.sev_saidi = sd_all
        self.sev_saifi = sf_all

    def _severity(self, case: FailureCase, lam: FloatArray, w_year: IntArray | None, n: int,
                  rng: np.random.Generator, n_tot: int) -> tuple[FloatArray, FloatArray]:
        """Вклад одного отказа в SAIDI (ч) и SAIFI (о.е.) по выборке: час отказа ~ λ_k(h), длительности (2.8)."""
        p = self.p
        fm = case.mode
        hy = lam.shape[0]
        hrs = rng.choice(hy, size=n, p=lam / lam.sum())
        if w_year is not None and fm.weather_sensitive:
            bad = w_year[hrs] == 1
            rn, rb = repair_means(fm, p)
            d = np.where(bad, lognorm(rb, fm.cv).rvs(n, random_state=rng), lognorm(rn, fm.cv).rvs(n, random_state=rng))
        else:
            d = lognorm(fm.t_repair_h, fm.cv).rvs(n, random_state=rng)

        # τ с другим средним (собственное время аппарата) — масштабирование той же выборки: при одинаковом ν
        # логнормальная величина пропорциональна среднему
        tau0 = (np.full(n, p.t_switch_h) if p.deterministic_times
                else np.asarray(lognorm(p.t_switch_h, p.t_switch_cv).rvs(n, random_state=rng), dtype=float))
        sd = np.zeros(n)
        sf = np.zeros(n)
        for node, cat in case.topo.categories.items():
            if cat is Category.C0:
                continue
            share = self.m.customers(node) / n_tot
            if cat is Category.C1:
                r = np.minimum(tau0, d)
                hit = np.ones(n)
            elif cat is Category.C2:
                t_mean = case.tau_tie.get(node, p.t_switch_h)
                dl = case.delta_tie.get(node)
                ok = dl[hrs] if dl is not None else np.zeros(n, dtype=bool)
                r = np.where(ok, np.minimum(tau0 * (t_mean / p.t_switch_h), d), d)
                hit = np.ones(n)
            elif cat is Category.C2_ABR:  # при допустимом переводе — кратковременный (MAIFI)
                dl = case.delta_abr.get(node)
                ok = dl[hrs] if dl is not None else np.zeros(n, dtype=bool)
                fb = case.topo.abr_fallback.get(node, Category.C3)
                r = np.where(ok, 0.0, np.minimum(tau0, d) if fb is Category.C1 else d)
                hit = (~ok).astype(float)
            else:
                r = d
                hit = np.ones(n)
            sd += share * r
            sf += share * hit
        return sd, sf

    # ------------------------------------------------------------------ законы
    def _lams(self, y: int, year: int | None, exclude: FailureKey | None,
              multipliers: Mapping[FailureKey, float] | None) -> FloatArray:
        a = aging(self.p, year)
        lam = self.lam_y[:, y] * a
        if multipliers:
            lam = lam * np.array([multipliers.get(k, 1.0) for k in self.keys])
        if exclude is not None and exclude in self.keys:
            lam = lam.copy()
            lam[self.keys.index(exclude)] = 0.0
        return lam

    def pmf(self, metric: str = "saidi", year: int | None = None, exclude: FailureKey | None = None,
            multipliers: Mapping[FailureKey, float] | None = None) -> FloatArray:
        """(2.36): закон годового показателя — смесь по погодным годам."""
        p = self.p
        dx = p.k4_dx_h if metric == "saidi" else p.k4_saifi_dx
        sev = self.sev_saidi if metric == "saidi" else self.sev_saifi
        out = np.zeros(p.k4_grid)
        for y in range(self.years):
            out += compound_pmf(self._lams(y, year, exclude, multipliers), [s[y] for s in sev], dx, p.k4_grid)
        return out / self.years

    def result(self, year: int | None = None, exclude: FailureKey | None = None,
               multipliers: Mapping[FailureKey, float] | None = None) -> K4Result:
        p = self.p
        pd_ = self.pmf("saidi", year, exclude, multipliers)
        pf_ = self.pmf("saifi", year, exclude, multipliers)
        lam_years = np.array([self._lams(y, year, exclude, multipliers).sum() for y in range(self.years)])
        return K4Result(pd_, pf_, stats_from_pmf(pd_, p.k4_dx_h, p.saidi_norm_h),
                        stats_from_pmf(pf_, p.k4_saifi_dx), p.k4_dx_h, p.k4_saifi_dx, lam_years)

    def delta_r(self, year: int | None = None, multipliers: Mapping[FailureKey, float] | None = None
                ) -> dict[FailureKey, float]:
        """(2.42): ΔR_k = R − R(λ_k = 0) для каждого отказывающего объекта."""
        p = self.p
        base = stats_from_pmf(self.pmf("saidi", year, None, multipliers), p.k4_dx_h, p.saidi_norm_h).r
        out = {}
        for k in self.keys:
            rk = stats_from_pmf(self.pmf("saidi", year, k, multipliers), p.k4_dx_h, p.saidi_norm_h).r
            out[k] = base - rk
        for fm in self.m.modes:
            out.setdefault(fm.key, 0.0)
        return out
