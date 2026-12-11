"""The BRS copy: the page as printed, on one neat sheet.

A tick box on PDF → Excel. When it is on, the workbook holds one ``Statement``
sheet that keeps the rows, columns and fills of the printed page, set to print
on one page across. No Clean Data and no Validation sheet.
"""
from __future__ import annotations

import io

from openpyxl import load_workbook

import app.converter  # noqa: F401  — installs the BRS switch
from app.converter import convert_batch
from app.converter.extract import ExtractResult
from app.converter.layout import GridCell, SheetLayout
from app.converter.workbook import build


def _result() -> ExtractResult:
    return ExtractResult(
        doc_type="bank_statement",
        confidence=1.0,
        columns=["Date", "Description", "Amount"],
        records=[{"Date": "01-11-2026", "Description": "Opening balance", "Amount": "1,000.00"}],
        total_flags=[False],
        roles={"date": 0, "description": 1, "amount": 2},
        tables_found=1,
        pages_total=1,
        pages_with_text=1,
        ocr_pages=0,
        record_pages=[1],
    )


def _layout() -> SheetLayout:
    layout = SheetLayout(name="Original Layout")
    layout.cells[(0, 0)] = GridCell(value="Statement page")
    layout.cells[(1, 0)] = GridCell(value="Opening balance")
    layout.rows = 2
    layout.cols = 1
    return layout


def test_the_tick_box_is_listed_for_pdf_to_excel():
    from app.tools import TOOLS

    tool = next(item for item in TOOLS if item["id"] == "pdf-to-excel")
    option = next(item for item in tool["options"] if item["name"] == "brs")

    assert option["type"] == "bool"
    assert option["default"] is False
    assert tool["options"][0]["name"] == "brs"


def test_the_brs_copy_is_one_sheet_with_the_page():
    data = build(_result(), [_layout()], [], {"brs": True})

    workbook = load_workbook(io.BytesIO(data))
    assert workbook.sheetnames == ["Statement"]

    sheet = workbook["Statement"]
    assert sheet.sheet_view.showGridLines is False
    assert sheet.sheet_properties.pageSetUpPr.fitToPage is True
    assert sheet.page_setup.fitToWidth == 1
    assert sheet["A1"].value == "Statement page"


def test_a_wide_statement_prints_landscape():
    wide = SheetLayout(name="Original Layout")
    for col in range(12):
        wide.cells[(0, col)] = GridCell(value=f"c{col}")
    wide.rows = 1
    wide.cols = 12

    workbook = load_workbook(io.BytesIO(build(_result(), [wide], [], {"brs": True})))

    assert workbook["Statement"].page_setup.orientation == "landscape"


def test_a_batch_with_the_tick_makes_one_copy_per_file(statement_pdf):
    files = [
        {"filename": "jan.pdf", "data": statement_pdf},
        {"filename": "feb.pdf", "data": statement_pdf},
    ]

    result = convert_batch(files, {"brs": True, "combine": True})

    assert [output["filename"] for output in result["outputs"]] == ["jan.xlsx", "feb.xlsx"]
    for output in result["outputs"]:
        workbook = load_workbook(io.BytesIO(output["data"]))
        assert workbook.sheetnames == ["Statement"]


def test_without_the_tick_the_normal_workbook_stays():
    workbook = load_workbook(io.BytesIO(build(_result(), [_layout()], [], {})))

    assert "Original Layout" in workbook.sheetnames
    assert "Clean Data" in workbook.sheetnames
    assert "Statement" not in workbook.sheetnames
