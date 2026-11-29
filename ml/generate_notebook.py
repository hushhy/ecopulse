"""Generate a clean reproducible Jupyter notebook documenting the 85/15 ML experiments."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NB_PATH = ROOT / "ml" / "notebooks" / "ecopulse_ml_benchmarks.ipynb"
NB_PATH.parent.mkdir(parents=True, exist_ok=True)

cells = [
    {
        "cell_type": "markdown",
        "metadata": {},
        "source": [
            "# EcoPulse: 10Alytics Global Hackathon 2026 (Finance Track · UN SDG 12)\n",
            "\n",
            "Reproducible end-to-end ML pipeline for:\n",
            "1. **Model 1: Formal Finance Qualification** (`finance_qualified`)\n",
            "2. **Model 2: SDG 12 Resource-Efficiency & Sustainable Potential** (`sdg12_sustainable`, zero-leakage structural & macro features)\n",
            "\n",
            "**Official Data Sources:** World Bank Global Findex (`source=28`), IMF FAS, World Bank WDI/WBES country indicators, UN SDG 12 API, Kiva Live GraphQL API (resolved loans only), and FAO Food Loss & Waste commodity spoilage baselines.\n",
        ],
    },
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [
            "import json\n",
            "import pandas as pd\n",
            "from pathlib import Path\n",
            "\n",
            "ROOT = Path('..').resolve().parent\n",
            "loans = pd.read_csv(ROOT / 'data/processed/kiva_resolved_loans.csv')\n",
            "macro = pd.read_csv(ROOT / 'data/processed/country_macro_sdg12.csv')\n",
            "with open(ROOT / 'ml/artifacts/benchmarks.json') as f:\n",
            "    bench = json.load(f)\n",
            "\n",
            "print(f'Resolved Kiva loans: {len(loans):,} across {loans[\"iso3\"].nunique()} countries')\n",
            "print(f'Country macro table: {len(macro)} economies')\n",
            "loans.head(3)\n",
        ],
    },
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [
            "# Model 1: Formal Finance Qualification (85/15 Test Leaderboard)\n",
            "m1 = bench['model_1_finance']\n",
            "print(f\"Winner: {m1['winner']} | Calibrated ROC-AUC: {m1['winner_calibrated_roc_auc']} | Brier: {m1['winner_calibrated_brier']}\")\n",
            "pd.DataFrame(m1['leaderboard'])\n",
        ],
    },
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [
            "# Model 2: SDG 12 Sustainable Potential (Zero-Leakage, 85/15 Test Leaderboard)\n",
            "m2 = bench['model_2_sdg12']\n",
            "print(f\"Winner: {m2['winner']} | Calibrated ROC-AUC: {m2['winner_calibrated_roc_auc']} | Brier: {m2['winner_calibrated_brier']}\")\n",
            "pd.DataFrame(m2['leaderboard'])\n",
        ],
    },
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [
            "# Top Global SHAP Feature Drivers\n",
            "print('--- Model 1 Top SHAP Drivers ---')\n",
            "display(pd.DataFrame(m1['top_shap_features']))\n",
            "print('--- Model 2 Top SHAP Drivers ---')\n",
            "display(pd.DataFrame(m2['top_shap_features']))\n",
        ],
    },
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [
            "# Top 15 Green Credit Opportunity Economies (Findex + IMF FAS + UN SDG 12)\n",
            "cols = ['country_name', 'iso3', 'region', 'green_credit_opportunity_score', 'findex_fin_account_pct', 'clean_cooking_gap_pct', 'sdg12_food_waste_hh_kg_pc']\n",
            "macro.sort_values('green_credit_opportunity_score', ascending=False)[cols].head(15)\n",
        ],
    },
]

nb = {
    "cells": cells,
    "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.11"},
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

with open(NB_PATH, "w") as f:
    json.dump(nb, f, indent=2)
print(f"[OK] Generated reproducible notebook at {NB_PATH}")
