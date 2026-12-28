"""Problem cache and Groq teaching features."""

from __future__ import annotations

import json
import re
import time
import uuid

from services.executor import get_hints, get_mission
from services.platform import ServiceError, call_groq, rest_request


PROBLEM_SYSTEM = """You create concise coding problems that can be solved in Python, Java, C, and C++.
Return only a JSON object with title, difficulty (easy/medium/hard), description,
constraints (array), examples (array of {input, output, explanation?}), and testCases
(array of {input, expected}). Every input must be plain stdin text. Include exactly
8 diverse test cases. Keep each problem beginner-friendly and unambiguous."""
HINT_SYSTEM = "You are an encouraging coding tutor. Give a specific hint without revealing a complete solution. Keep it under three sentences."
CHAT_SYSTEM = "You are HeyMine, a friendly and concise AI coding teacher. Explain clearly, help debug, and guide students through problems."
MENTOR_SYSTEM = """You are an encouraging coding mentor. Return only JSON with these keys:
verdict_comment, mistakes, code_review, complexity (object with time, space, explanation),
optimization, concept, next_mission, difficulty_feedback. Keep feedback concise and specific."""
_transient_problems = {}


def _part(value, fallback):
    clean = re.sub(r"[^a-z0-9]+", "_", str(value or fallback).strip().lower()).strip("_")
    return clean or fallback


def _cache_key(difficulty, topic):
    return f"{_part(difficulty, 'easy')}_{_part(topic, 'general')}"


def _from_question(row):
    return {
        "id": row.get("id"), "title": row.get("title"), "difficulty": row.get("difficulty"),
        "topic": row.get("topic"), "description": row.get("description"),
        "constraints": row.get("constraints") or [], "examples": row.get("examples") or [],
        "testCases": row.get("test_cases") or [], "cached": True,
    }


def _cached_question(difficulty, topic, user_id):
    key = _cache_key(difficulty, topic)
    attempted = set()
    if user_id:
        rows = rest_request("GET", "question_attempts", params={
            "user_id": f"eq.{user_id}", "select": "question_id", "limit": "1000",
        })
        attempted = {row.get("question_id") for row in rows}
    rows = rest_request("GET", "questions", params={
        "cache_key": f"eq.{key}", "select": "*", "order": "usage_count.desc,created_at.asc", "limit": "50",
    })
    if not rows:
        return None
    return _from_question(next((row for row in rows if row.get("id") not in attempted), rows[0]))


def _record_attempt(user_id, question_id, language=None, status="attempted"):
    if not user_id or not question_id:
        return
    rest_request("POST", "question_attempts", params={"on_conflict": "user_id,question_id"}, payload={
        "user_id": user_id, "question_id": question_id, "language": language, "status": status,
    }, prefer="resolution=merge-duplicates,return=minimal")


def _increment_usage(question_id):
    rest_request("POST", "rpc/increment_question_usage", payload={"question_uuid": question_id}, prefer="return=minimal")


def _save_question(problem, difficulty, topic):
    rows = rest_request("POST", "questions", payload={
        "title": problem["title"], "difficulty": _part(difficulty, "easy"), "topic": _part(topic, "general"),
        "cache_key": _cache_key(difficulty, topic), "description": problem["description"],
        "constraints": problem["constraints"], "examples": problem["examples"], "test_cases": problem["testCases"],
    }, prefer="return=representation")
    if not rows:
        raise ServiceError("The generated problem could not be saved.")
    return _from_question(rows[0])


def generate_problem(difficulty="easy", topic=None, user_id=None):
    difficulty = str(difficulty or "easy").lower().strip()
    if difficulty not in {"easy", "medium", "hard"}:
        difficulty = "easy"
    cache_ready = True
    try:
        cached = _cached_question(difficulty, topic, user_id)
        if cached:
            try:
                _increment_usage(cached["id"])
                _record_attempt(user_id, cached["id"])
            except Exception:
                pass
            return cached, "cache"
    except Exception:
        cache_ready = False

    prompt = f"Generate a {difficulty} coding problem."
    if topic:
        prompt += f" Topic: {topic}."
    try:
        content = call_groq([
            {"role": "system", "content": PROBLEM_SYSTEM},
            {"role": "user", "content": prompt + " Return only valid JSON."},
        ], user_id=user_id, temperature=0.7, max_tokens=2000, json_mode=True)
    except ServiceError as exc:
        if exc.status == 503:
            # Guest compiler stays useful without Supabase or a Groq key.
            # The mission and judge cases are bundled with the repository.
            return get_mission("HM001"), "local_fallback"
        raise
    try:
        problem = json.loads(content)
    except ValueError as exc:
        raise ServiceError("The AI returned an invalid problem. Please try again.") from exc
    problem["title"] = problem.get("title") or "Untitled Problem"
    problem["difficulty"] = difficulty
    problem["description"] = problem.get("description") or "Solve the problem."
    problem["constraints"] = problem.get("constraints") if isinstance(problem.get("constraints"), list) else []
    problem["examples"] = problem.get("examples") if isinstance(problem.get("examples"), list) else []
    cases = problem.get("testCases") if isinstance(problem.get("testCases"), list) else []
    while len(cases) < 8:
        cases.append(cases[-1] if cases else {"input": "0", "expected": "0"})
    problem["testCases"] = cases[:8]
    if cache_ready:
        try:
            saved = _save_question(problem, difficulty, topic)
            _record_attempt(user_id, saved["id"])
            return saved, "generated"
        except Exception:
            pass
    problem["id"] = f"AI-{uuid.uuid4().hex[:12]}"
    problem["cached"] = False
    _transient_problems[problem["id"]] = (time.time(), problem["testCases"])
    return problem, "generated_no_cache"


def tests_for(question_id):
    if not question_id:
        return None
    question_id = str(question_id)
    if question_id.startswith("AI-"):
        item = _transient_problems.get(question_id)
        if item and time.time() - item[0] < 3600:
            return item[1]
        _transient_problems.pop(question_id, None)
        return None
    try:
        rows = rest_request("GET", "questions", params={
            "id": f"eq.{question_id}", "select": "test_cases", "limit": "1",
        })
        if rows:
            return rows[0].get("test_cases") or []
    except Exception:
        return None
    return None


def hint(problem, code, question, user_id=None):
    prompt = f"Problem: {(problem or {}).get('title', 'Unknown')}\nDescription: {(problem or {}).get('description', '')}"
    if code:
        prompt += f"\nStudent code:\n```\n{code}\n```"
    prompt += f"\nQuestion: {question}" if question else "\nGive a useful next-step hint."
    return call_groq([{"role": "system", "content": HINT_SYSTEM}, {"role": "user", "content": prompt}], user_id=user_id, max_tokens=300)


def chat(message, context=None, history=None, user_id=None):
    tags = {
        "@solve": "Provide the full solution with an explanation.",
        "@hint": "Give a helpful hint without revealing the full solution.",
        "@approach": "Explain the best algorithm and strategy.",
        "@try": "Give me a starting point or first step.",
        "@explain": "Explain this step by step.",
        "@new": "Give me a new coding problem to solve.",
        "@complexity": "Explain the time and space complexity.",
        "@optimize": "Suggest a way to improve the time or space complexity.",
        "@debug": "Help debug my code and identify what is wrong.",
        "@howtosolve": "Walk me through how to solve this problem.",
    }
    resolved = message
    lower = message.strip().lower()
    for tag, expansion in tags.items():
        if lower.startswith(tag):
            resolved = expansion + " " + message[len(tag):].strip()
            break
    try:
        is_coding = call_groq([
            {"role": "system", "content": "Answer yes if this is about coding, learning, greetings, or problem solving; otherwise answer no. Reply with only yes or no."},
            {"role": "user", "content": resolved},
        ], user_id=user_id, temperature=0, max_tokens=5).strip().lower().startswith("yes")
    except Exception:
        is_coding = True
    if not is_coding:
        return "I'm HeyMine, your AI coding teacher! 🤖 Ask me for coding help, hints, explanations, debugging, or algorithm guidance."
    messages = [{"role": "system", "content": CHAT_SYSTEM}]
    if context:
        messages.append({"role": "system", "content": f"Context: {context}"})
    for item in (history or [])[-6:]:
        role = item.get("role")
        if role in {"user", "assistant", "ai"}:
            messages.append({"role": "assistant" if role == "ai" else role, "content": str(item.get("content", ""))[:3000]})
    messages.append({"role": "user", "content": resolved})
    return call_groq(messages, user_id=user_id, temperature=0.7, max_tokens=800)


def correct_code(code, query=None, language=None, user_id=None):
    prompt = f"Language: {language or 'unknown'}\nCode:\n```\n{code}\n```\n"
    prompt += f"\nQuestion: {query}" if query else "\nReview this code and suggest improvements."
    return call_groq([
        {"role": "system", "content": "You are a constructive AI code reviewer. Find bugs and suggest clear improvements."},
        {"role": "user", "content": prompt},
    ], user_id=user_id, temperature=0.5, max_tokens=600)


def mentor_feedback(body, user_id=None):
    verdict = body.get("verdict", "WRONG_ANSWER")
    passed = body.get("passedCount", 0)
    total = body.get("totalCount", 0)
    prompt = (
        f"Mission: {body.get('questionId', 'Custom')} — {body.get('questionTitle', 'Problem')}\n"
        f"Problem: {str(body.get('questionDescription') or '')[:300]}\nLanguage: {body.get('language')}\n"
        f"Verdict: {verdict}\nTests: {passed}/{total}\nNext mission: {body.get('nextMissionTitle', 'N/A')}\n"
        f"Student code:\n```\n{str(body.get('code') or '')[:1500]}\n```"
    )
    fallback = {
        "verdict_comment": "🎉 All tests passed! Great work!" if verdict == "ACCEPTED" else f"{passed}/{total} tests passed — keep going!",
        "mistakes": "" if verdict == "ACCEPTED" else "Check your logic against the examples and edge cases.",
        "code_review": "Keep practicing clear, readable solutions.",
        "complexity": {"time": "O(?)", "space": "O(?)", "explanation": "Review the loops and data structures used."},
        "optimization": "Look for repeated work that can be removed.",
        "concept": "Each problem helps build a reusable programming pattern.",
        "next_mission": "Keep up the momentum! 🚀", "difficulty_feedback": "Practice makes each pattern easier.",
    }
    try:
        content = call_groq([{"role": "system", "content": MENTOR_SYSTEM}, {"role": "user", "content": prompt}], user_id=user_id, temperature=0.5, max_tokens=800, json_mode=True)
        return json.loads(content)
    except Exception:
        return fallback
