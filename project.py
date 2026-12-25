"""Finds the files of the project and story you are working on.

Every script is started the same way: python designer.py US-02 [project]
"""
import json
import sys
from datetime import datetime
from pathlib import Path

if len(sys.argv) < 2:
    raise SystemExit(f"Which story? Example: python {Path(sys.argv[0]).name} US-02")

STORY_ID = sys.argv[1].upper()
PROJECT = sys.argv[2] if len(sys.argv) > 2 else "parcel"
FOLDER = Path("projects") / PROJECT


def read(path: Path) -> str:
    if not path.exists():
        raise SystemExit(f"Missing file: {path}")
    return path.read_text(encoding="utf-8-sig")


STORY = read(FOLDER / "stories" / f"{STORY_ID}.md")
API = read(FOLDER / "api.md")
SETTINGS = json.loads(read(FOLDER / "project.json"))
BASE_URL = SETTINGS["base_url"]
TEST_DATA = SETTINGS["test_data"]

TEST_FILE = FOLDER / "tests" / f"test_{STORY_ID.lower().replace('-', '_')}.py"
APPROVED_FILE = FOLDER / "approved" / f"{STORY_ID}.json"


def to_json(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def save(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("Saved to", path)


def save_evidence(step: str, record: dict) -> None:
    now = f"{datetime.now():%Y%m%d-%H%M%S}"
    save(FOLDER / "evidence" / f"{STORY_ID}-{step}-{now}.json", to_json(record))


def latest_evidence(step: str) -> tuple[Path, dict]:
    files = sorted((FOLDER / "evidence").glob(f"{STORY_ID}-{step}-*.json"))
    if not files:
        raise SystemExit(f"Nothing found for {STORY_ID}. Run {step}.py first.")
    return files[-1], json.loads(read(files[-1]))


def load_approved_cases() -> list[dict]:
    if not APPROVED_FILE.exists():
        raise SystemExit(f"No approved cases for {STORY_ID}. Run approve.py first.")
    return json.loads(read(APPROVED_FILE))["cases"]
