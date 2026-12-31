"""Phase 10: restricted local Python runner for coding assessment answers.

This is a best-effort prototype guard, not a hardened container sandbox:

- AST validation allows a small Python subset used by interview solutions and
  rejects imports, dunder names, attribute access outside a built-in method
  allowlist and dangerous built-ins.
- The candidate code runs in a separate Python process (`-I -S`), in a fresh
  temporary directory, with a minimal environment, restricted built-ins, a low
  recursion limit and a short wall-clock timeout.
- Feedback exposes only pass counts and sanitized error categories, never
  hidden test inputs or expected values.

Production deployments should keep `CODE_RUNNER_ENABLED=false` (static
fallback grading) or run the API in an isolated container/worker. See
`docs/SECURITY.md`.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess  # nosec B404
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

MAX_CODE_CHARS = 20000
MAX_AST_NODES = 1500


def _max_concurrent_runs() -> int:
    try:
        value = int(os.getenv("CODE_RUNNER_MAX_CONCURRENT", "4") or 4)
    except ValueError:
        value = 4
    return max(1, min(32, value))


# Bounds the number of simultaneous child processes in this API worker.
# Each worker process has its own semaphore; this is a per-process guard.
_RUNNER_SLOTS = threading.BoundedSemaphore(_max_concurrent_runs())

ALLOWED_ATTRIBUTES = {
    # list
    "append", "extend", "insert", "pop", "remove", "clear", "copy", "count",
    "index", "sort", "reverse",
    # dict
    "keys", "values", "items", "get", "update", "setdefault",
    # set
    "add", "discard", "union", "intersection", "difference", "issubset", "issuperset",
    # str
    "lower", "upper", "strip", "lstrip", "rstrip", "split", "rsplit",
    "splitlines", "join", "replace", "startswith", "endswith", "find",
    "rfind", "isdigit", "isalpha", "isalnum", "isspace", "title",
    "capitalize", "zfill", "center", "ljust", "rjust", "swapcase",
}

FORBIDDEN_NAMES = {
    "open", "eval", "exec", "compile", "input", "__import__", "globals",
    "locals", "vars", "dir", "getattr", "setattr", "delattr", "type",
    "object", "super", "breakpoint", "help", "exit", "quit", "memoryview",
    "classmethod", "staticmethod", "property", "print",
}

SAFE_BUILTIN_NAMES = [
    "abs", "all", "any", "bool", "chr", "dict", "divmod", "enumerate",
    "filter", "float", "frozenset", "int", "len", "list", "map", "max",
    "min", "ord", "range", "reversed", "round", "set", "sorted", "str",
    "sum", "tuple", "zip",
    "Exception", "ValueError", "TypeError", "KeyError", "IndexError",
    "ZeroDivisionError",
]

_ALLOWED_NODES = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return,
    ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.While, ast.If,
    ast.Expr, ast.Pass, ast.Break, ast.Continue, ast.BoolOp, ast.BinOp,
    ast.UnaryOp, ast.Compare, ast.Call, ast.keyword, ast.Constant, ast.Name,
    ast.Load, ast.Store, ast.List, ast.Tuple, ast.Dict, ast.Set,
    ast.Subscript, ast.Slice, ast.IfExp, ast.ListComp, ast.SetComp,
    ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.JoinedStr,
    ast.FormattedValue, ast.Starred, ast.Try, ast.ExceptHandler, ast.Raise,
    ast.Attribute,
    ast.And, ast.Or, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
    ast.Mod, ast.Pow, ast.USub, ast.UAdd, ast.Not, ast.Invert, ast.Eq,
    ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is,
    ast.IsNot, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift,
)


class _Rejected(ValueError):
    pass


def code_execution_enabled() -> bool:
    """Production defaults to the static fallback unless explicitly enabled."""
    raw = os.getenv("CODE_RUNNER_ENABLED")
    if raw is None or not raw.strip():
        env = os.getenv("APP_ENV", "development").strip().lower()
        return env not in {"production", "prod"}
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _check_node(node: ast.AST, state: dict[str, Any]) -> None:
    state["nodes"] += 1
    if state["nodes"] > MAX_AST_NODES:
        raise _Rejected("Code is too complex for the coding runner")
    if not isinstance(node, _ALLOWED_NODES):
        raise _Rejected(f"{type(node).__name__} is not allowed in coding answers")
    if isinstance(node, ast.FunctionDef):
        if node.decorator_list:
            raise _Rejected("Function decorators are not allowed")
        if "__" in node.name:
            raise _Rejected("Names containing double underscores are not allowed")
        state["functions"].add(node.name)
    elif isinstance(node, ast.Name):
        if "__" in node.id:
            raise _Rejected("Names containing double underscores are not allowed")
        if node.id in FORBIDDEN_NAMES:
            raise _Rejected(f"Use of '{node.id}' is not allowed")
    elif isinstance(node, ast.Attribute):
        if node.attr.startswith("_") or node.attr not in ALLOWED_ATTRIBUTES:
            raise _Rejected(f"Attribute '.{node.attr}' is not allowed")
    elif isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_NAMES:
            raise _Rejected(f"Calling '{node.func.id}' is not allowed")
        if isinstance(node.func, ast.Attribute):
            if node.func.attr.startswith("_") or node.func.attr not in ALLOWED_ATTRIBUTES:
                raise _Rejected(f"Method '.{node.func.attr}' is not allowed")
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, (str, bytes)) and len(node.value) > 20000:
            raise _Rejected("String literal is too large")
    elif isinstance(node, ast.ExceptHandler):
        if node.name and "__" in node.name:
            raise _Rejected("Names containing double underscores are not allowed")
    for child in ast.iter_child_nodes(node):
        _check_node(child, state)


def validate_python_submission(code: str, function_name: str) -> tuple[bool, str]:
    """Return (ok, message) for the allowed Python subset and entry point."""
    if not isinstance(code, str) or not code.strip():
        return False, "Code is empty"
    if len(code) > MAX_CODE_CHARS:
        return False, f"Code exceeds {MAX_CODE_CHARS} characters"
    if not function_name or "__" in function_name or not function_name.isidentifier():
        return False, "Invalid function name configured for this question"
    try:
        tree = ast.parse(code, filename="<solution>", mode="exec")
    except SyntaxError as exc:
        message = exc.msg or "invalid syntax"
        return False, f"Syntax error: {message}"
    state: dict[str, Any] = {"nodes": 0, "functions": set()}
    try:
        _check_node(tree, state)
    except _Rejected as exc:
        return False, str(exc)
    if function_name not in state["functions"]:
        return False, f"Function '{function_name}' is not defined"
    return True, ""


_HARNESS = r'''
import builtins
import json
import sys

SAFE_NAMES = __SAFE_NAMES__
FUNCTION_NAME = __FUNCTION_NAME__


def emit(payload):
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def main():
    payload_path = sys.argv[1]
    with open(payload_path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    sys.setrecursionlimit(80)
    safe = {name: getattr(builtins, name) for name in SAFE_NAMES}
    safe["True"] = True
    safe["False"] = False
    safe["None"] = None
    namespace = {"__builtins__": safe, "__name__": "solution"}
    try:
        exec(compile(payload["code"], "<solution>", "exec"), namespace)
    except BaseException as exc:
        emit({"ok": False, "stage": "load", "error": type(exc).__name__})
        return
    fn = namespace.get(payload["function_name"])
    if not callable(fn):
        emit({"ok": False, "stage": "load", "error": "FunctionNotDefined"})
        return
    results = []
    include_actual = bool(payload.get("include_actual"))
    for case in payload["test_cases"]:
        try:
            value = fn(*case.get("args", []))
            row = {"passed": bool(value == case.get("expected")), "error": None}
            if include_actual:
                try:
                    encoded = json.dumps(value, allow_nan=False)
                    row["actual"] = value if len(encoded) <= 4000 else None
                except (TypeError, ValueError):
                    row["actual"] = None
            results.append(row)
        except BaseException as exc:
            row = {"passed": False, "error": type(exc).__name__}
            if include_actual:
                row["actual"] = None
            results.append(row)
    emit({"ok": True, "results": results})


if __name__ == "__main__":
    main()
'''


def _harness_script(function_name: str) -> str:
    names = ", ".join(repr(name) for name in SAFE_BUILTIN_NAMES)
    script = _HARNESS.replace("__SAFE_NAMES__", "[" + names + "]")
    return script.replace("__FUNCTION_NAME__", repr(function_name))


def _validate_test_cases(test_cases: Any) -> list[dict[str, Any]]:
    if not isinstance(test_cases, list) or not test_cases:
        raise ValueError("Coding questions need at least one test case")
    cleaned: list[dict[str, Any]] = []
    for case in test_cases[:12]:
        if not isinstance(case, dict) or "expected" not in case:
            raise ValueError("Each test case must be an object with args and expected")
        args = case.get("args", [])
        if not isinstance(args, list):
            raise ValueError("Test case args must be a list")
        if len(json.dumps({"args": args, "expected": case["expected"]}, ensure_ascii=False)) > 4000:
            raise ValueError("Test case is too large")
        cleaned.append({"args": args, "expected": case["expected"]})
    return cleaned


def _disabled_result(total: int) -> dict[str, Any]:
    return {
        "enabled": False, "ok": False, "results": [], "passed": 0, "total": total,
        "error": "runner_disabled", "detail": "Code execution is disabled on this server",
        "timed_out": False, "runner": "disabled",
    }


def run_python_tests(
    code: str,
    function_name: str,
    test_cases: Any,
    *,
    include_actual: bool = False,
) -> dict[str, Any]:
    """Run `function_name(*args)` for each test case in a restricted child process.

    Returns counts and sanitized error categories only. Hidden test inputs and
    expected values are never returned. ``include_actual`` is only for the
    public-example "Run" endpoint in the coding lab; never use it for hidden
    assessment or submission tests.
    """
    try:
        cases = _validate_test_cases(test_cases)
    except (ValueError, TypeError) as exc:
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": 0,
            "error": "invalid_test_cases", "detail": str(exc)[:200],
            "timed_out": False, "runner": "python", "runtime_ms": 0,
        }
    total = len(cases)
    if not code_execution_enabled():
        return _disabled_result(total)

    ok, message = validate_python_submission(code or "", function_name)
    if not ok:
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": "invalid_submission", "detail": message[:240],
            "timed_out": False, "runner": "python", "runtime_ms": 0,
        }

    try:
        timeout = float(os.getenv("CODE_RUNNER_TIMEOUT_SECONDS", "4") or 4)
    except ValueError:
        timeout = 4.0
    timeout = max(1.0, min(10.0, timeout))

    if not _RUNNER_SLOTS.acquire(timeout=min(2.0, timeout)):
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": "runner_busy", "detail": "Code runner is busy; try again shortly",
            "timed_out": False, "runner": "python", "runtime_ms": 0,
        }

    payload = {
        "code": code,
        "function_name": function_name,
        "test_cases": cases,
        "include_actual": bool(include_actual),
    }
    started = time.perf_counter()
    timed_out_result: dict[str, Any] | None = None
    try:
        try:
            with tempfile.TemporaryDirectory(prefix="interniq-code-") as tmp:
                harness = Path(tmp) / "harness.py"
                payload_file = Path(tmp) / "payload.json"
                harness.write_text(_harness_script(function_name), encoding="utf-8")
                payload_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                env = {
                    "PYTHONIOENCODING": "utf-8",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PATH": os.environ.get("PATH", ""),
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                    "TEMP": tmp,
                    "TMP": tmp,
                }
                try:
                    # Fixed interpreter and generated harness path; candidate code is data inside payload.
                    proc = subprocess.run(  # nosec B603
                        [sys.executable, "-I", "-S", str(harness), str(payload_file)],
                        capture_output=True, text=True, timeout=timeout, cwd=tmp, env=env,
                    )
                except subprocess.TimeoutExpired:
                    timed_out_result = {
                        "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
                        "error": "time_limit_exceeded",
                        "detail": f"Code did not finish within {timeout:g} seconds",
                        "timed_out": True, "runner": "python",
                        "runtime_ms": int(round((time.perf_counter() - started) * 1000)),
                    }
        except Exception:
            return {
                "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
                "error": "runner_unavailable", "detail": "Code runner could not start",
                "timed_out": False, "runner": "python",
                "runtime_ms": int(round((time.perf_counter() - started) * 1000)),
            }
    finally:
        _RUNNER_SLOTS.release()

    if timed_out_result is not None:
        return timed_out_result
    runtime_ms = int(round((time.perf_counter() - started) * 1000))

    if proc.returncode != 0:
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": "runtime_error", "detail": "Code process stopped unexpectedly",
            "timed_out": False, "runner": "python", "runtime_ms": runtime_ms,
        }
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    try:
        data = json.loads(lines[-1]) if lines else {}
    except (ValueError, TypeError):
        data = {}
    if not data.get("ok"):
        stage = data.get("stage") or "load"
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": data.get("error") or "failed_to_load",
            "detail": ("Code could not be loaded" if stage == "load" else "Code execution failed"),
            "timed_out": False, "runner": "python", "runtime_ms": runtime_ms,
        }
    raw_results = data.get("results") or []
    results = []
    for index in range(total):
        row = raw_results[index] if index < len(raw_results) and isinstance(raw_results[index], dict) else {}
        error = row.get("error")
        result_row: dict[str, Any] = {
            "passed": bool(row.get("passed")),
            "error": str(error)[:60] if error else None,
        }
        if include_actual:
            result_row["actual"] = row.get("actual")
        results.append(result_row)
    passed = sum(1 for row in results if row["passed"])
    return {
        "enabled": True, "ok": True, "results": results, "passed": passed, "total": total,
        "error": None, "detail": "", "timed_out": False, "runner": "python",
        "runtime_ms": runtime_ms,
    }
