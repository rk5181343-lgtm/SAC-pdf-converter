import json
import pytest
from werkzeug.security import generate_password_hash
from test_api import _upload, _run_until_done
from app.server import create_app


@pytest.mark.parametrize("role, status", [("staff", 403), ("manager", 404), ("admin", 404)])
def test_login(client, monkeypatch, role, status):
    monkeypatch.setenv("SAC_USERS", json.dumps({"account": {
        "hash": generate_password_hash("testing"), "role": role}}))
    monkeypatch.setenv("SAC_SESSION_SECRET", "x"*40)
    browser = create_app().test_client()
    assert browser.get("/api/library").status_code == 401
    assert browser.get("/").status_code == 302
    assert browser.post("/login", data={"username":"account", "password":"bad"}).status_code == 401
    assert browser.post("/login", data={"username":"account", "password":"testing"}).status_code == 302
    assert browser.get("/api/library").status_code == 200
    assert browser.delete("/api/batches/missing").status_code == status
    assert browser.post("/logout").status_code == 302
    assert browser.get("/api/library").status_code == 401


def test_review_csv(client, statement_pdf):
    batch = _upload(client, statement_pdf).json["batch"]
    url = "/api/batches/" + batch["id"]
    job = client.post(url + "/run", json={"tool":"pdf-to-excel", "options":{"review":True}}).json["job"]
    assert _run_until_done(client, job["id"])["status"] == "done"
    docs = client.get(url).json["batch"]["documents"]
    doc = next(d for d in docs if d["kind"] == "output")
    prefix = "/api/documents/" + doc["id"] + "/export/"
    assert b"Invoice 1042" in client.get(prefix + "csv").data
    assert client.get(prefix + "review").json["rows"][1][5] == 1250
    assert client.get(prefix + "csv").headers["Cache-Control"] == "private, no-store"
    assert client.post("/api/library/clear", headers={"Sec-Fetch-Site":"cross-site"}).status_code == 403
