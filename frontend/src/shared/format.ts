// Числа в интерфейсе — с десятичной запятой (как в диссертации).

/** Число с заданным числом знаков после запятой: 0.311 → «0,311». */
export function fmt(x: number | null | undefined, digits = 2): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return x.toLocaleString("ru-RU", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  });
}

/** Значимые цифры без лишних нулей: 0.0150 → «0,015», 16 → «16». */
export function fmtg(x: number | null | undefined, maxDigits = 4): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return x.toLocaleString("ru-RU", { maximumSignificantDigits: maxDigits, useGrouping: false });
}

/** Ввод числа: принимает и запятую, и точку. Пустая строка или ошибка — null. */
export function parseNum(s: string): number | null {
  const t = s.trim().replace(/\s/g, "").replace(",", ".");
  if (t === "" || t === "-" || t === ".") return null;
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}
