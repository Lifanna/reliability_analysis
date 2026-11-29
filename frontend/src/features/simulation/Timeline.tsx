// Шкала времени перерыва по узлам: перерыв (переключения или ремонт), питание от резерва, восстановление.
import type { SimNode } from "../../api/types";
import { fmt } from "../../shared/format";
import { timeline } from "./stepView";

const COLOR = { interrupt: "#ef4444", reserve: "#3b82f6", normal: "#d1d5db", momentary: "#a855f7" };

export function Timeline({
  nodes,
  repairH,
  switchH,
}: {
  nodes: SimNode[];
  repairH: number;
  switchH: number;
}) {
  const rows = nodes.filter((n) => n.category !== "C0");
  if (rows.length === 0) return <p className="text-gray-500">Отказ не прерывает питание потребителей.</p>;
  const tMax = Math.max(repairH, switchH, ...rows.map((n) => n.expected_h)) * 1.08 || 1;
  const W = 420;
  const L = 120;
  const H = 26;
  const x = (t: number) => L + (t / tMax) * (W - L - 10);
  const ticks = Array.from({ length: 6 }, (_, i) => (tMax / 5) * i);
  return (
    <svg
      viewBox={`0 0 ${W} ${rows.length * H + 34}`}
      className="w-full"
      role="img"
      aria-label="Шкала времени перерыва"
    >
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(t)} y1={4} x2={x(t)} y2={rows.length * H + 8} stroke="#e5e7eb" />
          <text x={x(t)} y={rows.length * H + 22} fontSize={10} textAnchor="middle" fill="#6b7280">
            {fmt(t, t < 10 ? 1 : 0)}
          </text>
        </g>
      ))}
      <text x={W - 4} y={rows.length * H + 32} fontSize={10} textAnchor="end" fill="#6b7280">
        время после отказа, ч
      </text>
      <line
        x1={x(repairH)}
        y1={2}
        x2={x(repairH)}
        y2={rows.length * H + 8}
        stroke="#b45309"
        strokeDasharray="4 3"
      />
      {rows.map((n, i) => (
        <g key={n.node} data-testid={`tl-${n.node}`}>
          <text x={4} y={i * H + 20} fontSize={11} fill="#111827">
            {n.name}
          </text>
          {timeline(n, repairH).map((s, j) =>
            s.kind === "momentary" ? (
              <rect key={j} x={x(0) - 1} y={i * H + 8} width={4} height={14} fill={COLOR.momentary} />
            ) : (
              <rect
                key={j}
                x={x(s.from)}
                y={i * H + 10}
                width={Math.max(1.5, x(s.to) - x(s.from))}
                height={10}
                fill={COLOR[s.kind]}
                data-kind={s.kind}
              />
            ),
          )}
          {n.expected_h > 0 && (
            <text x={x(n.expected_h) + 4} y={i * H + 19} fontSize={10} fill="#991b1b">
              {fmt(n.expected_h, 2)} ч
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}

export function TimelineLegend() {
  const items: [string, string][] = [
    [COLOR.interrupt, "перерыв питания"],
    [COLOR.reserve, "питание от резерва"],
    [COLOR.normal, "нормальное питание"],
    [COLOR.momentary, "АВР (секунды)"],
  ];
  return (
    <div className="mt-1 flex flex-wrap gap-3 text-xs text-gray-600">
      {items.map(([c, t]) => (
        <span key={t} className="inline-flex items-center gap-1">
          <span className="inline-block h-2.5 w-4" style={{ background: c }} /> {t}
        </span>
      ))}
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-0 w-4 border-t-2 border-dashed border-amber-700" /> окончание ремонта
      </span>
    </div>
  );
}
