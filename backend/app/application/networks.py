"""Сценарии работы с сетью: загрузка из CSV/TOML, список проектов, сеть версии, расположение на схеме,
правка данных сети (новой версией)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from app.domain.entities import (
    Element,
    ElementKind,
    FailureParams,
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
from app.domain.failures import element_rate, switch_rate
from app.domain.ports import Position, VersionInfo
from app.domain.topology import TopologyModel
from app.infrastructure.csv_import import load_network

from .context import NotFound, UowFactory
from .dto import (
    ElementOut,
    LoadPointOut,
    NetworkIn,
    NetworkOut,
    PositionIn,
    ProjectOut,
    SwitchOut,
    TypeReliabilityOut,
    VersionOut,
    VertexOut,
)
from .layout import auto_layout, bar_buses, vertex_ids

ALLOWED_FILES = {
    "elements.csv", "switches.csv", "load_points.csv", "component_reliability.csv", "method_params.toml",
    "switches_dop.csv", "line_params.csv", "trafo_params.csv", "component_reliability_dop.csv", "ext_grid_dop.csv",
    "load_groups_dop.csv", "assumptions.toml",
}


def version_out(v: VersionInfo) -> VersionOut:
    return VersionOut(id=v.id, project_id=v.project_id, number=v.number, label=v.label, frozen=v.frozen,
                      created_at=v.created_at)


def network_from_dto(d: NetworkIn) -> Network:
    """DTO → доменная сеть; структура проверяется построением расчётного графа."""
    els = tuple(Element(
        id=e.id, name=e.name, kind=ElementKind(e.kind), from_vertex=e.from_vertex, to_vertex=e.to_vertex,
        normally_closed=e.normally_closed, length_km=e.length_km, vn_kv=e.vn_kv, bus=e.bus,
        line=LineParams(e.r0_ohm_km, e.x0_ohm_km or 0.0, e.i_max_a or 0.0, e.wire or "")
        if e.r0_ohm_km is not None else None,
        trafo=TrafoParams(e.sn_mva, e.uk_percent or 0.0, e.pk_kw or 0.0, e.trafo_type or "")
        if e.sn_mva is not None else None,
        failure=FailureParams(e.own_lam_per_year, e.own_t_repair_h)
        if e.own_lam_per_year is not None and e.own_t_repair_h is not None else None,
        voltage_boost_pu=e.voltage_boost_pu) for e in d.elements)
    sws = tuple(SwitchDevice(
        id=s.id, name=s.name, kind=SwitchKind(s.kind), vertex=s.vertex, place=SwitchPlace(s.place), element=s.element,
        normally_closed=s.normally_closed, abr=s.abr,
        failure=FailureParams(s.own_lam_per_year, s.own_t_repair_h)
        if s.own_lam_per_year is not None and s.own_t_repair_h is not None else None,
        q_stuck=s.q_stuck, t_switch_h=s.t_switch_h) for s in d.switches)
    lps = tuple(LoadPoint(lp.element, lp.feeder, LoadGroup(lp.group), lp.customers, lp.p_avg_mw, lp.p_peak_mw,
                          lp.customer_type) for lp in d.load_points)
    rel = tuple(TypeReliability(t.kind, t.lam_per_year, t.t_repair_h) for t in d.type_reliability)
    net = Network(d.name, els, sws, lps, rel, d.source_vertex)
    for lp in lps:
        if lp.p_peak_mw < lp.p_avg_mw:
            raise ValueError(f"Узел {lp.element}: P_max меньше P_ср")
    TopologyModel(net)  # ошибки структуры (нет вершины, нет источника, узел нагрузки не КТП) — здесь
    return net


class ImportNetwork:
    """Загрузить сеть из папки или из набора файлов (CSV/TOML) как новый проект или новую версию проекта."""

    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def from_folder(self, folder: Path, project_name: str, description: str = "", label: str = "исходные данные"
                    ) -> VersionOut:
        net = load_network(folder, name=project_name).network
        TopologyModel(net)
        with self.uow() as u:
            proj = u.networks.find_project(project_name) or u.networks.add_project(project_name, description)
            v = u.networks.add_version(proj.id, net, label=label)
            u.commit()
            return version_out(v)

    def from_files(self, files: dict[str, bytes], project_name: str, description: str = "") -> VersionOut:
        bad = sorted(set(files) - ALLOWED_FILES)
        if bad:
            raise ValueError(f"Неизвестные файлы: {', '.join(bad)}")
        if "elements.csv" not in files:
            raise ValueError("Нужен как минимум файл elements.csv")
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files.items():
                (Path(tmp) / name).write_bytes(data)
            return self.from_folder(Path(tmp), project_name, description, label="загружено из файлов")


class ListProjects:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def __call__(self) -> list[ProjectOut]:
        with self.uow() as u:
            return [ProjectOut(id=p.id, name=p.name, description=p.description, created_at=p.created_at,
                               versions=[version_out(v) for v in u.networks.list_versions(p.id)])
                    for p in u.networks.list_projects()]


class GetNetwork:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def __call__(self, version_id: int, auto: bool = False) -> NetworkOut:
        """``auto`` — вернуть автоматическую раскладку вместо сохранённой."""
        with self.uow() as u:
            v = u.networks.get_version(version_id)
            if v is None:
                raise NotFound(f"Версия сети {version_id} не найдена")
            net = u.networks.get_network(version_id)
            stored = {} if auto else {p.vertex: (p.x, p.y) for p in u.networks.get_positions(version_id)}
        layout = auto_layout(net)
        els = []
        for e in net.elements:
            rate = element_rate(net, e.id)
            els.append(ElementOut(
                id=e.id, name=e.name, kind=e.kind.value, from_vertex=e.from_vertex, to_vertex=e.to_vertex,
                normally_closed=e.normally_closed, length_km=e.length_km, vn_kv=e.vn_kv, bus=e.bus,
                wire=e.line.wire if e.line else None, r0_ohm_km=e.line.r0_ohm_km if e.line else None,
                x0_ohm_km=e.line.x0_ohm_km if e.line else None, i_max_a=e.line.i_max_a if e.line else None,
                trafo_type=e.trafo.type_name if e.trafo else None, sn_mva=e.trafo.sn_mva if e.trafo else None,
                uk_percent=e.trafo.uk_percent if e.trafo else None, pk_kw=e.trafo.pk_kw if e.trafo else None,
                own_lam_per_year=e.failure.lam_per_year if e.failure else None,
                own_t_repair_h=e.failure.t_repair_h if e.failure else None, voltage_boost_pu=e.voltage_boost_pu,
                lam_per_year=rate[0] if rate else None, t_repair_h=rate[1] if rate else None))
        sws = []
        for s in net.switches:
            rate = switch_rate(net, s.id)
            sws.append(SwitchOut(
                id=s.id, name=s.name, kind=s.kind.value, vertex=s.vertex, place=s.place.value, element=s.element,
                normally_closed=s.normally_closed, abr=s.abr,
                own_lam_per_year=s.failure.lam_per_year if s.failure else None,
                own_t_repair_h=s.failure.t_repair_h if s.failure else None, q_stuck=s.q_stuck,
                t_switch_h=s.t_switch_h, lam_per_year=rate[0] if rate else None,
                t_repair_h=rate[1] if rate else None))
        verts = []
        bars = bar_buses(net)
        for vid in vertex_ids(net):
            pe = net.element(vid) if net.has_element(vid) and not net.element(vid).kind.is_branch else None
            x, y = stored.get(vid, layout.get(vid, (0.0, 0.0)))
            verts.append(VertexOut(id=vid, kind=pe.kind.value if pe else "junction",
                                   name=pe.name if pe else f"Точка {vid}", vn_kv=pe.vn_kv if pe else None, x=x, y=y,
                                   bar=vid in bars))
        return NetworkOut(
            version=version_out(v), name=net.name, source_vertex=net.source_vertex, elements=els, switches=sws,
            load_points=[LoadPointOut(element=lp.element, feeder=lp.feeder, group=lp.group.value,
                                      customers=lp.customers, p_avg_mw=lp.p_avg_mw, p_peak_mw=lp.p_peak_mw,
                                      customer_type=lp.customer_type) for lp in net.load_points],
            type_reliability=[TypeReliabilityOut(kind=t.kind, lam_per_year=t.lam_per_year, t_repair_h=t.t_repair_h)
                              for t in net.type_reliability],
            vertices=verts, layout_saved=bool(stored))


class SavePositions:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def __call__(self, version_id: int, positions: list[PositionIn]) -> None:
        with self.uow() as u:
            if u.networks.get_version(version_id) is None:
                raise NotFound(f"Версия сети {version_id} не найдена")
            u.networks.save_positions(version_id, [Position(p.vertex, p.x, p.y) for p in positions])
            u.commit()


class SaveNetworkVersion:
    """Сохранить исправленные данные сети новой версией (исходная версия не меняется)."""

    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def __call__(self, version_id: int, data: NetworkIn) -> VersionOut:
        net = network_from_dto(data)
        with self.uow() as u:
            v = u.networks.get_version(version_id)
            if v is None:
                raise NotFound(f"Версия сети {version_id} не найдена")
            positions = u.networks.get_positions(version_id)
            known = set(vertex_ids(net))
            nv = u.networks.add_version(v.project_id, net, label=data.label, parent_id=version_id,
                                        positions=[p for p in positions if p.vertex in known])
            u.commit()
            return version_out(nv)
