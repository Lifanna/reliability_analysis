"""Сценарии работы с сетью: загрузка из CSV/TOML, список проектов, сеть версии, положение элементов на схеме."""

from __future__ import annotations

import tempfile
from pathlib import Path

from app.domain.failures import element_rate, switch_rate
from app.domain.ports import Position, VersionInfo
from app.infrastructure.csv_import import load_network

from .context import NotFound, UowFactory
from .dto import (
    ElementOut,
    LoadPointOut,
    NetworkOut,
    PositionIn,
    ProjectOut,
    SwitchOut,
    TypeReliabilityOut,
    VersionOut,
)

ALLOWED_FILES = {
    "elements.csv", "switches.csv", "load_points.csv", "component_reliability.csv", "method_params.toml",
    "switches_dop.csv", "line_params.csv", "trafo_params.csv", "component_reliability_dop.csv", "ext_grid_dop.csv",
    "load_groups_dop.csv", "assumptions.toml",
}


def _version_out(v: VersionInfo) -> VersionOut:
    return VersionOut(id=v.id, project_id=v.project_id, number=v.number, label=v.label, frozen=v.frozen,
                      created_at=v.created_at)


class ImportNetwork:
    """Загрузить сеть из папки или из набора файлов (CSV/TOML) как новый проект или новую версию проекта."""

    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def from_folder(self, folder: Path, project_name: str, description: str = "", label: str = "исходные данные"
                    ) -> VersionOut:
        net = load_network(folder, name=project_name).network
        with self.uow() as u:
            proj = u.networks.find_project(project_name) or u.networks.add_project(project_name, description)
            v = u.networks.add_version(proj.id, net, label=label)
            u.commit()
            return _version_out(v)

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
                               versions=[_version_out(v) for v in u.networks.list_versions(p.id)])
                    for p in u.networks.list_projects()]


class GetNetwork:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def __call__(self, version_id: int) -> NetworkOut:
        with self.uow() as u:
            v = u.networks.get_version(version_id)
            if v is None:
                raise NotFound(f"Версия сети {version_id} не найдена")
            net = u.networks.get_network(version_id)
            pos = {(p.kind, p.number): p for p in u.networks.get_positions(version_id)}
        els = []
        for e in net.elements:
            rate = element_rate(net, e.id)
            p = pos.get(("element", e.id))
            els.append(ElementOut(
                id=e.id, name=e.name, kind=e.kind.value, from_vertex=e.from_vertex, to_vertex=e.to_vertex,
                normally_closed=e.normally_closed, length_km=e.length_km, vn_kv=e.vn_kv, bus=e.bus,
                wire=e.line.wire if e.line else None, r0_ohm_km=e.line.r0_ohm_km if e.line else None,
                x0_ohm_km=e.line.x0_ohm_km if e.line else None, i_max_a=e.line.i_max_a if e.line else None,
                trafo_type=e.trafo.type_name if e.trafo else None, sn_mva=e.trafo.sn_mva if e.trafo else None,
                lam_per_year=rate[0] if rate else None, t_repair_h=rate[1] if rate else None,
                x=p.x if p else None, y=p.y if p else None))
        sws = []
        for s in net.switches:
            rate = switch_rate(net, s.id)
            p = pos.get(("switch", s.id))
            sws.append(SwitchOut(id=s.id, name=s.name, kind=s.kind.value, vertex=s.vertex, place=s.place.value,
                                 element=s.element, normally_closed=s.normally_closed, abr=s.abr,
                                 lam_per_year=rate[0] if rate else None, t_repair_h=rate[1] if rate else None,
                                 t_switch_h=s.t_switch_h, x=p.x if p else None, y=p.y if p else None))
        return NetworkOut(
            version=_version_out(v), name=net.name, source_vertex=net.source_vertex, elements=els, switches=sws,
            load_points=[LoadPointOut(element=lp.element, feeder=lp.feeder, group=lp.group.value,
                                      customers=lp.customers, p_avg_mw=lp.p_avg_mw, p_peak_mw=lp.p_peak_mw,
                                      customer_type=lp.customer_type) for lp in net.load_points],
            type_reliability=[TypeReliabilityOut(kind=t.kind, lam_per_year=t.lam_per_year, t_repair_h=t.t_repair_h)
                              for t in net.type_reliability])


class SavePositions:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def __call__(self, version_id: int, positions: list[PositionIn]) -> None:
        with self.uow() as u:
            if u.networks.get_version(version_id) is None:
                raise NotFound(f"Версия сети {version_id} не найдена")
            u.networks.save_positions(version_id, [Position(p.kind, p.number, p.x, p.y) for p in positions])
            u.commit()
