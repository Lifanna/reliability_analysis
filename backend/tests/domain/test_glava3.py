"""Глава 3: проверка К4 на RBTS (табл. 3.4), допущение К1 (табл. 3.5), байес (табл. 3.7–3.8), уточнённые
показатели (табл. 3.9, раздел 8), прогноз (табл. 3.10), мероприятия (табл. 3.13) и «торнадо» (рис. 3.6).

Кр табл. 3.9 — по решению В2. M4 — по исправленному правилу (см. docs/arhitektura.md, разд. 4.0).
"""

from __future__ import annotations

import numpy as np
import pytest

from app.domain.bayes import BayesResult, ObservationSet, group_lambdas, posterior
from app.domain.entities import Network
from app.domain.indices import IndicesCalculator, IndicesResult, Variant
from app.domain.k3_intensity import IntArray, synthetic_weather
from app.domain.k4_risk import K4Engine, stats_from_pmf
from app.domain.measures import MeasureEvaluator, dissertation_measures
from app.domain.model import ReliabilityModel
from app.domain.params import MethodParams
from app.domain.sensitivity import dissertation_variations, tornado
from app.domain.verification import chronological_saidi, strict_vs_basic

THETA = {"lines": 0.247, "breakers": 0.900, "trafos": 0.873, "other": 0.919}  # табл. 3.7, раздел 8
P3 = MethodParams(switches_fail=True)


@pytest.fixture(scope="module")
def weather() -> IntArray:
    return synthetic_weather(P3)


# ------------------------------------------------------------------ 3.1
def test_rbts_k4_vs_chronological(rbts: Network) -> None:
    """Табл. 3.4: БПФ (mean 3,593; q90 10,59; P(SAIDI > 5) 0,1295) и хронологическое моделирование."""
    p = MethodParams(deterministic_times=True, check_power_flow=False, k4_dx_h=0.01, k4_grid=2**14,
                     k4_samples=20000, k4_seed=1, saidi_norm_h=5.0)
    m = ReliabilityModel(rbts, p)
    r = K4Engine(m, None, use_weather=False).result()
    assert (r.saidi.mean, r.saidi.q90, r.saidi.r) == pytest.approx((3.593, 10.59, 0.1295), rel=0.02)
    mc = chronological_saidi(m, years=20000, seed=7)
    assert mc.mean() == pytest.approx(r.saidi.mean, rel=0.04)
    x = np.arange(r.saidi_pmf.shape[0]) * 0.01
    f_mc = np.searchsorted(np.sort(mc), x + 0.005, side="right") / mc.shape[0]
    sel = x > 0.05
    assert float(np.max(np.abs(np.cumsum(r.saidi_pmf)[sel] - f_mc[sel]))) < 0.02  # критерий Колмогорова


def test_table_3_5(model_ch2: ReliabilityModel) -> None:
    """Допущение п. 2.2.1: погрешность не более 0,3 %; пара (10, 7) — те же выборки, что в glava3.py."""
    rng = np.random.default_rng(3)
    res = [strict_vs_basic(model_ch2, ("element", k), i, rng=rng) for i, k in [(10, 7), (14, 11), (10, 5), (14, 6)]]
    assert (res[0].basic, res[0].strict) == pytest.approx((3.753, 3.743), abs=0.0015)
    for r in res:
        assert abs(r.rel_diff) <= 0.0035


# ------------------------------------------------------------------ 3.2
@pytest.fixture(scope="module")
def bayes(model_ch3_lit: ReliabilityModel) -> BayesResult:
    lam = group_lambdas(model_ch3_lit.modes)
    return posterior(lam, ObservationSet.from_counts(10, 3, {"trafos": 0}, list(lam)))


def test_table_3_7(bayes: BayesResult) -> None:
    g = bayes.groups
    assert [g[k].lam_lit for k in ("lines", "breakers", "trafos", "other")] == pytest.approx(
        [1.482, 0.070, 0.030, 0.056], abs=5e-4)
    assert [g[k].mean for k in ("lines", "breakers", "trafos", "other")] == pytest.approx(
        [0.247, 0.900, 0.873, 0.919], rel=0.02)
    assert g["lines"].mean == pytest.approx(0.25, rel=0.02)  # раздел 8


def test_table_3_8(fragment: Network, weather: IntArray, bayes: BayesResult) -> None:
    m = ReliabilityModel(fragment, P3, weather=weather)
    e = K4Engine(m, weather, samples=3000)
    grp = {fm.key: fm.group for fm in m.modes}
    th = {k: bayes.groups[g].mean if g in bayes.groups else 1.0 for k, g in grp.items()}
    s = stats_from_pmf(e.pmf(multipliers=th), P3.k4_dx_h, P3.saidi_norm_h)
    assert (s.mean, s.q90) == pytest.approx((0.772, 2.34), rel=0.02)
    assert s.r == pytest.approx(0.051, abs=0.003)
    lit = stats_from_pmf(e.pmf(), P3.k4_dx_h, P3.saidi_norm_h)
    assert (lit.mean, lit.q90) == pytest.approx((2.607, 6.375), rel=0.02)


# ------------------------------------------------------------------ 3.3
@pytest.fixture(scope="module")
def refined(fragment: Network, weather: IntArray) -> ReliabilityModel:
    return ReliabilityModel(fragment, P3, multipliers=THETA, weather=weather)


@pytest.fixture(scope="module")
def refined_ind(refined: ReliabilityModel) -> IndicesResult:
    return IndicesCalculator(refined).compute()


def test_section_8_refined(refined_ind: IndicesResult) -> None:
    """Раздел 8: SAIDI классический 0,629 ч, по методу 0,772 ч; SAIFI 0,249."""
    assert refined_ind.system[Variant.PI1].saidi == pytest.approx(0.629, abs=6e-4)
    assert refined_ind.system[Variant.FACT].saidi == pytest.approx(0.772, abs=6e-4)
    assert refined_ind.system[Variant.FACT].saifi == pytest.approx(0.249, abs=6e-4)


@pytest.mark.parametrize(("node", "u", "kr", "ens"), [(8, 0.642, 0.89, 0.551), (10, 0.926, 0.76, 1.125),
                                                      (12, 0.696, 0.89, 0.668), (14, 0.997, 0.78, 1.124)])
def test_table_3_9(refined_ind: IndicesResult, node: int, u: float, kr: float, ens: float) -> None:
    x = refined_ind.nodes[Variant.FACT][node]
    assert x.u_h == pytest.approx(u, abs=6e-4)
    assert refined_ind.kr_node[node] == pytest.approx(kr, abs=0.006)
    assert x.ens_mwh == pytest.approx(ens, abs=6e-4)
    assert x.maifi == pytest.approx(0.0131, abs=6e-5)


@pytest.fixture(scope="module")
def refined_k4(refined: ReliabilityModel, weather: IntArray) -> K4Engine:
    return K4Engine(refined, weather)


def test_section_8_refined_k4(refined_k4: K4Engine) -> None:
    """Раздел 8: R ≈ 0,051; SAIDI₉₀ ≈ 2,34 ч."""
    s = refined_k4.result().saidi
    assert s.q90 == pytest.approx(2.34, rel=0.02)
    assert s.r == pytest.approx(0.051, abs=0.003)


@pytest.mark.parametrize(("year", "mean", "q90", "r"), [(2030, 0.85, 2.54, 0.057), (2040, 1.00, 2.94, 0.070)])
def test_table_3_10(refined_k4: K4Engine, year: int, mean: float, q90: float, r: float) -> None:
    s = refined_k4.result(year=year).saidi
    assert (s.mean, s.q90) == pytest.approx((mean, q90), rel=0.02)
    assert s.r == pytest.approx(r, abs=0.003)


# ------------------------------------------------------------------ 3.4 (долгие)
@pytest.mark.slow
def test_table_3_13_measures(fragment: Network, weather: IntArray) -> None:
    ev = MeasureEvaluator(fragment, P3, weather, THETA)
    ms = {m.code: m for m in dissertation_measures(fragment)}
    expected = {"M1": (0.0520, 0.0042), "M2": (0.0139, 0.0018), "M3": (0.0678, 0.0039),
                "M5": (0.2417, 0.0222), "M6": (0.0587, 0.0058),
                "M4": (0.0098, 0.0010)}  # M4 — исправленное правило; в glava3.py 0,0441 / 0,0047
    for code, (ds, dr) in expected.items():
        e = ev.effect((ms[code],))
        assert e.d_saidi == pytest.approx(ds, abs=0.003), code
        assert e.d_r == pytest.approx(dr, abs=0.001), code


@pytest.mark.slow
def test_tornado(fragment: Network, weather: IntArray) -> None:
    base, rows = tornado(fragment, P3, weather, THETA, dissertation_variations())
    expected = [(0.0201, 0.1044), (0.0424, 0.0658), (0.0505, 0.0516), (0.0508, 0.0520), (0.0486, 0.0504),
                (0.0477, 0.0605), (0.0561, 0.0462)]
    for row, (lo, hi) in zip(rows, expected, strict=True):
        assert (row.r_low, row.r_high) == pytest.approx((lo, hi), abs=0.002), row.name
