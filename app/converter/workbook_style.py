"""Colours, fonts and number formats shared by the workbook sheets."""
from __future__ import annotations

from openpyxl.styles import Border, Font, PatternFill, Side

from app.converter.validation import ERROR, NA, PASSED, WARNING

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
