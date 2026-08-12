"""Iteration 3 tests: threshold slider, batch certificate PDF, surveys by_group, input validation."""
import os
import uuid
import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0]).rstrip("/")
API = f"{BASE_URL}/api"

COORD = {"email": "coordenador@apriscozn.com", "password": "Aprisco@2026"}
LIDER = {"email": "ana.lider@apriscozn.com", "password": "Lider@2026"}


@pytest.fixture(scope="session")
def coord_headers():
    r = requests.post(f"{API}/auth/login", json=COORD)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def lider_headers():
    r = requests.post(f"{API}/auth/login", json=LIDER)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def membro_headers():
    email = f"TEST_iter3_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(f"{API}/auth/register", json={
        "name": "M", "email": email, "password": "T@2026", "role": "membro"
    })
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# --- Threshold param on /certificates ---
def test_certificates_threshold_changes_eligible_count(coord_headers):
    r50 = requests.get(f"{API}/certificates", params={"quarter": "2026-Q3", "threshold": 50}, headers=coord_headers)
    r90 = requests.get(f"{API}/certificates", params={"quarter": "2026-Q3", "threshold": 90}, headers=coord_headers)
    assert r50.status_code == 200 and r90.status_code == 200
    d50, d90 = r50.json(), r90.json()
    assert d50["threshold"] == 50 and d90["threshold"] == 90
    assert len(d50["eligible"]) >= len(d90["eligible"]), "lower threshold should yield >= eligible count"
    for m in d90["eligible"]:
        assert m["rate"] >= 90


# --- Batch certificate PDF ---
def test_certificates_pdf_all_returns_pdf(coord_headers):
    r = requests.get(f"{API}/certificates/pdf/all",
                     params={"quarter": "2026-Q3", "threshold": 75}, headers=coord_headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content[:4] == b"%PDF"
    assert len(r.content) > 1500


def test_certificates_pdf_all_empty_returns_404(coord_headers):
    # Use a quarter guaranteed to have no attendance data (far future)
    r = requests.get(f"{API}/certificates/pdf/all",
                     params={"quarter": "2099-Q1", "threshold": 75}, headers=coord_headers)
    assert r.status_code == 404


def test_certificates_pdf_all_lider_allowed(lider_headers):
    r = requests.get(f"{API}/certificates/pdf/all",
                     params={"quarter": "2026-Q3", "threshold": 75}, headers=lider_headers)
    assert r.status_code in (200, 404)


def test_certificates_pdf_all_membro_forbidden(membro_headers):
    r = requests.get(f"{API}/certificates/pdf/all",
                     params={"quarter": "2026-Q3", "threshold": 75}, headers=membro_headers)
    assert r.status_code == 403


def test_certificates_pdf_all_unauth():
    r = requests.get(f"{API}/certificates/pdf/all",
                     params={"quarter": "2026-Q3", "threshold": 75})
    assert r.status_code == 401


# --- Surveys by_group breakdown ---
def test_surveys_by_group_present(coord_headers):
    # find a real group id
    gr = requests.get(f"{API}/groups", headers=coord_headers)
    assert gr.status_code == 200
    groups = gr.json()
    assert len(groups) > 0
    gid = groups[0]["id"] if "id" in groups[0] else groups[0].get("_id")
    gname = groups[0]["name"]

    marker = f"TEST_it3_{uuid.uuid4().hex[:6]}"
    body = {
        "respondent_type": "membro", "name": marker, "group_id": gid,
        "satisfaction": 4, "engagement": 5, "would_recommend": True,
        "comments": "iter3", "quarter": "2026-Q3",
    }
    r = requests.post(f"{API}/surveys", json=body)
    assert r.status_code == 200

    r = requests.get(f"{API}/surveys", params={"quarter": "2026-Q3"}, headers=coord_headers)
    assert r.status_code == 200
    d = r.json()
    assert "by_group" in d and isinstance(d["by_group"], list)
    assert len(d["by_group"]) > 0
    # find bucket matching our group
    match = [b for b in d["by_group"] if b.get("group_id") == gid]
    assert len(match) >= 1, f"expected group {gname} ({gid}) in by_group buckets: {d['by_group']}"
    b = match[0]
    for k in ["group_name", "count", "avg_satisfaction", "avg_engagement", "recommend_pct"]:
        assert k in b
    assert b["count"] >= 1
    assert 0 <= b["avg_satisfaction"] <= 5
    assert 0 <= b["recommend_pct"] <= 100


# --- Input validation ---
def test_survey_satisfaction_zero_returns_422():
    body = {
        "respondent_type": "membro", "name": "TEST_bad", "group_id": None,
        "satisfaction": 0, "engagement": 3, "would_recommend": True,
        "comments": "", "quarter": "2026-Q3",
    }
    r = requests.post(f"{API}/surveys", json=body)
    assert r.status_code == 422


def test_survey_engagement_out_of_range_returns_422():
    body = {
        "respondent_type": "membro", "name": "TEST_bad", "group_id": None,
        "satisfaction": 3, "engagement": 6, "would_recommend": True,
        "comments": "", "quarter": "2026-Q3",
    }
    r = requests.post(f"{API}/surveys", json=body)
    assert r.status_code == 422


def test_reports_bad_month_returns_400(coord_headers):
    r = requests.get(f"{API}/reports/monthly/data", params={"month": "bad"}, headers=coord_headers)
    assert r.status_code == 400
    r2 = requests.get(f"{API}/reports/monthly/data", params={"month": "2026-13"}, headers=coord_headers)
    assert r2.status_code == 400


def test_certificates_bad_quarter_returns_400(coord_headers):
    r = requests.get(f"{API}/certificates", params={"quarter": "bad"}, headers=coord_headers)
    assert r.status_code == 400
    r2 = requests.get(f"{API}/certificates", params={"quarter": "2026-Q9"}, headers=coord_headers)
    assert r2.status_code == 400


# --- Regression: individual certificate PDF still works ---
def test_individual_certificate_pdf_still_works(coord_headers):
    r = requests.get(f"{API}/certificates", params={"quarter": "2026-Q3", "threshold": 50}, headers=coord_headers)
    eligible = r.json()["eligible"]
    if not eligible:
        pytest.skip("no eligible")
    mid = eligible[0]["member_id"]
    r = requests.get(f"{API}/certificates/pdf",
                     params={"member_id": mid, "quarter": "2026-Q3"}, headers=coord_headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content[:4] == b"%PDF"
