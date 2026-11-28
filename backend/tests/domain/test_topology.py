"""Категории узлов C0–C3 общим алгоритмом (2.4)–(2.7), (3.4): табл. 2.3 и 3.6 с решениями В2–В4 (28.11.2026)."""

from __future__ import annotations

import pytest

from app.domain.failures import FailureKey
from app.domain.model import ReliabilityModel

A = "C2 (АВР)"
# узлы 8, 10, 12, 14
TABLE_2_3 = {
    1: "C3 C3 C3 C3", 2: "C3 C3 C3 C3", 3: f"{A} {A} C0 C0", 4: f"C0 C0 {A} {A}",
    5: "C2 C2 C0 C0", 6: "C0 C0 C2 C2", 7: "C3 C2 C0 C0", 9: "C1 C3 C0 C0", 11: "C0 C0 C3 C2",
    13: "C0 C0 C1 C3", 15: "C0 C0 C0 C0",
    8: "C3 C0 C0 C0", 10: "C0 C3 C0 C0", 12: "C0 C0 C3 C0", 14: "C0 C0 C0 C3",
}
# табл. 3.6 (выключатели); по В2 включение СВ-10 — перевод на резерв (C2)
TABLE_3_6 = {
    "Q 5–7": "C2 C2 C0 C0", "Q 6–11": "C0 C0 C2 C2", "Q-10 ввод 1": "C2 C2 C0 C0",
    "Q-10 ввод 2": "C0 C0 C2 C2", "СВ-10": "C1 C1 C1 C1", "Q-110 ТР1": "C2 C2 C1 C1",
    "Q-110 ТР2": "C1 C1 C2 C2",
}


def _cats(model: ReliabilityModel, key: FailureKey) -> str:
    c = model.cases[key].topo.categories
    return " ".join(c[n].value for n in (8, 10, 12, 14))


@pytest.mark.parametrize("element", sorted(TABLE_2_3))
def test_table_2_3(model_ch3_lit: ReliabilityModel, element: int) -> None:
    assert _cats(model_ch3_lit, ("element", element)) == TABLE_2_3[element]


@pytest.mark.parametrize("name", sorted(TABLE_3_6))
def test_table_3_6(model_ch3_lit: ReliabilityModel, name: str) -> None:
    sw = next(s for s in model_ch3_lit.network.switches if s.name == name)
    assert _cats(model_ch3_lit, ("switch", sw.id)) == TABLE_3_6[name]


def test_line_fault_actions(model_ch2: ReliabilityModel) -> None:
    """Отказ участка [7]: срабатывает Q-10 Ф-1, отключается QS у КТП-101, включается перемычка [15]."""
    t = model_ch2.cases[("element", 7)].topo
    names = {s.id: s.name for s in model_ch2.network.switches}
    assert [names[s] for s in t.tripped] == ["Q 5–7"]
    assert [names[s] for s in t.opened] == ["QS 8–9"]
    assert t.tie_plan is not None
    assert sorted(names[s] for s in t.tie_plan.closed) == ["Т 10–15", "Т-10 у КТП-202"]
