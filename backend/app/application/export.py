"""Сценарии выгрузки: рисунки PNG (300 dpi) и отчёт по расчёту одним файлом Excel (таблицы + рисунки).

Построение рисунков и книги Excel — в слое инфраструктуры; здесь — состав таблиц и интерфейсы построителей.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from .context import NotFound, UowFactory


@dataclass(frozen=True)
class Sheet:
    title: str
    headers: list[str]
    rows: list[list[Any]]
    note: str = ""


class FigureRenderer(Protocol):
    def render(self, name: str, data: Mapping[str, Any]) -> bytes: ...


class WorkbookWriter(Protocol):
    def write(self, sheets: list[Sheet], images: list[tuple[str, bytes]]) -> bytes: ...


PARAM_LABELS = {
    "t_switch_h": "Среднее время переключений τ, ч",
    "t_switch_cv": "ν(τ)",
    "line_repair_cv": "ν(D) ВЛ",
    "other_repair_cv": "ν(D) оборудования",
    "u_bus_pu": "Напряжение шин 10 кВ, о.е.",
    "u_min_pu": "Umin, о.е.",
    "u_max_pu": "Umax, о.е.",
    "cos_phi": "cos φ",
    "p_bad": "Доля часов непогоды p",
    "q_bad": "Доля отказов ВЛ в непогоду q",
    "m_bad": "Удлинение ремонта ВЛ в непогоду m",
    "d_bad_h": "Длительность эпизода непогоды, ч",
    "alpha": "Темп старения α",
    "saidi_norm_h": "Норматив SAIDI, ч",
    "switches_fail": "Выключатели отказывают",
    "check_power_flow": "Проверка режима (К1)",
    "pi_weighting": "Веса часов в π",
    "weather_years": "Длина метеоряда, лет",
    "k4_samples": "Объём выборки К4",
}


def indices_sheets(r: Mapping[str, Any]) -> list[Sheet]:
    nodes = {v: {x["node"]: x for x in r["nodes"][v]} for v in ("U0", "U", "U1")}
    rows = []
    for n, x in nodes["U"].items():
        rows.append([x["name"], x["lam"], nodes["U0"][n]["u_h"], x["u_h"], nodes["U1"][n]["u_h"], x["r_h"],
                     r["kr_node"].get(str(n)), r["kr_ens_node"].get(str(n)), x["ens_mwh"], x["maifi"]])
    s = r["system"]
    sys_rows = [[lab, s["U0"][k], s["U"][k], s["U1"][k]] for k, lab in (
        ("saifi", "SAIFI, 1/год"), ("saidi", "SAIDI, ч/год"), ("caidi", "CAIDI, ч"), ("asai", "ASAI"),
        ("maifi", "MAIFI, 1/год"), ("ens_mwh", "ENS, МВт·ч/год"))]
    sys_rows.append(["Кр сети (по SAIDI)", None, r["kr_system"], None])
    sys_rows.append(["Кр сети (по ENS)", None, r["kr_ens_system"], None])
    return [
        Sheet("Показатели узлов",
              ["Узел", "λ, 1/год", "U⁰, ч/год", "U, ч/год", "U¹, ч/год", "r, ч", "Кр", "Кр по ENS", "ENS, МВт·ч/год",
               "MAIFI, 1/год"], rows, "U⁰ — резерв не работает (π ≡ 0); U — по режиму; U¹ — идеальный резерв (π ≡ 1)"),
        Sheet("Показатели сети", ["Показатель", "U⁰ (π ≡ 0)", "По методу (U)", "Классический (U¹, π ≡ 1)"], sys_rows),
        Sheet("Отказ × узел", ["Отказ", "Узел", "Категория", "π", "r, ч", "λ, 1/год"],
              [[x["failure_name"], x["node"], x["category"], x["pi"], x["r_h"], x["lam"]] for x in r["rows"]]),
        Sheet("Допустимость перевода", ["Отказ", "Узел", "π"],
              [[m["failure_name"], m["node"], m["pi"]] for m in r["transfer_maps"]]),
    ]


def k4_sheets(r: Mapping[str, Any]) -> list[Sheet]:
    b = r["base"]
    nw = r.get("no_weather")
    stat_rows = []
    for k, lab in (("mean", "Среднее SAIDI, ч"), ("sd", "Ст. отклонение SAIDI, ч"), ("q90", "SAIDI₉₀, ч"),
                   ("r", f"R = P(SAIDI > {r['norm_h']} ч)")):
        stat_rows.append([lab, b["saidi"][k], nw["saidi"][k] if nw else None])
    for k, lab in (("mean", "Среднее SAIFI, 1/год"), ("sd", "Ст. отклонение SAIFI"), ("q90", "SAIFI₉₀")):
        stat_rows.append([lab, b["saifi"][k], nw["saifi"][k] if nw else None])
    sheets = [Sheet("К4", ["Показатель", "С учётом погоды", "Без учёта погоды"], stat_rows),
              Sheet("Функция превышения SAIDI", ["s, ч", "P(SAIDI > s)"],
                    [[x, p] for x, p in zip(b["saidi_exceedance"]["x"], b["saidi_exceedance"]["p"], strict=True)])]
    if r.get("forecast"):
        sheets.append(Sheet("Прогноз", ["Год", "Среднее SAIDI, ч", "SAIDI₉₀, ч", "R"],
                            [[f["year"], f["mean"], f["q90"], f["r"]] for f in r["forecast"]]))
    if r.get("delta_r"):
        sheets.append(Sheet("Вклад ΔR", ["Элемент", "ΔR"], [[x["name"], x["delta_r"]] for x in r["delta_r"]]))
    return sheets


def sensitivity_sheets(r: Mapping[str, Any]) -> list[Sheet]:
    return [Sheet("Чувствительность", ["Параметр", "R при нижнем значении", "R при верхнем значении", "R базовый"],
                  [[x["name"], x["r_low"], x["r_high"], r["base_r"]] for x in r["rows"]])]


def bayes_sheets(r: Mapping[str, Any]) -> list[Sheet]:
    o = r["observation"]
    rows = [[g["label"], g["lam_lit"], g["theta_mean"], g["theta_q05"], g["theta_q95"], g["lam_post"]]
            for g in r["groups"]]
    rows.append(["Всего", None, None, None, None, r["lam_total"]["mean"]])
    k = [[lab, r[key]["mean"], r[key]["q90"], r[key]["r"]] for key, lab in (
        ("k4_literature", "Литературные параметры"), ("k4_plugin", "Апостериорные средние θ"),
        ("k4_predictive", "Прогнозное (байес)"))]
    rd = r["r_draws"]
    k.append(["R по выборкам θ: 5 % / медиана / 95 %", None, None,
              f"{rd['q05']:.3f} / {rd['median']:.3f} / {rd['q95']:.3f}"])
    note = (f"Наблюдения: {o['total']} отказов за {o['years']} лет; по группам: {o['by_group'] or '—'}; "
            f"θ ~ Gamma(a, a), a = {r['a_prior']}")
    return [Sheet("Байес — группы", ["Группа", "Λлит, 1/год", "θ (среднее)", "θ 5 %", "θ 95 %", "Λ уточн., 1/год"],
                  rows, note),
            Sheet("Байес — К4", ["Вариант", "Среднее SAIDI, ч", "SAIDI₉₀, ч", "R"], k)]


def measures_sheets(r: Mapping[str, Any]) -> list[Sheet]:
    head = ["Мероприятие", "c", "ΔSAIDI, ч", "ΔR", "R после", "SAIDI₉₀ после, ч", "E_S = ΔSAIDI/c", "E_R = ΔR/c",
            "κ = ΔR/ΔSAIDI"]

    def row(x: Mapping[str, Any], name: str) -> list[Any]:
        return [name, x["cost"], x["d_saidi"], x["d_r"], x["r"], x["q90"], x["e_s"], x["e_r"], x["kappa"]]

    rows = [row(x, f"{x['codes'][0]} {x['names'][0]}") for x in r["measures"]]
    prog = [row(x, " + ".join(x["codes"])) for x in r.get("programs", [])]
    if r.get("best"):
        prog.append(row(r["best"], f"Лучшая при бюджете {r['best']['budget']:g}: " + " + ".join(r["best"]["codes"])))
    b = r["base"]
    note = f"Исходный вариант: среднее SAIDI {b['mean']:.3f} ч, SAIDI₉₀ {b['q90']:.2f} ч, R {b['r']:.4f}"
    out = [Sheet("Мероприятия", head, rows, note)]
    if prog:
        out.append(Sheet("Программы мероприятий", head, prog, note))
    return out


class ExportReport:
    def __init__(self, uow: UowFactory, figures: FigureRenderer, writer: WorkbookWriter) -> None:
        self.uow, self.figures, self.writer = uow, figures, writer

    def _runs(self, run_ids: list[int]) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
        out = []
        with self.uow() as u:
            for rid in run_ids:
                r = u.runs.get(rid)
                if r is None:
                    raise NotFound(f"Расчёт {rid} не найден")
                if r.status != "done" or r.result is None:
                    raise ValueError(f"Расчёт {rid} ещё не завершён")
                out.append((r.kind, r.result, r.inputs))
        return out

    def figure(self, run_id: int, name: str, failure: str | None = None, node: int | None = None) -> bytes:
        (kind, result, _), = self._runs([run_id])
        if name == "transfer_map":
            maps = result.get("transfer_maps", [])
            item = next((m for m in maps if m["failure"] == failure and m["node"] == node), None)
            if item is None:
                raise NotFound("Нет карты допустимости для этой пары «отказ — узел»")
            return self.figures.render(name, item)
        need = {"node_u": "indices", "exceedance": "k4", "delta_r": "k4", "forecast": "k4", "tornado": "sensitivity",
                "bayes_dists": "bayes", "bayes_exceedance": "bayes", "measures": "measures"}
        if need.get(name) != kind:
            raise ValueError(f"Рисунок «{name}» строится по расчёту другого вида")
        return self.figures.render(name, result)

    def workbook(self, run_ids: list[int], table: str | None = None) -> bytes:
        sheets: list[Sheet] = []
        images: list[tuple[str, bytes]] = []
        params_done = False
        for kind, result, inputs in self._runs(run_ids):
            if not params_done:
                ps = inputs.get("params", {})
                rows = [[PARAM_LABELS[k], v] for k, v in ps.items() if k in PARAM_LABELS]
                rows += [[f"θ ({g})", v] for g, v in inputs.get("theta", {}).items()]
                sheets.append(Sheet("Параметры", ["Параметр", "Значение"], rows))
                params_done = True
            if kind == "indices":
                sheets += indices_sheets(result)
                images.append(("Годовая продолжительность перерывов по узлам", self.figures.render("node_u", result)))
            elif kind == "k4":
                sheets += k4_sheets(result)
                images.append(("Функция превышения годового SAIDI", self.figures.render("exceedance", result)))
                if result.get("delta_r"):
                    images.append(("Вклад элементов в риск ΔR", self.figures.render("delta_r", result)))
                if result.get("forecast"):
                    images.append(("Прогноз по годам", self.figures.render("forecast", result)))
            elif kind == "sensitivity":
                sheets += sensitivity_sheets(result)
                images.append(("Чувствительность риска R", self.figures.render("tornado", result)))
            elif kind == "bayes":
                sheets += bayes_sheets(result)
                images.append(("Априорные и апостериорные распределения", self.figures.render("bayes_dists", result)))
                images.append(("Функция превышения SAIDI: литература и байесовский прогноз",
                               self.figures.render("bayes_exceedance", result)))
            elif kind == "measures":
                sheets += measures_sheets(result)
                images.append(("Эффект мероприятий", self.figures.render("measures", result)))
        if table is not None:
            sheets = [s for s in sheets if s.title == table]
            images = []
            if not sheets:
                raise NotFound(f"Нет таблицы «{table}»")
        return self.writer.write(sheets, images)
