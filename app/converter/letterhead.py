"""Conservative bank header hints. Only copy explicitly labelled identifiers."""
import re
from .workbook_banks import _bank_from_text


def statement_header(lines):
    text = "\n".join(lines)
    hints = {}
    bank = _bank_from_text(text)
    if bank:
        hints["Bank candidate"] = bank
    for name, pattern in (
        ("Account as printed", r"\b(?:account|a/c|acct)\s*(?:no\.?|number|#)?\s*[:.-]?\s*([X*\d]{6,24})\b"),
        ("IFSC", r"\bIFSC(?:\s+code)?\s*[:.-]?\s*([A-Z]{4}0[A-Z0-9]{6})\b"),
        ("Printed period", r"\b(?:statement period|period from)\s*[:.-]?\s*([^\n]{6,90})"),
    ):
        values = set(re.findall(pattern, text, flags=re.I))
        if len(values) == 1:
            hints[name] = values.pop()
        elif values:
            hints[name] = "Multiple values, check source"
    return hints
