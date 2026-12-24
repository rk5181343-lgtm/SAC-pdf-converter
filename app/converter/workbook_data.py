"""The Clean Data sheet: one row per record, typed dates and amounts, and the
combined sheet that puts every bank on the same columns."""
from __future__ import annotations

from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.converter.extract import ExtractResult, clean_text, parse_number
from app.converter.workbook_rows import (
    _balance_marks,
    _date_column,
    _numeric_columns,
    _role_column,
    _source_label,
    _typed,
)
from app.converter.workbook_sheets import _stem
from app.converter.workbook_style import (
    BALANCE_STYLE,
    BORDER,
    HEADER_FILL,
    HEADER_FONT,
    INK_SOFT,
    SOURCE_HEADER,
)


# The column names every bank is folded onto in the combined Clean Data sheet.
# One bank prints "Withdrawal / Deposit" and another "Debit / Credit"; mapped by
# role, both land in the same two columns instead of side by side.
ROLE_COLUMN_NAMES: dict[str, str] = {
    "date": "Date",
    "description": "Description",
    "debit": "Debit",
    "credit": "Credit",
    "balance": "Balance",
    "amount": "Amount",
    "direction": "Direction",
}


def _claimed_columns(result: ExtractResult) -> set[int]:
    return {
        index
        for role in ROLE_COLUMN_NAMES
        for index in [result.roles.get(role)]
        if index is not None and index < len(result.columns)
    }


def _data_sheet(ws, result: ExtractResult, source_prefix: str = "") -> None:
    marks = _balance_marks(result)
    rows = [
        {
            "record": record,
            "result": result,
            "source": _source_label(result, index, source_prefix),
            "is_total": is_total,
            "mark": marks.get(index),
        }
        for index, (record, is_total) in enumerate(zip(result.records, result.total_flags))
    ]
    _write_data(ws, list(result.columns), rows)


def _combined_data_sheet(ws, analyses: list[dict]) -> None:
    """One sheet for every file: shared role columns first, then extra columns."""
    standard_used: list[str] = []
    for analysis in analyses:
        result = analysis["extract"]
        for role, name in ROLE_COLUMN_NAMES.items():
            index = result.roles.get(role)
            if index is not None and index < len(result.columns) and name not in standard_used:
                standard_used.append(name)
    order = [name for name in ROLE_COLUMN_NAMES.values() if name in standard_used]

    # Extra columns keep their own name so a Ref No from one bank still lines up
    # with a Ref No from another; a clash with a standard name gets a number.
    taken = {name.casefold() for name in order}
    extra_labels: dict[str, str] = {}
    extra_columns: list[str] = []
    for analysis in analyses:
        result = analysis["extract"]
        claimed = _claimed_columns(result)
        for index, column in enumerate(result.columns):
            if index in claimed:
                continue
            base = clean_text(column) or f"Column {index + 1}"
            if base not in extra_labels:
                label, suffix = base, 2
                while label.casefold() in taken:
                    label = f"{base} ({suffix})"
                    suffix += 1
                taken.add(label.casefold())
                extra_labels[base] = label
                extra_columns.append(label)

    columns = order + extra_columns
    rows: list[dict] = []
    for analysis in analyses:
        result = analysis["extract"]
        marks = _balance_marks(result)
        prefix = _stem(analysis["filename"])
        claimed = _claimed_columns(result)
        role_map = {
            role: name
            for role, name in ROLE_COLUMN_NAMES.items()
            if result.roles.get(role) is not None
            and result.roles[role] < len(result.columns)
            and name in order
        }
        for index, (record, is_total) in enumerate(zip(result.records, result.total_flags)):
            mapped: dict[str, str] = {}
            for role, name in role_map.items():
                mapped[name] = record.get(result.columns[result.roles[role]], "")
            for col_index, column in enumerate(result.columns):
                if col_index in claimed:
                    continue
                base = clean_text(column) or f"Column {col_index + 1}"
                mapped[extra_labels[base]] = record.get(column, "")
            rows.append(
                {
                    "record": mapped,
                    "result": result,
                    "source": _source_label(result, index, prefix),
                    "is_total": is_total,
                    "mark": marks.get(index),
                    "roles": role_map,
                }
            )
    _write_data(ws, columns, rows)


def _write_data(ws, columns: list[str], rows: list[dict]) -> None:
    if not columns:
        ws["A1"] = "No tabular rows were found on these pages."
        ws["A1"].font = Font(name="Calibri", size=11, italic=True, color=INK_SOFT)
        ws.column_dimensions["A"].width = 60
        return

    headers = list(columns) + [SOURCE_HEADER]
    for col, name in enumerate(headers, start=1):
        header = ws.cell(row=1, column=col, value=name)
        header.data_type = "s"
        header.font = HEADER_FONT
        header.fill = HEADER_FILL
        header.alignment = Alignment(horizontal="left", vertical="center")
        header.border = BORDER
    ws.row_dimensions[1].height = 18

    widths = {name: len(name) for name in headers}

    for row_index, row in enumerate(rows, start=2):
        result = row["result"]
        roles = row.get("roles")
        if roles is None:
            roles = {
                role: _role_column(result, role)
                for role in ROLE_COLUMN_NAMES
            }
        number_columns = {
            roles.get(role) for role in ("amount", "debit", "credit", "balance")
        } - {None}
        date_column = roles.get("date")
        balance_column = roles.get("balance")
        date_order = row.get("date_order", result.date_order)
        mark = row.get("mark")
        source = str(row.get("source") or "")

        for col, column in enumerate(columns, start=1):
            raw = row["record"].get(column, "")
            value, number_format = _typed(
                raw, column == date_column, column in number_columns, date_order
            )
            cell = ws.cell(row=row_index, column=col, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
            if number_format:
                cell.number_format = number_format
                cell.alignment = Alignment(horizontal="right", vertical="top")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="top")
            if mark:
                fill, colour = BALANCE_STYLE[mark]
                cell.fill = PatternFill("solid", fgColor=fill)
                cell.font = Font(name="Calibri", size=10, bold=True, color=colour)
                if column == balance_column and value is not None:
                    cell.comment = Comment(
                        f"{mark.capitalize()} balance exactly as printed"
                        + (f" ({source})." if source else "."),
                        "Firm PDF Workspace",
                    )
            else:
                cell.font = Font(
                    name="Calibri", size=10, bold=bool(row.get("is_total")), color=INK_SOFT
                )
            cell.border = BORDER
            widths[column] = max(widths[column], len(str(raw)))

        source_cell = ws.cell(row=row_index, column=len(columns) + 1, value=source)
        source_cell.alignment = Alignment(horizontal="left", vertical="top")
        source_cell.border = BORDER
        if mark:
            fill, colour = BALANCE_STYLE[mark]
            source_cell.fill = PatternFill("solid", fgColor=fill)
            source_cell.font = Font(name="Calibri", size=9, bold=True, color=colour)
        else:
            source_cell.font = Font(name="Calibri", size=9, color=INK_SOFT)
        widths[SOURCE_HEADER] = max(widths[SOURCE_HEADER], len(source))

    ws.freeze_panes = "A2"
    if rows:
        last_column = get_column_letter(len(headers))
        ws.auto_filter.ref = f"A1:{last_column}{len(rows) + 1}"

    for col, name in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(col)].width = float(min(max(10, widths[name] + 2), 52))
