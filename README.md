# EcoPulse

**10Alytics Global Hackathon 2026 | Finance Track | UN SDG 12: Responsible Consumption and Production**

**Team RDM:** Yusuf Moshood (Team Lead), Teslim Shittu, Hanif Ibrahim

<p align="left">
  <img src="assets/ecopulse_logo.png" alt="EcoPulse Logo" width="72" />
</p>

EcoPulse is a green equipment loan platform for small market sellers and households. Sellers sign up and send daily sales, waste logs, and payment proofs in Telegram (`@rdm_ecopulse_bot`). Lenders review verified proofs, machine learning scores, and live projected impact and profit analytics in one clean web app. When a lender approves a loan, EcoPulse pays the clean equipment supplier directly.

---

## 1. The Problem

Small market sellers lose up to 38% of fresh stock to spoilage and spend high amounts on fuel. They want solar cold boxes, clean stoves, and safe storage, but banks reject them because they have no formal records. At the same time, green lenders fear fake green claims and cash diversion.

## 2. How EcoPulse Works

1. **Simple Telegram Signup and Daily Logs:** A seller completes a 6-step setup in `@rdm_ecopulse_bot`. After setup, the seller sends short daily sales logs, mobile payment codes, recycler QR codes, or receipt photos.
2. **4-Layer Automatic Proof Check (Zero External API Keys):** EcoPulse checks every entry locally before any rate cut is given.
3. **2 Machine Learning Models in Plain English:** Two calibrated XGBoost models score each seller for loan readiness and waste-saving fit. The app explains every score in simple everyday English.
4. **Direct Payment to the Equipment Supplier:** When the lender clicks **Approve & Pay Supplier**, funds go straight to the verified equipment supplier. The seller gets an instant confirmation on Telegram and repays the loan from monthly waste and fuel savings.

---

## 3. 4-Layer Anti-Fraud and Live Score Rules

Manual self-claims always receive a **0.0% interest rate cut** and are blocked.

| Entry Type | Verification Layer | Loan Readiness | Waste-Saving Fit | Interest Rate Cut |
| :--- | :--- | :---: | :---: | :---: |
| Manual self-claim (`0% waste`) | Zero-Trust Rule | `-4.0%` | `-3.5%` | `0.0%` (Blocked) |
| Normal daily sales and waste log | Layer 4: FAO Band & Cashflow Check | `+0.3%` | `0.0%` | `0.0%` (Builds history) |
| Fresh partner receipt photo | Layer 3: Local SHA-256 + dHash | `+0.8%` | `+1.5%` | `-1.5%` |
| Mobile payment reference (`MPESA-`, `OPAY-`, `MOMO-`) | Layer 1: Digital Rail Check | `+0.8%` | `+1.5%` | `-2.0%` |
| Two-sided recycler or hub pickup (`QR-...`) | Layer 2: Partner QR Check | `+0.8%` | `+1.5%` | `-2.0%` |
| Direct supplier payout (`OEM-...`) | Layer 1: Closed-Loop Payout | `+0.8%` | `+1.5%` | `-3.5%` |

- Maximum live boost is **`+6.0%`** for Loan Readiness and **`+8.0%`** for Waste-Saving Fit.
- Maximum verified rate discount is **`-7.5%`**, with an interest rate floor of **`12.0%`**.
- Re-used payment codes, re-used QR codes, and duplicate or re-saved receipt photos are blocked automatically.

---

## 4. Public Data Sources and ML Benchmarks

EcoPulse uses real public datasets joined on country `iso3` codes:
- **Kiva Live GraphQL API:** 4,494 resolved historical loans across 81 countries.
- **World Bank Global Findex (`source=28`):** Formal account and borrowing data across 151 economies.
- **IMF Financial Access Survey & World Bank WDI:** Bank access, GDP, power access, clean cooking gap, and phone access across 217 economies.
- **UN SDG 12 Official Statistics API:** Food waste index across 200 economies and e-waste recycling rates.
- **FAO Food Loss & Waste Baselines:** Normal spoilage ranges and equipment savings by trade type.

Both models use an **85/15 stratified train/test split** (`3,819` train rows, `675` held-out test rows).

### Model 1: Loan Readiness (`finance_qualified`, 60.1% positive rate)

| Algorithm | ROC-AUC | PR-AUC | F1 | Brier |
| :--- | ---: | ---: | ---: | ---: |
| **XGBoost (Winner, Calibrated AUC 0.8513)** | **0.8476** | **0.8885** | **0.8036** | **0.1526** *(cal)* |
| Random Forest | 0.8461 | 0.8899 | 0.7990 | 0.1601 |
| HistGradientBoosting | 0.8414 | 0.8796 | 0.8056 | 0.1618 |
| LightGBM | 0.8407 | 0.8816 | 0.7892 | 0.1620 |
| Logistic Regression | 0.8043 | 0.8675 | 0.7745 | 0.1834 |

### Model 2: Waste-Saving Fit (`sdg12_sustainable`, 18.4% positive rate, Zero-Leakage)

Model 2 strictly excludes `activity`, green `tags`, and loan descriptions to prevent data leakage. Output scores map to a `0-100%` percentile rank across all 4,494 borrowers.

| Algorithm | ROC-AUC | PR-AUC | F1 | Brier |
| :--- | ---: | ---: | ---: | ---: |
| **XGBoost (Winner, Calibrated AUC 0.8166)** | **0.8179** | **0.6233** | **0.5455** | **0.1096** *(cal)* |
| Random Forest | 0.8149 | 0.6023 | 0.5344 | 0.1424 |
| Logistic Regression | 0.8081 | 0.5560 | 0.5333 | 0.1724 |
| LightGBM | 0.8064 | 0.5938 | 0.4895 | 0.1383 |
| HistGradientBoosting | 0.8055 | 0.6006 | 0.5193 | 0.1451 |

---

## 5. Project Structure and Documentation

- **Backend API & Telegram Bot:** `backend/app/main.py`, `backend/app/server.py`, `backend/app/telegram_bot.py`, `backend/app/verification.py`, `backend/app/ml_service.py`, `backend/app/database.py`
- **Web App (React + TypeScript + Tailwind):** `frontend/src/App.tsx`, `frontend/src/components/UnderwritingView.tsx`, `frontend/src/components/AnalyticsView.tsx`, `frontend/src/components/NewSellerModal.tsx`
- **Cloud Deployment:** `Dockerfile`, `.dockerignore`, `requirements-prod.txt`, `railway.json`, `render.yaml`
- **ML Pipeline & Reproducible Notebook:** `ml/fetch_data.py`, `ml/train_models.py`, `ml/notebooks/ecopulse_ml_benchmarks.ipynb`
- **Automated Tests:** `tests/test_app.py` (7 end-to-end verification, ML, Telegram, and security tests)
- **Architecture & Security Guide:** [docs/ARCHITECTURE_AND_SECURITY.md](docs/ARCHITECTURE_AND_SECURITY.md)
- **Pitch Deck (12 Slides, PDF):** [docs/EcoPulse_Team_RDM_Pitch_Deck.pdf](docs/EcoPulse_Team_RDM_Pitch_Deck.pdf)
- **Demo Video (HD MP4, 2.37 MB):** [docs/EcoPulse_Team_RDM_Demo.mp4](docs/EcoPulse_Team_RDM_Demo.mp4)

---

## 6. Quick Start

Follow these steps to run EcoPulse on your computer:

```bash
# 1. Create a Python 3.11 environment and install packages
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Copy the sample environment file and add your Telegram token if you want live bot polling
cp .env.example .env

# 3. Optional: re-fetch public data and re-train both ML models
.venv/bin/python3 ml/fetch_data.py
.venv/bin/python3 ml/train_models.py

# 4. Build the web app
cd frontend && npm install && npm run build && cd ..

# 5. Run all automated tests
.venv/bin/pytest -v

# 6. Start the server (and live Telegram bot if TELEGRAM_POLLING_ENABLED=true)
./run.sh
```

Open `http://127.0.0.1:8000` in your browser. View the interactive API docs at `http://127.0.0.1:8000/docs`.
