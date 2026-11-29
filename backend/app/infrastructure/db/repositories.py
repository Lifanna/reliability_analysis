"""Репозитории на SQLAlchemy: преобразование ORM ↔ доменные сущности."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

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
from app.domain.loads import LoadProfileSet, profiles_from_dict, profiles_to_dict
from app.domain.measures import Measure, modification_from_dict, modification_to_dict
from app.domain.params import MethodParams, params_from_dict, params_to_dict
from app.domain.ports import CalcRunInfo, MeasureInfo, ObservationInfo, ParamSetInfo, Position, ProjectInfo, VersionInfo

from .models import (
    CalcRunRow,
    ElementRow,
    LoadPointRow,
    LoadProfileSetRow,
    MeasureRow,
    NetworkVersionRow,
    ObservationSetRow,
    ParamSetRow,
    ProjectRow,
    ResNodeRow,
    ResSystemRow,
    SwitchRow,
    TypeReliabilityRow,
)


def _project(r: ProjectRow) -> ProjectInfo:
    return ProjectInfo(r.id, r.name, r.description, r.created_at)


def _version(r: NetworkVersionRow) -> VersionInfo:
    return VersionInfo(r.id, r.project_id, r.number, r.label, r.frozen, r.created_at, r.parent_id)


def element_to_row(e: Element) -> ElementRow:
    return ElementRow(
        number=e.id, name=e.name, kind=e.kind.value, from_vertex=e.from_vertex, to_vertex=e.to_vertex,
        normally_closed=e.normally_closed, length_km=e.length_km, vn_kv=e.vn_kv, bus=e.bus,
        wire=e.line.wire if e.line else None, r0_ohm_km=e.line.r0_ohm_km if e.line else None,
        x0_ohm_km=e.line.x0_ohm_km if e.line else None, i_max_a=e.line.i_max_a if e.line else None,
        trafo_type=e.trafo.type_name if e.trafo else None, sn_mva=e.trafo.sn_mva if e.trafo else None,
        uk_percent=e.trafo.uk_percent if e.trafo else None, pk_kw=e.trafo.pk_kw if e.trafo else None,
        lam_per_year=e.failure.lam_per_year if e.failure else None,
        t_repair_h=e.failure.t_repair_h if e.failure else None, voltage_boost_pu=e.voltage_boost_pu,
    )


def element_from_row(r: ElementRow) -> Element:
    line = (LineParams(r.r0_ohm_km, r.x0_ohm_km or 0.0, r.i_max_a or 0.0, r.wire or "")
            if r.r0_ohm_km is not None else None)
    trafo = (TrafoParams(r.sn_mva, r.uk_percent or 0.0, r.pk_kw or 0.0, r.trafo_type or "")
             if r.sn_mva is not None else None)
    fail = (FailureParams(r.lam_per_year, r.t_repair_h)
            if r.lam_per_year is not None and r.t_repair_h is not None else None)
    return Element(r.number, r.name, ElementKind(r.kind), r.from_vertex, r.to_vertex, r.normally_closed,
                   r.length_km, r.vn_kv, r.bus, line, trafo, fail, r.voltage_boost_pu)


def switch_to_row(s: SwitchDevice) -> SwitchRow:
    return SwitchRow(number=s.id, name=s.name, kind=s.kind.value, vertex=s.vertex, place=s.place.value,
                     element=s.element, normally_closed=s.normally_closed, abr=s.abr,
                     lam_per_year=s.failure.lam_per_year if s.failure else None,
                     t_repair_h=s.failure.t_repair_h if s.failure else None, q_stuck=s.q_stuck,
                     t_switch_h=s.t_switch_h)


def switch_from_row(r: SwitchRow) -> SwitchDevice:
    fail = (FailureParams(r.lam_per_year, r.t_repair_h)
            if r.lam_per_year is not None and r.t_repair_h is not None else None)
    return SwitchDevice(r.number, r.name, SwitchKind(r.kind), r.vertex, SwitchPlace(r.place), r.element,
                        r.normally_closed, r.abr, fail, r.q_stuck, r.t_switch_h)


class SqlNetworkRepository:
    def __init__(self, s: Session) -> None:
        self.s = s

    def add_project(self, name: str, description: str = "") -> ProjectInfo:
        r = ProjectRow(name=name, description=description)
        self.s.add(r)
        self.s.flush()
        return _project(r)

    def list_projects(self) -> list[ProjectInfo]:
        return [_project(r) for r in self.s.scalars(select(ProjectRow).order_by(ProjectRow.id))]

    def get_project(self, project_id: int) -> ProjectInfo | None:
        r = self.s.get(ProjectRow, project_id)
        return _project(r) if r else None

    def find_project(self, name: str) -> ProjectInfo | None:
        r = self.s.scalars(select(ProjectRow).where(ProjectRow.name == name)).first()
        return _project(r) if r else None

    def delete_project(self, project_id: int) -> None:
        r = self.s.get(ProjectRow, project_id)
        if r is not None:
            self.s.delete(r)

    def add_version(self, project_id: int, network: Network, label: str = "", parent_id: int | None = None,
                    positions: list[Position] | None = None) -> VersionInfo:
        last = self.s.scalars(select(NetworkVersionRow.number).where(NetworkVersionRow.project_id == project_id)
                              .order_by(NetworkVersionRow.number.desc())).first()
        v = NetworkVersionRow(project_id=project_id, number=(last or 0) + 1, label=label, network_name=network.name,
                              source_vertex=network.source_vertex, parent_id=parent_id)
        v.elements = [element_to_row(e) for e in network.elements]
        v.switches = [switch_to_row(sw) for sw in network.switches]
        v.load_points = [LoadPointRow(element=lp.element, feeder=lp.feeder, group=lp.group.value,
                                      customers=lp.customers, p_avg_mw=lp.p_avg_mw, p_peak_mw=lp.p_peak_mw,
                                      customer_type=lp.customer_type) for lp in network.load_points]
        v.type_reliability = [TypeReliabilityRow(kind=t.kind, lam_per_year=t.lam_per_year, t_repair_h=t.t_repair_h)
                              for t in network.type_reliability]
        pos = {(p.kind, p.number): p for p in positions or []}
        for er in v.elements:
            if (p := pos.get(("element", er.number))) is not None:
                er.x, er.y = p.x, p.y
        for sr in v.switches:
            if (p := pos.get(("switch", sr.number))) is not None:
                sr.x, sr.y = p.x, p.y
        self.s.add(v)
        self.s.flush()
        return _version(v)

    def list_versions(self, project_id: int) -> list[VersionInfo]:
        q = select(NetworkVersionRow).where(NetworkVersionRow.project_id == project_id).order_by(
            NetworkVersionRow.number)
        return [_version(r) for r in self.s.scalars(q)]

    def get_version(self, version_id: int) -> VersionInfo | None:
        r = self.s.get(NetworkVersionRow, version_id)
        return _version(r) if r else None

    def _row(self, version_id: int) -> NetworkVersionRow:
        r = self.s.get(NetworkVersionRow, version_id)
        if r is None:
            raise KeyError(f"Версия сети {version_id} не найдена")
        return r

    def get_network(self, version_id: int) -> Network:
        v = self._row(version_id)
        return Network(
            name=v.network_name, elements=tuple(element_from_row(r) for r in v.elements),
            switches=tuple(switch_from_row(r) for r in v.switches),
            load_points=tuple(LoadPoint(r.element, r.feeder, LoadGroup(r.group), r.customers, r.p_avg_mw,
                                        r.p_peak_mw, r.customer_type) for r in v.load_points),
            type_reliability=tuple(TypeReliability(r.kind, r.lam_per_year, r.t_repair_h)
                                   for r in v.type_reliability),
            source_vertex=v.source_vertex,
        )

    def freeze(self, version_id: int) -> None:
        self._row(version_id).frozen = True

    def get_positions(self, version_id: int) -> list[Position]:
        v = self._row(version_id)
        out = [Position("element", r.number, r.x, r.y) for r in v.elements if r.x is not None and r.y is not None]
        out += [Position("switch", r.number, r.x, r.y) for r in v.switches if r.x is not None and r.y is not None]
        return out

    def save_positions(self, version_id: int, positions: list[Position]) -> None:
        """Положение на схеме не влияет на расчёт — меняется и в «замороженной» версии."""
        v = self._row(version_id)
        els = {r.number: r for r in v.elements}
        sws = {r.number: r for r in v.switches}
        for p in positions:
            row: ElementRow | SwitchRow | None = (els if p.kind == "element" else sws).get(p.number)
            if row is not None:
                row.x, row.y = p.x, p.y


class SqlParamSetRepository:
    def __init__(self, s: Session) -> None:
        self.s = s

    @staticmethod
    def _info(r: ParamSetRow) -> ParamSetInfo:
        return ParamSetInfo(r.id, r.name, r.is_dissertation, params_from_dict(r.data))

    def all(self) -> list[ParamSetInfo]:
        return [self._info(r) for r in self.s.scalars(select(ParamSetRow).order_by(ParamSetRow.id))]

    def get(self, set_id: int) -> ParamSetInfo | None:
        r = self.s.get(ParamSetRow, set_id)
        return self._info(r) if r else None

    def get_dissertation(self) -> ParamSetInfo | None:
        r = self.s.scalars(select(ParamSetRow).where(ParamSetRow.is_dissertation.is_(True))).first()
        return self._info(r) if r else None

    def add(self, name: str, params: MethodParams, is_dissertation: bool = False) -> ParamSetInfo:
        r = ParamSetRow(name=name, is_dissertation=is_dissertation, data=params_to_dict(params))
        self.s.add(r)
        self.s.flush()
        return self._info(r)

    def update(self, set_id: int, name: str, params: MethodParams) -> ParamSetInfo:
        r = self.s.get(ParamSetRow, set_id)
        if r is None:
            raise KeyError(set_id)
        if r.is_dissertation:
            raise PermissionError("Набор «значения диссертации» изменять нельзя")
        r.name, r.data = name, params_to_dict(params)
        self.s.flush()
        return self._info(r)

    def delete(self, set_id: int) -> None:
        r = self.s.get(ParamSetRow, set_id)
        if r is not None and not r.is_dissertation:
            self.s.delete(r)


class SqlLoadProfileRepository:
    def __init__(self, s: Session) -> None:
        self.s = s

    def get_default(self) -> LoadProfileSet | None:
        r = self.s.scalars(select(LoadProfileSetRow).order_by(LoadProfileSetRow.id)).first()
        return profiles_from_dict(r.data) if r else None

    def add(self, profiles: LoadProfileSet, source: str = "") -> int:
        r = LoadProfileSetRow(name=profiles.name, source=source, data=profiles_to_dict(profiles))
        self.s.add(r)
        self.s.flush()
        return r.id


class SqlObservationRepository:
    def __init__(self, s: Session) -> None:
        self.s = s

    @staticmethod
    def _info(r: ObservationSetRow) -> ObservationInfo:
        return ObservationInfo(r.id, r.project_id, r.name, r.years, r.total, {k: int(v) for k, v in r.by_group.items()},
                               r.source)

    def for_project(self, project_id: int) -> list[ObservationInfo]:
        q = select(ObservationSetRow).where(ObservationSetRow.project_id == project_id).order_by(ObservationSetRow.id)
        return [self._info(r) for r in self.s.scalars(q)]

    def get(self, obs_id: int) -> ObservationInfo | None:
        r = self.s.get(ObservationSetRow, obs_id)
        return self._info(r) if r else None

    def add(self, project_id: int, name: str, years: float, total: int, by_group: dict[str, int],
            source: str = "") -> ObservationInfo:
        r = ObservationSetRow(project_id=project_id, name=name, years=years, total=total, by_group=dict(by_group),
                              source=source)
        self.s.add(r)
        self.s.flush()
        return self._info(r)


class SqlMeasureRepository:
    def __init__(self, s: Session) -> None:
        self.s = s

    @staticmethod
    def _info(r: MeasureRow) -> MeasureInfo:
        m = Measure(r.code, r.name, r.quantity, r.unit_cost, tuple(modification_from_dict(d) for d in r.modifications),
                    r.unit)
        return MeasureInfo(r.id, r.project_id, m)

    def for_project(self, project_id: int) -> list[MeasureInfo]:
        q = select(MeasureRow).where(MeasureRow.project_id == project_id).order_by(MeasureRow.code)
        return [self._info(r) for r in self.s.scalars(q)]

    def add(self, project_id: int, measure: Measure) -> MeasureInfo:
        r = MeasureRow(project_id=project_id, code=measure.code, name=measure.name, quantity=measure.quantity,
                       unit_cost=measure.unit_cost, unit=measure.unit,
                       modifications=[modification_to_dict(m) for m in measure.modifications])
        self.s.add(r)
        self.s.flush()
        return self._info(r)

    def update_cost(self, measure_id: int, quantity: float, unit_cost: float) -> MeasureInfo:
        r = self.s.get(MeasureRow, measure_id)
        if r is None:
            raise KeyError(measure_id)
        r.quantity, r.unit_cost = quantity, unit_cost
        self.s.flush()
        return self._info(r)

    def delete(self, measure_id: int) -> None:
        r = self.s.get(MeasureRow, measure_id)
        if r is not None:
            self.s.delete(r)


class SqlCalcRunRepository:
    def __init__(self, s: Session) -> None:
        self.s = s

    def _info(self, r: CalcRunRow, with_rows: bool = False) -> CalcRunInfo:
        info = CalcRunInfo(r.id, r.kind, r.status, r.progress, r.message, r.input_hash, r.network_version_id,
                           r.param_set_id, r.inputs, r.result, r.created_at, r.started_at, r.finished_at,
                           r.duration_s, r.error)
        if with_rows:
            info.node_rows = [
                {"variant": n.variant, "node": n.node, "lam": n.lam, "u_h": n.u_h, "r_h": n.r_h, "maifi": n.maifi,
                 "ens_mwh": n.ens_mwh, "kr": n.kr}
                for n in self.s.scalars(select(ResNodeRow).where(ResNodeRow.run_id == r.id).order_by(ResNodeRow.id))]
            info.system_rows = [
                {"variant": x.variant, "saifi": x.saifi, "saidi": x.saidi, "caidi": x.caidi, "asai": x.asai,
                 "maifi": x.maifi, "ens_mwh": x.ens_mwh, "kr": x.kr}
                for x in self.s.scalars(select(ResSystemRow).where(ResSystemRow.run_id == r.id)
                                        .order_by(ResSystemRow.id))]
        return info

    def add(self, kind: str, input_hash: str, inputs: dict[str, Any], network_version_id: int | None,
            param_set_id: int | None, app_version: str) -> CalcRunInfo:
        r = CalcRunRow(kind=kind, input_hash=input_hash, inputs=inputs, network_version_id=network_version_id,
                       param_set_id=param_set_id, app_version=app_version, status="queued", progress=0.0)
        self.s.add(r)
        self.s.flush()
        return self._info(r)

    def get(self, run_id: int, with_rows: bool = False) -> CalcRunInfo | None:
        r = self.s.get(CalcRunRow, run_id)
        return self._info(r, with_rows) if r else None

    def find_done(self, kind: str, input_hash: str) -> CalcRunInfo | None:
        q = (select(CalcRunRow).where(CalcRunRow.kind == kind, CalcRunRow.input_hash == input_hash,
                                      CalcRunRow.status == "done").order_by(CalcRunRow.id.desc()))
        r = self.s.scalars(q).first()
        return self._info(r) if r else None

    def recent(self, network_version_id: int | None = None, kind: str | None = None, limit: int = 50
               ) -> list[CalcRunInfo]:
        q = select(CalcRunRow)
        if network_version_id is not None:
            q = q.where(CalcRunRow.network_version_id == network_version_id)
        if kind is not None:
            q = q.where(CalcRunRow.kind == kind)
        return [self._info(r) for r in self.s.scalars(q.order_by(CalcRunRow.id.desc()).limit(limit))]

    def set_status(self, run_id: int, status: str, progress: float | None = None, message: str | None = None
                   ) -> None:
        r = self.s.get(CalcRunRow, run_id)
        if r is None:
            return
        if status == "running" and r.started_at is None:
            r.started_at = datetime.now(UTC)
        r.status = status
        if progress is not None:
            r.progress = progress
        if message is not None:
            r.message = message

    def finish(self, run_id: int, result: dict[str, Any], node_rows: list[dict[str, Any]] | None = None,
               system_rows: list[dict[str, Any]] | None = None) -> None:
        r = self.s.get(CalcRunRow, run_id)
        if r is None:
            return
        now = datetime.now(UTC)
        r.status, r.progress, r.result, r.finished_at, r.message = "done", 1.0, result, now, "Готово"
        if r.started_at is not None:
            start = r.started_at if r.started_at.tzinfo else r.started_at.replace(tzinfo=UTC)
            r.duration_s = (now - start).total_seconds()
        self.s.execute(delete(ResNodeRow).where(ResNodeRow.run_id == run_id))
        self.s.execute(delete(ResSystemRow).where(ResSystemRow.run_id == run_id))
        for n in node_rows or []:
            self.s.add(ResNodeRow(run_id=run_id, **n))
        for x in system_rows or []:
            self.s.add(ResSystemRow(run_id=run_id, **x))

    def fail(self, run_id: int, error: str) -> None:
        r = self.s.get(CalcRunRow, run_id)
        if r is None:
            return
        r.status, r.error, r.finished_at, r.message = "error", error, datetime.now(UTC), "Ошибка расчёта"
