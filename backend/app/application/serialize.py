"""Преобразование доменных объектов и результатов в простые словари (JSON) — для хранения и ответа API."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

import numpy as np

from app.domain.entities import Network
from app.domain.failures import GROUP_LABELS, FailureKey
from app.domain.indices import IndicesResult, Variant
from app.domain.k4_risk import K4Result, K4Stats
from app.domain.model import ReliabilityModel
from app.domain.simulation import short_name
from app.domain.topology import Category

APP_VERSION = "0.2.0"


def key_str(k: FailureKey) -> str:
    """("element", 7) -> "element:7"."""
    return f"{k[0]}:{k[1]}"


def key_parse(s: str) -> FailureKey:
    kind, n = s.split(":")
    if kind not in ("element", "switch"):
        raise ValueError(f"Неизвестный объект отказа: {s}")
    return (kind, int(n))  # type: ignore[return-value]


def network_dict(net: Network) -> dict[str, Any]:
    d = asdict(net)
    d.pop("_by_id", None)
    d.pop("_sw_by_id", None)
    return d


def input_hash(kind: str, payload: dict[str, Any]) -> str:
    """Хэш входных данных расчёта: одинаковые входные данные — готовый результат без пересчёта."""
    raw = json.dumps({"kind": kind, "app": APP_VERSION, **payload}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def stats_dict(s: K4Stats) -> dict[str, float]:
    return {"mean": s.mean, "sd": s.sd, "q90": s.q90, "r": s.r if s.r == s.r else None}  # type: ignore[dict-item]


MONTHS = ("янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")


def transfer_map(delta: np.ndarray) -> list[list[float]]:
    """Карта допустимости перевода (рис. 2.6): доля дней с δ = 1 по месяцам (12) и часам суток (24)."""
    h = delta.shape[0]
    d = delta.astype(float)
    day = np.arange(h) // 24
    month = np.minimum((day / 30.42).astype(int), 11)
    out = []
    for m in range(12):
        sel = d[month == m]
        n = sel.shape[0] // 24
        out.append(sel[: n * 24].reshape(n, 24).mean(axis=0).round(4).tolist() if n else [0.0] * 24)
    return out


def indices_dict(model: ReliabilityModel, res: IndicesResult) -> dict[str, Any]:
    names = {lp.element: short_name(model.network.element(lp.element).name, lp.element)
             for lp in model.network.load_points}
    nodes = {
        v.value: [{"node": n, "name": names.get(n, str(n)), "lam": x.lam, "u_h": x.u_h, "r_h": x.r_h, "maifi": x.maifi,
                   "ens_mwh": x.ens_mwh, "ens_classic_mwh": x.ens_classic_mwh} for n, x in res.nodes[v].items()]
        for v in Variant
    }
    system = {v.value: asdict(res.system[v]) for v in Variant}
    rows = [{"failure": key_str(r.failure), "failure_name": r.failure_name, "node": r.node,
             "category": r.category.value, "pi": r.pi, "r_h": r.r_h, "lam": r.lam} for r in res.rows]
    maps = []
    for case in model.cases.values():
        for node, cat in case.topo.categories.items():
            d = case.delta(node)
            if d is not None and cat in (Category.C2, Category.C2_ABR):
                maps.append({"failure": key_str(case.mode.key), "failure_name": case.mode.name, "node": node,
                             "pi": float(d.mean()), "map": transfer_map(d)})
    return {
        "nodes": nodes, "system": system,
        "kr_node": {str(k): v for k, v in res.kr_node.items()}, "kr_system": res.kr_system,
        "kr_ens_node": {str(k): v for k, v in res.kr_ens_node.items()}, "kr_ens_system": res.kr_ens_system,
        "rows": rows, "transfer_maps": maps, "months": list(MONTHS),
    }


def indices_rows(res: IndicesResult) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Строки таблиц res_node и res_system."""
    nodes = [{"variant": v.value, "node": n, "lam": x.lam, "u_h": x.u_h, "r_h": x.r_h, "maifi": x.maifi,
              "ens_mwh": x.ens_mwh, "kr": res.kr_node.get(n) if v is Variant.FACT else None}
             for v in Variant for n, x in res.nodes[v].items()]
    system = [{"variant": v.value, "saifi": s.saifi, "saidi": s.saidi, "caidi": s.caidi, "asai": s.asai,
               "maifi": s.maifi, "ens_mwh": s.ens_mwh, "kr": res.kr_system if v is Variant.FACT else None}
              for v, s in res.system.items()]
    return nodes, system


def pmf_curve(pmf: np.ndarray, dx: float, x_max: float) -> dict[str, list[float]]:
    """Функция превышения P(X > x) на сетке до x_max (для графика)."""
    n = min(int(round(x_max / dx)) + 1, pmf.shape[0])
    exceed = 1 - np.cumsum(pmf)[:n]
    step = max(1, n // 800)
    return {"x": (np.arange(n)[::step] * dx).round(4).tolist(), "p": np.clip(exceed[::step], 0, 1).round(6).tolist()}


def k4_dict(res: K4Result) -> dict[str, Any]:
    return {
        "saidi": stats_dict(res.saidi), "saifi": stats_dict(res.saifi),
        "lam_years": {"mean": float(res.lam_years.mean()), "min": float(res.lam_years.min()),
                      "max": float(res.lam_years.max())},
        "saidi_exceedance": pmf_curve(res.saidi_pmf, res.dx_saidi, 20.0),
        "saifi_exceedance": pmf_curve(res.saifi_pmf, res.dx_saifi, 5.0),
    }


def group_label(g: str) -> str:
    return GROUP_LABELS.get(g, g)
