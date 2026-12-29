"""The whole flow in one command
"""
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

STEPS = ["designer", "approve", "loop", "reporter", "confirm"]

first = "designer"
if "--from" in sys.argv:
    position = sys.argv.index("--from")
    first = sys.argv[position + 1] if len(sys.argv) > position + 1 else ""
    del sys.argv[position : position + 2]
    if first not in STEPS:
        raise SystemExit(f"--from must be one of: {', '.join(STEPS)}")

# Jira is used when there is a .env file. Add --local to ignore it.
use_jira = Path(".env").exists() and "--local" not in sys.argv
if "--local" in sys.argv:
    sys.argv.remove("--local")
if use_jira and first == "designer" and len(sys.argv) > 1:
    # before importing project.py, because it needs the story file to exist
    if subprocess.run([sys.executable, "jira.py", "pull", *sys.argv[1:3]]).returncode != 0:
        raise SystemExit("\nCould not read the story from Jira. To use your local file, add --local")

from project import BASE_URL, FOLDER, PROJECT, STORY_ID, latest_evidence, read  # noqa: E402

TO_CONFIRM = "Status: to confirm by a human"


def title(text: str) -> None:
    print(f"\n{'=' * 70}\n{text}\n{'=' * 70}", flush=True)


def run(step: str) -> None:
    done = subprocess.run([sys.executable, f"{step}.py", STORY_ID, PROJECT])
    if done.returncode != 0:
        raise SystemExit(f"\nStopped at {step}. Fix it, then: python qa.py {STORY_ID} --from {step}")


def yes(question: str) -> bool:
    reply = input(question + " (y/n) ").strip().lower()
    while reply not in ("y", "yes", "n", "no"):
        reply = input("Please type y or n: ").strip().lower()
    return reply in ("y", "yes")


def check_app() -> None:
    try:
        urllib.request.urlopen(BASE_URL, timeout=5)
    except urllib.error.HTTPError:
        pass  # it answered, so it is running
    except OSError:
        raise SystemExit(f"The app is not running at {BASE_URL}. Start it, then run this again.")


def design() -> None:
    title(f"1/5  Claude designs the test cases for {STORY_ID}")
    run("designer")
    story = FOLDER / "stories" / f"{STORY_ID}.md"
    while yes("\nDo you want to change the story and design again?"):
        input(f"Edit {story}, save it, then press Enter. ")
        run("designer")


def approve() -> None:
    title("2/5  You approve the test cases")
    run("approve")


def loop() -> None:
    title("3/5  The agent writes, runs and repairs the tests")
    check_app()
    run("loop")


def report() -> None:
    title("4/5  Claude writes the bug reports")
    run("reporter")


def confirm() -> None:
    title("5/5  You confirm the bug reports")
    waiting = [f for f in sorted((FOLDER / "bug_reports").glob(f"BUG-{STORY_ID}-*.md")) if TO_CONFIRM in read(f)]
    if not waiting:
        print("No report is waiting for you.")
    for file in waiting:
        text = read(file)
        print(text)
        if yes(f"Is {file.name} a real bug, with steps you could follow?"):
            status = "Status: confirmed"
        else:
            status = "Status: rejected, " + (input("Why? ").strip() or "no reason given")
        file.write_text(text.replace(TO_CONFIRM, status), encoding="utf-8")
        print(status, "\n")


def main():
    if STEPS.index(first) <= STEPS.index("loop"):
        check_app()
    actions = {"designer": design, "approve": approve, "loop": loop, "reporter": report, "confirm": confirm}
    for step in STEPS[STEPS.index(first) :]:
        actions[step]()

    if use_jira:
        title("Creating the confirmed bugs in Jira")
        subprocess.run([sys.executable, "jira.py", "bugs", STORY_ID, PROJECT])

    title("Updating the traceability matrix")
    subprocess.run([sys.executable, "matrix.py", PROJECT])

    _, last_run = latest_evidence("loop")
    title(f"{STORY_ID} is done")
    print("Tests:", last_run["final_check"].strip().splitlines()[-1])
    print("Bug reports:", FOLDER / "bug_reports")


if __name__ == "__main__":
    main()
