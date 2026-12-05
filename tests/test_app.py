"""Automated tests for Saathi data, Green Miles, and FastAPI endpoints."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

# Isolate SQLite test DB and auth env before importing app
_tmp_dir = tempfile.mkdtemp()
os.environ["DB_PATH"] = str(Path(_tmp_dir) / "test_saathi.db")
os.environ["GEMINI_API_KEY"] = ""
os.environ["ENABLE_DEMO_SEED"] = "true"
os.environ["OTP_DEMO_MODE"] = "true"
os.environ["TWILIO_ACCOUNT_SID"] = ""
os.environ["TWILIO_AUTH_TOKEN"] = ""
os.environ["TWILIO_VERIFY_SERVICE_SID"] = ""
os.environ["TWILIO_FROM_NUMBER"] = ""
os.environ["ADMIN_USERNAME"] = "root"
os.environ["ADMIN_PASSWORD"] = "a"

from backend.data_loader import compute_metro_route, get_lines
from backend.main import app
from backend.miles import calculate_green_miles


def test_pink_line_and_interchange_routing():
    lines = {line["id"]: line for line in get_lines()}
    assert len(lines["PINK"]["station_ids"]) == 23
    assert len(lines["PURPLE"]["station_ids"]) == 14
    assert len(lines["AQUA"]["station_ids"]) == 16

    pink_trip = compute_metro_route("PINK_SPPU", "PINK_HINJAWADI_P2_C1")
    assert pink_trip is not None
    assert pink_trip["stops"] == 14
    assert pink_trip["distance_km"] > 10

    interchange_trip = compute_metro_route("PINK_WAKAD_CHOWK", "AQUA_VANAZ")
    assert interchange_trip is not None
    assert interchange_trip["interchange_at"] is not None


def test_green_miles_formula():
    co2, miles, mult = calculate_green_miles(
        distance_km=10.0,
        baseline_mode="cng_auto",
        off_peak=True,
        pooled=True,
        streak_days=5,
    )
    assert co2 == 0.83
    assert mult == 3.6
    assert miles == round(0.83 * 10 * 3.6)


def _login_user_via_otp(client: TestClient, phone: str = "9876543210", name: str = "Priya") -> tuple[dict[str, str], dict]:
    r_req = client.post("/api/auth/otp/request", json={"phone": phone, "name": name})
    assert r_req.status_code == 200
    req_data = r_req.json()
    assert req_data["demo_otp"]
    r_ver = client.post(
        "/api/auth/otp/verify",
        json={
            "phone": phone,
            "otp": req_data["demo_otp"],
            "challenge_id": req_data["challenge_id"],
            "name": name,
        },
    )
    assert r_ver.status_code == 200
    body = r_ver.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


def _login_admin(client: TestClient) -> tuple[dict[str, str], dict]:
    r_login = client.post(
        "/api/auth/admin/login",
        json={"username": "root", "password": os.environ.get("ADMIN_PASSWORD", "a")},
    )
    assert r_login.status_code == 200
    body = r_login.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


def test_api_end_to_end():
    with TestClient(app) as client:
        r_health = client.get("/healthz")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_boot = client.get("/api/data/bootstrap")
        assert r_boot.status_code == 200
        assert "PINK" in [l["id"] for l in r_boot.json()["stations"]["lines"]]

        # Unauthenticated protected calls must fail with 401
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/insights?type=operator").status_code == 401
        assert (
            client.post(
                "/api/plan",
                json={
                    "source_station": "PINK_SPPU",
                    "exit_station": "PINK_HINJAWADI_P2_C1",
                    "destination": "Wipro Circle Phase 2",
                },
            ).status_code
            == 401
        )

        # User login via Mobile + OTP
        user_headers, user_info = _login_user_via_otp(client, "9876543210", "Priya")
        assert user_info["role"] == "user"
        assert user_info["rider_id"] == "rider_9876543210"

        r_me = client.get("/api/auth/me", headers=user_headers)
        assert r_me.status_code == 200
        assert r_me.json()["user"]["role"] == "user"

        # Regular user must be denied admin insights & other riders' wallets
        assert client.get("/api/insights?type=operator", headers=user_headers).status_code == 403
        assert client.get("/api/wallet/aaji_demo", headers=user_headers).status_code == 403
        assert client.get(f"/api/wallet/{user_info['rider_id']}", headers=user_headers).status_code == 200

        r_plan = client.post(
            "/api/plan",
            headers=user_headers,
            json={
                "source_station": "PINK_SPPU",
                "exit_station": "PINK_HINJAWADI_P2_C1",
                "destination": "Wipro Circle Phase 2",
                "language": "en",
                "accessibility_priority": True,
            },
        )
        assert r_plan.status_code == 200
        assert len(r_plan.json()["options"]) >= 3

        r_verify = client.post(
            "/api/verify",
            headers=user_headers,
            data={
                "rider_id": "ignored_spoof_id",
                "source_station": "PINK_SPPU",
                "destination_station": "PINK_HINJAWADI_P2_C1",
                "observed_stops": "14",
                "observed_duration_s": "1400",
                "manual_ticket_id": "TEST-TKT-9001",
            },
        )
        assert r_verify.status_code == 200
        v_body = r_verify.json()
        assert v_body["status"] == "verified"

        r_miles = client.post(
            "/api/miles",
            headers=user_headers,
            json={
                "ride_id": v_body["ride_id"],
                "rider_id": user_info["rider_id"],
                "baseline_mode": "cng_auto",
                "off_peak": True,
                "pooled_last_mile": True,
                "language": "mr",
            },
        )
        assert r_miles.status_code == 200
        assert r_miles.json()["miles_earned"] > 0
        assert r_miles.json()["rider_id"] == user_info["rider_id"]

        r_pool = client.post(
            "/api/pool/join",
            headers=user_headers,
            json={
                "rider_id": user_info["rider_id"],
                "rider_name": "Priya",
                "station_id": "PINK_HINJAWADI_P2_C1",
                "destination": "Wipro Circle Phase 2",
                "women_only": True,
                "simulate_demo_match": True,
            },
        )
        assert r_pool.status_code == 200
        assert r_pool.json()["matched"] is True

        # Admin login -> full access to insights pages
        admin_headers, admin_info = _login_admin(client)
        assert admin_info["role"] == "admin"

        r_ins_op = client.get("/api/insights?type=operator", headers=admin_headers)
        assert r_ins_op.status_code == 200
        assert r_ins_op.json()["total_verified_rides"] >= 25

        r_ins_emp = client.get("/api/insights?type=employer", headers=admin_headers)
        assert r_ins_emp.status_code == 200
        assert r_ins_emp.json()["report_type"] == "employer"

        r_sw = client.get("/sw.js")
        assert r_sw.status_code == 200
        assert r_sw.headers.get("service-worker-allowed") == "/"


def test_issue_fixes_endpoints():
    with TestClient(app) as client:
        user_headers, _ = _login_user_via_otp(client, "9811122233", "Subham")

        # Issue #3: Invalid non-image upload rejected
        r_bad_map = client.post(
            "/api/validate-map",
            headers=user_headers,
            data={"lang": "en"},
            files={"image": ("note.txt", b"not a metro map image at all", "text/plain")},
        )
        assert r_bad_map.status_code == 200
        assert r_bad_map.json()["valid"] is False

        r_bad_ask = client.post(
            "/api/ask",
            headers=user_headers,
            data={"lang": "en", "question_text": "What station is this?"},
            files={"image": ("note.txt", b"not a metro map", "text/plain")},
        )
        assert r_bad_ask.status_code == 400

        # Issue #5 & #10: Localized /api/plan + Student / Ladies modes
        r_mr = client.post(
            "/api/plan",
            headers=user_headers,
            json={
                "source_station": "PINK_SPPU",
                "exit_station": "PINK_HINJAWADI_P2_C1",
                "destination": "Wipro Circle Phase 2",
                "language": "mr",
                "rider_mode": "student",
            },
        )
        assert r_mr.status_code == 200
        assert "विद्यार्थी" in r_mr.json()["recommended_summary"]

        r_ladies = client.post(
            "/api/plan",
            headers=user_headers,
            json={
                "source_station": "PINK_SPPU",
                "exit_station": "PINK_HINJAWADI_P2_C1",
                "destination": "Wipro Circle Phase 2",
                "language": "en",
                "rider_mode": "ladies",
            },
        )
        assert r_ladies.status_code == 200
        assert r_ladies.json()["metro_route"]["recommended_coach"] == 1

        # Issue #7: Rich Pool ID details
        r_pool = client.post(
            "/api/pool/join",
            headers=user_headers,
            json={
                "rider_id": "pool_detail_user",
                "rider_name": "Subham",
                "station_id": "PINK_HINJAWADI_P2_C1",
                "destination": "Wipro Circle Phase 2",
                "simulate_demo_match": True,
            },
        )
        assert r_pool.status_code == 200
        p_data = r_pool.json()
        assert p_data["seats_filled"] >= 2
        assert p_data["savings_inr"] > 0
        assert p_data["pickup_window"]
        assert "POOL-" in p_data["pool_id_details"]

        # Issue #8 & #29: Legacy METRO2026 bypass rejected; only configured ADMIN_PASSWORD works
        r_fail = client.post("/api/admin/auth", json={"passcode": "WRONG"})
        assert r_fail.status_code == 401
        r_legacy = client.post("/api/admin/auth", json={"passcode": "METRO2026"})
        assert r_legacy.status_code == 401
        r_ok = client.post("/api/admin/auth", json={"passcode": os.environ.get("ADMIN_PASSWORD", "a")})
        assert r_ok.status_code == 200
        assert r_ok.json()["authenticated"] is True


def test_bugs_11_13_14():
    with TestClient(app) as client:
        user_headers, _ = _login_user_via_otp(client, "9811133344", "LiveTester")
        token = user_headers["Authorization"].split(" ", 1)[1]

        # Bug #14: Distinct questions return distinct grounded answers (never same mock string)
        r_lift = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "en",
                "question_text": "Which exit has a lift?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
            },
        )
        r_fare = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "en",
                "question_text": "What is the ticket fare?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
            },
        )
        r_stop = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "en",
                "question_text": "When will my stop come?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
            },
        )
        assert r_lift.status_code == 200 and r_fare.status_code == 200 and r_stop.status_code == 200
        ans_lift = r_lift.json()["answer_text"]
        ans_fare = r_fare.json()["answer_text"]
        ans_stop = r_stop.json()["answer_text"]
        assert ans_lift != ans_fare != ans_stop
        assert "Token" in ans_fare
        assert "14 stops" in ans_stop

        # Bug #11: Language selection changes reply language even for English prompt
        r_mr = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "mr",
                "question_text": "What is the ticket fare?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
            },
        )
        r_hi = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "hi",
                "question_text": "What is the ticket fare?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
            },
        )
        assert r_mr.status_code == 200 and r_hi.status_code == 200
        assert "भाडे" in r_mr.json()["answer_text"]
        assert "किराया" in r_hi.json()["answer_text"]

        # Bug #13: Live Voice WebSocket stays connected and answers in selected language
        with client.websocket_connect(
            f"/ws/live?lang=mr&source_id=PINK_SPPU&dest_id=PINK_HINJAWADI_P2_C1&token={token}"
        ) as ws:
            ready = ws.receive_json()
            assert ready["type"] == "ready"
            ws.send_json({"type": "text", "text": "Which exit has a lift?"})
            reply = ws.receive_json()
            assert reply["type"] == "text"
            assert reply["lang"] == "mr"
            assert "लिफ्ट" in reply["text"]
            done = ws.receive_json()
            assert done["type"] == "turn_complete"


def test_bugs_16_17_guardrails_and_ride_context():
    with TestClient(app) as client:
        user_headers, _ = _login_user_via_otp(client, "9811144455", "ContextTester")
        token = user_headers["Authorization"].split(" ", 1)[1]

        # Bug #16: Guardrails block off-topic queries
        r_off = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "en",
                "question_text": "Who won the cricket match yesterday?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
            },
        )
        assert r_off.status_code == 200
        assert "only answer questions about Pune Metro" in r_off.json()["answer_text"]

        # Bug #17: Active ride current_idx reflects current & next station
        r_cur = client.post(
            "/api/ask",
            headers=user_headers,
            data={
                "lang": "en",
                "question_text": "Where am I and what is the next stop?",
                "source_id": "PINK_SPPU",
                "dest_id": "PINK_HINJAWADI_P2_C1",
                "current_idx": "1",
            },
        )
        assert r_cur.status_code == 200
        cur_ans = r_cur.json()["answer_text"]
        assert "Sakal Nagar" in cur_ans
        assert "Aundh" in cur_ans
        assert "13 stops remaining" in cur_ans

        # Bug #17 + #16 over /ws/live with ride_update
        with client.websocket_connect(
            f"/ws/live?lang=en&source_id=PINK_SPPU&dest_id=PINK_HINJAWADI_P2_C1&current_idx=0&token={token}"
        ) as ws:
            ready = ws.receive_json()
            assert ready["type"] == "ready"
            ws.send_json(
                {
                    "type": "ride_update",
                    "source_id": "PINK_SPPU",
                    "dest_id": "PINK_HINJAWADI_P2_C1",
                    "current_idx": 2,
                }
            )
            ws.send_json({"type": "text", "text": "Where am I right now?"})
            reply = ws.receive_json()
            assert "Aundh" in reply["text"]
            assert "Baner-Pashan Link Road" in reply["text"]
            assert ws.receive_json()["type"] == "turn_complete"


def test_auth_otp_and_rbac_edge_cases():
    with TestClient(app) as client:
        # Invalid mobile number rejected
        assert client.post("/api/auth/otp/request", json={"phone": "12345"}).status_code == 400
        assert client.post("/api/auth/otp/request", json={"phone": "1234567890"}).status_code == 400

        # Request valid OTP and test wrong attempts + lockout
        r_req = client.post("/api/auth/otp/request", json={"phone": "+91 98220 11223", "name": "Aaji"})
        assert r_req.status_code == 200
        otp_data = r_req.json()
        wrong_otp = "000000" if otp_data["demo_otp"] != "000000" else "999999"

        for _ in range(5):
            r_bad = client.post(
                "/api/auth/otp/verify",
                json={"phone": "9822011223", "otp": wrong_otp, "challenge_id": otp_data["challenge_id"]},
            )
            assert r_bad.status_code == 401

        r_locked = client.post(
            "/api/auth/otp/verify",
            json={"phone": "9822011223", "otp": otp_data["demo_otp"], "challenge_id": otp_data["challenge_id"]},
        )
        assert r_locked.status_code == 429

        # Request fresh OTP, verify once, ensure replay fails, and test logout revocation
        r_req2 = client.post("/api/auth/otp/request", json={"phone": "9822011223", "name": "Aaji"})
        assert r_req2.status_code == 200
        otp2 = r_req2.json()

        r_ok = client.post(
            "/api/auth/otp/verify",
            json={"phone": "9822011223", "otp": otp2["demo_otp"], "challenge_id": otp2["challenge_id"]},
        )
        assert r_ok.status_code == 200
        token = r_ok.json()["access_token"]

        # Replay of used OTP fails
        r_replay = client.post(
            "/api/auth/otp/verify",
            json={"phone": "9822011223", "otp": otp2["demo_otp"], "challenge_id": otp2["challenge_id"]},
        )
        assert r_replay.status_code == 401

        # Logout revokes session
        r_logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert r_logout.status_code == 200
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

        # Wrong admin password rejected
        assert (
            client.post(
                "/api/auth/admin/login",
                json={"username": "root", "password": "wrong-password"},
            ).status_code
            == 401
        )

        # Unauthenticated WebSocket rejected
        with client.websocket_connect("/ws/live?lang=en") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "error"


def test_twilio_verify_and_sms_otp_modes(monkeypatch):
    import re
    import httpx

    calls = []

    class FakeResponse:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def json(self):
            return self._body

    # 1. Twilio Verify API mode
    def fake_verify_post(url, data=None, auth=None, timeout=None):
        calls.append((url, data, auth))
        if url.endswith("/Verifications"):
            return FakeResponse(201, {"sid": "VE123", "status": "pending"})
        if url.endswith("/VerificationCheck"):
            ok = data.get("Code") == "654321"
            return FakeResponse(200, {"status": "approved" if ok else "pending"})
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "authtoken123")
    monkeypatch.setenv("TWILIO_VERIFY_SERVICE_SID", "VAtest456")
    monkeypatch.delenv("TWILIO_FROM_NUMBER", raising=False)
    monkeypatch.setattr(httpx, "post", fake_verify_post)

    with TestClient(app) as client:
        r_req = client.post("/api/auth/otp/request", json={"phone": "9876500001", "name": "TwilioVerify"})
        assert r_req.status_code == 200
        req_body = r_req.json()
        assert req_body["demo_otp"] is None
        assert "SMS" in req_body["message"]
        assert calls[-1][1]["To"] == "+919876500001"

        r_bad = client.post(
            "/api/auth/otp/verify",
            json={"phone": "9876500001", "otp": "111111", "challenge_id": req_body["challenge_id"]},
        )
        assert r_bad.status_code == 401

        r_ok = client.post(
            "/api/auth/otp/verify",
            json={"phone": "9876500001", "otp": "654321", "challenge_id": req_body["challenge_id"]},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["user"]["role"] == "user"

    # 2. Twilio Programmable SMS mode + Trial unverified error (21608)
    sent_otps = []

    def fake_sms_post(url, data=None, auth=None, timeout=None):
        if data and data.get("To") == "+919876500099":
            return FakeResponse(400, {"code": 21608, "message": "Unverified number"})
        m = re.search(r"\b(\d{6})\b", data["Body"])
        assert m
        sent_otps.append(m.group(1))
        return FakeResponse(201, {"sid": "SM123", "status": "queued"})

    monkeypatch.delenv("TWILIO_VERIFY_SERVICE_SID", raising=False)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15550001111")
    monkeypatch.setattr(httpx, "post", fake_sms_post)

    with TestClient(app) as client:
        r_unverified = client.post("/api/auth/otp/request", json={"phone": "9876500099"})
        assert r_unverified.status_code == 400
        assert "verified in your Twilio Console" in r_unverified.json()["detail"]

        r_req2 = client.post("/api/auth/otp/request", json={"phone": "9876500002", "name": "TwilioSms"})
        assert r_req2.status_code == 200
        req2_body = r_req2.json()
        assert req2_body["demo_otp"] is None
        assert len(sent_otps) == 1

        r_ok2 = client.post(
            "/api/auth/otp/verify",
            json={"phone": "9876500002", "otp": sent_otps[0], "challenge_id": req2_body["challenge_id"]},
        )
        assert r_ok2.status_code == 200
        assert r_ok2.json()["user"]["rider_id"] == "rider_9876500002"


def test_issues_23_24_25_map_rewards_and_moderation():
    with TestClient(app) as client:
        user_headers, user_info = _login_user_via_otp(client, "9876599900", "MVPCommuter")
        admin_headers, _ = _login_admin(client)
        rider_id = user_info["rider_id"]

        # Issue #23: /api/plan returns interchange metro_route + exit_gates metadata
        r_plan = client.post(
            "/api/plan",
            headers=user_headers,
            json={
                "source_station": "PINK_WAKAD_CHOWK",
                "exit_station": "AQUA_VANAZ",
                "destination": "Kothrud Depot",
                "language": "en",
                "accessibility_priority": True,
            },
        )
        assert r_plan.status_code == 200
        p_body = r_plan.json()
        assert p_body["metro_route"]["interchange_at"] is not None
        assert p_body["metro_route"]["fare_token_inr"] > 0
        assert p_body["metro_route"]["fare_card_inr"] > 0
        assert len(p_body["exit_gates"]) >= 1
        assert "lift" in p_body["exit_gates"][0]

        # Issue #24: Rewards catalog + insufficient balance rejection + earn & redeem
        r_cat = client.get("/api/rewards/catalog", headers=user_headers)
        assert r_cat.status_code == 200
        assert len(r_cat.json()) >= 4

        r_insuff = client.post(
            "/api/rewards/redeem",
            headers=user_headers,
            json={"reward_id": "smart_card_10"},
        )
        assert r_insuff.status_code == 400

        # Earn miles on a verified long Pink Line ride (~15.1 km, off_peak + pooled -> >35 miles)
        r_ver = client.post(
            "/api/verify",
            headers=user_headers,
            data={
                "source_station": "PINK_SPPU",
                "destination_station": "PINK_HINJAWADI_P2_C1",
                "observed_stops": "14",
                "observed_duration_s": "1400",
                "manual_ticket_id": "MVP-TKT-101",
            },
        )
        assert r_ver.status_code == 200 and r_ver.json()["status"] == "verified"
        r_earn = client.post(
            "/api/miles",
            headers=user_headers,
            json={
                "ride_id": r_ver.json()["ride_id"],
                "baseline_mode": "cng_auto",
                "off_peak": True,
                "pooled_last_mile": True,
                "language": "en",
            },
        )
        assert r_earn.status_code == 200
        earned = r_earn.json()["miles_earned"]
        assert earned >= 25

        r_redeem = client.post(
            "/api/rewards/redeem",
            headers=user_headers,
            json={"reward_id": "smart_card_10"},
        )
        assert r_redeem.status_code == 200
        rdm = r_redeem.json()
        assert rdm["voucher_code"].startswith("SAATHI-")
        assert rdm["remaining_miles"] == earned - 25

        r_wal = client.get(f"/api/wallet/{rider_id}", headers=user_headers)
        assert r_wal.status_code == 200
        assert len(r_wal.json()["redemptions"]) == 1
        assert r_wal.json()["redemptions"][0]["voucher_code"] == rdm["voucher_code"]

        # Issue #25: Pending ride moderation queue & RBAC
        r_pend1 = client.post(
            "/api/verify",
            headers=user_headers,
            data={
                "source_station": "PINK_SPPU",
                "destination_station": "PINK_HINJAWADI_P2_C1",
                "observed_stops": "2",
                "observed_duration_s": "100",
                "manual_ticket_id": "MVP-PEND-1",
                "off_peak": "true",
            },
        )
        assert r_pend1.status_code == 200
        pend1_id = r_pend1.json()["ride_id"]
        assert r_pend1.json()["status"] == "pending"

        # Non-admin blocked from moderation endpoints
        assert client.get("/api/admin/rides/pending", headers=user_headers).status_code == 403
        assert (
            client.post(
                f"/api/admin/rides/{pend1_id}/review",
                headers=user_headers,
                json={"decision": "approve"},
            ).status_code
            == 403
        )

        # Admin lists pending rides (no rider_id PII exposed) and approves
        r_list = client.get("/api/admin/rides/pending", headers=admin_headers)
        assert r_list.status_code == 200
        pending_items = r_list.json()
        match = next((x for x in pending_items if x["ride_id"] == pend1_id), None)
        assert match is not None
        assert "rider_id" not in match

        r_approve = client.post(
            f"/api/admin/rides/{pend1_id}/review",
            headers=admin_headers,
            json={"decision": "approve"},
        )
        assert r_approve.status_code == 200
        app_body = r_approve.json()
        assert app_body["status"] == "verified"
        assert app_body["miles_credited"] > 0
        assert app_body["already_reviewed"] is False

        # Idempotent second approval does not double-credit
        r_approve_again = client.post(
            f"/api/admin/rides/{pend1_id}/review",
            headers=admin_headers,
            json={"decision": "approve"},
        )
        assert r_approve_again.status_code == 200
        assert r_approve_again.json()["already_reviewed"] is True
        assert r_approve_again.json()["miles_credited"] == 0

        # Rejecting a second pending ride credits 0 miles
        r_pend2 = client.post(
            "/api/verify",
            headers=user_headers,
            data={
                "source_station": "PINK_SPPU",
                "destination_station": "PINK_HINJAWADI_P2_C1",
                "observed_stops": "1",
                "observed_duration_s": "90",
                "manual_ticket_id": "MVP-PEND-2",
            },
        )
        assert r_pend2.status_code == 200 and r_pend2.json()["status"] == "pending"
        pend2_id = r_pend2.json()["ride_id"]
        r_reject = client.post(
            f"/api/admin/rides/{pend2_id}/review",
            headers=admin_headers,
            json={"decision": "reject", "reason": "Insufficient sensor match"},
        )
        assert r_reject.status_code == 200
        assert r_reject.json()["status"] == "rejected"
        assert r_reject.json()["miles_credited"] == 0


def test_issue_30_ladies_pool_isolation():
    with TestClient(app) as client:
        woman_headers, woman_info = _login_user_via_otp(client, "9888800001", "Meera")
        gen_headers, gen_info = _login_user_via_otp(client, "9888800002", "Vikram")
        woman2_headers, _ = _login_user_via_otp(client, "9888800003", "Ananya")

        # Order 1: Women-only rider waits, then general rider joins -> MUST NOT MATCH
        r_w1 = client.post(
            "/api/pool/join",
            headers=woman_headers,
            json={
                "rider_name": "Meera",
                "station_id": "PINK_AUNDH",
                "destination": "Sindh Society Isolation Test",
                "women_only": True,
                "simulate_demo_match": False,
            },
        )
        assert r_w1.status_code == 200 and r_w1.json()["matched"] is False

        r_g1 = client.post(
            "/api/pool/join",
            headers=gen_headers,
            json={
                "rider_name": "Vikram",
                "station_id": "PINK_AUNDH",
                "destination": "Sindh Society Isolation Test",
                "women_only": False,
                "simulate_demo_match": False,
            },
        )
        assert r_g1.status_code == 200
        assert r_g1.json()["matched"] is False
        assert all(c["rider_id"] != woman_info["rider_id"] for c in r_g1.json()["co_riders"])

        # Order 2: Women-only rider 2 joins -> matches Meera (women-only), never Vikram (general)
        r_w2 = client.post(
            "/api/pool/join",
            headers=woman2_headers,
            json={
                "rider_name": "Ananya",
                "station_id": "PINK_AUNDH",
                "destination": "Sindh Society Isolation Test",
                "women_only": True,
                "simulate_demo_match": False,
            },
        )
        assert r_w2.status_code == 200
        assert r_w2.json()["matched"] is True
        co_ids = {c["rider_id"] for c in r_w2.json()["co_riders"]}
        assert woman_info["rider_id"] in co_ids
        assert gen_info["rider_id"] not in co_ids


def test_issues_26_28_safety_privacy_and_public_live_share():
    with TestClient(app) as client:
        # Unauthenticated safety API calls rejected
        assert client.post("/api/safety/track", json={"rider_name": "X"}).status_code == 401
        assert client.get("/api/safety/track/trk_fake").status_code == 401
        assert client.post("/api/safety/sos/trk_fake/resolve").status_code == 401

        rider_a_hdr, _ = _login_user_via_otp(client, "9888811101", "Sneha")
        rider_b_hdr, _ = _login_user_via_otp(client, "9888811102", "OtherUser")

        r_create = client.post(
            "/api/safety/track",
            headers=rider_a_hdr,
            json={
                "rider_name": "Sneha",
                "mode": "ladies",
                "guardian_name": "Aai",
                "guardian_phone": "+919900011223",
                "source_station": "SPPU",
                "destination_station": "Hinjawadi",
                "current_station": "Aundh",
                "stops_completed": 2,
                "total_stops": 14,
                "lat": 18.5562,
                "lng": 73.812,
                "sos_active": True,
                "status_note": "SOS Test",
            },
        )
        assert r_create.status_code == 200
        body = r_create.json()
        sid = body["session_id"]
        share_url = body["share_url"]
        assert share_url.startswith("/live/")
        public_token = share_url.split("/live/", 1)[1]

        # Rider B cannot read, overwrite, or resolve Rider A's safety session
        assert client.get(f"/api/safety/track/{sid}", headers=rider_b_hdr).status_code == 403
        assert (
            client.post(
                "/api/safety/track",
                headers=rider_b_hdr,
                json={"session_id": sid, "rider_name": "Hijack"},
            ).status_code
            == 403
        )
        assert client.post(f"/api/safety/sos/{sid}/resolve", headers=rider_b_hdr).status_code == 403

        # Public live share page & JSON work WITHOUT login and expose ZERO PII
        r_pub_json = client.get(f"/api/live-share/{public_token}")
        assert r_pub_json.status_code == 200
        pub = r_pub_json.json()
        assert pub["current_station"] == "Aundh"
        assert pub["sos_active"] is True
        for pii_field in ("rider_id", "rider_name", "guardian_name", "guardian_phone", "session_id"):
            assert pii_field not in pub

        r_pub_html = client.get(share_url)
        assert r_pub_html.status_code == 200
        assert "Sneha" not in r_pub_html.text
        assert "9900011223" not in r_pub_html.text

        # Owner Rider A can resolve own SOS
        r_res = client.post(f"/api/safety/sos/{sid}/resolve", headers=rider_a_hdr)
        assert r_res.status_code == 200 and r_res.json()["resolved"] is True


def test_issue_31_sync_cap_and_missing_ticket_evidence():
    with TestClient(app) as client:
        user_hdr, user_info = _login_user_via_otp(client, "9888822201", "CapTester")
        rider_id = user_info["rider_id"]

        # 1. /api/verify without ticket image or manual_ticket_id must NOT auto-verify
        r_no_tkt = client.post(
            "/api/verify",
            headers=user_hdr,
            data={
                "source_station": "PINK_SPPU",
                "destination_station": "PINK_HINJAWADI_P2_C1",
                "observed_stops": "14",
                "observed_duration_s": "1400",
            },
        )
        assert r_no_tkt.status_code == 200
        assert r_no_tkt.json()["status"] == "pending"

        # 2. /api/sync item without ticket_id stays pending with 0 miles
        r_sync_notkt = client.post(
            "/api/sync",
            headers=user_hdr,
            json=[
                {
                    "client_ride_id": "no_tkt_1",
                    "source_station": "PINK_SPPU",
                    "destination_station": "PINK_HINJAWADI_P2_C1",
                    "observed_stops": 14,
                    "observed_duration_s": 1400,
                }
            ],
        )
        assert r_sync_notkt.status_code == 200
        assert r_sync_notkt.json()["synced"][0]["status"] == "pending"
        assert client.get(f"/api/wallet/{rider_id}", headers=user_hdr).json()["wallet"]["total_miles"] == 0

        # 3. /api/sync batch of 6 valid tickets enforces DAILY_RIDE_CAP=4
        batch = [
            {
                "client_ride_id": f"cap_{i}",
                "source_station": "PINK_SPPU",
                "destination_station": "PINK_HINJAWADI_P2_C1",
                "observed_stops": 14,
                "observed_duration_s": 1400,
                "ticket_id": f"CAP-TKT-{i}",
            }
            for i in range(6)
        ]
        r_batch = client.post("/api/sync", headers=user_hdr, json=batch)
        assert r_batch.status_code == 200
        statuses = [x["status"] for x in r_batch.json()["synced"]]
        assert statuses.count("verified") == 4
        assert statuses.count("rejected") == 2


def test_issues_22_29_admin_privacy_and_rate_limit():
    from backend.db import get_conn

    with TestClient(app) as client:
        user_hdr, user_info = _login_user_via_otp(client, "9888833301", "PrivUser")
        admin_hdr, _ = _login_admin(client)

        # Issue #22: Admin cannot fetch another rider's private wallet; analytics has zero PII
        assert client.get(f"/api/wallet/{user_info['rider_id']}", headers=admin_hdr).status_code == 403
        assert client.get("/api/dashboard/analytics", headers=user_hdr).status_code == 403

        r_ana = client.get("/api/dashboard/analytics", headers=admin_hdr)
        assert r_ana.status_code == 200
        ana = r_ana.json()
        assert ana["total_rides"] >= 25
        assert "total_users" in ana
        assert "users" not in ana and "phones" not in ana

        # Issue #29: Brute-force admin login locks out after 5 failed attempts
        with get_conn() as conn:
            conn.execute("DELETE FROM auth_rate_limits")

        for _ in range(4):
            r_bad = client.post(
                "/api/auth/admin/login",
                json={"username": "root", "password": "bad-password"},
            )
            assert r_bad.status_code == 401
        r_lock = client.post(
            "/api/auth/admin/login",
            json={"username": "root", "password": "bad-password"},
        )
        assert r_lock.status_code == 429

        with get_conn() as conn:
            conn.execute("DELETE FROM auth_rate_limits")
