"""Free, offline helpers: spot drift in a series of readings, and measure flow from Git history."""
import json
import math
from pathlib import Path
import re
from statistics import fmean, median, stdev

from .branches import git
from .engine import ROOT, STAGES, require

RECENT = 8  # The longest rule looks at eight readings, so they stay out of the baseline.
BASELINE = 20


def drift(values):
    """Compare recent readings with their own baseline, using the Western Electric rules."""
    require(isinstance(values, list) and all(type(v) in (int, float) and math.isfinite(v) for v in values),
            "Supply numbers only, oldest first")
    require(len(values) >= BASELINE + RECENT, f"Supply at least {BASELINE + RECENT} readings, oldest first")
    baseline, recent = values[:-RECENT], values[-RECENT:]
    mean, spread = fmean(baseline), stdev(baseline)
    if spread == 0:
        # No variation to measure against, so any movement is worth a look and nothing more.
        scores = [0.0 if v == mean else math.copysign(2.5, v - mean) for v in recent]
    else:
        scores = [(v - mean) / spread for v in recent]
    rules = []
    for side, name in ((1, "above"), (-1, "below")):
        z = [s * side for s in scores]
        if z[-1] > 3:
            rules.append(f"latest is more than 3 sigma {name}")
        if z[-1] > 2:
            rules.append(f"latest is more than 2 sigma {name}")
        if sum(s > 2 for s in z[-3:]) >= 2:
            rules.append(f"2 of the last 3 are more than 2 sigma {name}")
        if sum(s > 1 for s in z[-5:]) >= 4:
            rules.append(f"4 of the last 5 are more than 1 sigma {name}")
        if all(s > 0 for s in z):
            rules.append(f"the last {RECENT} are all {name} the mean")
    tier = ("propose" if any("3 sigma" in r for r in rules) else "diagnose" if rules
            else "log" if abs(scores[-1]) > 1 else "normal")
    return dict(tier=tier, rules=rules, latest=recent[-1], mean=mean, sigma=spread, readings=len(values))


def readings(file):
    text = file.read_text(encoding="utf-8").strip()
    if text.startswith("["):
        return json.loads(text)
    return [float(item) for item in re.split(r"[\s,]+", text) if item]


def metrics(repo):
    """Time between approvals, and work that had to be repeated, for every change in local history."""
    log = git(repo, "log", "HEAD", "--branches", "--reverse", "--date-order", "--no-renames", "--name-only",
              "--format=@%H %ct", "--", "artifacts")
    seen, commit, when = {}, "", 0
    for line in log.splitlines():
        if line.startswith("@"):
            commit, when = line[1:].split()
            continue
        match = re.fullmatch(r"artifacts/([A-Z][A-Z0-9]*-[0-9]+)/(.+)", line)
        if not match:
            continue
        key, name = match.groups()
        row = seen.setdefault(key, dict(opened=int(when), gates={}, approvals={}, builds=[], answers=set()))
        gate = re.fullmatch(r"decisions/([a-z]+)-([a-z-]+)-[a-f0-9]+\.json", name)
        if gate:
            row["gates"].setdefault(gate[1], int(when))
            row["approvals"].setdefault(gate.groups(), set()).add(name)
        elif name.startswith("answers/"):
            row["answers"].add(name)
        elif name == "build.json":
            raw = git(repo, "show", f"{commit}:{line}", ok=(0, 128))
            found = re.search(r'"revision":\s*"([a-f0-9]{40,64})"', raw)
            if found and found[1] not in row["builds"]:
                row["builds"].append(found[1])
    rows = []
    for key, row in sorted(seen.items()):
        hours, last = {}, row["opened"]
        for stage in STAGES:
            if stage in row["gates"]:
                hours[stage] = round(max(0, row["gates"][stage] - last) / 3600, 1)
                last = row["gates"][stage]
        rows.append(dict(id=key, hours_to_gate=hours, rebuilds=max(0, len(row["builds"]) - 1),
                         repeat_approvals=sum(len(v) - 1 for v in row["approvals"].values()),
                         questions_answered=len(row["answers"])))
    middle = {s: median(v) for s in STAGES if (v := [r["hours_to_gate"][s] for r in rows if s in r["hours_to_gate"]])}
    return dict(changes=len(rows), median_hours_to_gate=middle, rebuilds=sum(r["rebuilds"] for r in rows), items=rows)


def add_parser(actions):
    watch = actions.add_parser("drift", help="Find spikes and slow drift in a file of readings")
    watch.add_argument("file", type=Path, help="JSON array or plain numbers, oldest first")
    flow = actions.add_parser("metrics", help="Show time to each approval and rework, from Git history")
    flow.add_argument("--markdown", action="store_true")


def run(args):
    data = drift(readings(args.file)) if args.cmd == "drift" else metrics(ROOT)
    if args.cmd == "drift" or not args.markdown:
        print(json.dumps(data, indent=2))
        return 0
    stages = list(data["median_hours_to_gate"])
    print("# Flow\n\nHours from the previous approval to each approval.\n")
    print("| Change | " + "".join(f"{s} | " for s in stages) + "Rebuilds | Repeat approvals | Questions |")
    print("| --- |" + " --- |" * (len(stages) + 3))
    for row in data["items"]:
        print(f"| {row['id']} | " + "".join(f"{row['hours_to_gate'].get(s, '-')} | " for s in stages)
              + f"{row['rebuilds']} | {row['repeat_approvals']} | {row['questions_answered']} |")
    if stages:
        print("| Median | " + "".join(f"{data['median_hours_to_gate'][s]} | " for s in stages) + "- | - | - |")
    return 0
