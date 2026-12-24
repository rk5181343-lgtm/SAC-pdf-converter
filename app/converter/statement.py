"""Inspect balances in chronological order while retaining original row numbers."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .extract import parse_date, parse_money
from .workbook_rows import OPENING_PATTERN, CLOSING_PATTERN


@dataclass
class Entry:
    index: int
    page: int | None
    day: date | None
    balance: Decimal | None
    amount: Decimal | None = None
    expected: Decimal | None = None
    difference: Decimal | None = None
    issue: str = ""
    marker: str = ""


def movement(values):
    if values["credit"] or values["debit"]:
        debit, credit = [parse_money(values[k] or "0") for k in ("debit", "credit")]
        if debit is None or credit is None or (credit and debit):
            return None
        return abs(credit) - abs(debit)
    amount = parse_money(values["amount"])
    flag = values["direction"].lower().rstrip(".")
    if amount is None or not flag:
        return amount
    if flag in ("d", "dr", "debit", "withdrawal"):
        return -abs(amount)
    if flag in ("c", "cr", "credit", "deposit") and amount >= 0:
        return amount
    return None


def inspect_statement(result):
    roles = result.roles
    if roles.get("balance") is None or all(
        roles.get(k) is None for k in ("amount", "debit", "credit")
    ):
        return None
    rows = []
    for i, record in enumerate(result.records):
        values = {}
        for key in ("amount", "balance", "debit", "credit", "date", "direction"):
            col = roles.get(key)
            values[key] = str(record.get(result.columns[col], "")).strip() if col is not None else ""
        page = result.record_pages[i] if i < len(result.record_pages) else None
        row = Entry(i, page, parse_date(values["date"], result.date_order),
                    parse_money(values["balance"]))
        text = " ".join(map(str, record.values()))
        if OPENING_PATTERN.search(text):
            row.marker = "opening"
        elif CLOSING_PATTERN.search(text):
            row.marker = "closing"
        elif result.total_flags[i]:
            continue
        else:
            row.amount = movement(values)
        rows.append(row)

    dates = [r.day for r in rows if r.day and not r.marker]
    if dates and dates[0] > dates[-1]:
        rows.reverse()
    previous = last_date = None
    for row in rows:
        if row.marker:
            delta = Decimal(0)
        else:
            delta = row.amount
        if row.balance is None:
            row.issue = "Missing or unreadable balance"
        elif delta is None:
            row.issue = "Check amount or direction"
        elif previous is None:
            if row.marker != "opening" or row is not rows[0]:
                row.issue = "No preceding balance to verify against"
        else:
            row.expected = previous + delta
            row.difference = row.balance - row.expected
            if row.difference:
                row.issue = f"Expected {row.expected}, found {row.balance}, difference {row.difference}"
        if not row.marker and roles.get("date") is not None:
            if not row.day or (last_date and row.day < last_date):
                row.issue = (row.issue + " Check transaction date").strip()
            last_date = row.day or last_date
        previous = row.balance
    return rows
