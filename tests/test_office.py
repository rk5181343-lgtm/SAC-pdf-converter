from app.server import app


def test_public_converter():
    browser = app.test_client()
    page = browser.get("/")
    assert page.status_code == 200
    assert b"One sheet per page" in page.data
    assert b"<!--BUNDLE-->" not in page.data
    assert "connect-src 'none'" in page.headers["Content-Security-Policy"]
    offline = browser.get("/office-offline")
    assert offline.data == page.data
    assert "attachment" in offline.headers["Content-Disposition"]
    assert browser.get("/api/health").json["uploads"] is False


def test_legacy_data_endpoints_inaccessible():
    browser = app.test_client()
    for path in ("/api/library", "/api/batches", "/api/documents/example/download", "/assets/index.html"):
        assert browser.get(path).status_code == 404
    assert browser.post("/api/uploads").status_code == 404
