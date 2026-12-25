import json
from datetime import datetime
from pathlib import Path

import anyio
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query
from pydantic import BaseModel

STORY = """US-01: As a customer, I want to track my parcel.
AC1: A valid number that exists returns 200 and the parcel status.
AC2: An invalid number returns error 400.
AC3: A valid number that does not exist returns error 404.

Rules:
- A valid number has exactly 10 digits (0 to 9 only), and they are not all the same.
- Example: 1111111111 is invalid. 1234567890 is valid.
- Leading zeros are allowed and must be kept.
- Letters, spaces and dashes are refused with 400, never removed.
- Statuses: registered, in_transit, delivered, cancelled.
- A cancelled parcel is still found and returns "cancelled".

API: GET /parcels/{number}
Success body: {"number": "1234567890", "status": "registered"}
Errors: only the status code is checked, not the message.
Test data: the app starts with fixed parcels, including one in each status.
Out of scope: login, user interface, empty number."""

PROMPT = """You are a QA engineer. Design test cases for the story you receive.
Use equivalence partitioning and boundary values.
Link each case to exactly one acceptance criterion.
Do not invent requirements. If something is unclear, put it in questions."""


class TestCase(BaseModel):
    id: str
    criterion: str
    technique: str
    steps: list[str]
    expected: str


class Suite(BaseModel):
    cases: list[TestCase]
    questions: list[str]


async def main():
    options = ClaudeAgentOptions(
        tools=[],  # no file or shell access
        system_prompt=PROMPT,
        output_format={"type": "json_schema", "schema": Suite.model_json_schema()},
    )
    result = None
    async for message in query(prompt=STORY, options=options):
        if isinstance(message, ResultMessage):
            result = message

    if result is None or not result.structured_output:
        raise SystemExit(f"No test cases returned: {result}")

    suite = Suite(**result.structured_output)
    for case in suite.cases:
        print(f"{case.id} [{case.criterion}] {case.technique}: {case.expected}")
    for question in suite.questions:
        print("Question:", question)

    folder = Path("evidence")
    folder.mkdir(exist_ok=True)
    file = folder / f"designer-{datetime.now():%Y%m%d-%H%M%S}.json"
    record = {"prompt": PROMPT, "story": STORY, "output": suite.model_dump()}
    file.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print("Saved to", file)


if __name__ == "__main__":
    anyio.run(main)