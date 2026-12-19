# Resume Tracker — TalentEdge Resume Screening Agent

A recruiter-led resume screening workspace that compares uploaded PDF resumes with editable job requirements. It extracts candidate information, identifies matching and missing skills, shows supporting resume snippets, calculates explainable category scores, tracks recruiter review, and exports CSV or Excel reports.

## Architecture

- `frontend/`: React 19, Vite, React Router, Axios, Tailwind-ready responsive styling, Lucide icons, and Recharts.
- `backend/app/`: FastAPI REST API, Pydantic validation, SQLAlchemy ORM, PDF extraction, optional structured OpenAI extraction, scoring, and report generation.
- `backend/migrations/`: Alembic migration environment.
- `backend/uploads/`: private original PDF storage (generated at runtime; excluded from Git).
- Local mode uses SQLite so the application can be evaluated without external services. Set `DATABASE_URL` to a MySQL 8 SQLAlchemy URL for MySQL.

## Features

- Recruiter registration and sign-in with expiring signed bearer tokens.
- Relational candidate profile storage for skills, employment history, education, projects, score records, and recruiter review history.
- Create and edit job descriptions, required and preferred skills, experience range, education, and score weights.
- Multi-PDF uploads (up to 200 files per batch, 10 MB per PDF by default), file signature checks, SHA-256 duplicate detection, independent background processing, and task progress.
- PDF text extraction via PyMuPDF. Scanned PDFs report OCR availability; install Tesseract and Python OCR extras to enable OCR fallback.
- Optional OpenAI Structured Outputs resume parsing. Contact email/phone are redacted before model requests. Without an API key, local extraction runs without making a provider call.
- Exact skill matching, missing skill list, evidence snippets, and normalized score components. Related technologies are not silently treated as equivalent.
- Candidate filtering, profile and PDF preview, human review statuses, dashboard, analysis view, CSV export, and Excel export.
- Individual PDF candidate summaries and CSV reports.
- Protected characteristics are not scoring inputs. Scores are advisory and no candidate is automatically rejected.

## Prerequisites

- Python 3.12 or newer (the current development environment has Python 3.14).
- Node.js 20 or newer and npm.
- MySQL 8 for a shared deployment. SQLite is suitable for local evaluation.
- Optional: OpenAI API key, Redis/Celery for durable multi-process task distribution, and Tesseract OCR for scanned resumes.

## Setup

### Backend

```powershell
cd resume-screening/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `DATABASE_URL`, `AUTH_SECRET` (a long random secret), `OPENAI_API_KEY` (optional), `OPENAI_MODEL`, `MAX_UPLOAD_SIZE_MB`, `UPLOAD_DIR`, and `FRONTEND_URL` in `.env`. Use a MySQL URL such as `mysql+pymysql://user:password@localhost:3306/resume_screening`. Create the empty database first. Never commit `.env` or actual candidate data.

Initialize/update the schema and run the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Interactive Swagger docs: `http://localhost:8000/docs`. Health: `http://localhost:8000/api/health`.

### Frontend

```powershell
cd resume-screening/frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The default API endpoint is `http://localhost:8000/api`; configure `VITE_API_URL` at build time when the API is hosted elsewhere. Create a recruiter account in the sign-in screen.

### Redis and background processing

The MVP queues each accepted file as a FastAPI background task and processes up to four resumes concurrently; this supports demo and single-instance operation without a Redis service. `REDIS_URL` is reserved for deploying a durable Celery worker. For production batch durability/retries, move `process_batch` to a Celery task, run Redis, and configure worker concurrency/rate limits before accepting large batches.

## API overview

- `POST /api/auth/register`, `POST /api/auth/login`
- `POST /api/jobs/analyze` to propose editable requirements from a JD
- `GET/POST /api/jobs`, `GET/PUT/DELETE /api/jobs/{job_id}`
- `POST /api/resumes/upload`, `GET /api/resumes`, `GET /api/resumes/{resume_id}`, `GET /api/resumes/{resume_id}/file`, `DELETE /api/resumes/{resume_id}`
- `GET /api/analysis/status/{task_id}`
- `PATCH /api/resumes/{resume_id}/review`
- `GET /api/dashboard`
- `GET /api/reports/export/csv/{job_id}`, `/api/reports/export/excel/{job_id}`
- `GET /api/reports/export/candidate/{resume_id}`

Except health and authentication endpoints, routes require `Authorization: Bearer <token>`. FastAPI publishes request schemas and response documentation through Swagger.

## Scoring method

Default weights are skills 50%, experience 25%, projects 15%, education 10%. The scoring engine divides by the configured total, so custom weights normalize to 100. Skill coverage is exact matching against normalized spellings; it deliberately does not equate related tools. Experience score compares reported years to the role minimum. Project score is a capped count of extracted projects and does not determine project relevance. Education score checks the stated requirement against extracted education text (an exact phrase earns full credit; a matching key term earns partial credit); recruiters should verify this carefully. Each category has a raw score and weighted contribution in candidate details. A resume skill mention may not demonstrate proficiency; review the original resume and evidence.

## Tests and build

```powershell
cd resume-screening/backend
pytest
cd ..\frontend
npm test
npm run build
```

Unit tests do not require a live OpenAI key. The API integration test uses the configured local database; use an isolated database when running tests in a shared environment.

## Privacy and operations

Recruiter accounts are stored in the configured database. Set a strong `AUTH_SECRET`, require HTTPS in deployment, keep database and upload storage private, and restrict host access. Uploaded PDFs contain personal data; configure access controls, retention and deletion, encrypted backups, and candidate notice/authorization before production. The delete endpoint removes the database record and stored PDF. Avoid sending real candidate data to external AI until the provider account and privacy terms are approved. Logs exclude resume text and avoid logging personal identifiers.

The current single-process background queue is not durable across server restarts. MySQL, Redis/Celery, the Tesseract executable for OCR, TLS, data retention, monitoring, and production deployment all require operator configuration. The MVP local parser uses explicit skill mentions and heuristic profile extraction; validate its output against resumes before using live candidates.
"# resumetracker" 
