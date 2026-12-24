"""Conservative date/amount suggestions. CSV signs follow the bank statement."""
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO, StringIO

from flask import abort, request, send_file
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from . import library
from .converter.extract import parse_money, parse_date
from .converter.workbook_style import HEADER_FILL, HEADER_FONT, XLSX_MIME


def read_ledger(data):
    reader = csv.DictReader(StringIO(data.decode("utf-8-sig")))
    headers = [s.strip().lower() for s in reader.fieldnames or []]
    if len(set(headers)) != len(headers) or not {"date", "amount"} <= set(headers):
        raise ValueError("Use unique CSV headers Date, Amount and optionally Reference.")
    reader.fieldnames = headers
    ledger = []
    for i, record in enumerate(reader, 2):
        day = parse_date(record["date"], "dmy")
        amount = parse_money(record["amount"])
        if None in record or day is None or amount is None:
            raise ValueError(f"Check ledger date and signed amount on record {i}.")
        if i > 50001:
            raise ValueError("Use at most 50,000 ledger entries.")
        ledger.append((i, day, amount, record.get("reference") or ""))
    if not ledger:
        raise ValueError("The ledger has no transactions.")
    return ledger


def reconcile(rows, ledger, tolerance):
    if not 0 <= tolerance <= 7:
        raise ValueError("Date tolerance must be 0 to 7 days.")
    index = defaultdict(list)
    for entry in ledger:
        index[entry[1], entry[2]].append(entry)
    counts = defaultdict(int)
    pending = []
    for row in rows:
        source, page, day, amount, _, _, _, check = row[:8]
        if check in ("opening", "closing"):
            continue
        if isinstance(day, datetime):
            day = day.date()
        amount = Decimal(str(amount)) if amount is not None else None
        candidates = []
        if isinstance(day, date) and amount is not None:
            for offset in range(-tolerance, tolerance + 1):
                entries = index.get((day + timedelta(days=offset), amount), [])
                # Two matches already establish ambiguity. Never enumerate all pairs.
                candidates.extend(entries[:2])
                if entries:
                    counts[entries[0][1], amount] += 1
        pending.append(([source, page, day, amount, check], candidates))
    matched = set()
    report = []
    for bank, candidates in pending:
        if bank[4] != "Agrees":
            status = "Check statement"
        elif not candidates:
            status = "Bank only"
        elif len(candidates) > 1 or counts[candidates[0][1:3]] > 1:
            status = "Ambiguous"
        else:
            entry = candidates[0]
            matched.add(entry[0])
            status = "Suggested" if entry[1] == bank[2] else "Review date"
            report.append([status, *bank, *entry])
            continue
        report.append([status, *bank])
    for entry in ledger:
        if entry[0] not in matched:
            report.append(["Unpaired ledger", *([None]*5), *entry])
    return report


def report_file(report):
    book = Workbook()
    sheet = book.active
    sheet.title = "Reconciliation"
    sheet.append(["Suggestion", "Bank row", "Page", "Bank date", "Bank amount", "Validation",
                  "Ledger row", "Ledger date", "Ledger amount", "Reference", "Reviewer decision"])
    for row in report:
        sheet.append(row)
    for row in sheet:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    for cell in sheet[1]:
        sheet.column_dimensions[get_column_letter(cell.column)].width = 28
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    summary = book.create_sheet("Summary", 0)
    summary.append(["Parsed bank movements", sum((r[4] or 0) for r in report)])
    summary.append(["Ledger movements", sum((r[8] or 0) for r in report if len(r) > 8)])
    summary.append(["Bank less ledger", "=B1-B2"])
    summary.append(["Review every suggestion. Missing bank amounts are excluded."])
    summary.column_dimensions["A"].width = 68
    summary.column_dimensions["B"].width = 24
    buf = BytesIO()
    book.save(buf)
    buf.seek(0)
    return buf


def install(app):
    @app.post("/api/documents/<doc_id>/reconcile")
    def reconcile_document(doc_id):
        doc = library.get_document(doc_id)
        if not doc or doc["kind"] != "output" or not doc["meta"].get("review"):
            abort(404)
        upload = request.files.get("ledger")
        if not upload:
            return "Select a UTF-8 ledger CSV.", 400
        try:
            ledger = read_ledger(upload.read())
            tolerance = int(request.form.get("days", 0))
            _, data = library.read_document(doc_id)
            if not data:
                abort(404)
            book = load_workbook(BytesIO(data), read_only=True, data_only=True)
            try:
                if "Audit Trail" not in book:
                    return "No statement balances to reconcile.", 422
                rows = book["Audit Trail"].iter_rows(min_row=2, values_only=True)
                report = reconcile(rows, ledger, tolerance)
            finally:
                book.close()
        except (ValueError, csv.Error, OverflowError) as exc:
            return str(exc), 400, {"Content-Type": "text/plain"}
        return send_file(report_file(report), mimetype=XLSX_MIME, as_attachment=True,
                         download_name="Reconciliation.xlsx")
