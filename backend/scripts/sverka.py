"""Сверка контрольных чисел (раздел 8 ТЗ) и таблиц глав 2–3: диссертация — программа.

Запуск: sverka.bat в корне проекта (или: python backend/scripts/sverka.py [--vse] — с мероприятиями и «торнадо»).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

from app.domain.bayes import ObservationSet, group_lambdas, posterior  # noqa: E402
from app.domain.indices import IndicesCalculator, Variant  # noqa: E402
from app.domain.k3_intensity import synthetic_weather  # noqa: E402
from app.domain.k4_risk import K4Engine  # noqa: E402
from app.domain.measures import MeasureEvaluator, dissertation_measures  # noqa: E402
from app.domain.model import ReliabilityModel  # noqa: E402
from app.domain.overlap import kw_analytic  # noqa: E402
from app.domain.params import MethodParams  # noqa: E402
from app.domain.sensitivity import dissertation_variations, tornado  # noqa: E402
from app.infrastructure.csv_import import load_network  # noqa: E402

rows: list[tuple[str, str, float, float]] = []


def row(name: str, src: str, expected: float, got: float) -> None:
    rows.append((name, src, expected, got))


def fmt(x: float) -> str:
    return f"{x:.4g}".replace(".", ",")


def main() -> None:
    t0 = time.time()
    frag = load_network(ROOT / "data" / "fragment").network
    rbts = load_network(ROOT / "data" / "rbts_bus2").network

    # RBTS Bus 2
    m = ReliabilityModel(rbts, MethodParams(deterministic_times=True, check_power_flow=False))
    s = IndicesCalculator(m).compute().system[Variant.FACT]
    for name, e, g in (("RBTS: SAIFI сети", 0.2482, s.saifi), ("RBTS: SAIDI сети, ч", 3.613, s.saidi),
                       ("RBTS: CAIDI, ч", 14.55, s.caidi), ("RBTS: ENS, МВт·ч", 37.75, s.ens_classic_mwh)):
        row(name, "разд. 8 (В1)", e, g)

    # Глава 2
    p2 = MethodParams()
    w = synthetic_weather(p2)
    m2 = ReliabilityModel(frag, p2, weather=w)
    r2 = IndicesCalculator(m2).compute()
    row("π(узел 10, отказ 7)", "табл. 2.7", 0.311, m2.pi(("element", 7), 10))
    row("π(узел 14, отказ 11)", "табл. 2.7", 0.387, m2.pi(("element", 11), 14))
    for n, (u0, u, u1) in {8: (2.44, 1.91, 1.91), 10: (4.07, 3.17, 2.35), 14: (4.52, 3.49, 2.68)}.items():
        row(f"U⁰ узла {n}, ч", "разд. 8 (В2)", u0, r2.nodes[Variant.PI0][n].u_h)
        row(f"U узла {n}, ч", "разд. 8", u, r2.nodes[Variant.FACT][n].u_h)
        row(f"U¹ узла {n}, ч", "разд. 8", u1, r2.nodes[Variant.PI1][n].u_h)
    row("SAIDI сети U, ч", "разд. 8", 2.48, r2.system[Variant.FACT].saidi)
    row("Кр сети", "разд. 8 (В2)", 0.71, r2.kr_system or 0.0)
    row("SAIFI", "разд. 8", 0.77, r2.system[Variant.FACT].saifi)
    for n, e in {8: 1.64, 10: 3.85, 12: 2.05, 14: 3.92}.items():
        row(f"ENS узла {n}, МВт·ч", "табл. 2.8", e, r2.nodes[Variant.FACT][n].ens_mwh or 0.0)
    row("K_w по (2.34)", "разд. 8", 16.84, kw_analytic(0.02, 0.5, 2.0))
    k4 = K4Engine(m2, w).result().saidi
    row("К4: среднее SAIDI, ч", "разд. 8", 2.49, k4.mean)
    row("К4: SAIDI₉₀, ч", "разд. 8", 6.1, k4.q90)
    row("К4: R", "разд. 8", 0.23, k4.r)

    # Глава 3
    p3 = MethodParams(switches_fail=True)
    ml = ReliabilityModel(frag, p3, weather=w)
    lam = group_lambdas(ml.modes)
    b = posterior(lam, ObservationSet.from_counts(10, 3, {"trafos": 0}, list(lam)))
    row("θ ВЛ (апостериорное среднее)", "разд. 8", 0.247, b.groups["lines"].mean)
    theta = {"lines": 0.247, "breakers": 0.900, "trafos": 0.873, "other": 0.919}
    m3 = ReliabilityModel(frag, p3, multipliers=theta, weather=w)
    r3 = IndicesCalculator(m3).compute()
    row("SAIDI классический, ч", "разд. 8", 0.629, r3.system[Variant.PI1].saidi)
    row("SAIDI по методу, ч", "разд. 8", 0.772, r3.system[Variant.FACT].saidi)
    row("SAIFI (уточнённые)", "разд. 8", 0.249, r3.system[Variant.FACT].saifi)
    row("Кр сети (уточнённые)", "табл. 3.9 (В2)", 0.84, r3.kr_system or 0.0)
    k3 = K4Engine(m3, w).result().saidi
    row("R (уточнённые)", "разд. 8", 0.051, k3.r)
    row("SAIDI₉₀ (уточнённые), ч", "разд. 8", 2.34, k3.q90)

    if "--vse" in sys.argv:
        ev = MeasureEvaluator(frag, p3, w, theta)
        for ms in dissertation_measures(frag):
            e = ev.effect((ms,))
            exp = {"M1": 0.0520, "M2": 0.0139, "M3": 0.0678, "M4": 0.0441, "M5": 0.2417, "M6": 0.0587}[ms.code]
            row(f"{ms.code}: ΔSAIDI, ч", "табл. 3.13", exp, e.d_saidi)
        base, trs = tornado(frag, p3, w, theta, dissertation_variations())
        for tr in trs:
            row(f"«торнадо» {tr.name}: R верх.", "рис. 3.6", float("nan"), tr.r_high)

    print(f"{'Величина':38s} {'Источник':16s} {'Диссертация':>12s} {'Программа':>10s}  Отклонение")
    for name, src, e, g in rows:
        dev = "" if e != e or not e else f"{100 * (g / e - 1):+.1f} %".replace(".", ",")
        print(f"{name:38s} {src:16s} {fmt(e):>12s} {fmt(g):>10s}  {dev}")
    print(f"\nВремя расчёта: {time.time() - t0:.0f} с. «В1», «В2» — контрольные числа обновлены по решениям автора.")
    if "--vse" in sys.argv:
        print("M4: в glava3.py эффект завышен (см. docs/arhitektura.md, разд. 8); программа считает по узлам.")


if __name__ == "__main__":
    main()
