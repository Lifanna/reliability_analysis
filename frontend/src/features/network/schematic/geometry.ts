// Геометрия однолинейной схемы: из данных сети и положений вершин — что и где рисовать.
// Шины — горизонтальные полосы; ветви присоединяются к шинам в точке под (над) нижней вершиной; аппараты —
// у того конца ветви, где они стоят; КТП — на отводе от узла в свободную сторону, предохранитель — на отводе.
import type { Element, LoadPoint, Network, Switch } from "../../../api/types";

export interface Pt {
  x: number;
  y: number;
}

export type Positions = Record<number, Pt>;

export interface DrawBus {
  id: number;
  name: string;
  vn_kv: number | null | undefined;
  y: number;
  x0: number;
  x1: number;
  center: Pt;
}

export interface DrawBranch {
  element: Element;
  a: Pt;
  b: Pt;
  normallyOpen: boolean;
}

export interface DrawSwitch {
  sw: Switch;
  at: Pt;
  angle: number; // направление проводника, градусы
}

export interface DrawCoupler {
  sw: Switch;
  a: Pt;
  b: Pt;
}

export interface DrawLoad {
  lp: LoadPoint;
  element: Element;
  node: Pt;
  ktp: Pt;
  angle: number;
}

export interface DrawPoint {
  id: number;
  kind: string; // ext_grid / load_node / junction
  name: string;
  at: Pt;
}

export interface Drawing {
  buses: DrawBus[];
  branches: DrawBranch[];
  switches: DrawSwitch[];
  couplers: DrawCoupler[];
  loads: DrawLoad[];
  points: DrawPoint[];
  extLinks: { a: Pt; b: Pt; element: Element }[];
  bbox: { x0: number; y0: number; x1: number; y1: number };
}

const BUS_HALF_MIN = 50;
const BUS_MARGIN = 34;
const SWITCH_OFFSET = 24;
const TAP_LEN = 46;

const deg = (r: number) => (r * 180) / Math.PI;

function along(a: Pt, b: Pt, d: number): Pt {
  const len = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const t = Math.min(d, len * 0.35) / len;
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
}

export function buildDrawing(net: Network, pos: Positions): Drawing {
  const elById = new Map(net.elements.map((e) => [e.id, e]));
  const P = (v: number | null | undefined): Pt => (v !== null && v !== undefined && pos[v]) || { x: 0, y: 0 };
  const barIds = new Set(net.vertices.filter((v) => v.bar).map((v) => v.id));
  const isBus = (v: number | null | undefined) => v !== null && v !== undefined && barIds.has(v);

  // протяжённость шин — по вершинам ниже шины (отходящие присоединения)
  const extent = new Map<number, [number, number]>();
  const grow = (bus: number, x: number) => {
    const c = P(bus).x;
    const [x0, x1] = extent.get(bus) ?? [c - BUS_HALF_MIN, c + BUS_HALF_MIN];
    extent.set(bus, [Math.min(x0, x - BUS_MARGIN), Math.max(x1, x + BUS_MARGIN)]);
  };
  for (const e of net.elements)
    if (barIds.has(e.id)) extent.set(e.id, [P(e.id).x - BUS_HALF_MIN, P(e.id).x + BUS_HALF_MIN]);
  for (const e of net.elements) {
    if (!(e.kind === "line" || e.kind === "trafo")) continue;
    const [a, b] = [e.from_vertex, e.to_vertex];
    if (a != null && b != null && isBus(a) && P(b).y > P(a).y) grow(a, P(b).x);
    if (a != null && b != null && isBus(b) && P(a).y > P(b).y) grow(b, P(a).x);
  }
  const clampBus = (bus: number, x: number) => {
    const ext = extent.get(bus);
    return ext ? Math.max(ext[0] + 6, Math.min(ext[1] - 6, x)) : x;
  };
  // точка присоединения ветви к вершине: к шине — под нижней вершиной (или под другим концом), иначе сама вершина
  const anchor = (v: number, other: number): Pt => {
    if (!isBus(v)) return P(v);
    const lower = P(other).y >= P(v).y ? P(other) : P(v);
    return { x: clampBus(v, P(other).y === P(v).y ? P(other).x : lower.x), y: P(v).y };
  };

  const openOnBranch = new Set(
    net.switches.filter((s) => s.place === "branch_end" && !s.normally_closed).map((s) => s.element),
  );
  const branches: DrawBranch[] = [];
  const ends = new Map<string, [Pt, Pt]>(); // `${element}:${vertex}` -> (точка у вершины, другой конец)
  const dirs = new Map<number, number[]>(); // углы ветвей у вершины (для выбора стороны отвода КТП)
  for (const e of net.elements) {
    if (!(e.kind === "line" || e.kind === "trafo") || e.from_vertex == null || e.to_vertex == null) continue;
    const a = anchor(e.from_vertex, e.to_vertex);
    const b = anchor(e.to_vertex, e.from_vertex);
    branches.push({ element: e, a, b, normallyOpen: !e.normally_closed || openOnBranch.has(e.id) });
    ends.set(`${e.id}:${e.from_vertex}`, [a, b]);
    ends.set(`${e.id}:${e.to_vertex}`, [b, a]);
    for (const [v, p, q] of [
      [e.from_vertex, a, b],
      [e.to_vertex, b, a],
    ] as const) {
      dirs.set(v, [...(dirs.get(v) ?? []), Math.atan2(q.y - p.y, q.x - p.x)]);
    }
  }

  const extLinks: Drawing["extLinks"] = [];
  for (const e of net.elements) {
    if (e.kind === "ext_grid" && e.bus != null) {
      const b = anchor(e.bus, e.id);
      extLinks.push({ a: P(e.id), b, element: e });
      dirs.set(e.id, [...(dirs.get(e.id) ?? []), Math.atan2(b.y - P(e.id).y, b.x - P(e.id).x)]);
    }
  }

  // отвод КТП — в сторону, наиболее удалённую от ветвей узла
  const loads: DrawLoad[] = [];
  const tapAt = new Map<number, [Pt, Pt]>();
  for (const lp of net.load_points) {
    const el = elById.get(lp.element);
    if (!el) continue;
    const node = P(lp.element);
    const used = dirs.get(lp.element) ?? [];
    const cands = [Math.PI / 2, 0, Math.PI, Math.PI / 4, (3 * Math.PI) / 4, -Math.PI / 2];
    let best = Math.PI / 2;
    let bestGap = -1;
    for (const c of cands) {
      const gap = used.length
        ? Math.min(...used.map((u) => Math.abs(Math.atan2(Math.sin(c - u), Math.cos(c - u)))))
        : Math.PI;
      if (gap > bestGap + 1e-6) {
        bestGap = gap;
        best = c;
      }
    }
    const ktp = { x: node.x + TAP_LEN * Math.cos(best), y: node.y + TAP_LEN * Math.sin(best) };
    loads.push({ lp, element: el, node, ktp, angle: deg(best) });
    tapAt.set(lp.element, [node, ktp]);
  }

  const switches: DrawSwitch[] = [];
  const couplers: DrawCoupler[] = [];
  for (const s of net.switches) {
    if (s.place === "branch_end") {
      const seg = ends.get(`${s.element}:${s.vertex}`);
      if (!seg) continue;
      const [p, q] = seg;
      switches.push({ sw: s, at: along(p, q, SWITCH_OFFSET), angle: deg(Math.atan2(q.y - p.y, q.x - p.x)) });
    } else if (s.place === "load_tap") {
      const seg = tapAt.get(s.element);
      if (!seg) continue;
      const [p, q] = seg;
      switches.push({
        sw: s,
        at: { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 },
        angle: deg(Math.atan2(q.y - p.y, q.x - p.x)),
      });
    } else {
      const a = P(s.vertex);
      const b = P(s.element);
      const ea = extent.get(s.vertex);
      const eb = extent.get(s.element);
      const left = a.x <= b.x;
      const pa = { x: ea ? (left ? ea[1] : ea[0]) : a.x, y: a.y };
      const pb = { x: eb ? (left ? eb[0] : eb[1]) : b.x, y: b.y };
      couplers.push({ sw: s, a: pa, b: pb });
      switches.push({
        sw: s,
        at: { x: (pa.x + pb.x) / 2, y: (pa.y + pb.y) / 2 },
        angle: deg(Math.atan2(pb.y - pa.y, pb.x - pa.x)),
      });
    }
  }

  const buses: DrawBus[] = net.elements
    .filter((e) => barIds.has(e.id))
    .map((e) => {
      const [x0, x1] = extent.get(e.id) ?? [P(e.id).x - BUS_HALF_MIN, P(e.id).x + BUS_HALF_MIN];
      return { id: e.id, name: e.name, vn_kv: e.vn_kv, y: P(e.id).y, x0, x1, center: P(e.id) };
    });
  const points: DrawPoint[] = net.vertices
    .filter((v) => !v.bar)
    .map((v) => ({ id: v.id, kind: v.kind, name: v.name, at: P(v.id) }));

  const xs: number[] = [];
  const ys: number[] = [];
  for (const b of buses) {
    xs.push(b.x0, b.x1);
    ys.push(b.y);
  }
  for (const p of points) {
    xs.push(p.at.x);
    ys.push(p.at.y);
  }
  for (const l of loads) {
    xs.push(l.ktp.x);
    ys.push(l.ktp.y);
  }
  const bbox = xs.length
    ? {
        x0: Math.min(...xs) - 90,
        y0: Math.min(...ys) - 70,
        x1: Math.max(...xs) + 140,
        y1: Math.max(...ys) + 90,
      }
    : { x0: 0, y0: 0, x1: 800, y1: 600 };
  return { buses, branches, switches, couplers, loads, points, extLinks, bbox };
}

export function positionsOf(net: Network): Positions {
  const p: Positions = {};
  for (const v of net.vertices) p[v.id] = { x: v.x, y: v.y };
  return p;
}
