"""Iteration 4 tests: Prayer Requests, Ranking, Meta Global (settings), Group Photo Upload"""
import os
import io
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"

COORD = {"email": "coordenador@apriscozn.com", "password": "Aprisco@2026"}
LIDER = {"email": "ana.lider@apriscozn.com", "password": "Lider@2026"}


@pytest.fixture(scope="module")
def coord_token():
    r = requests.post(f"{API}/auth/login", json=COORD, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def lider_token():
    r = requests.post(f"{API}/auth/login", json=LIDER, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


# --------- PRAYERS ---------
class TestPrayers:
    def test_public_list_only_publico(self):
        r = requests.get(f"{API}/prayers/public", timeout=15)
        assert r.status_code == 200
        arr = r.json()
        assert isinstance(arr, list)
        for p in arr:
            assert p["visibility"] == "publico"

    def test_create_public_prayer_appears_in_public(self):
        r = requests.post(f"{API}/prayers", json={
            "name": "TEST_iter4 Pub", "request": "Oração TEST_iter4", "visibility": "publico"
        }, timeout=15)
        assert r.status_code == 200, r.text
        pid = r.json()["id"]
        assert r.json()["status"] == "novo"
        assert r.json()["prayer_count"] == 0
        # confirm in public list
        pub = requests.get(f"{API}/prayers/public", timeout=15).json()
        assert any(p["id"] == pid for p in pub)

    def test_create_confidencial_hidden_from_public(self):
        r = requests.post(f"{API}/prayers", json={
            "name": "TEST_iter4 Conf", "request": "Confidencial TEST_iter4", "visibility": "confidencial"
        }, timeout=15)
        assert r.status_code == 200
        pid = r.json()["id"]
        pub = requests.get(f"{API}/prayers/public", timeout=15).json()
        assert not any(p["id"] == pid for p in pub)

    def test_empty_name_blocked(self):
        r = requests.post(f"{API}/prayers", json={
            "name": "", "request": "sem nome", "visibility": "publico"
        }, timeout=15)
        assert r.status_code == 422

    def test_empty_request_blocked(self):
        r = requests.post(f"{API}/prayers", json={
            "name": "Alguem", "request": "", "visibility": "publico"
        }, timeout=15)
        assert r.status_code == 422

    def test_pray_button_increments(self):
        r = requests.post(f"{API}/prayers", json={
            "name": "TEST_iter4 Pray", "request": "Contador", "visibility": "publico"
        }, timeout=15)
        pid = r.json()["id"]
        r1 = requests.post(f"{API}/prayers/{pid}/pray", timeout=15)
        assert r1.status_code == 200
        assert r1.json()["prayer_count"] == 1
        r2 = requests.post(f"{API}/prayers/{pid}/pray", timeout=15)
        assert r2.json()["prayer_count"] == 2

    def test_pray_invalid_id_404(self):
        r = requests.post(f"{API}/prayers/000000000000000000000000/pray", timeout=15)
        assert r.status_code == 404

    def test_list_prayers_requires_role(self, lider_token):
        r = requests.get(f"{API}/prayers", timeout=15)
        assert r.status_code == 401
        r2 = requests.get(f"{API}/prayers", headers=_h(lider_token), timeout=15)
        assert r2.status_code == 200
        assert isinstance(r2.json(), list)
        # includes confidencial
        assert any(p.get("visibility") == "confidencial" for p in r2.json())

    def test_list_prayers_status_filter(self, coord_token):
        r = requests.get(f"{API}/prayers?status=novo", headers=_h(coord_token), timeout=15)
        assert r.status_code == 200
        for p in r.json():
            assert p["status"] == "novo"

    def test_status_advance_cycle(self, coord_token):
        # create then cycle novo->orando->respondido
        r = requests.post(f"{API}/prayers", json={
            "name": "TEST_iter4 Cycle", "request": "Advance", "visibility": "publico"
        }, timeout=15)
        pid = r.json()["id"]
        for st in ("orando", "respondido"):
            r2 = requests.patch(f"{API}/prayers/{pid}/status", json={"status": st},
                                headers=_h(coord_token), timeout=15)
            assert r2.status_code == 200
        # verify persisted
        got = requests.get(f"{API}/prayers?status=respondido", headers=_h(coord_token), timeout=15).json()
        assert any(p["id"] == pid for p in got)

    def test_status_role_forbidden(self):
        r = requests.patch(f"{API}/prayers/aaaaaaaaaaaaaaaaaaaaaaaa/status", json={"status": "orando"}, timeout=15)
        assert r.status_code == 401

    def test_status_invalid_value(self, coord_token):
        # first pick an existing prayer
        got = requests.get(f"{API}/prayers", headers=_h(coord_token), timeout=15).json()
        assert got
        pid = got[0]["id"]
        r = requests.patch(f"{API}/prayers/{pid}/status", json={"status": "foobar"},
                           headers=_h(coord_token), timeout=15)
        assert r.status_code == 400


# --------- RANKING ---------
class TestRanking:
    def test_ranking_shape_and_sort(self, coord_token):
        r = requests.get(f"{API}/ranking", headers=_h(coord_token), timeout=20)
        assert r.status_code == 200
        arr = r.json()
        assert isinstance(arr, list) and len(arr) > 0
        for row in arr:
            for k in ("name", "leader", "rate", "satisfaction", "score", "group_id"):
                assert k in row
            # verify formula
            expected = round(row["rate"] * 0.7 + (row["satisfaction"] / 5 * 100) * 0.3)
            assert row["score"] == expected
        scores = [row["score"] for row in arr]
        assert scores == sorted(scores, reverse=True)

    def test_ranking_requires_auth(self):
        r = requests.get(f"{API}/ranking", timeout=15)
        assert r.status_code == 401


# --------- SETTINGS / META GLOBAL ---------
class TestSettings:
    def test_get_settings(self, lider_token):
        r = requests.get(f"{API}/settings", headers=_h(lider_token), timeout=15)
        assert r.status_code == 200
        assert "attendance_goal" in r.json()

    def test_put_settings_requires_coord(self, lider_token):
        r = requests.put(f"{API}/settings", json={"attendance_goal": 80},
                         headers=_h(lider_token), timeout=15)
        assert r.status_code == 403

    def test_put_settings_validation(self, coord_token):
        r = requests.put(f"{API}/settings", json={"attendance_goal": 30},
                         headers=_h(coord_token), timeout=15)
        assert r.status_code == 422
        r2 = requests.put(f"{API}/settings", json={"attendance_goal": 120},
                          headers=_h(coord_token), timeout=15)
        assert r2.status_code == 422

    def test_put_and_dashboard_reflects_goal(self, coord_token):
        # set 85
        r = requests.put(f"{API}/settings", json={"attendance_goal": 85},
                         headers=_h(coord_token), timeout=15)
        assert r.status_code == 200
        assert r.json()["attendance_goal"] == 85
        d = requests.get(f"{API}/dashboard", headers=_h(coord_token), timeout=15).json()
        assert d["goal"] == 85
        for g in d["above_75"]:
            assert g["rate"] >= 85
        # restore to 75
        requests.put(f"{API}/settings", json={"attendance_goal": 75},
                     headers=_h(coord_token), timeout=15)


# --------- GROUP PHOTO ---------
def _png_bytes():
    # tiny valid 1x1 PNG
    import base64
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
    )


class TestGroupPhoto:
    def test_upload_and_serve(self, coord_token):
        groups = requests.get(f"{API}/groups", timeout=15).json()
        assert groups
        gid = groups[0]["id"]
        files = {"file": ("test.png", _png_bytes(), "image/png")}
        r = requests.post(f"{API}/groups/{gid}/photo", files=files,
                          headers=_h(coord_token), timeout=60)
        # If storage integration fails, log and skip (external dep)
        if r.status_code == 502:
            pytest.skip("Object storage unavailable in preview env")
        assert r.status_code == 200, r.text
        path = r.json()["photo_path"]
        assert path
        # serve back
        s = requests.get(f"{API}/group-photo/{path}", timeout=30)
        assert s.status_code == 200
        assert s.headers.get("content-type", "").startswith("image/")
        # group card includes photo_path
        groups2 = requests.get(f"{API}/groups", timeout=15).json()
        g2 = next(g for g in groups2 if g["id"] == gid)
        assert g2["photo_path"] == path

    def test_invalid_file_type(self, coord_token):
        groups = requests.get(f"{API}/groups", timeout=15).json()
        gid = groups[0]["id"]
        files = {"file": ("bad.txt", b"hello", "text/plain")}
        r = requests.post(f"{API}/groups/{gid}/photo", files=files,
                          headers=_h(coord_token), timeout=30)
        assert r.status_code == 400

    def test_upload_requires_role(self):
        groups = requests.get(f"{API}/groups", timeout=15).json()
        gid = groups[0]["id"]
        files = {"file": ("test.png", _png_bytes(), "image/png")}
        r = requests.post(f"{API}/groups/{gid}/photo", files=files, timeout=15)
        assert r.status_code == 401


# --------- REGRESSION quick smoke ---------
class TestRegression:
    def test_dashboard(self, coord_token):
        r = requests.get(f"{API}/dashboard", headers=_h(coord_token), timeout=15)
        assert r.status_code == 200
        for k in ("active_groups", "total_members", "leaders", "avg_attendance_rate", "goal"):
            assert k in r.json()

    def test_groups(self):
        r = requests.get(f"{API}/groups", timeout=15)
        assert r.status_code == 200 and len(r.json()) > 0

    def test_events(self):
        r = requests.get(f"{API}/events", timeout=15)
        assert r.status_code == 200

    def test_report_pdf(self, coord_token):
        from datetime import datetime
        m = datetime.utcnow().strftime("%Y-%m")
        r = requests.get(f"{API}/reports/monthly/pdf?month={m}",
                         headers=_h(coord_token), timeout=30)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/pdf")

    def test_surveys(self, coord_token):
        r = requests.get(f"{API}/surveys", headers=_h(coord_token), timeout=15)
        assert r.status_code == 200
        assert "by_group" in r.json()

    def test_contacts(self, coord_token):
        r = requests.get(f"{API}/contacts", headers=_h(coord_token), timeout=15)
        assert r.status_code == 200
