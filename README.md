# CareerLens AI — AI Job Recommendation Agent

> GitHub README title: **Ai-Job-Recommendation-Agent**

CareerLens AI is a full-stack **local** job recommendation platform built with FastAPI, PostgreSQL 18 + pgvector, Sentence Transformers, Google Gemini (optional), and React + TypeScript + Vite.

> **Project Status:** Phase 12 — Final Polish, Configuration Fixes & Project Closure (Implemented — Pending Final Verification)  
> **Deployment Scope:** **Local Docker deployment on Windows** (`http://127.0.0.1:8080` / `http://127.0.0.1:8001`). This is **not** a public production cloud deployment.

---

## Implemented Features

1. **FastAPI Backend & Health Monitoring (Phases 1–2)**
   - Service health, API status, PostgreSQL connectivity, and `pgvector` availability checks.
   - SQLAlchemy 2.x ORM models (`Candidate`, `Resume`, `Job`) with `VECTOR(384)` embedding columns.
2. **PDF Resume Processing & Skill Extraction (Phase 3)**
   - `POST /api/v1/resume/upload` validates PDF extension, file signature, and 5 MB max size using PyMuPDF (rejects empty, corrupted, spoofed, oversized, and image-only scanned PDFs).
   - Rule-based extraction of technical skills, programming languages, frameworks, databases, tools, education, experience, and projects.
   - Privacy-safe `GET /api/v1/resume` lists only metadata (`resume_id`, generated UUID filename, `skill_count`, `has_embedding`, `created_at`) — never candidate PII, raw text, or vectors.
3. **Job Ingestion & Synthetic Dataset (Phase 4)**
   - Single, batch, and CSV job ingestion endpoints plus search, filtering, and pagination.
   - Includes a labeled 550-row synthetic CSV dataset (`data/jobs_synthetic.csv`) for local testing.
4. **Local Embeddings & Vector Storage (Phase 5)**
   - Lazily loaded singleton `sentence-transformers/all-MiniLM-L6-v2` model producing L2-normalized **384-dimensional** vectors on CPU (safe GPU auto-detection fallback).
   - Batch embedding pipelines for jobs and resumes stored in PostgreSQL via `pgvector`.
5. **Semantic Job Recommendation Engine (Phase 6)**
   - Ranks stored jobs directly inside PostgreSQL using `pgvector`'s cosine distance operator (`<=>`).
   - Supports optional filters (`location`, `experience_level`, `job_type`, `company_name`), `top_k` (`1–50`), deterministic tie-breaking, and evaluation metrics (`Precision@K`, `Recall@K`, `MRR`).
6. **Deterministic Skill-Gap Analysis & Optional Gemini Explanations (Phase 7)**
   - Case- and whitespace-insensitive comparison between extracted `Resume.skills` categories (ignoring education/experience/project text) and job skills.
   - Optional Google Gemini (`google-genai`) structured JSON explanations using minimized, PII-free prompts with bounded retries, timeouts, and honest `unavailable_*` fallbacks.
7. **React + Vite Frontend (Phase 8)**
   - Pages: **Dashboard** (`/`), **Upload Resume** (`/upload`), **Job Recommendations** (`/recommendations`), **Live Jobs** (`/live-jobs`), **Live Matches** (`/live-recommendations`), **Skill Gap Analysis** (`/skill-gap`), and **Settings** (`/settings`).
   - Responsive desktop, tablet, and mobile layouts with route-level code splitting.
8. **Local Docker Deployment (Phase 9)**
   - Reuses the existing `ai-job-recommendation-db` PostgreSQL 18 + pgvector container and `ai_job_pgdata` volume.
   - Runs `careerlens-backend` (non-root `appuser`, port `8001`) and `careerlens-frontend` (Nginx SPA, port `8080`) with persistent Hugging Face model cache (`ai_job_hf_cache`) and upload staging volume (`ai_job_uploads`).
9. **Jooble India Live Job Search (Phase 10)**
   - `GET /api/v1/jobs/live` queries the official Jooble India REST API (`https://in.jooble.org/api/{key}`) strictly server-side with India-only location validation, HTML stripping, outbound URL validation (`http`/`https` only, no embedded credentials), bounded retries, and a 300s in-memory TTL cache.
   - External listings are **not** persisted to PostgreSQL.
10. **AI-Powered Recommendations for Live Indian Jobs (Phase 11)**
    - `GET /api/v1/recommendations/live/{resume_id}` ranks live Jooble India job listings against an uploaded resume (reusing its stored pgvector embedding or computing an in-memory fallback without writing to PostgreSQL).
    - Embeds each page's listings in one bounded batch via the cached singleton model, computes cosine similarity (`0–100`), identifies matching/missing skills, flags `short`/`missing` snippets honestly, and optionally adds Gemini explanations for up to the top 5 ranked items.
11. **Final Polish & Closure (Phase 12)**
    - Verified and updated default Gemini model to `gemini-3.1-flash-lite` (replacing retired `gemini-2.5-flash`).
    - Added short-circuit handling for permanent Gemini client errors (`400`/`401`/`403`/`404`) so failed configurations stop after one call instead of retrying every card.
    - Truncated long UUID filenames in the **Live Matches** resume `<select>` dropdown while preserving full filenames in tooltips/accessibility attributes.

---

## Architecture

```text
React + Vite + TypeScript (Nginx :8080)
        │  (REST / JSON, CORS-restricted)
        ▼
FastAPI Backend (Uvicorn :8001, non-root appuser)
  ├── PyMuPDF + Rule-Based Skill Extractor
  ├── Sentence Transformers (all-MiniLM-L6-v2, 384-dim, CPU, lazy singleton)
  ├── Jooble India Client (in-memory TTL cache, outbound URL validator, India-only)
  ├── Optional Gemini Client (google-genai, PII-free prompts, fail-fast on 404/401/403)
  └── SQLAlchemy 2.x ──► PostgreSQL 18 + pgvector (:5434 host / :5432 docker network)
```

---

## Technology Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x, `psycopg2-binary`, `pgvector`, Pydantic v2, Pydantic Settings, HTTPX
- **ML / NLP:** Sentence Transformers (`all-MiniLM-L6-v2`), PyTorch (CPU), PyMuPDF
- **Optional LLM:** Google Gemini via `google-genai` (default model: `gemini-3.1-flash-lite`)
- **Database:** PostgreSQL 18.7 with `pgvector 1.0.0` (Docker volume `ai_job_pgdata`)
- **Frontend:** React 18, TypeScript, Vite, React Router, Tailwind CSS, Lucide React, Recharts, Vitest, React Testing Library
- **Deployment:** Docker Compose & Nginx (local deployment)

---

## Prerequisites

- **Windows 10/11** with **Docker Desktop** running
- **Python 3.11+** (for running local scripts/backend tests)
- **Node.js 20+** and `npm` (for frontend dev/tests/build)
- Optional keys:
  - **Jooble India API key** from https://in.jooble.org/api/about (required for `/live-jobs` and `/live-recommendations`)
  - **Google Gemini API key** from Google AI Studio (optional; AI explanations degrade gracefully when absent)

---

## Environment Setup

Both `.env` and `.env.deploy` are **gitignored**. Never commit real passwords or API keys.

### Local Development (`.env`)
Copy `.env.example` → `.env` and fill in your values:
```env
DATABASE_URL=postgresql+psycopg2://career_app:your_password@localhost:5434/ai_job_recommendation
POSTGRES_PASSWORD=your_password
JOOBLE_API_KEY=your_jooble_india_api_key
GEMINI_API_KEY=
GEMINI_MODEL_NAME=gemini-3.1-flash-lite
```

### Local Docker Deployment (`.env.deploy`)
Copy `.env.deploy.example` → `.env.deploy` and fill in your values:
```env
BACKEND_HOST_PORT=8001
FRONTEND_HOST_PORT=8080
DATABASE_URL=postgresql+psycopg2://career_app:your_password@ai-job-recommendation-db:5432/ai_job_recommendation
VITE_API_BASE_URL=http://127.0.0.1:8001
CORS_ORIGINS=http://127.0.0.1:8080,http://localhost:8080,http://127.0.0.1:5173,http://localhost:5173
JOOBLE_API_KEY=your_jooble_india_api_key
JOOBLE_API_BASE_URL=https://in.jooble.org/api
JOOBLE_TIMEOUT_SECONDS=10
JOOBLE_MAX_RETRIES=1
JOOBLE_CACHE_TTL_SECONDS=300
GEMINI_API_KEY=
GEMINI_MODEL_NAME=gemini-3.1-flash-lite
GEMINI_TIMEOUT_SECONDS=15
GEMINI_MAX_RETRIES=1
```

### Jooble India API Configuration
- Register a country-specific Indian key at https://in.jooble.org/api/about.
- Store `JOOBLE_API_KEY` **only** in `.env` / `.env.deploy`. Never expose it in `frontend/.env` or any `VITE_*` variable.
- Outbound `httpx` and `httpcore` loggers are pinned to `WARNING` in `app/main.py` so Jooble's URL-path API key is never logged.

### Optional Gemini Configuration
- Leave `GEMINI_API_KEY` blank to run strictly deterministically (semantic similarity + rule-based skill gaps).
- When configured, `GEMINI_MODEL_NAME` defaults to `gemini-3.1-flash-lite` (verified live against Google's API after `gemini-2.5-flash` was retired for new users).
- Gemini never modifies numerical match scores or ranking. On permanent errors (`400`/`401`/`403`/`404` or missing key), the backend stops calling Gemini for remaining cards in that request and returns an honest `unavailable_*` status.

---

## Local Docker Startup & Operations

> **Database safety:** Never run `docker compose down -v`. That deletes persistent volumes.

```powershell
# Start or rebuild CareerLens application containers (preserves existing PostgreSQL container)
.\scripts\start-local-deployment.ps1

# Or rebuild app services directly
docker compose -f docker-compose.app.yml --env-file .env.deploy up -d --build backend frontend

# Check status
.\scripts\local-deployment-status.ps1

# Stop only app containers (preserves PostgreSQL and all volumes)
.\scripts\stop-local-deployment.ps1
```

### Persistent Volumes
| Volume | Container Path | Purpose |
| :--- | :--- | :--- |
| `ai_job_pgdata` | `/var/lib/postgresql` (`ai-job-recommendation-db`) | PostgreSQL 18 data — **never delete** |
| `ai_job_uploads` | `/app/uploads` (`careerlens-backend`) | Controlled temporary upload staging |
| `ai_job_hf_cache` | `/app/.cache/huggingface` (`careerlens-backend`) | Cached `all-MiniLM-L6-v2` weights |

---

## Application URLs

- **Frontend UI:** http://127.0.0.1:8080
- **Backend API:** http://127.0.0.1:8001
- **Swagger OpenAPI Docs:** http://127.0.0.1:8001/docs
- **Health Check:** http://127.0.0.1:8001/health
- **Database Health:** http://127.0.0.1:8001/api/v1/database/health

---

## API Overview

| Method & Path | Purpose |
| :--- | :--- |
| `GET /` · `GET /health` · `GET /api/v1/status` | Service metadata and health |
| `GET /api/v1/database/health` | PostgreSQL and `pgvector` connectivity |
| `GET /api/v1/resume` | Privacy-safe uploaded resume summaries |
| `POST /api/v1/resume/upload` | Upload & parse PDF resume (max 5 MB) |
| `GET /api/v1/jobs` · `GET /api/v1/jobs/{job_id}` | Search/filter stored jobs |
| `POST /api/v1/jobs` · `/batch` · `/ingest-csv` | Job ingestion endpoints |
| `GET /api/v1/jobs/live` | Live Indian job search (Jooble India, cached 300s) |
| `POST /api/v1/embeddings/jobs` · `/resumes` | Generate & persist 384-dim embeddings |
| `GET /api/v1/embeddings/status` | Embedding model & coverage status |
| `POST /api/v1/recommendations` · `GET /{resume_id}` | Semantic recommendations via `pgvector` |
| `GET /api/v1/recommendations/live/{resume_id}` | Rank live Jooble India jobs for a resume (`keyword`, `location`, `page`, `limit`, `top_k`, `include_ai_explanation`) |
| `POST /api/v1/recommendations/{resume_id}/ai-analysis` | Skill gaps + optional Gemini explanations for stored recommendations |

---

## Scoring & Methodology Notes

- **Semantic similarity is NOT a hiring probability:** Both stored (`pgvector`) and live match scores (`0.00–100.00`) are derived from `cosine_distance = 1 - cosine_similarity`, clamped to `[0, 1]`, and multiplied by `100`. They measure vector-space textual similarity only.
- **Live snippets vs. full job descriptions:** Live recommendations operate on Jooble's short listing snippets, not necessarily full employer job descriptions. Short (`<40` chars) and missing snippets are flagged explicitly, and when no dictionary skills appear in a snippet, `skill_coverage_percentage` is returned as `null` rather than `0%`.
- **Missing skills wording:** Missing skills mean *"not detected in the uploaded resume"* by rule-based extraction — not proof that a candidate lacks those skills.

---

## Running Tests

### Backend (Pytest)
```powershell
# Isolated PostgreSQL integration tests require TEST_DATABASE_URL pointing to a disposable test DB
$env:TEST_DATABASE_URL="postgresql+psycopg2://career_app:your_password@localhost:5434/ai_job_recommendation_test"
.\venv\Scripts\python.exe -m pytest -v
```
*(All external Jooble, Gemini, and mocked unit tests do not consume API quota or modify the main database.)*

### Frontend (Vitest + Production Build)
```powershell
cd frontend
npx vitest run
npm run build
```

---

## Security Guidance

- Keep `.env` and `.env.deploy` out of Git (verified ignored by `.gitignore`).
- Never place `JOOBLE_API_KEY`, `GEMINI_API_KEY`, or database passwords in frontend code or `VITE_*` variables.
- If a key is ever printed in logs or shared accidentally, rotate it immediately and recreate the container.
- Outbound job `Apply Now` links are validated strictly as `http://`/`https://` URLs with no embedded credentials and opened with `rel="noopener noreferrer"`.
- No user authentication is implemented in this V1 local deployment; do not expose this stack directly to the public internet without adding auth, TLS, rate limiting, and secret management.

---

## Troubleshooting

- **First embedding/matching request takes several seconds:** `all-MiniLM-L6-v2` loads lazily on CPU into a singleton on first use (~5s+ warm disk cache; longer on an empty `ai_job_hf_cache` volume). Subsequent requests reuse the loaded model.
- **Port `8001` or `8080` already in use:** Adjust `BACKEND_HOST_PORT` / `FRONTEND_HOST_PORT` in `.env.deploy`, update `VITE_API_BASE_URL` and `CORS_ORIGINS`, and rebuild app containers.
- **Jooble `429` rate limit or `503` unconfigured:** Confirm `JOOBLE_API_KEY` is set in `.env.deploy`, wait briefly on `429`, and rebuild/restart `careerlens-backend`.
- **Gemini `unavailable_permanent_error`:** Check `GEMINI_MODEL_NAME` (currently `gemini-3.1-flash-lite`) and API key validity in `.env.deploy`; core semantic matching continues unaffected.
- **Database connection failure:** Ensure `ai-job-recommendation-db` is healthy (`docker ps --filter name=ai-job-recommendation-db`) and URL-encode special characters in `DATABASE_URL`.

---

## Known Limitations

- **Local deployment only:** Designed for local Windows Docker execution without user authentication, HTTPS termination, or cloud autoscaling.
- **Live snippet coverage & per-page ranking:** Live Jooble matching ranks only the `limit` (`≤50`) listings fetched for the requested page using provider snippets rather than full employer descriptions.
- **Optional fields from Jooble:** Salary and employment type are frequently omitted upstream and shown only when present.
- **In-memory provider cache:** Jooble responses are cached in memory per backend process (`128` entries, `300s` TTL) and cleared on restart.
- **Pre-existing pytest warning:** One `SAWarning` (`transaction already deassociated from connection`) in `tests/test_database.py:278`.
- **Rule-based skill dictionary:** Niche or newly coined technologies outside `DEFAULT_SKILLS_CONFIG` are not detected by deterministic skill-gap comparison.
