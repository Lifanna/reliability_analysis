// Отображение шага имитации на схеме: состояния элементов и аппаратов, положение аппаратов, мигание
// переключаемых аппаратов, заливка КТП, надписи режима (напряжение, загрузка).
import type { SimNode, SimStep } from "../../api/types";
import type { Note, Ref, SchematicProps } from "../network/schematic/SchematicView";
import type { Look } from "../network/schematic/symbols";
import { fmt } from "../../shared/format";

export const NODE_FILL: Record<string, string> = {
  supplied: "#ffffff",
  off: "#fca5a5",
  restored: "#99f6e4",
  reserve: "#bfdbfe",
  momentary: "#e9d5ff",
};

export const NODE_STATE_LABEL: Record<string, string> = {
  supplied: "питание есть",
  off: "без питания",
  restored: "восстановлено (C1)",
  reserve: "от резерва (C2)",
  momentary: "АВР, кратковременный перерыв",
};

/** Цвета категорий C0–C3 (итог имитации). */
export const CATEGORY_STYLE: Record<string, string> = {
  C0: "bg-gray-100 text-gray-700",
  C1: "bg-teal-100 text-teal-800",
  C2: "bg-blue-100 text-blue-800",
  "C2 (АВР)": "bg-purple-100 text-purple-800",
  C3: "bg-red-100 text-red-800",
};

export interface Limits {
  uMin: number;
  uMax: number;
}

export function stepView(
  step: SimStep,
  limits: Limits,
  showRegime: "accepted" | "full" = "accepted",
): Pick<SchematicProps, "look" | "closed" | "pulse" | "nodeFill" | "nodeNote" | "branchNote"> {
  const changed = new Set(step.changed);
  const regime = showRegime === "full" && step.regime_full ? step.regime_full : step.regime;
  return {
    look: (r: Ref) => (r.type === "element" ? step.elements[r.id] : step.switches[r.id]) as Look | undefined,
    closed: (id: number) => step.closed[id],
    pulse: (r: Ref) => r.type === "switch" && changed.has(r.id),
    nodeFill: (node: number) => {
      const st = step.nodes[node];
      return st ? NODE_FILL[st] : undefined;
    },
    nodeNote: (v: number): Note | undefined => {
      const u = regime?.voltages[v];
      if (u === undefined) return undefined;
      const bad = u < limits.uMin || u > limits.uMax;
      return { text: `${fmt(u, 3)} о.е.`, color: bad ? "#dc2626" : "#1d4ed8" };
    },
    branchNote: (e: number): Note | undefined => {
      const ld = regime?.loadings[e];
      if (ld === undefined) return undefined;
      return { text: `I = ${fmt(ld * 100, 0)} % Iдоп`, color: ld > 1 ? "#dc2626" : "#1d4ed8" };
    },
  };
}

/** Отрезки шкалы времени перерыва узла: перерыв, питание от резерва, нормальное питание после ремонта. */
export interface Segment {
  from: number;
  to: number;
  kind: "interrupt" | "reserve" | "normal" | "momentary";
}

export function timeline(n: SimNode, repairH: number): Segment[] {
  const t = n.expected_h;
  switch (n.category) {
    case "C0":
      return [];
    case "C1":
      return [
        { from: 0, to: t, kind: "interrupt" },
        { from: t, to: repairH, kind: "normal" },
      ];
    case "C2":
      return n.transferred
        ? [
            { from: 0, to: t, kind: "interrupt" },
            { from: t, to: repairH, kind: "reserve" },
          ]
        : [{ from: 0, to: t, kind: "interrupt" }];
    case "C2 (АВР)":
      return n.transferred
        ? [
            { from: 0, to: 0, kind: "momentary" },
            { from: 0, to: repairH, kind: "reserve" },
          ]
        : [{ from: 0, to: t, kind: "interrupt" }];
    default:
      return [{ from: 0, to: t, kind: "interrupt" }];
  }
}
