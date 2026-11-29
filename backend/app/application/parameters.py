"""Сценарии работы с наборами параметров метода; набор «значения диссертации» — только для чтения."""

from __future__ import annotations

from app.domain.params import dissertation_params, params_from_dict, params_to_dict
from app.domain.ports import ParamSetInfo

from .context import NotFound, UowFactory
from .dto import ParamSetIn, ParamSetOut

DISSERTATION_NAME = "Значения диссертации"


def _out(p: ParamSetInfo) -> ParamSetOut:
    return ParamSetOut(id=p.id, name=p.name, is_dissertation=p.is_dissertation, params=params_to_dict(p.params))


class ParamSets:
    def __init__(self, uow: UowFactory) -> None:
        self.uow = uow

    def list(self) -> list[ParamSetOut]:
        with self.uow() as u:
            return [_out(p) for p in u.params.all()]

    def get(self, set_id: int) -> ParamSetOut:
        with self.uow() as u:
            p = u.params.get(set_id)
            if p is None:
                raise NotFound(f"Набор параметров {set_id} не найден")
            return _out(p)

    def dissertation(self) -> ParamSetOut:
        """«Восстановить значения диссертации»."""
        with self.uow() as u:
            p = u.params.get_dissertation()
            if p is None:
                p = u.params.add(DISSERTATION_NAME, dissertation_params(), is_dissertation=True)
                u.commit()
            return _out(p)

    def create(self, data: ParamSetIn) -> ParamSetOut:
        params = params_from_dict(data.params)  # проверка значений — при создании объекта
        with self.uow() as u:
            p = u.params.add(data.name, params)
            u.commit()
            return _out(p)

    def update(self, set_id: int, data: ParamSetIn) -> ParamSetOut:
        with self.uow() as u:
            if u.params.get(set_id) is None:
                raise NotFound(f"Набор параметров {set_id} не найден")
            p = u.params.update(set_id, data.name, params_from_dict(data.params))
            u.commit()
            return _out(p)

    def delete(self, set_id: int) -> None:
        with self.uow() as u:
            u.params.delete(set_id)
            u.commit()
