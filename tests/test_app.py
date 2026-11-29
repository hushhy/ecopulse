"""End-to-end automated tests for ML models, 4-layer Zero-API-Key verification, Option A, and API."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from backend.app.database import get_conn, init_db  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.telegram_bot import handle_onboarding_step  # noqa: E402
from backend.app.verification import (  # noqa: E402
    diagnose_option_a_upgrade,
    parse_telegram_daily_message,
    verify_entry,
)


def test_zero_trust_self_claim_gets_zero_discount():
    res = verify_entry(
        entry_type="self_claim",
        commodity="tomatoes",
        has_active_upgrade=False,
        stock_bought_usd=None,
        sales_usd=None,
        reported_waste_pct=0.0,
        waste_usd=None,
        waste_kg=None,
        rail_reference=None,
        qr_code=None,
        vendor_name=None,
        receipt_sha256=None,
        receipt_dhash=None,
        existing_hashes=[],
        existing_references=set(),
        recent_zero_waste_streak=0,
    )
    assert res.status == "SELF_CLAIM_BLOCKED"
    assert res.apr_discount_delta == 0.0


def test_fao_floor_catches_implausible_zero_spoilage():
    res = verify_entry(
        entry_type="daily_log",
        commodity="tomatoes",
        has_active_upgrade=False,
        stock_bought_usd=50.0,
        sales_usd=60.0,
        reported_waste_pct=0.0,
        waste_usd=0.0,
        waste_kg=0.0,
        rail_reference=None,
        qr_code=None,
        vendor_name=None,
        receipt_sha256=None,
        receipt_dhash=None,
        existing_hashes=[],
        existing_references=set(),
        recent_zero_waste_streak=1,
    )
    assert res.status == "FLAGGED_ANOMALY"
    assert res.reason_code == "BELOW_FAO_SPOILAGE_FLOOR"
    assert res.apr_discount_delta == 0.0


def test_layer3_duplicate_receipt_sha256_blocked():
    sha = hashlib.sha256(b"receipt-demo-bytes").hexdigest()
    res = verify_entry(
        entry_type="receipt_photo",
        commodity="tomatoes",
        has_active_upgrade=False,
        stock_bought_usd=None,
        sales_usd=None,
        reported_waste_pct=None,
        waste_usd=None,
        waste_kg=None,
        rail_reference=None,
        qr_code=None,
        vendor_name="Sun King Clean Tech",
        receipt_sha256=sha,
        receipt_dhash="0f0f0f0f0f0f0f0f",
        existing_hashes=[(sha, "0f0f0f0f0f0f0f0f")],
        existing_references=set(),
        recent_zero_waste_streak=0,
    )
    assert res.status == "FLAGGED_ANOMALY"
    assert res.reason_code == "DUPLICATE_RECEIPT_SHA256"


def test_layer1_mobile_money_and_option_a_self_funding():
    parsed = parse_telegram_daily_message("ref MPESA-448811 paid ColdHubs $10")
    assert parsed["entry_type"] == "mobile_money_trace"
    assert parsed["rail_reference"] == "MPESA-448811"
    assert parsed["vendor_name"] == "ColdHubs Solar Storage"

    diag = diagnose_option_a_upgrade(
        commodity="tomatoes",
        monthly_stock_usd=560.0,
        observed_waste_pct=24.0,
        monthly_fuel_usd=48.0,
        base_apr=24.0,
        verified_discount_pct=4.0,
        has_active_upgrade=False,
    )
    assert diag["recommended_asset"] == "Solar Cold Box (60L)"
    assert diag["projected_monthly_savings_usd"] > diag["monthly_installment_usd"]
    assert diag["self_funding"] is True


def test_api_end_to_end_live_models_and_endpoints():
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        hdata = h.json()
        assert hdata["models_loaded"] is True
        assert hdata["countries_loaded"] >= 150

        sellers = client.get("/api/sellers").json()
        assert len(sellers) >= 5
        first = sellers[0]
        assert 5.0 <= first["ml"]["finance_qualification_pct"] <= 99.0
        assert 5.0 <= first["ml"]["sdg12_potential_pct"] <= 99.0
        assert len(first["ml"]["finance_drivers"]) > 0
        assert len(first["ml"]["sdg12_drivers"]) > 0

        # Fake self-claim must not lower APR (clean up test log right after)
        apr_before = first["live_apr_pct"]
        r_fake = client.post(
            f"/api/sellers/{first['id']}/telegram-message",
            json={"message": "I wasted 0% food today, give me green discount", "entry_type": "self_claim"},
        )
        assert r_fake.status_code == 200
        body = r_fake.json()
        assert body["outcome"]["verification_status"] == "SELF_CLAIM_BLOCKED"
        assert body["seller"]["live_apr_pct"] == apr_before
        if body["outcome"].get("log_id"):
            with get_conn() as conn:
                conn.execute("DELETE FROM proof_logs WHERE id = ?", (body["outcome"]["log_id"],))

        # Global endpoints
        bench = client.get("/api/global/benchmarks").json()
        assert len(bench["model_1_finance"]["leaderboard"]) == 5
        assert len(bench["model_2_sdg12"]["leaderboard"]) == 5

        ctry = client.get("/api/global/countries").json()
        assert ctry["count"] >= 150


def test_telegram_first_time_signup_flow_and_guards():
    init_db()
    chat_id = "test_chat_999001"
    with get_conn() as conn:
        conn.execute("DELETE FROM telegram_sessions WHERE chat_id = ?", (chat_id,))
        conn.execute("DELETE FROM sellers WHERE telegram_chat_id = ?", (chat_id,))

    msg1, kb1 = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "/start")
    assert "1/6" in msg1 and kb1 is not None

    # Guard: slash command must NOT be saved as name!
    guard_msg, _ = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "/status")
    assert "answer the question" in guard_msg.lower()

    msg2, kb2 = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "Fatima Musa")
    assert "2/6" in msg2 and kb2 is not None

    msg3, kb3 = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "Small Business")
    assert "3/6" in msg3 and kb3 is not None

    # Guard: unrecognized country must NOT silently default to Nigeria!
    bad_ctry, _ = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "Atlantis999")
    assert "didn't recognize" in bad_ctry.lower()

    msg4, _ = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "Kenya")
    assert "4/6" in msg4 and "KEN" in msg4

    msg5, kb5 = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "Mombasa Market")
    assert "5/6" in msg5 and kb5 is not None

    msg6, kb6 = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "Fish & Seafood")
    assert "6/6" in msg6 and kb6 is not None

    done_msg, done_kb = handle_onboarding_step(chat_id, "fatima_shop", "Fatima", "$500 stock · $45 fuel · $480 loan")
    assert "signed up" in done_msg.lower()
    assert done_kb is not None and done_kb.get("is_persistent") is True

    # Guard: casual message ("hi") must NOT write to proof_logs!
    from backend.app.telegram_bot import process_seller_log

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sellers WHERE telegram_chat_id = ?", (chat_id,)).fetchone()
        assert row is not None
        assert row["name"] == "Fatima Musa"
        assert row["iso3"] == "KEN"
        assert row["commodity"] == "fish"
        assert row["loan_amount_usd"] == 480.0
        sid = int(row["id"])

    casual = process_seller_log(seller_id=sid, raw_message="hello there!")
    assert casual["verification_status"] == "UNRECOGNIZED"
    assert casual["log_id"] is None

    with get_conn() as conn:
        conn.execute("DELETE FROM sellers WHERE telegram_chat_id = ?", (chat_id,))


def test_security_headers_traversal_and_upload_limit():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("x-frame-options") == "DENY"
        assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

        # Path traversal must never expose .env or parent files
        trav = client.get("/..%2F..%2F.env")
        assert "TELEGRAM_BOT_TOKEN" not in trav.text

        # Oversized receipt upload (>10 MB) must be rejected with HTTP 413
        big = b"0" * (10 * 1024 * 1024 + 32)
        up = client.post(
            "/api/sellers/1/upload-receipt",
            files={"file": ("huge.bin", big, "application/octet-stream")},
            data={"caption": "Oversized receipt"},
        )
        assert up.status_code == 413

