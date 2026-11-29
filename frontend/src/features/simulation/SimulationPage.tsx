// Раздел «Имитация отказа»: щелчок по элементу → месяц, день, час, погода → пошаговая анимация на схеме.
import { useState } from "react";
import { useProject } from "../../app/ProjectContext";
import { fmt } from "../../shared/format";
import { Button, cx, ErrorBox, Muted, Panel, Spinner } from "../../shared/ui";
import { describe } from "../network/describe";
import { NetworkProvider, useNetwork } from "../network/NetworkContext";
import { NetworkSchematic } from "../network/NetworkSchematic";
import { Legend } from "../network/schematic/Legend";
import { SimulationProvider, useSimulation } from "./SimulationContext";
import { CATEGORY_STYLE, NODE_FILL, NODE_STATE_LABEL, stepView } from "./stepView";
import { Timeline, TimelineLegend } from "./Timeline";

const MONTHS = [
  "январь",
  "февраль",
  "март",
  "апрель",
  "май",
  "июнь",
  "июль",
  "август",
  "сентябрь",
  "октябрь",
  "ноябрь",
  "декабрь",
];

function StepControls() {
  const s = useSimulation();
  if (!s.result) return null;
  const steps = s.result.steps;
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <Button onClick={s.prev} disabled={s.step === 0} title="Предыдущий шаг">
        ◀ Назад
      </Button>
      <Button variant="primary" onClick={s.togglePlay} title="Показать все шаги по очереди">
        {s.playing ? "❚❚ Пауза" : "▶ Воспроизвести"}
      </Button>
      <Button onClick={s.next} disabled={s.step >= steps.length - 1} title="Следующий шаг">
        Вперёд ▶
      </Button>
      <div className="flex flex-wrap gap-1" role="tablist" aria-label="Шаги имитации">
        {steps.map((st, i) => (
          <button
            key={st.key}
            type="button"
            role="tab"
            aria-selected={i === s.step}
            onClick={() => s.goto(i)}
            className={cx(
              "cursor-pointer rounded-full border px-2.5 py-0.5 text-xs",
              i === s.step
                ? "border-accent bg-accent text-white"
                : "border-gray-300 bg-white hover:bg-gray-50",
            )}
          >
            {st.title}
          </button>
        ))}
      </div>
    </div>
  );
}

function StepDescription({
  showFull,
  setShowFull,
}: {
  showFull: boolean;
  setShowFull: (v: boolean) => void;
}) {
  const s = useSimulation();
  const step = s.result?.steps[s.step];
  if (!step) return null;
  const regime = showFull && step.regime_full ? step.regime_full : step.regime;
  return (
    <div className="mt-2 rounded border border-gray-200 bg-gray-50 px-3 py-2" aria-live="polite">
      <h3 className="font-semibold">{step.title}</h3>
      <ul className="mt-1 list-disc pl-5">
        {step.actions.map((a) => (
          <li
            key={a}
            className={a.startsWith("Напряжение") || a.startsWith("Ток") ? "text-red-700" : undefined}
          >
            {a}
          </li>
        ))}
      </ul>
      {regime && (
        <p className="mt-1 text-xs text-gray-600">
          На схеме — напряжения в узлах (о.е.) и загрузка участков (% Iдоп) в выбранный час
          {regime.admissible
            ? "; ограничения выполнены."
            : " при попытке перевода (перевод не выполнен); красным — нарушенные ограничения."}
        </p>
      )}
      {step.regime_full && (
        <label className="mt-1 block text-xs">
          <input type="checkbox" checked={showFull} onChange={(e) => setShowFull(e.target.checked)} />{" "}
          показать режим полного перевода (все узлы) — почему перевод частичный
        </label>
      )}
    </div>
  );
}

function Inputs() {
  const s = useSimulation();
  const n = useNetwork();
  const name = (r: { type: "element" | "switch"; id: number }) =>
    (n.network && describe(n.network, r)?.title) ?? `${r.type} ${r.id}`;
  return (
    <div className="space-y-2">
      <div>
        <div className="text-xs text-gray-500">Отказавший объект</div>
        {s.failure ? (
          <div className="font-semibold text-red-700">✕ {name(s.failure)}</div>
        ) : (
          <Muted>Щёлкните по элементу или выключателю на схеме.</Muted>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label>
          Месяц{" "}
          <select
            value={s.month}
            onChange={(e) => s.setTime({ month: Number(e.target.value) })}
            aria-label="Месяц"
          >
            {MONTHS.map((m, i) => (
              <option key={m} value={i + 1}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <label>
          день{" "}
          <input
            type="number"
            min={1}
            max={31}
            className="w-16"
            value={s.day}
            aria-label="День"
            onChange={(e) => s.setTime({ day: Math.max(1, Math.min(31, Number(e.target.value) || 1)) })}
          />
        </label>
        <label>
          час{" "}
          <select
            value={s.hour}
            onChange={(e) => s.setTime({ hour: Number(e.target.value) })}
            aria-label="Час"
          >
            {Array.from({ length: 24 }, (_, h) => (
              <option key={h} value={h}>
                {String(h).padStart(2, "0")}:00
              </option>
            ))}
          </select>
        </label>
      </div>
      <label className="block">
        <input
          type="checkbox"
          checked={s.badWeather}
          onChange={(e) => s.setTime({ badWeather: e.target.checked })}
        />{" "}
        Неблагоприятная погода (ремонт ВЛ дольше в m раз)
      </label>
      <div className="rounded border border-gray-200 p-2">
        <div className="mb-1 text-xs text-gray-500">
          Наложение отказов: объекты, уже находящиеся в ремонте
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant={s.pickMode === "outage" ? "primary" : "default"}
            onClick={() => s.setMode(s.pickMode === "outage" ? "failure" : "outage")}
            title="Щелчок по схеме добавит или уберёт элемент из ремонта"
          >
            {s.pickMode === "outage" ? "Выбор элементов в ремонте… (готово)" : "Выбрать элементы в ремонте"}
          </Button>
          {s.outOfService.length > 0 && (
            <Button variant="link" onClick={s.clearOutages}>
              очистить
            </Button>
          )}
        </div>
        {s.outOfService.length > 0 && (
          <ul className="mt-1 list-disc pl-5 text-amber-800">
            {s.outOfService.map((r) => (
              <li key={`${r.type}${r.id}`}>{name(r)}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function Results() {
  const s = useSimulation();
  const r = s.result;
  if (!r) return null;
  return (
    <div>
      <table className="w-full border-collapse text-[13px]">
        <thead>
          <tr className="bg-gray-50 text-left">
            <th className="border border-gray-200 px-1.5 py-1">Узел</th>
            <th className="border border-gray-200 px-1.5 py-1">Категория</th>
            <th className="border border-gray-200 px-1.5 py-1">Перерыв, ч</th>
            <th className="border border-gray-200 px-1.5 py-1">ENS, МВт·ч</th>
          </tr>
        </thead>
        <tbody>
          {r.nodes.map((x) => (
            <tr key={x.node} data-testid={`res-${x.node}`}>
              <td className="border border-gray-200 px-1.5 py-0.5">{x.name}</td>
              <td className="border border-gray-200 px-1.5 py-0.5">
                <span
                  className={cx("rounded px-1.5 py-0.5 text-xs font-semibold", CATEGORY_STYLE[x.category])}
                >
                  {x.category}
                </span>
                {x.transferred === false && (
                  <span className="ml-1 text-xs text-red-700">перевод недопустим</span>
                )}
                {x.transferred === true && <span className="ml-1 text-xs text-blue-700">переведён</span>}
              </td>
              <td className="border border-gray-200 px-1.5 py-0.5 text-right">{fmt(x.expected_h, 2)}</td>
              <td className="border border-gray-200 px-1.5 py-0.5 text-right">{fmt(x.ens_mwh, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="mt-2 space-y-0.5 text-[13px]">
        <li>
          Отключено потребителей (устойчиво): <b>{r.totals.customers_interrupted}</b>
        </li>
        <li>
          Вклад отказа в SAIDI: <b>{fmt(r.totals.saidi_contribution_h, 3)} ч</b> (потребителе-часы:{" "}
          {fmt(r.totals.customer_hours, 0)})
        </li>
        <li>
          Недоотпуск: <b>{fmt(r.totals.ens_mwh, 2)} МВт·ч</b>
        </li>
        <li>
          Время восстановления: {fmt(r.repair_h, 1)} ч; время переключений τ: {fmt(r.switch_h, 1)} ч
        </li>
        {r.totals.momentary_nodes.length > 0 && (
          <li className="text-purple-800">
            Кратковременный перерыв (АВР, MAIFI): узлы {r.totals.momentary_nodes.join(", ")}
          </li>
        )}
      </ul>
      <h3 className="mt-3 mb-1 font-semibold">Шкала времени перерыва</h3>
      <Timeline nodes={r.nodes} repairH={r.repair_h} switchH={r.switch_h} />
      <TimelineLegend />
    </div>
  );
}

function NodeLegend() {
  return (
    <div className="mt-1 flex flex-wrap gap-3 text-xs text-gray-600">
      <span>Заливка КТП:</span>
      {Object.entries(NODE_STATE_LABEL).map(([k, t]) => (
        <span key={k} className="inline-flex items-center gap-1">
          <span
            className="inline-block h-3 w-3 rounded-full border border-gray-500"
            style={{ background: NODE_FILL[k] }}
          />{" "}
          {t}
        </span>
      ))}
    </div>
  );
}

function Content() {
  const p = useProject();
  const n = useNetwork();
  const s = useSimulation();
  const [showFull, setShowFull] = useState(false);
  if (n.loading && !n.network) return <Spinner />;
  if (!n.network) return <ErrorBox error={n.error} />;
  const params = p.paramSet?.params ?? {};
  const limits = {
    uMin: typeof params.u_min_pu === "number" ? params.u_min_pu : 0.9,
    uMax: typeof params.u_max_pu === "number" ? params.u_max_pu : 1.1,
  };
  const step = s.result?.steps[s.step];
  const view = step ? stepView(step, limits, showFull ? "full" : "accepted") : {};
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_380px] items-start gap-3.5">
      <Panel
        title={`Имитация отказа: ${n.network.name}`}
        actions={s.loading && <span className="text-gray-500">расчёт…</span>}
      >
        <Muted small>
          {s.pickMode === "outage"
            ? "Режим выбора элементов в ремонте: щелчок по элементу добавляет или убирает его."
            : "Щёлкните по элементу или выключателю — это отказ. Затем смотрите шаги кнопками или «Воспроизвести»."}
        </Muted>
        <NetworkSchematic onSelect={(r) => r && s.pick(r)} height={520} {...view} />
        <StepControls />
        <StepDescription showFull={showFull} setShowFull={setShowFull} />
        <Legend states={["on", "off", "fault", "zone", "restored", "reserve", "repair"]} />
        <NodeLegend />
      </Panel>
      <div>
        <Panel title="Отказ и время">
          <Inputs />
          <ErrorBox error={s.error} />
        </Panel>
        {s.result && (
          <Panel title="Итог по узлам">
            <Results />
          </Panel>
        )}
      </div>
    </div>
  );
}

export function SimulationPage() {
  const p = useProject();
  if (p.loading) return <Spinner />;
  return (
    <NetworkProvider versionId={p.versionId}>
      <SimulationProvider>
        <Content />
      </SimulationProvider>
    </NetworkProvider>
  );
}
