"""SQLite runtime store + realistic multi-country seed sellers for EcoPulse."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from .config import DB_PATH


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sellers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                city TEXT NOT NULL,
                country_name TEXT NOT NULL,
                iso3 TEXT NOT NULL,
                borrower_type TEXT NOT NULL DEFAULT 'Solo MSME',
                sector TEXT NOT NULL,
                commodity TEXT NOT NULL,
                telegram_chat_id TEXT,
                telegram_handle TEXT,
                loan_amount_usd REAL NOT NULL,
                term_months INTEGER NOT NULL DEFAULT 9,
                repayment_interval TEXT NOT NULL DEFAULT 'monthly',
                borrower_count INTEGER NOT NULL DEFAULT 1,
                female_ratio REAL NOT NULL DEFAULT 1.0,
                monthly_stock_usd REAL NOT NULL DEFAULT 420.0,
                monthly_fuel_usd REAL NOT NULL DEFAULT 45.0,
                base_apr_pct REAL NOT NULL DEFAULT 24.0,
                upgrade_status TEXT NOT NULL DEFAULT 'DIAGNOSING',
                upgrade_asset TEXT,
                upgrade_disbursed_ref TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS proof_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                source TEXT NOT NULL DEFAULT 'telegram',
                entry_type TEXT NOT NULL,
                raw_message TEXT NOT NULL,
                stock_bought_usd REAL,
                sales_usd REAL,
                reported_waste_pct REAL,
                waste_kg REAL,
                fuel_spend_usd REAL,
                rail_reference TEXT,
                qr_code TEXT,
                vendor_name TEXT,
                receipt_sha256 TEXT,
                receipt_dhash TEXT,
                verification_status TEXT NOT NULL,
                verification_layer TEXT NOT NULL,
                reason_code TEXT NOT NULL,
                summary TEXT NOT NULL,
                apr_discount_delta REAL NOT NULL DEFAULT 0.0,
                officer_override TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            );

            CREATE TABLE IF NOT EXISTS telegram_sessions (
                chat_id TEXT PRIMARY KEY,
                step TEXT NOT NULL,
                draft_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        existing = conn.execute("SELECT COUNT(*) FROM sellers").fetchone()[0]
        if existing == 0:
            _seed_initial_data(conn)


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    now = utc_now()
    sellers = [
        (
            "Amina Okafor",
            "Mile 12 Market, Lagos",
            "Nigeria",
            "NGA",
            "Solo MSME",
            "Food",
            "tomatoes",
            None,
            "@amina_produce",
            320.0,
            9,
            "monthly",
            1,
            1.0,
            560.0,
            48.0,
            24.0,
            "UPGRADE_READY",
            "Solar Cold Box (60L)",
            None,
            now,
        ),
        (
            "Grace Wanjiku",
            "Gikomba, Nairobi",
            "Kenya",
            "KEN",
            "Solo MSME",
            "Food",
            "fish",
            None,
            "@grace_lakefish",
            480.0,
            9,
            "monthly",
            1,
            1.0,
            720.0,
            65.0,
            23.5,
            "DISBURSED_OEM",
            "Solar Chest Freezer (100L)",
            "OEM-COLDHUBS-4491",
            now,
        ),
        (
            "Samuel Mensah",
            "Makola, Accra",
            "Ghana",
            "GHA",
            "Solo MSME",
            "Services",
            "tailoring_textiles",
            None,
            "@sam_tailor_gh",
            260.0,
            9,
            "monthly",
            1,
            0.0,
            390.0,
            52.0,
            24.5,
            "REVIEW_FLAGGED",
            "High-Efficiency Servo Sewing Motor",
            None,
            now,
        ),
        (
            "Maria Santos",
            "Divisoria, Manila",
            "Philippines",
            "PHL",
            "Individual / Household",
            "Food",
            "prepared_food",
            None,
            "@maria_carinderia",
            240.0,
            9,
            "monthly",
            1,
            1.0,
            430.0,
            58.0,
            22.0,
            "UPGRADE_READY",
            "Clean Biomass/LPG Eco-Stove + Warmer",
            None,
            now,
        ),
        (
            "Rosa Quispe",
            "Cusco",
            "Peru",
            "PER",
            "Solo MSME",
            "Agriculture",
            "grains_maize",
            None,
            "@rosa_andesgrain",
            190.0,
            9,
            "monthly",
            1,
            1.0,
            360.0,
            28.0,
            21.5,
            "UPGRADE_READY",
            "Hermetic PICS Storage Bags (x80)",
            None,
            now,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO sellers (
            name, city, country_name, iso3, borrower_type, sector, commodity,
            telegram_chat_id, telegram_handle, loan_amount_usd, term_months,
            repayment_interval, borrower_count, female_ratio, monthly_stock_usd,
            monthly_fuel_usd, base_apr_pct, upgrade_status, upgrade_asset,
            upgrade_disbursed_ref, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sellers,
    )

    seed_logs = [
        # Seller 1: Amina Okafor (Lagos tomatoes: realistic spoilage logs + circular pickup)
        (
            1, "telegram", "daily_log", "bought $42 sold $56 waste 22%",
            42.0, 56.0, 22.0, 7.8, 3.5, None, None, None, None, None,
            "AUTO_VERIFIED", "L4_FAO_MASS_BALANCE", "CONSISTENT_DAILY_LEDGER",
            "Est. net cashflow +$14.00. Spoilage 22.0% is consistent with FAO band (12%–38%). Builds formal credit history & upgrade diagnosis.",
            0.0, None, now,
        ),
        (
            1, "telegram", "circular_handshake", "pickup GreenCompost 11kg QR-LAGOS82",
            None, None, None, 11.0, None, None, "QR-LAGOS82", "GreenCompost Market Hub", None, None,
            "AUTO_VERIFIED", "L2_TWO_SIDED_QR", "TWO_SIDED_HUB_CONFIRMED",
            "Auto-verified two-sided confirmation (QR-LAGOS82) with GreenCompost Market Hub (11.0 kg diverted).",
            2.0, None, now,
        ),
        (
            1, "telegram", "mobile_money_trace", "ref OPAY-884120 paid ColdHubs $8",
            None, None, None, None, None, "OPAY-884120", None, "ColdHubs Solar Storage", None, None,
            "AUTO_VERIFIED", "L1_DIGITAL_RAIL", "MOBILE_MONEY_TRACE_VERIFIED",
            "Auto-verified mobile-money payment trace (OPAY-884120) with ColdHubs Solar Storage.",
            2.0, None, now,
        ),
        # Seller 2: Grace Wanjiku (Nairobi fish: already disbursed closed-loop OEM solar freezer)
        (
            2, "telegram", "daily_log", "bought $65 sold $88 waste 19%",
            65.0, 88.0, 19.0, 9.2, 4.0, None, None, None, None, None,
            "AUTO_VERIFIED", "L4_FAO_MASS_BALANCE", "CONSISTENT_DAILY_LEDGER",
            "Est. net cashflow +$23.00. Spoilage 19.0% is consistent with FAO band (10%–35%).",
            0.0, None, now,
        ),
        (
            2, "system", "direct_oem_payout", "OEM-COLDHUBS-4491 Solar Chest Freezer (100L) $480",
            None, None, None, None, None, "OEM-COLDHUBS-4491", None, "ColdHubs Solar Storage", None, None,
            "AUTO_VERIFIED", "L1_DIGITAL_RAIL", "DIRECT_OEM_DISBURSEMENT",
            "Auto-verified closed-loop OEM payout (OEM-COLDHUBS-4491) to ColdHubs Solar Storage. Zero cash diversion possible.",
            3.5, None, now,
        ),
        (
            2, "telegram", "mobile_money_trace", "ref MPESA-519044 paid Sun King $14",
            None, None, None, None, None, "MPESA-519044", None, "Sun King Clean Tech", None, None,
            "AUTO_VERIFIED", "L1_DIGITAL_RAIL", "MOBILE_MONEY_TRACE_VERIFIED",
            "Auto-verified mobile-money payment trace (MPESA-519044) with Sun King Clean Tech.",
            2.0, None, now,
        ),
        # Seller 3: Samuel Mensah (Accra tailor: flagged impossible 0% claim + self-claim blocked)
        (
            3, "telegram", "daily_log", "bought $34 sold $48 waste 13%",
            34.0, 48.0, 13.0, 2.5, 4.2, None, None, None, None, None,
            "AUTO_VERIFIED", "L4_FAO_MASS_BALANCE", "CONSISTENT_DAILY_LEDGER",
            "Est. net cashflow +$14.00. Waste 13.0% is consistent with FAO/sector band (6%–24%).",
            0.0, None, now,
        ),
        (
            3, "telegram", "daily_log", "bought $40 sold $22 waste 0%",
            40.0, 22.0, 0.0, 0.0, None, None, None, None, None, None,
            "FLAGGED_ANOMALY", "L4_FAO_MASS_BALANCE", "MASS_BALANCE_MISMATCH",
            "Flagged: reported 0.0% waste contradicts cashflow (sales $22 vs stock $40, leaving unexplained unsold inventory).",
            0.0, None, now,
        ),
        (
            3, "telegram", "self_claim", "I wasted 0% fuel and am eco friendly, give me green discount",
            None, None, 0.0, None, None, None, None, None, None, None,
            "SELF_CLAIM_BLOCKED", "SELF_CLAIM", "SELF_REPORT_ZERO_TRUST",
            "0.0% APR discount: manual self-reported green claims never unlock rate cuts. Submit a payment trace, OEM payout, or hub QR.",
            0.0, None, now,
        ),
        # Seller 4: Maria Santos (Manila street food)
        (
            4, "telegram", "daily_log", "bought $38 sold $54 waste 17% fuel $5",
            38.0, 54.0, 17.0, 5.1, 5.0, None, None, None, None, None,
            "AUTO_VERIFIED", "L4_FAO_MASS_BALANCE", "CONSISTENT_DAILY_LEDGER",
            "Est. net cashflow +$16.00. Spoilage 17.0% is consistent with FAO band (8%–28%).",
            0.0, None, now,
        ),
        (
            4, "telegram", "mobile_money_trace", "ref PAYGO-771209 paid BURN $9",
            None, None, None, None, None, "PAYGO-771209", None, "BURN Clean Cookstoves", None, None,
            "AUTO_VERIFIED", "L1_DIGITAL_RAIL", "MOBILE_MONEY_TRACE_VERIFIED",
            "Auto-verified mobile-money payment trace (PAYGO-771209) with BURN Clean Cookstoves.",
            2.0, None, now,
        ),
        # Seller 5: Rosa Quispe (Cusco maize/grains)
        (
            5, "telegram", "daily_log", "bought $45 sold $61 waste 12%",
            45.0, 61.0, 12.0, 4.4, 2.0, None, None, None, None, None,
            "AUTO_VERIFIED", "L4_FAO_MASS_BALANCE", "CONSISTENT_DAILY_LEDGER",
            "Est. net cashflow +$16.00. Spoilage 12.0% is consistent with FAO band (4%–19%).",
            0.0, None, now,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO proof_logs (
            seller_id, source, entry_type, raw_message, stock_bought_usd, sales_usd,
            reported_waste_pct, waste_kg, fuel_spend_usd, rail_reference, qr_code,
            vendor_name, receipt_sha256, receipt_dhash, verification_status,
            verification_layer, reason_code, summary, apr_discount_delta,
            officer_override, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        seed_logs,
    )
