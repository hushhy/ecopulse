"""Live 2-model ML inference & per-borrower SHAP explainability service."""

from __future__ import annotations

import json
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap

from .config import ARTIFACTS_DIR, DATA_PROC_DIR


class MLService:
    """Loads calibrated Model 1 (Finance Qualification) and Model 2 (SDG 12 Potential)."""

    def __init__(self) -> None:
        self.m1: dict[str, Any] | None = None
        self.m2: dict[str, Any] | None = None
        self.m2_ref_probs: np.ndarray | None = None
        self.benchmarks: dict[str, Any] = {}
        self.country_df: pd.DataFrame = pd.DataFrame()
        self.country_by_iso3: dict[str, dict[str, Any]] = {}
        self._exp1: Any = None
        self._exp2: Any = None
        self.reload()

    def reload(self) -> None:
        cpath = DATA_PROC_DIR / "country_macro_sdg12.csv"
        if cpath.exists():
            self.country_df = pd.read_csv(cpath)
            self.country_by_iso3 = {
                str(r["iso3"]).upper(): {k: (None if pd.isna(v) else v) for k, v in r.items()}
                for r in self.country_df.to_dict(orient="records")
            }

        bpath = ARTIFACTS_DIR / "benchmarks.json"
        if bpath.exists():
            with open(bpath) as f:
                self.benchmarks = json.load(f)

        p1 = ARTIFACTS_DIR / "model_1_finance.joblib"
        p2 = ARTIFACTS_DIR / "model_2_sdg12.joblib"
        if p1.exists():
            self.m1 = joblib.load(p1)
            self._exp1 = self._build_explainer(self.m1)
        if p2.exists():
            self.m2 = joblib.load(p2)
            self._exp2 = self._build_explainer(self.m2)
        ref_p = ARTIFACTS_DIR / "m2_ref_probs.npy"
        if ref_p.exists():
            self.m2_ref_probs = np.load(ref_p)

    @staticmethod
    def _build_explainer(bundle: dict[str, Any]) -> Any:
        try:
            clf = bundle["raw_pipeline"].named_steps["clf"]
            if hasattr(clf, "feature_importances_") or clf.__class__.__name__.startswith(("LGBM", "XGB", "Hist", "RandomForest")):
                return shap.TreeExplainer(clf)
        except Exception:
            pass
        return None

    def _build_row(self, bundle: dict[str, Any], payload: dict[str, Any]) -> pd.DataFrame:
        iso3 = str(payload.get("iso3", "NGA")).upper()
        macro = self.country_by_iso3.get(iso3, {})
        defaults = bundle["feature_defaults"]

        loan_amt = float(payload.get("loan_amount_usd", 320.0))
        term = max(float(payload.get("term_months", 9.0)), 1.0)
        borr = max(float(payload.get("borrower_count", 1.0)), 1.0)
        gdp = float(macro.get("gdp_per_capita") or defaults.get("gdp_per_capita", 2000.0))
        gdp = max(gdp, 250.0)

        merged: dict[str, Any] = {
            **defaults,
            **{k: v for k, v in macro.items() if v is not None},
            "loan_amount_usd": loan_amt,
            "term_months": term,
            "borrower_count": borr,
            "is_individual": int(borr == 1),
            "female_ratio": float(payload.get("female_ratio", 1.0)),
            "loan_to_gdp_pc": round(loan_amt / gdp, 4),
            "monthly_installment_est": round(loan_amt / term, 2),
            "loan_per_borrower": round(loan_amt / borr, 2),
            "sector": str(payload.get("sector", "Food")),
            "repayment_interval": str(payload.get("repayment_interval", "monthly")),
            "region": str(macro.get("region") or payload.get("region") or defaults.get("region", "Sub-Saharan Africa")),
            "income_level": str(macro.get("income_level") or payload.get("income_level") or defaults.get("income_level", "Lower middle income")),
        }

        cols = bundle["num_features"] + bundle["cat_features"]
        row = {c: merged.get(c, defaults.get(c)) for c in cols}
        return pd.DataFrame([row])

    def _local_drivers(self, bundle: dict[str, Any], explainer: Any, X_row: pd.DataFrame, top_k: int = 5) -> list[dict[str, Any]]:
        pipe = bundle["raw_pipeline"]
        pre = pipe.named_steps["prep"]
        cat_cols = bundle["cat_features"]
        labels = bundle.get("friendly_labels", {})

        X_trans = pre.transform(X_row)
        raw_names = list(pre.get_feature_names_out())

        try:
            if explainer is not None:
                sv = explainer.shap_values(X_trans)
                if isinstance(sv, list):
                    vals = np.asarray(sv[1][0], dtype=float)
                elif sv.ndim == 3:
                    vals = np.asarray(sv[0, :, 1], dtype=float)
                else:
                    vals = np.asarray(sv[0], dtype=float)
            else:
                clf = pipe.named_steps["clf"]
                vals = np.asarray(clf.coef_[0] * X_trans[0], dtype=float)
        except Exception:
            return []

        grouped: dict[str, float] = {}
        for name, v in zip(raw_names, vals):
            clean = name.replace("num__", "").replace("cat__", "")
            base = clean
            for cat in cat_cols:
                if clean.startswith(f"{cat}_"):
                    base = cat
                    break
            grouped[base] = grouped.get(base, 0.0) + float(v)

        ranked = sorted(grouped.items(), key=lambda kv: abs(kv[1]), reverse=True)[:top_k]
        max_abs = max((abs(v) for _, v in ranked), default=1.0) or 1.0
        out = []
        for feat, val in ranked:
            raw_val = X_row.iloc[0].get(feat)
            if isinstance(raw_val, (int, float, np.number)) and not pd.isna(raw_val):
                display_val = f"{float(raw_val):.1f}" if abs(float(raw_val)) < 1000 else f"{float(raw_val):,.0f}"
            else:
                display_val = str(raw_val)
            out.append(
                {
                    "feature": feat,
                    "label": labels.get(feat, feat),
                    "value": display_val,
                    "impact": round(val, 4),
                    "strength_pct": round(min(100.0, (abs(val) / max_abs) * 100.0), 1),
                    "direction": "positive" if val >= 0 else "negative",
                }
            )
        return out

    @staticmethod
    def _layman_driver_sentence(feature: str, direction: str, country_name: str, sector: str, loan_amt: float) -> str:
        pos = direction == "positive"
        mapping: dict[str, tuple[str, str]] = {
            "loan_amount_usd": (
                f"A ${loan_amt:.0f} loan is small and easier to pay back.",
                f"A ${loan_amt:.0f} loan is fairly big for a small shop to pay back.",
            ),
            "loan_per_borrower": (
                "The amount owed per person is small and manageable.",
                "The amount owed by one person is on the high side.",
            ),
            "loan_to_gdp_pc": (
                f"The loan size is affordable for everyday earners in {country_name}.",
                f"The loan is quite big compared to what most people earn in {country_name}.",
            ),
            "term_months": (
                "The repayment time gives enough breathing room each month.",
                "The repayment window is tight, so monthly payments feel heavier.",
            ),
            "monthly_installment_est": (
                "Monthly payments are low enough to cover from normal sales.",
                "Monthly payments take a big bite out of monthly sales.",
            ),
            "sector": (
                f"{sector} shops usually have steady daily customers.",
                f"{sector} sales can go up and down from week to week.",
            ),
            "repayment_interval": (
                "Paying the same small amount every month makes it easier to stay on track.",
                "Uneven payment schedules make it harder to keep up.",
            ),
            "female_ratio": (
                "Women-run shops in our data pay back very reliably.",
                "Similar shops in our data have had a few more missed payments.",
            ),
            "is_individual": (
                "One owner running the shop keeps money simple to track.",
                "Because there is only one owner, there is no group backup if sales dip.",
            ),
            "borrower_count": (
                "Sharing responsibility across the group helps keep payments steady.",
                "Larger groups can be harder to coordinate on payment day.",
            ),
            "findex_formal_borrow_pct": (
                f"More people in {country_name} are used to paying back formal loans.",
                f"Few people in {country_name} have bank loan history, so daily logs really matter.",
            ),
            "findex_formal_or_mob_borrow_pct": (
                f"Mobile and bank loans are already common in {country_name}.",
                f"Most sellers in {country_name} still work in cash, so we rely more on proof.",
            ),
            "imf_branches_per_100k": (
                f"Banks and lenders are easy to reach in {country_name}.",
                f"There are few bank branches in {country_name}, so mobile check-ins are essential.",
            ),
            "mobile_subs_per_100": (
                f"Almost everyone in {country_name} uses a phone, making updates easy.",
                f"Phone access is lower in {country_name}, which can slow down check-ins.",
            ),
            "internet_users_pct": (
                f"Good internet access in {country_name} makes Telegram check-ins reliable.",
                f"Spotty internet in {country_name} can make regular updates harder.",
            ),
            "digital_readiness_index": (
                f"Mobile payments and messaging work smoothly in {country_name}.",
                f"Digital payments are still catching on in {country_name}.",
            ),
            "gdp_per_capita": (
                f"Customers in {country_name} spend steadily at local shops.",
                f"Shoppers in {country_name} have tight budgets, so keeping payments small helps.",
            ),
            "clean_cooking_access_pct": (
                f"Many people in {country_name} still need cleaner, cheaper cooking and power tools.",
                f"Clean cooking and power tools are already fairly common in {country_name}.",
            ),
            "clean_cooking_gap_pct": (
                f"Many shops and homes in {country_name} burn costly charcoal or fuel, so clean tools save real money.",
                f"Fewer people in {country_name} rely on dirty fuels, so fuel savings are smaller.",
            ),
            "electricity_access_pct": (
                f"Power cuts or missing grid power in {country_name} make solar equipment very useful.",
                f"Most places in {country_name} already have grid power, so solar saves less than off-grid areas.",
            ),
            "renewable_energy_pct": (
                f"Solar and clean equipment fit local energy needs in {country_name} well.",
                f"Clean power is already common in {country_name}, so the extra green boost is smaller.",
            ),
            "sdg12_food_waste_hh_kg_pc": (
                f"A lot of food spoils in {country_name}, so cooling and better storage save real stock.",
                f"Food spoilage is lower in {country_name} than in hotter or higher-waste markets.",
            ),
            "sdg12_ewaste_recycling_pct": (
                f"Recycling and reuse networks are active in {country_name}.",
                f"Local recycling drop-off points are still growing in {country_name}.",
            ),
            "rural_pop_pct": (
                f"Many shops in {country_name} are far from big power grids, so off-grid tools help a lot.",
                f"More city infrastructure in {country_name} means slightly less urgency for off-grid gear.",
            ),
            "agri_gdp_pct": (
                f"Fresh produce and farming are huge in {country_name}, so cutting spoilage pays off fast.",
                f"This economy relies less on fresh produce, so savings come mostly from cutting fuel.",
            ),
            "co2_per_capita": (
                f"Switching away from fuel-burning tools in {country_name} cuts a lot of smoke and emissions.",
                f"Fuel use per person is lower in {country_name}, so smoke savings are more modest.",
            ),
            "region": (
                f"{sector} shops in this region have a good track record with clean upgrades.",
                f"Lenders in this region look closely for extra proof before approving.",
            ),
            "income_level": (
                "Small equipment loans paid from savings work especially well in this market.",
                "Keeping monthly payments small is important in this market.",
            ),
            "partner_risk_rating": (
                "This type of loan has a safe track record.",
                "We keep a small safety cushion until more payment history builds.",
            ),
            "partner_arrears_rate": (
                "Similar borrowers usually pay on time.",
                "Similar loans sometimes have late payments.",
            ),
            "partner_default_rate": (
                "Very few similar loans go unpaid.",
                "Similar shops sometimes struggle to pay back without steady sales proof.",
            ),
            "partner_loans_posted": (
                "We have plenty of past data on shops like this.",
                "We have less past data on shops exactly like this one.",
            ),
        }
        pair = mapping.get(feature)
        if pair:
            return pair[0] if pos else pair[1]
        return (
            "The shop's numbers and local market look supportive."
            if pos
            else "A few local market factors keep this score cautious."
        )

    def _build_layman_explanation(
        self,
        *,
        kind: str,
        score_pct: float,
        drivers: list[dict[str, Any]],
        country_name: str,
        sector: str,
        loan_amt: float,
        consistent_logs: int,
        verified_proofs: int,
        flagged: int,
    ) -> dict[str, Any]:
        if kind == "finance":
            if score_pct >= 72:
                headline = "Our model says this seller looks ready to handle a small equipment loan."
            elif score_pct >= 55:
                headline = "Our model says this looks fairly good. A few more steady sales logs will make the loan safer."
            else:
                headline = "Our model says this looks risky right now. Wait for more steady sales proof before approving."
        else:
            if score_pct >= 60:
                headline = "Our model says clean equipment should save a lot of waste and fuel here."
            elif score_pct >= 35:
                headline = "Our model says an upgrade should cut daily spoilage or fuel bills."
            else:
                headline = "Our model says green savings are uncertain here. Wait for real payment or pickup proof first."

        positives: list[str] = []
        watchouts: list[str] = []
        for d in drivers:
            sentence = self._layman_driver_sentence(d["feature"], d["direction"], country_name, sector, loan_amt)
            if d["direction"] == "positive" and sentence not in positives and len(positives) < 2:
                positives.append(sentence)
            elif d["direction"] == "negative" and sentence not in watchouts and len(watchouts) < 2:
                watchouts.append(sentence)

        if kind == "finance":
            if consistent_logs > 0 or verified_proofs > 0:
                positives.append(
                    f"Her Telegram history ({consistent_logs} steady sales log(s) and {verified_proofs} verified proof(s)) builds trust."
                )
            if flagged > 0:
                watchouts.insert(
                    0,
                    f"{flagged} suspicious or unverified message(s) are lowering her score.",
                )
        else:
            if verified_proofs > 0:
                positives.append(
                    f"{verified_proofs} verified receipt(s) or partner pickup(s) prove real green habits."
                )
            if flagged > 0:
                watchouts.insert(
                    0,
                    f"{flagged} blocked self-claim or flagged message(s) are holding this score back.",
                )

        return {
            "headline": headline,
            "positives": positives[:3],
            "watchouts": watchouts[:2],
        }

    def score_seller(
        self,
        payload: dict[str, Any],
        verified_proofs_count: int = 0,
        flagged_anomalies_count: int = 0,
        consistent_logs_count: int = 0,
    ) -> dict[str, Any]:
        """Score a seller live with both trained models + behavioral verification adjustment."""
        if not self.m1 or not self.m2:
            return {
                "models_loaded": False,
                "finance_qualification_pct": 68.0,
                "sdg12_potential_pct": 72.0,
                "finance_drivers": [],
                "sdg12_drivers": [],
                "finance_explanation": {"headline": "Models loading.", "positives": [], "watchouts": []},
                "sdg12_explanation": {"headline": "Models loading.", "positives": [], "watchouts": []},
                "model_1_winner": "Pending",
                "model_2_winner": "Pending",
            }

        X1 = self._build_row(self.m1, payload)
        X2 = self._build_row(self.m2, payload)

        base_p1 = float(self.m1["calibrated_model"].predict_proba(X1)[0, 1]) * 100.0
        raw_p2 = float(self.m2["raw_pipeline"].predict_proba(X2)[0, 1])
        if self.m2_ref_probs is not None and len(self.m2_ref_probs) > 0:
            # Empirical percentile rank (0-100) against all 4,494 real borrowers across 81 countries
            base_p2 = float(np.searchsorted(self.m2_ref_probs, raw_p2, side="right") / len(self.m2_ref_probs)) * 100.0
        else:
            base_p2 = raw_p2 * 100.0

        # Bounded asymmetric behavioral adjustment from live Telegram verification
        # (trust builds slowly: +0.3%/daily log, +0.8%/verified proof; breaks fast: -4.0%/flag)
        fin_lift = min(6.0, consistent_logs_count * 0.3 + verified_proofs_count * 0.8) - min(15.0, flagged_anomalies_count * 4.0)
        sdg_lift = min(8.0, verified_proofs_count * 1.5) - min(12.0, flagged_anomalies_count * 3.5)

        p1 = round(float(np.clip(base_p1 + fin_lift, 5.0, 98.5)), 1)
        p2 = round(float(np.clip(base_p2 + sdg_lift, 5.0, 98.5)), 1)

        d1 = self._local_drivers(self.m1, self._exp1, X1, top_k=5)
        d2 = self._local_drivers(self.m2, self._exp2, X2, top_k=5)

        iso3 = str(payload.get("iso3", "NGA")).upper()
        macro = self.country_by_iso3.get(iso3, {})
        country_name = str(macro.get("country_name") or payload.get("country_name") or iso3)
        sector = str(payload.get("sector") or "Food")
        loan_amt = float(payload.get("loan_amount_usd") or 320.0)

        exp1 = self._build_layman_explanation(
            kind="finance",
            score_pct=p1,
            drivers=d1,
            country_name=country_name,
            sector=sector,
            loan_amt=loan_amt,
            consistent_logs=consistent_logs_count,
            verified_proofs=verified_proofs_count,
            flagged=flagged_anomalies_count,
        )
        exp2 = self._build_layman_explanation(
            kind="sdg12",
            score_pct=p2,
            drivers=d2,
            country_name=country_name,
            sector=sector,
            loan_amt=loan_amt,
            consistent_logs=consistent_logs_count,
            verified_proofs=verified_proofs_count,
            flagged=flagged_anomalies_count,
        )

        return {
            "models_loaded": True,
            "base_finance_ml_pct": round(base_p1, 1),
            "base_sdg12_ml_pct": round(base_p2, 1),
            "finance_qualification_pct": p1,
            "sdg12_potential_pct": p2,
            "behavioral_finance_delta": round(fin_lift, 1),
            "behavioral_sdg12_delta": round(sdg_lift, 1),
            "finance_drivers": d1,
            "sdg12_drivers": d2,
            "finance_explanation": exp1,
            "sdg12_explanation": exp2,
            "model_1_winner": self.m1["winner_algorithm"],
            "model_2_winner": self.m2["winner_algorithm"],
            "country_context": {
                "iso3": iso3,
                "country_name": country_name,
                "findex_account_pct": macro.get("findex_account_pct"),
                "findex_mobile_money_pct": macro.get("findex_mobile_money_pct"),
                "unbanked_gap_pct": macro.get("unbanked_gap_pct"),
                "green_credit_opportunity_score": macro.get("green_credit_opportunity_score"),
            },
        }

    def list_countries(self, region: str | None = None, search: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if self.country_df.empty:
            return []
        df = self.country_df.copy()
        # Keep economies with at least Findex OR WDI core metrics
        df = df[df["gdp_per_capita"].notna() | df["findex_account_pct"].notna()]
        if region and region.lower() != "all":
            df = df[df["region"].astype(str).str.lower() == region.lower()]
        if search:
            q = search.lower().strip()
            df = df[
                df["country_name"].astype(str).str.lower().str.contains(q, na=False)
                | df["iso3"].astype(str).str.lower().str.contains(q, na=False)
            ]
        df = df.sort_values("green_credit_opportunity_score", ascending=False, na_position="last").head(limit)
        records = []
        for r in df.to_dict(orient="records"):
            records.append({k: (None if pd.isna(v) else (round(float(v), 2) if isinstance(v, (float, np.floating)) else v)) for k, v in r.items()})
        return records


ml_service = MLService()
