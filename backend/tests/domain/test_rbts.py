"""RBTS Bus 2 (π = 1, постоянные λ, детерминированные времена). Раздел 8 ТЗ, допуск ±0,1 %.

Отпайки F3/F4 — реконструкция data/rbts_bus2 (решение В1 от 28.11.2026).
"""

from __future__ import annotations

import pytest

from app.domain.entities import Network
from app.domain.indices import IndicesCalculator, IndicesResult, Variant
from app.domain.model import ReliabilityModel
from app.domain.params import MethodParams


@pytest.fixture(scope="module")
def res(rbts: Network) -> IndicesResult:
    p = MethodParams(deterministic_times=True, check_power_flow=False, t_switch_h=1.0)
    return IndicesCalculator(ReliabilityModel(rbts, p)).compute()


def _feeder(rbts: Network, res: IndicesResult, feeder: str) -> tuple[float, float]:
    lps = [lp for lp in rbts.load_points if lp.feeder == feeder]
    n = sum(lp.customers for lp in lps)
    u = res.nodes[Variant.FACT]
    return (sum(u[lp.element].lam * lp.customers for lp in lps) / n,
            sum(u[lp.element].u_h * lp.customers for lp in lps) / n)


@pytest.mark.parametrize(("feeder", "saifi", "saidi"), [("F1", 0.2480, 3.618), ("F2", 0.1397, 0.523),
                                                        ("F3", 0.2499, 3.624), ("F4", 0.2471, 3.605)])
def test_feeders(rbts: Network, res: IndicesResult, feeder: str, saifi: float, saidi: float) -> None:
    assert _feeder(rbts, res, feeder) == pytest.approx((saifi, saidi), rel=1e-3)


def test_system(res: IndicesResult) -> None:
    s = res.system[Variant.FACT]
    assert (s.saifi, s.saidi, s.caidi, s.asai, s.ens_classic_mwh) == pytest.approx(
        (0.2482, 3.613, 14.55, 0.99959, 37.75), rel=1e-3)


def test_lp8_lp9(res: IndicesResult) -> None:
    u = res.nodes[Variant.FACT]
    assert u[308].r_h == pytest.approx(3.88, abs=0.01)
    assert u[309].r_h == pytest.approx(3.60, abs=0.01)
