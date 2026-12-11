"""Make every workbook this app writes acceptable to Excel.

Excel stores text as XML 1.0, which has no control characters other than tab,
newline and carriage return. A PDF can carry them, and one was enough to stop a
whole workbook with "All strings must be XML compatible: Unicode or ASCII, no
NULL bytes or control characters" — four statements produced no files at all.

openpyxl checks a string only at the moment it goes into a cell, and it does not
check a sheet name at all. Both entry points are wrapped once, here, so a single
workbook, a combined one and anything added later are all covered without every
writer having to remember.
"""
from __future__ import annotations

import re

from openpyxl import Workbook
from openpyxl.cell.cell import Cell

# Everything below 0x20 except tab (0x09), newline (0x0a) and return (0x0d),
# plus the delete character.
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(value):
    """The same text, with the characters Excel cannot store turned into spaces."""
    if not isinstance(value, str):
        return value
    return CONTROL_CHARS.sub(" ", value)


_check_string = Cell.check_string


def _safe_check_string(self, value):
    return _check_string(self, clean(value))


Cell.check_string = _safe_check_string

_create_sheet = Workbook.create_sheet


def _safe_create_sheet(self, title=None, index=None):
    return _create_sheet(self, clean(title), index)


Workbook.create_sheet = _safe_create_sheet
