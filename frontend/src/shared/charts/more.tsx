// Графики для уточнения параметров и мероприятий: гистограмма с кривой (априорное и апостериорное
// распределения) и точечная диаграмма «снижение SAIDI — снижение риска» с подписями.
import { fmt, fmtg } from "../format";
import { Axes, box, ChartSvg, INK, INK2, LegendRow, linear, niceMax, S1, S2, ticks } from "./core";

/** Плотность: апостериорная — столбцы, априорная — штриховая кривая; отметки литературного и уточнённого значения. */
export function HistCurve({
  x,
  hist,
  curve,
  width,
  marks,
  title,
  label,
}: {
  x: number[];
  hist: number[];
  curve: number[];
  width: number;
  marks: { x: number; label: string; color: string }[];
  title: string;
  label: string;
}) {
  const b = box(420, 230, { left: 48, bottom: 40, top: 22, right: 10 });
  const x1 = (x[x.length - 1] ?? 1) + width / 2;
  const ymax = niceMax(Math.max(...hist, ...curve));
  const xs = linear(0, x1, b.left, b.width - b.right);
  const ys = linear(0, ymax, b.height - b.bottom, b.top);
  const bw = Math.max(1, xs(width) - xs(0) - 1);
  const path = curve
    .map((v, i) => `${i ? "L" : "M"}${xs(x[i] ?? 0).toFixed(1)},${ys(v).toFixed(1)}`)
    .join("");
  return (
    <ChartSvg b={b} label={label}>
      <text x={b.left} y={14} fontSize={12} fontWeight={600} fill={INK}>
        {title}
      </text>
      <Axes
        b={b}
        x={xs}
        y={ys}
        xTicks={ticks(0, x1, 5)}
        yTicks={ticks(0, ymax, 4)}
        xLabel="Интенсивность отказов группы, 1/год"
      />
      {hist.map((h, i) => (
        <rect
          key={i}
          x={xs((x[i] ?? 0) - width / 2) + 0.5}
          y={ys(h)}
          width={bw}
          height={Math.max(0, b.height - b.bottom - ys(h))}
          fill={S1}
          opacity={0.6}
        >
          <title>{`λ ≈ ${fmtg(x[i] ?? 0, 3)}: плотность ${fmt(h, 2)}`}</title>
        </rect>
      ))}
      <path d={path} fill="none" stroke={INK2} strokeWidth={2} strokeDasharray="6 4" />
      {marks.map((m, i) => (
        <g key={m.label}>
          <line
            x1={xs(m.x)}
            x2={xs(m.x)}
            y1={b.top}
            y2={b.height - b.bottom}
            stroke={m.color}
            strokeWidth={2}
          />
          <text
            x={xs(m.x) + 4}
            y={b.top + 12 + i * 14}
            fontSize={10.5}
            fill={INK}
            stroke="#fff"
            strokeWidth={3}
            paintOrder="stroke"
          >
            {m.label}
          </text>
        </g>
      ))}
    </ChartSvg>
  );
}

export function HistLegend() {
  return (
    <LegendRow
      items={[
        { label: "апостериорное распределение (по наблюдениям)", color: S1 },
        { label: "априорное (литература)", color: INK2, dash: true },
        { label: "литературная λ", color: INK2 },
        { label: "уточнённая λ", color: S2 },
      ]}
    />
  );
}

/** Точечная диаграмма с подписями точек и линией среднего отношения (как рис. 3.7). */
export function Scatter({
  points,
  xLabel,
  yLabel,
  label,
}: {
  points: { code: string; x: number; y: number; title: string }[];
  xLabel: string;
  yLabel: string;
  label: string;
}) {
  const b = box(560, 320, { left: 64, bottom: 44 });
  const xmax = niceMax(Math.max(...points.map((p) => p.x), 1e-6) * 1.12);
  const ymax = niceMax(Math.max(...points.map((p) => p.y), 1e-6) * 1.12);
  const x = linear(0, xmax, b.left, b.width - b.right);
  const y = linear(0, ymax, b.height - b.bottom, b.top);
  const sx = points.reduce((a, p) => a + p.x, 0);
  const k = sx > 0 ? points.reduce((a, p) => a + p.y, 0) / sx : 0;
  const xEnd = Math.min(xmax, k > 0 ? ymax / k : xmax);
  const labels = placeLabels(points.map((p) => ({ x: x(p.x), y: y(p.y), text: p.code })));
  return (
    <div>
      <ChartSvg b={b} label={label}>
        <Axes
          b={b}
          x={x}
          y={y}
          xTicks={ticks(0, xmax, 5)}
          yTicks={ticks(0, ymax, 5)}
          xLabel={xLabel}
          yLabel={yLabel}
        />
        <line x1={x(0)} y1={y(0)} x2={x(xEnd)} y2={y(k * xEnd)} stroke={INK2} strokeDasharray="3 4" />
        {points.map((p, i) => {
          const above = p.x > 0 && p.y / p.x > k;
          const at = labels[i] ?? { x: x(p.x) + 9, y: y(p.y) - 6 };
          return (
            <g key={p.code} data-point={p.code}>
              <circle cx={x(p.x)} cy={y(p.y)} r={6} fill={above ? S2 : S1} stroke="#fff" strokeWidth={2}>
                <title>{p.title}</title>
              </circle>
              <text
                x={at.x}
                y={at.y}
                fontSize={12}
                fontWeight={600}
                fill={INK}
                stroke="#fff"
                strokeWidth={3}
                paintOrder="stroke"
              >
                {p.code}
              </text>
            </g>
          );
        })}
      </ChartSvg>
      <LegendRow
        items={[
          { label: "риск снижается сильнее среднего (κ выше среднего)", color: S2 },
          { label: "остальные мероприятия", color: S1 },
          { label: "среднее отношение ΔR / ΔSAIDI", color: INK2, dash: true },
        ]}
      />
    </div>
  );
}

/** Положения подписей точек: первое из 8 мест вокруг точки, не задевающее уже размещённые подписи и точки. */
export function placeLabels(pts: { x: number; y: number; text: string }[]): { x: number; y: number }[] {
  const W = (t: string) => t.length * 7.5;
  const H = 12;
  const placed: { x0: number; y0: number; x1: number; y1: number }[] = [];
  const hit = (r: { x0: number; y0: number; x1: number; y1: number }) =>
    placed.some((q) => r.x0 < q.x1 && q.x0 < r.x1 && r.y0 < q.y1 && q.y0 < r.y1) ||
    pts.some((p) => p.x > r.x0 - 6 && p.x < r.x1 + 6 && p.y > r.y0 - 6 && p.y < r.y1 + 6);
  return pts.map((p) => {
    const w = W(p.text);
    const cands = [
      [9, -6],
      [9, 14],
      [-w - 9, -6],
      [-w - 9, 14],
      [-w / 2, -12],
      [-w / 2, 22],
      [14, 4],
      [-w - 14, 4],
    ] as const;
    const box = (dx: number, dy: number) => ({
      x0: p.x + dx,
      y0: p.y + dy - H,
      x1: p.x + dx + w,
      y1: p.y + dy,
    });
    const [dx, dy] = cands.find(([cx, cy]) => !hit(box(cx, cy))) ?? cands[0];
    placed.push(box(dx, dy));
    return { x: p.x + dx, y: p.y + dy };
  });
}
