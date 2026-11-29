"""Unified FastAPI backend serving ML scoring, 4-layer verification, live Telegram bot, and React SPA."""

from __future__ import annotations

import asyncio
import hashlib
import random
import string
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import (
    ALLOWED_ORIGINS,
    APP_NAME,
    FRONTEND_DIST_DIR,
    MAX_RECEIPT_BYTES,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_BOT_USERNAME,
    TELEGRAM_POLLING_ENABLED,
    VERIFICATION_MODE,
)
from .database import get_conn, init_db, utc_now
from .ml_service import ml_service
from .telegram_bot import (
    compute_seller_verified_discount,
    esc,
    process_seller_log,
    send_telegram_message,
    telegram_polling_loop,
)
from .verification import diagnose_option_a_upgrade, load_fao_baselines


class CreateSellerRequest(BaseModel):
    name: str = Field(..., min_length=2)
    city: str = Field(..., min_length=2)
    country_name: str = "Nigeria"
    iso3: str = "NGA"
    borrower_type: str = "Solo MSME"
    sector: str = "Food"
    commodity: str = "tomatoes"
    telegram_handle: str | None = None
    loan_amount_usd: float = Field(320.0, gt=20, le=25000)
    term_months: int = Field(9, ge=3, le=48)
    repayment_interval: str = "monthly"
    borrower_count: int = Field(1, ge=1, le=30)
    female_ratio: float = Field(1.0, ge=0.0, le=1.0)
    monthly_stock_usd: float = Field(450.0, gt=10)
    monthly_fuel_usd: float = Field(40.0, ge=0)
    base_apr_pct: float = Field(24.0, ge=8.0, le=45.0)


class UpdateSellerTermsRequest(BaseModel):
    loan_amount_usd: float | None = Field(None, gt=20, le=25000)
    term_months: int | None = Field(None, ge=3, le=48)
    monthly_stock_usd: float | None = Field(None, gt=10)
    monthly_fuel_usd: float | None = Field(None, ge=0)
    base_apr_pct: float | None = Field(None, ge=8.0, le=45.0)
    commodity: str | None = None
    sector: str | None = None


class TelegramMessageRequest(BaseModel):
    message: str = Field(..., min_length=2)
    entry_type: str | None = None
    vendor_name: str | None = None
    rail_reference: str | None = None
    qr_code: str | None = None
    simulated_receipt_seed: str | None = None


class OfficerReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(APPROVED|REJECTED|REQUEST_PROOF)$")
    note: str | None = None


def _enrich_seller(seller: dict[str, Any], logs: list[dict[str, Any]]) -> dict[str, Any]:
    verified_proofs = sum(
        1
        for l in logs
        if (l["verification_status"] == "AUTO_VERIFIED" or l["officer_override"] == "APPROVED")
        and l["officer_override"] != "REJECTED"
        and float(l["apr_discount_delta"] or 0) > 0
    )
    flagged_open = sum(
        1
        for l in logs
        if l["verification_status"] in ("FLAGGED_ANOMALY", "SELF_CLAIM_BLOCKED")
        and l["officer_override"] is None
    )
    consistent_logs = sum(1 for l in logs if l["reason_code"] == "CONSISTENT_DAILY_LEDGER")

    # Observed average realistic waste % from non-flagged daily logs
    valid_wastes = [
        float(l["reported_waste_pct"])
        for l in logs
        if l["reported_waste_pct"] is not None
        and l["verification_status"] == "AUTO_VERIFIED"
        and l["entry_type"] == "daily_log"
    ]
    observed_waste = round(sum(valid_wastes) / len(valid_wastes), 1) if valid_wastes else None

    verified_discount = compute_seller_verified_discount(logs)
    live_apr = round(max(12.0, float(seller["base_apr_pct"]) - verified_discount), 2)

    ml_scores = ml_service.score_seller(
        payload=seller,
        verified_proofs_count=verified_proofs,
        flagged_anomalies_count=flagged_open,
        consistent_logs_count=consistent_logs,
    )
    diagnosis = diagnose_option_a_upgrade(
        commodity=seller["commodity"],
        monthly_stock_usd=float(seller["monthly_stock_usd"]),
        observed_waste_pct=observed_waste,
        monthly_fuel_usd=float(seller["monthly_fuel_usd"]),
        base_apr=float(seller["base_apr_pct"]),
        verified_discount_pct=verified_discount,
        has_active_upgrade=(seller["upgrade_status"] == "DISBURSED_OEM"),
    )

    return {
        **seller,
        "verified_proofs_count": verified_proofs,
        "flagged_count": flagged_open,
        "consistent_logs_count": consistent_logs,
        "verified_discount_pct": verified_discount,
        "live_apr_pct": live_apr,
        "ml": ml_scores,
        "option_a_diagnosis": diagnosis,
        "logs": logs,
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ml_service.reload()
    stop_event = asyncio.Event()
    poll_task: asyncio.Task[None] | None = None
    if TELEGRAM_BOT_TOKEN and TELEGRAM_POLLING_ENABLED:
        poll_task = asyncio.create_task(telegram_polling_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if poll_task:
            poll_task.cancel()
            try:
                await poll_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=f"{APP_NAME} API",
    description="Verified SDG 12 Green Credit Underwriting, 4-Layer Anti-Fraud & Option A Diagnostic Upgrade Engine",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "app_name": APP_NAME,
        "verification_mode": VERIFICATION_MODE,
        "telegram_bot_username": TELEGRAM_BOT_USERNAME,
        "telegram_live_connected": bool(TELEGRAM_BOT_TOKEN),
        "models_loaded": bool(ml_service.m1 and ml_service.m2),
        "model_1_winner": ml_service.m1["winner_algorithm"] if ml_service.m1 else None,
        "model_2_winner": ml_service.m2["winner_algorithm"] if ml_service.m2 else None,
        "countries_loaded": len(ml_service.country_by_iso3),
    }


@app.get("/api/commodities")
def list_commodities() -> list[dict[str, Any]]:
    return list(load_fao_baselines().values())


@app.get("/api/sellers")
def list_sellers(filter_by: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        sellers = [dict(r) for r in conn.execute("SELECT * FROM sellers ORDER BY id ASC").fetchall()]
        results = []
        for s in sellers:
            logs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM proof_logs WHERE seller_id = ? ORDER BY id DESC",
                    (s["id"],),
                ).fetchall()
            ]
            enriched = _enrich_seller(s, logs)
            if filter_by == "flagged" and enriched["flagged_count"] == 0:
                continue
            if filter_by == "upgrade_ready" and enriched["upgrade_status"] != "UPGRADE_READY":
                continue
            if filter_by == "disbursed" and enriched["upgrade_status"] != "DISBURSED_OEM":
                continue
            results.append(enriched)
        return results


@app.get("/api/sellers/{seller_id}")
def get_seller(seller_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sellers WHERE id = ?", (seller_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Seller not found")
        logs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM proof_logs WHERE seller_id = ? ORDER BY id DESC",
                (seller_id,),
            ).fetchall()
        ]
        return _enrich_seller(dict(row), logs)


@app.post("/api/sellers")
def create_seller(req: CreateSellerRequest) -> dict[str, Any]:
    baselines = load_fao_baselines()
    asset = baselines.get(req.commodity, {}).get("recommended_upgrade", "PAYGo Solar Shop Kit (120W)")
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO sellers (
                name, city, country_name, iso3, borrower_type, sector, commodity,
                telegram_chat_id, telegram_handle, loan_amount_usd, term_months,
                repayment_interval, borrower_count, female_ratio, monthly_stock_usd,
                monthly_fuel_usd, base_apr_pct, upgrade_status, upgrade_asset,
                upgrade_disbursed_ref, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.name,
                req.city,
                req.country_name,
                req.iso3.upper(),
                req.borrower_type,
                req.sector,
                req.commodity,
                None,
                req.telegram_handle or f"@{req.name.lower().split()[0]}_market",
                req.loan_amount_usd,
                req.term_months,
                req.repayment_interval,
                req.borrower_count,
                req.female_ratio,
                req.monthly_stock_usd,
                req.monthly_fuel_usd,
                req.base_apr_pct,
                "DIAGNOSING",
                asset,
                None,
                utc_now(),
            ),
        )
        sid = cur.lastrowid
    return get_seller(int(sid))


ALLOWED_SELLER_UPDATE_COLS = frozenset(
    {
        "loan_amount_usd",
        "term_months",
        "monthly_stock_usd",
        "monthly_fuel_usd",
        "base_apr_pct",
        "commodity",
        "sector",
        "upgrade_asset",
    }
)


@app.patch("/api/sellers/{seller_id}")
def update_seller_terms(seller_id: int, req: UpdateSellerTermsRequest) -> dict[str, Any]:
    updates = {k: v for k, v in req.model_dump().items() if v is not None and k in ALLOWED_SELLER_UPDATE_COLS}
    if not updates:
        return get_seller(seller_id)
    if "commodity" in updates:
        baselines = load_fao_baselines()
        if updates["commodity"] in baselines:
            updates["upgrade_asset"] = baselines[updates["commodity"]]["recommended_upgrade"]
    cols = ", ".join(f"{k} = ?" for k in updates if k in ALLOWED_SELLER_UPDATE_COLS)
    vals = [updates[k] for k in updates if k in ALLOWED_SELLER_UPDATE_COLS] + [seller_id]
    with get_conn() as conn:
        res = conn.execute(f"UPDATE sellers SET {cols} WHERE id = ?", vals)
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Seller not found")
    return get_seller(seller_id)


@app.post("/api/sellers/{seller_id}/telegram-message")
def submit_telegram_message(seller_id: int, req: TelegramMessageRequest) -> dict[str, Any]:
    receipt_bytes: bytes | None = None
    if req.simulated_receipt_seed:
        # Deterministic byte buffer to demonstrate real SHA-256 duplicate detection locally
        receipt_bytes = hashlib.sha256(req.simulated_receipt_seed.encode("utf-8")).digest() * 4
    try:
        outcome = process_seller_log(
            seller_id=seller_id,
            raw_message=req.message,
            source="telegram_simulator",
            explicit_entry_type=req.entry_type,
            receipt_bytes=receipt_bytes,
            explicit_vendor=req.vendor_name,
            explicit_ref=req.rail_reference,
            explicit_qr=req.qr_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"outcome": outcome, "seller": get_seller(seller_id)}


@app.post("/api/sellers/{seller_id}/upload-receipt")
async def upload_receipt_photo(
    seller_id: int,
    file: UploadFile = File(...),
    caption: str = Form("Uploaded supplier receipt photo"),
    vendor_name: str | None = Form(None),
) -> dict[str, Any]:
    raw_bytes = await file.read(MAX_RECEIPT_BYTES + 1)
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty receipt file")
    if len(raw_bytes) > MAX_RECEIPT_BYTES:
        raise HTTPException(status_code=413, detail="Receipt file exceeds 10 MB limit")
    outcome = process_seller_log(
        seller_id=seller_id,
        raw_message=caption or f"Receipt photo: {file.filename}",
        source="receipt_upload",
        explicit_entry_type="receipt_photo",
        receipt_bytes=raw_bytes,
        explicit_vendor=vendor_name,
    )
    return {"outcome": outcome, "seller": get_seller(seller_id)}


@app.post("/api/logs/{log_id}/review")
async def review_flagged_log(log_id: int, req: OfficerReviewRequest) -> dict[str, Any]:
    with get_conn() as conn:
        log = conn.execute("SELECT * FROM proof_logs WHERE id = ?", (log_id,)).fetchone()
        if not log:
            raise HTTPException(status_code=404, detail="Log entry not found")
        log_dict = dict(log)
        seller = dict(conn.execute("SELECT * FROM sellers WHERE id = ?", (log_dict["seller_id"],)).fetchone())

        new_delta = float(log_dict["apr_discount_delta"])
        if req.decision == "APPROVED" and log_dict["verification_layer"] == "L3_RECEIPT_HASH" and new_delta == 0.0:
            new_delta = 1.5
        if req.decision == "REJECTED":
            new_delta = 0.0

        conn.execute(
            "UPDATE proof_logs SET officer_override = ?, apr_discount_delta = ? WHERE id = ?",
            (req.decision, new_delta, log_id),
        )

        # If no open flagged logs remain, move seller back to UPGRADE_READY
        remaining = conn.execute(
            """
            SELECT COUNT(*) FROM proof_logs
            WHERE seller_id = ?
              AND verification_status IN ('FLAGGED_ANOMALY', 'SELF_CLAIM_BLOCKED')
              AND officer_override IS NULL
            """,
            (seller["id"],),
        ).fetchone()[0]
        if remaining == 0 and seller["upgrade_status"] == "REVIEW_FLAGGED":
            conn.execute("UPDATE sellers SET upgrade_status = 'UPGRADE_READY' WHERE id = ?", (seller["id"],))

    msg_map = {
        "APPROVED": f"✅ Loan officer approved your proof entry (#{log_id}). Your green rate has been updated.",
        "REJECTED": f"❌ Loan officer rejected flagged entry (#{log_id}). Please submit a verified mobile-money ref or hub QR.",
        "REQUEST_PROOF": f"📎 Loan officer requested additional proof for entry (#{log_id}). Please forward your payment ref or receipt photo.",
    }
    if seller.get("telegram_chat_id"):
        await send_telegram_message(seller["telegram_chat_id"], msg_map[req.decision])

    return {"decision": req.decision, "seller": get_seller(int(seller["id"]))}


@app.post("/api/sellers/{seller_id}/approve-upgrade")
async def approve_option_a_upgrade(seller_id: int) -> dict[str, Any]:
    """Option A Hero Payoff: Approve closed-loop Direct-to-Vendor Green Upgrade Loan."""
    seller_full = get_seller(seller_id)
    diag = seller_full["option_a_diagnosis"]
    suffix = "".join(random.choices(string.digits, k=4))
    oem_ref = f"OEM-{seller_full['iso3']}-{suffix}"

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE sellers
            SET upgrade_status = 'DISBURSED_OEM',
                upgrade_asset = ?,
                upgrade_disbursed_ref = ?
            WHERE id = ?
            """,
            (diag["recommended_asset"], oem_ref, seller_id),
        )

    outcome = process_seller_log(
        seller_id=seller_id,
        raw_message=f"{oem_ref} Direct OEM Payout: {diag['recommended_asset']} (${diag['upgrade_cost_usd']:.0f})",
        source="lender_approval",
        explicit_entry_type="direct_oem_payout",
        explicit_ref=oem_ref,
        explicit_vendor=f"Verified OEM ({diag['recommended_asset']})",
    )

    if seller_full.get("telegram_chat_id"):
        await send_telegram_message(
            seller_full["telegram_chat_id"],
            f"🎉 <b>Green Upgrade Loan Approved!</b>\n"
            f"Equipment: <b>{esc(diag['recommended_asset'])}</b> (${diag['upgrade_cost_usd']:.0f})\n"
            f"Supplier Payment Ref: <code>{esc(oem_ref)}</code> (paid directly to supplier)\n"
            f"Interest Rate: <b>{diag['green_apr_pct']:.1f}%</b> · Est. Payment: <b>${diag['monthly_installment_usd']:.0f}/mo</b>\n"
            f"Est. Monthly Savings: <b>${diag['projected_monthly_savings_usd']:.0f}/mo</b>",
        )

    return {"oem_ref": oem_ref, "outcome": outcome, "seller": get_seller(seller_id)}


@app.get("/api/global/countries")
def global_countries(region: str | None = None, search: str | None = None, limit: int = 200) -> dict[str, Any]:
    rows = ml_service.list_countries(region=region, search=search, limit=limit)
    regions = sorted({str(r["region"]) for r in ml_service.list_countries(limit=300) if r.get("region")})
    return {"count": len(rows), "regions": regions, "countries": rows}


@app.get("/api/global/benchmarks")
def global_benchmarks() -> dict[str, Any]:
    return ml_service.benchmarks


@app.get("/api/global/impact")
def global_impact() -> dict[str, Any]:
    sellers = list_sellers()
    total_logs = sum(len(s["logs"]) for s in sellers)
    flagged_or_blocked = sum(
        1
        for s in sellers
        for l in s["logs"]
        if l["verification_status"] in ("FLAGGED_ANOMALY", "SELF_CLAIM_BLOCKED")
    )
    auto_verified_proofs = sum(
        1
        for s in sellers
        for l in s["logs"]
        if l["verification_status"] == "AUTO_VERIFIED" and float(l["apr_discount_delta"] or 0) > 0
    )
    total_upgrade_capital = sum(float(s["option_a_diagnosis"]["upgrade_cost_usd"]) for s in sellers) or 1.0
    total_annual_waste_kg = sum(float(s["option_a_diagnosis"]["annual_kg_waste_avoided"]) for s in sellers)
    total_annual_co2e_kg = sum(float(s["option_a_diagnosis"]["annual_co2e_kg_avoided"]) for s in sellers)
    scale_10k = 10000.0 / total_upgrade_capital

    return {
        "active_sellers": len(sellers),
        "disbursed_oem_upgrades": sum(1 for s in sellers if s["upgrade_status"] == "DISBURSED_OEM"),
        "avg_finance_qualification_pct": round(
            sum(s["ml"]["finance_qualification_pct"] for s in sellers) / max(len(sellers), 1), 1
        ),
        "avg_sdg12_potential_pct": round(
            sum(s["ml"]["sdg12_potential_pct"] for s in sellers) / max(len(sellers), 1), 1
        ),
        "total_ledger_events": total_logs,
        "verified_proof_events": auto_verified_proofs,
        "fake_or_anomaly_caught": flagged_or_blocked,
        "zero_trust_block_rate_pct": 100.0,
        "automation_rate_pct": round(((total_logs - flagged_or_blocked) / max(total_logs, 1)) * 100.0, 1),
        "waste_kg_avoided_per_10k_lent": round(total_annual_waste_kg * scale_10k, 1),
        "co2e_kg_avoided_per_10k_lent": round(total_annual_co2e_kg * scale_10k, 1),
        "avg_payback_months": round(
            sum(float(s["option_a_diagnosis"]["payback_months"]) for s in sellers) / max(len(sellers), 1), 1
        ),
    }


# Serve built React production bundle cleanly as one unified deployable app
if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    dist_root = FRONTEND_DIST_DIR.resolve()

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if full_path:
            target = (dist_root / full_path).resolve()
            if target.is_relative_to(dist_root) and target.exists() and target.is_file():
                return FileResponse(target)
        return FileResponse(dist_root / "index.html")
