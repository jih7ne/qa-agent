import json
import re
from pathlib import Path
from typing import Literal

import anyio
from pydantic import BaseModel

from llm import ask
from writer import API, STORY_ID

PROMPT = """You are a QA engineer writing a bug report for a developer.
Use only the facts you receive: the approved case, the API description and the test output.
- title: the visible problem in one short sentence, not its cause.
- actual: exactly what the app answered.
- impact: what this means for a customer, without exaggerating.
- severity: high if a main function is unusable, medium if some valid cases fail, low otherwise.
- possible_cause: a hypothesis, because you have not seen the app's code.
Never invent facts, numbers or steps."""


class BugReport(BaseModel):
    title: str
    actual: str
    impact: str
    severity: Literal["low", "medium", "high"]
    possible_cause: str


def to_markdown(bug_id: str, case: dict, bug: BugReport, source: Path) -> str:
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(case["steps"], 1))
    return f"""# {bug_id}: {bug.title}

- Story: {STORY_ID}, {case["criterion"]}
- Test case: {case["id"]}
- Severity (proposed): {bug.severity}
- Evidence: {source.name}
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
    runs = sorted(Path("evidence").glob("loop-*.json"))
    if not runs:
        raise SystemExit("No agent run found. Run loop.py first.")
    source = runs[-1]
    run = json.loads(source.read_text(encoding="utf-8"))
    print("Reading", source)

    failures = [f for f in run["report"]["remaining_failures"] if f["cause"] == "app_bug"]
    if not failures:
        print("No app bug in this run, so nothing to report.")
        return

    approved = json.loads(Path(f"approved/{STORY_ID}.json").read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in approved["cases"]}
    folder = Path("bug_reports")
    folder.mkdir(exist_ok=True)

    for failure in failures:
        match = re.search(r"tc[_-](\d+)", failure["test"], re.IGNORECASE)
        case = cases.get(f"TC-{match.group(1)}") if match else None
        if case is None:
            print("Skipped, no approved case for:", failure["test"])
            continue
        facts = {"case": case, "failure": failure, "test_output": run["final_check"]}
        question = f"API:\n{API}\n\n" + json.dumps(facts, indent=2, ensure_ascii=False)
        bug = BugReport(**await ask(PROMPT, question, BugReport.model_json_schema()))

        bug_id = f"BUG-{STORY_ID}-{case['id']}"
        file = folder / f"{bug_id}.md"
        file.write_text(to_markdown(bug_id, case, bug, source), encoding="utf-8")
        print(f"[{bug.severity}] {bug.title}")
        print("Saved to", file)


if __name__ == "__main__":
    anyio.run(main)