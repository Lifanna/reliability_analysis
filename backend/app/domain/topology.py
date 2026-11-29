"""Модель сети и категории узлов C0–C3 по (2.1)–(2.8), отказы аппаратов (3.4)–(3.5).

Расчётный граф: каждая ветвь k (линия, трансформатор) между вершинами a и b разбивается на
«a —аппарат или провод— (k@a) —элемент k— (k@b) —аппарат или провод— b». Так аппарат остаётся атрибутом конца
ветви (2.3), а зоны (2.4)–(2.5) считаются обходом графа. КТП — отдельная вершина за своим предохранителем
(если он задан), секционный выключатель — ребро «шины — шины».

Стадии после отказа k:
- G⁽¹⁾ — действие защиты: удалена зона выключателей Z_Q(k) (2.4); здесь же — АВР секционного выключателя,
  если АВР не заблокирован (секция не в Z_Q) и резервная секция под напряжением;
- G⁽²⁾ — локализация: удалён только участок секционирования Z_S(k) (2.5), аппараты в нормальном положении;
- G⁽³⁾ — перевод на резерв: включены нормально отключённые аппараты (перемычки, СВ вручную).

Категории (2.7): C0 — не затронут; C1 — восстановлен после локализации; C2 — переведён на резерв;
C2 (АВР) — переведён АВР за секунды (кратковременный перерыв, MAIFI, если перевод допустим по К1);
C3 — ждёт ремонта. Решение автора В2 от 28.11.2026: СВ-10 — перевод на резерв (C2) с проверкой К1.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from .entities import ElementKind, Network, SwitchDevice, SwitchKind, SwitchPlace
from .failures import FailureKey

Vertex = tuple[str, int] | tuple[str, int, int]
EdgeKind = Literal["elem", "dev", "wire"]


class Category(StrEnum):
    """Категория узла нагрузки при отказе (2.7)."""

    C0 = "C0"
    C1 = "C1"
    C2 = "C2"
    C2_ABR = "C2 (АВР)"
    C3 = "C3"


@dataclass(frozen=True)
class GEdge:
    """Ребро расчётного графа."""

    key: str
    u: Vertex
    v: Vertex
    kind: EdgeKind
    element: int | None = None
    switch: int | None = None

    def other(self, x: Vertex) -> Vertex:
        return self.v if x == self.u else self.u


@dataclass(frozen=True)
class TransferSection:
    """Участок между аппаратами в зоне перевода; ``nodes`` — узлы нагрузки на участке."""

    vertices: frozenset[Vertex]
    nodes: tuple[int, ...]


@dataclass(frozen=True)
class TransferPlan:
    """Перевод на резерв: участки в порядке удаления от точки подключения резерва.

    ``base_parent`` — дерево питания до перевода (от источника), ``parent`` — пути питания участков после
    перевода. Частичный перевод (2.13) — включение первых m участков; для АВР — только целиком.
    """

    sections: tuple[TransferSection, ...]
    closed: tuple[int, ...]
    partial: bool
    base_parent: Mapping[Vertex, tuple[Vertex, str] | None]
    parent: Mapping[Vertex, tuple[Vertex, str]]
    via: Mapping[int, tuple[int, ...]]  # узел -> включаемые аппараты на пути его резервного питания

    @property
    def nodes(self) -> tuple[int, ...]:
        return tuple(n for s in self.sections for n in s.nodes)


@dataclass(frozen=True)
class FailureTopology:
    """Результат анализа одного отказа: зоны, действия аппаратов, категории узлов."""

    failure: FailureKey
    stuck: int | None  # выключатель, отказавший в срабатывании (3.5), или None
    zone_q: frozenset[Vertex]
    tripped: tuple[int, ...]
    zone_s: frozenset[Vertex]
    opened: tuple[int, ...]
    categories: Mapping[int, Category]
    abr_fallback: Mapping[int, Category] = field(default_factory=dict)  # если перевод АВР недопустим
    abr_plan: TransferPlan | None = None
    tie_plan: TransferPlan | None = None
    supplied: tuple[frozenset[Vertex], frozenset[Vertex], frozenset[Vertex]] = field(
        default=(frozenset(), frozenset(), frozenset())
    )


def element_of(v: Vertex) -> int | None:
    """Номер элемента, которому принадлежит вершина расчётного графа (для показа зон на схеме)."""
    tag = v[0]
    if tag in ("v", "lp"):
        return v[1]
    if tag == "e":
        return v[1]
    return None


class TopologyModel:
    """Расчётный граф сети и анализ отказов по (2.4)–(2.7), (3.4)–(3.5)."""

    def __init__(self, network: Network) -> None:
        self.network = network
        self.edges: dict[str, GEdge] = {}
        self.adj: dict[Vertex, list[str]] = {}
        self.source: Vertex = ("v", network.source_vertex)
        self.customer: dict[int, Vertex] = {lp.element: ("lp", lp.element) for lp in network.load_points}
        self._wire = 0
        self._build()

    # ------------------------------------------------------------------ построение графа
    def _vertex(self, v: Vertex) -> None:
        self.adj.setdefault(v, [])

    def _edge(self, u: Vertex, v: Vertex, kind: EdgeKind, element: int | None = None,
              switch: int | None = None) -> None:
        if kind == "elem":
            key = f"E{element}"
        elif kind == "dev":
            key = f"S{switch}"
        else:
            self._wire += 1
            key = f"W{self._wire}"
        if key in self.edges:
            raise ValueError(f"Повторное ребро {key}")
        self._vertex(u)
        self._vertex(v)
        self.edges[key] = GEdge(key, u, v, kind, element, switch)
        self.adj[u].append(key)
        self.adj[v].append(key)

    def _chain(self, a: Vertex, b: Vertex, devices: list[SwitchDevice]) -> None:
        """Соединить a и b цепочкой аппаратов (или проводом, если аппаратов нет)."""
        if not devices:
            self._edge(a, b, "wire")
            return
        cur = a
        for j, s in enumerate(devices):
            nxt = b if j == len(devices) - 1 else ("d", s.id)
            self._edge(cur, nxt, "dev", switch=s.id)
            cur = nxt

    def _build(self) -> None:
        net = self.network
        at_end: dict[tuple[int, int], list[SwitchDevice]] = {}
        at_tap: dict[int, list[SwitchDevice]] = {}
        for s in net.switches:
            if s.place is SwitchPlace.BRANCH_END:
                at_end.setdefault((s.element, s.vertex), []).append(s)
            elif s.place is SwitchPlace.LOAD_TAP:
                at_tap.setdefault(s.element, []).append(s)
        for e in net.elements:
            if e.kind.is_branch:
                continue
            self._vertex(("v", e.id))
            if e.kind is ElementKind.LOAD_NODE:
                self._chain(("v", e.id), ("lp", e.id), at_tap.get(e.id, []))
        for e in net.elements:
            if e.kind is ElementKind.EXT_GRID and e.bus is not None:
                self._edge(("v", e.id), ("v", e.bus), "wire")
            if not e.kind.is_branch:
                continue
            if e.from_vertex is None or e.to_vertex is None:
                raise ValueError(f"У ветви {e.id} не заданы начало и конец")
            a, b = e.from_vertex, e.to_vertex
            ea, eb = ("e", e.id, a), ("e", e.id, b)
            self._edge(ea, eb, "elem", element=e.id)
            for end, ev in ((a, ea), (b, eb)):
                self._chain(("v", end), ev, at_end.get((e.id, end), []))
        for s in net.switches:
            if s.place is SwitchPlace.BUS_COUPLER:
                self._edge(("v", s.vertex), ("v", s.element), "dev", switch=s.id)
        if self.source not in self.adj:
            raise ValueError(f"Вершина источника {self.network.source_vertex} не найдена")
        for lp in net.load_points:
            if ("lp", lp.element) not in self.adj:
                raise ValueError(f"Узел нагрузки {lp.element} не является элементом типа load_node")

    # ------------------------------------------------------------------ обходы
    def _sw(self, e: GEdge) -> SwitchDevice:
        assert e.switch is not None
        return self.network.switch(e.switch)

    def _closed_normally(self, e: GEdge) -> bool:
        return e.kind != "dev" or self._sw(e).normally_closed

    def _bfs(self, starts: Iterable[Vertex], edge_ok: Callable[[GEdge], bool],
             blocked: frozenset[Vertex] = frozenset(), skip: frozenset[str] = frozenset()
             ) -> dict[Vertex, tuple[Vertex, str] | None]:
        """Обход в ширину; возвращает дерево (вершина -> (родитель, ребро))."""
        parent: dict[Vertex, tuple[Vertex, str] | None] = {}
        q: deque[Vertex] = deque()
        for s in starts:
            if s not in blocked and s not in parent:
                parent[s] = None
                q.append(s)
        while q:
            x = q.popleft()
            for k in self.adj[x]:
                if k in skip:
                    continue
                e = self.edges[k]
                y = e.other(x)
                if y in parent or y in blocked or not edge_ok(e):
                    continue
                parent[y] = (x, k)
                q.append(y)
        return parent

    def supplied_tree(self, removed: frozenset[Vertex], skip: frozenset[str],
                      closed_extra: frozenset[int] = frozenset()
                      ) -> dict[Vertex, tuple[Vertex, str] | None]:
        """Вершины под напряжением (дерево от источника) при нормальном положении аппаратов."""
        def ok(e: GEdge) -> bool:
            return self._closed_normally(e) or (e.switch in closed_extra)
        return self._bfs([self.source], ok, removed, skip)

    def energized(self, open_sw: set[int], closed_sw: set[int], removed_v: frozenset[Vertex],
                  removed_e: frozenset[str]) -> frozenset[Vertex]:
        """Вершины под напряжением при заданном положении аппаратов (остальные — в нормальном положении)."""
        def ok(e: GEdge) -> bool:
            if e.kind != "dev":
                return True
            if e.switch in open_sw:
                return False
            if e.switch in closed_sw:
                return True
            return self._closed_normally(e)
        return frozenset(self._bfs([self.source], ok, removed_v, removed_e))

    def representative(self, element_id: int) -> Vertex:
        """Вершина, по которой судят о состоянии элемента: КТП — сама КТП, шины и источник — вершина, ветвь — её
        начало."""
        e = self.network.element(element_id)
        if e.kind is ElementKind.LOAD_NODE:
            return ("lp", element_id)
        if e.kind.is_branch:
            assert e.from_vertex is not None
            return ("e", element_id, e.from_vertex)
        return ("v", element_id)

    def failure_start(self, key: FailureKey) -> tuple[list[Vertex], frozenset[Vertex], frozenset[str]]:
        """Начальные вершины зоны, удаляемые вершины и рёбра самого отказавшего объекта."""
        kind, n = key
        if kind == "switch":
            e = self.edges[f"S{n}"]
            return [e.u, e.v], frozenset(), frozenset({e.key})
        el = self.network.element(n)
        if el.kind.is_branch:
            assert el.from_vertex is not None and el.to_vertex is not None
            return ([("e", n, el.from_vertex), ("e", n, el.to_vertex)], frozenset(),
                    frozenset({f"E{n}"}))
        v: Vertex = ("lp", n) if el.kind is ElementKind.LOAD_NODE else ("v", n)
        return [v], frozenset({v}), frozenset()

    # ------------------------------------------------------------------ анализ отказа
    def analyze(self, key: FailureKey, stuck: int | None = None, out: tuple[FailureKey, ...] = ()
                ) -> FailureTopology:
        """Категории узлов при отказе ``key``; ``stuck`` — выключатель, не сработавший при отказе (3.5);
        ``out`` — объекты, уже находящиеся в ремонте (наложение отказов)."""
        starts, own_vertices, own_edges = self.failure_start(key)
        for busy in out:
            _, ov, oe = self.failure_start(busy)
            own_vertices, own_edges = own_vertices | ov, own_edges | oe
        failed_sw = key[1] if key[0] == "switch" else None

        def bounds_q(e: GEdge) -> bool:
            if e.kind != "dev" or e.switch in (failed_sw, stuck):
                return False
            s = self._sw(e)
            return s.kind.is_protective or not s.normally_closed

        # (2.4) зона выключателей; для отказа аппарата — без него самого (3.4)
        out_v = own_vertices - set(starts)
        zq = frozenset(self._bfs(starts, lambda e: not bounds_q(e), out_v, own_edges - {f"S{failed_sw}"}))
        # (2.5) участок секционирования; отказавший аппарат отделяется сам
        zs = frozenset() if failed_sw is not None else frozenset(
            self._bfs(starts, lambda e: e.kind != "dev", out_v, own_edges))
        zs = zs | own_vertices
        zq = zq | own_vertices

        t1 = self.supplied_tree(zq, own_edges)
        s1 = frozenset(t1)
        abr_plan = self._expand(t1, zq, own_edges, lambda s: s.abr, partial=False)
        t2 = self.supplied_tree(zs, own_edges)
        s2 = frozenset(t2)
        tie_plan = self._expand(t2, zs, own_edges, lambda s: True, partial=True)
        s3 = s2 | (frozenset(v for sec in tie_plan.sections for v in sec.vertices) if tie_plan else frozenset())

        def outer(e: GEdge, zone: frozenset[Vertex]) -> Vertex | None:
            if (e.u in zone) == (e.v in zone):
                return None
            return e.v if e.u in zone else e.u

        # для показа на схеме: сработавшие аппараты (выключатели на границе Z_Q; предохранитель — только
        # если через него протекал ток КЗ, т.е. со стороны источника) и отключённые при локализации
        tripped_l: list[int] = []
        opened_l: list[int] = []
        for e in self.edges.values():
            if e.switch is None or e.switch == failed_sw or not self._closed_normally(e):
                continue
            s = self._sw(e)
            o = outer(e, zq)
            if o is not None and bounds_q(e) and (s.kind is not SwitchKind.FUSE or o in s1):
                tripped_l.append(e.switch)
        for e in self.edges.values():
            if e.switch is None or e.switch == failed_sw or e.switch in tripped_l or not self._closed_normally(e):
                continue
            o = outer(e, zs)
            if o is not None and o in s3:
                opened_l.append(e.switch)
        tripped, opened = tuple(sorted(tripped_l)), tuple(sorted(opened_l))

        abr_nodes = set(abr_plan.nodes) if abr_plan else set()
        tie_nodes = set(tie_plan.nodes) if tie_plan else set()
        cats: dict[int, Category] = {}
        fallback: dict[int, Category] = {}
        for node, cv in self.customer.items():
            if cv in s1:
                c = Category.C0
            elif node in abr_nodes:
                c = Category.C2_ABR
                fallback[node] = Category.C1 if cv in s2 else Category.C3
            elif cv in s2:
                c = Category.C1
            elif node in tie_nodes:
                c = Category.C2
            else:
                c = Category.C3
            cats[node] = c
        return FailureTopology(
            failure=key, stuck=stuck, zone_q=zq, tripped=tripped, zone_s=zs, opened=opened,
            categories=cats, abr_fallback=fallback, abr_plan=abr_plan, tie_plan=tie_plan,
            supplied=(s1, s2, s3),
        )

    def _expand(self, base: Mapping[Vertex, tuple[Vertex, str] | None], removed: frozenset[Vertex],
                skip: frozenset[str], may_close: Callable[[SwitchDevice], bool], partial: bool
                ) -> TransferPlan | None:
        """Перевод на резерв: включение нормально отключённых аппаратов, допускаемых ``may_close``.

        Обесточенная часть сети делится на области — связные по нормально включённым рёбрам. Каждая область
        получает питание целиком через один включаемый аппарат (так схема остаётся радиальной); области
        находятся обходом в ширину по числу включаемых аппаратов. При равном числе предпочтение —
        секционному выключателю подстанции, затем аппарату с меньшим номером. Области без узлов нагрузки
        (и без пути к ним) не включаются.
        """
        base_set = frozenset(base)

        def normal(e: GEdge) -> bool:
            return e.key not in skip and self._closed_normally(e)

        region_of: dict[Vertex, int] = {}
        regions: list[list[Vertex]] = []
        for v0 in self.adj:
            if v0 in base_set or v0 in removed or v0 in region_of:
                continue
            tree = self._bfs([v0], normal, removed | base_set, skip)
            for v in tree:
                region_of[v] = len(regions)
            regions.append(list(tree))

        def openings(vs: Iterable[Vertex]) -> list[tuple[GEdge, Vertex, Vertex]]:
            out = []
            for x in vs:
                for k in self.adj[x]:
                    e = self.edges[k]
                    if k in skip or e.kind != "dev" or self._closed_normally(e) or not may_close(self._sw(e)):
                        continue
                    y = e.other(x)
                    if y in region_of:
                        out.append((e, x, y))
            out.sort(key=lambda t: (self._sw(t[0]).place is not SwitchPlace.BUS_COUPLER, t[0].switch))
            return out

        entry: dict[int, tuple[GEdge, Vertex, Vertex]] = {}
        parent_region: dict[int, int | None] = {}
        rq: deque[int] = deque()
        for e, x, y in openings(base):
            r = region_of[y]
            if r not in entry:
                entry[r], parent_region[r] = (e, x, y), None
                rq.append(r)
        reached_order: list[int] = []
        while rq:
            r = rq.popleft()
            reached_order.append(r)
            for e, x, y in openings(regions[r]):
                r2 = region_of[y]
                if r2 not in entry:
                    entry[r2], parent_region[r2] = (e, x, y), r
                    rq.append(r2)
        customers = set(self.customer.values())
        useful: set[int] = set()
        for r in reversed(reached_order):
            if r in useful or any(v in customers for v in regions[r]):
                useful.add(r)
                pr = parent_region[r]
                if pr is not None:
                    useful.add(pr)
        if not useful:
            return None
        parent: dict[Vertex, tuple[Vertex, str]] = {}
        order: list[Vertex] = []
        chain: dict[int, tuple[int, ...]] = {}
        for r in reached_order:
            if r not in useful:
                continue
            e, x, y = entry[r]
            assert e.switch is not None
            pr = parent_region[r]
            chain[r] = (chain[pr] if pr is not None else ()) + (e.switch,)
            parent[y] = (x, e.key)
            inner = self._bfs([y], normal, removed | base_set, skip)
            for v, pk in inner.items():
                if pk is not None:
                    parent[v] = pk
                order.append(v)
        closed = tuple(sorted({s for r in useful if (s := entry[r][0].switch) is not None}))
        # участки между аппаратами (2.13) в порядке удаления от точки подключения резерва
        sec_of: dict[Vertex, int] = {}
        sections: list[list[Vertex]] = []
        depth: list[int] = []
        for v in order:
            p, k = parent[v]
            if p in sec_of and self.edges[k].kind != "dev":
                sec_of[v] = sec_of[p]
                sections[sec_of[v]].append(v)
            else:
                sec_of[v] = len(sections)
                depth.append(depth[sec_of[p]] + 1 if p in sec_of else 0)
                sections.append([v])
        via: dict[int, tuple[int, ...]] = {}
        out_secs: list[TransferSection] = []
        for j in sorted(range(len(sections)), key=lambda j: (depth[j], j)):
            vs = frozenset(sections[j])
            nodes = tuple(n for n, cv in self.customer.items() if cv in vs)
            out_secs.append(TransferSection(vs, nodes))
            for n in nodes:
                via[n] = chain[region_of[self.customer[n]]]
        return TransferPlan(sections=tuple(out_secs), closed=closed, partial=partial, base_parent=dict(base),
                            parent=parent, via=via)
