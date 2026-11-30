"""
Live Telegram Bot (@rdm_ecopulse_bot) with:
  - Bulletproof HTML formatting (escaped dynamic text + plain-text fallback)
  - Guarded 6-step first-time seller / household signup (blocks slash commands as inputs,
    validates countries strictly, supports Cancel & Reset)
  - Persistent 4-button Main Menu keyboard for registered users
  - Strict intent gating (casual chat never pollutes the underwriting ledger or boosts scores)
  - Shared 4-layer Zero-API-Key verification & photo receipt duplicate detection
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
from typing import Any

import httpx

from .config import APP_NAME, TELEGRAM_BOT_TOKEN, TELEGRAM_POLLING_ENABLED
from .database import get_conn, utc_now
from .ml_service import ml_service
from .verification import (
    compute_image_hashes,
    diagnose_option_a_upgrade,
    load_fao_baselines,
    parse_telegram_daily_message,
    verify_entry,
)

logger = logging.getLogger("ecopulse.telegram")

BTN_LOG_SALES = "📒 Log Daily Sales"
BTN_VERIFY_PROOF = "💳 Verify Proof"
BTN_MY_LOAN = "📊 My Loan & Offer"
BTN_EDIT_PROFILE = "⚙️ Edit Profile"
BTN_CANCEL = "❌ Cancel"

TRADE_OPTIONS: list[tuple[str, str, str]] = [
    ("Fresh Produce / Vegetables", "tomatoes", "Food"),
    ("Fish & Seafood", "fish", "Food"),
    ("Dairy & Milk", "dairy_milk", "Food"),
    ("Fruit Stall", "bananas_fruit", "Food"),
    ("Grains & Legumes", "grains_maize", "Agriculture"),
    ("Street Food / Kitchen", "prepared_food", "Food"),
    ("Tailor / Workshop", "tailoring_textiles", "Services"),
    ("General Retail / Home Solar", "general_retail", "Retail"),
]

COUNTRY_QUICK_MAP: dict[str, tuple[str, str]] = {
    "nigeria": ("Nigeria", "NGA"),
    "kenya": ("Kenya", "KEN"),
    "ghana": ("Ghana", "GHA"),
    "philippines": ("Philippines", "PHL"),
    "peru": ("Peru", "PER"),
    "india": ("India", "IND"),
    "uganda": ("Uganda", "UGA"),
    "tanzania": ("Tanzania", "TZA"),
    "senegal": ("Senegal", "SEN"),
    "bangladesh": ("Bangladesh", "BGD"),
    "indonesia": ("Indonesia", "IDN"),
    "rwanda": ("Rwanda", "RWA"),
    "pakistan": ("Pakistan", "PAK"),
    "vietnam": ("Vietnam", "VNM"),
    "colombia": ("Colombia", "COL"),
    "mexico": ("Mexico", "MEX"),
    "south africa": ("South Africa", "ZAF"),
    "ethiopia": ("Ethiopia", "ETH"),
    "cameroon": ("Cameroon", "CMR"),
    "zambia": ("Zambia", "ZMB"),
    "egypt": ("Egypt, Arab Rep.", "EGY"),
    "brazil": ("Brazil", "BRA"),
}


def esc(text: Any) -> str:
    return html.escape(str(text), quote=False)


def _safe_err(exc: Exception) -> str:
    """Redact bot token before logging any HTTP/transport exception."""
    msg = str(exc)
    if TELEGRAM_BOT_TOKEN and TELEGRAM_BOT_TOKEN in msg:
        msg = msg.replace(TELEGRAM_BOT_TOKEN, "[REDACTED]")
    return f"{type(exc).__name__}: {msg[:180]}"


def _kb(rows: list[list[str]], persistent: bool = False) -> dict[str, Any]:
    return {
        "keyboard": [[{"text": label} for label in row] for row in rows],
        "resize_keyboard": True,
        "one_time_keyboard": not persistent,
        "is_persistent": persistent,
    }


def _main_menu_kb() -> dict[str, Any]:
    return _kb([[BTN_LOG_SALES, BTN_VERIFY_PROOF], [BTN_MY_LOAN, BTN_EDIT_PROFILE]], persistent=True)


def _remove_kb() -> dict[str, Any]:
    return {"remove_keyboard": True}


def compute_seller_verified_discount(logs: list[dict[str, Any]]) -> float:
    """Sum verified APR discounts (capped cleanly at 7.5% pts); self-claims & flagged = 0.0%."""
    total = 0.0
    for log in logs:
        override = log.get("officer_override")
        status = log.get("verification_status")
        if override == "REJECTED":
            continue
        if status == "AUTO_VERIFIED" or override == "APPROVED":
            total += float(log.get("apr_discount_delta") or 0.0)
    return round(min(7.5, total), 2)


def process_seller_log(
    *,
    seller_id: int,
    raw_message: str,
    source: str = "telegram",
    explicit_entry_type: str | None = None,
    receipt_bytes: bytes | None = None,
    explicit_vendor: str | None = None,
    explicit_ref: str | None = None,
    explicit_qr: str | None = None,
    explicit_stock: float | None = None,
    explicit_sales: float | None = None,
    explicit_waste_pct: float | None = None,
    explicit_waste_kg: float | None = None,
    explicit_fuel: float | None = None,
) -> dict[str, Any]:
    """Single source of truth for verifying and persisting any seller log (Telegram or Web Simulator)."""
    parsed = parse_telegram_daily_message(raw_message)

    entry_type = explicit_entry_type or parsed.get("entry_type", "unrecognized")
    stock = explicit_stock if explicit_stock is not None else parsed.get("stock_bought_usd")
    sales = explicit_sales if explicit_sales is not None else parsed.get("sales_usd")
    waste_pct = explicit_waste_pct if explicit_waste_pct is not None else parsed.get("reported_waste_pct")
    waste_usd = parsed.get("waste_usd")
    waste_kg = explicit_waste_kg if explicit_waste_kg is not None else parsed.get("waste_kg")
    fuel = explicit_fuel if explicit_fuel is not None else parsed.get("fuel_spend_usd")
    rail_ref = explicit_ref or parsed.get("rail_reference")
    qr_code = explicit_qr or parsed.get("qr_code")
    vendor_name = explicit_vendor or parsed.get("vendor_name")

    sha256_hex: str | None = None
    dhash_hex: str | None = None
    if receipt_bytes:
        sha256_hex, dhash_hex = compute_image_hashes(receipt_bytes)
        if not explicit_entry_type and not rail_ref and not qr_code:
            entry_type = "receipt_photo"

    # Guard: do not save casual non-log chatter into the underwriting database!
    if entry_type == "unrecognized" and not receipt_bytes:
        return {
            "log_id": None,
            "verification_status": "UNRECOGNIZED",
            "verification_layer": "NONE",
            "reason_code": "CASUAL_MESSAGE_IGNORED",
            "summary": "Not logged: include daily numbers (e.g. bought $50 sold $68 waste 18%), a payment ref, a hub QR, or a receipt photo.",
            "apr_discount_delta": 0.0,
            "total_verified_discount": 0.0,
            "live_apr_pct": 0.0,
            "bot_reply": (
                "I didn't see sales numbers or proof details in that message, so nothing was added to your ledger.\n\n"
                "<b>Try one of these:</b>\n"
                "• <code>bought $48 sold $64 waste 18%</code>\n"
                "• <code>ref MPESA-994210 paid ColdHubs $10</code>\n"
                "• <code>pickup GreenCompost 12kg QR-8841</code>\n"
                "• Or snap a <b>receipt photo</b>"
            ),
        }

    with get_conn() as conn:
        seller = conn.execute("SELECT * FROM sellers WHERE id = ?", (seller_id,)).fetchone()
        if not seller:
            raise ValueError(f"Seller {seller_id} not found")
        seller_dict = dict(seller)

        prior_logs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM proof_logs WHERE seller_id = ? ORDER BY id DESC",
                (seller_id,),
            ).fetchall()
        ]
        all_hashes = [
            (r["receipt_sha256"], r["receipt_dhash"])
            for r in conn.execute(
                "SELECT receipt_sha256, receipt_dhash FROM proof_logs WHERE receipt_sha256 IS NOT NULL"
            ).fetchall()
        ]
        all_refs = {
            str(r["rail_reference"]).upper()
            for r in conn.execute("SELECT rail_reference FROM proof_logs WHERE rail_reference IS NOT NULL").fetchall()
        } | {
            str(r["qr_code"]).upper()
            for r in conn.execute("SELECT qr_code FROM proof_logs WHERE qr_code IS NOT NULL").fetchall()
        }

        zero_streak = 0
        for pl in prior_logs:
            if pl.get("reported_waste_pct") is not None and float(pl["reported_waste_pct"]) < 3.0:
                zero_streak += 1
            else:
                break

        res = verify_entry(
            entry_type=entry_type,
            commodity=seller_dict["commodity"],
            has_active_upgrade=(seller_dict["upgrade_status"] == "DISBURSED_OEM"),
            stock_bought_usd=stock,
            sales_usd=sales,
            reported_waste_pct=waste_pct,
            waste_usd=waste_usd,
            waste_kg=waste_kg,
            rail_reference=rail_ref,
            qr_code=qr_code,
            vendor_name=vendor_name,
            receipt_sha256=sha256_hex,
            receipt_dhash=dhash_hex,
            existing_hashes=all_hashes,
            existing_references=all_refs,
            recent_zero_waste_streak=zero_streak,
        )

        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO proof_logs (
                seller_id, source, entry_type, raw_message, stock_bought_usd, sales_usd,
                reported_waste_pct, waste_kg, fuel_spend_usd, rail_reference, qr_code,
                vendor_name, receipt_sha256, receipt_dhash, verification_status,
                verification_layer, reason_code, summary, apr_discount_delta,
                officer_override, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                seller_id,
                source,
                entry_type,
                raw_message,
                stock,
                sales,
                res.computed_waste_pct if res.computed_waste_pct is not None else waste_pct,
                waste_kg,
                fuel,
                rail_ref,
                qr_code,
                vendor_name,
                sha256_hex,
                dhash_hex,
                res.status,
                res.layer,
                res.reason_code,
                res.summary,
                res.apr_discount_delta,
                None,
                now,
            ),
        )
        log_id = cur.lastrowid

        if res.status == "FLAGGED_ANOMALY" and seller_dict["upgrade_status"] != "DISBURSED_OEM":
            conn.execute("UPDATE sellers SET upgrade_status = 'REVIEW_FLAGGED' WHERE id = ?", (seller_id,))
        elif res.status == "AUTO_VERIFIED" and seller_dict["upgrade_status"] == "DIAGNOSING":
            conn.execute("UPDATE sellers SET upgrade_status = 'UPGRADE_READY' WHERE id = ?", (seller_id,))

        updated_logs = [
            dict(r)
            for r in conn.execute("SELECT * FROM proof_logs WHERE seller_id = ? ORDER BY id DESC", (seller_id,)).fetchall()
        ]
        discount = compute_seller_verified_discount(updated_logs)
        live_apr = round(max(12.0, float(seller_dict["base_apr_pct"]) - discount), 2)

        status_icon = "✅" if res.status == "AUTO_VERIFIED" else ("🚫" if res.status == "SELF_CLAIM_BLOCKED" else "⚠️")
        reply_html = (
            f"{status_icon} <b>{esc(APP_NAME)} Verification</b>\n"
            f"{esc(res.summary)}\n"
            f"• Verified Discount: <b>-{discount:.1f}%</b>\n"
            f"• Current Interest Rate: <b>{live_apr:.1f}%</b> (Standard {seller_dict['base_apr_pct']:.1f}%)"
        )
        if res.status == "AUTO_VERIFIED" and seller_dict["upgrade_status"] != "DISBURSED_OEM":
            diag = diagnose_option_a_upgrade(
                commodity=seller_dict["commodity"],
                monthly_stock_usd=float(seller_dict["monthly_stock_usd"]),
                observed_waste_pct=res.computed_waste_pct,
                monthly_fuel_usd=float(seller_dict["monthly_fuel_usd"]),
                base_apr=float(seller_dict["base_apr_pct"]),
                verified_discount_pct=discount,
                has_active_upgrade=False,
            )
            reply_html += (
                f"\n\n💡 <b>Recommended Equipment:</b> {esc(diag['recommended_asset'])} (${diag['upgrade_cost_usd']:.0f})\n"
                f"Est. savings: <b>${diag['projected_monthly_savings_usd']:.0f}/mo</b> vs payment <b>${diag['monthly_installment_usd']:.0f}/mo</b>."
            )

        # Plain-text version for API callers (strips HTML tags and unescapes entities)
        plain_reply = html.unescape(re.sub(r"<[^>]+>", "", reply_html))

        return {
            "log_id": log_id,
            "verification_status": res.status,
            "verification_layer": res.layer,
            "reason_code": res.reason_code,
            "summary": res.summary,
            "apr_discount_delta": res.apr_discount_delta,
            "total_verified_discount": discount,
            "live_apr_pct": live_apr,
            "bot_reply": plain_reply,
            "bot_reply_html": reply_html,
        }


async def send_telegram_message(
    chat_id: str | int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
) -> bool:
    """Send an outbound Telegram HTML message with automatic plain-text fallback."""
    if not TELEGRAM_BOT_TOKEN or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            r = await client.post(url, json=payload)
            if r.status_code == 200:
                return True
            # Fallback to plain text if HTML ever fails
            logger.warning("Telegram HTML send failed (%s): %s, retrying plain text", r.status_code, r.text[:200])
            fallback = {"chat_id": chat_id, "text": re.sub(r"<[^>]+>", "", text)}
            if reply_markup is not None:
                fallback["reply_markup"] = reply_markup
            r2 = await client.post(url, json=fallback)
            return r2.status_code == 200
    except Exception as exc:
        logger.warning("Failed sending Telegram message: %s", _safe_err(exc))
        return False


async def configure_telegram_commands() -> None:
    """Register clean slash commands in Telegram's native menu."""
    if not TELEGRAM_BOT_TOKEN:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setMyCommands"
    commands = [
        {"command": "start", "description": "Sign up or open main menu"},
        {"command": "status", "description": "View loan readiness, rate & equipment offer"},
        {"command": "log", "description": "Log daily sales, waste, or payment proof"},
        {"command": "reset", "description": "Update or redo signup details"},
        {"command": "cancel", "description": "Cancel current signup step"},
    ]
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            await client.post(url, json={"commands": commands})
    except Exception as exc:
        logger.debug("setMyCommands skipped: %s", _safe_err(exc))


def _get_session(chat_id: str) -> tuple[str, dict[str, Any]] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT step, draft_json FROM telegram_sessions WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        if not row:
            return None
        return str(row["step"]), json.loads(row["draft_json"])


def _set_session(chat_id: str, step: str, draft: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO telegram_sessions (chat_id, step, draft_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                step = excluded.step,
                draft_json = excluded.draft_json,
                updated_at = excluded.updated_at
            """,
            (chat_id, step, json.dumps(draft), utc_now()),
        )


def _clear_session(chat_id: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM telegram_sessions WHERE chat_id = ?", (chat_id,))


def _find_seller_by_chat(chat_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sellers WHERE telegram_chat_id = ?", (chat_id,)).fetchone()
        return dict(row) if row else None


def _resolve_country(raw: str) -> tuple[str, str] | None:
    """Strictly validate a country against our 217-country table (returns None if unrecognized)."""
    cleaned = raw.strip().lower()
    if len(cleaned) < 2:
        return None
    if cleaned in COUNTRY_QUICK_MAP:
        return COUNTRY_QUICK_MAP[cleaned]
    for iso3, info in ml_service.country_by_iso3.items():
        cname = str(info.get("country_name") or "")
        if cleaned == iso3.lower() or cleaned == cname.lower():
            return cname, iso3
    if len(cleaned) >= 4:
        for iso3, info in ml_service.country_by_iso3.items():
            cname = str(info.get("country_name") or "")
            if cleaned in cname.lower():
                return cname, iso3
    return None


def _resolve_trade(raw: str) -> tuple[str, str, str]:
    low = raw.lower().strip()
    for label, commodity, sector in TRADE_OPTIONS:
        if low == label.lower() or commodity in low or any(word.strip() in low for word in label.lower().split("/")):
            return label, commodity, sector
    if any(k in low for k in ("tomato", "veg", "pepper", "onion", "produce")):
        return TRADE_OPTIONS[0]
    if any(k in low for k in ("fish", "seafood")):
        return TRADE_OPTIONS[1]
    if any(k in low for k in ("milk", "dairy", "cheese")):
        return TRADE_OPTIONS[2]
    if any(k in low for k in ("fruit", "banana", "mango", "orange")):
        return TRADE_OPTIONS[3]
    if any(k in low for k in ("grain", "maize", "rice", "bean", "farm")):
        return TRADE_OPTIONS[4]
    if any(k in low for k in ("food", "cook", "kitchen", "restaurant", "snack", "stove")):
        return TRADE_OPTIONS[5]
    if any(k in low for k in ("tailor", "sew", "cloth", "fashion", "workshop")):
        return TRADE_OPTIONS[6]
    return TRADE_OPTIONS[7]


def _save_completed_signup(chat_id: str, username: str, draft: dict[str, Any]) -> dict[str, Any]:
    baselines = load_fao_baselines()
    commodity = draft.get("commodity", "tomatoes")
    asset = baselines.get(commodity, {}).get("recommended_upgrade", "PAYGo Solar Shop Kit (120W)")
    handle = f"@{username}" if username else f"tg_{chat_id[-5:]}"
    existing = _find_seller_by_chat(chat_id)

    with get_conn() as conn:
        if existing:
            conn.execute(
                """
                UPDATE sellers
                SET name = ?, city = ?, country_name = ?, iso3 = ?, borrower_type = ?,
                    sector = ?, commodity = ?, telegram_handle = ?, loan_amount_usd = ?,
                    monthly_stock_usd = ?, monthly_fuel_usd = ?, upgrade_asset = ?
                WHERE id = ?
                """,
                (
                    draft["name"],
                    draft["city"],
                    draft["country_name"],
                    draft["iso3"],
                    draft.get("borrower_type", "Small Business"),
                    draft["sector"],
                    commodity,
                    handle,
                    float(draft["loan_amount_usd"]),
                    float(draft["monthly_stock_usd"]),
                    float(draft["monthly_fuel_usd"]),
                    asset,
                    existing["id"],
                ),
            )
            sid = int(existing["id"])
        else:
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
                    draft["name"],
                    draft["city"],
                    draft["country_name"],
                    draft["iso3"],
                    draft.get("borrower_type", "Small Business"),
                    draft["sector"],
                    commodity,
                    chat_id,
                    handle,
                    float(draft["loan_amount_usd"]),
                    9,
                    "monthly",
                    1,
                    1.0,
                    float(draft["monthly_stock_usd"]),
                    float(draft["monthly_fuel_usd"]),
                    24.0,
                    "UPGRADE_READY",
                    asset,
                    None,
                    utc_now(),
                ),
            )
            sid = int(cur.lastrowid)

        seller = dict(conn.execute("SELECT * FROM sellers WHERE id = ?", (sid,)).fetchone())
    _clear_session(chat_id)
    return seller


def _build_status_html(seller: dict[str, Any]) -> str:
    with get_conn() as conn:
        logs = [dict(r) for r in conn.execute("SELECT * FROM proof_logs WHERE seller_id = ?", (seller["id"],)).fetchall()]
    verified = sum(
        1
        for l in logs
        if (l["verification_status"] == "AUTO_VERIFIED" or l["officer_override"] == "APPROVED")
        and l["officer_override"] != "REJECTED"
        and float(l["apr_discount_delta"] or 0) > 0
    )
    flagged = sum(
        1
        for l in logs
        if l["verification_status"] in ("FLAGGED_ANOMALY", "SELF_CLAIM_BLOCKED") and l["officer_override"] is None
    )
    consistent = sum(1 for l in logs if l["reason_code"] == "CONSISTENT_DAILY_LEDGER")
    scores = ml_service.score_seller(seller, verified, flagged, consistent)
    disc = compute_seller_verified_discount(logs)
    diag = diagnose_option_a_upgrade(
        commodity=seller["commodity"],
        monthly_stock_usd=float(seller["monthly_stock_usd"]),
        observed_waste_pct=None,
        monthly_fuel_usd=float(seller["monthly_fuel_usd"]),
        base_apr=float(seller["base_apr_pct"]),
        verified_discount_pct=disc,
        has_active_upgrade=(seller["upgrade_status"] == "DISBURSED_OEM"),
    )
    status_line = (
        f"✅ <b>Funded:</b> {esc(seller['upgrade_disbursed_ref'])}"
        if seller["upgrade_status"] == "DISBURSED_OEM"
        else f"💡 <b>Recommended Equipment:</b> {esc(diag['recommended_asset'])} (${diag['upgrade_cost_usd']:.0f})"
    )
    return (
        f"📊 <b>{esc(APP_NAME)} Profile: {esc(seller['name'])}</b>\n"
        f"📍 {esc(seller['city'])}, {esc(seller['country_name'])} · {esc(diag['trade_label'])}\n\n"
        f"• Loan Readiness: <b>{scores['finance_qualification_pct']:.1f}%</b>\n"
        f"• Waste-Saving Potential: <b>{scores['sdg12_potential_pct']:.1f}%</b>\n"
        f"• Interest Rate: <b>{max(12.0, seller['base_apr_pct'] - disc):.1f}%</b> (Discount -{disc:.1f}%)\n\n"
        f"{status_line}\n"
        f"• Est. Monthly Savings: <b>${diag['projected_monthly_savings_usd']:.0f}/mo</b>\n"
        f"• Est. Loan Payment: <b>${diag['monthly_installment_usd']:.0f}/mo</b> ({diag['term_months']} mo)\n"
        f"• Payback Time: <b>{diag['payback_months']} months</b>"
    )


def handle_onboarding_step(
    chat_id: str,
    username: str,
    first_name: str,
    text: str,
) -> tuple[str, dict[str, Any] | None]:
    """Advance interactive 6-step first-time signup safely (never saves slash commands as answers)."""
    session = _get_session(chat_id)
    val = text.strip()

    if val.lower() in ("/cancel", "cancel", BTN_CANCEL.lower()):
        _clear_session(chat_id)
        existing = _find_seller_by_chat(chat_id)
        if existing:
            return ("Signup cancelled. Your existing profile is unchanged.", _main_menu_kb())
        return ("Signup cancelled. Send /start anytime to begin.", _remove_kb())

    if session is None:
        _set_session(chat_id, "ASK_NAME", {})
        suggested = first_name.strip()
        rows = [[suggested], [BTN_CANCEL]] if suggested else [[BTN_CANCEL]]
        return (
            f"👋 Welcome to <b>{esc(APP_NAME)}</b>!\n"
            "Let's set up your free tracker &amp; green equipment loan profile (6 quick taps).\n\n"
            "<b>1/6 · What is your name or shop name?</b>",
            _kb(rows),
        )

    step, draft = session

    # Guard: NEVER save a Telegram /command as a signup answer!
    if val.startswith("/"):
        return (
            "You're currently on setup. Please answer the question above (or tap <b>Cancel</b> / send /reset to restart).",
            None,
        )

    if step == "ASK_NAME":
        if len(val) < 2:
            return ("Please enter your name or shop name (at least 2 letters).", None)
        draft["name"] = val
        _set_session(chat_id, "ASK_TYPE", draft)
        return (
            f"Nice to meet you, <b>{esc(val)}</b>!\n\n<b>2/6 · Are you signing up as a Small Business or Household?</b>",
            _kb([["Small Business", "Individual / Household"], [BTN_CANCEL]]),
        )

    if step == "ASK_TYPE":
        low = val.lower()
        if "house" in low or "indiv" in low:
            draft["borrower_type"] = "Individual / Household"
        elif "bus" in low or "shop" in low or "msme" in low or "seller" in low:
            draft["borrower_type"] = "Small Business"
        else:
            return (
                "Please tap either <b>Small Business</b> or <b>Individual / Household</b>.",
                _kb([["Small Business", "Individual / Household"], [BTN_CANCEL]]),
            )
        _set_session(chat_id, "ASK_COUNTRY", draft)
        return (
            "<b>3/6 · Which country are you in?</b> (Tap below or type any country)",
            _kb(
                [
                    ["Nigeria", "Kenya", "Ghana"],
                    ["Philippines", "Peru", "India"],
                    ["Tanzania", "Uganda", "Senegal"],
                    [BTN_CANCEL],
                ]
            ),
        )

    if step == "ASK_COUNTRY":
        resolved = _resolve_country(val)
        if not resolved:
            return (
                f"I didn't recognize <b>{esc(val)}</b> as a country. Please tap one below or type your country name:",
                _kb(
                    [
                        ["Nigeria", "Kenya", "Ghana"],
                        ["Philippines", "Peru", "India"],
                        ["Tanzania", "Uganda", "Senegal"],
                        [BTN_CANCEL],
                    ]
                ),
            )
        cname, iso3 = resolved
        draft["country_name"] = cname
        draft["iso3"] = iso3
        _set_session(chat_id, "ASK_CITY", draft)
        return (
            f"Saved: <b>{esc(cname)}</b> ({iso3}).\n\n<b>4/6 · Which city or market are you in?</b>\n<i>e.g. Mile 12 Market, Lagos</i>",
            _kb([[BTN_CANCEL]]),
        )

    if step == "ASK_CITY":
        if len(val) < 2:
            return ("Please type your city or market name.", None)
        draft["city"] = val
        _set_session(chat_id, "ASK_TRADE", draft)
        return (
            "<b>5/6 · What do you sell or need equipment for?</b>",
            _kb(
                [
                    ["Fresh Produce / Vegetables", "Fish & Seafood"],
                    ["Dairy & Milk", "Fruit Stall"],
                    ["Grains & Legumes", "Street Food / Kitchen"],
                    ["Tailor / Workshop", "General Retail / Home Solar"],
                    [BTN_CANCEL],
                ]
            ),
        )

    if step == "ASK_TRADE":
        label, commodity, sector = _resolve_trade(val)
        draft["trade_label"] = label
        draft["commodity"] = commodity
        draft["sector"] = sector
        _set_session(chat_id, "ASK_FINANCES", draft)
        baselines = load_fao_baselines()
        rec_cost = int(baselines.get(commodity, {}).get("upgrade_cost_usd", 320))
        return (
            f"Saved: <b>{esc(label)}</b>.\n\n"
            f"<b>6/6 · Pick your rough monthly stock, fuel &amp; equipment loan</b> "
            f"(recommended asset: <b>${rec_cost}</b>), or type 3 numbers like <code>450 40 {rec_cost}</code>:",
            _kb(
                [
                    [f"$250 stock · $25 fuel · ${rec_cost} loan"],
                    [f"$500 stock · $45 fuel · ${rec_cost} loan"],
                    [f"$800 stock · $70 fuel · ${max(rec_cost, 480)} loan"],
                    [BTN_CANCEL],
                ]
            ),
        )

    if step == "ASK_FINANCES":
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", val)]
        if not nums:
            return ("Please tap one of the options or type numbers like <code>450 40 320</code>.", None)
        baselines = load_fao_baselines()
        rec_cost = float(baselines.get(draft.get("commodity", "tomatoes"), {}).get("upgrade_cost_usd", 320))
        draft["monthly_stock_usd"] = max(20.0, nums[0])
        draft["monthly_fuel_usd"] = max(0.0, nums[1]) if len(nums) >= 2 else 40.0
        draft["loan_amount_usd"] = min(25000.0, max(50.0, nums[2] if len(nums) >= 3 else rec_cost))

        seller = _save_completed_signup(chat_id, username, draft)
        summary = _build_status_html(seller)
        return (
            f"✅ <b>You're signed up! Your case is now live on {esc(APP_NAME)}.</b>\n\n"
            f"{summary}\n\n"
            "Use the 4 buttons below anytime to log daily sales, verify proofs, or check your offer.",
            _main_menu_kb(),
        )

    _clear_session(chat_id)
    return ("Session reset. Send /start to set up your profile.", _remove_kb())


async def _handle_telegram_update(update: dict[str, Any]) -> None:
    msg = update.get("message")
    if not msg:
        return
    chat = msg.get("chat") or {}
    chat_id = str(chat.get("id", ""))
    if not chat_id:
        return
    user = msg.get("from") or {}
    username = user.get("username") or ""
    first_name = " ".join(filter(None, [user.get("first_name"), user.get("last_name")]))
    text = (msg.get("text") or msg.get("caption") or "").strip()
    low = text.lower()

    existing_seller = _find_seller_by_chat(chat_id)
    active_session = _get_session(chat_id)

    # /reset, /signup, or Edit Profile button always starts fresh signup cleanly
    if low.startswith("/reset") or low.startswith("/signup") or text == BTN_EDIT_PROFILE:
        _clear_session(chat_id)
        reply, markup = handle_onboarding_step(chat_id, username, first_name, "/start")
        await send_telegram_message(chat_id, reply, reply_markup=markup)
        return

    # First-time user (no profile yet) OR currently mid-onboarding
    if active_session is not None or existing_seller is None:
        if low.startswith("/start") and active_session is not None:
            _clear_session(chat_id)
        reply, markup = handle_onboarding_step(chat_id, username, first_name, text)
        await send_telegram_message(chat_id, reply, reply_markup=markup)
        return

    # Returning registered seller: Main Menu buttons & commands
    if low.startswith("/start") or low.startswith("/help"):
        menu = (
            f"👋 Welcome back, <b>{esc(existing_seller['name'])}</b>!\n"
            "Tap a button below or send your daily sales, payment ref, or a receipt photo directly."
        )
        await send_telegram_message(chat_id, menu, reply_markup=_main_menu_kb())
        return

    if text == BTN_MY_LOAN or low.startswith("/status") or low.startswith("/upgrade"):
        await send_telegram_message(chat_id, _build_status_html(existing_seller), reply_markup=_main_menu_kb())
        return

    if text == BTN_LOG_SALES or low.startswith("/log"):
        guide = (
            "📒 <b>Log Today's Sales &amp; Waste</b>\n"
            "Just reply in one short line with what you bought, sold, and lost today:\n\n"
            "• <code>bought $48 sold $64 waste 18%</code>\n"
            "• <code>stock $35 sales $49 spoiled $6</code>\n\n"
            "<i>We check your numbers against typical spoilage ranges to build your Loan Readiness score.</i>"
        )
        await send_telegram_message(chat_id, guide, reply_markup=_main_menu_kb())
        return

    if text == BTN_VERIFY_PROOF:
        guide = (
            "💳 <b>Unlock a Lower Interest Rate (Verified Proof Only)</b>\n"
            "Manual self-claims get <b>0% discount</b>. Send any of these verified proofs:\n\n"
            "1️⃣ <b>Mobile-Money Payment (-2.0%):</b>\n"
            "<code>ref MPESA-994210 paid ColdHubs $10</code>\n\n"
            "2️⃣ <b>Recycler / Composter Pickup (-2.0%):</b>\n"
            "<code>pickup GreenCompost 12kg QR-8841</code>\n\n"
            "3️⃣ <b>Receipt Photo (-1.5%):</b>\n"
            "Snap a photo with the supplier name in the caption (e.g. <i>Sun King</i> or <i>ColdHubs</i>). "
            "Sending the same photo twice is automatically caught!"
        )
        await send_telegram_message(chat_id, guide, reply_markup=_main_menu_kb())
        return

    # Handle photo receipt uploads (Zero-API-Key SHA-256 + dHash!)
    receipt_bytes: bytes | None = None
    photos = msg.get("photo")
    if photos and TELEGRAM_BOT_TOKEN:
        file_id = photos[-1]["file_id"]
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getFile", params={"file_id": file_id})
                fpath = r.json()["result"]["file_path"]
                dl = await client.get(f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{fpath}")
                receipt_bytes = dl.content
        except Exception as exc:
            logger.warning("Could not download Telegram photo: %s", _safe_err(exc))

    result = process_seller_log(
        seller_id=int(existing_seller["id"]),
        raw_message=text or "[Receipt photo uploaded via Telegram]",
        source="telegram_live",
        receipt_bytes=receipt_bytes,
    )
    reply_text = result.get("bot_reply_html") or result["bot_reply"]
    await send_telegram_message(chat_id, reply_text, reply_markup=_main_menu_kb())


async def telegram_polling_loop(stop_event: asyncio.Event) -> None:
    """Resilient async long-polling loop for @rdm_ecopulse_bot."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_POLLING_ENABLED:
        logger.info("Telegram polling disabled or no token configured.")
        return

    await configure_telegram_commands()
    offset = 0
    logger.info("Starting live Telegram polling loop...")
    async with httpx.AsyncClient(timeout=35.0) as client:
        while not stop_event.is_set():
            try:
                r = await client.get(
                    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates",
                    params={"offset": offset, "timeout": 20},
                )
                if r.status_code == 200:
                    data = r.json()
                    for upd in data.get("result", []):
                        offset = max(offset, int(upd["update_id"]) + 1)
                        await _handle_telegram_update(upd)
                else:
                    await asyncio.sleep(5)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("Telegram poll retry (%s)", _safe_err(exc))
                await asyncio.sleep(5)
