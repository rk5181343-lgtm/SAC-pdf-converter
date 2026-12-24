"""Read only server-generated workbooks, never uploaded files."""
import csv
from datetime import datetime
from io import BytesIO, StringIO
from flask import abort, jsonify, send_file
from openpyxl import load_workbook
from . import library


def safe_csv(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, datetime):
        return value.date().isoformat()
    return value


def install(app):
    @app.get("/api/documents/<doc_id>/export/<mode>")
    def export(doc_id, mode):
        doc = library.get_document(doc_id)
        if (mode not in ("csv", "review") or not doc or doc["kind"] != "output"
                or doc["meta"].get("kind") not in ("workbook", "combined")):
            abort(404)
        _, data = library.read_document(doc_id)
        if not data:
            abort(404)
        book = load_workbook(BytesIO(data), read_only=True, data_only=True)
        try:
            if mode == "review":
                if "Audit Trail" not in book:
                    return {"error": "Enable statement audit and convert a statement with balance columns."}, 422
                rows = book["Audit Trail"].values
                header = next(rows)
                return jsonify(columns=header, rows=[
                    [safe_csv(v) if isinstance(v, datetime) else v for v in row] for row in rows
                ])
            if "Clean Data" not in book:
                abort(404)
            buf = StringIO()
            writer = csv.writer(buf)
            for row in book["Clean Data"].values:
                writer.writerow([safe_csv(v) for v in row])
            return send_file(BytesIO(buf.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                             as_attachment=True, download_name=doc["filename"][:-5] + ".csv")
        finally:
            book.close()
