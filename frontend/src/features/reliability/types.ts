// Результаты расчётов (поле result запуска расчёта) — структура задаётся сервером (application/serialize.py).

export type Variant = "U0" | "U" | "U1";

export interface NodeRow {
  node: number;
  name: string;
  lam: number;
  u_h: number;
  r_h: number;
  maifi: number;
  ens_mwh: number | null;
  ens_classic_mwh: number;
}

export interface SystemRow {
  saifi: number;
  saidi: number;
  caidi: number;
  asai: number;
  maifi: number;
  ens_mwh: number | null;
  ens_classic_mwh: number;
}

export interface FailureRow {
  failure: string;
  failure_name: string;
  node: number;
  category: string;
  pi: number;
  r_h: number;
  lam: number;
}

export interface TransferMap {
  failure: string;
  failure_name: string;
  node: number;
  pi: number;
  map: number[][];
}

export interface IndicesResult {
  nodes: Record<Variant, NodeRow[]>;
  system: Record<Variant, SystemRow>;
  kr_node: Record<string, number | null>;
  kr_system: number | null;
  kr_ens_node: Record<string, number | null>;
  kr_ens_system: number | null;
  rows: FailureRow[];
  transfer_maps: TransferMap[];
  months: string[];
}

export interface Stats {
  mean: number;
  sd: number;
  q90: number;
  r: number | null;
}

export interface Curve {
  x: number[];
  p: number[];
}

export interface K4Result {
  base: {
    saidi: Stats;
    saifi: Stats;
    lam_years: { mean: number; min: number; max: number };
    saidi_exceedance: Curve;
  };
  no_weather?: { saidi: Stats; saifi: Stats; saidi_exceedance: Curve };
  forecast: (Stats & { year: number })[];
  delta_r?: { failure: string; name: string; delta_r: number }[];
  norm_h: number;
  base_year: number;
}

export interface SensitivityResult {
  base_r: number;
  rows: { name: string; r_low: number; r_high: number }[];
}

export type CalcKind = "indices" | "k4" | "sensitivity";

export const THETA_GROUPS: { key: string; label: string; ch3: number }[] = [
  { key: "lines", label: "ВЛ", ch3: 0.247 },
  { key: "breakers", label: "Выключатели", ch3: 0.9 },
  { key: "trafos", label: "Трансформаторы", ch3: 0.873 },
  { key: "other", label: "Прочие (шины, источник, КТП)", ch3: 0.919 },
];
