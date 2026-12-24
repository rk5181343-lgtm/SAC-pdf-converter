"""Opt-in statement audit sheets. Source strings remain literal Excel text."""
from collections import defaultdict
from openpyxl.utils import get_column_letter
from .analysis import analysis_sheets
from .statement import inspect_statement
from .workbook_style import HEADER_FILL, HEADER_FONT


def review_sheets(wb, result):
    rows = inspect_statement(result)
    if not rows:
        # A document without balance columns has no statement review.
        return
    audit = wb.create_sheet("Audit Trail")
    exceptions = wb.create_sheet("Exceptions")
    monthly = wb.create_sheet("Monthly Summary")
    header = ["Source row", "PDF page", "Date", "Movement", "Balance", "Expected",
              "Difference", "Review", *result.columns]
    for sheet in (audit, exceptions):
        sheet.append(header)
        for cell in sheet[1]:
            cell.data_type = "s"
    totals = defaultdict(lambda: [0, 0, 0, 0])
    counts = {audit: 1, exceptions: 1}
    for row in rows:
        raw = result.records[row.index]
        values = [row.index + 2, row.page, row.day, row.amount, row.balance, row.expected,
                  row.difference, row.issue or row.marker or "Agrees",
                  *(str(raw.get(k, "")) for k in result.columns)]
        for sheet in ([audit, exceptions] if row.issue else [audit]):
            sheet.append(values)
            counts[sheet] += 1
            for col in range(9, len(values) + 1):
                sheet.cell(counts[sheet], col).data_type = "s"
        if not row.marker:
            bucket = totals[row.day.strftime("%Y-%m") if row.day else "Undated"]
            bucket[0] += 1
            if row.amount is not None:
                bucket[1 if row.amount < 0 else 2] += abs(row.amount)
            bucket[3] += int(bool(row.issue))
    monthly.append(["Month", "Transactions", "Parsed debits", "Parsed credits", "Review rows"])
    for period, amounts in sorted(totals.items()):
        monthly.append([period, *amounts])
    extra = analysis_sheets(wb, result, rows)
    for sheet in (audit, exceptions, monthly, *extra):
        sheet.freeze_panes = "C2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            sheet.column_dimensions[get_column_letter(cell.column)].width = 62 if cell.column == 8 else 26
