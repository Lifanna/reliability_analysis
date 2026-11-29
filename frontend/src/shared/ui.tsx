// Общие простые компоненты интерфейса (без обращения к серверу и контекстам). Стили — Tailwind CSS.
import { useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { fmtg, parseNum } from "./format";

/** Склеить классы, пропуская пустые. */
export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

type Variant = "default" | "primary" | "danger" | "link";

const VARIANTS: Record<Variant, string> = {
  default: "rounded border border-gray-300 bg-white px-3 py-1 hover:enabled:bg-gray-50",
  primary: "rounded border border-accent bg-accent px-3 py-1 text-white hover:enabled:bg-accent-dark",
  danger: "rounded border border-gray-300 bg-white px-3 py-1 text-red-700 hover:enabled:bg-red-50",
  link: "text-accent hover:enabled:underline",
};

export function Button({
  variant = "default",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type="button"
      className={cx(
        VARIANTS[variant],
        "cursor-pointer disabled:cursor-default disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}

export function Panel({
  title,
  children,
  actions,
  className,
}: {
  title?: ReactNode;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={cx("mb-3.5 min-w-0 rounded-md border border-gray-300 bg-white px-3.5 py-3", className)}
    >
      {(title || actions) && (
        <header className="mb-2 flex flex-wrap items-center gap-2.5">
          {title && <h2 className="mr-auto text-base font-semibold">{title}</h2>}
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function ErrorBox({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return (
    <div className="my-2 rounded border border-red-200 bg-red-50 px-2.5 py-2 text-red-700" role="alert">
      {error}
    </div>
  );
}

export function OkBox({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <div className="my-2 rounded border border-green-200 bg-green-50 px-2.5 py-1.5 text-green-800">
      {text}
    </div>
  );
}

export function Muted({ children, small }: { children: ReactNode; small?: boolean }) {
  return <p className={cx("my-1.5 text-gray-500", small && "text-xs")}>{children}</p>;
}

export function Spinner({ text = "Загрузка…" }: { text?: string }) {
  return <div className="p-5 text-gray-500">{text}</div>;
}

/** Значок «?» со всплывающим пояснением. */
export function Hint({ text }: { text: string }) {
  return (
    <span
      className="inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full bg-gray-200 text-[11px] text-gray-700"
      title={text}
      aria-label={text}
    >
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
      className={cx("text-right", bad && "border-red-700! bg-red-50!")}
      style={{ width }}
      value={text}
      disabled={disabled}
      aria-label={label}
      aria-invalid={bad}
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
      <Muted>Раздел появится на этапе {stage} (CLAUDE.md, раздел 9).</Muted>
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
    <div className="my-2 flex flex-wrap gap-0.5 border-b border-gray-300" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          role="tab"
          aria-selected={t.id === value}
          className={cx(
            "cursor-pointer rounded-t border border-b-0 px-3 py-1",
            t.id === value
              ? "-mb-px border-gray-300 bg-white font-semibold"
              : "border-transparent hover:bg-gray-50",
          )}
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

/** Таблица «название — значение» (параметры элемента и т. п.). */
export function KeyValue({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <table className="w-full border-collapse text-[13px]">
      <tbody>
        {rows.map(([k, v]) => (
          <tr key={k}>
            <th className="w-[45%] py-0.5 pr-2 text-left align-top font-normal text-gray-500">{k}</th>
            <td className="py-0.5">{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
