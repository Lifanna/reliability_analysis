"""Рисунки для диссертации (PNG, 300 dpi, белый фон) по результатам расчётов — в стиле рисунков глав 2–3:
шрифт без засечек, сетка, подписи осей на русском, десятичная запятая."""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

# палитра (категориальные цвета в постоянном порядке; последовательная — одна гамма синего)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GRAY, TEXT = "#666666", "#191919"
BLUES = LinearSegmentedColormap.from_list("blues", ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#0e3d7e"])
COMMA = FuncFormatter(lambda v, _p: f"{v:g}".replace(".", ","))
MONTHS = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def _fmt(x: float, n: int = 2) -> str:
    return f"{x:.{n}f}".replace(".", ",")


def _style() -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": "#888888",
                         "axes.labelcolor": TEXT, "xtick.color": TEXT, "ytick.color": TEXT,
                         "axes.spines.top": False, "axes.spines.right": False})


def _png(fig: Any) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def node_u(indices: Mapping[str, Any]) -> bytes:
    """Годовая продолжительность перерывов U⁰, U, U¹ по узлам и Кр (как рис. 2.7)."""
    _style()
    nodes = indices["nodes"]
    names = [x["name"] for x in nodes["U"]]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    w = 0.27
    series = [("U0", "U⁰ — резерв не работает", BLUE), ("U", "U — по режиму", ORANGE),
              ("U1", "U¹ — идеальный резерв", AQUA)]
    top = max(x["u_h"] for v in nodes.values() for x in v)
    for j, (k, lab, c) in enumerate(series):
        xs = [i + (j - 1) * w for i in range(len(names))]
        ax.bar(xs, [x["u_h"] for x in nodes[k]], w * 0.92, label=lab, color=c, zorder=3)
    for i, x in enumerate(nodes["U"]):
        kr = indices["kr_node"].get(str(x["node"]))
        if kr is not None:
            ax.text(i, top * 1.04, f"Кр = {_fmt(kr)}", ha="center", fontsize=9, color=TEXT)
    ax.set_xticks(range(len(names)), names)
    ax.set_ylabel("U, ч/год")
    ax.set_ylim(0, top * 1.22)
    ax.yaxis.set_major_formatter(COMMA)
    ax.grid(axis="y", alpha=0.3, zorder=0)
    ax.legend(fontsize=8.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12), frameon=False)
    return _png(fig)


def transfer_map(item: Mapping[str, Any]) -> bytes:
    """Доля дней с допустимым переводом по месяцам и часам (как рис. 2.6)."""
    _style()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    im = ax.imshow(item["map"], aspect="auto", cmap=BLUES, vmin=0, vmax=1)
    ax.set_yticks(range(12), MONTHS)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("Час суток")
    ax.set_title(f"{item['failure_name']} → узел {item['node']}: π = {_fmt(item['pi'], 3)}", fontsize=10)
    cb = fig.colorbar(im, label="Доля дней с δ = 1")
    cb.ax.yaxis.set_major_formatter(COMMA)
    ax.spines[:].set_visible(False)
    return _png(fig)


def exceedance(k4: Mapping[str, Any]) -> bytes:
    """Функция превышения годового SAIDI с нормативом, R и SAIDI₉₀ (как рис. 2.10)."""
    _style()
    base = k4["base"]
    s = base["saidi"]
    norm = k4["norm_h"]
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    if "no_weather" in k4:
        c = k4["no_weather"]["saidi_exceedance"]
        ax.plot(c["x"], c["p"], "--", color=ORANGE, lw=1.6, label="без учёта погоды (простой пуассоновский поток)")
    c = base["saidi_exceedance"]
    ax.plot(c["x"], c["p"], color=BLUE, lw=2, label="с учётом погоды (К3 + К4)")
    ax.axvline(norm, color=GRAY, ls=":", lw=1.5)
    ax.text(norm + 0.12, 0.72, f"норматив {_fmt(norm, 1)} ч\nR = {_fmt(s['r'], 3)}", fontsize=9, color=TEXT)
    ax.axvline(s["q90"], color=GRAY, ls="-.", lw=1.2)
    ax.text(s["q90"] + 0.12, 0.45, f"SAIDI₉₀ = {_fmt(s['q90'], 2)} ч", fontsize=9, color=TEXT)
    ax.set_xlim(0, max(12.0, s["q90"] * 1.4))
    ax.set_ylim(0, 1)
    ax.set_xlabel("SAIDI за год, ч")
    ax.set_ylabel("P(SAIDI > s)")
    ax.xaxis.set_major_formatter(COMMA)
    ax.yaxis.set_major_formatter(COMMA)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9, frameon=True, framealpha=0.95, edgecolor="none", loc="upper right")
    return _png(fig)


def delta_r(k4: Mapping[str, Any], top: int = 12) -> bytes:
    """Вклад элементов в риск ΔR (как рис. 2.11, 3.5)."""
    _style()
    items = [x for x in k4.get("delta_r", []) if x["delta_r"] > 0][:top][::-1]
    fig, ax = plt.subplots(figsize=(8, max(2.5, 0.38 * len(items) + 1)))
    ax.barh([x["name"] for x in items], [x["delta_r"] for x in items], color=BLUE, height=0.6, zorder=3)
    vmax = max((x["delta_r"] for x in items), default=1.0)
    for j, x in enumerate(items):
        ax.text(x["delta_r"] + vmax * 0.01, j, _fmt(x["delta_r"], 4), va="center", fontsize=8.5, color=TEXT)
    ax.set_xlim(0, vmax * 1.18)
    ax.set_xlabel("ΔR — снижение риска при абсолютной надёжности элемента")
    ax.xaxis.set_major_formatter(COMMA)
    ax.grid(axis="x", alpha=0.3, zorder=0)
    return _png(fig)


def forecast(k4: Mapping[str, Any]) -> bytes:
    """Прогноз по годам с учётом старения: SAIDI (среднее, SAIDI₉₀) и R — два графика, одна ось у каждого."""
    _style()
    rows: Sequence[Mapping[str, Any]] = k4["forecast"]
    years = [r["year"] for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.5, 3.8))
    a1.plot(years, [r["mean"] for r in rows], "o-", color=BLUE, lw=2, label="среднее SAIDI")
    a1.plot(years, [r["q90"] for r in rows], "s--", color=ORANGE, lw=2, label="SAIDI₉₀")
    a1.set_ylabel("SAIDI за год, ч")
    a1.legend(fontsize=9, frameon=False)
    a2.plot(years, [r["r"] for r in rows], "o-", color=BLUE, lw=2)
    a2.set_ylabel(f"R = P(SAIDI > {_fmt(k4['norm_h'], 1)} ч)")
    for a in (a1, a2):
        a.set_xlabel("Год")
        a.set_xticks(years)
        a.yaxis.set_major_formatter(COMMA)
        a.grid(alpha=0.3)
    fig.tight_layout()
    return _png(fig)


def tornado(sens: Mapping[str, Any]) -> bytes:
    """Чувствительность риска R к параметрам модели (как рис. 3.6)."""
    _style()
    base = sens["base_r"]
    rows = list(sens["rows"])[::-1]
    fig, ax = plt.subplots(figsize=(8.5, max(3.0, 0.5 * len(rows) + 1)))
    for j, r in enumerate(rows):
        ax.barh(j, r["r_low"] - base, left=base, color=BLUE, height=0.6, zorder=3)
        ax.barh(j, r["r_high"] - base, left=base, color=ORANGE, height=0.6, zorder=3)
    ax.axvline(base, color=TEXT, lw=1)
    ax.set_yticks(range(len(rows)), [r["name"] for r in rows])
    ax.set_xlabel("R")
    ax.xaxis.set_major_formatter(COMMA)
    ax.grid(axis="x", alpha=0.3, zorder=0)
    ax.legend(handles=[Patch(color=BLUE, label="нижнее значение параметра"),
                       Patch(color=ORANGE, label="верхнее значение")], fontsize=8.5, frameon=False, loc="lower right")
    return _png(fig)


FIGURES = {
    "node_u": "Годовая продолжительность перерывов по узлам",
    "transfer_map": "Карта допустимости перевода",
    "exceedance": "Функция превышения годового SAIDI",
    "delta_r": "Вклад элементов в риск ΔR",
    "forecast": "Прогноз по годам",
    "tornado": "Чувствительность риска R",
}
