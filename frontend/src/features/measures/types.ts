// Результат оценки мероприятий (поле result запуска вида «measures», application/calculations.py).

export interface Effect {
  codes: string[];
  names: string[];
  cost: number;
  mean: number;
  sd: number;
  q90: number;
  r: number | null;
  d_saidi: number;
  d_r: number;
  e_s: number;
  e_r: number;
  kappa: number;
}

export interface MeasuresResult {
  base: { mean: number; sd: number; q90: number; r: number | null };
  measures: Effect[];
  programs: Effect[];
  rank_e_r: string[];
  rank_e_s: string[];
  best?: Effect & { budget: number };
}

/** Программа мероприятий для сравнения: название (П1, П2…) и коды мероприятий. */
export interface Program {
  name: string;
  codes: string[];
}

/** Программы первой и второй очереди из п. 3.4 диссертации. */
export const DISSERTATION_PROGRAMS: Program[] = [
  { name: "П1", codes: ["M1", "M4"] },
  { name: "П2", codes: ["M1", "M4", "M2"] },
  { name: "П3", codes: ["M1", "M4", "M2", "M5"] },
];

export const sameCodes = (a: string[], b: string[]) =>
  a.length === b.length && [...a].sort().join() === [...b].sort().join();

/** Добавить программу из отмеченных мероприятий (без повторов); имя — следующее «Пn». */
export function addProgram(list: Program[], codes: string[]): Program[] {
  if (codes.length === 0 || list.some((p) => sameCodes(p.codes, codes))) return list;
  const used = new Set(list.map((p) => p.name));
  let n = list.length + 1;
  while (used.has(`П${n}`)) n += 1;
  return [...list, { name: `П${n}`, codes: [...codes].sort() }];
}

/** Название программы из результата (по совпадению состава). */
export function programName(list: Program[], codes: string[]): string {
  return list.find((p) => sameCodes(p.codes, codes))?.name ?? "";
}
