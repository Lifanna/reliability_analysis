// Раздел «Уточнение по наблюдениям»: ввод числа отказов за T лет (всего и по группам), байесовское уточнение
// интенсивностей отказов групп (3.6)–(3.10), априорные и апостериорные распределения, прогнозный R с интервалом.
import { useProject } from "../../app/ProjectContext";
import { LineChart } from "../../shared/charts/charts";
import { INK2, S2 } from "../../shared/charts/core";
import { HistCurve, HistLegend } from "../../shared/charts/more";
import { DataTable, PngLink } from "../../shared/DataTable";
import { fmt, fmtg } from "../../shared/format";
import { RunProgress } from "../../shared/RunProgress";
import { Button, ErrorBox, Hint, Muted, NumberField, OkBox, Panel, Spinner } from "../../shared/ui";
import { runCaption } from "../reliability/runInfo";
import { THETA_GROUPS } from "../reliability/types";
import { BayesProvider, useBayes } from "./BayesContext";
import type { BayesResult } from "./types";

const CH3_SET = "Глава 3: выключатели отказывают";
const label = (g: string) => THETA_GROUPS.find((t) => t.key === g)?.label ?? g;

function ObservationPanel() {
  const b = useBayes();
  const p = useProject();
  const f = b.form;
  const noSwitches = p.paramSet !== undefined && p.paramSet.params.switches_fail !== true;
  const ch3 = p.paramSets.find((x) => x.name === CH3_SET);
  const known = Object.values(f.byGroup).filter((v) => v !== null).length;
  return (
    <Panel
      title="Наблюдения отказов"
      actions={
        <>
          <Button variant="primary" disabled={b.busy || p.versionId === null} onClick={() => void b.refine()}>
            Уточнить параметры
          </Button>
          <Button disabled={b.busy} onClick={() => void b.saveObservation()}>
            Сохранить набор наблюдений
          </Button>
        </>
      }
    >
      <Muted small>
        Интенсивность отказов каждой группы уточняется по числу зарегистрированных отказов: λ = θ·λлит, где θ
        — неизвестный множитель с априорным распределением Gamma(a, a) (3.7). Если в учёте отказы не разделены
        по группам, оставьте поля групп пустыми — используется общее число.
      </Muted>
      <div className="mt-2 flex flex-wrap items-end gap-4 text-xs">
        <label className="flex flex-col gap-0.5">
          Сохранённые наборы
          <select
            value=""
            onChange={(e) => {
              const o = b.observations.find((x) => String(x.id) === e.target.value);
              if (o) b.pick(o);
            }}
          >
            <option value="">— выбрать —</option>
            {b.observations.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-0.5">
          Название набора
          <input
            value={f.name}
            style={{ width: 260 }}
            onChange={(e) => b.setForm({ name: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-0.5">
          Лет наблюдения T
          <NumberField
            width={70}
            label="Лет наблюдения"
            value={f.years}
            onChange={(v) => b.setForm({ years: v })}
          />
        </label>
        <label className="flex flex-col gap-0.5">
          Отказов всего
          <NumberField
            width={70}
            label="Отказов всего"
            value={f.total}
            onChange={(v) => b.setForm({ total: v })}
          />
        </label>
      </div>
      <div className="mt-2 flex flex-wrap items-end gap-4 text-xs">
        <span className="pb-1 text-gray-600">из них по группам (если известно):</span>
        {THETA_GROUPS.map((g) => (
          <label key={g.key} className="flex flex-col gap-0.5">
            {g.label}
            <NumberField
              width={70}
              label={`Отказов: ${g.label}`}
              value={f.byGroup[g.key] ?? null}
              onChange={(v) => b.setForm({ byGroup: { ...f.byGroup, [g.key]: v } })}
            />
          </label>
        ))}
        <label className="flex flex-col gap-0.5">
          <span>
            Параметр a{" "}
            <Hint text="Априорное распределение θ ~ Gamma(a, a): среднее 1, коэффициент вариации 1/√a. a = 2 (по умолчанию) — литературные интенсивности известны с точностью около ±70 %. Чем больше a, тем меньше наблюдения меняют литературные значения." />
          </span>
          <NumberField width={60} label="Параметр a" value={b.aPrior} onChange={b.setAPrior} />
        </label>
      </div>
      {known === THETA_GROUPS.length && (
        <Muted small>Заданы все группы — общее число отказов не используется.</Muted>
      )}
      {noSwitches && (
        <div className="mt-2 rounded border border-amber-300 bg-amber-50 px-2 py-1 text-xs">
          В наборе параметров «{p.paramSet?.name}» выключатели не отказывают, поэтому группа «Выключатели» не
          уточняется. В главе 3 расчёт выполнен с набором «{CH3_SET}».{" "}
          {ch3 && (
            <Button className="px-2! py-0.5! text-xs" onClick={() => p.selectParamSet(ch3.id)}>
              Выбрать этот набор
            </Button>
          )}
        </div>
      )}
      <div className="mt-2">
        <RunProgress
          title="Байесовское уточнение и прогнозное распределение SAIDI"
          run={b.run}
          busy={b.busy}
        />
      </div>
      <ErrorBox error={b.error} />
      <OkBox text={b.info} />
    </Panel>
  );
}

function GroupsPanel({ r, runId }: { r: BayesResult; runId: number }) {
  const b = useBayes();
  const p = useProject();
  const o = r.observation;
  const byGroup = Object.entries(o.by_group);
  const applied = Object.entries(r.theta).every(([g, v]) => Math.abs((p.theta[g] ?? 1) - v) < 1e-9);
  return (
    <Panel
      title="Уточнённые интенсивности отказов по группам"
      actions={<PngLink href={`/api/runs/${runId}/figures/bayes_dists.png`} />}
    >
      <Muted small>
        Наблюдения: {o.total} отказов за {fmtg(o.years)} лет
        {byGroup.length > 0 && `, из них ${byGroup.map(([g, n]) => `${label(g)} — ${n}`).join(", ")}`}.
        Априорное распределение θ ~ Gamma({fmtg(r.a_prior)}, {fmtg(r.a_prior)}); эффективный объём выборки по
        значимости — {fmt(r.ess, 0)}.
      </Muted>
      <DataTable
        cols={[
          { label: "Группа" },
          { label: "λлит, 1/год", digits: 4 },
          { label: "θ (среднее)", digits: 3 },
          { label: "θ, 5 %", digits: 3 },
          { label: "θ, 95 %", digits: 3 },
          { label: "λ уточн., 1/год", digits: 4 },
        ]}
        rows={[
          ...r.groups.map((g) => [g.label, g.lam_lit, g.theta_mean, g.theta_q05, g.theta_q95, g.lam_post]),
          [
            "Всего (λ уточн.: 5 % … 95 %)",
            r.groups.reduce((a, g) => a + g.lam_lit, 0),
            null,
            null,
            null,
            `${fmt(r.lam_total.mean, 4)} (${fmt(r.lam_total.q05, 3)} … ${fmt(r.lam_total.q95, 3)})`,
          ],
        ]}
        csvName="bayes_gruppy.csv"
        excelHref={`/api/report.xlsx?runs=${runId}&table=${encodeURIComponent("Байес — группы")}`}
      />
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        <Button variant="primary" disabled={applied} onClick={b.applyTheta}>
          {applied ? "Уточнённые θ уже используются в расчётах" : "Использовать уточнённые θ в расчётах"}
        </Button>
        <span className="text-gray-600">
          θ: {r.groups.map((g) => `${label(g.group)} ${fmt(g.theta_mean, 3)}`).join("; ")}
        </span>
      </div>
      <h3 className="mt-3 mb-1 font-semibold">
        Априорные и апостериорные распределения интенсивности отказов
      </h3>
      <div className="grid grid-cols-2 gap-3">
        {r.groups.map((g) => (
          <HistCurve
            key={g.group}
            title={g.label}
            label={`Распределения интенсивности отказов: ${g.label}`}
            x={g.posterior_hist.x}
            hist={g.posterior_hist.density}
            curve={g.prior_pdf}
            width={g.posterior_hist.width}
            marks={[
              { x: g.lam_lit, label: `λлит = ${fmtg(g.lam_lit, 3)}`, color: INK2 },
              { x: g.lam_post, label: `λ уточн. = ${fmtg(g.lam_post, 3)}`, color: S2 },
            ]}
          />
        ))}
      </div>
      <HistLegend />
    </Panel>
  );
}

function ForecastPanel({ r, runId }: { r: BayesResult; runId: number }) {
  const rows: [string, number, number, number | null][] = [
    ["Литературные параметры (θ = 1)", r.k4_literature.mean, r.k4_literature.q90, r.k4_literature.r],
    ["Апостериорные средние θ", r.k4_plugin.mean, r.k4_plugin.q90, r.k4_plugin.r],
    [
      "Прогнозное распределение (усреднение по выборкам θ)",
      r.k4_predictive.mean,
      r.k4_predictive.q90,
      r.k4_predictive.r,
    ],
  ];
  const d = r.r_draws;
  return (
    <Panel
      title="Прогнозное распределение годового SAIDI (К4)"
      actions={<PngLink href={`/api/runs/${runId}/figures/bayes_exceedance.png`} />}
    >
      <DataTable
        cols={[
          { label: "Вариант" },
          { label: "Среднее SAIDI, ч", digits: 3 },
          { label: "SAIDI₉₀, ч", digits: 2 },
          { label: `R = P(SAIDI > ${fmt(r.norm_h, 1)} ч)`, digits: 3 },
        ]}
        rows={rows}
        csvName="bayes_k4.csv"
        excelHref={`/api/report.xlsx?runs=${runId}&table=${encodeURIComponent("Байес — К4")}`}
        caption={
          <Muted small>
            Неопределённость R по выборкам θ: 90 % значений — от {fmt(d.q05, 3)} до {fmt(d.q95, 3)} (медиана{" "}
            {fmt(d.median, 3)}).
          </Muted>
        }
      />
      <h3 className="mt-3 mb-1 font-semibold">Функция превышения годового SAIDI</h3>
      <LineChart
        label="Функция превышения SAIDI: литература и байесовский прогноз"
        series={[
          {
            name: "литературные параметры",
            x: r.exceedance_literature.x,
            y: r.exceedance_literature.p,
            dash: true,
          },
          {
            name: "прогноз по наблюдениям (байес)",
            x: r.exceedance_predictive.x,
            y: r.exceedance_predictive.p,
          },
        ]}
        markers={[
          {
            x: r.norm_h,
            label: `норматив ${fmt(r.norm_h, 1)} ч: R = ${fmt(r.k4_predictive.r ?? 0, 3)} (литература ${fmt(r.k4_literature.r ?? 0, 3)})`,
          },
        ]}
        xLabel="SAIDI за год, ч"
        yLabel="P(SAIDI > s)"
        xMax={Math.max(10, r.k4_literature.q90 * 1.5)}
        yMax={1}
      />
    </Panel>
  );
}

function Content() {
  const b = useBayes();
  const p = useProject();
  const run = b.run;
  return (
    <div className="max-w-[1100px]">
      <ObservationPanel />
      {b.busy && !b.result && <Spinner text="Уточнение параметров (около минуты)…" />}
      {b.result && run && (
        <>
          <div className="mb-2 flex flex-wrap items-center gap-3 text-xs text-gray-600">
            <span>{runCaption(run, p.paramSets, false)}</span>
            <a
              href={`/api/report.xlsx?runs=${run.id}`}
              download
              className="rounded border border-gray-300 bg-white px-3 py-1 text-gray-900 hover:bg-gray-50"
            >
              Отчёт (Excel)
            </a>
          </div>
          <GroupsPanel r={b.result} runId={run.id} />
          <ForecastPanel r={b.result} runId={run.id} />
        </>
      )}
    </div>
  );
}

export function BayesPage() {
  return (
    <BayesProvider>
      <Content />
    </BayesProvider>
  );
}
