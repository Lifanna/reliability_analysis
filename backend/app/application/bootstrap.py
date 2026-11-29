"""Первичное заполнение БД при первом запуске: наборы параметров, графики нагрузки, данные диссертации."""

from __future__ import annotations

from pathlib import Path

from app.domain.loads import dissertation_profiles
from app.domain.measures import dissertation_measures
from app.domain.params import dissertation_params

from .context import UowFactory
from .networks import ImportNetwork
from .parameters import DISSERTATION_NAME

FRAGMENT = "Фрагмент Бухар-Жырауского РЭС (глава 2)"
RBTS = "RBTS Bus 2 (глава 3, проверка)"


def bootstrap(uow: UowFactory, data_dir: Path) -> bool:
    """Заполнить пустую БД. Возвращает True, если что-то было добавлено."""
    with uow() as u:
        if u.networks.list_projects():
            return False
        base = dissertation_params()
        u.params.add(DISSERTATION_NAME, base, is_dissertation=True)
        u.params.add("Глава 3: выключатели отказывают", base.with_(switches_fail=True))
        u.params.add("RBTS Bus 2: классический расчёт (π = 1, постоянные времена)",
                     base.with_(deterministic_times=True, check_power_flow=False))
        u.profiles.add(dissertation_profiles(), source="glava2.py: синтетические суточные графики")
        u.commit()
    imp = ImportNetwork(uow)
    frag = imp.from_folder(data_dir / "fragment", FRAGMENT,
                           "Тестовый фрагмент: ПС 110/10 кВ 2 × 16 МВА, два фидера 10 кВ, 4 КТП (глава 2)")
    imp.from_folder(data_dir / "rbts_bus2", RBTS, "Тестовая система Billinton, шины 2 (верификация, глава 3)")
    with uow() as u:
        net = u.networks.get_network(frag.id)
        for m in dissertation_measures(net):
            u.measures.add(frag.project_id, m)
        u.observations.add(frag.project_id, "Наблюдения 10 лет (глава 3)", 10, 3, {"trafos": 0},
                           "п. 3.2.1: 3 отказа за 10 лет, из них трансформаторов — 0")
        u.commit()
    return True
