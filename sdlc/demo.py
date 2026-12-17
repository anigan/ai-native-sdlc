"""Fictional test data kept outside real changes."""
import json

from .engine import CLARIFY, evaluate, init, record_decision

KEY = "DEMO-1"
REV = "abcdef1234" * 4
CONTENT = {
    "intent.md": [
        "Support users cannot filter a tenant's event list by outcome.",
        "Find failed deliveries in one request instead of scanning ten pages.",
        "Only add filtering. Keep sort order, pagination and existing access rules.",
        "Use the authenticated tenant. Never return payload bodies.",
        "No unresolved decisions for this fixture."],
    "spec.md": [
        "- AC-1: failed returns only failures for this tenant.\n- AC-2: Invalid outcomes return 400.",
        "GET /events?outcome=failed accepts failed and sent. Omission preserves current behaviour.",
        "Browser to API to event store. Resolve tenant before applying the filter.",
        "Server filtering keeps page counts consistent. Client filtering loses matches.",
        "Security owner verifies isolation before implementation."],
    "threat-model.md": [
        "Event metadata crosses the API boundary.",
        "A caller may request another tenant. Ignore client tenant fields and use server identity.",
        "Fixture T1 checks that a second tenant's events stay hidden.",
        "Timing differences remain. Service owner monitors query latency."],
    "plan.md": [
        "Modify events/query.py and tests/test_query.py.",
        "Add isolation and invalid-value cases, then filter before paging.",
        "AC-1 uses T1 and AC-2 uses T2. Run python3 -m unittest tests.test_query.",
        "Revert the optional parameter handler if error rate climbs."],
    "build.md": ["Added an allowlisted outcome filter in events/query.py.", "No deviation.",
                 "See build.json for the synthetic revision. Build with the fixture runtime."],
    "tests.md": ["AC-1 maps to T1. AC-2 maps to T2.", "T1 seeds two tenants. T2 supplies a bad outcome.",
                 "Simulated unittest run 41 passed both tests.", "Load tests excluded from fixture."],
    "review.md": ["Diff limited to query and tests.", "T1 confirms tenant scope.",
                  "No blocking items in this simulation.", "Independent fixture reviewer Dana."],
    "release.md": ["Fixture build to staging.", "Canary at 5%. Pause if errors reach 1%.",
                   "Rae rehearsed revert in run 42.", "SRE watches the first 30 minutes."],
    "observation.md": ["Simulated staging run 43.", "Error rate 0.2% against a 0.3% baseline.",
                       "Continue observation. No follow-up needed."]
}


def fixture(root, routine=False):
    path = init(root, KEY, "author", "Filter delivery events", ["routine" if routine else "identity"],
                "fixture/issue/1")
    for name, paragraphs in CONTENT.items():
        file = path / name
        text = file.read_text(encoding="utf-8")
        for content in paragraphs:
            text = text.replace("[TODO]", content, 1)
        file.write_text(text, encoding="utf-8")
    for name, data in {
        "build": dict(implementer="dev"),
        "test": dict(passed=True, run="fixture/41", acceptance={"AC-1": "test_scope", "AC-2": "test_bad"}),
        "review": dict(reviewer="dana", open_blockers=0),
        "release": dict(environment="staging", rollback_test="fixture/42"),
        "observe": dict(deployment="fixture/43", metric="error-rate", value=0.002)
    }.items():
        (path / (name + ".json")).write_text(json.dumps(dict(data, revision=REV)), encoding="utf-8")
    (path / "clarifications.json").write_text(json.dumps(dict(declared=list(CLARIFY), items=[])), encoding="utf-8")
    return path


def advance(root, stop=None):
    for _ in range(20):
        row = evaluate(root, KEY)
        yield row
        if row["stage"] == stop or row["status"] != "awaiting":
            return
        role = row["missing"][0]
        record_decision(root, KEY, row["stage"], role, "demo-" + role, "fixture/review/" + role,
                        row["digest"])
    raise RuntimeError("Demo did not converge")


def walk(root):
    fixture(root)
    yield "Simulation only | Tenant-scoped event filtering"
    for row in advance(root):
        yield f"{row['stage']:10} {row['status']:10} {', '.join(row['missing']) or row['reason']}"
    if row["status"] != "complete":
        raise ValueError("Demo failed")
    yield "Verified " + " -> ".join(row["completed"])
    file = root / KEY / "spec.md"
    file.write_text(file.read_text(encoding="utf-8") + "\nScope changed.\n", encoding="utf-8")
    after = evaluate(root, KEY)
    if after["stage"] != "design" or after["status"] != "awaiting":
        raise ValueError("Stale approval accepted")
    yield "Edited specification | returned to design for fresh review"
