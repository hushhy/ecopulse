# EcoPulse Architecture and Security Guide

This document explains how EcoPulse works under the hood and how it protects user data, loan records, and secrets.

---

## 1. System Architecture

EcoPulse runs as one deployable application with four parts:

1. **FastAPI Backend (`backend/app/main.py`):** Serves the REST API, serves the built React web app, and starts the live Telegram polling loop on startup.
2. **Live Telegram Bot (`backend/app/telegram_bot.py`):** Handles 6-step seller signup, daily sales logs, verified proofs, receipt photos, and outbound loan approval alerts.
3. **4-Layer Verification Engine (`backend/app/verification.py`):** Checks every message and photo locally with zero external API keys.
4. **ML Inference Service (`backend/app/ml_service.py`):** Loads the two trained XGBoost models (`ml/artifacts/*.joblib`), computes SHAP feature drivers, and turns them into simple English explanations.

All live sellers, proof logs, and active signup sessions are stored locally in SQLite (`backend/data/runtime.db`).

---

## 2. Core API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns app status, model load state, and Telegram connection status. |
| `GET` | `/api/commodities` | Returns FAO spoilage baselines and recommended green equipment by trade. |
| `GET` | `/api/sellers` | Returns all sellers with live ML scores, explanations, upgrade math, and proof logs. |
| `POST` | `/api/sellers` | Adds a new seller case from the web app. |
| `PATCH` | `/api/sellers/{seller_id}` | Updates allowed loan terms for a seller. |
| `POST` | `/api/sellers/{seller_id}/telegram-message` | Runs a text log or proof through the 4-layer verification engine. |
| `POST` | `/api/sellers/{seller_id}/upload-receipt` | Uploads a receipt image (max 10 MB) and checks SHA-256 and perceptual dHash. |
| `POST` | `/api/logs/{log_id}/review` | Lets a loan officer approve, reject, or request proof on a flagged log. |
| `POST` | `/api/sellers/{seller_id}/approve-upgrade` | Issues a closed-loop Direct-to-Vendor payout (`OEM-...`) and alerts the seller on Telegram. |
| `GET` | `/api/global/benchmarks` | Returns held-out 85/15 ML benchmark leaderboards for both models. |
| `GET` | `/api/global/countries` | Returns country-level Findex, IMF FAS, WDI, and UN SDG 12 metrics. |
| `GET` | `/api/global/impact` | Returns live portfolio waste saved, emissions saved, payback time, and block rate. |

---

## 3. Security Controls

EcoPulse applies these security controls across code, storage, and deployment:

- **Secrets stay out of Git and Docker:** `.env`, `backend/data/runtime.db`, and `backend/data/uploads/` are listed in both `.gitignore` and `.dockerignore`. Only `.env.example` with placeholder text is committed.
- **Non-root container runtime:** The multi-stage `Dockerfile` builds the React app in Node 20 and runs the Python 3.11 server as a non-root user (`appuser`) via `python -m backend.app.server`.
- **Token redaction in logs:** If a Telegram network call fails, `_safe_err()` in `backend/app/telegram_bot.py` removes `TELEGRAM_BOT_TOKEN` before writing any warning to server logs.
- **No SQL injection:** All database queries use parameterized `?` placeholders. Dynamic column updates in `PATCH /api/sellers/{seller_id}` also check an explicit `ALLOWED_SELLER_UPDATE_COLS` whitelist.
- **Path traversal protection:** The SPA static file route resolves every requested path against `FRONTEND_DIST_DIR` and blocks any path outside `frontend/dist`.
- **Upload size limit:** Receipt uploads are capped at `10 MB` (`MAX_RECEIPT_BYTES`). Larger files are rejected with HTTP `413`.
- **Safe CORS and HTTP headers:** CORS uses explicit `ALLOWED_ORIGINS` with `allow_credentials=False`. Middleware adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
- **HTML escaping:** Dynamic user text sent to Telegram with `parse_mode="HTML"` is escaped through `html.escape()` with an automatic plain-text fallback.
- **Strict Telegram input guards:** Slash commands during signup are blocked from being saved as answers, countries are checked strictly against the 217-economy list, and casual chat messages never write to the loan ledger.

---

## 4. Verification and Testing

Run the full automated suite to check anti-fraud rules, ML scoring, Telegram signup guards, and HTTP security controls:

```bash
.venv/bin/pytest -v
```

All 7 test groups cover:
1. Self-claim blocking (`0.0%` discount).
2. FAO spoilage floor detection.
3. Local SHA-256 duplicate receipt blocking.
4. Mobile-money parsing and self-funding equipment payback math.
5. Live API endpoints and model outputs.
6. Telegram 6-step signup, command guards, country validation, and casual-chat gating.
7. Security headers, path traversal defense, and `10 MB` upload size enforcement.
