"""Сценарий «сымитировать отказ»: пошаговый разбор отказа в заданный месяц, день, час и погоду."""

from __future__ import annotations

from app.domain.simulation import RegimeSnapshot, StageState, short_name, simulate
from app.domain.topology import Category

from .context import ModelCache, NotFound, UowFactory, load_context
from .dto import NodeResultOut, RegimeOut, SimTotalsOut, SimulationIn, SimulationOut, StepOut
from .serialize import key_str

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def hour_of_year(month: int, day: int, hour: int) -> int:
    d = min(day, MONTH_DAYS[month - 1]) - 1
    return (sum(MONTH_DAYS[: month - 1]) + d) * 24 + hour


def _regime(r: RegimeSnapshot | None) -> RegimeOut | None:
    if r is None:
        return None
    return RegimeOut(voltages={str(k): v for k, v in r.voltages.items()},
                     loadings={str(k): v for k, v in r.loadings.items()},
                     violations=list(r.violations), admissible=r.admissible)


def _step(s: StageState) -> StepOut:
    return StepOut(key=s.key, title=s.title, actions=list(s.actions),
                   closed={str(k): v for k, v in s.closed.items()}, changed=list(s.changed),
                   elements={str(k): v for k, v in s.elements.items()},
                   switches={str(k): v for k, v in s.switches.items()},
                   nodes={str(k): v for k, v in s.nodes.items()},
                   regime=_regime(s.regime), regime_full=_regime(s.regime_full))


class SimulateFailure:
    def __init__(self, uow: UowFactory, cache: ModelCache) -> None:
        self.uow, self.cache = uow, cache

    def __call__(self, version_id: int, req: SimulationIn) -> SimulationOut:
        with self.uow() as u:
            ctx = load_context(u, version_id, req)
        model = self.cache.get(ctx)
        key = (req.failure.kind, req.failure.id)
        if key not in model.cases:
            raise NotFound(f"Объект {key_str(key)} не отказывает в этой модели (λ = 0 или выключатели не отказывают "
                           "— включите «Выключатели отказывают» в параметрах)")
        for o in req.out_of_service:
            if (o.kind, o.id) not in model.cases:
                raise NotFound(f"Объект {o.kind}:{o.id} не может находиться в ремонте в этой модели")
        h = hour_of_year(req.month, req.day, req.hour)
        out = tuple((o.kind, o.id) for o in req.out_of_service if (o.kind, o.id) != key)
        res = simulate(model, key, h, req.bad_weather, out)
        net = model.network
        nodes = [NodeResultOut(node=n, name=short_name(net.element(n).name, n), category=o.category.value,
                               transferred=o.transferred, expected_h=o.expected_h, ens_mwh=o.ens_mwh,
                               customers=net.load_point(n).customers)
                 for n, o in res.nodes.items()]
        n_tot = net.total_customers
        ch = sum(x.customers * x.expected_h for x in nodes)
        return SimulationOut(
            failure=key_str(key), failure_name=model.cases[key].mode.name, month=req.month, day=req.day,
            hour=req.hour, hour_of_year=h, bad_weather=req.bad_weather, out_of_service=[key_str(o) for o in out],
            repair_h=res.repair_h, switch_h=res.switch_h, zone_q=list(res.zone_q_elements),
            zone_s=list(res.zone_s_elements), steps=[_step(s) for s in res.steps], nodes=nodes,
            totals=SimTotalsOut(
                customers_interrupted=sum(x.customers for x in nodes if x.expected_h > 0),
                customer_hours=ch, saidi_contribution_h=ch / n_tot, ens_mwh=sum(x.ens_mwh for x in nodes),
                momentary_nodes=[x.node for x in nodes if x.category == Category.C2_ABR.value and x.transferred]),
        )
