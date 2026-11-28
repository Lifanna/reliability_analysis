"""Импорт сети из папки с CSV/TOML (формат исходных данных диссертации, разделитель «;»).

Основные файлы: elements.csv, switches.csv, load_points.csv, component_reliability.csv, method_params.toml.
Дополнения (если есть, файлы *_dop.csv рядом с основными): switches_dop.csv, line_params.csv, trafo_params.csv,
component_reliability_dop.csv, ext_grid_dop.csv, load_groups_dop.csv. Столбец ``et`` у аппаратов:
l — конец линии, t — конец трансформатора, b — между шинами (``element`` — вторые шины), n — перед КТП.
"""

from __future__ import annotations

import csv
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.entities import (
    Element,
    ElementKind,
    LineParams,
    LoadGroup,
    LoadPoint,
    Network,
    SwitchDevice,
    SwitchKind,
    SwitchPlace,
    TrafoParams,
    TypeReliability,
)

_PLACE = {"l": SwitchPlace.BRANCH_END, "t": SwitchPlace.BRANCH_END, "b": SwitchPlace.BUS_COUPLER,
          "n": SwitchPlace.LOAD_TAP}
_KIND_SHORT = {SwitchKind.BREAKER: "Q", SwitchKind.FUSE: "ПК", SwitchKind.RECLOSER: "Р",
               SwitchKind.DISCONNECTOR: "QS", SwitchKind.TIE: "Т"}


@dataclass(frozen=True)
class ImportedNetwork:
    network: Network
    method_options: dict[str, Any]  # параметры из method_params.toml


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f, delimiter=";")]


def _f(s: str | None) -> float | None:
    return float(s.replace(",", ".")) if s not in (None, "") else None


def _i(s: str | None) -> int | None:
    return int(float(s)) if s not in (None, "") else None


def _flag(s: str | None, default: bool = True) -> bool:
    return default if s in (None, "") else s.strip().lower() in ("1", "true", "да", "yes")


def _group(customer_type: str) -> LoadGroup:
    t = customer_type.lower()
    if "с/х" in t or "пром" in t or t.startswith("ind") or "agri" in t:
        return LoadGroup.RURAL
    if "коммун" in t or t.startswith(("comm", "gov", "inst")):
        return LoadGroup.COMMUNAL
    return LoadGroup.DOMESTIC


def load_network(folder: str | Path, name: str | None = None) -> ImportedNetwork:
    """Прочитать сеть из папки ``folder``."""
    d = Path(folder)
    lines = {_i(r["element"]): r for r in _rows(d / "line_params.csv")}
    trafos = {_i(r["element"]): r for r in _rows(d / "trafo_params.csv")}
    ext_bus = {_i(r["element"]): _i(r["bus"]) for r in _rows(d / "ext_grid_dop.csv")}
    asm_bus: int | None = None
    if (d / "assumptions.toml").exists():
        asm_bus = tomllib.loads((d / "assumptions.toml").read_text(encoding="utf-8")).get(
            "ext_grid", {}).get("bus_element")

    elements: list[Element] = []
    for r in _rows(d / "elements.csv"):
        eid = _i(r["element"])
        assert eid is not None
        kind = ElementKind(r["type"])
        lp = lines.get(eid)
        tp = trafos.get(eid)
        elements.append(Element(
            id=eid, name=r.get("name", "") or f"{kind.value} {eid}", kind=kind,
            from_vertex=_i(r.get("from")), to_vertex=_i(r.get("to")),
            normally_closed=_flag(r.get("normally_closed")),
            length_km=_f(r.get("length_km")), vn_kv=_f(r.get("vn_kv")),
            bus=ext_bus.get(eid, asm_bus if kind is ElementKind.EXT_GRID else None),
            line=LineParams(_f(lp["r0_ohm_km"]) or 0.0, _f(lp["x0_ohm_km"]) or 0.0, _f(lp["i_max_a"]) or 0.0,
                            lp.get("wire", "")) if lp else None,
            trafo=TrafoParams(_f(tp["sn_mva"]) or 0.0, _f(tp.get("uk_percent")) or 0.0,
                              _f(tp.get("pk_kw")) or 0.0, tp.get("type", "")) if tp else None,
        ))

    switches: list[SwitchDevice] = []
    for fname in ("switches.csv", "switches_dop.csv"):
        for r in _rows(d / fname):
            sid = _i(r.get("switch")) or (max((s.id for s in switches), default=0) + 1)
            skind = SwitchKind(r["kind"])
            bus, el = _i(r["bus"]), _i(r["element"])
            assert bus is not None and el is not None
            switches.append(SwitchDevice(
                id=sid, name=r.get("name") or f"{_KIND_SHORT[skind]} {bus}–{el}", kind=skind, vertex=bus,
                place=_PLACE[r.get("et", "l") or "l"], element=el,
                normally_closed=_flag(r.get("closed")), abr=_flag(r.get("abr"), default=False),
            ))

    groups = {_i(r["element"]): LoadGroup(r["group"]) for r in _rows(d / "load_groups_dop.csv")}
    load_points = tuple(
        LoadPoint(element=eid, feeder=r.get("feeder", ""), group=groups.get(eid) or _group(r.get("customer_type", "")),
                  customers=int(float(r["customers"])), p_avg_mw=_f(r["p_avg_mw"]) or 0.0,
                  p_peak_mw=_f(r["p_peak_mw"]) or 0.0, customer_type=r.get("customer_type", ""))
        for r in _rows(d / "load_points.csv")
        if (eid := _i(r["element"])) is not None
    )

    rel: list[TypeReliability] = []
    for fname in ("component_reliability.csv", "component_reliability_dop.csv"):
        for r in _rows(d / fname):
            lam = _f(r.get("lambda_per_year") or r.get("lambda"))
            t = _f(r.get("t_restore_h") or r.get("t_rest_h"))
            assert lam is not None and t is not None
            rel.append(TypeReliability(r["type"], lam, t))

    opts: dict[str, Any] = {}
    mp = d / "method_params.toml"
    if mp.exists():
        data = tomllib.loads(mp.read_text(encoding="utf-8"))
        opts = dict(data.get("params", data))
    source = next((e.id for e in elements if e.kind is ElementKind.EXT_GRID), asm_bus)
    if source is None:
        raise ValueError("Не задан источник питания (элемент ext_grid или [ext_grid] bus_element)")

    net = Network(name=name or d.name, elements=tuple(elements), switches=tuple(switches),
                  load_points=load_points, type_reliability=tuple(rel), source_vertex=int(source))
    return ImportedNetwork(net, opts)
