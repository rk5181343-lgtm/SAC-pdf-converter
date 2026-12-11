"""A locked statement must ask for its password and then convert.

The browser asks for the page count and the thumbnails before the run, and it
sends the password with those requests. When one of them dropped the password
the prompt came back, so a finished conversion still sat behind a "locked" box.
"""
from __future__ import annotations

import io

from pypdf import PdfReader, PdfWriter

PASSWORD = "9335013"


def _locked(pdf: bytes, password: str = PASSWORD) -> bytes:
    reader = PdfReader(io.BytesIO(pdf))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(user_password=password, owner_password="owner-pass", algorithm="AES-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _upload(client, data: bytes, name: str = "locked.pdf") -> dict:
    response = client.post(
        "/api/uploads",
        data={"files": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["batch"]


def _run(client, batch_id: str, password: str) -> dict:
    response = client.post(
        f"/api/batches/{batch_id}/run",
        json={"tool": "pdf-to-excel", "options": {"unlock_password": password, "combine": True}},
    )
    assert response.status_code == 202, response.get_json()
    job = response.get_json()["job"]
    for _ in range(30):
        job = client.post(f"/api/jobs/{job['id']}/advance").get_json()["job"]
        if job["status"] in {"done", "failed"}:
            return job
    return job


def test_page_count_needs_the_password_and_accepts_it(client, statement_pdf):
    batch = _upload(client, _locked(statement_pdf))
    doc_id = batch["documents"][0]["id"]

    refused = client.get(f"/api/documents/{doc_id}/pages")
    assert refused.status_code == 401
    assert refused.get_json()["code"] == "password_required"

    opened = client.get(f"/api/documents/{doc_id}/pages", query_string={"password": PASSWORD})
    assert opened.status_code == 200, opened.get_json()
    assert opened.get_json()["pages"] == 1

    thumbnail = client.get(f"/api/documents/{doc_id}/thumb/1", query_string={"password": PASSWORD})
    assert thumbnail.status_code == 200
    assert thumbnail.mimetype == "image/png"


def test_a_locked_pdf_converts_once_the_password_is_given(client, statement_pdf):
    batch = _upload(client, _locked(statement_pdf))

    without = _run(client, batch["id"], "")
    assert without["password_required"] is True
    assert not without["outputs"]

    with_password = _run(client, batch["id"], PASSWORD)
    assert with_password["status"] == "done", with_password
    assert with_password["errors"] == []
    assert [item["filename"] for item in with_password["outputs"]] == ["locked.xlsx"]


def test_a_wrong_password_keeps_asking(client, statement_pdf):
    batch = _upload(client, _locked(statement_pdf, password="another"))

    job = _run(client, batch["id"], "not-the-password")

    assert job["password_required"] is True
    assert "did not open" in job["password_message"]
