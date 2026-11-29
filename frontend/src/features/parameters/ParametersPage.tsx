// Раздел «Параметры метода»: форма по группам К1–К4, «Восстановить значения диссертации», сохранение набора.
import { useState } from "react";
import type { MethodParams } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { fmtg } from "../../shared/format";
import { Button, cx, ErrorBox, Hint, NumberField, Panel, Spinner, OkBox } from "../../shared/ui";
import { PARAM_GROUPS, type ParamMeta } from "./paramMeta";
import { ParametersProvider, useParameters } from "./ParametersContext";

/** Форма параметров (простой компонент): значения, значения диссертации для сравнения, изменение. */
export function ParamForm({
  values,
  reference,
  onChange,
  showAdvanced,
}: {
  values: MethodParams;
  reference: MethodParams | null;
  onChange: (key: string, v: number | boolean | string) => void;
  showAdvanced: boolean;
}) {
  const field = (m: ParamMeta) => {
    const v = values[m.key];
    if (m.kind === "bool")
      return (
        <input
          type="checkbox"
          checked={Boolean(v)}
          aria-label={m.label}
          onChange={(e) => onChange(m.key, e.target.checked)}
        />
      );
    if (m.kind === "enum")
      return (
        <select
          className="max-w-[220px]"
          value={String(v)}
          aria-label={m.label}
          onChange={(e) => onChange(m.key, e.target.value)}
        >
          {m.options?.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      );
    return (
      <NumberField
        value={typeof v === "number" ? v : null}
        label={m.label}
        onChange={(x) => x !== null && onChange(m.key, m.kind === "int" ? Math.round(x) : x)}
      />
    );
  };
  const refText = (m: ParamMeta) => {
    const r = reference?.[m.key];
    if (r === undefined) return "";
    if (typeof r === "boolean") return r ? "да" : "нет";
    if (typeof r === "number") return fmtg(r, 6);
    return m.options?.find((o) => o.value === r)?.label ?? String(r);
  };
  return (
    <div>
      {PARAM_GROUPS.map((g) => (
        <fieldset key={g.title} className="my-2.5 rounded border border-gray-300 px-2.5 py-1.5">
          <legend className="px-1 font-semibold">{g.title}</legend>
          <table className="w-full table-fixed">
            <tbody>
              {g.items
                .filter((m) => showAdvanced || !m.advanced)
                .map((m) => {
                  const changed = reference && String(reference[m.key]) !== String(values[m.key]);
                  return (
                    <tr key={m.key} data-changed={changed ? "1" : undefined}>
                      <th
                        className={cx(
                          "w-[46%] py-0.5 pr-3 text-left font-normal",
                          changed && "font-semibold text-accent",
                        )}
                      >
                        {m.label}
                        {m.unit ? `, ${m.unit}` : ""} {m.hint && <Hint text={m.hint} />}
                      </th>
                      <td className="w-[230px] py-0.5 pr-2.5">{field(m)}</td>
                      <td className="py-0.5 text-xs text-gray-500">диссертация: {refText(m)}</td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </fieldset>
      ))}
    </div>
  );
}

function Content() {
  const p = useProject();
  const c = useParameters();
  const [adv, setAdv] = useState(false);
  if (!c.current) return <Spinner />;
  const isDiss = c.current.is_dissertation;
  return (
    <Panel
      title="Параметры метода"
      actions={
        <>
          <Button onClick={c.restore} title="Подставить значения глав 2–3 диссертации">
            Восстановить значения диссертации
          </Button>
          {!isDiss && (
            <Button variant="primary" disabled={!c.dirty || c.saving} onClick={() => void c.save(false)}>
              Сохранить
            </Button>
          )}
          <Button
            variant={isDiss ? "primary" : "default"}
            disabled={c.saving || (isDiss && !c.dirty)}
            onClick={() => void c.save(true)}
          >
            Сохранить как новый набор
          </Button>
          {!isDiss && (
            <Button variant="danger" onClick={() => void c.remove()}>
              Удалить набор
            </Button>
          )}
        </>
      }
    >
      <ErrorBox error={c.error} />
      <OkBox text={c.message} />
      <p className="my-1.5 text-xs">
        Набор для расчётов выбирается в заголовке («Параметры»). Сейчас: <b>{p.paramSet?.name}</b>.{" "}
        {isDiss && "Набор «Значения диссертации» только для чтения — изменения сохраняются новым набором."}
      </p>
      <label>
        Название набора{" "}
        <input
          value={c.name}
          onChange={(e) => c.rename(e.target.value)}
          style={{ width: 360 }}
          aria-label="Название набора"
        />
      </label>{" "}
      <label className="text-xs">
        <input type="checkbox" checked={adv} onChange={(e) => setAdv(e.target.checked)} /> дополнительные
        параметры
      </label>
      <ParamForm
        values={c.draft}
        reference={(c.dissertation?.params as MethodParams | undefined) ?? null}
        onChange={c.set}
        showAdvanced={adv}
      />
    </Panel>
  );
}

export function ParametersPage() {
  return (
    <ParametersProvider>
      <Content />
    </ParametersProvider>
  );
}
