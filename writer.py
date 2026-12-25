import ast
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import anyio
from pydantic import BaseModel

from llm import ask

STORY_ID = sys.argv[1] if len(sys.argv) > 1 else "US-01"
ALLOWED_IMPORTS = {"os", "urllib", "httpx", "pytest"}

API = """GET /parcels/{number}
Success: 200 with {"number": "<the number>", "status": "<the status>"}
Errors: 400 or 404. Check only the status code, not the message."""

PROMPT = """You are a test automation engineer. Turn approved test cases into one pytest file.

- Write exactly one test function per case, named test_tc_01_short_description.
- Never add, skip, merge or change a case, and never change an expected result.
- Use httpx. Read the address once: os.environ.get("BASE_URL", "http://127.0.0.1:8000").
- Encode the number with urllib.parse.quote(number, safe="") before putting it in the URL.
- Use only the numbers in the test data for existing and unknown parcels.
- Import only os, urllib, httpx and pytest.
- No loops, no parametrize, no try/except, no skip."""


class TestFile(BaseModel):
    code: str


def find_problems(code: str, case_ids: list[str]) -> list[str]:
    """Check the generated file before saving it as a test."""
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        return [f"not valid Python: {error}"]

    problems = []
    found = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or "."]
        for name in names:
            if name.split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"import not allowed: {name}")

        if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
            match = re.match(r"test_tc_(\d+)", node.name)
            found.append(f"TC-{match.group(1)}" if match else node.name)
            if not any(isinstance(child, ast.Assert) for child in ast.walk(node)):
                problems.append(f"no assert in {node.name}")

    for case_id in case_ids:
        if found.count(case_id) != 1:
            problems.append(f"{case_id} has {found.count(case_id)} tests instead of 1")
    for name in sorted(set(found) - set(case_ids)):
        problems.append(f"test without an approved case: {name}")
    return problems


async def main():
    approved = json.loads(Path(f"approved/{STORY_ID}.json").read_text(encoding="utf-8"))
    case_ids = [case["id"] for case in approved["cases"]]
    material = {"test_data": approved["test_data"], "cases": approved["cases"]}
    question = f"API:\n{API}\n\n" + json.dumps(material, indent=2, ensure_ascii=False)

    print(f"Writing {len(case_ids)} tests for {STORY_ID}...")
    answer = await ask(PROMPT, question, TestFile.model_json_schema())
    code = TestFile(**answer).code
    problems = find_problems(code, case_ids)

    evidence = Path("evidence")
    evidence.mkdir(exist_ok=True)
    log = evidence / f"writer-{datetime.now():%Y%m%d-%H%M%S}.json"
    record = {"prompt": PROMPT, "question": question, "code": code, "problems": problems}
    log.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved to", log)

    if problems:
        raise SystemExit("Test file refused:\n- " + "\n- ".join(problems))

    folder = Path("tests_generated")
    folder.mkdir(exist_ok=True)
    file = folder / f"test_{STORY_ID.lower().replace('-', '_')}.py"
    file.write_text(code, encoding="utf-8")
    print(f"{len(case_ids)} tests written to {file}")


if __name__ == "__main__":
    anyio.run(main)