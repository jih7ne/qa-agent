"""Step 1: reads a user story and proposes test cases."""
import re

import anyio
from pydantic import BaseModel

from llm import ask
from project import API, STORY, STORY_ID, TEST_DATA, save_evidence, to_json

PROMPT = """You are a QA engineer. Design test cases for the user story you receive.

- Use equivalence partitioning and boundary values.
- Link each case to exactly one acceptance criterion, written like AC1.
- For every rule about text or format, also try invisible and unusual characters.
- Write exact values in the steps: the method, the address and the full body.
  Never write "a valid number" or "an existing item": take a real one from the test data.
- If a case changes data, make it create its own data first when the API allows it.
- expected: what the app must answer.
- expected_statuses: the status code of each request in the steps, in order.
- Do not invent requirements. If something is unclear, put it in questions."""


class TestCase(BaseModel):
    id: str
    criterion: str
    technique: str
    steps: list[str]
    expected: str
    expected_statuses: list[int]


class Suite(BaseModel):
    cases: list[TestCase]
    questions: list[str]


async def main():
    question = f"Story:\n{STORY}\n\nAPI:\n{API}\n\nTest data:\n{to_json(TEST_DATA)}"
    print(f"Designing test cases for {STORY_ID}...")
    suite = Suite(**await ask(PROMPT, question, Suite.model_json_schema()))

    for number, case in enumerate(suite.cases, 1):
        case.id = f"TC-{number:02d}"
        print(f"{case.id} [{case.criterion}] {case.technique} -> {case.expected_statuses}")
    for text in suite.questions:
        print("Question:", text)

    covered = {case.criterion for case in suite.cases}
    for criterion in sorted(set(re.findall(r"\bAC\d+", STORY)) - covered):
        print("WARNING: no test case for", criterion)

    save_evidence("designer", {"prompt": PROMPT, "question": question, "output": suite.model_dump()})


if __name__ == "__main__":
    anyio.run(main)
