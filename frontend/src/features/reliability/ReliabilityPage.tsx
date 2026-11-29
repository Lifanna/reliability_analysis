// Раздел «Расчёт надёжности»: показатели узлов и сети (классический метод и предлагаемый), карта допустимости
// перевода, распределение годового SAIDI (К4), вклад элементов ΔR, прогноз по годам, «торнадо», выгрузка.
import { useState } from "react";
import type { Run } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { GroupedBars, Heatmap, HBars, LineChart, type LineSeries, Tornado } from "../../shared/charts/charts";
import { DataTable, PngLink } from "../../shared/DataTable";
import { fmt } from "../../shared/format";
import { Button, ErrorBox, Muted, NumberField, Panel, Spinner } from "../../shared/ui";
import { CalculationProvider, useCalculation } from "./CalculationContext";
import {
  type CalcKind,
  type IndicesResult,
  type K4Result,
  type SensitivityResult,
  THETA_GROUPS,
} from "./types";

const KIND_LABEL: Record<CalcKind, string> = {
  indices: "Показатели узлов и сети (К1, К2)",
  k4: "Распределение годовых показателей (К3, К4), ΔR, прогноз",
  sensitivity: "Анализ чувствительности",
};

const fig = (run: Run | undefined, name: string, q = "") =>
  run ? `/api/runs/${run.id}/figures/${name}.png${q}` : "";
const xlsx = (run: Run | undefined, table: string) =>
  run ? `/api/report.xlsx?runs=${run.id}&table=${encodeURIComponent(table)}` : undefined;

function Progress({ kind, run, busy }: { kind: CalcKind; run: Run | undefined; busy: boolean | undefined }) {
  if (!run && !busy) return null;
  const pct = Math.round((run?.status === "done" ? 1 : (run?.progress ?? 0)) * 100);
  return (
    <div className="text-xs">
      <div className="flex justify-between gap-2">
        <span className="font-semibold">{KIND_LABEL[kind]}</span>
        <span className="text-gray-500">
          {run?.status === "done"
            ? run.cached
              ? "готовый результат (без пересчёта)"
              : `готово за ${fmt(run.duration_s ?? 0, 1)} с`
            : run?.status === "error"
              ? "ошибка"
              : `${run?.message ?? "в очереди"}… ${pct} %`}
        </span>
      </div>
      <div className="mt-0.5 h-1.5 overflow-hidden rounded bg-gray-200">
        <div
          className={run?.status === "error" ? "h-full bg-red-500" : "h-full bg-accent transition-all"}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function Controls() {
  const c = useCalculation();
  const p = useProject();
  const busy = Object.values(c.busy).some(Boolean);
  const done = (["indices", "k4", "sensitivity"] as CalcKind[]).flatMap((k) => {
    const r = c.runs[k];
    return r?.status === "done" ? [r.id] : [];
  });
  const report = done.length ? `/api/report.xlsx?runs=${done.join(",")}` : undefined;
  return (
    <Panel
      title="Расчёт надёжности"
      actions={
        <>
          <Button variant="primary" disabled={busy} onClick={() => void c.calculate()}>
            Рассчитать
          </Button>
          <Button
            disabled={busy}
            onClick={() => void c.start("sensitivity")}
            title="≈ 1 минута: R при крайних значениях 7 параметров"
          >
            Анализ чувствительности
          </Button>
          {report && (
            <a
              href={report}
              download
              className="rounded border border-gray-300 bg-white px-3 py-1 hover:bg-gray-50"
            >
              Отчёт (Excel)
            </a>
          )}
        </>
      }
    >
      <Muted small>
        Набор параметров — «{p.paramSet?.name}» (выбирается в заголовке). Множители θ уточняют интенсивности
        отказов групп (λ = θ·λлит, глава 3); пустое поле — θ = 1 (литературные значения).
      </Muted>
      <div className="flex flex-wrap items-center gap-3">
        {THETA_GROUPS.map((g) => (
          <label key={g.key} className="text-xs">
            θ {g.label}{" "}
            <NumberField
              width={70}
              label={`θ ${g.label}`}
              value={c.theta[g.key] ?? null}
              onChange={(v) => {
                const t = Object.fromEntries(Object.entries(c.theta).filter(([k]) => k !== g.key));
                c.setTheta(v === null ? t : { ...t, [g.key]: v });
              }}
            />
          </label>
        ))}
        <Button
          className="px-2! py-0.5! text-xs"
          onClick={() => c.setTheta(Object.fromEntries(THETA_GROUPS.map((g) => [g.key, g.ch3])))}
          title="Апостериорные средние табл. 3.7"
        >
          θ главы 3
        </Button>
        <Button className="px-2! py-0.5! text-xs" onClick={() => c.setTheta({})}>
          θ = 1
        </Button>
      </div>
      <div className="mt-2 space-y-1.5">
        {(["indices", "k4", "sensitivity"] as CalcKind[]).map((k) => (
          <Progress key={k} kind={k} run={c.runs[k]} busy={c.busy[k]} />
        ))}
      </div>
      <ErrorBox error={c.error} />
    </Panel>
  );
}

function IndicesPanels({ run }: { run: Run }) {
  const r = run.result as unknown as IndicesResult;
  // по умолчанию — пара, где перевод допустим лишь часть времени (наименьшее π > 0)
  const [pair, setPair] = useState(() => {
    let best = 0;
    r.transfer_maps.forEach((t, i) => {
      const b = r.transfer_maps[best];
      const score = (x: number) => (x > 0 && x < 1 ? x : 2 + x);
      if (b && score(t.pi) < score(b.pi)) best = i;
    });
    return best;
  });
  const u0 = Object.fromEntries(r.nodes.U0.map((x) => [x.node, x]));
  const u1 = Object.fromEntries(r.nodes.U1.map((x) => [x.node, x]));
  const sys = r.system;
  const sysRows: (string | number | null)[][] = [
    ["SAIFI, 1/год", sys.U1.saifi, sys.U.saifi, sys.U0.saifi],
    ["SAIDI, ч/год", sys.U1.saidi, sys.U.saidi, sys.U0.saidi],
    ["CAIDI, ч", sys.U1.caidi, sys.U.caidi, sys.U0.caidi],
    ["ASAI", sys.U1.asai, sys.U.asai, sys.U0.asai],
    ["MAIFI, 1/год", sys.U1.maifi, sys.U.maifi, sys.U0.maifi],
    ["ENS, МВт·ч/год", sys.U1.ens_mwh, sys.U.ens_mwh, sys.U0.ens_mwh],
    ["Кр сети (по SAIDI)", null, r.kr_system, null],
    ["Кр сети (по ENS)", null, r.kr_ens_system, null],
  ];
  const m = r.transfer_maps[pair];
  return (
    <>
      <Panel title="Показатели сети: классический метод и предлагаемый">
        <DataTable
          caption="Классический — идеальный резерв (π ≡ 1); по методу — перевод по режиму (К1); U⁰ — резерв не работает (π ≡ 0)"
          cols={[
            { label: "Показатель" },
            { label: "Классический (π ≡ 1)", digits: 4 },
            { label: "По методу", digits: 4 },
            { label: "Резерв не работает (π ≡ 0)", digits: 4 },
          ]}
          rows={sysRows}
          csvName="pokazateli_seti.csv"
          excelHref={xlsx(run, "Показатели сети")}
        />
      </Panel>
      <Panel title="Показатели узлов" actions={<PngLink href={fig(run, "node_u")} />}>
        <DataTable
          cols={[
            { label: "Узел" },
            { label: "λ, 1/год", digits: 3 },
            { label: "U⁰, ч/год", digits: 3 },
            { label: "U, ч/год", digits: 3 },
            { label: "U¹, ч/год", digits: 3 },
            { label: "r, ч", digits: 2 },
            { label: "Кр", digits: 2 },
            { label: "ENS, МВт·ч/год", digits: 2 },
            { label: "MAIFI, 1/год", digits: 4 },
          ]}
          rows={r.nodes.U.map((x) => [
            x.name,
            x.lam,
            u0[x.node]?.u_h ?? null,
            x.u_h,
            u1[x.node]?.u_h ?? null,
            x.r_h,
            r.kr_node[String(x.node)] ?? null,
            x.ens_mwh,
            x.maifi,
          ])}
          csvName="pokazateli_uzlov.csv"
          excelHref={xlsx(run, "Показатели узлов")}
        />
        <h3 className="mt-3 mb-1 font-semibold">Годовая продолжительность перерывов U⁰, U, U¹ и Кр</h3>
        <GroupedBars
          label="Годовая продолжительность перерывов по узлам"
          categories={r.nodes.U.map((x) => x.name)}
          series={[
            { name: "U⁰ — резерв не работает", values: r.nodes.U.map((x) => u0[x.node]?.u_h ?? 0) },
            { name: "U — по режиму", values: r.nodes.U.map((x) => x.u_h) },
            { name: "U¹ — идеальный резерв", values: r.nodes.U.map((x) => u1[x.node]?.u_h ?? 0) },
          ]}
          notes={r.nodes.U.map((x) => {
            const k = r.kr_node[String(x.node)];
            return k === null || k === undefined ? null : `Кр = ${fmt(k, 2)}`;
          })}
          yLabel="U, ч/год"
        />
      </Panel>
      {m && (
        <Panel
          title="Карта допустимости перевода (месяц × час)"
          actions={<PngLink href={fig(run, "transfer_map", `?failure=${m.failure}&node=${m.node}`)} />}
        >
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <label>
              Отказ → узел{" "}
              <select
                value={pair}
                onChange={(e) => setPair(Number(e.target.value))}
                aria-label="Отказ и узел"
              >
                {r.transfer_maps.map((t, i) => (
                  <option key={`${t.failure}-${t.node}`} value={i}>
                    {t.failure_name} → узел {t.node} (π = {fmt(t.pi, 3)})
                  </option>
                ))}
              </select>
            </label>
            <span className="text-xs text-gray-500">
              доля дней месяца, в которые перевод в этот час допустим по режиму
            </span>
          </div>
          <Heatmap rows={m.map} rowLabels={r.months} label="Карта допустимости перевода" />
        </Panel>
      )}
    </>
  );
}

function K4Panels({ run }: { run: Run }) {
  const r = run.result as unknown as K4Result;
  const b = r.base;
  const series: LineSeries[] = [
    { name: "с учётом погоды (К3 + К4)", x: b.saidi_exceedance.x, y: b.saidi_exceedance.p },
  ];
  if (r.no_weather)
    series.push({
      name: "без учёта погоды",
      x: r.no_weather.saidi_exceedance.x,
      y: r.no_weather.saidi_exceedance.p,
      dash: true,
    });
  const top = (r.delta_r ?? []).filter((x) => x.delta_r > 0).slice(0, 12);
  return (
    <>
      <Panel title="Распределение годового SAIDI (К4)" actions={<PngLink href={fig(run, "exceedance")} />}>
        <DataTable
          cols={[
            { label: "Показатель" },
            { label: "С учётом погоды", digits: 3 },
            { label: "Без учёта погоды", digits: 3 },
          ]}
          rows={[
            ["Среднее SAIDI, ч", b.saidi.mean, r.no_weather?.saidi.mean ?? null],
            ["SAIDI₉₀, ч", b.saidi.q90, r.no_weather?.saidi.q90 ?? null],
            [`R = P(SAIDI > ${fmt(r.norm_h, 1)} ч)`, b.saidi.r, r.no_weather?.saidi.r ?? null],
            ["Среднее SAIFI, 1/год", b.saifi.mean, r.no_weather?.saifi.mean ?? null],
            [
              "Λ по погодным годам: среднее / мин / макс",
              `${fmt(b.lam_years.mean, 3)} / ${fmt(b.lam_years.min, 3)} / ${fmt(b.lam_years.max, 3)}`,
              null,
            ],
          ]}
          csvName="k4.csv"
          excelHref={xlsx(run, "К4")}
        />
        <h3 className="mt-3 mb-1 font-semibold">Функция превышения годового SAIDI</h3>
        <LineChart
          label="Функция превышения годового SAIDI"
          series={series}
          markers={[
            { x: r.norm_h, label: `норматив ${fmt(r.norm_h, 1)} ч, R = ${fmt(b.saidi.r ?? 0, 3)}` },
            { x: b.saidi.q90, label: `SAIDI₉₀ = ${fmt(b.saidi.q90, 2)} ч` },
          ]}
          xLabel="SAIDI за год, ч"
          yLabel="P(SAIDI > s)"
          xMax={Math.max(12, b.saidi.q90 * 1.4)}
          yMax={1}
        />
      </Panel>
      {top.length > 0 && (
        <Panel title="Вклад элементов в риск ΔR" actions={<PngLink href={fig(run, "delta_r")} />}>
          <Muted small>ΔR — на сколько снизится R, если элемент станет абсолютно надёжным (2.42).</Muted>
          <HBars
            label="Вклад элементов в риск"
            items={top.map((x) => ({ name: x.name, value: x.delta_r }))}
            xLabel="ΔR"
          />
          <DataTable
            cols={[{ label: "Элемент" }, { label: "ΔR", digits: 4 }]}
            rows={(r.delta_r ?? []).map((x) => [x.name, x.delta_r])}
            csvName="delta_r.csv"
            excelHref={xlsx(run, "Вклад ΔR")}
          />
        </Panel>
      )}
      {r.forecast.length > 0 && (
        <Panel title="Прогноз по годам с учётом старения" actions={<PngLink href={fig(run, "forecast")} />}>
          <div className="grid grid-cols-2 gap-3">
            <LineChart
              label="Прогноз SAIDI"
              series={[
                {
                  name: "среднее SAIDI",
                  x: r.forecast.map((f) => f.year),
                  y: r.forecast.map((f) => f.mean),
                  markers: true,
                },
                {
                  name: "SAIDI₉₀",
                  x: r.forecast.map((f) => f.year),
                  y: r.forecast.map((f) => f.q90),
                  dash: true,
                  markers: true,
                },
              ]}
              xLabel="Год"
              xTicks={r.forecast.map((f) => f.year)}
              yLabel="SAIDI за год, ч"
              height={260}
              yDigits={2}
            />
            <LineChart
              label="Прогноз R"
              series={[
                {
                  name: "R",
                  x: r.forecast.map((f) => f.year),
                  y: r.forecast.map((f) => f.r ?? 0),
                  markers: true,
                },
              ]}
              xLabel="Год"
              xTicks={r.forecast.map((f) => f.year)}
              yLabel={`R = P(SAIDI > ${fmt(r.norm_h, 1)} ч)`}
              height={260}
            />
          </div>
          <DataTable
            cols={[
              { label: "Год", align: "left" },
              { label: "Среднее SAIDI, ч", digits: 3 },
              { label: "SAIDI₉₀, ч", digits: 2 },
              { label: "R", digits: 3 },
            ]}
            rows={r.forecast.map((f) => [String(f.year), f.mean, f.q90, f.r])}
            csvName="prognoz.csv"
            excelHref={xlsx(run, "Прогноз")}
          />
        </Panel>
      )}
    </>
  );
}

function SensitivityPanel({ run }: { run: Run }) {
  const r = run.result as unknown as SensitivityResult;
  return (
    <Panel
      title="Чувствительность риска R к параметрам («торнадо»)"
      actions={<PngLink href={fig(run, "tornado")} />}
    >
      <Tornado rows={r.rows} base={r.base_r} label="Чувствительность риска R" />
      <DataTable
        cols={[
          { label: "Параметр" },
          { label: "R (нижнее)", digits: 4 },
          { label: "R (верхнее)", digits: 4 },
        ]}
        rows={r.rows.map((x) => [x.name, x.r_low, x.r_high])}
        csvName="chuvstvitelnost.csv"
        excelHref={xlsx(run, "Чувствительность")}
      />
    </Panel>
  );
}

function Content() {
  const c = useCalculation();
  const ind = c.runs.indices?.status === "done" ? c.runs.indices : undefined;
  const k4 = c.runs.k4?.status === "done" ? c.runs.k4 : undefined;
  const sens = c.runs.sensitivity?.status === "done" ? c.runs.sensitivity : undefined;
  return (
    <div className="max-w-[1100px]">
      <Controls />
      {!ind && !k4 && Object.values(c.busy).some(Boolean) && <Spinner text="Расчёт…" />}
      {ind?.result && <IndicesPanels run={ind} />}
      {k4?.result && <K4Panels run={k4} />}
      {sens?.result && <SensitivityPanel run={sens} />}
    </div>
  );
}

export function ReliabilityPage() {
  return (
    <CalculationProvider>
      <Content />
    </CalculationProvider>
  );
}
