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
