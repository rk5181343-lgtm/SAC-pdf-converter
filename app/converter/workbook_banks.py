"""The bank a statement came from, turned into a sheet name for the combined
workbook."""
from __future__ import annotations

import re

from app.converter.workbook_sheets import _stem

# Filename and letterhead text are matched to the bank a person would name a sheet after.
BANK_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\baxis\b", "Axis"),
    (r"\bsbi\b|\bstate bank of india\b", "SBI"),
    (r"\bhdfc\b", "HDFC"),
    (r"\bicici\b", "ICICI"),
    (r"\bkotak\b", "Kotak"),
    (r"\bidfc\b", "IDFC First"),
    (r"\bindusind\b", "IndusInd"),
    (r"\byes bank\b", "Yes Bank"),
    (r"\bpunjab national\b|\bpnb\b", "PNB"),
    (r"\bbank of baroda\b|\bbaroda\b", "Bank of Baroda"),
    (r"\bcanara\b", "Canara"),
    (r"\bunion bank\b", "Union Bank"),
    (r"\bfederal\b", "Federal"),
    (r"\brbl\b", "RBL"),
    (r"\bbandhan\b", "Bandhan"),
    (r"\bau small finance\b|\bau bank\b", "AU Bank"),
    (r"\bindian overseas\b|\biob\b", "IOB"),
    (r"\bindian bank\b", "Indian Bank"),
    (r"\bcentral bank\b", "Central Bank"),
    (r"\buco\b", "UCO"),
    (r"\bhsbc\b", "HSBC"),
    (r"\bciti\b|\bcitibank\b", "Citibank"),
    (r"\bstandard chartered\b", "Standard Chartered"),
    (r"\bdbs\b", "DBS"),
)


def _bank_from_text(text: str) -> str:
    """The bank a piece of text names, or an empty string.

    Underscores and digits are word characters, so "axis_oct" has no ``\b``
    before "axis"; every run of punctuation is turned into a space first.
    """
    haystack = re.sub(r"[^A-Za-z0-9]+", " ", text or "")
    for pattern, name in BANK_PATTERNS:
        if re.search(pattern, haystack, re.IGNORECASE):
            return name
    return ""


def _bank_sheet_name(
    filename: str, used: set[str], header_lines: list[str] | tuple[str, ...] = ()
) -> str:
    """The bank a statement came from, as a sheet name.

    The statement's own letterhead comes first: an upload called
    ``statement_2.pdf`` still lands on ``Axis`` when page one says "Axis Bank".
    The filename is the fallback, then its first two words, and a repeat gets a
    number because Excel refuses two sheets with the same name.
    """
    stem = _stem(filename)
    label = _bank_from_text(" ".join(header_lines)) or _bank_from_text(stem)
    if not label:
        words = [word for word in re.split(r"[^A-Za-z0-9&]+", stem) if word]
        label = " ".join(words[:2]) or "Statement"
    label = _sheet_name(label[:31])
    name, suffix = label, 2
    while name.casefold() in used:
        tail = f" {suffix}"
        name = label[: 31 - len(tail)] + tail
        suffix += 1
    return name


def _sheet_name(name: str) -> str:
    cleaned = "".join(" " if char in "[]:*?/\\" else char for char in (name or "Sheet")).strip()
    return (cleaned or "Sheet")[:31]
