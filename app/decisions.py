"""Generate an independent review copy. Never modify stored statement files."""
from decimal import Decimal
from io import BytesIO
import re

from flask import g
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from .converter.workbook_style import HEADER_FILL, HEADER_FONT


def override(raw, original):
    if raw in (None, ""):
        return Decimal(str(original)) if original is not None else None
    if not isinstance(raw, str) or not re.fullmatch(r"-?\d{1,13}(?:\.\d{1,2})?", raw):
        raise ValueError("Use signed numbers up to 13 digits and two decimal places.")
    return Decimal(raw)


def reviewed_copy(source, decisions):
    if not isinstance(decisions, dict) or not decisions:
        raise ValueError("Save a decision before exporting.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Reviewed movements"
    rows = source.values
    header = next(rows)
    sheet.append(["Source row", "Page", "Date", "Reviewed movement", "Reviewed balance",
                  "Expected", "Difference", "Decision", "Reviewer", "Note", "Initial check",
                  "Initial movement", "Initial balance", *header[8:]])
    previous = None
    unseen = set(decisions)
    for i, row in enumerate(rows, 2):
        key = str(row[0])
        unseen.discard(key)
        edit = decisions.get(key, {})
        if not isinstance(edit, dict):
            raise ValueError("Invalid review decision.")
        marker = row[7] in ("opening", "closing")
        if marker and edit.get("movement"):
            raise ValueError("Balance markers cannot have a movement.")
        movement = override(edit.get("movement"), row[3])
        balance = override(edit.get("balance"), row[4])
        delta = Decimal(0) if marker else movement
        expected = previous + delta if previous is not None and delta is not None else None
        difference = balance - expected if balance is not None and expected is not None else None
        previous = balance
        note = str(edit.get("note", "")).strip()[:500]
        if key in decisions and not note:
            raise ValueError("Add a reason for each decision.")
        status = "Reviewed" if note else "Pending"
        if difference or balance is None or (difference is None and row[7] != "opening"):
            status += " / Check"
        sheet.append([*row[:3], movement, balance, expected, difference, status,
                      g.get("actor", "Local") if note else "", note, row[7], row[3], row[4], *row[8:]])
    if unseen:
        raise ValueError("Review decisions do not belong to this statement.")
    for row in sheet:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        sheet.column_dimensions[get_column_letter(cell.column)].width = 42 if cell.column in (10, 11) else 23
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    return buffer
