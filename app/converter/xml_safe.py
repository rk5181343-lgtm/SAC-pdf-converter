"""Make every workbook this app writes acceptable to Excel.

Excel stores text as XML 1.0. Some characters cannot go into XML at all, and a
PDF can carry them. One was enough to stop a whole workbook with "All strings
must be XML compatible: Unicode or ASCII, no NULL bytes or control characters"
— four statements produced no files at all.

The first guard removed only C0 control characters. The real breaker was
``U+FFFE``: a noncharacter that XML forbids, that openpyxl does not check, and
that lxml rejects at save time. This module now removes every character outside
the XML ``Char`` production, at the three places a string can reach the file:
a cell, a sheet name, and the final save.
"""
from __future__ import annotations

import re

from openpyxl import Workbook
from openpyxl.cell.cell import Cell

# XML 1.0 allows tab, newline, return, then 0x20-0xD7FF, 0xE000-0xFFFD, and
# 0x10000-0x10FFFF. Everything else goes: control characters, lone surrogates,
# U+FFFE and U+FFFF.
INVALID_XML_CHARS = re.compile(
    "[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
)

# Old name, kept for callers that already refer to it.
CONTROL_CHARS = INVALID_XML_CHARS


def clean(value):
    """The same text, with the characters Excel cannot store turned into spaces."""
    if not isinstance(value, str):
        return value
    return INVALID_XML_CHARS.sub(" ", value)


# ------------------------------------------------------------------- the cell
_check_string = Cell.check_string


def _safe_check_string(self, value):
    return _check_string(self, clean(value))


Cell.check_string = _safe_check_string


# ------------------------------------------------------------------- the sheet
_create_sheet = Workbook.create_sheet


def _safe_create_sheet(self, title=None, index=None):
    return _create_sheet(self, clean(title), index)


Workbook.create_sheet = _safe_create_sheet


# -------------------------------------------------------------------- the save
# A value can also reach a cell through ``_value`` or a rich string, so the last
# line of defence runs over the whole workbook just before lxml sees it.
_save = Workbook.save


def _safe_save(self, filename, *args, **kwargs):
    for worksheet in self.worksheets:
        if isinstance(worksheet.title, str):
            worksheet.title = clean(worksheet.title)
        for row in worksheet.iter_rows():
            for cell in row:
                value = cell.value
                if isinstance(value, str):
                    cleaned = clean(value)
                    if cleaned != value:
                        cell.value = cleaned
                comment = getattr(cell, "comment", None)
                if comment is not None:
                    if isinstance(comment.text, str):
                        comment.text = clean(comment.text)
                    if isinstance(comment.author, str):
                        comment.author = clean(comment.author)

    properties = self.properties
    for name in (
        "title",
        "subject",
        "creator",
        "description",
        "keywords",
        "category",
        "lastModifiedBy",
        "contentStatus",
        "identifier",
        "language",
        "version",
    ):
        value = getattr(properties, name, None)
        if isinstance(value, str):
            setattr(properties, name, clean(value))

    return _save(self, filename, *args, **kwargs)


Workbook.save = _safe_save
