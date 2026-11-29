// Общие простые компоненты интерфейса (без обращения к серверу и контекстам).
import { useState, type ReactNode } from "react";
import { fmtg, parseNum } from "./format";

export function Panel({
  title,
  children,
  actions,
}: {
  title?: ReactNode;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <section className="panel">
      {(title || actions) && (
        <header className="panel-head">
          {title && <h2>{title}</h2>}
          {actions && <div className="panel-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function ErrorBox({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return (
    <div className="error-box" role="alert">
      {error}
    </div>
  );
}

export function Spinner({ text = "Загрузка…" }: { text?: string }) {
  return <div className="spinner">{text}</div>;
}

/** Значок «?» со всплывающим пояснением. */
export function Hint({ text }: { text: string }) {
  return (
    <span className="hint" title={text} aria-label={text}>
      ?
    </span>
  );
}

/** Поле ввода числа: принимает запятую и точку, показывает число с запятой. */
export function NumberField({
  value,
  onChange,
  disabled,
  width = 90,
  label,
}: {
  value: number | null | undefined;
  onChange: (v: number | null) => void;
  disabled?: boolean;
  width?: number;
  label?: string;
}) {
  const show = (v: number | null | undefined) => (v === null || v === undefined ? "" : fmtg(v, 10));
  const [text, setText] = useState(show(value));
  const [prev, setPrev] = useState(value);
  if (value !== prev) {
    // значение изменено извне (например, «Восстановить значения диссертации») — обновить текст поля
    setPrev(value);
    if (parseNum(text) !== (value ?? null)) setText(show(value));
  }
  const bad = text.trim() !== "" && parseNum(text) === null;
  return (
    <input
      className={`num ${bad ? "bad" : ""}`}
      style={{ width }}
      value={text}
      disabled={disabled}
      aria-label={label}
      inputMode="decimal"
      onChange={(e) => {
        setText(e.target.value);
        const v = parseNum(e.target.value);
        if (e.target.value.trim() === "" || v !== null) onChange(v);
      }}
    />
  );
}

export function Placeholder({
  title,
  stage,
  children,
}: {
  title: string;
  stage: number;
  children?: ReactNode;
}) {
  return (
    <Panel title={title}>
      <p className="muted">Раздел появится на этапе {stage} (CLAUDE.md, раздел 9).</p>
      {children}
    </Panel>
  );
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: { id: T; label: string }[];
  value: T;
  onChange: (t: T) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.id}
          role="tab"
          aria-selected={t.id === value}
          className={t.id === value ? "tab active" : "tab"}
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}
