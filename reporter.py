"""Step 4: turns the app bugs of the last agent run into bug reports."""
import re
from typing import Literal

import anyio
from pydantic import BaseModel

from llm import ask
from project import API, FOLDER, STORY_ID, latest_evidence, load_approved_cases, save, to_json

PROMPT = """You are a QA engineer writing bug reports for a developer.
Use only the facts you receive: the approved cases, the API description and the test output.
Write one report per bug. If several failures clearly show the same bug, put them in one report.
- case_ids: every case this bug makes fail, the clearest one first, written like TC-01.
- title: the visible problem in one short sentence, not its cause.
- actual: exactly what the app answered.
- impact: what this means for a customer, without exaggerating.
- severity: high if a main function is unusable, medium if some valid cases fail, low otherwise.
- possible_cause: a hypothesis, because you have not seen the app's code.
Never invent facts, numbers or steps."""


class BugReport(BaseModel):
    case_ids: list[str]
    title: str
    actual: str
    impact: str
    severity: Literal["low", "medium", "high"]
    possible_cause: str


class BugReports(BaseModel):
    reports: list[BugReport]


def to_markdown(bug_id: str, case: dict, bug: BugReport, source: str) -> str:
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(case["steps"], 1))
    return f"""# {bug_id}: {bug.title}

- Story: {STORY_ID}, {case["criterion"]}
- Failing test cases: {", ".join(bug.case_ids)}
- Severity (proposed): {bug.severity}
- Evidence: {source}
- Status: to confirm by a human

## Steps to reproduce

{steps}

## Expected result

{case["expected"]}

## Actual result

{bug.actual}

## Impact

{bug.impact}

## Possible cause (not confirmed)

{bug.possible_cause}
"""


async def main():
    source, run = latest_evidence("loop")
    print("Reading", source.name)
    failures = [f for f in run["report"]["remaining_failures"] if f["cause"] == "app_bug"]
    if not failures:
        print("No app bug in this run, so nothing to report.")
        return

    failing_ids = {f"TC-{number}" for f in failures for number in re.findall(r"tc[_-](\d+)", f["test"], re.I)}
    cases = {case["id"]: case for case in load_approved_cases() if case["id"] in failing_ids}
    facts = {"cases": list(cases.values()), "failures": failures, "test_output": run["final_check"]}
    question = f"API:\n{API}\n\n{to_json(facts)}"
    answer = BugReports(**await ask(PROMPT, question, BugReports.model_json_schema()))

    for bug in answer.reports:
        bug.case_ids = [case_id for case_id in bug.case_ids if case_id in cases]
        if not bug.case_ids:
            print("Skipped, no failing case for:", bug.title)
            continue
        bug_id = f"BUG-{STORY_ID}-{bug.case_ids[0]}"
        print(f"[{bug.severity}] {bug.title}")
        save(FOLDER / "bug_reports" / f"{bug_id}.md", to_markdown(bug_id, cases[bug.case_ids[0]], bug, source.name))

    reported = {case_id for bug in answer.reports for case_id in bug.case_ids}
    for case_id in sorted(set(cases) - reported):
        print("WARNING: no report covers", case_id)


if __name__ == "__main__":
    anyio.run(main)
