"""Coding practice lab catalog and shaping helpers.

The catalog is a static JSON file generated from the frontend seed exercises
plus curated hints/details (see ``scripts/sync-coding-lab-catalog.mjs``).
Hidden test suites and test inputs stay in this server-side file and are never
included in API responses.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().with_name("data") / "coding_lab_problems.json"

DIFFICULTY_ORDER = ("Easy", "Medium", "Hard")
PUBLIC_EXAMPLES = 2


@lru_cache(maxsize=1)
def catalog() -> tuple[dict[str, Any], ...]:
    rows = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return tuple(rows)


@lru_cache(maxsize=1)
def catalog_by_id() -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in catalog()}


@lru_cache(maxsize=1)
def topics() -> tuple[str, ...]:
    seen: list[str] = []
    for row in catalog():
        if row["topic"] not in seen:
            seen.append(row["topic"])
    return tuple(seen)


def get_problem(problem_id: str) -> dict[str, Any] | None:
    return catalog_by_id().get(problem_id)


def _normalize(value: str | None) -> str:
    return (value or "").strip().lower()


def filter_problems(
    *,
    search: str = "",
    topic: str = "",
    difficulty: str = "",
    status: str = "",
    solved_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Filter the immutable catalog in memory (180 items, deterministic order)."""
    solved = solved_ids or set()
    needle = _normalize(search)
    topic_key = _normalize(topic)
    difficulty_key = _normalize(difficulty)
    status_key = _normalize(status)
    rows: list[dict[str, Any]] = []
    for row in catalog():
        if topic_key and _normalize(row["topic"]) != topic_key:
            continue
        if difficulty_key and _normalize(row["difficulty"]) != difficulty_key:
            continue
        if status_key == "solved" and row["id"] not in solved:
            continue
        if status_key == "unsolved" and row["id"] in solved:
            continue
        if needle:
            haystack = " ".join([
                row["id"], row["title"], row["topic"], row["prompt"],
                " ".join(row["details"].get("tags") or []),
            ]).lower()
            if needle not in haystack:
                continue
        rows.append(row)
    return rows


def problem_summary(
    row: dict[str, Any],
    *,
    solved: bool = False,
    attempts: int = 0,
    accepted: int = 0,
    last_status: str | None = None,
) -> dict[str, Any]:
    details = row.get("details") or {}
    return {
        "id": row["id"],
        "number": row["number"],
        "title": row["title"],
        "topic": row["topic"],
        "difficulty": row["difficulty"],
        "function_name": row["function_name"],
        "parameters": row["parameters"],
        "signature": dict(row.get("signature") or {}),
        "tags": list(details.get("tags") or []),
        "time_complexity": details.get("time_complexity", ""),
        "hints_total": len(row.get("hints") or []),
        "examples_total": len(row.get("examples") or []),
        "solved": bool(solved),
        "attempts": int(attempts or 0),
        "accepted": int(accepted or 0),
        "last_status": last_status,
    }


def problem_detail(
    row: dict[str, Any],
    *,
    solved: bool = False,
    attempts: int = 0,
    accepted: int = 0,
    last_status: str | None = None,
) -> dict[str, Any]:
    data = problem_summary(
        row, solved=solved, attempts=attempts, accepted=accepted, last_status=last_status,
    )
    details = row.get("details") or {}
    data.update({
        "prompt": row["prompt"],
        "examples": list(row.get("examples") or [])[:PUBLIC_EXAMPLES],
        "details": {
            "approach": details.get("approach", ""),
            "time_complexity": details.get("time_complexity", ""),
            "space_complexity": details.get("space_complexity", ""),
            "tags": list(details.get("tags") or []),
            "constraints": list(details.get("constraints") or []),
            "edge_cases": list(details.get("edge_cases") or []),
        },
        "hints_total": len(row.get("hints") or []),
    })
    return data


def hint_at(row: dict[str, Any], index: int) -> str | None:
    hints = row.get("hints") or []
    if index < 0 or index >= len(hints):
        return None
    return str(hints[index])


def runner_status(result: dict[str, Any]) -> str:
    """Map a code_runner result dict to a stable public submission status."""
    if not result.get("enabled"):
        return "runner_disabled"
    error = result.get("error")
    if error == "runner_busy":
        return "runner_busy"
    if error == "runner_unavailable":
        return "runner_unavailable"
    if result.get("timed_out") or error == "time_limit_exceeded":
        return "time_limit_exceeded"
    if error == "invalid_submission":
        return "invalid_submission"
    if not result.get("ok"):
        return "runtime_error"
    passed = int(result.get("passed") or 0)
    total = int(result.get("total") or 0)
    if total > 0 and passed == total:
        return "accepted"
    return "wrong_answer"


def sanitized_submission_results(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Never include inputs, expected values or candidate output in stored results."""
    rows: list[dict[str, Any]] = []
    for row in result.get("results") or []:
        if not isinstance(row, dict):
            continue
        rows.append({
            "passed": bool(row.get("passed")),
            "error": str(row.get("error"))[:60] if row.get("error") else None,
        })
    return rows
