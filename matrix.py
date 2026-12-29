"""Builds the traceability matrix: rule -> test cases -> result -> bugs. No AI here.

python matrix.py [project]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

PROJECT = sys.argv[1] if len(sys.argv) > 1 else "parcel"
FOLDER = Path("projects") / PROJECT


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def app_is_running(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=5)
    except urllib.error.HTTPError:
        pass  # it answered, so it is running
    except OSError:
        return False
    return True


def run_tests(url: str) -> dict:
    """Run every test and return {("US-01", "TC-05"): True if it passed}."""
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.xml"
        command = [sys.executable, "-m", "pytest", str(FOLDER / "tests"), "-q", "-p", "no:cacheprovider"]
        env = {**os.environ, "BASE_URL": url, "PYTHONUTF8": "1"}
        subprocess.run([*command, f"--junitxml={report}"], env=env, stdout=subprocess.DEVNULL)
        if not report.exists():
            return {}
        results = {}
        for test in ET.parse(report).iter("testcase"):
            story = re.search(r"test_([a-z]+)_(\d+)$", test.get("classname", ""))
            case = re.match(r"test_tc_(\d+)", test.get("name", ""))
            if story and case:
                passed = test.find("failure") is None and test.find("error") is None
                results[f"{story[1].upper()}-{story[2]}", f"TC-{case[1]}"] = passed
        return results


def read_bugs() -> list[dict]:
    """Read the story, rule, title and status of each bug report."""
    bugs = []
    for file in sorted((FOLDER / "bug_reports").glob("BUG-*.md")):
        text = read(file)
        link = re.search(r"Story: (\S+), (AC\d+)", text)
        status = re.search(r"Status: (.+)", text)
        title = re.search(r"^# \S+: (.+)", text, re.MULTILINE)
        ticket = re.search(r"^[-*] Jira: (\S+)", text, re.MULTILINE)
        if link and status and title:
            state = status[1].strip() + (f", {ticket[1]}" if ticket else "")
            bugs.append({"story": link[1], "rule": link[2], "title": title[1], "status": state, "file": file.name})
    return bugs


def result_text(story: str, case_ids: list[str], results: dict) -> str:
    known = [results[story, case_id] for case_id in case_ids if (story, case_id) in results]
    if not known:
        return "not run"
    failed = [case_id for case_id in case_ids if results.get((story, case_id)) is False]
    text = f"{len(known) - len(failed)} passed"
    if failed:
        text += f", **{len(failed)} failed** ({', '.join(failed)})"
    if len(known) < len(case_ids):
        text += f", {len(case_ids) - len(known)} not run"
    return text


def main():
    stories = sorted((FOLDER / "stories").glob("*.md"))
    if not stories:
        raise SystemExit(f"No story found in {FOLDER / 'stories'}")
    url = json.loads(read(FOLDER / "project.json"))["base_url"]
    if app_is_running(url):
        print("Running the tests...")
        results = run_tests(url)
    else:
        print(f"The app is not running at {url}, so the results will say 'not run'.")
        results = {}
    bugs = read_bugs()

    body, uncovered, rules, tests = [], [], 0, 0
    for file in stories:
        story, text = file.stem, read(file)
        title = re.search(r"^# (.+)", text, re.MULTILINE)
        approved = FOLDER / "approved" / f"{story}.json"
        cases = json.loads(read(approved))["cases"] if approved.exists() else []
        tests += len(cases)
        body += [f"## {title[1] if title else story}", "", "| Rule | Test cases | Result | Bugs |", "|---|---|---|---|"]
        for rule, description in re.findall(r"^\s*[-*] (AC\d+): (.+)", text, re.MULTILINE):
            rules += 1
            case_ids = [case["id"] for case in cases if case["criterion"] == rule]
            if not case_ids:
                uncovered.append(f"{story} {rule}")
            found = [
                f"[{bug['title']}](bug_reports/{bug['file']}) ({bug['status']})"
                for bug in bugs
                if bug["story"] == story and bug["rule"] == rule and not bug["status"].startswith("rejected")
            ]
            cells = [
                f"**{rule}**: {description}",
                f"{len(case_ids)}: {', '.join(case_ids)}" if case_ids else "**NO TEST**",
                result_text(story, case_ids, results) if case_ids else "-",
                "<br>".join(found) or "-",
            ]
            body.append("| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |")
        body.append("")

    passed = sum(results.values())
    summary = f"{rules - len(uncovered)} of {rules} rules have tests. {tests} approved test cases. "
    summary += f"{passed} passed, {len(results) - passed} failed." if results else "Tests not run."
    header = ["# Traceability matrix", "", f"Generated by `matrix.py` on {datetime.now():%Y-%m-%d %H:%M}.", "", summary, ""]
    if uncovered:
        header += [f"**Rules without a test:** {', '.join(uncovered)}", ""]
    output = FOLDER / "traceability.md"
    output.write_text("\n".join(header + body).rstrip() + "\n", encoding="utf-8")

    print(summary)
    for name in uncovered:
        print("WARNING: no test for", name)
    print("Saved to", output)


if __name__ == "__main__":
    main()
