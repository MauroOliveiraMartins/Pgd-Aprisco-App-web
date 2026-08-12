"""Iteration 2 tests: Reports, Certificates, Surveys."""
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
    email = f"TEST_iter2_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(f"{API}/auth/register", json={
        "name": "M", "email": email, "password": "T@2026", "role": "membro"
    })
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# --- REPORTS ---
def test_report_data_coord(coord_headers):
    r = requests.get(f"{API}/reports/monthly/data", params={"month": "2026-08"}, headers=coord_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ["active_groups", "total_members", "avg_rate", "total_meetings",
              "total_visitors", "total_offering", "per_group", "above_75"]:
        assert k in d
    assert isinstance(d["per_group"], list)


def test_report_data_lider_allowed(lider_headers):
    r = requests.get(f"{API}/reports/monthly/data", params={"month": "2026-08"}, headers=lider_headers)
    assert r.status_code == 200


def test_report_data_membro_forbidden(membro_headers):
    r = requests.get(f"{API}/reports/monthly/data", params={"month": "2026-08"}, headers=membro_headers)
    assert r.status_code == 403


def test_report_data_unauth():
    r = requests.get(f"{API}/reports/monthly/data", params={"month": "2026-08"})
    assert r.status_code == 401


def test_report_pdf(coord_headers):
    r = requests.get(f"{API}/reports/monthly/pdf", params={"month": "2026-08"}, headers=coord_headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content[:4] == b"%PDF"
    assert len(r.content) > 1000


# --- CERTIFICATES ---
def test_certificates_list(coord_headers):
    r = requests.get(f"{API}/certificates", params={"quarter": "2026-Q3", "threshold": 75}, headers=coord_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["quarter"] == "2026-Q3"
    assert d["threshold"] == 75
    assert isinstance(d["eligible"], list)
    assert "total_evaluated" in d
    if d["eligible"]:
        m = d["eligible"][0]
        assert m["rate"] >= 75
        assert "member_id" in m and "name" in m and "group_name" in m


def test_certificates_membro_forbidden(membro_headers):
    r = requests.get(f"{API}/certificates", params={"quarter": "2026-Q3"}, headers=membro_headers)
    assert r.status_code == 403


def test_certificate_pdf(coord_headers):
    r = requests.get(f"{API}/certificates", params={"quarter": "2026-Q3", "threshold": 50}, headers=coord_headers)
    eligible = r.json()["eligible"]
    if not eligible:
        pytest.skip("No eligible members to generate certificate")
    mid = eligible[0]["member_id"]
    r = requests.get(f"{API}/certificates/pdf", params={"member_id": mid, "quarter": "2026-Q3"}, headers=coord_headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content[:4] == b"%PDF"


def test_certificate_pdf_bad_id(coord_headers):
    r = requests.get(f"{API}/certificates/pdf",
                     params={"member_id": "000000000000000000000000", "quarter": "2026-Q3"},
                     headers=coord_headers)
    assert r.status_code == 404


# --- SURVEYS ---
def test_survey_post_public_and_appears_in_list(coord_headers):
    marker = f"TEST_survey_{uuid.uuid4().hex[:8]}"
    body = {
        "respondent_type": "lider", "name": marker, "group_id": None,
        "satisfaction": 5, "engagement": 4, "would_recommend": True,
        "comments": "muito bom", "quarter": "2026-Q3",
    }
    r = requests.post(f"{API}/surveys", json=body)  # no auth
    assert r.status_code == 200
    assert r.json()["ok"] is True

    # aggregate
    r = requests.get(f"{API}/surveys", params={"quarter": "2026-Q3"}, headers=coord_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["aggregate"]["count"] >= 1
    assert 0 <= d["aggregate"]["avg_satisfaction"] <= 5
    assert 0 <= d["aggregate"]["recommend_pct"] <= 100
    assert any(x.get("name") == marker for x in d["responses"])


def test_surveys_list_membro_forbidden(membro_headers):
    r = requests.get(f"{API}/surveys", params={"quarter": "2026-Q3"}, headers=membro_headers)
    assert r.status_code == 403


def test_surveys_list_unauth():
    r = requests.get(f"{API}/surveys", params={"quarter": "2026-Q3"})
    assert r.status_code == 401
