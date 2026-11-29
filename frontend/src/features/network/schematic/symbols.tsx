// Условные графические обозначения (близко к ГОСТ 2.755-87, ГОСТ 2.723-68) — простые SVG-компоненты.
// Положение аппарата видно на схеме: включён — сплошной символ, отключён — разрыв / незалитый символ.

export type Look = "on" | "off" | "repair" | "fault" | "zone" | "restored" | "reserve";

export const COLORS: Record<Look, string> = {
  on: "#1f2937", // под напряжением
  off: "#9ca3af", // отключено
  repair: "#b45309", // в ремонте
  fault: "#dc2626", // повреждено
  zone: "#ea580c", // в зоне отключения
  restored: "#0f766e", // восстановлено
  reserve: "#2563eb", // питание от резерва
};

interface At {
  x: number;
  y: number;
  angle: number;
  color: string;
  closed: boolean;
}

/** Выключатель Q: квадрат на проводнике (залит — включён). */
export function BreakerSym({ x, y, angle, color, closed, letter }: At & { letter?: string }) {
  return (
    <g transform={`translate(${x},${y}) rotate(${angle})`}>
      <rect
        x={-6}
        y={-6}
        width={12}
        height={12}
        fill={closed ? color : "#fff"}
        stroke={color}
        strokeWidth={1.6}
      />
      {letter && (
        <text
          x={0}
          y={3.5}
          textAnchor="middle"
          fontSize={9}
          fill={closed ? "#fff" : color}
          transform={`rotate(${-angle})`}
        >
          {letter}
        </text>
      )}
    </g>
  );
}

/** Разъединитель QS: наклонный нож; включён — нож почти по проводнику, отключён — отведён. */
export function DisconnectorSym({ x, y, angle, color, closed }: At) {
  const a = closed ? -18 : -42;
  const r = (a * Math.PI) / 180;
  return (
    <g transform={`translate(${x},${y}) rotate(${angle})`}>
      <rect x={-9} y={-4} width={18} height={8} fill="#fff" stroke="none" />
      <line
        x1={-9}
        y1={0}
        x2={-9 + 18 * Math.cos(r)}
        y2={18 * Math.sin(r)}
        stroke={color}
        strokeWidth={1.8}
      />
      <line x1={9} y1={-4} x2={9} y2={4} stroke={color} strokeWidth={1.8} />
    </g>
  );
}

/** Предохранитель: прямоугольник с проводником внутри. */
export function FuseSym({ x, y, angle, color, closed }: At) {
  return (
    <g transform={`translate(${x},${y}) rotate(${angle})`}>
      <rect x={-8} y={-4} width={16} height={8} fill="#fff" stroke={color} strokeWidth={1.4} />
      {closed && <line x1={-8} y1={0} x2={8} y2={0} stroke={color} strokeWidth={1.4} />}
    </g>
  );
}

/** Нормально разомкнутая перемычка T: незалитый квадрат с разрывом. */
export function TieSym({ x, y, angle, color, closed }: At) {
  return (
    <g transform={`translate(${x},${y}) rotate(${angle})`}>
      <rect
        x={-6}
        y={-6}
        width={12}
        height={12}
        fill={closed ? color : "#fff"}
        stroke={color}
        strokeWidth={1.6}
        strokeDasharray={closed ? undefined : "3 2"}
      />
    </g>
  );
}

/** Трансформатор: две пересекающиеся окружности по направлению ветви. */
export function TrafoSym({ x, y, angle, color }: { x: number; y: number; angle: number; color: string }) {
  return (
    <g transform={`translate(${x},${y}) rotate(${angle})`}>
      <circle cx={-7} cy={0} r={10} fill="#fff" stroke={color} strokeWidth={1.6} />
      <circle cx={7} cy={0} r={10} fill="none" stroke={color} strokeWidth={1.6} />
    </g>
  );
}

/** КТП 10/0,4 кВ с нагрузкой: трансформатор и стрелка нагрузки. */
export function KtpSym({
  x,
  y,
  angle,
  color,
  fill,
}: {
  x: number;
  y: number;
  angle: number;
  color: string;
  fill?: string;
}) {
  return (
    <g transform={`translate(${x},${y}) rotate(${angle})`}>
      <circle cx={-4} cy={0} r={8} fill={fill ?? "#fff"} stroke={color} strokeWidth={1.5} />
      <circle cx={6} cy={0} r={8} fill="none" stroke={color} strokeWidth={1.5} />
      <line x1={14} y1={0} x2={24} y2={0} stroke={color} strokeWidth={1.5} />
      <path d="M24,-5 L32,0 L24,5 Z" fill={color} />
    </g>
  );
}

/** Источник (энергосистема). */
export function SourceSym({ x, y, color }: { x: number; y: number; color: string }) {
  return (
    <g transform={`translate(${x},${y})`}>
      <circle r={15} fill="#fff" stroke={color} strokeWidth={2} />
      <text y={6} textAnchor="middle" fontSize={18} fill={color}>
        ~
      </text>
    </g>
  );
}

export function SwitchSymbol({ kind, ...p }: At & { kind: string }) {
  switch (kind) {
    case "breaker":
      return <BreakerSym {...p} />;
    case "recloser":
      return <BreakerSym {...p} letter="Р" />;
    case "disconnector":
      return <DisconnectorSym {...p} />;
    case "fuse":
      return <FuseSym {...p} />;
    default:
      return <TieSym {...p} />;
  }
}

export const SWITCH_NAMES: Record<string, string> = {
  breaker: "Выключатель (Q)",
  recloser: "Реклоузер (Q)",
  fuse: "Предохранитель (Q)",
  disconnector: "Разъединитель (QS)",
  tie: "Перемычка, нормально разомкнута (T)",
};

export const ELEMENT_NAMES: Record<string, string> = {
  ext_grid: "Источник",
  bus: "Шины",
  trafo: "Трансформатор",
  line: "ВЛ",
  load_node: "КТП (узел нагрузки)",
  junction: "Точка отпайки",
};
