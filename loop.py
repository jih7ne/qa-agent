"""Step 3: the agent writes the tests, runs them and repairs its own mistakes."""
from typing import Literal

import anyio
from pydantic import BaseModel

from llm import ask
from project import (
    API,
    BASE_URL,
    STORY,
    STORY_ID,
    TEST_DATA,
    TEST_FILE,
    load_approved_cases,
    save_evidence,
    to_json,
)
from tools import TOOL_NAMES, make_server, run_pytest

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
- Exactly one test function per approved case, named test_tc_01_short_description.
- Never add, skip, merge or change a case.
- Use httpx. Read the address once: os.environ.get("BASE_URL", "{BASE_URL}").
- Encode values that go in the address with urllib.parse.quote(value, safe="").
- Inside the test function, check every request with: assert response.status_code == 200
- Also check the parts of the body that the expected result mentions.
- Import only os, json, urllib, httpx and pytest.
- No loops, no parametrize, no try/except, no skip."""


class Failure(BaseModel):
    test: str
    cause: Literal["test_bug", "app_bug", "environment"]
    reason: str


class Report(BaseModel):
    summary: str
    repairs: list[str]
    remaining_failures: list[Failure]


async def main():
    cases = load_approved_cases()
    current = TEST_FILE.read_text(encoding="utf-8") if TEST_FILE.exists() else "none"
    question = (
        f"Story:\n{STORY}\n\nAPI:\n{API}\n\nTest data:\n{to_json(TEST_DATA)}"
        f"\n\nApproved cases:\n{to_json(cases)}\n\nCurrent test file:\n{current}"
    )

    print(f"Agent working on {STORY_ID}, {len(cases)} approved cases...")
    log = []
    answer = await ask(PROMPT, question, Report.model_json_schema(), make_server(cases, log), TOOL_NAMES)
    report = Report(**answer)

    # never trust the agent's own word: run the tests once more ourselves
    final = run_pytest()
    print("\nFinal check:", final.strip().splitlines()[-1])
    print("Agent says:", report.summary)
    for repair in report.repairs:
        print("Repaired:", repair)
    for failure in report.remaining_failures:
        print(f"{failure.cause}: {failure.test}: {failure.reason}")

    save_evidence(
        "loop",
        {
            "prompt": PROMPT,
            "question": question,
            "steps": log,
            "report": report.model_dump(),
            "final_check": final,
        },
    )


if __name__ == "__main__":
    anyio.run(main)
