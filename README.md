# HeyMine AI Labs

HeyMine is a coding practice platform with a browser IDE, coding missions, AI tutoring, Supabase authentication and data, and execution for Python, Java, C, and C++.

## Architecture

- **Frontend:** existing static HTML, CSS, and JavaScript, hosted on Vercel. The frontend files are unchanged by the Flask migration.
- **Backend:** Python Flask API in `backend/app.py`, deployed on Render from `backend/Dockerfile`.
- **Database and authentication:** Supabase Auth and PostgreSQL, using the existing project and schema.
- **AI:** Groq API.
- **Code execution:** child processes inside the backend container with a five-second timeout.

GitHub `main` is the source for the Render Blueprint and Vercel deployments. The API routes and JSON response shapes remain compatible with the current frontend.

## Backend routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Render health check |
| POST | `/api/auth/register` | Create a Supabase Auth account |
| POST | `/api/auth/login` | Sign in |
| POST | `/api/auth/forgot-password` | Send a reset email |
| POST | `/api/auth/reset-password` | Set a new password from the reset token |
| GET / PUT | `/api/user/me`, `/api/user/apikey`, `/api/user/toggle-key` | Profile and personal Groq key settings |
| GET | `/api/missions`, `/api/missions/<id>`, `/api/missions/<id>/hints` | Local mission content |
| POST | `/api/problem`, `/api/hint`, `/api/chat`, `/api/correct`, `/api/mentor/feedback` | AI learning features |
| POST | `/api/run`, `/api/submit` | Execute code and judge submissions |

## Local development on Windows

Install Python 3.10 or newer. To run the compiler locally, also install a JDK, GCC, and G++ and make sure `python`, `javac`, `gcc`, and `g++` are on `PATH`.

From the repository root in PowerShell:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend\.env with your existing Supabase, Groq, and encryption values
python app.py
```

The API runs at `http://localhost:10000`. The backend loads `backend/.env` first and then the repository-root `.env` for compatibility. The backend-specific file takes precedence. Do not commit either actual `.env` file.

You can serve the unchanged frontend with the static hosting method you already use. For local frontend testing, its origin must be included in the backend CORS allowlist; the default allows common localhost ports.

## Docker

From the repository root:

```powershell
docker build -t heymine-flask .\backend
docker run --rm -p 10000:10000 --env-file .\backend\.env heymine-flask
```

The image installs Python dependencies, a JDK, GCC, and G++. It does not install Node.js.

## Render deployment

The root `render.yaml` defines the Flask Docker service and auto-deploys commits on `main`. In Render, create or sync the Blueprint from this repository. Set these service environment variables in Render:

| Name | Value |
|---|---|
| `SUPABASE_URL` | Existing Supabase project URL |
| `SUPABASE_ANON_KEY` | Existing anon/public or publishable key |
| `SUPABASE_SERVICE_KEY` | Existing service role or secret key; backend only |
| `ENCRYPTION_KEY` | Existing 64-character hex AES-256 key |
| `GROQ_API_KEY` | Existing Groq API key |
| `FRONTEND_URL` | Exact production Vercel origin |

`FLASK_ENV=production`, `PORT=10000`, and `GROQ_MODEL` are set by the Blueprint. Keep secrets in Render’s Environment page, not in the repository. If the Blueprint already exists, add new `sync: false` values manually in the service’s Environment page.

After deployment, check `https://<your-render-service>.onrender.com/health`. If the URL differs from `https://heymine-api.onrender.com`, update the existing frontend API URL in the HTML pages and redeploy Vercel.

In Supabase **Authentication → URL Configuration**, set the Site URL to the Vercel production origin and allow the Vercel `/login` and `/reset-password` redirect URLs.

## Security note

The runner removes backend secrets from the child process environment and limits each run to five seconds. Student code still executes in the backend container, so this is suitable for a hackathon demo, not a hardened public judge. A production judge should isolate each submission in a separate sandbox/container with network and filesystem restrictions.
