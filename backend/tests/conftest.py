"""Общие данные тестов: сети из папки data/ (фрагмент главы 2 и RBTS Bus 2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain.entities import Network
from app.domain.model import ReliabilityModel
from app.domain.params import MethodParams
from app.infrastructure.csv_import import load_network

DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="session")
def fragment() -> Network:
    return load_network(DATA / "fragment").network


@pytest.fixture(scope="session")
def rbts() -> Network:
    return load_network(DATA / "rbts_bus2").network


@pytest.fixture(scope="session")
def model_ch2(fragment: Network) -> ReliabilityModel:
    """Фрагмент, литературные параметры, выключатели не отказывают (глава 2)."""
    return ReliabilityModel(fragment, MethodParams())


@pytest.fixture(scope="session")
def model_ch3_lit(fragment: Network) -> ReliabilityModel:
    """Фрагмент, литературные параметры, выключатели отказывают (глава 3, табл. 3.6)."""
    return ReliabilityModel(fragment, MethodParams(switches_fail=True))
