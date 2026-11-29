"""ORM-модели PostgreSQL (SQLAlchemy 2.0). Отделены от доменных сущностей; преобразование — mappers.py.

Сеть хранится версиями: версия, по которой есть расчёты, не меняется (``frozen``); правка создаёт новую версию.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JsonType = JSON().with_variant(JSONB(), "postgresql")


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JsonType, list[Any]: JsonType}


class ProjectRow(Base):
    __tablename__ = "project"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    versions: Mapped[list[NetworkVersionRow]] = relationship(back_populates="project", cascade="all, delete-orphan",
                                                             order_by="NetworkVersionRow.number")


class NetworkVersionRow(Base):
    __tablename__ = "network_version"
    __table_args__ = (UniqueConstraint("project_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200), default="")
    network_name: Mapped[str] = mapped_column(String(200), default="")
    source_vertex: Mapped[int] = mapped_column(Integer)
    frozen: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("network_version.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    project: Mapped[ProjectRow] = relationship(back_populates="versions")
    elements: Mapped[list[ElementRow]] = relationship(cascade="all, delete-orphan", order_by="ElementRow.number")
    switches: Mapped[list[SwitchRow]] = relationship(cascade="all, delete-orphan", order_by="SwitchRow.number")
    load_points: Mapped[list[LoadPointRow]] = relationship(cascade="all, delete-orphan",
                                                           order_by="LoadPointRow.element")
    type_reliability: Mapped[list[TypeReliabilityRow]] = relationship(cascade="all, delete-orphan")
    positions: Mapped[list[VertexPositionRow]] = relationship(cascade="all, delete-orphan")


class ElementRow(Base):
    __tablename__ = "element"
    __table_args__ = (UniqueConstraint("version_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("network_version.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20))
    from_vertex: Mapped[int | None]
    to_vertex: Mapped[int | None]
    normally_closed: Mapped[bool] = mapped_column(Boolean, default=True)
    length_km: Mapped[float | None] = mapped_column(Float)
    vn_kv: Mapped[float | None] = mapped_column(Float)
    bus: Mapped[int | None]
    # провод ВЛ (табл. 2.5)
    wire: Mapped[str | None] = mapped_column(String(50))
    r0_ohm_km: Mapped[float | None] = mapped_column(Float)
    x0_ohm_km: Mapped[float | None] = mapped_column(Float)
    i_max_a: Mapped[float | None] = mapped_column(Float)
    # трансформатор
    trafo_type: Mapped[str | None] = mapped_column(String(50))
    sn_mva: Mapped[float | None] = mapped_column(Float)
    uk_percent: Mapped[float | None] = mapped_column(Float)
    pk_kw: Mapped[float | None] = mapped_column(Float)
    # индивидуальные показатели надёжности (иначе — по типу)
    lam_per_year: Mapped[float | None] = mapped_column(Float)
    t_repair_h: Mapped[float | None] = mapped_column(Float)
    voltage_boost_pu: Mapped[float] = mapped_column(Float, default=0.0)


class VertexPositionRow(Base):
    """Положение вершины схемы (шины, узла КТП, источника, точки отпайки); ветви и аппараты рисуются от вершин."""

    __tablename__ = "vertex_position"
    __table_args__ = (UniqueConstraint("version_id", "vertex"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("network_version.id", ondelete="CASCADE"), index=True)
    vertex: Mapped[int] = mapped_column(Integer)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)


class SwitchRow(Base):
    __tablename__ = "switch_device"
    __table_args__ = (UniqueConstraint("version_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("network_version.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20))
    vertex: Mapped[int] = mapped_column(Integer)
    place: Mapped[str] = mapped_column(String(20))
    element: Mapped[int] = mapped_column(Integer)
    normally_closed: Mapped[bool] = mapped_column(Boolean, default=True)
    abr: Mapped[bool] = mapped_column(Boolean, default=False)
    lam_per_year: Mapped[float | None] = mapped_column(Float)
    t_repair_h: Mapped[float | None] = mapped_column(Float)
    q_stuck: Mapped[float] = mapped_column(Float, default=0.0)
    t_switch_h: Mapped[float | None] = mapped_column(Float)


class LoadPointRow(Base):
    __tablename__ = "load_point"
    __table_args__ = (UniqueConstraint("version_id", "element"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("network_version.id", ondelete="CASCADE"), index=True)
    element: Mapped[int] = mapped_column(Integer)
    feeder: Mapped[str] = mapped_column(String(100), default="")
    group: Mapped[str] = mapped_column(String(10))
    customers: Mapped[int] = mapped_column(Integer)
    p_avg_mw: Mapped[float] = mapped_column(Float)
    p_peak_mw: Mapped[float] = mapped_column(Float)
    customer_type: Mapped[str] = mapped_column(String(200), default="")


class TypeReliabilityRow(Base):
    __tablename__ = "type_reliability"
    __table_args__ = (UniqueConstraint("version_id", "kind"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("network_version.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(50))
    lam_per_year: Mapped[float] = mapped_column(Float)
    t_repair_h: Mapped[float] = mapped_column(Float)


class ParamSetRow(Base):
    __tablename__ = "param_set"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    is_dissertation: Mapped[bool] = mapped_column(Boolean, default=False)  # только чтение
    data: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LoadProfileSetRow(Base):
    __tablename__ = "load_profile_set"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    source: Mapped[str] = mapped_column(String(200), default="")
    data: Mapped[dict[str, Any]]


class WeatherSeriesRow(Base):
    __tablename__ = "weather_series"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    source: Mapped[str] = mapped_column(String(100))  # синтетический / Open-Meteo / ERA5
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    first_year: Mapped[int | None]
    years: Mapped[int] = mapped_column(Integer)
    flags: Mapped[bytes] = mapped_column(LargeBinary)  # почасовой признак непогоды, 1 байт на час
    meta: Mapped[dict[str, Any]]


class ObservationSetRow(Base):
    __tablename__ = "observation_set"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    years: Mapped[float] = mapped_column(Float)
    total: Mapped[int] = mapped_column(Integer)
    by_group: Mapped[dict[str, Any]]  # группа -> число отказов
    source: Mapped[str] = mapped_column(String(200), default="")


class MeasureRow(Base):
    __tablename__ = "measure"
    __table_args__ = (UniqueConstraint("project_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[float] = mapped_column(Float)
    unit_cost: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20), default="")
    modifications: Mapped[list[Any]]  # что меняет в модели (см. domain/measures.py)


class MeasureProgramRow(Base):
    __tablename__ = "measure_program"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    budget: Mapped[float | None] = mapped_column(Float)
    items: Mapped[list[MeasureProgramItemRow]] = relationship(cascade="all, delete-orphan")


class MeasureProgramItemRow(Base):
    __tablename__ = "measure_program_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("measure_program.id", ondelete="CASCADE"))
    measure_id: Mapped[int] = mapped_column(ForeignKey("measure.id", ondelete="CASCADE"))


class CalcRunRow(Base):
    """Запуск расчёта: входные данные, статус, прогресс, время, результат."""

    __tablename__ = "calc_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued / running / done / error
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str] = mapped_column(String(300), default="")
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    network_version_id: Mapped[int | None] = mapped_column(ForeignKey("network_version.id", ondelete="SET NULL"))
    param_set_id: Mapped[int | None] = mapped_column(ForeignKey("param_set.id", ondelete="SET NULL"))
    inputs: Mapped[dict[str, Any]]  # параметры метода и прочие входные данные (снимок)
    result: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    app_version: Mapped[str] = mapped_column(String(20), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_s: Mapped[float | None] = mapped_column(Float)
    error: Mapped[str | None] = mapped_column(Text)


class ResNodeRow(Base):
    """Показатели узла по варианту (U⁰ / U / U¹) — для сравнения расчётов запросами."""

    __tablename__ = "res_node"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("calc_run.id", ondelete="CASCADE"), index=True)
    variant: Mapped[str] = mapped_column(String(5))
    node: Mapped[int] = mapped_column(Integer)
    lam: Mapped[float] = mapped_column(Float)
    u_h: Mapped[float] = mapped_column(Float)
    r_h: Mapped[float] = mapped_column(Float)
    maifi: Mapped[float] = mapped_column(Float)
    ens_mwh: Mapped[float | None] = mapped_column(Float)
    kr: Mapped[float | None] = mapped_column(Float)


class ResSystemRow(Base):
    __tablename__ = "res_system"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("calc_run.id", ondelete="CASCADE"), index=True)
    variant: Mapped[str] = mapped_column(String(5))
    saifi: Mapped[float] = mapped_column(Float)
    saidi: Mapped[float] = mapped_column(Float)
    caidi: Mapped[float] = mapped_column(Float)
    asai: Mapped[float] = mapped_column(Float)
    maifi: Mapped[float] = mapped_column(Float)
    ens_mwh: Mapped[float | None] = mapped_column(Float)
    kr: Mapped[float | None] = mapped_column(Float)
