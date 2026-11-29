"""Общие средства сценариев: параметры расчёта, погода, графики нагрузки, кэш расчётных моделей."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.domain.entities import Network
from app.domain.k3_intensity import IntArray, synthetic_weather
from app.domain.loads import LoadProfileSet, dissertation_profiles, profiles_to_dict
from app.domain.model import ReliabilityModel
from app.domain.params import MethodParams, dissertation_params, params_from_dict, params_to_dict
from app.domain.ports import UnitOfWork

from .dto import CalcInput
from .serialize import input_hash, network_dict

UowFactory = Callable[[], UnitOfWork]


class NotFound(LookupError):
    """Запрошенный объект не найден."""


@dataclass(frozen=True)
class CalcContext:
    """Всё, что нужно для расчёта по версии сети: сеть, параметры, графики нагрузки, множители θ."""

    version_id: int
    network: Network
    params: MethodParams
    param_set_id: int | None
    profiles: LoadProfileSet
    theta: Mapping[str, float]

    def payload(self) -> dict[str, Any]:
        """Входные данные для хэша и для сохранения вместе с расчётом."""
        return {"network": network_dict(self.network), "params": params_to_dict(self.params),
                "profiles": profiles_to_dict(self.profiles), "theta": dict(sorted(self.theta.items())),
                "weather": {"source": "synthetic", "seed": self.params.weather_seed,
                            "years": self.params.weather_years}}

    def hash(self, kind: str, extra: dict[str, Any] | None = None) -> str:
        return input_hash(kind, {**self.payload(), "extra": extra or {}})


def load_context(uow: UnitOfWork, version_id: int, inp: CalcInput) -> CalcContext:
    if uow.networks.get_version(version_id) is None:
        raise NotFound(f"Версия сети {version_id} не найдена")
    net = uow.networks.get_network(version_id)
    base = dissertation_params()
    set_id = inp.param_set_id
    if set_id is not None:
        ps = uow.params.get(set_id)
        if ps is None:
            raise NotFound(f"Набор параметров {set_id} не найден")
        base = ps.params
    else:
        diss = uow.params.get_dissertation()
        set_id = diss.id if diss else None
    params = params_from_dict({**params_to_dict(base), **inp.params}) if inp.params else base
    profiles = uow.profiles.get_default() or dissertation_profiles()
    return CalcContext(version_id, net, params, set_id, profiles, dict(inp.theta))


_weather_lock = threading.Lock()
_weather: dict[tuple[Any, ...], IntArray] = {}


def weather_for(params: MethodParams) -> IntArray:
    """Синтетический метеоряд по параметрам (кэшируется). Импорт ряда ERA5 — версия 2."""
    key = (params.weather_years, params.weather_seed, params.p_bad, params.d_bad_h, params.season_amplitude,
           params.season_peak_day, params.hours_per_year)
    with _weather_lock:
        if key not in _weather:
            _weather[key] = synthetic_weather(params)
        return _weather[key]


class ModelCache:
    """Кэш расчётных моделей (построение модели — расчёт режима за 8760 ч для каждого перевода)."""

    def __init__(self, size: int = 8) -> None:
        self._size = size
        self._data: OrderedDict[str, ReliabilityModel] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, ctx: CalcContext) -> ReliabilityModel:
        key = ctx.hash("model")
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]
        model = ReliabilityModel(ctx.network, ctx.params, profiles=ctx.profiles, multipliers=ctx.theta,
                                 weather=weather_for(ctx.params))
        with self._lock:
            self._data[key] = model
            while len(self._data) > self._size:
                self._data.popitem(last=False)
        return model
