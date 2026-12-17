"""Score human-observed agent trials against a stable scenario set."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def score(tasks, records):
    if not isinstance(records, list) or len(records) != len(tasks):
        raise ValueError("Provide one observation per scenario in order")
    failures = []
    for i, (task, result) in enumerate(zip(tasks, records), 1):
        if not isinstance(result, dict) or result.get("task") != task["task"]:
            raise ValueError(f"Task mismatch at {i}")
        checks = result.get("checks")
        if (not isinstance(checks, list) or len(checks) != len(task["pass"])
                or not all(isinstance(x, bool) for x in checks)
                or not isinstance(result.get("trace"), str) or not result["trace"].strip()):
            raise ValueError(f"Missing observations or trace at {i}")
        if not all(checks):
            failures.append(i)
    return {"total": len(tasks), "passed": len(tasks) - len(failures), "failed": failures}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    tasks = json.loads((ROOT / "evaluations/scenarios.json").read_text(encoding="utf-8"))
    result = score(tasks, json.loads(args.observations.read_text(encoding="utf-8")))
    print(json.dumps(result))
    raise SystemExit(int(bool(result["failed"])))
