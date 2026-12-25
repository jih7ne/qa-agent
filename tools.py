"""The two tools the agent can use, and the checks that stop it from cheating."""
import ast
import os
import re
import subprocess
import sys

from claude_agent_sdk import create_sdk_mcp_server, tool

from project import BASE_URL, TEST_FILE

MAX_WRITES = 5
TOOL_NAMES = ("run_tests", "write_tests")
ALLOWED_IMPORTS = {"os", "json", "urllib", "httpx", "pytest"}


def run_pytest() -> str:
    """Run the test file of this story and return what pytest prints."""
    if not TEST_FILE.exists():
        return "There is no test file yet. Use write_tests first."
    command = [sys.executable, "-m", "pytest", str(TEST_FILE), "-q", "--tb=short", "-p", "no:cacheprovider"]
    env = {**os.environ, "PYTHONUTF8": "1", "BASE_URL": BASE_URL}
    try:
        done = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=120
        )
    except subprocess.TimeoutExpired:
        return "Stopped: the tests took more than 120 seconds"
    return (done.stdout + done.stderr)[-8000:]


def find_tests(tree: ast.Module) -> list[tuple[str, ast.FunctionDef]]:
    """List the test functions with their case ID."""
    tests = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            match = re.match(r"test_tc_(\d+)", node.name)
            tests.append((f"TC-{match.group(1)}" if match else node.name, node))
    return tests


def count_asserts(function) -> int:
    return sum(isinstance(node, ast.Assert) for node in ast.walk(function))


def checked_statuses(function) -> list[int]:
    """The status codes a test really checks, such as [201, 200]."""
    codes = []
    for node in ast.walk(function):
        if isinstance(node, ast.Assert):
            codes += [int(code) for code in re.findall(r"status_code == (\d+)", ast.unparse(node.test))]
    return sorted(codes)


def expected_statuses(case: dict) -> list[int]:
    if "expected_statuses" in case:
        return sorted(case["expected_statuses"])
    # cases approved before this field existed: take the first code in the text
    match = re.search(r"\b[1-5]\d\d\b", case["expected"])
    return [int(match.group())] if match else []


def find_problems(code: str, cases: list[dict], old_code: str | None) -> list[str]:
    """Reasons to refuse a test file. An empty list means it is accepted."""
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        return [f"not valid Python: {error}"]

    problems = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or "."]
        for name in names:
            if name.split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"import not allowed: {name}")

    tests = find_tests(tree)
    found = [case_id for case_id, _ in tests]
    approved = {case["id"]: case for case in cases}
    for case_id in approved:
        if found.count(case_id) != 1:
            problems.append(f"{case_id} has {found.count(case_id)} tests instead of 1")

    old_tests = {}
    if old_code:
        try:
            old_tests = dict(find_tests(ast.parse(old_code)))
        except SyntaxError:
            pass

    for case_id, function in tests:
        if case_id not in approved:
            problems.append(f"test without an approved case: {case_id}")
            continue
        checked, expected = checked_statuses(function), expected_statuses(approved[case_id])
        if checked != expected:
            problems.append(f"{case_id} must check status codes {expected}, but checks {checked}")
        if case_id in old_tests and count_asserts(function) < count_asserts(old_tests[case_id]):
            problems.append(f"{case_id} has fewer checks than before")
    return problems


def make_server(cases: list[dict], log: list[dict]):
    """Create the tools. Every call is printed and added to the log."""
    writes = 0

    def answer(name: str, text: str, code: str | None = None) -> dict:
        log.append({"tool": name, "code": code, "result": text})
        print(f"  {len(log)}. {name}: {text.strip().splitlines()[-1]}")
        return {"content": [{"type": "text", "text": text}]}

    @tool("run_tests", "Run the current test file on the app and return the pytest output", {})
    async def run_tests(args):
        return answer("run_tests", run_pytest())

    @tool("write_tests", "Replace the whole test file. Send the complete Python code.", {"code": str})
    async def write_tests(args):
        nonlocal writes
        code = args["code"]
        if writes >= MAX_WRITES:
            return answer("write_tests", "Refused: no attempts left. Stop and report.", code)
        writes += 1
        old_code = TEST_FILE.read_text(encoding="utf-8") if TEST_FILE.exists() else None
        problems = find_problems(code, cases, old_code)
        if problems:
            return answer("write_tests", "Refused, file not changed: " + "; ".join(problems), code)
        TEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        TEST_FILE.write_text(code, encoding="utf-8")
        return answer("write_tests", f"Saved. Attempts left: {MAX_WRITES - writes}", code)

    return create_sdk_mcp_server("qa", tools=[run_tests, write_tests])
