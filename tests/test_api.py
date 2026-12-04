"""HTTP smoke test. Skipped where FastAPI isn't installed; runs after `pip install -r requirements.txt`."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_fit_endpoint_with_sample():
    client = TestClient(app)
    sample = client.get("/sample").json()
    r = client.post("/fit", json={"resume": sample["resume"], "job": sample["job"]})
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] in {"strong", "good", "stretch", "not_eligible"}
    assert all(reason["evidence"] in sample["job"]["description"] for reason in body["reasons"])


def test_demo_page_and_health():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/health").json()["ok"] is True
