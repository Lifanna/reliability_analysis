"""К3, наложения n−2 и К4, глава 2 (табл. 2.10–2.14, раздел 8). Величины по выборкам — допуск ±2 %."""

from __future__ import annotations

import pytest

from app.domain.failures import FailureMode
from app.domain.k3_intensity import IntArray, synthetic_weather
from app.domain.k4_risk import K4Engine
from app.domain.model import ReliabilityModel
from app.domain.overlap import kw_analytic, overlap, overlap_freq
from app.domain.params import MethodParams, PiWeighting


@pytest.fixture(scope="module")
def weather() -> IntArray:
    return synthetic_weather(MethodParams())


@pytest.fixture(scope="module")
def model(fragment, weather) -> ReliabilityModel:  # type: ignore[no-untyped-def]
    return ReliabilityModel(fragment, MethodParams(), weather=weather)


def _fm(model: ReliabilityModel, k: int) -> FailureMode:
    return model.cases[("element", k)].mode


def test_kw_analytic() -> None:
    """(2.34), раздел 8: 16,84."""
    assert kw_analytic(0.02, 0.5, 2.0) == pytest.approx(16.84, abs=0.005)


def test_weather_share(weather: IntArray) -> None:
    assert float(weather.mean()) == pytest.approx(0.0206, abs=5e-5)


@pytest.mark.parametrize(("d", "kw"), [(3, 6.49), (6, 9.25), (12, 10.74), (24, 11.83), (48, 13.99)])
def test_table_2_10(model: ReliabilityModel, d: int, kw: float) -> None:
    p = MethodParams()
    wd = synthetic_weather(p, d_bad_h=d, seed=2)
    assert overlap_freq(_fm(model, 7), _fm(model, 11), wd, p).k_w == pytest.approx(kw, abs=0.005)


@pytest.mark.parametrize(("a", "b", "f", "f0"), [(7, 11, 1.26e-3, 1.09e-4), (7, 13, 1.79e-3, 1.54e-4),
                                                 (9, 11, 1.74e-3, 1.50e-4), (3, 4, 1.80e-6, 1.80e-6)])
def test_table_2_11(model: ReliabilityModel, weather: IntArray, a: int, b: int, f: float, f0: float) -> None:
    r = overlap_freq(_fm(model, a), _fm(model, b), weather, MethodParams())
    assert (r.f, r.f0) == pytest.approx((f, f0), rel=5e-3)


def test_overlap_duration(model: ReliabilityModel, weather: IntArray) -> None:
    p = MethodParams()
    r = overlap(_fm(model, 7), _fm(model, 11), weather, p)
    assert (r.r_h, r.r0_h) == pytest.approx((3.37, 2.58), abs=0.006)
    vl = [FailureMode(("element", 100 + j), "ВЛ-110", "line", 0.008 * 30, 10.0, 1.0, True, "lines") for j in (1, 2)]
    r = overlap(vl[0], vl[1], weather, p)
    assert (r.r_h, r.r0_h) == pytest.approx((6.62, 5.08), abs=0.006)


@pytest.mark.parametrize(("node", "elem", "pi"), [(10, 7, 0.306), (14, 11, 0.380), (10, 5, 0.311)])
def test_table_2_12(model: ReliabilityModel, node: int, elem: int, pi: float) -> None:
    assert model.pi(("element", elem), node, PiWeighting.INTENSITY) == pytest.approx(pi, abs=0.0015)


@pytest.fixture(scope="module")
def k4(model: ReliabilityModel, weather: IntArray) -> K4Engine:
    return K4Engine(model, weather)


def test_k4_section_8(k4: K4Engine) -> None:
    """Раздел 8: среднее SAIDI 2,49 ч, SAIDI₉₀ ≈ 6,1 ч, R ≈ 0,23 (±0,01); SAIFI 0,77."""
    r = k4.result()
    assert r.saidi.mean == pytest.approx(2.486, rel=0.02)
    assert r.saidi.q90 == pytest.approx(6.135, rel=0.02)
    assert r.saidi.r == pytest.approx(0.228, abs=0.01)
    assert r.saifi.mean == pytest.approx(0.768, rel=0.02)


@pytest.mark.parametrize(("year", "mean", "q90", "r"), [(2030, 2.73, 6.61, 0.258), (2040, 3.23, 7.54, 0.317)])
def test_k4_aging(k4: K4Engine, year: int, mean: float, q90: float, r: float) -> None:
    s = k4.result(year=year).saidi
    assert (s.mean, s.q90) == pytest.approx((mean, q90), rel=0.02)
    assert s.r == pytest.approx(r, abs=0.01)


def test_k4_no_weather(model: ReliabilityModel, weather: IntArray) -> None:
    s = K4Engine(model, weather, use_weather=False).result().saidi
    assert (s.mean, s.q90) == pytest.approx((2.485, 6.0), rel=0.02)
    assert s.r == pytest.approx(0.232, abs=0.01)


def test_delta_r_table_2_14(k4: K4Engine) -> None:
    dr = {k[1]: v for k, v in k4.delta_r().items()}
    assert [dr[11], dr[13], dr[7], dr[9]] == pytest.approx([0.101, 0.072, 0.072, 0.040], abs=0.005)
    assert max(dr, key=lambda k: dr[k]) == 11
