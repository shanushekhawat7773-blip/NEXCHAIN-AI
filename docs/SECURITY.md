# NEXCHAIN AI — Security Architecture, OWASP Review & Operations Runbook

> **Honesty Statement:** No software system is impossible to hack. This document records the concrete security controls implemented, the automated scans actually executed, and the remaining medium/low risks requiring operational controls in production.

---

## 1. Security Controls Implemented

| Domain | Control Implemented | Location |
|---|---|---|
| **SQL Injection (CWE-89)** | All queries use bound SQLAlchemy parameters (`:param`); view & incremental table names resolve strictly from static allowlist dictionaries (zero interpolated SQL identifiers). | `src/database/queries.py`, `src/database/loader.py`, `api/routes.py` |
| **Input Validation** | Strict Pydantic v2 schemas (`Literal` enums, numeric bounds, string length caps), ISO `YYYY-MM-DD` date validation, `date_start <= date_end` enforcement. | `api/schemas.py`, `api/routes.py` |
| **Authentication** | Optional `X-API-Key` header verified using constant-time `hmac.compare_digest` (set `NEXCHAIN_API_KEY` in `.env` for production). | `api/routes.py` |
| **OWASP Security Headers** | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cache-Control: no-store`, `X-XSS-Protection: 0`, and `Content-Security-Policy` on JSON API routes. | `api/main.py` |
| **DoS / Resource Bounds** | Request body size cap (`MAX_REQUEST_BODY_BYTES`, default 64 KB → HTTP `413`), sliding-window per-IP rate limiter (`RATE_LIMIT_PER_MINUTE`, default 120/min → HTTP `429` + `Retry-After`), SQL pagination caps (`limit <= 5000`), parameter list cap (`<= 100`). | `api/main.py`, `src/database/queries.py` |
| **CORS Hardening** | Explicit origin allowlist via `CORS_ALLOWED_ORIGINS` (defaults to `localhost:8501` / `127.0.0.1:8501`), `allow_credentials=False`, methods restricted to `GET`, `POST`. | `api/main.py`, `src/config.py` |
| **AI Copilot Safety** | Zero arbitrary SQL/Python/shell execution; regex prompt-injection guardrail blocking instruction overrides, SQL DDL/DML, code execution, secret-disclosure attempts, and `<script>` payloads; 500-char input cap; deterministic offline fallback with no required API key. | `src/analytics/copilot.py` |
| **Model Integrity (Deserialization)** | SHA-256 checksum generated at training time (`delivery_risk_champion.sha256`) and verified with `hmac.compare_digest` before `joblib.load()` executes. | `src/ml/train.py`, `src/ml/predict.py` |
| **Path Traversal & File Safety** | `validate_csv_path()` blocks null bytes, `..` traversal, non-`.csv` extensions, and escapes outside project root; graceful handling for 0-byte and malformed CSV files. | `src/data_pipeline/ingestion.py` |
| **Error Exposure** | Global exception handler logs full details internally (`logs/nexchain.log`) and returns generic JSON/UI messages with no stack traces, DB URLs, or internal paths. | `api/main.py`, `app/main.py` |
| **Container Hardening** | Non-root user (`nexchain`), `no-new-privileges:true`, read-only data/model volume mounts (`:ro`), `HEALTHCHECK` probes, ports bound to `127.0.0.1` by default. | `Dockerfile`, `docker-compose.yml` |
| **Secrets Management** | Environment variables loaded via `.env` (gitignored); `.env.example` contains placeholders only; zero hardcoded credentials. | `.env.example`, `.gitignore`, `src/config.py` |

---

## 2. Automated Security & Dependency Scans Executed

### Bandit (Python SAST — `bandit -r src api app -ll`)
- **Initial scan (5,083 LOC):** 0 High, **1 Medium** (low confidence — `B608` in `src/database/loader.py:139` dynamic PK/table name string).
- **Remediation:** Replaced with static `_PK_SELECT_SQL` allowlist dictionary.
- **Re-scan result:** **Exit 0 — 0 High, 0 Medium, 0 Low issues.**

### `pip-audit` (Known CVE Vulnerability Scan on `requirements.txt`)
Executed `python -m pip_audit -r requirements.txt`:

| Package | Installed Version | Advisory ID | Fix Version Available | Mitigation / Risk Notes |
|---|---|---|---|---|
| `lightgbm` | `4.7.0` | `CVE-2026-92786` | None listed yet | **XGBoost** is the production champion model; LightGBM is used only offline during benchmark comparison (`run_training.py`) and is never loaded by the FastAPI server. |
| `pillow` | `13.0.0` | `CVE-2026-137940` | None listed yet | Transitive UI dependency (not directly invoked on untrusted user image uploads; NEXCHAIN AI accepts no image uploads). Monitor upstream patch release. |

---

## 3. Remaining Medium / Low Risks for Production

1. **In-memory rate limiter is single-process:** Multi-worker/multi-replica production deployments should move rate limiting to Redis or an API gateway / reverse proxy (e.g., Nginx, Envoy, Cloudflare).
2. **TLS / HTTPS termination:** Local development runs over HTTP. Production MUST terminate TLS 1.2+/1.3 at a reverse proxy and enable HSTS.
3. **Optional LLM prompt injection:** Even with regex guardrails and system instructions, any external LLM integration remains subject to novel jailbreaks; therefore NEXCHAIN AI never grants an LLM access to SQL execution, filesystem, or shell tools.
4. **Authentication scope:** API key auth protects `/api/v1/*` when `NEXCHAIN_API_KEY` is set. Multi-user enterprise deployments should add OAuth2/OIDC JWT auth with RBAC.
5. **SQLite concurrency:** SQLite works reliably for single-node local analytics (`timeout=15`). Concurrent heavy write workloads should migrate to **PostgreSQL** via `DATABASE_URL` with a least-privilege read-only DB role for the API service.

---

## 4. Database Backup, Restore & Migration Guidance

### SQLite (Local Default)
```bash
# Safe online backup (do not copy raw DB during active writes)
python -c "import sqlite3; src=sqlite3.connect('data/db/nexchain.db'); dst=sqlite3.connect('data/db/nexchain_backup.db'); src.backup(dst); dst.close(); src.close()"

# Restore from backup
cp data/db/nexchain_backup.db data/db/nexchain.db
```

### PostgreSQL (Production Extension)
```bash
# Backup
pg_dump --format=custom --file=nexchain_backup.dump "$DATABASE_URL"

# Restore
pg_restore --clean --if-exists --dbname="$DATABASE_URL" nexchain_backup.dump
```
For schema evolution in production PostgreSQL, pair SQLAlchemy models with **Alembic** migrations and separate `nexchain_etl` (read/write DDL) from `nexchain_api` (`SELECT`-only on analytical views).
