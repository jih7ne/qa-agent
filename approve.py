from project import APPROVED_FILE, STORY_ID, latest_evidence, save, to_json


def main():
    source, run = latest_evidence("designer")
    cases = run["output"]["cases"]
    print(f"{len(cases)} cases for {STORY_ID}, from {source.name}")
    print("Type y to keep a case, or n to reject it.\n")

    kept, rejected, added = [], {}, []
    for case in cases:
        print(f"{case['id']} [{case['criterion']}] {case['technique']}")
        for number, step in enumerate(case["steps"], 1):
            print(f"   {number}. {step}")
        print(f"   Expected: {case['expected']}")
        print(f"   Status codes: {case['expected_statuses']}")
        reply = input("   Keep? (y/n) ").strip().lower()
        while reply not in ("y", "yes", "n", "no"):
            reply = input("   Please type y or n: ").strip().lower()
        if reply in ("y", "yes"):
            kept.append(case)
        else:
            rejected[case["id"]] = input("   Why? ").strip() or "No reason given"
        print()

    while True:
        criterion = input("Add a missing case? Type its criterion (AC1...), or Enter to finish: ").strip()
        if not criterion:
            break
        steps = input("   Steps, separated by ; : ")
        expected = input("   Expected result: ").strip()
        codes = input("   Status codes in order, such as 201 200: ").split()
        if not steps.strip() or not codes or not all(code.isdigit() for code in codes):
            print("   Not added: steps and status codes are needed.")
            continue
        case = {
            "id": f"TC-{len(cases) + len(added) + 1:02d}",
            "criterion": criterion.upper(),
            "technique": "Added by a human",
            "steps": [step.strip() for step in steps.split(";") if step.strip()],
            "expected": expected,
            "expected_statuses": [int(code) for code in codes],
        }
        added.append(case)

    record = {
        "story": STORY_ID,
        "source": source.name,
        "rejected": rejected,
        "added": [case["id"] for case in added],
        "cases": kept + added,
    }
    print(f"\n{len(kept)} approved, {len(rejected)} rejected, {len(added)} added")
    save(APPROVED_FILE, to_json(record))


if __name__ == "__main__":
    main()