import json
from pathlib import Path

STORY_ID = "US-01"
SOURCE = "evidence/designer-20261225-144756.json"

# case ID -> why you reject it
REJECTED = {
    "TC-11": "Same partition as TC-09",
    "TC-18": "Same partition as TC-12",
}

# cases the agent missed
ADDED = []

# parcels the app starts with
TEST_DATA = {
    "existing": {
        "1234567890": "registered",
        "1234567891": "in_transit",
        "1234567892": "delivered",
        "1234567893": "cancelled",
        "0012345678": "registered",
    },
    "not_existing": ["9876543210", "1111111112", "0000000001"],
}

cases = json.loads(Path(SOURCE).read_text(encoding="utf-8"))["output"]["cases"]
unknown = set(REJECTED) - {case["id"] for case in cases}
if unknown:
    raise SystemExit(f"These IDs are not in {SOURCE}: {sorted(unknown)}")

approved = [case for case in cases if case["id"] not in REJECTED] + ADDED
record = {
    "story": STORY_ID,
    "source": SOURCE,
    "test_data": TEST_DATA,
    "rejected": REJECTED,
    "cases": approved,
}

folder = Path("approved")
folder.mkdir(exist_ok=True)
file = folder / f"{STORY_ID}.json"
file.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"{len(approved)} approved, {len(REJECTED)} rejected, {len(ADDED)} added. Saved to {file}")