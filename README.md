# HeyMine AI Labs

HeyMine is a coding practice platform with a browser IDE, coding missions, AI tutoring, Supabase authentication and data, and execution for Python, Java, C, and C++.

## Architecture

- **Frontend:** existing static HTML, CSS, and JavaScript, hosted on Vercel. The frontend files are unchanged by the Flask migration.
- **Backend:** Python Flask API in `backend/app.py`, deployed on Render from `backend/Dockerfile`.
- **Database and authentication:** Supabase Auth and PostgreSQL, using the existing project and schema.
- **AI:** Groq API.
- **Code execution:** child processes inside the backend container with a five-second timeout.

The compiler supports guest use. Supabase is optional: bundled missions and their test cases are local, so guests can run and submit code without an account or database connection. Groq is also optional for code execution; without a Groq key, the compiler opens a bundled starter mission and AI teaching features are unavailable.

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

## Run the whole app locally on Windows

Install Python 3.10 or newer. To run the compiler locally, also install a JDK, GCC, and G++ and make sure `python`, `javac`, `gcc`, and `g++` are on `PATH`.

From Command Prompt at the repository root:

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
copy .env.example .env
notepad .env
.venv\Scripts\python.exe application.py
```

Enter your existing Supabase, Groq, and encryption values in `.env` if they are not already there. The app opens at `http://localhost:10000`: Flask serves both the existing frontend files and the API, and local page responses point to that local API. The source files in `frontend/` stay unchanged. The backend loads `backend/.env` first and then the repository-root `.env`; the backend-specific file takes precedence. Do not commit actual `.env` files.

## Docker

From the repository root:

```powershell
docker build -t heymine-flask .\backend
docker run --rm -p 10000:10000 --env-file .\backend\.env heymine-flask
```

The image installs Python dependencies, a JDK, GCC, and G++. It does not install Node.js.

## Render deployment

The root `render.yaml` defines the Flask Docker service and auto-deploys commits on `main`. In Render, create or sync the Blueprint from this repository. For a guest-only compiler, the Blueprint does not require database or AI credentials. Set `FRONTEND_URL` to the exact Vercel origin for production CORS.

Add these optional environment variables in Render to enable accounts, stored profiles/question cache, personal AI keys, and AI tutoring:

| Name | Value |
|---|---|
| `SUPABASE_URL` | Existing Supabase project URL |
| `SUPABASE_ANON_KEY` | Existing anon/public or publishable key |
| `SUPABASE_SERVICE_KEY` | Existing service role or secret key; backend only |
| `ENCRYPTION_KEY` | Existing 64-character hex AES-256 key |
| `GROQ_API_KEY` | Existing Groq API key |
| `FRONTEND_URL` | `https://heymineailabs.vercel.app` |

`FLASK_ENV=production`, `PORT=10000`, and `GROQ_MODEL` are set by the Blueprint. Keep secrets in Render’s Environment page, not in the repository. Because these credentials are optional, add them manually in the service’s Environment page when you want those features. Existing Render values are retained when the Blueprint is synced.

After deployment, check `https://<your-render-service>.onrender.com/health`. If the URL differs from `https://heymine-api.onrender.com`, update the existing frontend API URL in the HTML pages and redeploy Vercel.

When Supabase auth is enabled, in Supabase **Authentication → URL Configuration**, set the Site URL to the Vercel production origin and allow the Vercel `/login` and `/reset-password` redirect URLs.

## Security note

The runner removes backend secrets from the child process environment and limits each run to five seconds. Student code still executes in the backend container, so this is suitable for a hackathon demo, not a hardened public judge. A production judge should isolate each submission in a separate sandbox/container with network and filesystem restrictions.
