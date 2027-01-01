"""Best-effort Java and C++ runners for the coding practice lab.

These runners compile candidate code in an isolated temporary directory and run
the resulting program with a short wall-clock timeout. They are only available
when the configured toolchain exists on the server and ``CODE_RUNNER_ENABLED``
is on. They are not a hardened container sandbox; production deployments should
keep execution disabled (static fallback) or run the API in an isolated worker
or container. See ``docs/SECURITY.md``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess  # nosec B404
import tempfile
import time
from pathlib import Path
from typing import Any

from . import code_runner as base

RUNNER_TYPES = {
    "int", "double", "bool", "char", "string",
    "int?", "double?", "bool?", "char?", "string?",
    "int[]", "double[]", "bool[]", "char[]", "string[]", "int?[]",
    "int[][]", "double[][]", "bool[][]", "char[][]", "string[][]",
    "map<string,int>",
}

JAVA_TYPE_MAP = {
    "int": "int", "double": "double", "bool": "boolean", "char": "char", "string": "String",
    "int?": "Integer", "double?": "Double", "bool?": "Boolean", "char?": "Character", "string?": "String",
    "int[]": "int[]", "double[]": "double[]", "bool[]": "boolean[]", "char[]": "char[]",
    "string[]": "String[]", "int?[]": "Integer[]", "int[][]": "int[][]", "double[][]": "double[][]",
    "bool[][]": "boolean[][]", "char[][]": "char[][]", "string[][]": "String[][]",
    "map<string,int>": "Map<String, Integer>",
}

CPP_TYPE_MAP = {
    "int": "int", "double": "double", "bool": "bool", "char": "char", "string": "string",
    "int?": "optional<int>", "double?": "optional<double>", "bool?": "optional<bool>",
    "char?": "optional<char>", "string?": "optional<string>",
    "int[]": "vector<int>", "double[]": "vector<double>", "bool[]": "vector<bool>",
    "char[]": "vector<char>", "string[]": "vector<string>", "int?[]": "vector<optional<int>>",
    "int[][]": "vector<vector<int>>", "double[][]": "vector<vector<double>>",
    "bool[][]": "vector<vector<bool>>", "char[][]": "vector<vector<char>>",
    "string[][]": "vector<vector<string>>", "map<string,int>": "map<string, int>",
}

CPP_ALLOWED_HEADERS = {
    "algorithm", "array", "bitset", "cctype", "climits", "cmath", "cstdint",
    "deque", "functional", "iostream", "iterator", "limits", "list", "map",
    "numeric", "optional", "queue", "set", "stack", "string", "unordered_map",
    "unordered_set", "utility", "vector",
}

JAVA_FORBIDDEN = re.compile(
    r"\b(?:Runtime|ProcessBuilder|Process|ClassLoader|MethodHandles|Unsafe|System|"
    r"Files|Paths|FileInputStream|FileOutputStream|RandomAccessFile|Socket|ServerSocket|"
    r"URLClassLoader|Thread|Class|getClass|forName|loadLibrary)\b|"
    r"\bjava\.(?:io|nio|net|lang\.reflect|lang\.management|lang\.instrument|security)\b|"
    r"\b(?:javax|sun|jdk|org)\.|"
    r"\b(?:package|native)\b"
)

CPP_FORBIDDEN = re.compile(
    r"\b(?:system|popen|fork|vfork|execv|execl|execve|execlp|execvp|dlopen|dlsym|"
    r"getenv|putenv|setenv|fopen|freopen|ifstream|ofstream|fstream|filesystem|"
    r"__asm__|__asm|asm)\b"
)


def _signature_types(signature: Any) -> tuple[list[str], str]:
    if not isinstance(signature, dict):
        raise ValueError("Missing function signature")
    params = signature.get("params")
    returns = signature.get("returns")
    if not isinstance(params, list) or not isinstance(returns, str):
        raise ValueError("Invalid function signature")
    param_types: list[str] = []
    for param in params:
        if not isinstance(param, dict) or not isinstance(param.get("type"), str):
            raise ValueError("Invalid parameter signature")
        param_types.append(param["type"])
    if returns not in RUNNER_TYPES or any(item not in RUNNER_TYPES for item in param_types):
        raise ValueError("Unsupported parameter or return type")
    return param_types, returns


def _escape_text(value: str, *, java: bool) -> str:
    out = []
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 32 or ord(ch) > 126:
            out.append(f"\\u{ord(ch):04x}" if java else f"\\x{ord(ch):02x}")
        else:
            out.append(ch)
    return "".join(out)


def _char_literal(value: Any, *, java: bool) -> str:
    if not isinstance(value, str) or len(value) != 1:
        raise ValueError("Character test value must be a one-character string")
    ch = value
    if ch == "\\":
        return "'\\\\'"
    if ch == "'":
        return "'\\''"
    if ch == "\n":
        return "'\\n'"
    if ch == "\r":
        return "'\\r'"
    if ch == "\t":
        return "'\\t'"
    if java:
        return f"'\\u{ord(ch):04x}'"
    if ord(ch) < 32 or ord(ch) > 126:
        return f"'\\x{ord(ch):02x}'"
    return f"'{ch}'"


def _cpp_literal(type_name: str, value: Any) -> str:
    if type_name == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Expected integer test value")
        return str(value)
    if type_name == "double":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Expected numeric test value")
        return repr(float(value))
    if type_name == "bool":
        if not isinstance(value, bool):
            raise ValueError("Expected boolean test value")
        return "true" if value else "false"
    if type_name == "char":
        return _char_literal(value, java=False)
    if type_name == "string":
        if not isinstance(value, str):
            raise ValueError("Expected string test value")
        return f'string("{_escape_text(value, java=False)}")'
    if type_name in {"int?", "double?", "bool?", "char?", "string?"}:
        base_type = type_name[:-1]
        if value is None:
            return f"optional<{CPP_TYPE_MAP[base_type]}>()"
        return f"optional<{CPP_TYPE_MAP[base_type]}>({_cpp_literal(base_type, value)})"
    if type_name == "map<string,int>":
        if not isinstance(value, dict):
            raise ValueError("Expected map test value")
        pairs = []
        for key in sorted(value):
            item = value[key]
            if not isinstance(key, str) or isinstance(item, bool) or not isinstance(item, int):
                raise ValueError("Invalid map test value")
            pairs.append(f'{{"{_escape_text(key, java=False)}", {item}}}')
        return f"map<string, int>{{{', '.join(pairs)}}}"
    if type_name.endswith("[]"):
        if not isinstance(value, list):
            raise ValueError("Expected list test value")
        element_type = type_name[:-2]
        items = ", ".join(_cpp_literal(element_type, item) for item in value)
        return f"vector<{CPP_TYPE_MAP[element_type]}>{{{items}}}"
    raise ValueError(f"Unsupported C++ type: {type_name}")


def _java_literal(type_name: str, value: Any) -> str:
    if type_name == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Expected integer test value")
        return str(value)
    if type_name == "double":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Expected numeric test value")
        return repr(float(value))
    if type_name == "bool":
        if not isinstance(value, bool):
            raise ValueError("Expected boolean test value")
        return "true" if value else "false"
    if type_name == "char":
        return _char_literal(value, java=True)
    if type_name == "string":
        if not isinstance(value, str):
            raise ValueError("Expected string test value")
        return f'"{_escape_text(value, java=True)}"'
    if type_name in {"int?", "double?", "bool?", "char?", "string?"}:
        base_type = type_name[:-1]
        if value is None:
            return f"({JAVA_TYPE_MAP[type_name]}) null"
        return _java_literal(base_type, value)
    if type_name == "map<string,int>":
        if not isinstance(value, dict):
            raise ValueError("Expected map test value")
        pairs = []
        for key in sorted(value):
            item = value[key]
            if not isinstance(key, str) or isinstance(item, bool) or not isinstance(item, int):
                raise ValueError("Invalid map test value")
            pairs.append(f'"{_escape_text(key, java=True)}", {item}')
        return f"makeMap({', '.join(pairs)})"
    if type_name.endswith("[]"):
        if not isinstance(value, list):
            raise ValueError("Expected list test value")
        element_type = type_name[:-2]
        items = ", ".join(_java_literal(element_type, item) for item in value)
        return f"new {JAVA_TYPE_MAP[element_type]}[]{{{items}}}"
    raise ValueError(f"Unsupported Java type: {type_name}")


def validate_java_submission(code: str, function_name: str) -> tuple[bool, str]:
    if not isinstance(code, str) or not code.strip():
        return False, "Code is empty"
    if len(code) > base.MAX_CODE_CHARS:
        return False, f"Code exceeds {base.MAX_CODE_CHARS} characters"
    if not function_name or not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", function_name):
        return False, "Invalid function name configured for this question"
    if JAVA_FORBIDDEN.search(code):
        return False, "Submission uses an API that is not allowed in the Java runner"
    if "class Solution" not in code:
        return False, "Define the Solution class with the requested method"
    return True, ""


def validate_cpp_submission(code: str, function_name: str) -> tuple[bool, str]:
    if not isinstance(code, str) or not code.strip():
        return False, "Code is empty"
    if len(code) > base.MAX_CODE_CHARS:
        return False, f"Code exceeds {base.MAX_CODE_CHARS} characters"
    if not function_name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", function_name):
        return False, "Invalid function name configured for this question"
    for line in code.splitlines():
        stripped = line.strip()
        if not stripped.startswith("#"):
            continue
        match = re.match(r'#\s*include\s*[<"]([^>"]+)[>"]\s*(?://.*)?$', stripped)
        if not match:
            return False, "Only simple #include directives for allowed headers are permitted"
        header = match.group(1)
        if header not in CPP_ALLOWED_HEADERS:
            return False, f"Header <{header}> is not allowed in the C++ runner"
    if CPP_FORBIDDEN.search(code):
        return False, "Submission uses an API that is not allowed in the C++ runner"
    if "class Solution" not in code:
        return False, "Define the Solution class with the requested method"
    return True, ""


def _resolve_tool(env_key: str, default_names: tuple[str, ...]) -> str | None:
    override = (os.getenv(env_key) or "").strip()
    candidates = (override,) if override else default_names
    for candidate in candidates:
        if not candidate:
            continue
        found = shutil.which(candidate)
        if found:
            return found
        try:
            if Path(candidate).is_file():
                return str(Path(candidate))
        except OSError:
            pass
    return None


def _runner_timeouts() -> tuple[float, float]:
    try:
        run_timeout = float(os.getenv("CODE_RUNNER_TIMEOUT_SECONDS", "4") or 4)
    except ValueError:
        run_timeout = 4.0
    run_timeout = max(1.0, min(10.0, run_timeout))
    try:
        compile_timeout = float(os.getenv("CODE_RUNNER_COMPILE_TIMEOUT_SECONDS", "15") or 15)
    except ValueError:
        compile_timeout = 15.0
    compile_timeout = max(3.0, min(30.0, compile_timeout))
    return run_timeout, compile_timeout


def _result_template(language: str, total: int, started: float) -> dict[str, Any]:
    return {
        "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
        "error": None, "detail": "", "timed_out": False, "runner": language,
        "runtime_ms": int(round((time.perf_counter() - started) * 1000)),
    }


def _disabled_result(language: str, total: int) -> dict[str, Any]:
    return {
        "enabled": False, "ok": False, "results": [], "passed": 0, "total": total,
        "error": "runner_disabled", "detail": "Code execution is disabled on this server",
        "timed_out": False, "runner": language, "runtime_ms": 0,
    }


def _invalid_cases_result(language: str, detail: str) -> dict[str, Any]:
    return {
        "enabled": True, "ok": False, "results": [], "passed": 0, "total": 0,
        "error": "invalid_test_cases", "detail": str(detail)[:200], "timed_out": False,
        "runner": language, "runtime_ms": 0,
    }


def _parse_harness_output(proc: subprocess.CompletedProcess[str], total: int, include_actual: bool) -> dict[str, Any]:
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    try:
        data = json.loads(lines[-1]) if lines else {}
    except (ValueError, TypeError):
        data = {}
    if not isinstance(data, dict) or not data.get("ok"):
        stage = data.get("stage") if isinstance(data, dict) else None
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": (data.get("error") if isinstance(data, dict) else None) or "failed_to_load",
            "detail": "Code could not be loaded" if stage == "load" else "Code execution failed",
            "timed_out": False,
        }
    raw_results = data.get("results") if isinstance(data.get("results"), list) else []
    results: list[dict[str, Any]] = []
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
    return {
        "enabled": True, "ok": True, "results": results,
        "passed": sum(1 for row in results if row["passed"]), "total": total,
        "error": None, "detail": "", "timed_out": False,
    }


def _cpp_harness_source(candidate: str, function_name: str, param_types: list[str],
                        return_type: str, cases: list[dict[str, Any]], include_actual: bool) -> str:
    helpers = r"""
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;

static string json_string(const string& value) {
    string out = "\"";
    for (unsigned char ch : value) {
        switch (ch) {
            case '\\': out += "\\\\"; break;
            case '"': out += "\\\""; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (ch < 32 || ch > 126) {
                    ostringstream esc;
                    esc << "\\u" << hex << setw(4) << setfill('0') << int(ch);
                    out += esc.str();
                } else {
                    out += char(ch);
                }
        }
    }
    out += "\"";
    return out;
}

static string jsonify(const string& value) { return json_string(value); }
static string jsonify(char value) { return json_string(string(1, value)); }
static string jsonify(bool value) { return value ? "true" : "false"; }
static string jsonify(int value) { return to_string(value); }
static string jsonify(long long value) { return to_string(value); }
static string jsonify(double value) {
    if (!std::isfinite(value)) return "null";
    ostringstream out;
    out << setprecision(15) << value;
    string text = out.str();
    if (text.find('.') == string::npos && text.find('e') == string::npos && text.find('E') == string::npos) {
        text += ".0";
    }
    return text;
}
static string jsonify(const map<string, int>& values) {
    string out = "{";
    bool first = true;
    for (const auto& entry : values) {
        if (!first) out += ",";
        first = false;
        out += json_string(entry.first) + ":" + jsonify(entry.second);
    }
    out += "}";
    return out;
}
template <typename T> static string jsonify(const optional<T>& value);
template <typename T> static string jsonify(const vector<T>& values);
template <typename T> static string jsonify(const vector<T>& values) {
    string out = "[";
    for (size_t i = 0; i < values.size(); ++i) {
        if (i) out += ",";
        out += jsonify(values[i]);
    }
    out += "]";
    return out;
}
static string jsonify(const vector<bool>& values) {
    string out = "[";
    for (size_t i = 0; i < values.size(); ++i) {
        if (i) out += ",";
        out += jsonify(bool(values[i]));
    }
    out += "]";
    return out;
}
template <typename T> static string jsonify(const optional<T>& value) {
    return value.has_value() ? jsonify(*value) : "null";
}
"""
    blocks = []
    for index, case in enumerate(cases):
        args = case.get("args", [])
        if not isinstance(args, list) or len(args) != len(param_types):
            raise ValueError("Test case arguments do not match signature")
        declarations = []
        names = []
        for position, (param_type, value) in enumerate(zip(param_types, args)):
            name = f"arg_{index}_{position}"
            declarations.append(
                f"        {CPP_TYPE_MAP[param_type]} {name} = {_cpp_literal(param_type, value)};"
            )
            names.append(name)
        call = f"solver.{function_name}({', '.join(names)})"
        expected = _cpp_literal(return_type, case.get("expected"))
        actual_clause = (
            'cout << ",\\"actual\\":" << actual_json;'
            if include_actual else 'cout << ",\\"actual\\":null";'
        )
        blocks.append(
            f'''    if ({index} > 0) cout << ",";
    try {{
{chr(10).join(declarations)}
        auto actual = {call};
        string actual_json = jsonify(actual);
        auto expected = {expected};
        bool passed = actual_json == jsonify(expected);
        cout << "{{\\"passed\\":" << (passed ? "true" : "false") << ",\\"error\\":null";
        {actual_clause}
        cout << "}}";
    }} catch (const std::exception&) {{
        cout << "{{\\"passed\\":false,\\"error\\":\\"RuntimeError\\",\\"actual\\":null}}";
    }} catch (...) {{
        cout << "{{\\"passed\\":false,\\"error\\":\\"RuntimeError\\",\\"actual\\":null}}";
    }}'''
        )
    main = f'''
int main() {{
    ios::sync_with_stdio(false);
    Solution solver;
    cout << "{{\\"ok\\":true,\\"results\\":[";
{chr(10).join(blocks)}
    cout << "]}}" << endl;
    return 0;
}}
'''
    return helpers + "\n" + candidate + "\n" + main


def _java_harness_source(candidate: str, function_name: str, param_types: list[str],
                         return_type: str, cases: list[dict[str, Any]], include_actual: bool) -> str:
    harness = r"""import java.util.*;
import java.lang.reflect.Array;

public class Main {
    static String escape(String value) {
        if (value == null) return "null";
        StringBuilder out = new StringBuilder("\"");
        for (int i = 0; i < value.length(); i++) {
            char ch = value.charAt(i);
            switch (ch) {
                case '\\': out.append("\\\\"); break;
                case '"': out.append("\\\""); break;
                case '\n': out.append("\\n"); break;
                case '\r': out.append("\\r"); break;
                case '\t': out.append("\\t"); break;
                default:
                    if (ch < 32 || ch > 126) {
                        out.append(String.format("\\u%04x", (int) ch));
                    } else {
                        out.append(ch);
                    }
            }
        }
        out.append("\"");
        return out.toString();
    }

    static String jsonify(Object value) {
        if (value == null) return "null";
        if (value instanceof Boolean) return ((Boolean) value) ? "true" : "false";
        if (value instanceof Double || value instanceof Float) {
            double number = ((Number) value).doubleValue();
            if (Double.isNaN(number) || Double.isInfinite(number)) return "null";
            return Double.toString(number);
        }
        if (value instanceof Number) return value.toString();
        if (value instanceof Character || value instanceof String) return escape(value.toString());
        if (value instanceof Map<?, ?>) {
            Map<?, ?> map = (Map<?, ?>) value;
            Map<String, Object> byKey = new TreeMap<>();
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                byKey.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            StringBuilder out = new StringBuilder("{");
            boolean first = true;
            for (Map.Entry<String, Object> entry : byKey.entrySet()) {
                if (!first) out.append(",");
                first = false;
                out.append(escape(entry.getKey())).append(":").append(jsonify(entry.getValue()));
            }
            out.append("}");
            return out.toString();
        }
        if (value.getClass().isArray()) {
            int length = Array.getLength(value);
            StringBuilder out = new StringBuilder("[");
            for (int i = 0; i < length; i++) {
                if (i > 0) out.append(",");
                out.append(jsonify(Array.get(value, i)));
            }
            out.append("]");
            return out.toString();
        }
        if (value instanceof Iterable<?>) {
            StringBuilder out = new StringBuilder("[");
            boolean first = true;
            for (Object item : (Iterable<?>) value) {
                if (!first) out.append(",");
                first = false;
                out.append(jsonify(item));
            }
            out.append("]");
            return out.toString();
        }
        return escape(String.valueOf(value));
    }

    static Map<String, Integer> makeMap(Object... pairs) {
        Map<String, Integer> result = new TreeMap<>();
        for (int i = 0; i + 1 < pairs.length; i += 2) {
            result.put((String) pairs[i], ((Number) pairs[i + 1]).intValue());
        }
        return result;
    }

    static void emitTest(StringBuilder out, Object actual, Object expected, boolean includeActual) {
        String actualJson = jsonify(actual);
        String expectedJson = jsonify(expected);
        boolean passed = actualJson.equals(expectedJson);
        out.append("{\"passed\":").append(passed).append(",\"error\":null");
        if (includeActual) out.append(",\"actual\":").append(actualJson);
        else out.append(",\"actual\":null");
        out.append("}");
    }

    static void emitError(StringBuilder out) {
        out.append("{\"passed\":false,\"error\":\"RuntimeError\",\"actual\":null}");
    }

    public static void main(String[] args) {
        StringBuilder out = new StringBuilder();
        out.append("{\"ok\":true,\"results\":[");
        try {
            Solution solver = new Solution();
"""
    include_literal = "true" if include_actual else "false"
    blocks = []
    for index, case in enumerate(cases):
        args = case.get("args", [])
        if not isinstance(args, list) or len(args) != len(param_types):
            raise ValueError("Test case arguments do not match signature")
        literals = ", ".join(_java_literal(param_type, value) for param_type, value in zip(param_types, args))
        expected = _java_literal(return_type, case.get("expected"))
        separator = '            out.append(",");\n' if index > 0 else ""
        blocks.append(
            f'''{separator}            try {{
                emitTest(out, solver.{function_name}({literals}), {expected}, {include_literal});
            }} catch (Throwable error) {{
                emitError(out);
            }}'''
        )
    footer = r"""
        } catch (Throwable error) {
            System.out.println("{\"ok\":false,\"stage\":\"load\",\"error\":\"failed_to_load\"}");
            return;
        }
        out.append("]}");
        System.out.println(out.toString());
    }
}
"""
    return harness + "\n".join(blocks) + footer


def _compile_and_run(
    *,
    language: str,
    code: str,
    function_name: str,
    signature: Any,
    test_cases: Any,
    include_actual: bool,
    validator,
    resolve_tools,
    write_and_build,
) -> dict[str, Any]:
    try:
        param_types, return_type = _signature_types(signature)
        cases = base._validate_test_cases(test_cases)
    except (ValueError, TypeError) as exc:
        return _invalid_cases_result(language, str(exc))
    total = len(cases)
    if not base.code_execution_enabled():
        return _disabled_result(language, total)
    ok, message = validator(code or "", function_name)
    if not ok:
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": "invalid_submission", "detail": message[:240], "timed_out": False,
            "runner": language, "runtime_ms": 0,
        }
    started = time.perf_counter()
    tools = resolve_tools()
    if tools is None:
        result = _result_template(language, total, started)
        result["error"] = "runner_unavailable"
        result["detail"] = (
            "Java compiler or runtime is not installed on this server"
            if language == "java" else "C++ compiler is not installed on this server"
        )
        return result
    run_timeout, compile_timeout = _runner_timeouts()
    if not base._RUNNER_SLOTS.acquire(timeout=min(2.0, run_timeout)):
        return {
            "enabled": True, "ok": False, "results": [], "passed": 0, "total": total,
            "error": "runner_busy", "detail": "Code runner is busy; try again shortly",
            "timed_out": False, "runner": language, "runtime_ms": 0,
        }
    proc = None
    timed_out_result: dict[str, Any] | None = None
    try:
        try:
            with tempfile.TemporaryDirectory(prefix=f"interniq-{language}-") as tmp:
                try:
                    proc = write_and_build(
                        tmp, code, function_name, param_types, return_type, cases,
                        include_actual, tools, run_timeout, compile_timeout, started, language,
                    )
                except subprocess.TimeoutExpired as exc:
                    timed_out_result = _result_template(language, total, started)
                    timed_out_result.update({
                        "error": "time_limit_exceeded",
                        "detail": str(exc) if str(exc) else "Code did not finish in time",
                        "timed_out": True,
                    })
                except _CompileRejected:
                    result = _result_template(language, total, started)
                    result.update({
                        "error": "invalid_submission",
                        "detail": "Code did not compile",
                    })
                    return result
        except Exception:
            result = _result_template(language, total, started)
            result.update({"error": "runner_unavailable", "detail": "Code runner could not start"})
            return result
    finally:
        base._RUNNER_SLOTS.release()
    if timed_out_result is not None:
        return timed_out_result
    result = _result_template(language, total, started)
    if proc is None or proc.returncode != 0:
        result.update({"error": "runtime_error", "detail": "Code process stopped unexpectedly"})
        return result
    parsed = _parse_harness_output(proc, total, include_actual)
    parsed["runner"] = language
    parsed["runtime_ms"] = result["runtime_ms"]
    return parsed


class _CompileRejected(Exception):
    pass


def run_java_tests(
    code: str,
    function_name: str,
    signature: Any,
    test_cases: Any,
    *,
    include_actual: bool = False,
) -> dict[str, Any]:
    def resolve_tools():
        javac = _resolve_tool("CODE_RUNNER_JAVAC", ("javac",))
        java = _resolve_tool("CODE_RUNNER_JAVA", ("java",))
        return (javac, java) if javac and java else None

    def write_and_build(tmp, source, fn_name, param_types, return_type, cases,
                        include_actual, tools, run_timeout, compile_timeout, started, language):
        javac, java = tools
        work = Path(tmp)
        solution_file = work / "Solution.java"
        main_file = work / "Main.java"
        solution_file.write_text(source, encoding="utf-8")
        main_file.write_text(
            _java_harness_source(source, fn_name, param_types, return_type, cases, include_actual),
            encoding="utf-8",
        )
        classes = work / "classes"
        classes.mkdir()
        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "TEMP": tmp, "TMP": tmp,
        }
        compiled = subprocess.run(  # nosec B603
            [javac, "-encoding", "UTF-8", "-d", str(classes), str(solution_file), str(main_file)],
            capture_output=True, text=True, timeout=compile_timeout, cwd=tmp, env=env,
        )
        if compiled.returncode != 0:
            raise _CompileRejected()
        return subprocess.run(  # nosec B603
            [java, "-cp", str(classes), "Main"],
            capture_output=True, text=True, timeout=run_timeout, cwd=tmp, env=env,
        )

    return _compile_and_run(
        language="java", code=code, function_name=function_name, signature=signature,
        test_cases=test_cases, include_actual=include_actual,
        validator=validate_java_submission, resolve_tools=resolve_tools,
        write_and_build=write_and_build,
    )


def run_cpp_tests(
    code: str,
    function_name: str,
    signature: Any,
    test_cases: Any,
    *,
    include_actual: bool = False,
) -> dict[str, Any]:
    def resolve_tools():
        compiler = _resolve_tool("CODE_RUNNER_CPP_COMPILER", ("g++", "clang++", "c++"))
        return (compiler,) if compiler else None

    def write_and_build(tmp, source, fn_name, param_types, return_type, cases,
                        include_actual, tools, run_timeout, compile_timeout, started, language):
        compiler = tools[0]
        work = Path(tmp)
        source_file = work / "solution.cpp"
        source_file.write_text(
            _cpp_harness_source(source, fn_name, param_types, return_type, cases, include_actual),
            encoding="utf-8",
        )
        executable = work / ("solution.exe" if os.name == "nt" else "solution")
        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "TEMP": tmp, "TMP": tmp,
        }
        compiled = subprocess.run(  # nosec B603
            [compiler, "-std=c++17", "-O2", "-o", str(executable), str(source_file)],
            capture_output=True, text=True, timeout=compile_timeout, cwd=tmp, env=env,
        )
        if compiled.returncode != 0:
            raise _CompileRejected()
        return subprocess.run(  # nosec B603
            [str(executable)], capture_output=True, text=True,
            timeout=run_timeout, cwd=tmp, env=env,
        )

    return _compile_and_run(
        language="cpp", code=code, function_name=function_name, signature=signature,
        test_cases=test_cases, include_actual=include_actual,
        validator=validate_cpp_submission, resolve_tools=resolve_tools,
        write_and_build=write_and_build,
    )
