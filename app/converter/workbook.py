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
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.converter.extract import ExtractResult, parse_date, parse_number
from app.converter.layout import GridCell, GridImage, SheetLayout
from app.converter.validation import ERROR, NA, PASSED, WARNING, Check, summarise

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

INK = "1B2A41"
INK_SOFT = "334E68"
HEADER_FILL = PatternFill("solid", fgColor=INK)
HEADER_FONT = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
STATUS_STYLE = {
    PASSED: ("E4F3E7", "1E6B33"),
    WARNING: ("FDF3D8", "8A5A00"),
    ERROR: ("FBE3E4", "9C1C1C"),
    NA: ("EEF1F4", "5A6772"),
}
# Opening and closing balance rows: tint plus a dark text colour of the same hue.
BALANCE_STYLE = {
    "opening": ("FFF1D6", "7A4B00"),
    "closing": ("DDF0E8", "0F5A50"),
}
SOURCE_HEADER = "Source"
THIN = Side(style="thin", color="D5DBE3")
BORDER = Border(bottom=THIN)

# Excel stores text as XML 1.0, which has no control characters other than tab,
# newline and carriage return. A PDF can carry them, and one was enough to stop
# the workbook with "All strings must be XML compatible". Everything that goes
# into a cell, comment, sheet name or title passes through _safe_text.
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

OPENING_PATTERN = re.compile(r"opening balance|balance b/?f\b|brought forward", re.IGNORECASE)
CLOSING_PATTERN = re.compile(r"closing balance|balance c/?f\b|carried forward", re.IGNORECASE)