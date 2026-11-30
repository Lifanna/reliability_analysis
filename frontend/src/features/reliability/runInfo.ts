// Подписи к результатам расчёта: номер и дата, набор параметров и множители θ, с которыми он выполнен
// (при открытии раздела показывается последний готовый расчёт — его входные данные могут отличаться от текущего выбора).
import type { ParamSet, Run } from "../../api/types";
import { fmt } from "../../shared/format";
import { THETA_GROUPS } from "./types";

export function thetaText(theta: Record<string, number> | undefined): string {
  const t = THETA_GROUPS.filter((g) => theta?.[g.key] !== undefined);
  if (t.length === 0) return "θ = 1 (литературные интенсивности отказов)";
  return "θ: " + t.map((g) => `${g.label} ${fmt(theta?.[g.key] ?? 1, 3)}`).join("; ");
}

export function runCaption(run: Run, paramSets: ParamSet[], withTheta = true): string {
  const inputs = (run.inputs ?? {}) as { param_set_id?: number; theta?: Record<string, number> };
  const ps = paramSets.find((p) => p.id === inputs.param_set_id);
  const parts = [
    `Расчёт № ${run.id}${run.created_at ? ` от ${new Date(run.created_at).toLocaleString("ru-RU")}` : ""}`,
  ];
  if (ps) parts.push(`набор параметров «${ps.name}»`);
  if (withTheta) parts.push(thetaText(inputs.theta));
  return parts.join("; ");
}
