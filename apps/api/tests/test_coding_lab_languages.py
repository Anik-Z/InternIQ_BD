"""Unit tests for Java/C++ practice-lab runners (no compiler required)."""
import json
import subprocess

from app import code_runner_languages as runners


PAIR_SIGNATURE = {
    "params": [
        {"name": "nums", "type": "int[]"},
        {"name": "target", "type": "int"},
    ],
    "returns": "int[]",
}
PAIR_TESTS = [{"args": [[2, 7, 11, 15], 9], "expected": [0, 1]}]


def test_typed_literals_for_java_and_cpp():
    assert runners._java_literal("int", 4) == "4"
    assert runners._java_literal("double", 2) == "2.0"
    assert runners._java_literal("bool", True) == "true"
    assert runners._java_literal("char", "\n") == "'\\n'"
    assert runners._java_literal("string", 'a"b') == '"a\\"b"'
    assert runners._java_literal("int?", None) == "(Integer) null"
    assert runners._java_literal("int?", 3) == "3"
    assert runners._java_literal("int[]", [1, 2]) == "new int[]{1, 2}"
    assert runners._java_literal("int[][]", [[1], [2, 3]]) == "new int[][]{new int[]{1}, new int[]{2, 3}}"
    assert runners._java_literal("map<string,int>", {"b": 2, "a": 1}) == 'makeMap("a", 1, "b", 2)'
    assert runners._cpp_literal("int", 4) == "4"
    assert runners._cpp_literal("double", 2) == "2.0"
    assert runners._cpp_literal("bool", False) == "false"
    assert runners._cpp_literal("char", "x") == "'x'"
    assert runners._cpp_literal("string", 'a"b') == 'string("a\\"b")'
    assert runners._cpp_literal("int?", None) == "optional<int>()"
    assert runners._cpp_literal("int?", 3) == "optional<int>(3)"
    assert runners._cpp_literal("int[]", [1, 2]) == "vector<int>{1, 2}"
    assert runners._cpp_literal("int?[]", [1, None]) == "vector<optional<int>>{optional<int>(1), optional<int>()}"
    assert runners._cpp_literal("map<string,int>", {"b": 2, "a": 1}) == 'map<string, int>{{"a", 1}, {"b", 2}}'


def test_literal_type_validation_rejects_mismatches():
    for converter in (runners._java_literal, runners._cpp_literal):
        for type_name, value in [
            ("int", True),
            ("int", "x"),
            ("bool", 1),
            ("char", "ab"),
            ("string", 3),
            ("int[]", "not-a-list"),
            ("map<string,int>", {"a": "x"}),
        ]:
            try:
                converter(type_name, value)
            except ValueError:
                pass
            else:  # pragma: no cover - failure message
                raise AssertionError(f"{converter.__name__} accepted {type_name!r} = {value!r}")


def test_java_and_cpp_validators_reject_unsafe_submissions():
    java_ok = (
        "class Solution {\n"
        "    public int[] pairSum(int[] nums, int target) { return new int[]{}; }\n"
        "}"
    )
    cpp_ok = (
        "#include <vector>\n"
        "class Solution {\n"
        "public:\n"
        "    vector<int> pairSum(vector<int> nums, int target) { return {}; }\n"
        "};"
    )
    assert runners.validate_java_submission(java_ok, "pairSum") == (True, "")
    assert runners.validate_cpp_submission(cpp_ok, "pairSum") == (True, "")
    for bad in [
        "class Solution { void f() { Runtime.getRuntime().exec(\"x\"); } }",
        "class Solution { void f() { System.exit(0); } }",
        "package evil; class Solution {}",
        "class Solution { native void f(); }",
        "",
    ]:
        ok, _message = runners.validate_java_submission(bad, "pairSum")
        assert ok is False, bad
    for bad in [
        "#include <fstream>\nclass Solution {};",
        "#define X 1\nclass Solution {};",
        "class Solution { void f() { system(\"x\"); } };",
        "class Solution { void f() { ifstream in(\"x\"); } };",
        "#include <vector>\n#error nope\nclass Solution {};",
        "",
    ]:
        ok, _message = runners.validate_cpp_submission(bad, "pairSum")
        assert ok is False, bad


def test_harness_sources_include_tests_and_not_candidate_code():
    java = runners._java_harness_source(
        "CANDIDATE_SENTINEL", "pairSum", ["int[]", "int"], "int[]",
        PAIR_TESTS, include_actual=True)
    assert "CANDIDATE_SENTINEL" not in java
    assert "solver.pairSum" in java
    assert "new int[]{2, 7, 11, 15}, 9" in java
    assert "true" in java  # includeActual flag passed to emitTest

    cpp = runners._cpp_harness_source(
        "CANDIDATE_SENTINEL", "pairSum", ["int[]", "int"], "int[]",
        PAIR_TESTS, include_actual=False)
    assert cpp.index("CANDIDATE_SENTINEL") < cpp.index("int main()")
    assert "solver.pairSum(arg_0_0, arg_0_1)" in cpp
    assert "vector<int>{2, 7, 11, 15}" in cpp
    assert "actual_json" in cpp


def test_parse_harness_output_sanitizes_and_handles_failures():
    payload = {
        "ok": True,
        "results": [
            {"passed": True, "error": None, "actual": [0, 1]},
            {"passed": False, "error": "RuntimeError", "actual": None},
        ],
    }
    stdout = "noise\n" + json.dumps(payload)
    proc = subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")
    public = runners._parse_harness_output(proc, 2, include_actual=True)
    assert public["ok"] is True and public["passed"] == 1
    assert public["results"][0]["actual"] == [0, 1]
    assert public["results"][1] == {"passed": False, "error": "RuntimeError", "actual": None}
    hidden = runners._parse_harness_output(proc, 2, include_actual=False)
    assert hidden["results"][0] == {"passed": True, "error": None}
    broken = runners._parse_harness_output(
        subprocess.CompletedProcess(args=[], returncode=0, stdout="not json", stderr=""),
        2, include_actual=False)
    assert broken["ok"] is False and broken["results"] == []


def test_java_and_cpp_runners_gate_on_enabled_and_toolchain(monkeypatch):
    java_code = "class Solution { public int[] pairSum(int[] nums, int target) { return new int[]{}; } }"
    cpp_code = "class Solution { public: vector<int> pairSum(vector<int> nums, int target) { return {}; } };"

    monkeypatch.setenv("CODE_RUNNER_ENABLED", "false")
    java_disabled = runners.run_java_tests(java_code, "pairSum", PAIR_SIGNATURE, PAIR_TESTS)
    cpp_disabled = runners.run_cpp_tests(cpp_code, "pairSum", PAIR_SIGNATURE, PAIR_TESTS)
    assert java_disabled["enabled"] is False and java_disabled["error"] == "runner_disabled"
    assert java_disabled["runner"] == "java"
    assert cpp_disabled["enabled"] is False and cpp_disabled["error"] == "runner_disabled"
    assert cpp_disabled["runner"] == "cpp"

    monkeypatch.setenv("CODE_RUNNER_ENABLED", "true")
    monkeypatch.setattr(runners, "_resolve_tool", lambda *_args, **_kwargs: None)
    java_unavailable = runners.run_java_tests(java_code, "pairSum", PAIR_SIGNATURE, PAIR_TESTS)
    cpp_unavailable = runners.run_cpp_tests(cpp_code, "pairSum", PAIR_SIGNATURE, PAIR_TESTS)
    assert java_unavailable["error"] == "runner_unavailable" and java_unavailable["runner"] == "java"
    assert cpp_unavailable["error"] == "runner_unavailable" and cpp_unavailable["runner"] == "cpp"


def test_runner_rejects_invalid_signature_or_tests(monkeypatch):
    monkeypatch.setenv("CODE_RUNNER_ENABLED", "true")
    result = runners.run_java_tests(
        "class Solution { public int[] pairSum(int[] nums, int target) { return new int[]{}; } }",
        "pairSum",
        {"params": [{"name": "nums", "type": "mystery"}], "returns": "int[]"},
        PAIR_TESTS,
    )
    assert result["error"] == "invalid_test_cases" and result["total"] == 0
    result = runners.run_cpp_tests(
        "class Solution { public: vector<int> pairSum(vector<int> nums, int target) { return {}; } };",
        "pairSum", PAIR_SIGNATURE, [],
    )
    assert result["error"] == "invalid_test_cases" and result["total"] == 0
