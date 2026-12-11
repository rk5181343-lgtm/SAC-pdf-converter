"""A PDF can carry control characters, and Excel refuses them.

One of them stopped the whole workbook with "All strings must be XML
compatible", so four statements produced no files at all. The guard in
``app.converter.xml_safe`` cleans every cell and every sheet name.
"""
from __future__ import annotations

import io
import re

from openpyxl import load_workbook

import app.converter  # noqa: F401  — installs the guard
from app.converter.extract import ExtractResult
from app.converter.layout import GridCell, SheetLayout
from app.converter.workbook import build, build_combined

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
DIRTY = "SBIN\x00CC STMT\x07 - NOV'\x1f26"


def _result() -> ExtractResult:
    return ExtractResult(
        doc_type="bank_statement",
        confidence=1.0,
        columns=["Date", "Description", "Amount"],
        records=[
            {"Date": "01-11-2026", "Description": DIRTY, "Amount": "1,000.00"},
            {"Date": "02-11-2026", "Description": "Closing balance", "Amount": "1,000.00"},
        ],
        total_flags=[False, False],
        roles={"date": 0, "description": 1, "amount": 2},
        tables_found=1,
        pages_total=1,
        pages_with_text=1,
        ocr_pages=0,
        record_pages=[1, 1],
    )


def _layout() -> SheetLayout:
    layout = SheetLayout(name="Original Layout")
    layout.cells[(0, 0)] = GridCell(value=f"Statement {DIRTY}")
    layout.cells[(1, 0)] = GridCell(value="Opening balance")
    layout.rows = 2
    layout.cols = 1
    return layout


def _texts(data: bytes, sheet: str) -> list[str]:
    workbook = load_workbook(io.BytesIO(data))
    return [
        cell.value
        for row in workbook[sheet].iter_rows()
        for cell in row
        if isinstance(cell.value, str)
    ]


def test_a_single_workbook_keeps_its_text_and_drops_control_characters():
    data = build(_result(), [_layout()], [], {})

    for sheet in ("Clean Data", "Original Layout"):
        values = _texts(data, sheet)
        assert values
        assert not any(CONTROL.search(value) for value in values)
    assert any("SBIN" in value and "NOV" in value for value in _texts(data, "Clean Data"))


def test_a_combined_workbook_does_the_same():
    analysis = {
        "filename": "SBIN\x01CC STMT.pdf",
        "extract": _result(),
        "checks": [],
        "header_lines": ["SBIN\x02 Bank"],
    }

    data = build_combined([analysis], {})

    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames
    assert not any(CONTROL.search(name) for name in workbook.sheetnames)
    for sheet in workbook.sheetnames:
        assert not any(CONTROL.search(value) for value in _texts(data, sheet))
