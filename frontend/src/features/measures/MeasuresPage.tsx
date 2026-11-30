// Раздел «Мероприятия»: список мероприятий с отметками и редактируемой стоимостью, программы для сравнения,
// бюджет; результат — ΔSAIDI, ΔR, удельная эффективность (3.11), κ (3.12), лучшая программа при бюджете (3.13).
import type { Measure, Run } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { HBars } from "../../shared/charts/charts";
import { Scatter } from "../../shared/charts/more";
import { DataTable, PngLink } from "../../shared/DataTable";
import { fmt, fmtg } from "../../shared/format";
import { RunProgress } from "../../shared/RunProgress";
import { Button, ErrorBox, Hint, Muted, NumberField, Panel, Spinner } from "../../shared/ui";
import { runCaption, thetaText } from "../reliability/runInfo";
import { MeasuresProvider, useMeasures } from "./MeasuresContext";
import { type Effect, type MeasuresResult, programName } from "./types";

const xlsx = (run: Run, table: string) =>
  `/api/report.xlsx?runs=${run.id}&table=${encodeURIComponent(table)}`;

function MeasureRow({ m }: { m: Measure }) {
  const c = useMeasures();
  const e = c.edits[m.id];
  return (
    <tr className="border-b border-gray-200">
      <td className="px-1 py-0.5">
        <input
          type="checkbox"
          aria-label={`Отметить ${m.code}`}
          checked={c.checked.includes(m.code)}
          onChange={() => c.toggle(m.code)}
        />
      </td>
      <td className="px-1 font-semibold">{m.code}</td>
      <td className="px-1">{m.name}</td>
      <td className="px-1 text-right">
        <NumberField
          width={64}
          label={`Количество ${m.code}`}
          value={e ? e.quantity : m.quantity}
          onChange={(v) => c.edit(m.id, { quantity: v })}
        />
      </td>
      <td className="px-1 text-gray-600">{m.unit}</td>
      <td className="px-1 text-right">
        <NumberField
          width={64}
          label={`Цена за единицу ${m.code}`}
          value={e ? e.unit_cost : m.unit_cost}
          onChange={(v) => c.edit(m.id, { unit_cost: v })}
        />
      </td>
      <td className={e ? "px-1 text-right font-semibold text-amber-700" : "px-1 text-right"}>
        {fmtg(c.costOf(m))}
      </td>
    </tr>
  );
}

function ListPanel() {
  const c = useMeasures();
  const p = useProject();
  const unsaved = Object.keys(c.edits).length > 0;
  const noSwitches = p.paramSet !== undefined && p.paramSet.params.switches_fail !== true;
  return (
    <Panel
      title="Мероприятия по повышению надёжности"
      actions={
        <>
          <Button
            variant="primary"
            disabled={c.busy || c.measures.length === 0}
            onClick={() => void c.evaluate()}
          >
            Оценить мероприятия
          </Button>
          {unsaved && (
            <Button disabled={c.busy} onClick={() => void c.saveCosts()}>
              Сохранить стоимости
            </Button>
          )}
        </>
      }
    >
      <Muted small>
        Каждое мероприятие — изменение схемы или параметров сети; его эффект — снижение среднего годового
        SAIDI и риска R по К4. Затраты — в условных единицах (у.е.): 1 у.е. — стоимость установки одного
        разъединителя 10 кВ (ориентировочные соотношения, п. 3.4). Набор параметров — «{p.paramSet?.name}»;{" "}
        {thetaText(p.theta)}.
      </Muted>
      {noSwitches && (
        <div className="mt-1 rounded border border-amber-300 bg-amber-50 px-2 py-1 text-xs">
          В выбранном наборе параметров выключатели не отказывают — эффект вакуумных выключателей (M6) будет
          нулевым. В главе 3 мероприятия оценены с набором «Глава 3: выключатели отказывают» и уточнёнными θ.
        </div>
      )}
      {c.measures.length === 0 ? (
        <Muted>Для этого проекта мероприятия не заданы.</Muted>
      ) : (
        <table className="mt-2 w-full border-collapse text-[13px]">
          <thead>
            <tr className="border-b border-gray-300 text-left text-xs text-gray-600">
              <th className="px-1 font-normal" title="Отметить для составления программы">
                ✓
              </th>
              <th className="px-1 font-normal">Код</th>
              <th className="px-1 font-normal">Мероприятие</th>
              <th className="px-1 text-right font-normal">Количество</th>
              <th className="px-1 font-normal">Ед.</th>
              <th className="px-1 text-right font-normal">Цена за ед., у.е.</th>
              <th className="px-1 text-right font-normal">Затраты c, у.е.</th>
            </tr>
          </thead>
          <tbody>
            {c.measures.map((m) => (
              <MeasureRow key={m.id} m={m} />
            ))}
          </tbody>
        </table>
      )}
      <ProgramsBlock />
      <div className="mt-2">
        <RunProgress title="Оценка мероприятий по К4" run={c.run} busy={c.busy} />
      </div>
      <ErrorBox error={c.error} />
    </Panel>
  );
}

function ProgramsBlock() {
  const c = useMeasures();
  const cost = (codes: string[]) =>
    codes.reduce((a, code) => {
      const m = c.measures.find((x) => x.code === code);
      return a + (m ? c.costOf(m) : 0);
    }, 0);
  const n = c.measures.length;
  return (
    <div className="mt-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">Программы для сравнения:</span>
        {c.programs.length === 0 && <span className="text-gray-500">нет</span>}
        {c.programs.map((pr) => (
          <span
            key={pr.name}
            className="inline-flex items-center gap-1 rounded border border-gray-300 bg-gray-50 px-2 py-0.5"
          >
            <b>{pr.name}</b>: {pr.codes.join(" + ")} ({fmtg(cost(pr.codes))} у.е.)
            <button
              type="button"
              className="cursor-pointer px-0.5 text-gray-500 hover:text-red-700"
              aria-label={`Убрать программу ${pr.name}`}
              onClick={() => c.removeProgram(pr.name)}
            >
              ×
            </button>
          </span>
        ))}
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-2">
        <Button
          className="px-2! py-0.5! text-xs"
          disabled={c.checked.length === 0}
          onClick={c.programFromChecked}
          title="Отметьте мероприятия галочками в таблице"
        >
          Программа из отмеченных ({c.checked.length})
        </Button>
        <Button
          className="px-2! py-0.5! text-xs"
          onClick={c.restorePrograms}
          title="П1–П3 из п. 3.4 диссертации"
        >
          Программы диссертации
        </Button>
        <label className="ml-3 inline-flex items-center gap-1">
          Бюджет B, у.е.
          <NumberField width={60} label="Бюджет" value={c.budget} onChange={c.setBudget} />
          <Hint
            text={`Если задан — программа выбирается по (3.13): минимум R при затратах не выше B. Перебираются все сочетания мероприятий (до ${2 ** n} расчётов К4, несколько минут). Пустое поле — без выбора.`}
          />
        </label>
      </div>
    </div>
  );
}

function effectRow(e: Effect, title: string): (string | number | null)[] {
  return [title, e.cost, e.d_saidi, e.d_r, e.r, e.mean, e.q90];
}

function ResultPanels({ run, r }: { run: Run; r: MeasuresResult }) {
  const c = useMeasures();
  const rank = new Map(r.rank_e_r.map((code, i) => [code, i + 1]));
  const base = r.base;
  const pct = (e: Effect) => (base.r && e.r !== null ? (100 * (base.r - e.r)) / base.r : null);
  const p = useProject();
  const programs = r.programs.map((e) => ({ e, name: programName(c.programs, e.codes) }));
  return (
    <>
      <Panel
        title="Эффект отдельных мероприятий"
        actions={<PngLink href={`/api/runs/${run.id}/figures/measures.png`} />}
      >
        <Muted small>
          {runCaption(run, p.paramSets)}. Исходный вариант: среднее SAIDI {fmt(base.mean, 3)} ч, SAIDI₉₀{" "}
          {fmt(base.q90, 2)} ч, R = {fmt(base.r ?? 0, 4)}.{" "}
          <a href={`/api/report.xlsx?runs=${run.id}`} download className="text-accent underline">
            Отчёт (Excel)
          </a>
        </Muted>
        <DataTable
          cols={[
            { label: "Мероприятие" },
            { label: "c, у.е.", digits: 1 },
            { label: "ΔSAIDI, ч", digits: 4 },
            { label: "ΔR", digits: 4 },
            { label: "R после", digits: 4 },
            { label: "SAIDI₉₀ после, ч", digits: 2 },
            { label: "E_S = ΔSAIDI/c, ч/у.е.", digits: 5 },
            { label: "E_R = ΔR/c, 1/у.е.", digits: 5 },
            { label: "κ = ΔR/ΔSAIDI, 1/ч", digits: 4 },
            { label: "Ранг по E_R", align: "right" },
          ]}
          rows={r.measures.map((e) => [
            `${e.codes[0] ?? ""} ${e.names[0] ?? ""}`,
            e.cost,
            e.d_saidi,
            e.d_r,
            e.r,
            e.q90,
            e.e_s,
            e.e_r,
            e.kappa,
            String(rank.get(e.codes[0] ?? "") ?? "—"),
          ])}
          csvName="meropriyatiya.csv"
          excelHref={xlsx(run, "Мероприятия")}
        />
        <div className="mt-3 grid grid-cols-2 gap-4">
          <div>
            <h3 className="mb-1 font-semibold">Снижение среднего SAIDI и снижение риска R</h3>
            <Scatter
              label="Эффект мероприятий"
              points={r.measures.map((e) => ({
                code: e.codes[0] ?? "",
                x: e.d_saidi,
                y: e.d_r,
                title: `${e.codes[0] ?? ""} ${e.names[0] ?? ""}: ΔSAIDI ${fmt(e.d_saidi, 3)} ч, ΔR ${fmt(e.d_r, 4)}`,
              }))}
              xLabel="Снижение среднего SAIDI, ч"
              yLabel="Снижение риска R"
            />
          </div>
          <div>
            <h3 className="mb-1 font-semibold">Удельная эффективность E_R (снижение R на 1 у.е.)</h3>
            <HBars
              label="Удельная эффективность мероприятий"
              items={[...r.measures]
                .sort((a, b) => b.e_r - a.e_r)
                .map((e) => ({ name: `${e.codes[0] ?? ""} ${e.names[0] ?? ""}`, value: e.e_r }))}
              xLabel="E_R = ΔR / c, 1/у.е."
              digits={5}
            />
          </div>
        </div>
      </Panel>
      {(programs.length > 0 || r.best) && (
        <Panel title="Сравнение программ мероприятий">
          <DataTable
            cols={[
              { label: "Программа" },
              { label: "c, у.е.", digits: 1 },
              { label: "ΔSAIDI, ч", digits: 3 },
              { label: "ΔR", digits: 4 },
              { label: "R после", digits: 4 },
              { label: "Среднее SAIDI после, ч", digits: 3 },
              { label: "SAIDI₉₀ после, ч", digits: 2 },
              { label: "Снижение R, %", digits: 0 },
            ]}
            rows={[
              ...programs.map(({ e, name }) => [
                ...effectRow(e, `${name ? `${name}: ` : ""}${e.codes.join(" + ")}`),
                pct(e),
              ]),
              ...(r.best
                ? [
                    [
                      ...effectRow(
                        r.best,
                        `Лучшая при бюджете ${fmtg(r.best.budget)} у.е. (3.13): ${r.best.codes.join(" + ") || "—"}`,
                      ),
                      pct(r.best),
                    ],
                  ]
                : []),
            ]}
            csvName="programmy.csv"
            excelHref={xlsx(run, "Программы мероприятий")}
          />
        </Panel>
      )}
    </>
  );
}

function Content() {
  const c = useMeasures();
  return (
    <div className="max-w-[1100px]">
      <ListPanel />
      {c.busy && !c.result && <Spinner text="Оценка мероприятий…" />}
      {c.result && c.run && <ResultPanels run={c.run} r={c.result} />}
    </div>
  );
}

export function MeasuresPage() {
  return (
    <MeasuresProvider>
      <Content />
    </MeasuresProvider>
  );
}
