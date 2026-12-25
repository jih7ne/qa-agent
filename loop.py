import json
from datetime import datetime
from pathlib import Path
from typing import Literal

import anyio
from pydantic import BaseModel

from llm import ask
from tools import TOOL_NAMES, make_server, run_pytest
from writer import API, STORY_ID
from writer import PROMPT as WRITING_RULES

PROMPT = f"""You are a QA agent. Your goal is a pytest file that correctly automates the approved test cases.
You have two tools: run_tests and write_tests.

1. If there is a current test file, run it first. If not, write it, then run it.
2. Find the cause of each failure:
   - test_bug: the test does not follow the approved case or the API description. Repair it and run again.
   - app_bug: the test follows both, but the app answers something else. Leave the test failing and report it.
   - environment: the app cannot be reached. Stop and report it.
3. Stop when nothing fails, or when every remaining failure is an app_bug or an environment issue.

Never change an expected result or remove a check to make a test pass.
In your report, list only the failures that remain at the end.

Rules for the test file:
{WRITING_RULES}"""


class Failure(BaseModel):
    test: str
    cause: Literal["test_bug", "app_bug", "environment"]
    reason: str


class Report(BaseModel):
    summary: str
    repairs: list[str]
    remaining_failures: list[Failure]


async def main():
    approved = json.loads(Path(f"approved/{STORY_ID}.json").read_text(encoding="utf-8"))
    cases = approved["cases"]
    file = Path("tests_generated") / f"test_{STORY_ID.lower().replace('-', '_')}.py"
    current = file.read_text(encoding="utf-8") if file.exists() else "none"
    material = {"test_data": approved["test_data"], "cases": cases}
    question = (
        f"API:\n{API}\n\nApproved cases:\n{json.dumps(material, indent=2, ensure_ascii=False)}"
        f"\n\nCurrent test file:\n{current}"
    )

    print(f"Agent working on {STORY_ID}...")
    log = []
    server = make_server(file, cases, log)
    answer = await ask(PROMPT, question, Report.model_json_schema(), server, TOOL_NAMES)
    report = Report(**answer)

    # never trust the agent's own word: run the tests once more ourselves
    final = run_pytest(file) if file.exists() else "no test file"
    print("\nFinal check:", final.strip().splitlines()[-1])
    print("Agent says:", report.summary)
    for repair in report.repairs:
        print("Repaired:", repair)
    for failure in report.remaining_failures:
        print(f"{failure.cause}: {failure.test}: {failure.reason}")

    evidence = Path("evidence")
    evidence.mkdir(exist_ok=True)
    path = evidence / f"loop-{datetime.now():%Y%m%d-%H%M%S}.json"
    record = {
        "prompt": PROMPT,
        "question": question,
        "steps": log,
        "report": report.model_dump(),
        "final_check": final,
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved to", path)


if __name__ == "__main__":
    anyio.run(main)