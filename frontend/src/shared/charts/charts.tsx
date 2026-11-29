// Графики раздела «Расчёт надёжности»: линии (с перекрестием и подсказкой), сгруппированные и горизонтальные
// столбцы, тепловая карта, «торнадо». Подписи — с десятичной запятой; цвет рядов — в постоянном порядке.
import { useState } from "react";
import { fmt, fmtg } from "../format";
import {
  Axes,
  box,
  ChartSvg,
  GRID,
  INK,
  INK2,
  LegendRow,
  linear,
  niceMax,
  S1,
  S2,
  SERIES,
  seq,
  ticks,
} from "./core";

export interface LineSeries {
  name: string;
  x: number[];
  y: number[];
  dash?: boolean;
  markers?: boolean;
}

export interface Marker {
  x: number;
  label: string;
}

/** Линейный график с вертикальными отметками и перекрестием при наведении. */
export function LineChart({
  series,
  markers = [],
  xLabel,
  yLabel,
  xMax,
  yMax,
  height = 300,
  yDigits = 3,
  xTicks,
  label,
}: {
  xTicks?: number[];
  series: LineSeries[];
  markers?: Marker[];
  xLabel: string;
  yLabel: string;
  xMax?: number;
  yMax?: number;
  height?: number;
  yDigits?: number;
  label: string;
}) {
  const b = box(640, height, { left: 60, bottom: 44 });
  const xs = series.flatMap((s) => s.x);
  const x0 = Math.min(...xs);
  const x1 = xMax ?? Math.max(...xs);
  const y1 = yMax ?? niceMax(Math.max(...series.flatMap((s) => s.y)));
  const x = linear(x0, x1, b.left, b.width - b.right);
  const y = linear(0, y1, b.height - b.bottom, b.top);
  const [hx, setHx] = useState<number | null>(null);
  const near = (s: LineSeries, v: number) => {
    let best = 0;
    s.x.forEach((xv, i) => {
      if (Math.abs(xv - v) < Math.abs((s.x[best] ?? 0) - v)) best = i;
    });
    return best;
  };
  const path = (s: LineSeries) =>
    s.x
      .map((xv, i) => (xv > x1 ? null : `${i ? "L" : "M"}${x(xv).toFixed(1)},${y(s.y[i] ?? 0).toFixed(1)}`))
      .filter(Boolean)
      .join("");
  return (
    <div className="relative">
      <ChartSvg b={b} label={label}>
        <Axes
          b={b}
          x={x}
          y={y}
          xTicks={xTicks ?? ticks(x0, x1, 8)}
          yTicks={ticks(0, y1, 5)}
          xLabel={xLabel}
          yLabel={yLabel}
        />
        {markers.map((m, mi) => (
          <g key={m.label}>
            <line
              x1={x(m.x)}
              x2={x(m.x)}
              y1={b.top}
              y2={b.height - b.bottom}
              stroke={INK2}
              strokeDasharray="3 3"
            />
            <text x={x(m.x) + 5} y={b.top + 12 + mi * 16} fontSize={11} fill={INK}>
              {m.label}
            </text>
          </g>
        ))}
        {series.map((s, i) => (
          <g key={s.name}>
            <path
              d={path(s)}
              fill="none"
              stroke={SERIES[i % SERIES.length]}
              strokeWidth={2}
              strokeDasharray={s.dash ? "6 4" : undefined}
              strokeLinejoin="round"
            />
            {s.markers &&
              s.x.map((xv, j) => (
                <circle
                  key={xv}
                  cx={x(xv)}
                  cy={y(s.y[j] ?? 0)}
                  r={4.5}
                  fill={SERIES[i]}
                  stroke="#fff"
                  strokeWidth={2}
                />
              ))}
          </g>
        ))}
        {hx !== null && (
          <line x1={x(hx)} x2={x(hx)} y1={b.top} y2={b.height - b.bottom} stroke={INK2} strokeWidth={1} />
        )}
        <rect
          x={b.left}
          y={b.top}
          width={b.width - b.left - b.right}
          height={b.height - b.top - b.bottom}
          fill="transparent"
          onMouseMove={(e) => {
            const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
            const px = r.width ? ((e.clientX - r.left) / r.width) * b.width : b.left;
            setHx(
              Math.max(x0, Math.min(x1, x0 + ((px - b.left) / (b.width - b.left - b.right)) * (x1 - x0))),
            );
          }}
          onMouseLeave={() => setHx(null)}
        />
      </ChartSvg>
      {hx !== null && (
        <div className="pointer-events-none absolute top-2 right-3 rounded border border-gray-300 bg-white/95 px-2 py-1 text-xs shadow">
          <div className="font-semibold">
            {xLabel.split(",")[0]}: {fmtg(series[0] ? (series[0].x[near(series[0], hx)] ?? hx) : hx, 4)}
          </div>
          {series.map((s, i) => (
            <div key={s.name} className="flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-3" style={{ background: SERIES[i] }} />
              {s.name}: {fmt(s.y[near(s, hx)] ?? 0, yDigits)}
            </div>
          ))}
        </div>
      )}
      {series.length > 1 && (
        <LegendRow items={series.map((s, i) => ({ label: s.name, color: SERIES[i] ?? INK, dash: s.dash }))} />
      )}
    </div>
  );
}

/** Сгруппированные столбцы (категории × ряды) с подписями над группами. */
export function GroupedBars({
  categories,
  series,
  notes = [],
  yLabel,
  label,
}: {
  categories: string[];
  series: { name: string; values: number[] }[];
  notes?: (string | null)[];
  yLabel: string;
  label: string;
}) {
  const b = box(640, 300, { left: 56, top: 26, bottom: 40 });
  const ymax = niceMax(Math.max(...series.flatMap((s) => s.values)) * 1.08);
  const y = linear(0, ymax, b.height - b.bottom, b.top);
  const gw = (b.width - b.left - b.right) / categories.length;
  const bw = Math.min(34, (gw * 0.78) / series.length);
  const gap = 2;
  const xg = linear(0, 1, b.left, b.left + gw);
  return (
    <div>
      <ChartSvg b={b} label={label}>
        <Axes b={b} x={xg} y={y} xTicks={[]} yTicks={ticks(0, ymax, 5)} yLabel={yLabel} xGrid={false} />
        {categories.map((c, i) => {
          const cx = b.left + gw * (i + 0.5);
          const w0 = cx - (series.length * (bw + gap)) / 2;
          return (
            <g key={c}>
              {series.map((s, j) => {
                const v = s.values[i] ?? 0;
                const h = b.height - b.bottom - y(v);
                return (
                  <path
                    key={s.name}
                    d={`M${w0 + j * (bw + gap)},${b.height - b.bottom} v${-Math.max(0, h - 4)} q0,-4 4,-4 h${bw - 8} q4,0 4,4 v${Math.max(0, h - 4)} z`}
                    fill={SERIES[j]}
                  >
                    <title>{`${c}: ${s.name} = ${fmt(v, 3)}`}</title>
                  </path>
                );
              })}
              <text x={cx} y={b.height - b.bottom + 16} fontSize={11} textAnchor="middle" fill={INK}>
                {c}
              </text>
              {notes[i] && (
                <text x={cx} y={b.top - 8} fontSize={11} textAnchor="middle" fill={INK}>
                  {notes[i]}
                </text>
              )}
            </g>
          );
        })}
      </ChartSvg>
      <LegendRow items={series.map((s, i) => ({ label: s.name, color: SERIES[i] ?? INK }))} />
    </div>
  );
}

/** Горизонтальные столбцы (рейтинг), подписи значений у концов. */
export function HBars({
  items,
  xLabel,
  digits = 4,
  label,
}: {
  items: { name: string; value: number }[];
  xLabel: string;
  digits?: number;
  label: string;
}) {
  const rowH = 24;
  const b = box(640, items.length * rowH + 54, { left: 200, right: 60, top: 8, bottom: 42 });
  const xmax = niceMax(Math.max(...items.map((i) => i.value), 1e-9));
  const x = linear(0, xmax, b.left, b.width - b.right);
  const y = linear(0, 1, b.top, b.top);
  return (
    <ChartSvg b={b} label={label}>
      <Axes b={b} x={x} y={y} xTicks={ticks(0, xmax, 5)} yTicks={[]} xLabel={xLabel} />
      {items.map((it, i) => {
        const yy = b.top + i * rowH + 4;
        const w = Math.max(1, x(it.value) - b.left);
        return (
          <g key={it.name}>
            <text x={b.left - 6} y={yy + 12} fontSize={11} textAnchor="end" fill={INK}>
              {it.name.length > 32 ? `${it.name.slice(0, 31)}…` : it.name}
            </text>
            <path
              d={`M${b.left},${yy} h${Math.max(0, w - 4)} q4,0 4,4 v${rowH - 14} q0,4 -4,4 h${-Math.max(0, w - 4)} z`}
              fill={SERIES[0]}
            >
              <title>{`${it.name}: ${fmt(it.value, digits)}`}</title>
            </path>
            <text x={b.left + w + 4} y={yy + 12} fontSize={11} fill={INK2}>
              {fmt(it.value, digits)}
            </text>
          </g>
        );
      })}
    </ChartSvg>
  );
}

/** Тепловая карта месяц × час (доля дней с допустимым переводом). */
export function Heatmap({
  rows,
  rowLabels,
  label,
}: {
  rows: number[][];
  rowLabels: string[];
  label: string;
}) {
  const b = box(640, 300, { left: 44, right: 70, top: 8, bottom: 40 });
  const cw = (b.width - b.left - b.right) / 24;
  const ch = (b.height - b.top - b.bottom) / rows.length;
  return (
    <ChartSvg b={b} label={label}>
      {rows.map((r, i) =>
        r.map((v, h) => (
          <rect
            key={`${i}-${h}`}
            x={b.left + h * cw + 1}
            y={b.top + i * ch + 1}
            width={cw - 2}
            height={ch - 2}
            rx={2}
            fill={seq(v)}
            data-cell="1"
          >
            <title>{`${rowLabels[i]}, ${h}:00 — доля дней с допустимым переводом ${fmt(v, 2)}`}</title>
          </rect>
        )),
      )}
      {rowLabels.map((m, i) => (
        <text
          key={m}
          x={b.left - 6}
          y={b.top + i * ch + ch / 2 + 4}
          fontSize={11}
          textAnchor="end"
          fill={INK}
        >
          {m}
        </text>
      ))}
      {Array.from({ length: 12 }, (_, k) => k * 2).map((h) => (
        <text
          key={h}
          x={b.left + h * cw + cw / 2}
          y={b.height - b.bottom + 15}
          fontSize={11}
          textAnchor="middle"
          fill={INK2}
        >
          {h}
        </text>
      ))}
      <text
        x={(b.left + b.width - b.right) / 2}
        y={b.height - 6}
        fontSize={11}
        textAnchor="middle"
        fill={INK}
      >
        Час суток
      </text>
      {[0, 0.5, 1].map((v, k) => (
        <g key={v}>
          <rect x={b.width - b.right + 14} y={b.top + k * 50} width={14} height={14} rx={2} fill={seq(v)} />
          <text x={b.width - b.right + 32} y={b.top + k * 50 + 11} fontSize={11} fill={INK2}>
            {fmt(v, 1)}
          </text>
        </g>
      ))}
      <text x={b.width - b.right + 14} y={b.top + 168} fontSize={10} fill={INK2}>
        δ = 1
      </text>
    </ChartSvg>
  );
}

/** «Торнадо»: R при нижнем и верхнем значении параметра относительно базового. */
export function Tornado({
  rows,
  base,
  label,
}: {
  rows: { name: string; r_low: number; r_high: number }[];
  base: number;
  label: string;
}) {
  const rowH = 28;
  const b = box(640, rows.length * rowH + 60, { left: 210, right: 30, top: 8, bottom: 42 });
  const lo = Math.min(base, ...rows.flatMap((r) => [r.r_low, r.r_high]));
  const hi = Math.max(base, ...rows.flatMap((r) => [r.r_low, r.r_high]));
  const pad = (hi - lo) * 0.08 || 0.01;
  const x = linear(lo - pad, hi + pad, b.left, b.width - b.right);
  const y = linear(0, 1, b.top, b.top);
  return (
    <div>
      <ChartSvg b={b} label={label}>
        <Axes b={b} x={x} y={y} xTicks={ticks(lo - pad, hi + pad, 6)} yTicks={[]} xLabel="R" />
        {rows.map((r, i) => {
          const yy = b.top + i * rowH + 5;
          const seg = (v: number, c: string, t: string) => {
            const x0 = Math.min(x(base), x(v));
            return (
              <rect
                x={x0}
                y={yy}
                width={Math.max(1, Math.abs(x(v) - x(base)))}
                height={rowH - 12}
                rx={3}
                fill={c}
              >
                <title>{t}</title>
              </rect>
            );
          };
          return (
            <g key={r.name}>
              <text x={b.left - 6} y={yy + 12} fontSize={11} textAnchor="end" fill={INK}>
                {r.name}
              </text>
              {seg(r.r_low, S1, `${r.name}: нижнее значение → R = ${fmt(r.r_low, 4)}`)}
              {seg(r.r_high, S2, `${r.name}: верхнее значение → R = ${fmt(r.r_high, 4)}`)}
            </g>
          );
        })}
        <line x1={x(base)} x2={x(base)} y1={b.top} y2={b.height - b.bottom} stroke={INK} strokeWidth={1.5} />
        <line x1={b.left} x2={b.width - b.right} y1={b.top} y2={b.top} stroke={GRID} />
      </ChartSvg>
      <LegendRow
        items={[
          { label: "нижнее значение параметра", color: S1 },
          { label: "верхнее значение параметра", color: S2 },
          { label: `базовое R = ${fmt(base, 4)}`, color: INK },
        ]}
      />
    </div>
  );
}
