// Раздел «Параметры метода»: форма по группам К1–К4, «Восстановить значения диссертации», сохранение набора.
import { useState } from "react";
import type { MethodParams } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { fmtg } from "../../shared/format";
import { ErrorBox, Hint, NumberField, Panel, Spinner } from "../../shared/ui";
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
        <select value={String(v)} aria-label={m.label} onChange={(e) => onChange(m.key, e.target.value)}>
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
    <div className="param-groups">
      {PARAM_GROUPS.map((g) => (
        <fieldset key={g.title}>
          <legend>{g.title}</legend>
          <table className="params">
            <tbody>
              {g.items
                .filter((m) => showAdvanced || !m.advanced)
                .map((m) => {
                  const changed = reference && String(reference[m.key]) !== String(values[m.key]);
                  return (
                    <tr key={m.key} className={changed ? "changed" : ""}>
                      <th>
                        {m.label}
                        {m.unit ? `, ${m.unit}` : ""} {m.hint && <Hint text={m.hint} />}
                      </th>
                      <td>{field(m)}</td>
                      <td className="muted small">диссертация: {refText(m)}</td>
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
          <button onClick={c.restore} title="Подставить значения глав 2–3 диссертации">
            Восстановить значения диссертации
          </button>
          {!isDiss && (
            <button className="primary" disabled={!c.dirty || c.saving} onClick={() => void c.save(false)}>
              Сохранить
            </button>
          )}
          <button
            className={isDiss ? "primary" : ""}
            disabled={c.saving || (isDiss && !c.dirty)}
            onClick={() => void c.save(true)}
          >
            Сохранить как новый набор
          </button>
          {!isDiss && (
            <button className="danger" onClick={() => void c.remove()}>
              Удалить набор
            </button>
          )}
        </>
      }
    >
      <ErrorBox error={c.error} />
      {c.message && <div className="ok-box">{c.message}</div>}
      <p className="small">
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
      <label className="small">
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
