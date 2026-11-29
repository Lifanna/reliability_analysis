"""Автоматическая начальная раскладка однолинейной схемы.

Вершины схемы — шины, узлы КТП, источник и точки отпаек (вершины ветвей без своего элемента). Дерево строится от
источника по нормально включённым связям; нормально разомкнутые связи (перемычки, СВ) рисуются между ветвями.
Подстанция (источник, шины с трансформаторами, СВ) — сверху вниз, присоединения рядом друг с другом. Фидер —
магистраль вертикально вниз, отпайки — горизонтально вбок от точки ответвления.
"""

from __future__ import annotations

from collections import deque

from app.domain.entities import ElementKind, Network, SwitchKind, SwitchPlace

DY = 110.0  # шаг по вертикали (подстанция, магистраль)
DX_BAND = 170.0  # наименьшая ширина полосы присоединения
DX_SIDE = 75.0  # шаг отпайки по горизонтали
DY_SIDE = 46.0  # расстояние между отпайками одной точки
MARGIN = 80.0


def vertex_ids(net: Network) -> list[int]:
    """Все вершины схемы в порядке данных."""
    out: list[int] = []
    seen: set[int] = set()

    def add(v: int | None) -> None:
        if v is not None and v not in seen:
            seen.add(v)
            out.append(v)

    for e in net.elements:
        if not e.kind.is_branch:
            add(e.id)
        else:
            add(e.from_vertex)
            add(e.to_vertex)
    return out


def bar_buses(net: Network) -> set[int]:
    """Шины подстанции (рисуются полосой): шины источника, шины на стороне НН трансформатора (конец ветви
    трансформатора, ``to``), шины с секционным аппаратом (перемычка между концами фидеров — не признак)."""
    out: set[int] = set()
    bus_ids = {e.id for e in net.elements if e.kind is ElementKind.BUS}
    for e in net.elements:
        if e.kind is ElementKind.EXT_GRID and e.bus is not None:
            out.add(e.bus)
        if e.kind is ElementKind.TRAFO and e.to_vertex in bus_ids:
            out.add(e.to_vertex)
            if e.from_vertex in out or any(x.kind is ElementKind.EXT_GRID and x.bus == e.from_vertex
                                           for x in net.elements):
                out.add(e.from_vertex)  # type: ignore[arg-type]
    for s in net.switches:
        if s.place is SwitchPlace.BUS_COUPLER and s.kind is not SwitchKind.TIE:
            out.update(v for v in (s.vertex, s.element) if v in bus_ids)
    if net.source_vertex in bus_ids:
        out.add(net.source_vertex)
    return out


def _closed_edges(net: Network) -> list[tuple[int, int]]:
    open_branch = {s.element for s in net.switches if s.place is SwitchPlace.BRANCH_END and not s.normally_closed}
    edges: list[tuple[int, int]] = []
    for e in net.elements:
        if e.kind is ElementKind.EXT_GRID and e.bus is not None:
            edges.append((e.id, e.bus))
        elif (e.kind.is_branch and e.from_vertex is not None and e.to_vertex is not None
              and e.normally_closed and e.id not in open_branch):
            edges.append((e.from_vertex, e.to_vertex))
    for s in net.switches:
        if s.place is SwitchPlace.BUS_COUPLER and s.normally_closed:
            edges.append((s.vertex, s.element))
    return edges


def auto_layout(net: Network) -> dict[int, tuple[float, float]]:
    verts = vertex_ids(net)
    adj: dict[int, list[int]] = {v: [] for v in verts}
    for a, b in _closed_edges(net):
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    children: dict[int, list[int]] = {v: [] for v in adj}
    roots: list[int] = []
    seen: set[int] = set()
    for r in [net.source_vertex] + [v for v in verts if v != net.source_vertex]:
        if r in seen or r not in adj:
            continue
        roots.append(r)
        seen.add(r)
        q = deque([r])
        while q:
            x = q.popleft()
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    children[x].append(y)
                    q.append(y)
    size: dict[int, int] = {}

    def subtree(v: int) -> int:
        if v not in size:
            size[v] = 1 + sum(subtree(c) for c in children[v])
        return size[v]

    for r in roots:
        subtree(r)
    bars = bar_buses(net)
    ext = {e.id for e in net.elements if e.kind is ElementKind.EXT_GRID}
    pos: dict[int, tuple[float, float]] = {}

    def station(v: int) -> bool:
        return v in bars or v in ext

    def place(v: int, x0: float, y: float) -> float:
        """Разместить поддерево v в полосе, начинающейся с x0; вернуть ширину полосы."""
        ch = children[v]
        if station(v) or not ch:
            if not ch:
                pos[v] = (x0 + DX_BAND / 2, y)
                return DX_BAND
            cursor, xs = x0, []
            for c in ch:
                w = place(c, cursor, y + DY)
                xs.append(pos[c][0])
                cursor += w
            pos[v] = ((xs[0] + xs[-1]) / 2, y)
            return cursor - x0
        # фидер: магистраль — вниз, отпайки — вбок
        main = max(ch, key=lambda c: (subtree(c), -ch.index(c)))
        sides = [c for c in ch if c != main]
        x = x0 + DX_BAND / 2
        pos[v] = (x, y)
        side_w = 0.0
        for i, s in enumerate(sides):
            side_w = max(side_w, place_side(s, x + DX_SIDE, y + i * DY_SIDE))
        step = max(DY, len(sides) * DY_SIDE + DY_SIDE)
        w_main = place(main, x0, y + step)
        mx = pos[main][0]
        if abs(mx - x) > 1e-9:  # магистраль ушла на подстанционную раскладку — выровнять точку по ней
            pos[v] = (mx, y)
        return max(w_main, DX_BAND / 2 + DX_SIDE + side_w + 20)

    def place_side(v: int, x: float, y: float) -> float:
        """Отпайка: цепочка вправо; ответвления от неё — вниз. Вернуть длину по горизонтали."""
        pos[v] = (x, y)
        ch = children[v]
        if not ch:
            return 0.0
        main = max(ch, key=lambda c: (subtree(c), -ch.index(c)))
        length = DX_SIDE + place_side(main, x + DX_SIDE, y)
        for i, s in enumerate(c for c in ch if c != main):
            length = max(length, place_side(s, x + DX_SIDE, y + (i + 1) * DY_SIDE))
        return length

    cursor = 0.0
    for r in roots:
        cursor += place(r, MARGIN + cursor, MARGIN) + DX_BAND / 2
    return pos
