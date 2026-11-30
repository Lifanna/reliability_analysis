"""Сценарии расчётов: показатели узлов и сети, К4 (R, SAIDI₉₀, ΔR, прогноз), чувствительность, мероприятия,
байесовское уточнение. Длительные расчёты выполняются в фоне; одинаковые входные данные — готовый результат."""

from __future__ import annotations

from typing import Any

import numpy as np

from app.domain.bayes import ObservationSet, group_lambdas, posterior, prior_pdf
from app.domain.indices import IndicesCalculator
from app.domain.k4_risk import K4Engine, K4Stats, stats_from_pmf
from app.domain.measures import Measure, MeasureEffect, MeasureEvaluator
from app.domain.ports import CalcRunInfo
from app.domain.sensitivity import dissertation_variations, tornado

from .context import CalcContext, ModelCache, NotFound, UowFactory, load_context, weather_for
from .dto import RunIn, RunOut
from .jobs import JobFn, JobRunner, Progress
from .serialize import APP_VERSION, group_label, indices_dict, indices_rows, k4_dict, key_str, pmf_curve, stats_dict

Rows = list[dict[str, Any]]


def run_out(r: CalcRunInfo, cached: bool = False, full: bool = True) -> RunOut:
    return RunOut(id=r.id, kind=r.kind, status=r.status, progress=r.progress, message=r.message,
                  network_version_id=r.network_version_id, created_at=r.created_at, duration_s=r.duration_s,
                  error=r.error, cached=cached, inputs=r.inputs if full else None,
                  result=r.result if full else None)


class Calculations:
    def __init__(self, uow: UowFactory, cache: ModelCache, runner: JobRunner) -> None:
        self.uow, self.cache, self.runner = uow, cache, runner

    # ------------------------------------------------------------------ запуск
    def start(self, req: RunIn) -> RunOut:
        with self.uow() as u:
            ctx = load_context(u, req.version_id, req)
            extra: dict[str, Any] = {"options": req.options}
            measures: list[Measure] = []
            if req.kind == "measures":
                v = u.networks.get_version(req.version_id)
                assert v is not None
                measures = [m.measure for m in u.measures.for_project(v.project_id)]
                extra["measures"] = [(m.code, m.quantity, m.unit_cost, len(m.modifications)) for m in measures]
            if req.kind == "bayes" and "observation_id" in req.options:
                obs = u.observations.get(int(req.options["observation_id"]))
                if obs is None:
                    raise NotFound("Набор наблюдений не найден")
                extra["observation"] = {"years": obs.years, "total": obs.total, "by_group": obs.by_group}
            h = ctx.hash(req.kind, extra)
            done = u.runs.find_done(req.kind, h)
            if done is not None:
                return run_out(done, cached=True)
            inputs = {"params": ctx.payload()["params"], "theta": dict(ctx.theta), "options": req.options,
                      "param_set_id": ctx.param_set_id}
            run = u.runs.add(req.kind, h, inputs, req.version_id, ctx.param_set_id, APP_VERSION)
            u.networks.freeze(req.version_id)  # по версии есть расчёт — её данные больше не меняются
            u.commit()
            run_id = run.id
        fn = self._job(req, ctx, measures, extra)
        self.runner.submit(run_id, fn)
        return self.get(run_id)

    def get(self, run_id: int, full: bool = True) -> RunOut:
        with self.uow() as u:
            r = u.runs.get(run_id)
            if r is None:
                raise NotFound(f"Расчёт {run_id} не найден")
            return run_out(r, full=full)

    def recent(self, version_id: int | None = None, kind: str | None = None) -> list[RunOut]:
        with self.uow() as u:
            return [run_out(r, full=False) for r in u.runs.recent(version_id, kind)]

    def node_rows(self, run_id: int) -> tuple[Rows, Rows]:
        with self.uow() as u:
            r = u.runs.get(run_id, with_rows=True)
            if r is None:
                raise NotFound(f"Расчёт {run_id} не найден")
            return r.node_rows, r.system_rows

    # ------------------------------------------------------------------ расчёты
    def _job(self, req: RunIn, ctx: CalcContext, measures: list[Measure], extra: dict[str, Any]) -> JobFn:
        opts = req.options
        if req.kind == "indices":
            return lambda pr: self._indices(ctx, pr)
        if req.kind == "k4":
            return lambda pr: self._k4(ctx, opts, pr)
        if req.kind == "sensitivity":
            return lambda pr: self._sensitivity(ctx, pr)
        if req.kind == "measures":
            return lambda pr: self._measures(ctx, measures, opts, pr)
        return lambda pr: self._bayes(ctx, opts, extra.get("observation"), pr)

    def _indices(self, ctx: CalcContext, pr: Progress) -> tuple[dict[str, Any], Rows, Rows]:
        pr(0.1, "Модель сети, категории C0–C3, расчёт режима (К1)")
        model = self.cache.get(ctx)
        pr(0.6, "Показатели узлов и сети (К2), недоотпуск")
        res = IndicesCalculator(model).compute()
        nodes, system = indices_rows(res)
        return indices_dict(model, res), nodes, system

    def _k4(self, ctx: CalcContext, opts: dict[str, Any], pr: Progress) -> tuple[dict[str, Any], Rows, Rows]:
        p = ctx.params
        pr(0.05, "Модель сети и погодный ряд")
        model = self.cache.get(ctx)
        w = weather_for(p)
        pr(0.25, "Выборки «тяжести» отказов по погодным годам (К4)")
        eng = K4Engine(model, w)
        base = eng.result()
        out: dict[str, Any] = {"base": k4_dict(base), "norm_h": p.saidi_norm_h, "base_year": p.base_year}
        if opts.get("no_weather", True):
            pr(0.45, "Сравнение: без учёта погоды")
            nw = K4Engine(model, w, use_weather=False).result()
            out["no_weather"] = {"saidi": stats_dict(nw.saidi), "saifi": stats_dict(nw.saifi),
                                 "saidi_exceedance": pmf_curve(nw.saidi_pmf, nw.dx_saidi, 20.0)}
        years = opts.get("years", [p.base_year + 5, p.base_year + 10, p.base_year + 15])
        pr(0.6, "Прогноз по годам с учётом старения")
        out["forecast"] = [{"year": int(y), **stats_dict(eng.result(year=int(y)).saidi)}
                           for y in [p.base_year, *years]]
        if opts.get("delta_r", True):
            pr(0.75, "Вклад элементов в риск ΔR")
            names = {c.mode.key: c.mode.name for c in model.cases.values()}
            dr = eng.delta_r()
            out["delta_r"] = sorted(({"failure": key_str(k), "name": names[k], "delta_r": v} for k, v in dr.items()),
                                    key=lambda x: -x["delta_r"])
        return out, [], []

    def _sensitivity(self, ctx: CalcContext, pr: Progress) -> tuple[dict[str, Any], Rows, Rows]:
        variations = dissertation_variations()
        pr(0.05, f"Анализ чувствительности: {len(variations)} параметров × 2 значения")
        base, rows = tornado(ctx.network, ctx.params, weather_for(ctx.params), ctx.theta, variations)
        return {"base_r": base, "rows": [{"name": r.name, "r_low": r.r_low, "r_high": r.r_high} for r in
                                         sorted(rows, key=lambda r: -r.spread)]}, [], []

    def _measures(self, ctx: CalcContext, measures: list[Measure], opts: dict[str, Any], pr: Progress
                  ) -> tuple[dict[str, Any], Rows, Rows]:
        if not measures:
            raise ValueError("Для проекта не задано ни одного мероприятия")
        pr(0.02, "Исходный вариант")
        ev = MeasureEvaluator(ctx.network, ctx.params, weather_for(ctx.params), ctx.theta)
        by_code = {m.code: m for m in measures}

        def eff(e: MeasureEffect, names: list[str]) -> dict[str, Any]:
            return {"codes": list(e.codes), "names": names, "cost": e.cost, **stats_dict(e.stats),
                    "d_saidi": e.d_saidi, "d_r": e.d_r, "e_s": e.e_s, "e_r": e.e_r, "kappa": e.kappa}

        singles = []
        programs = [list(p) for p in opts.get("programs", [])]
        total = len(measures) + len(programs) + (1 if opts.get("budget") is not None else 0)
        for j, m in enumerate(measures):
            pr(0.05 + 0.9 * j / total, f"Мероприятие {m.code}")
            singles.append(eff(ev.effect((m,)), [m.name]))
        progs = []
        for j, codes in enumerate(programs):
            pr(0.05 + 0.9 * (len(measures) + j) / total, f"Программа {' + '.join(codes)}")
            ms = [by_code[c] for c in codes if c in by_code]
            progs.append(eff(ev.effect(ms), [m.name for m in ms]))
        out: dict[str, Any] = {"base": stats_dict(ev.base), "measures": singles, "programs": progs,
                               "rank_e_r": [s["codes"][0] for s in sorted(singles, key=lambda s: -s["e_r"])],
                               "rank_e_s": [s["codes"][0] for s in sorted(singles, key=lambda s: -s["e_s"])]}
        if opts.get("budget") is not None:
            pr(0.9, "Выбор программы при бюджете (3.13)")
            best = ev.best_program(measures, float(opts["budget"]))
            out["best"] = {"budget": float(opts["budget"]), **eff(best, [by_code[c].name for c in best.codes])}
        return out, [], []

    def _bayes(self, ctx: CalcContext, opts: dict[str, Any], obs: dict[str, Any] | None, pr: Progress
               ) -> tuple[dict[str, Any], Rows, Rows]:
        p = ctx.params
        pr(0.05, "Литературные интенсивности по группам")
        lit_ctx = CalcContext(ctx.version_id, ctx.network, p, ctx.param_set_id, ctx.profiles, {})
        model = self.cache.get(lit_ctx)
        lam = group_lambdas(model.modes)
        o = obs or {"years": opts.get("years", 10), "total": opts.get("total", 3), "by_group": opts.get("by_group", {})}
        oset = ObservationSet.from_counts(float(o["years"]), int(o["total"]),
                                          {k: int(v) for k, v in o["by_group"].items()}, list(lam))
        pr(0.15, "Апостериорное распределение (выборка по значимости)")
        a_prior = float(opts.get("a_prior", 2.0))
        b = posterior(lam, oset, a_prior=a_prior)
        groups = []
        for g, gp in b.groups.items():
            s = b.samples[g] * gp.lam_lit
            hist, edges = np.histogram(s, bins=40, range=(0, 3 * gp.lam_lit), density=True)
            mid = (edges[:-1] + edges[1:]) / 2
            groups.append({"group": g, "label": group_label(g), "lam_lit": gp.lam_lit, "theta_mean": gp.mean,
                           "theta_q05": gp.q05, "theta_q95": gp.q95, "lam_post": gp.lam_post,
                           "posterior_hist": {"x": mid.tolist(), "density": hist.tolist(),
                                              "width": float(edges[1] - edges[0])},
                           "prior_pdf": prior_pdf(gp.lam_lit, a_prior, mid).tolist()})
        pr(0.3, "К4 при литературных и уточнённых параметрах")
        eng = K4Engine(model, weather_for(p), samples=int(opts.get("samples", 3000)))
        grp = {fm.key: fm.group for fm in model.modes}

        def st(pm: np.ndarray) -> K4Stats:
            return stats_from_pmf(pm, p.k4_dx_h, p.saidi_norm_h)

        th_mean = {k: b.groups[g].mean if g in b.groups else 1.0 for k, g in grp.items()}
        lit = eng.pmf()
        plug = eng.pmf(multipliers=th_mean)
        n_draw = int(opts.get("draws", 200))
        pred = np.zeros(p.k4_grid)
        rs = []
        for j in range(n_draw):
            if j % 20 == 0:
                pr(0.35 + 0.6 * j / n_draw, "Прогнозное распределение по выборкам θ")
            th = {k: float(b.samples[g][j]) if g in b.samples else 1.0 for k, g in grp.items()}
            pm = eng.pmf(multipliers=th)
            pred += pm
            rs.append(st(pm).r)
        pred /= n_draw
        return {
            "observation": o, "a_prior": a_prior, "groups": groups, "ess": b.ess, "norm_h": p.saidi_norm_h,
            "lam_total": {"mean": b.lam_total[0], "q05": b.lam_total[1], "q95": b.lam_total[2]},
            "theta": {g: gp.mean for g, gp in b.groups.items()},
            "k4_literature": stats_dict(st(lit)), "k4_plugin": stats_dict(st(plug)),
            "k4_predictive": stats_dict(st(pred)),
            "r_draws": {"q05": float(np.quantile(rs, 0.05)), "median": float(np.median(rs)),
                        "q95": float(np.quantile(rs, 0.95))},
            "exceedance_literature": pmf_curve(lit, p.k4_dx_h, 20.0),
            "exceedance_predictive": pmf_curve(pred, p.k4_dx_h, 20.0),
        }, [], []
