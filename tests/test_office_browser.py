"""Optional offline browser regression. Requires Playwright and Chromium."""
from pathlib import Path
import shutil

import pytest
from openpyxl import load_workbook


def test_browser_export_offline(tmp_path, two_page_statement_pdf):
    playwright = pytest.importorskip("playwright.sync_api")
    chromium = shutil.which("chromium")
    if not chromium:
        pytest.skip("Chromium not installed")
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=chromium)
        page = browser.new_page()
        page.context.set_offline(True)
        requests = []
        page.on("request", lambda req: requests.append(req.url) if req.url.startswith("http") else None)
        html = Path(__file__).resolve().parents[1] / "app/static/SAC-Offline.html"
        page.set_content(html.read_text())
        page.locator("#file").set_input_files({
            "name":"statement.pdf","mimeType":"application/pdf","buffer":two_page_statement_pdf})
        for separate in (False, True):
            page.locator("#split").set_checked(separate)
            page.locator("#convert").click()
            with page.expect_download() as downloaded:
                page.locator("#save").click()
            dest = tmp_path / f"result-{separate}.xlsx"
            downloaded.value.save_as(dest)
            book = load_workbook(dest)
            assert len(book.worksheets) == (2 if separate else 1)
            assert book.active.max_column == 4
            assert book.active.max_row == (5 if separate else 9)
            assert book.active["C3"].value == 250
            assert book.active["D5"].value == 1134.5
            assert book.active["A3"].is_date
        assert not requests
        browser.close()


def test_merged_transaction_cells(tmp_path):
    import io
    from reportlab.pdfgen.canvas import Canvas
    from openpyxl import Workbook
    playwright = pytest.importorskip("playwright.sync_api")
    chromium = shutil.which("chromium")
    if not chromium:
        pytest.skip("Chromium not installed")
    buf = io.BytesIO()
    pdf = Canvas(buf)
    for x, title in zip([30,110,350,430,510], ["Date","Transaction","Debit","Credit","Balance"]):
        pdf.drawString(x,760,title)
    pdf.drawString(30,730,"28/02/2026UPI Transfer")
    pdf.drawString(110,713,"Reference 00067")
    pdf.drawString(350,730,"100.25")
    pdf.drawString(510,730,"899.75")
    pdf.drawString(30,680,"01/03/2026 Salary")
    pdf.drawString(430,680,"300.25")
    pdf.drawString(510,680,"1200.00")
    pdf.save()
    xls = Workbook()
    xls.active.append(["Date Description","Debit","Credit","Balance"])
    xls.active.append(["28/02/2026 UPI Transfer Reference 00067",100.25,None,899.75])
    xls.active.append(["01/03/2026 Salary",None,300.25,1200])
    excel = io.BytesIO()
    xls.save(excel)
    csv = (b'Date,Description,Debit,Credit,Balance\n'
           b'28/02/2026 UPI Transfer Reference 00067,,100.25,,899.75\n'
           b'01/03/2026 Salary,,,300.25,1200.00')
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=chromium)
        page = browser.new_page()
        page.context.set_offline(True)
        page.set_content((Path(__file__).resolve().parents[1]/"app/static/SAC-Offline.html").read_text())
        for ext, data in [("pdf",buf.getvalue()),("xlsx",excel.getvalue()),("csv",csv)]:
            page.locator("#file").set_input_files({"name":"joined."+ext,
                "mimeType":"application/octet-stream","buffer":data})
            page.locator("#convert").click()
            page.locator("#convert:enabled").wait_for(state="attached")
            print(ext, page.locator("#status").inner_text(), page.locator("#preview").inner_text())
            with page.expect_download() as download:
                page.locator("#save").click()
            target = tmp_path / (ext+"-clean.xlsx")
            download.value.save_as(target)
            book = load_workbook(target)
            assert len(book.sheetnames)==1
            assert book.active.max_row==3
            assert book.active["A2"].value.isoformat()[:10]=="2026-02-28"
            assert list(book.active.values)[1][1:]==("UPI Transfer Reference 00067",100.25,None,899.75)
            assert list(book.active.values)[2][1:]==("Salary",None,300.25,1200)
        browser.close()
