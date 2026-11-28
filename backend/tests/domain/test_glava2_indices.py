"""К1, К2 и показатели узлов и сети, глава 2 (литературные параметры). Раздел 8 ТЗ, табл. 2.6–2.8.

U⁰ и Кр — по решению В2 (СВ-10 — перевод на резерв C2), см. CLAUDE.md, раздел 8.
"""

from __future__ import annotations

import pytest

from app.domain.indices import IndicesCalculator, IndicesResult, Variant
from app.domain.k2_duration import e_min
from app.domain.model import ReliabilityModel


@pytest.fixture(scope="module")
def res(model_ch2: ReliabilityModel) -> IndicesResult:
    return IndicesCalculator(model_ch2).compute()


@pytest.mark.parametrize(("node", "elem", "pi"), [(10, 7, 0.311), (14, 11, 0.387), (8, 5, 0.0), (12, 6, 0.0),
                                                   (10, 5, 0.311), (14, 6, 0.387), (8, 3, 1.0), (14, 4, 1.0)])
def test_pi(model_ch2: ReliabilityModel, node: int, elem: int, pi: float) -> None:
    """Табл. 2.7 и раздел 8; перевод через СВ-10 допустим всегда (π = 1)."""
    assert model_ch2.pi(("element", elem), node) == pytest.approx(pi, abs=0.0015)


@pytest.mark.parametrize(("elem", "value"), [(1, 0.966), (3, 1.0), (5, 0.868), (7, 0.962)])
def test_e_min_table_2_6(model_ch2: ReliabilityModel, elem: int, value: float) -> None:
    fm = model_ch2.cases[("element", elem)].mode
    assert e_min(1.0, 0.5, fm.t_repair_h, fm.cv) == pytest.approx(value, abs=0.0015)


@pytest.mark.parametrize(("node", "u0", "u", "u1"), [(8, 2.44, 1.91, 1.91), (10, 4.07, 3.17, 2.35),
                                                    (12, 2.66, 2.13, 2.13), (14, 4.52, 3.49, 2.68)])
def test_node_u(res: IndicesResult, node: int, u0: float, u: float, u1: float) -> None:
    got = [res.nodes[v][node].u_h for v in (Variant.PI0, Variant.FACT, Variant.PI1)]
    assert got == pytest.approx([u0, u, u1], abs=0.006)


def test_network(res: IndicesResult) -> None:
    s0, s, s1 = (res.system[v] for v in (Variant.PI0, Variant.FACT, Variant.PI1))
    assert [s0.saidi, s.saidi, s1.saidi] == pytest.approx([3.16, 2.48, 2.21], abs=0.006)
    assert res.kr_system == pytest.approx(0.71, abs=0.006)
    assert s.saifi == pytest.approx(0.77, abs=0.002)
    assert s.maifi == pytest.approx(0.015, abs=1e-9)


@pytest.mark.parametrize(("node", "ens"), [(8, 1.64), (10, 3.85), (12, 2.05), (14, 3.92)])
def test_ens_table_2_8(res: IndicesResult, node: int, ens: float) -> None:
    """Недоотпуск по (2.20)–(2.21) — свёртка с графиком нагрузки (решением В2 не меняется)."""
    assert res.nodes[Variant.FACT][node].ens_mwh == pytest.approx(ens, abs=0.006)
