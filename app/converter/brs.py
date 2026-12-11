"""The BRS copy: the statement as it looks in the PDF, and nothing else.

Some people reconcile a bank statement with their own books (a BRS). For that
work the layout sheet is the whole deliverable: the same rows, columns and
fills as the printed page, on one sheet, wide enough to read and set to print
on one page across. No Clean Data and no Validation sheet, because those split
the table into columns and the person wants to see the page.

This module adds that switch without a second copy of the layout code. It wraps
``workbook.build`` and only does anything when the caller ticks the box.
"""
from __future__ import annotations

from openpyxl import Workbook

from app.converter import workbook as workbook_builder
from app.tools import brs_option

# The tick box that turns this copy on. Registered here because the converter
# package is imported by every entry point before the first request.
brs_option.install()

BRS_SHEET = "Statement"


def build_brs(result, layouts, options: dict | None = None) -> bytes:
    """One sheet holding the page as printed, ready to read and to print."""
    workbook = Workbook()
    workbook.remove(workbook.active)

    stacked = workbook_builder._stack_layouts(layouts)
    if stacked is not None and not stacked.is_empty():
        sheet = workbook.create_sheet(BRS_SHEET)
        workbook_builder._layout_sheet(sheet, stacked)
        _fit_to_page(sheet, stacked.cols)
    else:
        # Nothing could be placed in a grid: keep the rows, so the box never
        # gives an empty workbook.
        workbook_builder._data_sheet(workbook.create_sheet(BRS_SHEET), result)

    workbook.properties.title = f"{result.doc_label} (BRS copy)"
    workbook.properties.creator = "Firm PDF Workspace"
    return workbook_builder._serialise(workbook)


def _fit_to_page(sheet, columns: int) -> None:
    """Print the whole width on one page, and keep the screen tidy."""
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 100
    sheet.page_setup.orientation = "landscape" if columns > 8 else "portrait"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_options.horizontalCentered = True
    sheet.page_margins.left = sheet.page_margins.right = 0.3
    sheet.page_margins.top = sheet.page_margins.bottom = 0.4


# ------------------------------------------------------------------- the switch
_build = workbook_builder.build


def build(result, layouts, checks, options):
    """``workbook.build`` with the BRS copy in front of it."""
    if (options or {}).get("brs"):
        return build_brs(result, layouts, options)
    return _build(result, layouts, checks, options)


workbook_builder.build = build
