"""Transparent keyword hints for review. No accounting entries are posted."""
from collections import defaultdict
import re

TAGS = {
    "Cash": r"\b(cash|atm)\b",
    "Bank charges": r"\b(charges?|fees?|commission)\b",
    "Interest": r"\b(interest|int paid|int credit)\b",
    "Loan instalment": r"\b(emi|loan repayment)\b",
    "Tax": r"\b(tds|gst|cgst|sgst|igst)\b",
    "UPI": r"\bupi\b",
}
REFERENCE = re.compile(r"\b(?:UTR|UPI|IMPS|NEFT|RTGS|REF|CHQ)[ /:#-]+([A-Z0-9]{6,24})\b", re.I)


def analysis_sheets(wb, result, rows):
    summary = wb.create_sheet("Statement Summary")
    flags = wb.create_sheet("Transaction Hints")
    parties = wb.create_sheet("Narration Analysis")
    flags.append(["Source row", "Page", "Narration", "Reference candidate", "Keyword hints", "Movement"])
    parties.append(["Exact narration", "Count", "Parsed debits", "Parsed credits"])
    groups = defaultdict(lambda: [0, 0, 0])
    movements = [row for row in rows if not row.marker]
    index = result.roles.get("description")
    for row in movements:
        label = result.records[row.index].get(result.columns[index], "") if index is not None else ""
        label = str(label or "").strip()
        bucket = groups[label]
        bucket[0] += 1
        tags = [tag for tag, pattern in TAGS.items() if re.search(pattern, label, re.I)]
        if row.amount is not None:
            bucket[1 if row.amount < 0 else 2] += abs(row.amount)
            if row.amount and row.amount % 1000 == 0:
                tags.append("Multiple of 1,000")
        match = REFERENCE.search(label)
        flags.append([row.index + 2, row.page, label, match[1] if match else "",
                      ", ".join(tags), row.amount])
    for label, totals in groups.items():
        parties.append([label, *totals])
    for sheet, column in ((parties, "A"), (flags, "C")):
        for cell in sheet[column]:
            cell.data_type = "s"
    summary.append(["Statement measure", "Value"])
    summary.append(["Transactions", len(movements)])
    summary.append(["Balance review rows", sum(bool(r.issue) for r in rows)])
    summary.append(["Missing movements", sum(r.amount is None for r in movements)])
    summary.append(["Opening balance", rows[0].balance if rows[0].marker == "opening" else None])
    summary.append(["Parsed credits", sum(group[2] for group in groups.values())])
    summary.append(["Parsed debits", sum(group[1] for group in groups.values())])
    summary.append(["Expected closing", '=IF(OR(B4>0,ISBLANK(B5)),"Check source",B5+B6-B7)'])
    summary.append(["Last printed balance", rows[-1].balance])
    summary.append(["Last less expected", '=IF(OR(ISBLANK(B9),ISTEXT(B8)),"Check source",B9-B8)'])
    summary.append(["Keyword hints", "Verify manually"])
    for label, value in result.statement_header.items():
        summary.append([label, value])
        summary.cell(summary.max_row, 2).data_type = "s"
    return summary, flags, parties
