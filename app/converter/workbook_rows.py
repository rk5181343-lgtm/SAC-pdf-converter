"""Small helpers that read one row of Clean Data: its balance mark, its source
page and the role of each column."""
from __future__ import annotations

from datetime import datetime
import re

from app.converter.extract import ExtractResult, clean_text, parse_date, parse_money

OPENING_PATTERN = re.compile(r"opening balance|balance b/?f\b|brought forward", re.IGNORECASE)
CLOSING_PATTERN = re.compile(r"closing balance|balance c/?f\b|carried forward", re.IGNORECASE)


def _balance_marks(result: ExtractResult) -> dict[int, str]:
    """Which record is the opening balance and which is the closing balance.

    Only rows that actually say so are marked. A statement that never prints
    "opening balance", "brought forward", "closing balance" or "carried forward"
    gets no tint at all: guessing from position would paint an ordinary
    transaction, which reads as a reconciliation claim that is not there.
    """
    if not result.records:
        return {}
    opening: int | None = None
    closing: int | None = None
    for index, record in enumerate(result.records):
        text = " ".join(str(value) for value in record.values())
        if opening is None and OPENING_PATTERN.search(text):
            opening = index
        if CLOSING_PATTERN.search(text):
            closing = index

    marks: dict[int, str] = {}
    if opening is not None:
        marks[opening] = "opening"
    if closing is not None and closing != opening:
        marks[closing] = "closing"
    return marks


def _source_label(result: ExtractResult, index: int, prefix: str = "") -> str:
    pages = result.record_pages
    page = pages[index] if index < len(pages) else None
    label = f"Page {page}" if page else ""
    if prefix and label:
        return f"{prefix} · {label}"
    return prefix or label


def _role_column(result: ExtractResult, role: str) -> str | None:
    index = result.roles.get(role)
    if index is None or index >= len(result.columns):
        return None
    return result.columns[index]


def _numeric_columns(result: ExtractResult) -> set[str]:
    return {
        column
        for role in ("amount", "debit", "credit", "balance")
        for column in [_role_column(result, role)]
        if column
    }


def _date_column(result: ExtractResult) -> str | None:
    return _role_column(result, "date")


def _typed(raw: str, is_date: bool, is_number: bool, date_order: str):
    text = "" if raw is None else str(raw)
    if not text.strip():
        return None, None
    if is_date:
        parsed = parse_date(text, date_order)
        if parsed:
            return datetime(parsed.year, parsed.month, parsed.day), "yyyy-mm-dd"
        return text, None
    if is_number:
        number = parse_money(text)
        if number is not None and len(number.as_tuple().digits) <= 15 and number.as_tuple().exponent >= -2:
            return number, "#,##0.00;[Red]-#,##0.00"
        return text, None
    return text, None
