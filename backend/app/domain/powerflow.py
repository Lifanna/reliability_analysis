"""Расчёт режима радиальной сети методом обратного/прямого хода (2.15)–(2.16), сразу для всех часов года."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

SQRT3 = float(np.sqrt(3.0))


@dataclass(frozen=True)
class RadialFeeder:
    """Радиальная схема от шин ЦП. Узлы упорядочены так, что родитель идёт раньше потомка; узел 0 — шины.

    ``z`` — сопротивление ветви от родителя, Ом; ``i_max`` — допустимый ток ветви, кА (inf — без ограничения);
    ``gain`` — множитель напряжения после ветви (вольтодобавочный трансформатор), ``loads`` — номер узла
    нагрузки в узле схемы; ``root_i_max`` — номинальный ток питающего трансформатора, кА.
    """

    parent: NDArray[np.int64]
    z: NDArray[np.complex128]
    i_max: NDArray[np.float64]
    gain: NDArray[np.float64]
    loads: dict[int, int]
    u_nom_kv: float
    root_i_max: float = float("inf")
    labels: tuple[str, ...] = ()

    @property
    def size(self) -> int:
        return int(self.parent.shape[0])


@dataclass(frozen=True)
class FlowResult:
    """Напряжения узлов, кВ (часы × узлы), и токи ветвей, кА; ветвь j — от родителя к узлу j."""

    v: NDArray[np.complex128]
    i: NDArray[np.complex128]


def sweep(feeder: RadialFeeder, s_mva: NDArray[np.complex128], u_bus_kv: float, iterations: int) -> FlowResult:
    """Обратный/прямой ход. ``s_mva`` — нагрузки узлов схемы (часы × узлы), МВ·А."""
    n = feeder.size
    hours = s_mva.shape[0]
    v = np.full((hours, n), u_bus_kv + 0j)
    par = feeder.parent
    for _ in range(iterations):
        i_br = np.conj(s_mva / (SQRT3 * v))  # (2.15) токи нагрузок, кА
        for j in range(n - 1, 0, -1):  # обратный ход: токи ветвей
            i_br[:, par[j]] += i_br[:, j]
        for j in range(1, n):  # (2.16) прямой ход: напряжения
            v[:, j] = (v[:, par[j]] - SQRT3 * i_br[:, j] * feeder.z[j]) * feeder.gain[j]
    return FlowResult(v, i_br)


@dataclass(frozen=True)
class LimitCheck:
    """Проверка ограничений (2.12): по часам — допустим ли режим и что нарушено."""

    ok: NDArray[np.bool_]
    u_min_pu: NDArray[np.float64]
    u_max_pu: NDArray[np.float64]
    load_max: NDArray[np.float64]  # наибольшее I/Iдоп по ветвям и питающему трансформатору


def check_limits(feeder: RadialFeeder, flow: FlowResult, u_min_pu: float, u_max_pu: float) -> LimitCheck:
    vm = np.abs(flow.v[:, 1:]) / feeder.u_nom_kv if feeder.size > 1 else np.ones((flow.v.shape[0], 1))
    umin, umax = vm.min(axis=1), vm.max(axis=1)
    lim = np.isfinite(feeder.i_max)
    lim[0] = False
    load = np.abs(flow.i[:, lim]) / feeder.i_max[lim] if lim.any() else np.zeros((flow.v.shape[0], 1))
    lmax = load.max(axis=1)
    if np.isfinite(feeder.root_i_max):
        lmax = np.maximum(lmax, np.abs(flow.i[:, 0]) / feeder.root_i_max)
    ok = (umin >= u_min_pu) & (umax <= u_max_pu) & (lmax <= 1.0)
    return LimitCheck(ok, umin, umax, lmax)
