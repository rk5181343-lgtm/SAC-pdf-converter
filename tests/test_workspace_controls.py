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


def test_retention_preview_and_active_jobs(client):
    from app import library
    from app.db import get_db
    old, active, recent = [library.create_batch("upload")["id"] for _ in range(3)]
    get_db().execute("UPDATE batches SET updated_at='2000-01-01' WHERE id IN (?,?)", (old, active))
    get_db().execute("UPDATE batches SET status='queued' WHERE id=?", (active,))
    cli = client.application.test_cli_runner()
    assert cli.invoke(args=["expire-batches"]).exit_code == 0
    assert library.get_batch(old)
    assert cli.invoke(args=["expire-batches", "--apply"]).exit_code == 0
    assert not library.get_batch(old)
    assert library.get_batch(active) and library.get_batch(recent)


def test_worker_processes_after_upload(client, statement_pdf, monkeypatch):
    from app import settings
    from app.worker import claim
    monkeypatch.setattr(settings, "worker_mode", True)
    batch = _upload(client, statement_pdf).json["batch"]
    run = client.post("/api/batches/" + batch["id"] + "/run", json={"tool":"pdf-to-excel"})
    job = run.json["job"]
    assert job["mode"] == "worker"
    url = "/api/jobs/" + job["id"]
    assert client.post(url + "/advance").status_code == 409
    assert claim() == job["id"]
    assert claim() is None
    result = client.application.test_cli_runner().invoke(
        args=["job-worker", "--resume", job["id"], "--once"])
    assert result.exit_code == 0
    assert client.get(url).json["job"]["status"] == "done"


def test_client_isolation(client, monkeypatch, statement_pdf):
    hash_value = generate_password_hash("testing")
    monkeypatch.setenv("SAC_USERS", json.dumps({
        "multi": {"role":"admin", "hash":hash_value, "clients":["A","B"]},
        "other": {"role":"manager", "hash":hash_value, "clients":["B"]}}))
    monkeypatch.setenv("SAC_SESSION_SECRET", "x"*40)
    app = create_app()
    first, second = app.test_client(), app.test_client()
    for browser, name in ((first, "multi"), (second, "other")):
        browser.post("/login", data={"username":name, "password":"testing"})
    batch = _upload(first, statement_pdf).json["batch"]
    url = "/api/batches/" + batch["id"]
    job = first.post(url + "/run", json={"tool":"pdf-to-excel"}).json["job"]
    download = batch["documents"][0]["download_url"]
    assert first.get(download).status_code == 200
    assert second.post("/workspace", data={"client":"A"}).status_code == 403
    for browser in (second, client):
        assert browser.get("/api/library").json["stats"]["documents"] == 0
        assert browser.get(download).status_code == 404
        assert browser.delete(url).status_code == 404
        assert browser.get("/api/jobs/" + job["id"]).status_code == 404
    assert first.post("/workspace", data={"client":"B"}).status_code == 302
    assert first.get(url).status_code == 404
    assert first.post("/api/uploads", headers={"X-SAC-Client":"A"}).status_code == 409
    assert first.post("/workspace", data={"client":"A"}).status_code == 302
    assert first.get(url).status_code == 200


def test_decision_copy_preserves_source(client, statement_pdf):
    from io import BytesIO
    from openpyxl import load_workbook
    batch = _upload(client, statement_pdf).json["batch"]
    url = "/api/batches/" + batch["id"]
    job = client.post(url + "/run", json={"tool":"pdf-to-excel","options":{"review":True}}).json["job"]
    _run_until_done(client, job["id"])
    doc = next(d for d in client.get(url).json["batch"]["documents"] if d["kind"]=="output")
    path = doc["download_url"].replace("/download","/decisions")
    assert client.post(path, json={"3":{"movement":"25O", "note":"Test"}}).status_code == 400
    response = client.post(path, json={"3":{"movement":"200", "note":"=test"}})
    sheet = load_workbook(BytesIO(response.data)).active
    assert sheet["D3"].value == 200 and sheet["L3"].value == 250
    assert sheet["G3"].value == 50 and sheet["J3"].data_type == "s"
    assert load_workbook(BytesIO(client.get(doc["download_url"]).data))["Clean Data"]["C3"].value == 250


def test_partial_failure_visible(client, statement_pdf, monkeypatch):
    from app.converter import pipeline
    batch = _upload(client, statement_pdf).json["batch"]
    original = pipeline.convert_batch

    def partially_failed(files, options):
        return original(files + [{"filename":"broken.pdf", "data":b"invalid"}], options)

    monkeypatch.setattr(pipeline, "convert_batch", partially_failed)
    job = client.post("/api/batches/" + batch["id"] + "/run", json={"tool":"pdf-to-excel"}).json["job"]
    result = _run_until_done(client, job["id"])
    assert result["outputs"] and "broken.pdf" in result["errors"][0]["message"]


@pytest.mark.parametrize("filename", ["bad.pdf", "bad.png", "bad.jpg"])
def test_upload_rejects_wrong_content(client, filename):
    assert _upload(client, b"plain text", filename).status_code == 400


def test_image_upload_after_verification(client):
    from PIL import Image
    import io
    data = io.BytesIO()
    Image.new("RGB", (50, 40)).save(data, "PNG")
    assert _upload(client, data.getvalue(), "photo.png").status_code == 201
