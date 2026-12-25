import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from claude_agent_sdk import create_sdk_mcp_server, tool

from writer import find_problems

MAX_WRITES = 5
TOOL_NAMES = ("run_tests", "write_tests")


def run_pytest(file: Path) -> str:
    """Run one test file and return what pytest prints."""
    command = [sys.executable, "-m", "pytest", str(file), "-q", "--tb=short", "-p", "no:cacheprovider"]
    env = {**os.environ, "PYTHONUTF8": "1"}
    try:
        done = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=120
        )
    except subprocess.TimeoutExpired:
        return "Stopped: the tests took more than 120 seconds"
    return (done.stdout + done.stderr)[-6000:]


def test_functions(code: str) -> dict:
    """Map each case ID to its test function."""
    functions = {}
    for node in ast.parse(code).body:
        match = re.match(r"test_tc_(\d+)", getattr(node, "name", ""))
        if match:
            functions[f"TC-{match.group(1)}"] = node
    return functions


def count_asserts(function) -> int:
    return sum(isinstance(node, ast.Assert) for node in ast.walk(function))


def find_weakened(code: str, cases: list[dict], old_code: str | None) -> list[str]:
    """Refuse a test that no longer checks the approved result."""
    problems = []
    functions = test_functions(code)
    for case in cases:
        expected = re.search(r"\b[1-5]\d\d\b", case["expected"])
        if not expected:
            continue
        checked = set()
        for node in ast.walk(functions[case["id"]]):
            if isinstance(node, ast.Assert) and "status_code ==" in ast.unparse(node.test):
                checked |= {int(code) for code in re.findall(r"status_code == (\d+)", ast.unparse(node.test))}
        if checked != {int(expected.group())}:
            problems.append(f"{case['id']} must check status {expected.group()}, but checks {sorted(checked)}")

    try:
        old_functions = test_functions(old_code) if old_code else {}
    except SyntaxError:
        old_functions = {}
    for case_id, old in old_functions.items():
        if case_id in functions and count_asserts(functions[case_id]) < count_asserts(old):
            problems.append(f"{case_id} has fewer checks than before")
    return problems


def make_server(file: Path, cases: list[dict], log: list[dict]):
    """Create the two tools the agent is allowed to use."""
    writes = 0

    def answer(name: str, text: str, code: str | None = None) -> dict:
        log.append({"tool": name, "code": code, "result": text})
        print(f"  {len(log)}. {name}: {text.strip().splitlines()[-1]}")
        return {"content": [{"type": "text", "text": text}]}

    @tool("run_tests", "Run the current test file on the app and return the pytest output", {})
    async def run_tests(args):
        if not file.exists():
            return answer("run_tests", "There is no test file yet. Use write_tests first.")
        return answer("run_tests", run_pytest(file))

    @tool("write_tests", "Replace the whole test file. Send the complete Python code.", {"code": str})
    async def write_tests(args):
        nonlocal writes
        code = args["code"]
        if writes >= MAX_WRITES:
            return answer("write_tests", "Refused: no attempts left. Stop and report.", code)
        writes += 1
        problems = find_problems(code, [case["id"] for case in cases])
        if not problems:
            old_code = file.read_text(encoding="utf-8") if file.exists() else None
            problems = find_weakened(code, cases, old_code)
        if problems:
            return answer("write_tests", "Refused, file not changed: " + "; ".join(problems), code)
        file.parent.mkdir(exist_ok=True)
        file.write_text(code, encoding="utf-8")
        return answer("write_tests", f"Saved. Attempts left: {MAX_WRITES - writes}", code)

    return create_sdk_mcp_server("qa", tools=[run_tests, write_tests])