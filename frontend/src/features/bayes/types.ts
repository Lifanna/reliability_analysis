// Результат байесовского уточнения (поле result запуска вида «bayes», application/calculations.py).
import type { Curve, Stats } from "../reliability/types";

export interface GroupPosterior {
  group: string;
  label: string;
  lam_lit: number;
  theta_mean: number;
  theta_q05: number;
  theta_q95: number;
  lam_post: number;
  posterior_hist: { x: number[]; density: number[]; width: number };
  prior_pdf: number[];
}

export interface BayesResult {
  observation: { years: number; total: number; by_group: Record<string, number> };
  a_prior: number;
  groups: GroupPosterior[];
  ess: number;
  norm_h: number;
  lam_total: { mean: number; q05: number; q95: number };
  theta: Record<string, number>;
  k4_literature: Stats;
  k4_plugin: Stats;
  k4_predictive: Stats;
  r_draws: { q05: number; median: number; q95: number };
  exceedance_literature: Curve;
  exceedance_predictive: Curve;
}

/** Ввод наблюдений: пустое поле группы — число отказов этой группы неизвестно. */
export interface ObsForm {
  name: string;
  years: number | null;
  total: number | null;
  byGroup: Record<string, number | null>;
}

/** Проверка ввода; null — всё верно. */
export function obsError(f: ObsForm): string | null {
  if (f.years === null || f.years <= 0) return "Укажите число лет наблюдения (больше нуля)";
  if (f.total === null || f.total < 0 || !Number.isInteger(f.total))
    return "Укажите общее число отказов (целое, не меньше нуля)";
  const known = Object.values(f.byGroup).filter((v): v is number => v !== null);
  if (known.some((v) => v < 0 || !Number.isInteger(v))) return "Число отказов группы — целое, не меньше нуля";
  const sum = known.reduce((a, b) => a + b, 0);
  if (sum > f.total) return `Отказов по группам (${sum}) больше, чем всего (${f.total})`;
  return null;
}

export function byGroupOf(f: ObsForm): Record<string, number> {
  return Object.fromEntries(Object.entries(f.byGroup).filter((e): e is [string, number] => e[1] !== null));
}
