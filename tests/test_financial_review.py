from io import BytesIO
from decimal import Decimal
import pytest
from openpyxl import load_workbook
from conftest import ROWS, _draw_page, A4, canvas
from app.converter.extract import parse_money, ExtractResult
from app.converter.pipeline import convert_pdf
from app.converter.validation import _running_balance_check


@pytest.mark.parametrize("raw, expected", [
    ("₹1,23,45,678.90", "12345678.90"), ("12.30 Dr", "-12.30"),
    ("1 234,56", "1234.56"), ("INR 200 Cr", "200"), ("−80", "-80"),
    ("25O.00", None), ("1I2", None), ("5%", None), ("1,2,3", None),
])
def test_money(raw, expected):
    assert parse_money(raw) == (Decimal(expected) if expected else None)


@pytest.mark.parametrize("amount, value, status", [
    ("999.00", 999, "Error"), ("25O.00", "25O.00", "Warning"),
    ("250.00 Dr", -250, "Error"), ("250.00", 250, "Passed"),
])
def test_first_entry(amount, value, status):
    rows = ROWS.copy()
    rows[2] = (*rows[2][:2], amount, "1,250.00")
    data = BytesIO()
    pdf = canvas.Canvas(data, pagesize=A4)
    _draw_page(pdf, rows, A4[1])
    pdf.save()
    output = convert_pdf("test.pdf", data.getvalue(), {"sheets": {"review": True}})
    wb = load_workbook(BytesIO(output["data"]))
    assert wb["Clean Data"]["C3"].value == value
    assert next(r[1] for r in wb["Validation"].values if r[0] == "Running balance chain") == status
    assert wb["Audit Trail"]["K3"].value == amount
    assert wb["Exceptions"].max_row == (1 if status == "Passed" else 2)
    assert wb["Monthly Summary"]["B2"].value == 3


@pytest.mark.parametrize("reverse", [False, True])
def test_split_columns(reverse):
    cols = ["date", "description", "debit", "credit", "balance"]
    records = [dict(zip(cols, row)) for row in [
        ("01/01/2026", "Opening balance", "", "", "100"),
        ("02/01/2026", "Rent", "50", "", "50"),
        ("03/01/2026", "Sale", "", "30", "80"),
        ("04/01/2026", "Closing balance", "", "", "80")]]
    if reverse:
        records.reverse()
    result = ExtractResult("bank_statement", 1, cols, records, [False]*4,
                           {key: i for i, key in enumerate(cols)}, 1, 1, 1, 0)
    assert _running_balance_check(result).status == "Passed"
    records[0 if reverse else -1]["balance"] = "79.99"
    assert _running_balance_check(result).status == "Error"


def test_month_first_detection():
    from app.converter.extract import parse_date
    assert parse_date("01/31/2026", "mdy").isoformat() == "2026-01-31"
    assert parse_date("31/01/2026", "mdy").isoformat() == "2026-01-31"


def test_letterhead_keeps_leading_zeros():
    from app.converter.letterhead import statement_header
    header = statement_header(["HDFC Bank", "A/C No: 0012345678", "IFSC: HDFC0001234"])
    assert header == {"Bank candidate":"HDFC","Account as printed":"0012345678","IFSC":"HDFC0001234"}


@pytest.mark.parametrize("name", ["Credit Card", "Credit", "Deposited", "Cr.", "Deposit Amt"])
def test_credit_headers(name):
    from app.converter.column_roles import classify_columns
    assert classify_columns(["Date", "Description", "Debit", name, "Balance"])["credit"] == 3


def test_source_precision_preserved():
    from app.converter.workbook_rows import _typed
    for value in ("1234567890123456.75", "1.2345"):
        assert _typed(value, False, True, "dmy") == (value, None)
