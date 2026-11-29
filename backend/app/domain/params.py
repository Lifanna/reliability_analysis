"""Параметры метода. Значения по умолчанию — значения диссертации (главы 2–3)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class PiWeighting(StrEnum):
    """Веса часов в (2.14): равные (табл. 2.7, 2.8, 3.9) или почасовая интенсивность отказов К3 (табл. 2.12)."""

    UNIFORM = "uniform"
    INTENSITY = "intensity"


@dataclass(frozen=True)
class MethodParams:
    """Все параметры режимно-вероятностного метода одним объектом (без глобальных переменных)."""

    # --- К2: время переключений τ и время восстановления D — логнормальные законы (2.17)
    t_switch_h: float = 1.0  # E[τ], ч
    t_switch_cv: float = 0.5  # ν(τ)
    line_repair_cv: float = 1.0  # ν(D) для ВЛ
    other_repair_cv: float = 0.8  # ν(D) для остального оборудования
    deterministic_times: bool = False  # классический расчёт: τ и D постоянны (сверка с RBTS)
    count_switching_in_lambda: bool = True  # перерывы на время переключений входят в λ узла
    hours_per_year: int = 8760

    # --- К1: режимная допустимость перевода (2.12)–(2.16)
    check_power_flow: bool = True
    u_bus_pu: float = 1.05  # напряжение шин 10 кВ ЦП (РПН), о.е.
    u_min_pu: float = 0.9
    u_max_pu: float = 1.1
    cos_phi: float = 0.9
    pf_iterations: int = 6  # итерации обратного/прямого хода
    pi_weighting: PiWeighting = PiWeighting.UNIFORM

    # --- К3: нестационарная интенсивность (2.24)–(2.28)
    p_bad: float = 0.02  # доля часов неблагоприятной погоды
    q_bad: float = 0.5  # доля отказов ВЛ, приходящаяся на непогоду
    m_bad: float = 2.0  # во сколько раз дольше ремонт ВЛ в непогоду
    d_bad_h: float = 12.0  # средняя длительность эпизода непогоды, ч
    alpha: float = 0.02  # темп старения, 1/год
    base_year: int = 2025
    weather_years: int = 25
    weather_seed: int = 1
    season_amplitude: float = 0.6  # сезонность входа в непогоду (максимум — зима)
    season_peak_day: int = 30

    # --- К4: распределение годовых показателей (2.35)–(2.42)
    k4_dx_h: float = 0.005  # шаг сетки SAIDI, ч
    k4_grid: int = 2**13
    k4_saifi_dx: float = 0.001
    k4_samples: int = 4000  # выборка «тяжести» одного отказа на каждый погодный год
    k4_seed: int = 0
    saidi_norm_h: float = 3.7  # нормативное значение SAIDI (реквизиты приказа уточняются)

    # --- Глава 3: выключатели как отказывающие элементы (3.4)–(3.5)
    switches_fail: bool = False

    # --- Недоотпуск (2.20)–(2.21)
    ens_horizon_h: int = 400

    def repair_cv(self, kind: str) -> float:
        return self.line_repair_cv if kind == "line" else self.other_repair_cv

    def with_(self, **changes: object) -> MethodParams:
        return replace(self, **changes)  # type: ignore[arg-type]


def dissertation_params() -> MethodParams:
    """Набор «значения диссертации» (кнопка «Восстановить значения диссертации»)."""
    return MethodParams()


def params_to_dict(p: MethodParams) -> dict[str, object]:
    """Параметры метода в виде словаря (для хранения и обмена)."""
    from dataclasses import asdict

    d = asdict(p)
    d["pi_weighting"] = p.pi_weighting.value
    return d


def params_from_dict(d: dict[str, object]) -> MethodParams:
    """Обратное преобразование; неизвестные ключи отбрасываются, недостающие — значения диссертации."""
    from dataclasses import fields

    names = {f.name for f in fields(MethodParams)}
    kw = {k: v for k, v in d.items() if k in names}
    if "pi_weighting" in kw:
        kw["pi_weighting"] = PiWeighting(str(kw["pi_weighting"]))
    return MethodParams(**kw)  # type: ignore[arg-type]
