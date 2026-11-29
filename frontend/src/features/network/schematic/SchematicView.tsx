// Однолинейная схема (SVG): только отображение и события; данные и состояние — от вызывающего компонента.
import { useMemo, useRef, useState, type PointerEvent as RPointerEvent } from "react";
import type { Network } from "../../../api/types";
import { fmtg } from "../../../shared/format";
import { Button } from "../../../shared/ui";
import { buildDrawing, type Positions, type Pt } from "./geometry";
import { COLORS, KtpSym, type Look, SourceSym, SwitchSymbol, TrafoSym } from "./symbols";

export interface Ref {
  type: "element" | "switch";
  id: number;
}

export interface Note {
  text: string;
  color?: string;
}

export interface SchematicProps {
  network: Network;
  positions: Positions;
  selected?: Ref | null;
  /** Состояние элемента или аппарата (имитация отказа); по умолчанию — нормальная схема. */
  look?: (ref: Ref) => Look | undefined;
  /** Положение аппарата (включён/отключён) — если отличается от нормального. */
  closed?: (switchId: number) => boolean | undefined;
  /** Подсветить (мигание) — аппараты, переключаемые на текущем шаге. */
  pulse?: (ref: Ref) => boolean;
  /** Заливка символа КТП (категории узлов C0–C3). */
  nodeFill?: (node: number) => string | undefined;
  /** Надписи у вершин (напряжение и т. п.). */
  nodeNote?: (vertex: number) => Note | undefined;
  /** Надписи у ветвей (загрузка и т. п.). */
  branchNote?: (element: number) => Note | undefined;
  editable?: boolean;
  onSelect?: (ref: Ref | null) => void;
  onHover?: (ref: Ref | null, clientX: number, clientY: number) => void;
  onMove?: (vertex: number, p: Pt) => void;
  onMoveEnd?: () => void;
  height?: number;
}

type Drag = { kind: "pan"; sx: number; sy: number; vb: ViewBox } | { kind: "vertex"; id: number } | null;
interface ViewBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export function SchematicView(props: SchematicProps) {
  const { network, positions, selected, look, closed, pulse, nodeFill, nodeNote, branchNote, editable } =
    props;
  const { onSelect, onHover } = props;
  const drawing = useMemo(() => buildDrawing(network, positions), [network, positions]);
  const svgRef = useRef<SVGSVGElement>(null);
  const fit = (): ViewBox => {
    const b = drawing.bbox;
    return { x: b.x0, y: b.y0, w: b.x1 - b.x0, h: b.y1 - b.y0 };
  };
  const [vb, setVb] = useState<ViewBox>(fit);
  const [drag, setDrag] = useState<Drag>(null);
  const [fitKey, setFitKey] = useState(network.version.id);
  if (fitKey !== network.version.id) {
    // другая версия сети — вписать схему заново
    setFitKey(network.version.id);
    setVb(fit());
  }

  const toSvg = (cx: number, cy: number): Pt => {
    const svg = svgRef.current;
    const m = svg?.getScreenCTM();
    if (!svg || !m) return { x: cx, y: cy };
    const p = new DOMPoint(cx, cy).matrixTransform(m.inverse());
    return { x: p.x, y: p.y };
  };

  const sel = (r: Ref) => selected?.type === r.type && selected.id === r.id;
  const lookOf = (r: Ref, normal: Look): Look => look?.(r) ?? normal;
  const color = (l: Look) => COLORS[l];
  const width = (r: Ref, l: Look) => (sel(r) ? 4 : l === "fault" || l === "reserve" ? 3 : 2);

  const onWheel = (e: React.WheelEvent) => {
    const k = e.deltaY > 0 ? 1.15 : 1 / 1.15;
    const p = toSvg(e.clientX, e.clientY);
    setVb((v) => ({ x: p.x - (p.x - v.x) * k, y: p.y - (p.y - v.y) * k, w: v.w * k, h: v.h * k }));
  };
  const onBgDown = (e: RPointerEvent) => {
    if (e.target === svgRef.current || (e.target as Element).getAttribute("data-bg")) {
      setDrag({ kind: "pan", sx: e.clientX, sy: e.clientY, vb });
      onSelect?.(null);
    }
  };
  const onPointerMove = (e: RPointerEvent) => {
    if (!drag) return;
    if (drag.kind === "pan") {
      const svg = svgRef.current;
      const scale = svg ? drag.vb.w / (svg.clientWidth || 1) : 1;
      setVb({
        ...drag.vb,
        x: drag.vb.x - (e.clientX - drag.sx) * scale,
        y: drag.vb.y - (e.clientY - drag.sy) * scale,
      });
    } else {
      const p = toSvg(e.clientX, e.clientY);
      props.onMove?.(drag.id, { x: Math.round(p.x / 5) * 5, y: Math.round(p.y / 5) * 5 });
    }
  };
  const onPointerUp = () => {
    if (drag?.kind === "vertex") props.onMoveEnd?.();
    setDrag(null);
  };
  const grab = (vertex: number) => (e: RPointerEvent) => {
    e.stopPropagation();
    if (editable) setDrag({ kind: "vertex", id: vertex });
  };
  const hover = (r: Ref | null) => (e: React.MouseEvent) => onHover?.(r, e.clientX, e.clientY);
  const click = (r: Ref) => (e: React.MouseEvent) => {
    e.stopPropagation();
    onSelect?.(r);
  };
  const handlers = (r: Ref) => ({
    onMouseEnter: hover(r),
    onMouseMove: hover(r),
    onMouseLeave: hover(null),
    onClick: click(r),
    className: "cursor-pointer",
  });
  const halo = (at: Pt, r: Ref) =>
    pulse?.(r) ? (
      <circle
        cx={at.x}
        cy={at.y}
        r={15}
        fill="none"
        stroke="#f59e0b"
        strokeWidth={3}
        className="animate-pulse"
        data-pulse="1"
      />
    ) : null;

  return (
    <div className="relative overflow-hidden rounded border border-gray-300">
      <div className="absolute top-1.5 right-1.5 z-10 flex gap-1">
        <Button className="px-2! py-0.5!" onClick={() => setVb(fit())} title="Показать всю схему">
          Вписать
        </Button>
        <Button
          className="px-2! py-0.5!"
          title="Крупнее"
          onClick={() =>
            setVb((v) => ({ x: v.x + v.w * 0.1, y: v.y + v.h * 0.1, w: v.w * 0.8, h: v.h * 0.8 }))
          }
        >
          +
        </Button>
        <Button
          className="px-2! py-0.5!"
          title="Мельче"
          onClick={() =>
            setVb((v) => ({ x: v.x - v.w * 0.125, y: v.y - v.h * 0.125, w: v.w * 1.25, h: v.h * 1.25 }))
          }
        >
          −
        </Button>
      </div>
      <svg
        ref={svgRef}
        role="img"
        aria-label="Однолинейная схема сети"
        className="block w-full touch-none select-none"
        viewBox={`${vb.x} ${vb.y} ${vb.w} ${vb.h}`}
        style={{ height: props.height ?? 560 }}
        onWheel={onWheel}
        onPointerDown={onBgDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={onPointerUp}
      >
        <rect
          data-bg="1"
          x={vb.x - vb.w * 5}
          y={vb.y - vb.h * 5}
          width={vb.w * 11}
          height={vb.h * 11}
          className="fill-paper"
        />

        {drawing.extLinks.map((l) => {
          const r: Ref = { type: "element", id: l.element.id };
          return (
            <line
              key={`x${l.element.id}`}
              x1={l.a.x}
              y1={l.a.y}
              x2={l.b.x}
              y2={l.b.y}
              stroke={color(lookOf(r, "on"))}
              strokeWidth={2}
            />
          );
        })}

        {drawing.branches.map((b) => {
          const r: Ref = { type: "element", id: b.element.id };
          const l = lookOf(r, b.normallyOpen ? "off" : "on");
          const dashed = b.normallyOpen && l === "off";
          const mid = { x: (b.a.x + b.b.x) / 2, y: (b.a.y + b.b.y) / 2 };
          const ang = (Math.atan2(b.b.y - b.a.y, b.b.x - b.a.x) * 180) / Math.PI;
          const label =
            b.element.kind === "line"
              ? `[${b.element.id}]${b.element.length_km ? ` ${fmtg(b.element.length_km, 3)} км` : ""}`
              : `${b.element.name.split(" ")[0] ?? ""} [${b.element.id}]`;
          const note = branchNote?.(b.element.id);
          return (
            <g key={`b${b.element.id}`} {...handlers(r)} data-testid={`branch-${b.element.id}`} data-look={l}>
              <line x1={b.a.x} y1={b.a.y} x2={b.b.x} y2={b.b.y} stroke="transparent" strokeWidth={14} />
              <line
                x1={b.a.x}
                y1={b.a.y}
                x2={b.b.x}
                y2={b.b.y}
                stroke={color(l)}
                strokeWidth={width(r, l)}
                strokeDasharray={dashed ? "7 5" : undefined}
              />
              {l === "fault" && (
                <text x={mid.x - 7} y={mid.y + 5} fontSize={16} fontWeight={700} fill={COLORS.fault}>
                  ✕
                </text>
              )}
              {b.element.kind === "trafo" && <TrafoSym x={mid.x} y={mid.y} angle={ang} color={color(l)} />}
              <text x={mid.x + 10} y={mid.y - 6} fontSize={11} className="fill-gray-700">
                {label}
              </text>
              {note && (
                <text
                  x={mid.x + 10}
                  y={mid.y + 8}
                  fontSize={11}
                  fontWeight={600}
                  fill={note.color ?? "#1d4ed8"}
                >
                  {note.text}
                </text>
              )}
            </g>
          );
        })}

        {drawing.couplers.map((c) => {
          const r: Ref = { type: "switch", id: c.sw.id };
          const isClosed = closed?.(c.sw.id) ?? c.sw.normally_closed;
          return (
            <line
              key={`c${c.sw.id}`}
              x1={c.a.x}
              y1={c.a.y}
              x2={c.b.x}
              y2={c.b.y}
              stroke={color(lookOf(r, isClosed ? "on" : "off"))}
              strokeWidth={2}
              strokeDasharray={isClosed ? undefined : "7 5"}
            />
          );
        })}

        {drawing.loads.map((d) => {
          const r: Ref = { type: "element", id: d.element.id };
          const l = lookOf(r, "on");
          return (
            <g
              key={`l${d.lp.element}`}
              {...handlers(r)}
              onPointerDown={grab(d.lp.element)}
              data-testid={`ktp-${d.lp.element}`}
              data-look={l}
            >
              <line
                x1={d.node.x}
                y1={d.node.y}
                x2={d.ktp.x}
                y2={d.ktp.y}
                stroke={color(l)}
                strokeWidth={width(r, l)}
              />
              <KtpSym
                x={d.ktp.x}
                y={d.ktp.y}
                angle={d.angle}
                color={color(l)}
                fill={nodeFill?.(d.lp.element)}
              />
              <text x={d.ktp.x + 12} y={d.ktp.y + 24} fontSize={11} className="fill-gray-900">
                {d.element.name.replace(/^Узел \d+ \((.*)\)$/, "$1")} ({d.lp.element})
              </text>
            </g>
          );
        })}

        {drawing.buses.map((b) => {
          const r: Ref = { type: "element", id: b.id };
          const l = lookOf(r, "on");
          const note = nodeNote?.(b.id);
          // подпись — слева от шин, а если слева рядом другие шины (секции) — справа
          const leftBusy = drawing.buses.some(
            (o) => o.id !== b.id && Math.abs(o.y - b.y) < 20 && o.x1 < b.x0 && b.x0 - o.x1 < 260,
          );
          return (
            <g key={`bus${b.id}`} {...handlers(r)} onPointerDown={grab(b.id)} data-testid={`bus-${b.id}`}>
              <line
                x1={b.x0}
                y1={b.y}
                x2={b.x1}
                y2={b.y}
                stroke={color(l)}
                strokeWidth={sel(r) ? 8 : 6}
                strokeLinecap="square"
              />
              <text
                x={leftBusy ? b.x1 + 8 : b.x0 - 8}
                y={b.y + 4}
                fontSize={11}
                textAnchor={leftBusy ? "start" : "end"}
                className="fill-gray-900"
              >
                {b.name} [{b.id}]
              </text>
              {note && (
                <text x={b.x1 + 8} y={b.y - 8} fontSize={11} fontWeight={600} fill={note.color ?? "#1d4ed8"}>
                  {note.text}
                </text>
              )}
            </g>
          );
        })}

        {drawing.switches.map((s) => {
          const r: Ref = { type: "switch", id: s.sw.id };
          const isClosed = closed?.(s.sw.id) ?? s.sw.normally_closed;
          const l = lookOf(r, isClosed ? "on" : "off");
          return (
            <g
              key={`s${s.sw.id}`}
              {...handlers(r)}
              data-testid={`switch-${s.sw.id}`}
              data-kind={s.sw.kind}
              data-closed={isClosed ? "1" : "0"}
            >
              <circle cx={s.at.x} cy={s.at.y} r={11} fill="transparent" />
              {halo(s.at, r)}
              <SwitchSymbol
                kind={s.sw.kind}
                x={s.at.x}
                y={s.at.y}
                angle={s.angle}
                color={color(l)}
                closed={isClosed}
              />
              {sel(r) && (
                <circle cx={s.at.x} cy={s.at.y} r={12} fill="none" stroke="#2563eb" strokeWidth={2} />
              )}
            </g>
          );
        })}

        {drawing.points.map((p) => {
          const r: Ref = { type: "element", id: p.id };
          const note = nodeNote?.(p.id);
          if (p.kind === "ext_grid")
            return (
              <g key={`p${p.id}`} {...handlers(r)} onPointerDown={grab(p.id)} data-testid={`source-${p.id}`}>
                <SourceSym x={p.at.x} y={p.at.y} color={color(lookOf(r, "on"))} />
                <text x={p.at.x + 20} y={p.at.y + 4} fontSize={11} className="fill-gray-900">
                  {p.name}
                </text>
              </g>
            );
          return (
            <g key={`p${p.id}`} onPointerDown={grab(p.id)} {...(p.kind === "bus" ? handlers(r) : {})}>
              <circle
                cx={p.at.x}
                cy={p.at.y}
                r={editable ? 5 : 3.5}
                fill={color(lookOf(r, "on"))}
                className={editable ? "cursor-move" : undefined}
              />
              {note && (
                <text
                  x={p.at.x}
                  y={p.at.y - 12}
                  fontSize={11}
                  fontWeight={600}
                  textAnchor="middle"
                  paintOrder="stroke"
                  stroke="#fbfbf8"
                  strokeWidth={3}
                  fill={note.color ?? "#1d4ed8"}
                >
                  {note.text}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
