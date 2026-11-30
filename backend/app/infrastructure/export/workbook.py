"""Построители выгрузки: рисунки matplotlib и книга Excel (openpyxl)."""

from __future__ import annotations

import io
from collections.abc import Callable, Mapping
from typing import Any

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.application.export import Sheet

from . import figures

_RENDER: dict[str, Callable[[Mapping[str, Any]], bytes]] = {
    "node_u": figures.node_u, "transfer_map": figures.transfer_map, "exceedance": figures.exceedance,
    "delta_r": figures.delta_r, "forecast": figures.forecast, "tornado": figures.tornado,
    "bayes_dists": figures.bayes_dists, "bayes_exceedance": figures.bayes_exceedance, "measures": figures.measures,
}


class MatplotlibFigures:
    def render(self, name: str, data: Mapping[str, Any]) -> bytes:
        if name not in _RENDER:
            raise ValueError(f"Неизвестный рисунок: {name}")
        return _RENDER[name](data)


class OpenpyxlWriter:
    """Книга Excel: лист на таблицу (заголовки, числа с 4 знаками), лист «Рисунки» с изображениями."""

    def write(self, sheets: list[Sheet], images: list[tuple[str, bytes]]) -> bytes:
        wb = Workbook()
        if wb.active is not None:
            wb.remove(wb.active)
        head = Font(bold=True)
        fill = PatternFill("solid", fgColor="EEF2F7")
        for sh in sheets:
            ws = wb.create_sheet(sh.title[:31])
            row0 = 1
            if sh.note:
                ws.cell(1, 1, sh.note).font = Font(italic=True, color="666666")
                row0 = 3
            for j, h in enumerate(sh.headers, start=1):
                c = ws.cell(row0, j, h)
                c.font, c.fill = head, fill
                c.alignment = Alignment(wrap_text=True, vertical="center")
            for i, row in enumerate(sh.rows, start=row0 + 1):
                for j, v in enumerate(row, start=1):
                    c = ws.cell(i, j, v)
                    if isinstance(v, float):
                        c.number_format = "0.0000"
            for j, h in enumerate(sh.headers, start=1):
                width = max([len(str(h))] + [len(str(r[j - 1])) for r in sh.rows[:200] if j - 1 < len(r)])
                ws.column_dimensions[get_column_letter(j)].width = min(48, max(10, width * 0.9 + 2))
            ws.freeze_panes = ws.cell(row0 + 1, 1)
        if images:
            ws = wb.create_sheet("Рисунки")
            at = 1
            for title, png in images:
                ws.cell(at, 1, title).font = head
                img = Image(io.BytesIO(png))
                scale = 900 / img.width
                img.width, img.height = int(img.width * scale), int(img.height * scale)
                ws.add_image(img, f"A{at + 1}")
                at += int(img.height / 20) + 4
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
