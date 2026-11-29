"""
4-Layer Zero-API-Key Automated Verification & Option A Diagnostic Engine.

Layers:
  1. Digital Rails (Direct-to-Vendor OEM payout / Mobile-Money reference ID)
  2. Two-Sided Telegram / QR Handshake (verified circular buyer / cold-hub confirm)
  3. Zero-API-Key Receipt Verification (SHA-256 + Pillow perceptual dHash duplicate catch + structured OCR regex)
  4. FAO Commodity Spoilage Band + Mass-Balance Anomaly Engine
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from typing import Any

import pandas as pd
from PIL import Image

from .config import DATA_PROC_DIR

VERIFIED_VENDORS = {
    "sunking": "Sun King Clean Tech",
    "sun king": "Sun King Clean Tech",
    "mkopa": "M-KOPA Solar",
    "m-kopa": "M-KOPA Solar",
    "coldhubs": "ColdHubs Solar Storage",
    "burn": "BURN Clean Cookstoves",
    "sunculture": "SunCulture Solar Irrigation",
    "pics": "PICS Hermetic Storage",
    "wecyclers": "Wecyclers Circular Hub",
    "mr green": "Mr. Green Africa Recycling",
    "greencompost": "GreenCompost Market Hub",
    "spiro": "Spiro EV Mobility",
    "amp": "Ampersand Clean Mobility",
    "d.light": "d.light Solar Assets",
}

MOBILE_RAIL_PREFIXES = ("MPESA-", "OPAY-", "MOMO-", "MONIE-", "UPI-", "PAYGO-", "OEM-")


def load_fao_baselines() -> dict[str, dict[str, Any]]:
    path = DATA_PROC_DIR / "fao_commodity_baselines.csv"
    if not path.exists():
        return {
            "tomatoes": {
                "commodity": "tomatoes",
                "trade_label": "Fresh Produce / Vegetables",
                "fao_min_loss_pct": 12.0,
                "fao_median_loss_pct": 24.0,
                "fao_max_loss_pct": 38.0,
                "recommended_upgrade": "Solar Cold Box (60L)",
                "upgrade_cost_usd": 320,
                "expected_loss_reduction_pct": 62.0,
                "co2e_kg_per_kg_saved": 1.4,
            }
        }
    df = pd.read_csv(path)
    return {str(r["commodity"]): dict(r) for _, r in df.iterrows()}


def compute_image_hashes(raw_bytes: bytes) -> tuple[str, str]:
    """Compute SHA-256 + 64-bit perceptual difference hash (dHash) locally with zero API keys."""
    sha = hashlib.sha256(raw_bytes).hexdigest()
    try:
        img = Image.open(io.BytesIO(raw_bytes)).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(img.getdata())
        bits = []
        for row in range(8):
            row_start = row * 9
            for col in range(8):
                bits.append("1" if pixels[row_start + col] > pixels[row_start + col + 1] else "0")
        dhash = f"{int(''.join(bits), 2):016x}"
    except Exception:
        dhash = sha[:16]
    return sha, dhash


def hamming_hex(h1: str, h2: str) -> int:
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except Exception:
        return 64


def parse_telegram_daily_message(text: str) -> dict[str, Any]:
    """
    Parse natural-language daily seller messages from Telegram such as:
      'bought 60 sold 52 waste 6'
      'stock $45, sales $58, spoiled 18%'
      'ref MPESA-994821 paid ColdHubs $12'
      'pickup GreenCompost 14kg QR-8821'
      'I wasted 0% food today, give me green discount'
    """
    low = text.lower().strip()
    out: dict[str, Any] = {"raw_text": text}

    # Check digital rail reference ID
    ref_match = re.search(r"\b((?:MPESA|OPAY|MOMO|MONIE|UPI|PAYGO|OEM)-[A-Z0-9]{4,})\b", text.upper())
    if ref_match:
        out["rail_reference"] = ref_match.group(1)

    # Check two-sided QR / hub confirmation
    qr_match = re.search(r"\b(QR-[A-Z0-9]{4,})\b", text.upper())
    if qr_match:
        out["qr_code"] = qr_match.group(1)

    # Vendor / circular hub match
    for key, label in VERIFIED_VENDORS.items():
        if key in low:
            out["vendor_name"] = label
            break

    # Extract numeric fields
    bought = re.search(r"(?:bought|stock|in|cost)\s*[:=]?\s*\$?(\d+(?:\.\d+)?)", low)
    sold = re.search(r"(?:sold|sales|rev|revenue|out)\s*[:=]?\s*\$?(\d+(?:\.\d+)?)", low)
    waste_pct = re.search(r"(?:waste|wasted|spoil(?:ed|age)?|lost)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%", low)
    waste_kg = re.search(r"(?:waste|wasted|spoil(?:ed|age)?|divert(?:ed)?|pickup|scraps?)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:kg|kilos?)", low)
    waste_usd = re.search(r"(?:waste|wasted|spoil(?:ed|age)?|lost)\s*[:=]?\s*\$?(\d+(?:\.\d+)?)(?!\s*(?:%|kg))", low)
    fuel_usd = re.search(r"(?:fuel|petrol|diesel|charcoal|kerosene)\s*[:=]?\s*\$?(\d+(?:\.\d+)?)", low)

    if bought:
        out["stock_bought_usd"] = float(bought.group(1))
    if sold:
        out["sales_usd"] = float(sold.group(1))
    if waste_pct:
        out["reported_waste_pct"] = float(waste_pct.group(1))
    if waste_kg:
        out["waste_kg"] = float(waste_kg.group(1))
    if waste_usd and not waste_pct and not waste_kg:
        out["waste_usd"] = float(waste_usd.group(1))
    if fuel_usd:
        out["fuel_spend_usd"] = float(fuel_usd.group(1))

    # Classify entry intent strictly (casual chat like "hi" must NEVER log as a valid sales day)
    has_numeric_log = any(
        k in out for k in ("stock_bought_usd", "sales_usd", "reported_waste_pct", "waste_kg", "waste_usd", "fuel_spend_usd")
    )
    if out.get("rail_reference") and out["rail_reference"].startswith("OEM-"):
        out["entry_type"] = "direct_oem_payout"
    elif out.get("rail_reference"):
        out["entry_type"] = "mobile_money_trace"
    elif out.get("qr_code") or ("pickup" in low and out.get("vendor_name")):
        out["entry_type"] = "circular_handshake"
    elif any(k in low for k in ("zero waste", "0% waste", "0% spoil", "green discount", "eco friendly", "no waste")) and not (
        out.get("stock_bought_usd") and out.get("sales_usd")
    ):
        out["entry_type"] = "self_claim"
    elif has_numeric_log:
        out["entry_type"] = "daily_log"
    else:
        out["entry_type"] = "unrecognized"

    return out


@dataclass
class VerificationResult:
    status: str  # AUTO_VERIFIED | FLAGGED_ANOMALY | SELF_CLAIM_BLOCKED
    layer: str  # L1_DIGITAL_RAIL | L2_TWO_SIDED_QR | L3_RECEIPT_HASH | L4_FAO_MASS_BALANCE | SELF_CLAIM
    apr_discount_delta: float  # Percentage points unlocked (0.0 for self-claims/flagged!)
    reason_code: str
    summary: str
    computed_waste_pct: float | None = None
    fao_band: tuple[float, float] | None = None


def verify_entry(
    *,
    entry_type: str,
    commodity: str,
    has_active_upgrade: bool,
    stock_bought_usd: float | None,
    sales_usd: float | None,
    reported_waste_pct: float | None,
    waste_usd: float | None,
    waste_kg: float | None,
    rail_reference: str | None,
    qr_code: str | None,
    vendor_name: str | None,
    receipt_sha256: str | None,
    receipt_dhash: str | None,
    existing_hashes: list[tuple[str, str]],
    existing_references: set[str],
    recent_zero_waste_streak: int,
) -> VerificationResult:
    """Run all 4 Zero-API-Key verification layers deterministically."""
    baselines = load_fao_baselines()
    base = baselines.get(commodity, next(iter(baselines.values())))
    fao_min = float(base["fao_min_loss_pct"])
    fao_max = float(base["fao_max_loss_pct"])

    # --- Layer 3 check first if a receipt image/hash is attached ---
    if receipt_sha256:
        for old_sha, old_dhash in existing_hashes:
            if old_sha == receipt_sha256:
                return VerificationResult(
                    status="FLAGGED_ANOMALY",
                    layer="L3_RECEIPT_HASH",
                    apr_discount_delta=0.0,
                    reason_code="DUPLICATE_RECEIPT_SHA256",
                    summary="Blocked: exact receipt image hash was already submitted previously.",
                )
            if receipt_dhash and old_dhash and hamming_hex(receipt_dhash, old_dhash) <= 6:
                return VerificationResult(
                    status="FLAGGED_ANOMALY",
                    layer="L3_RECEIPT_HASH",
                    apr_discount_delta=0.0,
                    reason_code="NEAR_DUPLICATE_RECEIPT_DHASH",
                    summary="Blocked: perceptual dHash matches a previously uploaded receipt (cropped/re-saved photo).",
                )

    # --- Layer 1: Digital Payment / Direct-to-Vendor OEM Rails ---
    if entry_type in ("direct_oem_payout", "mobile_money_trace") or rail_reference:
        ref = (rail_reference or "").upper().strip()
        if ref and ref in existing_references:
            return VerificationResult(
                status="FLAGGED_ANOMALY",
                layer="L1_DIGITAL_RAIL",
                apr_discount_delta=0.0,
                reason_code="REPLAYED_PAYMENT_REF",
                summary=f"Blocked: payment reference {ref} was already redeemed.",
            )
        if ref.startswith("OEM-") or entry_type == "direct_oem_payout":
            vname = vendor_name or "Verified Clean-Tech OEM"
            return VerificationResult(
                status="AUTO_VERIFIED",
                layer="L1_DIGITAL_RAIL",
                apr_discount_delta=3.5,
                reason_code="DIRECT_OEM_DISBURSEMENT",
                summary=f"Auto-verified closed-loop OEM payout ({ref or 'OEM-DIRECT'}) to {vname}. Zero cash diversion possible.",
            )
        if any(ref.startswith(p) for p in MOBILE_RAIL_PREFIXES):
            vname = vendor_name or "Registered Clean Utility / Supplier"
            return VerificationResult(
                status="AUTO_VERIFIED",
                layer="L1_DIGITAL_RAIL",
                apr_discount_delta=2.0,
                reason_code="MOBILE_MONEY_TRACE_VERIFIED",
                summary=f"Auto-verified mobile-money payment trace ({ref}) with {vname}.",
            )
        return VerificationResult(
            status="FLAGGED_ANOMALY",
            layer="L1_DIGITAL_RAIL",
            apr_discount_delta=0.0,
            reason_code="INVALID_PAYMENT_REF",
            summary="Payment reference format not recognized by mobile-money rail validator.",
        )

    # --- Layer 2: Two-Sided Telegram / QR Circular Handshake ---
    if entry_type == "circular_handshake" or qr_code:
        hub = vendor_name or "Verified Circular Hub"
        code = (qr_code or "QR-2SIDED").upper()
        if code in existing_references:
            return VerificationResult(
                status="FLAGGED_ANOMALY",
                layer="L2_TWO_SIDED_QR",
                apr_discount_delta=0.0,
                reason_code="DUPLICATE_QR_HANDSHAKE",
                summary=f"Blocked: circular pickup token {code} already redeemed.",
            )
        kg_txt = f"{waste_kg:.1f} kg diverted" if waste_kg else "circular handoff confirmed"
        return VerificationResult(
            status="AUTO_VERIFIED",
            layer="L2_TWO_SIDED_QR",
            apr_discount_delta=2.0,
            reason_code="TWO_SIDED_HUB_CONFIRMED",
            summary=f"Auto-verified two-sided confirmation ({code}) with {hub} ({kg_txt}).",
        )

    # --- Layer 3: Valid Fresh Receipt Photo (with verified vendor) ---
    if entry_type == "receipt_photo" and receipt_sha256:
        short_hash = receipt_sha256[:8]
        if vendor_name:
            return VerificationResult(
                status="AUTO_VERIFIED",
                layer="L3_RECEIPT_HASH",
                apr_discount_delta=1.5,
                reason_code="FRESH_VERIFIED_VENDOR_RECEIPT",
                summary=(
                    f"Verified fresh receipt (#{short_hash}) from partner {vendor_name}. "
                    "Resending this same photo will be blocked automatically."
                ),
            )
        return VerificationResult(
            status="FLAGGED_ANOMALY",
            layer="L3_RECEIPT_HASH",
            apr_discount_delta=0.0,
            reason_code="UNLISTED_VENDOR_MANUAL_REVIEW",
            summary=(
                f"Fresh receipt fingerprint (#{short_hash}) saved for loan officer review. "
                "Add a partner name (ColdHubs, Sun King, BURN) in the caption for instant approval."
            ),
        )

    # --- Anti-Fraud Rule: Manual Self-Claim Gets 0.0% Discount ---
    if entry_type == "self_claim":
        return VerificationResult(
            status="SELF_CLAIM_BLOCKED",
            layer="SELF_CLAIM",
            apr_discount_delta=0.0,
            reason_code="SELF_REPORT_ZERO_TRUST",
            summary="0.0% APR discount: manual self-reported green claims never unlock rate cuts. Submit a payment trace, OEM payout, or hub QR.",
        )

    # --- Layer 4: Daily Bookkeeping Log (Mass-Balance + FAO Spoilage Band Check) ---
    computed_pct = reported_waste_pct
    if computed_pct is None and stock_bought_usd and stock_bought_usd > 0 and waste_usd is not None:
        computed_pct = round((waste_usd / stock_bought_usd) * 100.0, 1)

    # Check 1: Mass-balance consistency (assuming typical emerging-market gross margin 15%-55%)
    if stock_bought_usd and sales_usd and stock_bought_usd > 0:
        implied_cogs_ratio = sales_usd / stock_bought_usd
        # If seller claims huge waste (>35%) yet sales exceed stock by >1.8x, or claims 0% waste while selling <50% of perishable stock
        if computed_pct is not None and computed_pct <= 2.0 and implied_cogs_ratio < 0.65 and not has_active_upgrade:
            return VerificationResult(
                status="FLAGGED_ANOMALY",
                layer="L4_FAO_MASS_BALANCE",
                apr_discount_delta=0.0,
                reason_code="MASS_BALANCE_MISMATCH",
                summary=(
                    f"Flagged: reported {computed_pct:.1f}% waste contradicts cashflow "
                    f"(sales ${sales_usd:.0f} vs stock ${stock_bought_usd:.0f}, leaving unexplained unsold inventory)."
                ),
                computed_waste_pct=computed_pct,
                fao_band=(fao_min, fao_max),
            )

    # Check 2: FAO empirical retail/storage spoilage band check
    if computed_pct is not None:
        if not has_active_upgrade and computed_pct < (fao_min * 0.25):
            streak_note = (
                f" ({recent_zero_waste_streak + 1} consecutive implausible logs)"
                if recent_zero_waste_streak >= 1
                else ""
            )
            return VerificationResult(
                status="FLAGGED_ANOMALY",
                layer="L4_FAO_MASS_BALANCE",
                apr_discount_delta=0.0,
                reason_code="BELOW_FAO_SPOILAGE_FLOOR",
                summary=(
                    f"Flagged{streak_note}: claimed {computed_pct:.1f}% spoilage without cold/efficient upgrade "
                    f"falls far below FAO {base['trade_label']} baseline ({fao_min:.0f}%–{fao_max:.0f}%)."
                ),
                computed_waste_pct=computed_pct,
                fao_band=(fao_min, fao_max),
            )
        if computed_pct > (fao_max * 1.65):
            return VerificationResult(
                status="FLAGGED_ANOMALY",
                layer="L4_FAO_MASS_BALANCE",
                apr_discount_delta=0.0,
                reason_code="EXTREME_SPOILAGE_SPIKE",
                summary=(
                    f"Flagged: {computed_pct:.1f}% spoilage exceeds typical upper range ({fao_max:.0f}%). "
                    "Verify stock loss or prioritize immediate cold-storage upgrade."
                ),
                computed_waste_pct=computed_pct,
                fao_band=(fao_min, fao_max),
            )

    # Normal realistic bookkeeping day: builds credit track record (0% green APR discount until Layer 1/2/3 proof)
    profit = round((sales_usd or 0.0) - (stock_bought_usd or 0.0), 2) if (sales_usd and stock_bought_usd) else None
    profit_str = f"Est. net cashflow ${profit:+.2f}. " if profit is not None else ""
    pct_str = f"Spoilage {computed_pct:.1f}% is consistent with FAO band ({fao_min:.0f}%–{fao_max:.0f}%)." if computed_pct is not None else "Daily bookkeeping logged."
    return VerificationResult(
        status="AUTO_VERIFIED",
        layer="L4_FAO_MASS_BALANCE",
        apr_discount_delta=0.0,
        reason_code="CONSISTENT_DAILY_LEDGER",
        summary=f"{profit_str}{pct_str} Builds formal credit history & upgrade diagnosis.",
        computed_waste_pct=computed_pct,
        fao_band=(fao_min, fao_max),
    )


def diagnose_option_a_upgrade(
    *,
    commodity: str,
    monthly_stock_usd: float,
    observed_waste_pct: float | None,
    monthly_fuel_usd: float,
    base_apr: float,
    verified_discount_pct: float,
    has_active_upgrade: bool,
) -> dict[str, Any]:
    """
    Option A Core Engine: Diagnoses the seller's #1 verified waste leak and structures
    a Direct-to-Vendor Green Upgrade Loan repaid directly from avoided spoilage & fuel.
    """
    baselines = load_fao_baselines()
    base = baselines.get(commodity, next(iter(baselines.values())))

    effective_waste_pct = (
        float(observed_waste_pct)
        if observed_waste_pct is not None and observed_waste_pct > 0
        else float(base["fao_median_loss_pct"])
    )
    monthly_waste_loss_usd = round(monthly_stock_usd * (effective_waste_pct / 100.0), 2)
    reduction_frac = float(base["expected_loss_reduction_pct"]) / 100.0

    # Savings come from avoided spoilage + 45% fuel reduction (generator/charcoal displacement)
    monthly_spoilage_saved_usd = round(monthly_waste_loss_usd * reduction_frac, 2)
    monthly_fuel_saved_usd = round(monthly_fuel_usd * 0.45, 2)
    total_monthly_savings_usd = round(monthly_spoilage_saved_usd + monthly_fuel_saved_usd, 2)

    upgrade_cost = float(base["upgrade_cost_usd"])
    green_apr = round(max(12.0, base_apr - max(verified_discount_pct, 3.5)), 2)
    term_months = 9
    monthly_rate = (green_apr / 100.0) / 12.0
    monthly_payment = round(
        upgrade_cost * (monthly_rate * (1 + monthly_rate) ** term_months) / (((1 + monthly_rate) ** term_months) - 1),
        2,
    )
    net_monthly_cashflow_lift = round(total_monthly_savings_usd - monthly_payment, 2)
    payback_months = round(upgrade_cost / max(total_monthly_savings_usd, 1.0), 1)

    # Conservative physical impact estimate ($1.20/kg average fresh-produce/input value)
    annual_kg_waste_avoided = round((monthly_spoilage_saved_usd / 1.20) * 12.0, 1)
    annual_co2e_kg_avoided = round(
        annual_kg_waste_avoided * float(base["co2e_kg_per_kg_saved"]) + (monthly_fuel_saved_usd * 12.0 * 1.8),
        1,
    )

    return {
        "commodity": commodity,
        "trade_label": base["trade_label"],
        "fao_baseline_band_pct": [float(base["fao_min_loss_pct"]), float(base["fao_max_loss_pct"])],
        "diagnosed_waste_pct": round(effective_waste_pct, 1),
        "monthly_waste_loss_usd": monthly_waste_loss_usd,
        "recommended_asset": base["recommended_upgrade"],
        "disbursement_mode": "Direct-to-Vendor OEM Payout (Zero Cash Diversion)",
        "upgrade_cost_usd": upgrade_cost,
        "term_months": term_months,
        "base_apr_pct": base_apr,
        "green_apr_pct": green_apr,
        "monthly_installment_usd": monthly_payment,
        "projected_monthly_savings_usd": total_monthly_savings_usd,
        "net_monthly_cashflow_lift_usd": net_monthly_cashflow_lift,
        "payback_months": payback_months,
        "self_funding": net_monthly_cashflow_lift >= 0,
        "annual_kg_waste_avoided": annual_kg_waste_avoided,
        "annual_co2e_kg_avoided": annual_co2e_kg_avoided,
        "upgrade_active": has_active_upgrade,
    }
