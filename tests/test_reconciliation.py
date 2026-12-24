from datetime import date
from openpyxl import load_workbook
import pytest
from app.reconciliation import read_ledger, reconcile, report_file


def test_conservative_suggestions():
    ledger = read_ledger(b"Date,Amount,Reference\n01/01/2026,-100,=1+1\n02/01/2026,200,ref\n")
    row = [2, 1, date(2026, 1, 1), -100, 10, 10, 0, "Agrees"]
    other = [3, 1, date(2026, 1, 3), 200, 210, 210, 0, "Agrees"]
    assert reconcile([row, row], ledger, 0)[0][0] == "Ambiguous"
    assert reconcile([row], ledger * 2, 0)[0][0] == "Ambiguous"
    assert reconcile([other], ledger, 0)[0][0] == "Bank only"
    result = reconcile([row, other], ledger, 1)
    assert [r[0] for r in result] == ["Suggested", "Review date"]
    assert load_workbook(report_file(result))["Reconciliation"]["J2"].data_type == "s"
    row[7] = "Check amount"
    assert reconcile([row], ledger, 1)[0][0] == "Check statement"


@pytest.mark.parametrize("data", [b"", b"Date,Amount", b"Date,Amount\n01/02/26,1O0", b"Date,Amount\nabc,55"])
def test_ledger_rejects_invalid_records(data):
    with pytest.raises(ValueError):
        read_ledger(data)
