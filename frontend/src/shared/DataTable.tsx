// Таблица результатов с выгрузкой в CSV (в браузере) и Excel (с сервера).
import type { ReactNode } from "react";
import { type Cell, downloadCsv } from "./csv";
import { fmt } from "./format";
import { Button } from "./ui";

export interface Col {
  label: string;
  digits?: number; // для чисел; без digits — как есть
  align?: "left" | "right";
}

export function DataTable({
  cols,
  rows,
  csvName,
  excelHref,
  caption,
}: {
  cols: Col[];
  rows: Cell[][];
  csvName: string;
  excelHref?: string;
  caption?: ReactNode;
}) {
  const show = (v: Cell, c: Col) =>
    typeof v === "number" ? (c.digits !== undefined ? fmt(v, c.digits) : String(v)) : (v ?? "—");
  return (
    <div>
      <div className="mb-1 flex flex-wrap items-center gap-2">
        {caption && <div className="mr-auto text-xs text-gray-500">{caption}</div>}
        <Button
          className="px-2! py-0.5! text-xs"
          onClick={() =>
            downloadCsv(
              csvName,
              cols.map((c) => c.label),
              rows,
            )
          }
        >
          CSV
        </Button>
        {excelHref && (
          <a
            href={excelHref}
            className="rounded border border-gray-300 bg-white px-2 py-0.5 text-xs hover:bg-gray-50"
            download
          >
            Excel
          </a>
        )}
      </div>
      <div className="max-h-[420px] overflow-auto">
        <table className="w-full border-collapse text-[13px]">
          <thead>
            <tr>
              {cols.map((c) => (
                <th
                  key={c.label}
                  className="sticky top-0 border border-gray-200 bg-gray-50 px-1.5 py-1 text-left font-semibold"
                >
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="hover:bg-indigo-50/40">
                {r.map((v, j) => {
                  const c = cols[j] ?? { label: "" };
                  return (
                    <td
                      key={j}
                      className={`border border-gray-200 px-1.5 py-0.5 ${
                        (c.align ?? (typeof v === "number" ? "right" : "left")) === "right"
                          ? "text-right"
                          : ""
                      }`}
                    >
                      {show(v, c)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Ссылка «PNG (300 dpi)» на рисунок, построенный сервером в стиле рисунков диссертации. */
export function PngLink({ href }: { href: string }) {
  return (
    <a
      href={href}
      download
      className="rounded border border-gray-300 bg-white px-2 py-0.5 text-xs hover:bg-gray-50"
      title="Рисунок для диссертации: PNG, 300 dpi, белый фон"
    >
      PNG 300 dpi
    </a>
  );
}
