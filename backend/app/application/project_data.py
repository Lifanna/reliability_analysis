"""Сценарии для данных проекта: мероприятия (стоимость) и наблюдения отказов."""

from __future__ import annotations

from app.domain.measures import modification_to_dict
from app.domain.ports import MeasureInfo

from .context import NotFound, UowFactory
from .dto import MeasureCostIn, MeasureOut, ObservationIn, ObservationOut


def _measure(m: MeasureInfo) -> MeasureOut:
    x = m.measure
    return MeasureOut(id=m.id, code=x.code, name=x.name, quantity=x.quantity, unit_cost=x.unit_cost, unit=x.unit,
                      cost=x.cost, modifications=[modification_to_dict(d) for d in x.modifications])


class ProjectData:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def _check(self, project_id: int) -> None:
        with self.uow() as u:
            if u.networks.get_project(project_id) is None:
                raise NotFound(f"Проект {project_id} не найден")

    def measures(self, project_id: int) -> list[MeasureOut]:
        self._check(project_id)
        with self.uow() as u:
            return [_measure(m) for m in u.measures.for_project(project_id)]

    def set_cost(self, measure_id: int, data: MeasureCostIn) -> MeasureOut:
        with self.uow() as u:
            try:
                m = u.measures.update_cost(measure_id, data.quantity, data.unit_cost)
            except KeyError as e:
                raise NotFound(f"Мероприятие {measure_id} не найдено") from e
            u.commit()
            return _measure(m)

    def observations(self, project_id: int) -> list[ObservationOut]:
        self._check(project_id)
        with self.uow() as u:
            return [ObservationOut(id=o.id, name=o.name, years=o.years, total=o.total, by_group=o.by_group,
                                   source=o.source) for o in u.observations.for_project(project_id)]

    def add_observation(self, project_id: int, data: ObservationIn) -> ObservationOut:
        self._check(project_id)
        if sum(data.by_group.values()) > data.total:
            raise ValueError("Сумма отказов по группам больше общего числа отказов")
        with self.uow() as u:
            o = u.observations.add(project_id, data.name, data.years, data.total, data.by_group, data.source)
            u.commit()
            return ObservationOut(id=o.id, name=o.name, years=o.years, total=o.total, by_group=o.by_group,
                                  source=o.source)
