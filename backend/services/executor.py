"""Compile and run learner code, then judge it against public and hidden tests."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
SUPPORTED = {"python", "java", "c", "cpp"}
TIMEOUT_SECONDS = 5
COMPILE_TIMEOUT_SECONDS = 30
JAVA_STARTUP_TIMEOUT_SECONDS = 15


def _safe_environment(work_dir: Path):
    # Submitted programs must not inherit Supabase, Groq, or encryption secrets.
    env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    if os.name == "nt":
        for name in ("SystemRoot", "WINDIR", "TEMP", "TMP"):
            if os.environ.get(name):
                env[name] = os.environ[name]
    else:
        env["HOME"] = str(work_dir)
        env["TMPDIR"] = str(work_dir)
    return env


def _invoke(command, stdin, work_dir, timeout=TIMEOUT_SECONDS):
    start = time.monotonic()
    try:
        result = subprocess.run(
            command,
            input=stdin or "",
            text=True,
            capture_output=True,
            cwd=str(work_dir),
            env=_safe_environment(work_dir),
            timeout=timeout,
            check=False,
        )
        return {
            "stdout": result.stdout[:200_000],
            "stderr": result.stderr[:20_000],
            "exitCode": result.returncode,
            "timedOut": False,
            "executionTime": round((time.monotonic() - start) * 1000),
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return {
            "stdout": stdout[:200_000],
            "stderr": (stderr + "\nTime Limit Exceeded")[:20_000],
            "exitCode": 124,
            "timedOut": True,
            "executionTime": round((time.monotonic() - start) * 1000),
        }
    except OSError as exc:
        return {"stdout": "", "stderr": str(exc), "exitCode": 1, "timedOut": False, "executionTime": 0}


def execute(language: str, code: str, stdin="", timeout=TIMEOUT_SECONDS):
    language = (language or "").lower()
    if language not in SUPPORTED:
        raise ValueError(f"Unsupported language: {language}")
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Code is required")

    with tempfile.TemporaryDirectory(prefix="heymine-exec-") as tmp:
        work = Path(tmp)
        if language == "python":
            path = work / "main.py"
            path.write_text(code, encoding="utf-8")
            command = ["python" if os.name == "nt" else "python3", str(path)]
        elif language == "java":
            path = work / "Main.java"
            path.write_text(code, encoding="utf-8")
            # The JVM toolchain can take noticeably longer to start on a cold
            # Render instance than the learner's program itself. Keep compile
            # and execution limits separate so a tiny Java program doesn't get
            # reported as TLE just because javac/JVM startup used the 5s limit.
            compile_result = _invoke(["javac", str(path)], "", work, COMPILE_TIMEOUT_SECONDS)
            if compile_result["exitCode"] != 0 or compile_result["timedOut"]:
                return compile_result
            command = ["java", "-cp", str(work), "Main"]
        else:
            suffix = ".c" if language == "c" else ".cpp"
            path = work / f"main{suffix}"
            path.write_text(code, encoding="utf-8")
            binary = work / ("main.exe" if os.name == "nt" else "main")
            compiler = "gcc" if language == "c" else "g++"
            standard = "-std=c11" if language == "c" else "-std=c++17"
            compile_result = _invoke([compiler, standard, "-O2", str(path), "-o", str(binary)], "", work, timeout)
            if compile_result["exitCode"] != 0 or compile_result["timedOut"]:
                return compile_result
            command = [str(binary)]
        run_timeout = JAVA_STARTUP_TIMEOUT_SECONDS if language == "java" else timeout
        return _invoke(command, stdin, work, run_timeout)


def _read_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def get_mission(mission_id: str):
    mission_id = mission_id.upper()
    if not re.fullmatch(r"HM\d{3}", mission_id):
        raise FileNotFoundError(mission_id)
    try:
        meta = _read_json(DATA_DIR / "questions" / f"{mission_id}.json")
        visible = _read_json(DATA_DIR / "visible-tests" / f"{mission_id}.json")
    except (OSError, ValueError) as exc:
        raise FileNotFoundError(mission_id) from exc
    return {
        "id": meta["id"], "questionId": meta["id"], "title": meta.get("title", "Untitled"),
        "difficulty": str(meta.get("difficulty", "Beginner")).lower(),
        "description": meta.get("description", ""), "inputFormat": meta.get("inputFormat", ""),
        "outputFormat": meta.get("outputFormat", ""), "constraints": meta.get("constraints", []),
        "examples": meta.get("examples", []), "testCases": visible, "stage": meta.get("stage"),
        "stageName": meta.get("stageName"), "mission": meta.get("mission"), "xp": meta.get("xp"),
        "coins": meta.get("coins"), "unlockNext": meta.get("unlockNext"),
    }


def get_hints(mission_id: str):
    mission_id = mission_id.upper()
    if not re.fullmatch(r"HM\d{3}", mission_id):
        raise FileNotFoundError(mission_id)
    try:
        return _read_json(DATA_DIR / "hints" / f"{mission_id}.json").get("hints", [])
    except (OSError, ValueError) as exc:
        raise FileNotFoundError(mission_id) from exc


def list_stages():
    source = _read_json(BASE_DIR / "heymine_100_questions_mvp.json")
    stages = source.get("theme", {}).get("stages", [])
    grouped = [{**stage, "missions": []} for stage in stages]
    by_id = {stage.get("id"): stage for stage in grouped}
    for mission in source.get("questions", []):
        stage = by_id.get(mission.get("stage"))
        if stage is not None:
            stage["missions"].append(mission)
    return grouped


def _normalize_output(value):
    text = ("" if value is None else str(value)).replace("\r\n", "\n").replace("\r", "\n").strip()
    return "\n".join(" ".join(line.split()) for line in text.split("\n"))


def _line_match(actual: str, expected: str):
    a_tokens, e_tokens = actual.split(), expected.split()
    if len(a_tokens) != len(e_tokens):
        return False
    for a, e in zip(a_tokens, e_tokens):
        try:
            if abs(float(a) - float(e)) > 0.01:
                return False
        except ValueError:
            if a != e:
                return False
    return True


def outputs_match(actual, expected):
    a, e = _normalize_output(actual), _normalize_output(expected)
    if a == e:
        return True
    a_lines, e_lines = a.split("\n"), e.split("\n")
    return len(a_lines) == len(e_lines) and all(x == y or _line_match(x, y) for x, y in zip(a_lines, e_lines))


def judge(question_id: str, language: str, code: str, dynamic_tests=None):
    if dynamic_tests is not None:
        visible_tests = dynamic_tests[:5]
        hidden_tests = dynamic_tests[5:]
    else:
        mission_id = (question_id or "").upper()
        if not re.fullmatch(r"HM\d{3}", mission_id):
            raise ValueError("Could not find test cases for this problem. Please load the problem again.")
        visible_tests = _read_json(DATA_DIR / "visible-tests" / f"{mission_id}.json")
        hidden_tests = _read_json(DATA_DIR / "hidden-tests" / f"{mission_id}.json")
    if not visible_tests:
        raise ValueError("No test cases are available for this problem. Please load it again.")

    def run_cases(cases, expose):
        results = []
        for index, test in enumerate(cases, start=1):
            start = time.monotonic()
            result = execute(language, code, test.get("input", ""), TIMEOUT_SECONDS)
            actual = _normalize_output(result["stdout"])
            expected = _normalize_output(test.get("expected", ""))
            row = {
                "caseNumber": index, "passed": outputs_match(actual, expected),
                "executionTime": result["executionTime"], "timedOut": result["timedOut"],
                "exitCode": result["exitCode"],
                "error": "Time Limit Exceeded" if result["timedOut"] else (result["stderr"][:200] if result["exitCode"] and result["stderr"] else None),
            }
            if expose:
                row.update({"input": test.get("input", ""), "expected": expected, "actual": actual, "stderr": result["stderr"][:500]})
            results.append(row)
        return results

    visible = run_cases(visible_tests, True)
    hidden = run_cases(hidden_tests, False)
    visible_passed = sum(bool(row["passed"]) for row in visible)
    hidden_passed = sum(bool(row["passed"]) for row in hidden)
    total = len(visible) + len(hidden)
    passed = visible_passed + hidden_passed
    errors = any(row.get("error") for row in visible + hidden)
    verdict = "ACCEPTED" if passed == total else ("RUNTIME_ERROR" if errors and passed == 0 else "WRONG_ANSWER")
    return {
        "verdict": verdict, "totalTests": total, "totalPassed": passed, "totalFailed": total - passed,
        "isAccepted": verdict == "ACCEPTED", "visibleResults": visible,
        "hiddenSummary": [{"caseNumber": i, "passed": row["passed"]} for i, row in enumerate(hidden, start=1)],
        "hiddenPassed": hidden_passed, "visiblePassed": visible_passed,
        "executionTime": max([row["executionTime"] for row in visible + hidden] or [0]),
    }
