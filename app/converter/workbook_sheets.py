"""Sheet writers shared by the workbook builder: the layout sheet, the
Validation sheet and the Summary sheet."""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.converter.layout import GridCell, GridImage, SheetLayout
from app.converter.validation import ERROR, NA, PASSED, WARNING, Check, summarise
from app.converter.workbook_style import (
    BORDER,
    HEADER_FILL,
    HEADER_FONT,
    INK,
    INK_SOFT,
    STATUS_STYLE,
)


def _stack_layouts(layouts: list[SheetLayout]) -> SheetLayout | None:
    """Every page of one document on a single sheet, in page order."""
    if not layouts:
        return None
    stacked = SheetLayout(name="Original Layout")
    offset = 0
    for index, layout in enumerate(layouts):
        if index:
            # One blank row, then a page marker, so pages never run together.
            marker = offset + 1
            stacked.cells[(marker, 0)] = GridCell(
                value=f"Page {index + 1}", bold=True, size=9, fill="E8EDF3"
            )
            stacked.row_heights[marker] = 15.0
            offset = marker + 1
        for (row, col), cell in layout.cells.items():
            stacked.cells[(row + offset, col)] = cell
        for row, height in layout.row_heights.items():
            stacked.row_heights[row + offset] = height
        for col, width in layout.col_widths.items():
            stacked.col_widths[col] = max(stacked.col_widths.get(col, 0.0), width)
        for image in layout.images:
            stacked.images.append(
                GridImage(
                    row=image.row + offset,
                    col=image.col,
                    data=image.data,
                    width=image.width,
                    height=image.height,
                )
            )
        stacked.rows = max(stacked.rows, offset + layout.rows)
        stacked.cols = max(stacked.cols, layout.cols)
        offset += layout.rows
    return stacked


def _layout_sheet(ws, layout: SheetLayout) -> None:
    for (row, col), cell in layout.cells.items():
        target = ws.cell(row=row + 1, column=col + 1, value=_safe_text(cell.value))
        target.font = Font(name="Calibri", size=cell.size or 10, bold=cell.bold, color=INK_SOFT)
        target.alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)
        if cell.fill:
            target.fill = PatternFill("solid", fgColor=cell.fill)

    for col, width in layout.col_widths.items():
        ws.column_dimensions[get_column_letter(col + 1)].width = width
    for row, height in layout.row_heights.items():
        ws.row_dimensions[row + 1].height = height

    for image in layout.images:
        try:
            xl_image = XLImage(io.BytesIO(image.data))
            xl_image.width = image.width
            xl_image.height = image.height
            ws.add_image(xl_image, f"{get_column_letter(image.col + 1)}{image.row + 1}")
        except Exception:  # a broken crop must not lose the workbook
            continue

    ws.sheet_view.showGridLines = False


def _validation_sheet(ws, checks: list[Check]) -> None:
    headers = ("Check", "Status", "Detail")
    for col, name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 18

    for row, check in enumerate(checks, start=2):
        ws.cell(row=row, column=1, value=check.name).font = Font(name="Calibri", size=10, bold=True, color=INK)
        status = ws.cell(row=row, column=2, value=check.status)
        fill, colour = STATUS_STYLE.get(check.status, STATUS_STYLE[NA])
        status.fill = PatternFill("solid", fgColor=fill)
        status.font = Font(name="Calibri", size=10, bold=True, color=colour)
        detail = ws.cell(row=row, column=3, value=check.detail)
        detail.font = Font(name="Calibri", size=10, color=INK_SOFT)
        detail.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        ws.row_dimensions[row].height = 30
        for col in range(1, 4):
            ws.cell(row=row, column=col).border = BORDER

    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 92
    ws.freeze_panes = "A2"


def _combined_validation_sheet(ws, analyses: list[dict]) -> None:
    headers = ("File", "Check", "Status", "Detail")
    for col, name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    ws.row_dimensions[1].height = 18

    row = 2
    for analysis in analyses:
        for check in analysis["checks"]:
            ws.cell(row=row, column=1, value=_stem(analysis["filename"])).font = Font(name="Calibri", size=10, color=INK_SOFT)
            ws.cell(row=row, column=2, value=check.name).font = Font(name="Calibri", size=10, bold=True, color=INK)
            status = ws.cell(row=row, column=3, value=check.status)
            fill, colour = STATUS_STYLE.get(check.status, STATUS_STYLE[NA])
            status.fill = PatternFill("solid", fgColor=fill)
            status.font = Font(name="Calibri", size=10, bold=True, color=colour)
            detail = ws.cell(row=row, column=4, value=check.detail)
            detail.font = Font(name="Calibri", size=10, color=INK_SOFT)
            detail.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            row += 1

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 80
    ws.freeze_panes = "A2"


def _summary_sheet(ws, analyses: list[dict]) -> None:
    headers = ("File", "Type", "Rows", "Columns", "Pages", "OCR pages", "Passed", "Warning", "Error", "N/A")
    for col, name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    ws.row_dimensions[1].height = 18

    for row, analysis in enumerate(analyses, start=2):
        result = analysis["extract"]
        counts = summarise(analysis["checks"])
        values = (
            _stem(analysis["filename"]),
            result.doc_label,
            result.row_count,
            len(result.columns),
            result.pages_total,
            result.ocr_pages,
            counts.get(PASSED, 0),
            counts.get(WARNING, 0),
            counts.get(ERROR, 0),
            counts.get(NA, 0),
        )
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.font = Font(name="Calibri", size=10, color=INK_SOFT)

    widths = (34, 20, 8, 9, 8, 10, 8, 9, 8, 8)
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A2"


def _safe_text(value: str) -> str:
    if value and value.startswith("="):
        return "'" + value
    return value


def _stem(filename: str) -> str:
    stem = str(filename or "document").rsplit("/", 1)[-1]
    if "." in stem:
        stem = stem.rsplit(".", 1)[0]
    return stem[:60] or "document"


def _serialise(wb: Workbook) -> bytes:
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
