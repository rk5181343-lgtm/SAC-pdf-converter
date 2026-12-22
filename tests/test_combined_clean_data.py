"""The combined Clean Data sheet folds every bank onto the same columns."""
from __future__ import annotations

import io

from openpyxl import load_workbook

from app.converter.column_roles import classify_columns
from app.converter.extract import ExtractResult
from app.converter.workbook import build_combined


def _result(columns: list[str], records: list[dict], pages: list[int]) -> ExtractResult:
    return ExtractResult(
        doc_type="bank_statement",
        confidence=0.9,
        columns=columns,
        records=records,
        total_flags=[False] * len(records),
        roles=classify_columns(columns),
        tables_found=1,
        pages_total=1,
        pages_with_text=1,
        ocr_pages=0,
        date_order="dmy",
        record_pages=pages,
    )


def _analyses() -> list[dict]:
    # Bank A prints Withdrawal / Deposit; bank B prints Debit / Credit and keeps a Ref No.
    bank_a = _result(
        ["Date", "Description", "Withdrawal", "Deposit", "Balance"],
        [
            {
                "Date": "01/02/2026",
                "Description": "Opening balance",
                "Withdrawal": "",
                "Deposit": "",
                "Balance": "1,000.00",
            },
            {
                "Date": "03/02/2026",
                "Description": "Rent paid",
                "Withdrawal": "250.00",
                "Deposit": "",
                "Balance": "750.00",
            },
        ],
        [1, 1],
    )
    bank_b = _result(
        ["Txn Date", "Narration", "Ref No", "Debit", "Credit", "Closing Balance"],
        [
            {
                "Txn Date": "05/02/2026",
                "Narration": "Client payment",
                "Ref No": "NEFT/7781",
                "Debit": "",
                "Credit": "1,500.00",
                "Closing Balance": "2,250.00",
            }
        ],
        [2],
    )
    return [
        {"filename": "axis_feb.pdf", "extract": bank_a, "checks": [], "header_lines": ()},
        {"filename": "sbi_feb.pdf", "extract": bank_b, "checks": [], "header_lines": ()},
    ]


def test_combined_clean_data_puts_every_bank_in_the_same_columns():
    workbook = load_workbook(io.BytesIO(build_combined(_analyses(), {"sheets": {"data": True, "validation": True}})))
    sheet = workbook["Clean Data"]
    headers = [cell.value for cell in sheet[1]]

    assert headers[:6] == ["Date", "Description", "Debit", "Credit", "Balance", "Ref No"]
    assert headers[-1] == "Source"
    assert headers.count("Debit") == 1
    assert headers.count("Credit") == 1

    rows = [
        {headers[col - 1]: sheet.cell(row=row, column=col).value for col in range(1, len(headers) + 1)}
        for row in range(2, sheet.max_row + 1)
    ]

    # Bank A's withdrawal lands in Debit, bank B's receipt lands in Credit.
    rent = next(row for row in rows if row["Description"] == "Rent paid")
    assert rent["Debit"] == 250
    assert rent["Credit"] is None
    assert rent["Balance"] == 750
    assert str(rent["Date"]).startswith("2026-02-03")

    payment = next(row for row in rows if row["Description"] == "Client payment")
    assert payment["Debit"] is None
    assert payment["Credit"] == 1500
    assert payment["Balance"] == 2250
    assert payment["Ref No"] == "NEFT/7781"
    assert payment["Source"] == "sbi_feb · Page 2"

    # Bank A has no Ref No column, so its rows leave that cell empty.
    opening = next(row for row in rows if row["Description"] == "Opening balance")
    assert opening["Ref No"] is None
