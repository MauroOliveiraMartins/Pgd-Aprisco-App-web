"""Backend API tests for Aprisco PGD."""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else "https://webapp-design-2.preview.emergentagent.com"
API = f"{BASE_URL}/api"

COORD_EMAIL = "coordenador@apriscozn.com"
COORD_PASS = "Aprisco@2026"
LIDER_EMAIL = "ana.lider@apriscozn.com"
LIDER_PASS = "Lider@2026"


@pytest.fixture(scope="session")
def coord_token():
    r = requests.post(f"{API}/auth/login", json={"email": COORD_EMAIL, "password": COORD_PASS})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def coord_headers(coord_token):
    return {"Authorization": f"Bearer {coord_token}"}


@pytest.fixture(scope="session")
def membro_token():
    # Register a fresh membro
    email = f"TEST_membro_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(f"{API}/auth/register", json={
        "name": "Test Membro", "email": email, "password": "Test@2026", "role": "membro"
    })
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


# ---------------------------- AUTH
def test_login_coord():
    r = requests.post(f"{API}/auth/login", json={"email": COORD_EMAIL, "password": COORD_PASS})
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["role"] == "coordenador"
    assert data["access_token"]


def test_login_lider():
    r = requests.post(f"{API}/auth/login", json={"email": LIDER_EMAIL, "password": LIDER_PASS})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "lider"


def test_login_bad_password():
    r = requests.post(f"{API}/auth/login", json={"email": COORD_EMAIL, "password": "wrong"})
    assert r.status_code == 401


def test_register_new_membro():
    email = f"TEST_reg_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(f"{API}/auth/register", json={
        "name": "Reg", "email": email, "password": "Test@2026", "role": "membro"
    })
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "membro"


def test_me(coord_headers):
    r = requests.get(f"{API}/auth/me", headers=coord_headers)
    assert r.status_code == 200
    assert r.json()["email"] == COORD_EMAIL


def test_me_unauthenticated():
    r = requests.get(f"{API}/auth/me")
    assert r.status_code == 401


# ---------------------------- PUBLIC
def test_public_groups():
    r = requests.get(f"{API}/groups?active_only=true")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list) and len(data) >= 1
    assert "leader_name" in data[0]
    assert "member_count" in data[0]


def test_public_contact():
    # get one group id
    groups = requests.get(f"{API}/groups").json()
    gid = groups[0]["id"]
    r = requests.post(f"{API}/contact", json={
        "name": "TEST_contact", "phone": "11999990000", "group_id": gid, "message": "quero participar"
    })
    assert r.status_code == 200
    assert r.json()["ok"] is True


# ---------------------------- DASHBOARD
def test_dashboard(coord_headers):
    r = requests.get(f"{API}/dashboard", headers=coord_headers)
    assert r.status_code == 200
    d = r.json()
    for key in ["active_groups", "total_members", "leaders", "avg_attendance_rate", "trend", "group_rates", "above_75"]:
        assert key in d
    assert d["active_groups"] >= 1
    assert isinstance(d["trend"], list)


# ---------------------------- GROUPS CRUD
def test_group_crud(coord_headers):
    # get a leader
    leaders = requests.get(f"{API}/users?role=lider", headers=coord_headers).json()
    leader_id = leaders[0]["id"]
    payload = {
        "name": "TEST_Group", "leader_id": leader_id, "day_of_week": "Sábado",
        "time": "18:00", "neighborhood": "Testbairro", "category": "Misto", "capacity": 10
    }
    r = requests.post(f"{API}/groups", json=payload, headers=coord_headers)
    assert r.status_code == 200, r.text
    g = r.json()
    gid = g["id"]
    assert g["name"] == "TEST_Group"
    assert g["leader_name"]

    # GET verifies persistence
    all_groups = requests.get(f"{API}/groups").json()
    assert any(x["id"] == gid for x in all_groups)

    # UPDATE
    payload["name"] = "TEST_Group_Updated"
    r = requests.put(f"{API}/groups/{gid}", json=payload, headers=coord_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "TEST_Group_Updated"

    # DELETE
    r = requests.delete(f"{API}/groups/{gid}", headers=coord_headers)
    assert r.status_code == 200


def test_group_role_enforcement(membro_token):
    hdr = {"Authorization": f"Bearer {membro_token}"}
    r = requests.post(f"{API}/groups", json={"name": "X"}, headers=hdr)
    assert r.status_code == 403


# ---------------------------- MEMBERS
def test_member_crud(coord_headers):
    groups = requests.get(f"{API}/groups").json()
    gid = groups[0]["id"]
    r = requests.post(f"{API}/members", json={
        "name": "TEST_Member", "phone": "11", "group_id": gid
    }, headers=coord_headers)
    assert r.status_code == 200
    mid = r.json()["id"]
    # Verify list
    ms = requests.get(f"{API}/members?group_id={gid}", headers=coord_headers).json()
    assert any(m["id"] == mid for m in ms)
    # Delete (soft)
    r = requests.delete(f"{API}/members/{mid}", headers=coord_headers)
    assert r.status_code == 200


# ---------------------------- ATTENDANCE
def test_attendance_create(coord_headers):
    groups = requests.get(f"{API}/groups").json()
    gid = groups[0]["id"]
    members = requests.get(f"{API}/members?group_id={gid}", headers=coord_headers).json()
    ids = [m["id"] for m in members[:2]]
    r = requests.post(f"{API}/attendance", json={
        "group_id": gid, "date": "2026-01-15", "present_member_ids": ids,
        "visitors_count": 1, "word_summary": "TEST word", "offering": 50.0
    }, headers=coord_headers)
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["group_id"] == gid
    # GET verify
    recs = requests.get(f"{API}/attendance?group_id={gid}", headers=coord_headers).json()
    assert any(x.get("word_summary") == "TEST word" for x in recs)


def test_attendance_membro_forbidden(membro_token):
    hdr = {"Authorization": f"Bearer {membro_token}"}
    r = requests.post(f"{API}/attendance", json={
        "group_id": "x", "date": "2026-01-01"
    }, headers=hdr)
    assert r.status_code == 403


# ---------------------------- EVENTS
def test_event_crud(coord_headers):
    r = requests.post(f"{API}/events", json={
        "title": "TEST_Event", "description": "desc", "date": "2026-02-01", "time": "20:00", "type": "reuniao"
    }, headers=coord_headers)
    assert r.status_code == 200
    eid = r.json()["id"]
    evs = requests.get(f"{API}/events").json()
    assert any(e["id"] == eid for e in evs)
    r = requests.delete(f"{API}/events/{eid}", headers=coord_headers)
    assert r.status_code == 200


def test_event_membro_forbidden(membro_token):
    hdr = {"Authorization": f"Bearer {membro_token}"}
    r = requests.post(f"{API}/events", json={"title": "x", "date": "2026-01-01"}, headers=hdr)
    assert r.status_code == 403


# ---------------------------- CONTACTS list
def test_list_contacts(coord_headers):
    r = requests.get(f"{API}/contacts", headers=coord_headers)
    assert r.status_code == 200
    assert isinstance(r.json(), list)
