# 🧠 HeyMine AI Labs

> An AI-powered programming learning platform where students master coding through gamified milestone progression. Combines interactive milestone roadmap paths, detailed 10-test-case judging, version history drafts, a statistics dashboard, and personalized post-submission AI mentoring feedback.

---

## 🏗️ Deployment Architecture

```
Developer pushes to GitHub (main branch)
         │
         ▼
Render Blueprint (`render.yaml`) + Vercel Git integration
Backend Docker service — Node.js 22 + JDK + GCC + G++ + Python3
         │
    ┌────┴────┐
    ▼         ▼
Supabase    Groq API
(Auth +     (AI Mentor)
PostgreSQL)
         │
         ▼
Vercel (Frontend — Static HTML/CSS/JS)
```

---

## ✨ Features

### 1. 💻 Compiler & AI Mentor (`/compiler`)
- **Multi-language code execution**: Python, Java, C, C++ — runs directly on the server via `child_process` (no third-party execution API).
- **10-Test Case Judging**: Submissions judged against 5 visible and 5 hidden test cases.
- **AI Post-Submission Mentor**: Automatic post-submission feedback — code review, optimization suggestions, and time/space complexity analysis powered by Groq.
- **Conversational AI Tutor**: Inline chat for hints, explanations, and complexity queries.
- **Version History & Restore**: Revisit previously accepted submissions and restore code drafts.
- **Autosave Drafts**: Editor content saved to `localStorage` every 30 seconds.

### 2. 🔐 Authentication (`/login`, `/register`, `/settings`)
- Full auth flow: register, login, password reset, email confirmation.
- Powered by Supabase Auth.
- Per-user Groq API key management — stored AES-256-GCM encrypted in Supabase.

### 3. 📊 Statistics Dashboard (`/stats`)
- XP, coins, streak, acceptance rate overview.
- Submission heatmap (GitHub-style 90-day grid).
- Language usage breakdown.
- Badge showcase.

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Runtime | Node.js 22 |
| Backend Framework | Express.js |
| AI Integration | Groq SDK |
| Code Execution | `localExecutionService.js` (`child_process` — javac, gcc, g++, python) |
| Auth | Supabase Auth |
| Database | Supabase PostgreSQL |
| Key Encryption | AES-256-GCM |
| Container | Docker (`node:22-bookworm-slim` + default-jdk + gcc + g++ + python3) |
| Backend Host | Render Web Service (Docker) |
| Frontend Host | Vercel (static) |

---

## 📁 Project Structure

```
heymine-ai-labs/
├── render.yaml                         # Render Docker service + environment setup
├── config/                             # App configuration
├── controllers/
│   ├── authController.js               # Auth endpoints
│   ├── chatController.js               # AI tutor chat
│   ├── executionController.js          # Code run/submit
│   ├── groqController.js               # Groq AI integration
│   └── userController.js              # User profile & API key management
├── middlewares/                        # Auth middleware
├── models/                             # Data models
├── repositories/                       # Data access layer
├── routes/
│   └── api.js                          # All API routes
├── services/
│   ├── aiMentorService.js              # Post-submission AI feedback (Groq)
│   ├── judgeService.js                 # 10-case test engine
│   ├── localExecutionService.js        # child_process execution (javac/gcc/g++/python)
│   └── questionCacheService.js         # Supabase question cache
├── public/
│   ├── index.html                      # Landing page
│   ├── compiler.html                   # Coding workspace
│   ├── login.html / register.html      # Auth pages
│   ├── settings.html                   # API key management
│   ├── css/                            # Stylesheets
│   └── js/
│       ├── config.js                   # API_BASE_URL configuration
│       ├── auth.js                     # Auth flow
│       └── compiler.js                 # Compiler UI logic
├── utils/
│   └── testcaseValidator.js            # Output comparison
├── supabase/                           # Supabase schema/migrations
├── Dockerfile                          # node:22-bookworm-slim + JDK + GCC + G++ + Python3
├── .dockerignore
├── .env.example                        # Environment variable template
├── package.json
├── server.js                           # Express entry point
└── vercel.json                         # Vercel routing config
```

---

## 🚀 Local Development

### Prerequisites
- Node.js ≥ 18
- Docker (optional, for local container testing)

### Install & Start

```bash
# Clone the repo
git clone https://github.com/SadeHarshaVardhan/heymine_ai_labs.git
cd heymine_ai_labs

# Install dependencies
npm install

# Copy env template and fill in your values
cp .env.example .env
# Edit .env with your Supabase, Groq, and encryption keys

# Start development server
npm run dev
# → http://localhost:3000
```

### Local Docker Test

```bash
docker build -t heymine-local .
docker run -p 3000:3000 --env-file .env heymine-local
# → http://localhost:3000
```

---

## 🔑 Environment Variables

Copy `.env.example` to `.env` and fill in all values:

| Variable | Description |
|---|---|
| `PORT` | Server port (default: 3000) |
| `NODE_ENV` | `development` or `production` |
| `GROQ_API_KEY` | Groq API key (server-level fallback) |
| `GROQ_MODEL` | Groq model ID |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anon/public key |
| `SUPABASE_SERVICE_KEY` | Supabase service role/secret key (server only) |
| `ENCRYPTION_KEY` | 64-char hex key for AES-256-GCM |
| `FRONTEND_URL` | Vercel frontend URL (used for CORS) |

---

## 🚢 Production Deployment

The repository includes a Render Blueprint at `render.yaml`. In Render, create a new Blueprint from this GitHub repository and deploy the `main` branch. Render builds `backend/Dockerfile` with the repository's backend directory as its build context. Pushes to `main` trigger Render deploys; Vercel continues deploying the static frontend from `frontend/`.

The backend's expected URL is `https://heymine-api.onrender.com`. If Render assigns a different URL, update the `window._HEYMINE_API_BASE` value in the frontend HTML pages before deploying the frontend.

### Render environment values

Set these in the Render service's Environment page when prompted by the Blueprint. Use the existing Supabase project and Groq account values; do not put private keys in GitHub or source files.

| Variable | Value |
|---|---|
| `SUPABASE_URL` | Existing Supabase project URL |
| `SUPABASE_ANON_KEY` | Existing Supabase anon/public key |
| `SUPABASE_SERVICE_KEY` | Supabase service role/secret key (server only) |
| `ENCRYPTION_KEY` | Existing 64-character hex AES-256 key |
| `GROQ_API_KEY` | Groq API key |
| `FRONTEND_URL` | Exact Vercel production origin, e.g. `https://your-app.vercel.app` |

The Blueprint sets `NODE_ENV=production`, `PORT=10000`, and a default `GROQ_MODEL`. Render's free instance can spin down when idle, so the first request after inactivity may take longer. Upgrade the Render service plan if a warm backend is needed for the demo.

### Auth and callback URLs

Login, signup, password reset, and session validation continue to use the existing Supabase Auth project through the Node API. In Supabase Authentication URL Configuration, set the Site URL to the Vercel production origin and allow the Vercel origin plus its `/login` and `/reset-password` redirect paths. No Azure credentials are needed.

### Health Check

`GET https://heymine-api.onrender.com/health` should return `{"status":"ok", ...}` after the first Render deploy completes.

---

## 🔒 Security Notes

- User Groq API keys are encrypted with AES-256-GCM before storage in Supabase.
- CORS is restricted to `FRONTEND_URL` in production.
- All API routes are protected by Supabase JWT middleware.
- Secrets are set in Render's environment settings — never in code or workflow files.
