"""HeyMine AI Labs Flask API. Frontend files remain hosted and built by Vercel."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, make_response, request, send_from_directory
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import HTTPException

# Local developer setup supports both existing env file locations. Container env
# variables from Render take precedence over values in either file.
BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(BACKEND_DIR.parent / ".env", override=False)

from services.executor import execute, get_hints, get_mission, judge, list_stages  # noqa: E402
from services.learning import chat, correct_code, generate_problem, mentor_feedback, tests_for  # noqa: E402
from services.platform import (  # noqa: E402
    SUPABASE_ANON_KEY,
    SUPABASE_SERVICE_KEY,
    SUPABASE_URL,
    ServiceError,
    auth_request,
    encrypt_secret,
    get_user,
    profile_for,
    public_profile,
    public_user,
    rest_request,
)


app = Flask(__name__, static_folder=None)
STARTED_AT = time.monotonic()
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
allowed_origins = [frontend_url] if frontend_url else []
allowed_origins += [
    "http://localhost:3000", "http://localhost:5173", "http://localhost:5500",
    "http://localhost:8080", "http://127.0.0.1:3000", "http://127.0.0.1:5173",
    "http://127.0.0.1:5500", "http://127.0.0.1:8080",
]
CORS(app, origins=allowed_origins, supports_credentials=True)
limiter = Limiter(get_remote_address, app=app, default_limits=["120 per minute"], storage_uri="memory://")


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


def json_body():
    return request.get_json(silent=True) or {}


def current_user(required=False):
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        if required:
            raise ServiceError("Authentication required", 401)
        return None
    token = header[7:].strip()
    if not token:
        if required:
            raise ServiceError("Authentication required", 401)
        return None
    try:
        return get_user(token)
    except ServiceError:
        if required:
            raise ServiceError("Invalid or expired session", 401)
        return None


def auth_required(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        user = current_user(required=True)
        return handler(user, *args, **kwargs)
    return wrapped


@app.errorhandler(ServiceError)
def service_error(error):
    return jsonify({"success": False, "error": str(error)}), error.status


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"success": False, "error": "Request body exceeds 10 MB."}), 413


@app.errorhandler(HTTPException)
def http_error(error):
    return jsonify({"success": False, "error": error.description}), error.code


@app.errorhandler(Exception)
def unexpected_error(error):
    app.logger.exception("Unhandled API error", exc_info=error)
    return jsonify({"success": False, "error": "The server could not complete this request."}), 500


@app.get("/health")
def health():
    return jsonify({"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat(), "uptime": int(time.monotonic() - STARTED_AT)})


@app.get("/version")
def version():
    return jsonify({"name": "heymine-ai-labs-backend", "version": "3.0.0", "environment": os.getenv("NODE_ENV", os.getenv("FLASK_ENV", "development"))})


def _serve_frontend_file(filename):
    if not FRONTEND_DIR.is_dir():
        raise ServiceError("Frontend files are not included in this backend container.", 404)
    try:
        response = make_response(send_from_directory(FRONTEND_DIR, filename))
    except Exception:
        raise ServiceError("Frontend page or asset not found.", 404)
    if filename.lower().endswith(".html"):
        # send_from_directory returns a direct-passthrough file response;
        # disable streaming before reading HTML to apply the local API URL.
        response.direct_passthrough = False
        html = response.get_data(as_text=True)
        html = html.replace('window._HEYMINE_API_BASE = "https://heymine-api.onrender.com";', 'window._HEYMINE_API_BASE = "";')
        response.set_data(html)
    return response


@app.get("/")
def frontend_home():
    return _serve_frontend_file("index.html")


@app.get("/compiler")
@app.get("/login")
@app.get("/register")
@app.get("/forgot-password")
@app.get("/reset-password")
@app.get("/settings")
def frontend_page():
    return _serve_frontend_file(f"{request.path.lstrip('/')}.html")


@app.get("/<path:asset_path>")
def frontend_asset(asset_path):
    if asset_path.startswith("api/"):
        return jsonify({"success": False, "error": "API endpoint not found"}), 404
    return _serve_frontend_file(asset_path)


def resolve_frontend_url():
    return frontend_url or request.headers.get("Origin", "http://localhost:3000").rstrip("/")


@app.post("/api/auth/register")
@limiter.limit("10 per 15 minutes")
def register():
    body = json_body()
    email, password = (body.get("email") or "").strip(), body.get("password") or ""
    if not email or not password:
        raise ServiceError("Email and password are required", 400)
    username = (body.get("username") or email.split("@", 1)[0]).strip()
    data = auth_request("POST", "signup", params={"redirect_to": f"{resolve_frontend_url()}/login"}, payload={
        "email": email, "password": password, "data": {"username": username},
    })
    return jsonify({
        "success": True, "user": public_user(data.get("user")), "session": data.get("session"),
        "message": "Registered successfully" if data.get("session") else "Check your email to confirm your account",
    }), 201


@app.post("/api/auth/login")
@limiter.limit("10 per 15 minutes")
def login():
    body = json_body()
    if not body.get("email") or not body.get("password"):
        raise ServiceError("Email and password are required", 400)
    data = auth_request("POST", "token", params={"grant_type": "password"}, payload={
        "email": body["email"].strip(), "password": body["password"],
    })
    return jsonify({"success": True, "user": public_user(data.get("user")), "session": data})


@app.post("/api/auth/logout")
def logout():
    return jsonify({"success": True})


@app.post("/api/auth/forgot-password")
@limiter.limit("10 per 15 minutes")
def forgot_password():
    body = json_body()
    if not body.get("email"):
        raise ServiceError("Email is required", 400)
    redirect_to = body.get("redirectToUrl") or f"{resolve_frontend_url()}/reset-password"
    auth_request("POST", "recover", params={"redirect_to": redirect_to}, payload={"email": body["email"].strip()})
    return jsonify({"success": True, "message": "Password reset email sent"})


@app.post("/api/auth/reset-password")
@limiter.limit("10 per 15 minutes")
def reset_password():
    body = json_body()
    token, password = body.get("accessToken"), body.get("password")
    if not token or not password:
        raise ServiceError("Reset token and password are required", 400)
    auth_request("PUT", "user", token=token, payload={"password": password})
    return jsonify({"success": True, "message": "Password updated successfully"})


@app.get("/api/user/me")
@auth_required
def get_me(user):
    profile = profile_for(user["id"])
    if not profile:
        raise ServiceError("Profile not found", 404)
    return jsonify({"success": True, "profile": public_profile(profile)})


@app.put("/api/user/apikey")
@auth_required
def update_api_key(user):
    body = json_body()
    key = str(body.get("groqApiKey") or "")
    if not key.startswith("gsk_"):
        raise ServiceError("Enter a valid Groq API key", 400)
    rows = rest_request("PATCH", "profiles", params={"id": f"eq.{user['id']}"}, payload={
        "groq_api_key_encrypted": encrypt_secret(key), "use_own_key": bool(body.get("useOwnKey", True)),
    }, prefer="return=representation")
    if not rows:
        raise ServiceError("Profile not found", 404)
    return jsonify({"success": True, "profile": public_profile(rows[0])})


@app.put("/api/user/toggle-key")
@auth_required
def toggle_key(user):
    rows = rest_request("PATCH", "profiles", params={"id": f"eq.{user['id']}"}, payload={
        "use_own_key": bool(json_body().get("useOwnKey")),
    }, prefer="return=representation")
    if not rows:
        raise ServiceError("Profile not found", 404)
    return jsonify({"success": True, "profile": public_profile(rows[0])})


@app.get("/api/missions")
def missions():
    return jsonify({"success": True, "stages": list_stages()})


@app.get("/api/missions/<mission_id>/hints")
def mission_hints(mission_id):
    try:
        return jsonify({"success": True, "hints": get_hints(mission_id)})
    except FileNotFoundError:
        raise ServiceError(f"Mission {mission_id.upper()} not found", 404)


@app.get("/api/missions/<mission_id>")
def mission(mission_id):
    try:
        return jsonify({"success": True, "problem": get_mission(mission_id), "source": "mission"})
    except FileNotFoundError:
        raise ServiceError(f"Mission {mission_id.upper()} not found", 404)


def _problem_response():
    body, user = json_body(), current_user()
    problem, source = generate_problem(body.get("difficulty", "easy"), body.get("topic"), user.get("id") if user else None)
    return jsonify({"success": True, "problem": problem, "source": source})


@app.post("/api/problem")
@app.post("/api/questions/problem")
def problem():
    return _problem_response()


@app.post("/api/hint")
@app.post("/api/questions/hint")
def get_hint():
    body, user = json_body(), current_user()
    text = hint(body.get("problem"), body.get("code"), body.get("question"), user.get("id") if user else None)
    return jsonify({"success": True, "hint": text})


@app.post("/api/run")
def run_code():
    body = json_body()
    if not body.get("language") or not body.get("code"):
        raise ServiceError("Missing required fields: language, code", 400)
    result = execute(body["language"], body["code"], body.get("stdin", ""))
    return jsonify({"success": True, **result, "output": result["stdout"] or result["stderr"]})


@app.post("/api/submit")
def submit_code():
    body = json_body()
    if not body.get("language") or not body.get("code"):
        raise ServiceError("Missing required fields: language, code", 400)
    cases = tests_for(body.get("questionId"))
    result = judge(body.get("questionId"), body["language"], body["code"], cases)
    user = current_user()
    if user and body.get("questionId") and not str(body["questionId"]).startswith(("AI-", "HM")):
        try:
            rest_request("POST", "question_attempts", params={"on_conflict": "user_id,question_id"}, payload={
                "user_id": user["id"], "question_id": body["questionId"], "language": body["language"],
                "status": "passed" if result["isAccepted"] else "failed",
            }, prefer="resolution=merge-duplicates,return=minimal")
        except Exception:
            pass
    visible = [{
        "input": row.get("input", ""), "expected": row.get("expected", ""), "actual": row.get("actual", ""),
        "passed": row["passed"], "stdout": row.get("actual", ""), "stderr": row.get("stderr", ""),
        "exitCode": row.get("exitCode", 0),
    } for row in result["visibleResults"]]
    return jsonify({
        "success": True, "results": visible,
        "summary": {"total": result["totalTests"], "passed": result["totalPassed"], "failed": result["totalFailed"]},
        "verdict": result["verdict"], "isAccepted": result["isAccepted"],
        "hiddenPassed": result["hiddenPassed"], "visiblePassed": result["visiblePassed"],
        "hiddenSummary": result["hiddenSummary"], "executionTime": result["executionTime"],
    })


@app.post("/api/chat")
def tutor_chat():
    body, user = json_body(), current_user()
    if not body.get("message"):
        raise ServiceError("Message is required", 400)
    response = chat(body["message"], body.get("context"), body.get("history"), user.get("id") if user else None)
    return jsonify({"success": True, "response": response})


@app.post("/api/chat/correct")
@app.post("/api/correct")
def code_review():
    body, user = json_body(), current_user()
    if not body.get("code"):
        raise ServiceError("Code is required", 400)
    response = correct_code(body["code"], body.get("query"), body.get("language"), user.get("id") if user else None)
    return jsonify({"success": True, "feedback": response})


@app.post("/api/mentor/feedback")
def mentor():
    body, user = json_body(), current_user()
    response = mentor_feedback(body, user.get("id") if user else None)
    return jsonify({"success": True, "feedback": response})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
