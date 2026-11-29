// Редактируемая таблица: числа с запятой, флажки, списки; добавление и удаление строк.
import { Button, NumberField } from "./ui";

export interface Column<T> {
  key: keyof T & string;
  label: string;
  kind: "text" | "num" | "int" | "bool" | "select";
  options?: { value: string; label: string }[];
  width?: number;
  hint?: string;
}

const TH =
  "sticky top-0 border border-gray-200 bg-gray-50 px-1.5 py-1 text-left font-semibold whitespace-nowrap";
const TD = "border border-gray-200 px-1.5 py-0.5 whitespace-nowrap";

export function EditableTable<T extends object>({
  rows,
  columns,
  onChange,
  onDelete,
  rowKey,
}: {
  rows: T[];
  columns: Column<T>[];
  onChange: (index: number, row: T) => void;
  onDelete?: (index: number) => void;
  rowKey: (row: T, index: number) => string | number;
}) {
  const set = (i: number, row: T, key: keyof T, v: unknown) => onChange(i, { ...row, [key]: v });
  return (
    <div className="mb-2 max-h-[520px] overflow-auto">
      <table className="border-collapse text-[13px]">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} title={c.hint} className={TH}>
                {c.label}
              </th>
            ))}
            {onDelete && <th className={TH} />}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            const r = row as Record<string, unknown>;
            return (
              <tr key={rowKey(row, i)}>
                {columns.map((c) => {
                  const v = r[c.key];
                  return (
                    <td key={c.key} className={TD}>
                      {c.kind === "bool" ? (
                        <input
                          type="checkbox"
                          checked={Boolean(v)}
                          aria-label={c.label}
                          onChange={(e) => set(i, row, c.key, e.target.checked)}
                        />
                      ) : c.kind === "select" ? (
                        <select
                          value={String(v ?? "")}
                          aria-label={c.label}
                          onChange={(e) => set(i, row, c.key, e.target.value)}
                        >
                          {c.options?.map((o) => (
                            <option key={o.value} value={o.value}>
                              {o.label}
                            </option>
                          ))}
                        </select>
                      ) : c.kind === "text" ? (
                        <input
                          value={String(v ?? "")}
                          style={{ width: c.width ?? 180 }}
                          aria-label={c.label}
                          onChange={(e) => set(i, row, c.key, e.target.value)}
                        />
                      ) : (
                        <NumberField
                          value={v as number | null}
                          width={c.width ?? 80}
                          label={c.label}
                          onChange={(x) =>
                            set(i, row, c.key, x === null ? null : c.kind === "int" ? Math.round(x) : x)
                          }
                        />
                      )}
                    </td>
                  );
                })}
                {onDelete && (
                  <td className={TD}>
                    <Button
                      variant="link"
                      className="text-red-700!"
                      title="Удалить строку"
                      onClick={() => onDelete(i)}
                    >
                      ✕
                    </Button>
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
