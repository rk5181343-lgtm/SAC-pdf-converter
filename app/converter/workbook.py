"""Assemble the .xlsx workbook.

Three sheets per source document, in this order:

``Original Layout``
    every page of the document rebuilt in cells, one after another on a single
    sheet (with a page marker between pages), fills, fonts and images included;
``Clean Data``
    one record per row, real dates and numbers, frozen header, autofilter, and a
    last ``Source`` column naming the page each row came from. The opening and
    closing balance rows are highlighted here rather than reported separately;
``Validation``
    the financial checks and their verdicts.

A combined workbook (many files in, one workbook out) adds a ``Summary`` sheet and
one data sheet per file named after its bank (``Axis``, ``SBI``, …) — read from the
statement's own letterhead first, with the filename as the fallback — then a
``Clean Data`` sheet holding every file's rows, with ``Source`` naming both the
file and the page, and a ``Validation`` sheet. Combined workbooks carry no layout
sheets: each file's own workbook already has its ``Original Layout``.

The Clean Data sheet lives in ``workbook_data``, the bank sheet names in
``workbook_banks``, the other sheet writers in ``workbook_sheets`` and the shared
colours and fonts in ``workbook_style``.
"""
from __future__ import annotations

from datetime import date

from openpyxl import Workbook

from app.converter.extract import ExtractResult, parse_date
from app.converter.layout import SheetLayout
from app.converter.validation import Check
from app.converter.workbook_banks import _bank_sheet_name
from app.converter.workbook_data import (  # noqa: F401  (re-exported for callers and tests)
    _combined_data_sheet,
    _data_sheet,
)
from app.converter.workbook_sheets import (
    _combined_validation_sheet,
    _layout_sheet,
    _serialise,
    _stack_layouts,
    _stem,
    _summary_sheet,
    _validation_sheet,
)
from app.converter.workbook_style import XLSX_MIME  # noqa: F401

def build(result: ExtractResult, layouts: list[SheetLayout], checks: list[Check], options: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    sheets = options.get("sheets") or {}

    if sheets.get("layout", True):
        stacked = _stack_layouts(layouts)
        if stacked is not None and not stacked.is_empty():
            _layout_sheet(wb.create_sheet("Original Layout"), stacked)
    if sheets.get("data", True):
        _data_sheet(wb.create_sheet("Clean Data"), result)
    if sheets.get("validation", True):
        _validation_sheet(wb.create_sheet("Validation"), checks)

    if sheets.get("review"):
        from .review import review_sheets
        review_sheets(wb, result)

    if not wb.sheetnames:
        _data_sheet(wb.create_sheet("Clean Data"), result)

    wb.properties.title = result.doc_label
    wb.properties.creator = "Firm PDF Workspace"
    return _serialise(wb)


def build_combined(analyses: list[dict], options: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    sheets = options.get("sheets") or {}

    _summary_sheet(wb.create_sheet("Summary"), analyses)

    if sheets.get("data", True):
        # Bank by bank: one sheet per file, named the way a person files it.
        used = {"summary", "clean data", "validation"}
        for analysis in analyses:
            name = _bank_sheet_name(
                analysis["filename"], used, analysis.get("header_lines") or ()
            )
            used.add(name.casefold())
            _data_sheet(wb.create_sheet(name), analysis["extract"])
        _combined_data_sheet(wb.create_sheet("Clean Data"), analyses)
    if sheets.get("validation", True):
        _combined_validation_sheet(wb.create_sheet("Validation"), analyses)

    wb.properties.title = f"Combined workbook ({len(analyses)} files)"
    wb.properties.creator = "Firm PDF Workspace"
    return _serialise(wb)


def output_name(filename: str) -> str:
    stem = _stem(filename)
    return f"{stem}.xlsx"


def excel_date(value) -> date | None:
    return parse_date(value)


# Kept for callers that want the dates as real date objects (tests).
