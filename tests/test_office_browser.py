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


def test_right_aligned_amounts(tmp_path):
    import io
    from reportlab.pdfgen.canvas import Canvas
    playwright = pytest.importorskip("playwright.sync_api")
    chromium = shutil.which("chromium")
    if not chromium:
        pytest.skip("Chromium not installed")
    buf = io.BytesIO()
    pdf = Canvas(buf)
    pdf.setFont("Helvetica", 10)
    pdf.drawString(25,760,"Date")
    pdf.drawString(110,760,"Description")
    for x, title in zip((340,445,555), ("Debit","Credit","Balance")):
        pdf.drawRightString(x,760,title)
    for i, (desc, debit, credit, bal) in enumerate([
        ("Opening balance","","","10,000.00"),
        ("Salary","","1,23,456.78","1,33,456.78"),
        ("Rent","15,000.00","","1,18,456.78"),
        ("Transfer","","9.00","1,18,465.78"),
        ("Fees","20.00","","1,18,445.78"),
    ]):
        y=730-i*24
        pdf.drawString(25,y,f"{24+i}/02/2026")
        pdf.drawString(110,y,desc)
        for x, val in zip((340,445,555),(debit,credit,bal)):
            if val:
                pdf.drawRightString(x,y,val)
    pdf.save()
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=chromium)
        page = browser.new_page()
        page.context.set_offline(True)
        page.set_content((Path(__file__).resolve().parents[1]/"app/static/SAC-Offline.html").read_text())
        page.locator("#file").set_input_files({"name":"amounts.pdf",
            "mimeType":"application/pdf","buffer":buf.getvalue()})
        page.locator("#convert").click()
        with page.expect_download() as download:
            page.locator("#save").click()
        target = tmp_path / "amounts.xlsx"
        download.value.save_as(target)
        book = load_workbook(target)
        assert [row[2:] for row in list(book.active.values)[1:]] == [
            (None,None,10000), (None,123456.78,133456.78),
            (15000,None,118456.78), (None,9,118465.78), (20,None,118445.78)]
        assert book.active["D5"].number_format.startswith("#,##0.00")
        assert book.active["D5"].fill.patternType is None
        csv = (b"Date,Description,Amount,Balance\n"
               b"25/02/2026,Opening balance,,1000.00\n"
               b'26/02/2026,Rent,"(250.00)",750.00\n'
               b"27/02/2026,Fees,20.00 Dr,731.00\n"
               b"28/02/2026,Refund,1O0.00,831.00\n")
        page.locator("#file").set_input_files({"name":"review.csv",
            "mimeType":"text/csv","buffer":csv})
        page.locator("#convert").click()
        with page.expect_download() as download:
            page.locator("#save").click()
        result=tmp_path/"review.xlsx"
        download.value.save_as(result)
        sheet=load_workbook(result).active
        assert sheet["C3"].value == -250 and sheet["C3"].fill.patternType is None
        assert sheet["C4"].value == -20 and sheet["D4"].value == 731
        assert sheet["D4"].fill.patternType == "solid"
        assert sheet["C5"].value == "1O0.00" and sheet["C5"].fill.patternType == "solid"
        assert "row 4" in page.locator("#status").inner_text()
        browser.close()
