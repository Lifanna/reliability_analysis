// Основа графиков (SVG): шкалы, «круглые» деления, оси с сеткой, десятичная запятая. Палитра — постоянный порядок
// категориальных цветов; последовательная шкала — одна гамма синего.
import type { ReactNode } from "react";
import { fmtg } from "../format";

export const SERIES = ["#257de0", "#f47230", "#00b894"]; // синий, оранжевый, бирюзовый — именно в этом порядке
export const [S1, S2, S3] = ["#257de0", "#f47230", "#00b894"];
export const BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
export const INK = "#191919";
export const INK2 = "#666666";
export const GRID = "#e5e7eb";

export interface Scale {
  (v: number): number;
  d0: number;
  d1: number;
}

export function linear(d0: number, d1: number, r0: number, r1: number): Scale {
  const k = d1 === d0 ? 0 : (r1 - r0) / (d1 - d0);
  const f = ((v: number) => r0 + (v - d0) * k) as Scale;
  f.d0 = d0;
  f.d1 = d1;
  return f;
}

/** «Круглые» деления шкалы (1, 2, 2,5, 5 × 10ⁿ). */
export function ticks(lo: number, hi: number, n = 5): number[] {
  if (hi <= lo) return [lo];
  const raw = (hi - lo) / n;
  const p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

export function niceMax(v: number): number {
  const t = ticks(0, v * 1.05);
  return Math.max(t[t.length - 1] ?? v, v);
}

/** Цвет последовательной шкалы для доли 0…1. */
export function seq(v: number): string {
  const i = Math.max(0, Math.min(BLUES.length - 1, Math.round(v * (BLUES.length - 1))));
  return BLUES[i] ?? "#cce3fd";
}

export interface Box {
  left: number;
  right: number;
  top: number;
  bottom: number;
  width: number;
  height: number;
}

export function box(width: number, height: number, m: Partial<Omit<Box, "width" | "height">> = {}): Box {
  return {
    left: m.left ?? 56,
    right: m.right ?? 16,
    top: m.top ?? 14,
    bottom: m.bottom ?? 42,
    width,
    height,
  };
}

/** Оси: сетка, подписи делений (десятичная запятая), названия осей. */
export function Axes({
  b,
  x,
  y,
  xTicks,
  yTicks,
  xLabel,
  yLabel,
  xFormat = (v) => fmtg(v, 4),
  yFormat = (v) => fmtg(v, 4),
  xGrid = true,
}: {
  b: Box;
  x: Scale;
  y: Scale;
  xTicks: number[];
  yTicks: number[];
  xLabel?: string;
  yLabel?: string;
  xFormat?: (v: number) => string;
  yFormat?: (v: number) => string;
  xGrid?: boolean;
}) {
  const yb = b.height - b.bottom;
  return (
    <g fontSize={11} fill={INK2}>
      {yTicks.map((t) => (
        <g key={`y${t}`}>
          <line x1={b.left} x2={b.width - b.right} y1={y(t)} y2={y(t)} stroke={GRID} />
          <text x={b.left - 6} y={y(t) + 4} textAnchor="end">
            {yFormat(t)}
          </text>
        </g>
      ))}
      {xTicks.map((t) => (
        <g key={`x${t}`}>
          {xGrid && <line x1={x(t)} x2={x(t)} y1={b.top} y2={yb} stroke={GRID} />}
          <text x={x(t)} y={yb + 15} textAnchor="middle">
            {xFormat(t)}
          </text>
        </g>
      ))}
      <line x1={b.left} x2={b.width - b.right} y1={yb} y2={yb} stroke="#9ca3af" />
      <line x1={b.left} x2={b.left} y1={b.top} y2={yb} stroke="#9ca3af" />
      {xLabel && (
        <text x={(b.left + b.width - b.right) / 2} y={b.height - 6} textAnchor="middle" fill={INK}>
          {xLabel}
        </text>
      )}
      {yLabel && (
        <text transform={`translate(14 ${(b.top + yb) / 2}) rotate(-90)`} textAnchor="middle" fill={INK}>
          {yLabel}
        </text>
      )}
    </g>
  );
}

export function LegendRow({ items }: { items: { label: string; color: string; dash?: boolean }[] }) {
  return (
    <div className="mt-1 flex flex-wrap gap-4 text-xs text-gray-700">
      {items.map((it) => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          <svg width="22" height="10">
            <line
              x1="1"
              y1="5"
              x2="21"
              y2="5"
              stroke={it.color}
              strokeWidth="3"
              strokeDasharray={it.dash ? "5 3" : undefined}
              strokeLinecap="round"
            />
          </svg>
          {it.label}
        </span>
      ))}
    </div>
  );
}

export function ChartSvg({ b, label, children }: { b: Box; label: string; children: ReactNode }) {
  return (
    <svg
      viewBox={`0 0 ${b.width} ${b.height}`}
      className="block w-full"
      style={{ maxWidth: b.width * 1.2 }}
      role="img"
      aria-label={label}
    >
      {children}
    </svg>
  );
}
