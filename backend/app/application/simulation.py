"""Сценарий «сымитировать отказ»: пошаговый разбор отказа в заданный месяц, день, час и погоду."""

from __future__ import annotations

from typing import Any

from app.domain.simulation import RegimeSnapshot, simulate
from app.domain.topology import Category

from .context import ModelCache, NotFound, UowFactory, load_context
from .dto import SimulationIn
from .serialize import key_str

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def hour_of_year(month: int, day: int, hour: int) -> int:
    d = min(day, MONTH_DAYS[month - 1]) - 1
    return (sum(MONTH_DAYS[: month - 1]) + d) * 24 + hour


def _regime(r: RegimeSnapshot | None) -> dict[str, Any] | None:
    if r is None:
        return None
    return {"voltages": {str(k): v for k, v in r.voltages.items()},
            "loadings": {str(k): v for k, v in r.loadings.items()},
            "violations": list(r.violations), "admissible": r.admissible}


class SimulateFailure:
    def __init__(self, uow: UowFactory, cache: ModelCache) -> None:
        self.uow, self.cache = uow, cache

    def __call__(self, version_id: int, req: SimulationIn) -> dict[str, Any]:
        with self.uow() as u:
            ctx = load_context(u, version_id, req)
        model = self.cache.get(ctx)
        key = (req.failure.kind, req.failure.id)
        if key not in model.cases:
            raise NotFound(f"Объект {key_str(key)} не отказывает в этой модели (λ = 0 или выключатели не отказывают)")
        h = hour_of_year(req.month, req.day, req.hour)
        out = tuple((o.kind, o.id) for o in req.out_of_service)
        res = simulate(model, key, h, req.bad_weather, out)
        net = model.network
        names = {lp.element: net.element(lp.element).name for lp in net.load_points}
        cats = res.topo.categories
        abr_nodes = [n for n, c in cats.items() if c is Category.C2_ABR]
        tie_nodes = [n for n, c in cats.items() if c is Category.C2]
        nodes: list[dict[str, Any]] = [
                 {"node": n, "name": names.get(n, str(n)), "category": o.category.value, "transferred": o.transferred,
                  "expected_h": o.expected_h, "ens_mwh": o.ens_mwh, "customers": net.load_point(n).customers}
                 for n, o in res.nodes.items()]
        waiting = [n for n, o in res.nodes.items()
                   if o.category is Category.C3 or (o.category in (Category.C2, Category.C2_ABR) and not o.transferred)]
        stages = [
            {"step": 1, "title": "Действие защиты", "zone_elements": list(res.zone_q_elements),
             "tripped": list(res.topo.tripped),
             "abr_closed": list(res.topo.abr_plan.closed) if (res.topo.abr_plan and abr_nodes) else [],
             "abr_regime": _regime(res.abr_regime) if abr_nodes else None,
             "abr_nodes": abr_nodes,
             "unaffected": [n for n, c in cats.items() if c is Category.C0]},
            {"step": 2, "title": "Локализация", "zone_elements": list(res.zone_s_elements),
             "opened": list(res.topo.opened), "restored": list(res.restored_c1)},
            {"step": 3, "title": "Перевод на резерв",
             "closed": list(res.topo.tie_plan.closed) if (res.topo.tie_plan and tie_nodes) else [],
             "regime": _regime(res.tie_regime) if tie_nodes else None,
             "transferred": [n for n in tie_nodes if res.nodes[n].transferred],
             "not_transferred": [n for n in tie_nodes if not res.nodes[n].transferred]},
            {"step": 4, "title": "Ожидание ремонта", "waiting": waiting},
        ]
        n_tot = net.total_customers
        sustained = [x for x in nodes if x["expected_h"] > 0]
        return {
            "failure": key_str(key), "failure_name": model.cases[key].mode.name,
            "month": req.month, "day": req.day, "hour": req.hour, "hour_of_year": h, "bad_weather": req.bad_weather,
            "out_of_service": [key_str(o) for o in out],
            "stages": stages, "nodes": nodes,
            "totals": {
                "customers_interrupted": sum(x["customers"] for x in sustained),
                "customer_hours": sum(x["customers"] * x["expected_h"] for x in nodes),
                "saidi_contribution_h": sum(x["customers"] * x["expected_h"] for x in nodes) / n_tot,
                "ens_mwh": sum(x["ens_mwh"] for x in nodes),
                "momentary_nodes": [x["node"] for x in nodes if x["category"] == Category.C2_ABR.value
                                    and x["transferred"]],
            },
        }
