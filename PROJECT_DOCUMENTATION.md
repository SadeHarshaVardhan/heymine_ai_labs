# HeyMine AI Labs — Current Engineering Notes

## Active architecture

- `frontend/` is the existing static HTML/CSS/JavaScript app. It remains hosted on Vercel and is not changed by the Flask backend migration.
- `backend/app.py` is the Flask API deployed to Render from `backend/Dockerfile`.
- Supabase provides email/password authentication and PostgreSQL. The existing schema is in `backend/supabase/schema.sql`.
- Groq powers problem generation, hints, chat, code review, and submission feedback.
- The backend container installs Python, Java, GCC, and G++ for code execution.
- `render.yaml` defines the Render web service and deploys commits pushed to `main`.

## Backend implementation

| File | Responsibility |
|---|---|
| `application.py` | Root local entry point that runs the complete local site and API |
| `backend/app.py` | Flask application, CORS, rate limits, health check, and frontend-compatible API routes |
| `backend/services/platform.py` | Supabase Auth/REST requests, profile access, Groq client setup, AES-GCM key encryption |
| `backend/services/learning.py` | Groq learning features and Supabase question caching |
| `backend/services/executor.py` | Python/Java/C/C++ compilation, execution, mission data, and judging |
| `backend/requirements.txt` | Flask and Python dependencies |
| `backend/Dockerfile` | Python runtime and Java/C/C++ toolchains for Render |
| `render.yaml` | Render service and runtime environment configuration |

## Frontend-compatible API

The Flask API keeps the route paths and JSON shapes used by `frontend/js/auth.js` and `frontend/js/compiler.js`:

- `POST /api/auth/register`, `/login`, `/logout`, `/forgot-password`, `/reset-password`
- `GET /api/user/me`; `PUT /api/user/apikey`, `/toggle-key`
- `GET /api/missions`, `/api/missions/<id>`, `/api/missions/<id>/hints`
- `POST /api/problem`, `/api/hint`, `/api/chat`, `/api/correct`, `/api/mentor/feedback`
- `POST /api/run`, `/api/submit`
- `GET /health`, `GET /version`

## Configuration

Local development loads `backend/.env` first, then the repository root `.env`. Render reads environment values from the service configuration, never from a checked-in file.

Production variable required for browser access:

- `FRONTEND_URL` (`https://heymineailabs.vercel.app`; used by CORS)

Optional variables for Supabase accounts, question cache, and AI features:

- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_KEY` (backend only; `SUPABASE_SERVICE_ROLE_KEY` is still accepted as an alias)
- `ENCRYPTION_KEY` (existing 64-character hex key; retain it to decrypt previously stored Groq keys)
- `GROQ_API_KEY`

The Render Blueprint also sets `FLASK_ENV=production`, `PORT=10000`, and `GROQ_MODEL`.

## Local run

From PowerShell at the repository root:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open `http://localhost:10000` for the complete local app. Flask serves the existing `frontend/` files and its APIs from the same origin; local HTML responses use the local API URL without modifying frontend source. Local execution also needs a JDK, GCC, and G++ available on `PATH`.

## Deploy

Push to `main`; Render and Vercel deploy from GitHub when their repository integrations are connected. Check the Render service's `/health` endpoint and then try signup, login, password reset, and code execution through the Vercel frontend.

## Code execution boundary

Submitted code is run in the backend container with a five-second process timeout, and backend environment secrets are not inherited by those subprocesses. The runner is not an isolated public judge. Before accepting untrusted public submissions at scale, move execution to per-submission sandboxes with network and filesystem restrictions.
