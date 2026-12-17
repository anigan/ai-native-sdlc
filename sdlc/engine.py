"""Evaluate a change as a sequence of content-bound evidence records."""
import hashlib
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate key: {key}")
        result[key] = value
    return result


def load(path):
    if path.is_symlink():
        raise ValueError(f"Refusing symlink: {path}")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


FLOW = load(ROOT / "policies/workflow.json")
POLICY = load(ROOT / "policies/gates.json")
STAGES = list(FLOW)
# Questions and assumptions are settled here, so nothing is built on a guess.
CLARIFY = ("intent", "design", "plan")
LOOSE = re.compile(r"\b(?:we|I) (?:assume|presume)\b|\bassum(?:e|ed|ing|es) that\b|\bassumptions?:|\bpresumably\b"
                   r"|\bto be (?:confirmed|decided|determined|clarified)\b|\bTBC\b|\bopen questions?:", re.I)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def meaningful(value):
    """Reject placeholders without rejecting prose such as 'Unknown outcomes return 400'."""
    if not isinstance(value, str) or len(value.strip()) < 3:
        return False
    if re.search(r"\b(?:TODO|UNKNOWN|(?i:TBD|FIXME))\b|(?i:\[todo\])|\{\{", value):
        return False
    return not re.search(r"(?im)^[\W_]*(?:todo|unknown)[\W_]*$", value)


def path_for(root, key):
    require(isinstance(key, str) and re.fullmatch(r"[A-Z][A-Z0-9]{0,15}-[1-9][0-9]{0,9}", key),
            "Use an uppercase change ID such as PAY-42")
    path = root / key
    require(not root.is_symlink() and not path.is_symlink(), "Refusing linked artifact directory")
    return path


def save_new(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


def init(root, key, author, title, risks, source, fix=False):
    path = path_for(root, key)
    meta = dict(id=key, author=author, title=title, risks=risks, source=source)
    validate_meta(meta, key)
    path.mkdir(parents=True, exist_ok=False)
    save_new(path / "change.json", meta)
    for item in [v["file"] for v in FLOW.values()] + ["threat-model.md"]:
        template = (ROOT / "templates" / item).read_text(encoding="utf-8")
        (path / item).write_text(template.replace("{{id}}", key), encoding="utf-8", newline="\n")
    for name, record in {
        "build": {"revision": "", "implementer": ""},
        "test": {"revision": "", "passed": False, "run": "", "acceptance": {}},
        "review": {"revision": "", "reviewer": "", "open_blockers": None},
        "release": {"revision": "", "environment": "", "rollback_test": ""},
        "observe": {"revision": "", "deployment": "", "metric": "error-rate",
                    "value": None, "follow_up": ""}
    }.items():
        save_new(path / (name + ".json"), record)
    save_new(path / "clarifications.json", dict(declared=[], items=[]))
    if fix:
        save_new(path / "regression.json", dict(tests={}, failure="", unlocked=[]))
    return path


def actor(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._@+-]{0,127}", value),
            "Supply a single stable human or service identity")
    return value.casefold()


def validate_meta(meta, key):
    require(isinstance(meta, dict) and meta.get("id") == key, "Wrong change ID")
    actor(meta.get("author"))
    require(meaningful(meta.get("title")) and meaningful(meta.get("source")), "Missing title or source")
    risks = meta.get("risks")
    require(isinstance(risks, list) and risks and
            (risks == ["routine"] or all(r in POLICY["sensitive"] for r in risks)),
            "Declare routine alone or one or more recognized risks")


def signal(metric, value):
    require(metric in POLICY["signals"], "Unknown signal")
    require(type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value),
            "Signal must be a fraction between 0 and 1")
    limits = POLICY["signals"][metric]
    require(0 <= limits["warn"] < limits["incident"] <= 1, "Invalid signal thresholds")
    return "incident" if value >= limits["incident"] else "warn" if value >= limits["warn"] else "normal"


def document(path, name):
    file = path / name
    require(not file.is_symlink(), f"Linked document: {name}")
    body = file.read_text(encoding="utf-8")
    template = (ROOT / "templates" / name).read_text(encoding="utf-8")
    parts = re.split(r"(?m)^## ", body)
    expected = re.findall(r"(?m)^## (.+)$", template)
    require([p.partition("\n")[0].strip() for p in parts[1:]] == expected,
            f"Restore template sections in {name}")
    for section in parts[1:]:
        title, _, content = section.partition("\n")
        require(meaningful(content), f"Complete {name} / {title}")
    return body


def criteria(spec):
    ids = re.findall(r"(?m)^- (AC-[1-9]\d*)[ \t]*:[ \t]*([^\n]+)$", spec)
    listed = re.findall(r"(?mi)^[ \t]*[-*+][ \t]+\W{0,3}AC-?\d+\W{0,3}:", spec)
    require(len(listed) == len(ids), "Write every criterion as a flush-left '- AC-1: behaviour' line")
    require(ids and all(meaningful(text) for _, text in ids) and
            len(ids) == len(set(k for k, _ in ids)), "Define unique '- AC-1: behaviour' lines in spec.md")
    return {k for k, _ in ids}


def validate_scope(scope, key):
    """Files or directories a change may edit, and changes that must land first."""
    require(isinstance(scope, dict) and set(scope) == {"paths", "depends_on"},
            "scope.json needs exactly paths and depends_on")
    paths, depends = scope["paths"], scope["depends_on"]
    require(isinstance(paths, list) and paths, "List the planned files or directories in scope.json paths")
    for item in paths:
        require(isinstance(item, str) and re.fullmatch(r"[^\\*?\x00-\x1f]+", item)
                and not any(part in ("", ".", "..") for part in item.removesuffix("/").split("/")),
                "Use repository-relative files, or directories ending in /, in scope.json")
        require(item.split("/")[0].casefold() not in ("artifacts", ".git"), "Scope covers product files only")
    require(isinstance(depends, list) and all(isinstance(d, str) for d in depends) and key not in depends,
            "depends_on lists other change IDs")
    for item in depends:
        path_for(Path("."), item)
    return scope


def check_evidence(stage, record, evidence, docs, meta):
    require(isinstance(record, dict), f"Expected object for {stage}")
    rev = record.get("revision")
    require(isinstance(rev, str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", rev)
            and len(set(rev)) > 1, "Use the full Git revision of the implementation")
    if stage == "build":
        actor(record.get("implementer"))
        return
    require(rev == evidence["build"]["revision"], f"Stale {stage} revision")
    if stage == "test":
        require(record.get("passed") is True and meaningful(record.get("run")), "Need a passing test run")
        mapping = record.get("acceptance")
        require(isinstance(mapping, dict) and set(mapping) == criteria(docs["spec.md"])
                and all(meaningful(v) for v in mapping.values()), "Map every acceptance ID to test evidence")
    elif stage == "review":
        require(actor(record.get("reviewer")) not in
                {actor(meta["author"]), actor(evidence["build"]["implementer"])}, "Independent review required")
        require(type(record.get("open_blockers")) is int and record["open_blockers"] == 0,
                "Resolve all blocking findings")
    elif stage == "release":
        require(meaningful(record.get("environment")) and meaningful(record.get("rollback_test")),
                "Missing target or rollback rehearsal")
    elif stage == "observe":
        require(meaningful(record.get("deployment")), "Supply the actual deployment reference")
        level = signal(record.get("metric"), record.get("value"))
        if level != "normal":
            require(meaningful(record.get("follow_up")), "Link follow-up for an abnormal reading")
        if level == "incident":
            follow = record["follow_up"]
            require(follow != meta["id"], "Create a new corrective intent")
            return follow


def clarifications(path):
    """Read what agents raised. Every item is a question or an assumption for a person to settle."""
    file = path / "clarifications.json"
    require(file.is_file(), "Missing clarifications.json. Every question and assumption must be recorded")
    data = load(file)
    require(isinstance(data, dict) and set(data) == {"declared", "items"} and isinstance(data["items"], list)
            and isinstance(data["declared"], list) and set(data["declared"]) <= set(CLARIFY),
            "clarifications.json needs exactly declared stages and items")
    for number, item in enumerate(data["items"], 1):
        require(isinstance(item, dict) and set(item) == {"id", "stage", "kind", "text"}
                and item["id"] == f"Q-{number}" and item["stage"] in CLARIFY
                and item["kind"] in ("question", "assumption") and isinstance(item["text"], str)
                and len(item["text"].strip()) >= 3, f"Malformed clarification {number}")
    return data


def answer_file(path, item):
    # Bound to the wording, so rewriting a question discards its answer.
    require(not (path / "answers").is_symlink(), "Linked answers directory")
    return path / "answers" / f"{item['id']}-{digest(item)}.json"


def find_answer(path, item):
    file = answer_file(path, item)
    if not file.exists() and not file.is_symlink():
        return None
    found = load(file)
    require(isinstance(found, dict) and found.get("id") == item["id"] and found.get("digest") == digest(item),
            f"Invalid answer for {item['id']}")
    human(found.get("by"))
    require((item["kind"] == "assumption" and found.get("confirmed") is True) or meaningful(found.get("text")),
            f"Answer {item['id']} in full")
    return found


def human(value):
    who = actor(value)
    require(not who.startswith("sdlc-"), "A person must answer. Agent roles cannot clear a question or assumption")
    return who


def settle(path, stage, body, data):
    """Return settled items for a stage, or explain what the draft still owes."""
    items = [i for i in data["items"] if i["stage"] == stage]
    require(stage in data["declared"],
            f"Declare that every question and assumption at {stage} is recorded: sdlc declare ID {stage}")
    for item in items:
        require(re.search(rf"\b{item['id']}\b", body), f"Reflect the answer to {item['id']} in the {stage} document")
    for line in body.splitlines():
        match = LOOSE.search(line)
        require(not match or re.search(r"\bQ-[1-9]\d*\b", line),
                f"Record '{match and match.group(0)}' as a clarification and cite its Q number on that line")
    return [dict(item, answer=find_answer(path, item)) for item in items]


def ask(root, key, stage, kind, text):
    path = path_for(root, key)
    data = clarifications(path)
    item = dict(id=f"Q-{len(data['items']) + 1}", stage=stage, kind=kind, text=text.strip())
    data["items"].append(item)
    save_clarifications(path, data)
    return item["id"]


def declare(root, key, stage):
    path = path_for(root, key)
    data = clarifications(path)
    if stage not in data["declared"]:
        data["declared"].append(stage)
        save_clarifications(path, data)


def save_clarifications(path, data):
    text = json.dumps(data, indent=2, allow_nan=False) + "\n"
    (path / "clarifications.json").write_text(text, encoding="utf-8", newline="\n")
    clarifications(path)


def answer(root, key, number, by, text=None, confirmed=False, reference="", replace=False):
    """Store a person's answer. Changing one reopens every approval that relied on it."""
    path = path_for(root, key)
    item = next((i for i in clarifications(path)["items"] if i["id"] == number), None)
    require(item, f"No clarification {number}")
    human(by)
    require(not confirmed or item["kind"] == "assumption", "Only an assumption can be confirmed. Answer the question")
    require(confirmed or meaningful(text), "Give a complete answer")
    file = answer_file(path, item)
    require(replace or not file.exists(), f"{number} is already answered. Use --replace to change it")
    file.parent.mkdir(exist_ok=True)
    file.unlink(missing_ok=True)
    save_new(file, dict(id=number, by=by, confirmed=confirmed, text=text or "", reference=reference,
                        digest=digest(item)))
    build = load(path / "build.json")
    if build.get("revision"):
        # An answer that arrives after the build may change it, so the build has to be redone.
        (path / "build.json").write_text(json.dumps(dict(build, revision=""), indent=2) + "\n", encoding="utf-8")


def regression(path):
    """Read the locked failing tests of a bug fix. Other changes have no such file."""
    file = path / "regression.json"
    if not file.exists() and not file.is_symlink():
        return None
    data = load(file)
    require(isinstance(data, dict) and set(data) == {"tests", "failure", "unlocked"}
            and isinstance(data["tests"], dict) and isinstance(data["unlocked"], list)
            and isinstance(data["failure"], str)
            and all(re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", str(v)) for v in data["tests"].values()),
            "Malformed regression.json")
    return data


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def evaluate(root, key):
    path = path_for(root, key)
    meta = load(path / "change.json")
    validate_meta(meta, key)
    elevated = meta["risks"] != ["routine"]
    docs, evidence, decisions = {}, {}, []
    result = dict(id=key, title=meta["title"], elevated=elevated, completed=[], missing=[],
                  status="draft", reason="", revision=None, questions=[])
    for stage, item in FLOW.items():
        result.update(stage=stage, agent=item["agent"], skill=item["skill"])
        try:
            name = item["file"]
            if stage in CLARIFY:
                raised = clarifications(path)
                waiting = [i for i in raised["items"] if i["stage"] == stage and not find_answer(path, i)]
                if waiting:
                    return dict(result, status="clarify", questions=waiting, missing=[],
                                reason="A person must answer " + ", ".join(i["id"] for i in waiting))
            docs[name] = document(path, name)
            if stage in ("intent", "build"):
                locked = regression(path)
                if locked is not None and stage == "intent":
                    evidence["fix"] = True  # Dropping the file later reopens every approval.
                elif locked is not None:
                    require(locked["tests"] and meaningful(locked["failure"]),
                            "Reproduce the bug in a test, then lock it: sdlc lock-test ID PATH --failure TEXT")
                    evidence["regression"] = locked
            if stage in CLARIFY:
                evidence["clarified-" + stage] = settle(path, stage, docs[name], raised)
            if stage == "design":
                criteria(docs[name])
                if elevated:
                    docs["threat-model.md"] = document(path, "threat-model.md")
            if stage == "plan":
                # Optional, so receipts recorded before scope.json existed stay valid.
                scope = path / "scope.json"
                if scope.exists() or scope.is_symlink():
                    evidence["scope"] = validate_scope(load(scope), key)
            if stage in ("build", "test", "review", "release", "observe"):
                record = load(path / (stage + ".json"))
                follow = check_evidence(stage, record, evidence, docs, meta)
                if follow:
                    linked = path_for(root, follow)
                    validate_meta(load(linked / "change.json"), follow)
                    document(linked, "intent.md")
                evidence[stage] = record
                result["revision"] = record["revision"]
            roles = list(POLICY["roles"][stage])
            if elevated:
                roles += POLICY["elevated"].get(stage, [])
            stamp = digest([list(FLOW.items()), POLICY, meta, docs, evidence, decisions, stage])
            result["digest"] = stamp
            excluded = {actor(meta["author"])}
            if "build" in evidence:
                excluded.add(actor(evidence["build"]["implementer"]))
            directory = path / "decisions"
            require(not directory.is_symlink(), "Linked decisions directory")
            for role in roles:
                file = directory / f"{stage}-{role}-{stamp}.json"
                if not file.exists():
                    result["missing"].append(role)
                    continue
                decision = load(file)
                require(isinstance(decision, dict) and decision.get("digest") == stamp
                        and decision.get("role") == role and decision.get("stage") == stage
                        and meaningful(decision.get("reference")), "Invalid decision record")
                who = actor(decision.get("by"))
                require(who not in excluded, "Approval must be independent for each role")
                excluded.add(who)
                decisions.append(decision)
            if result["missing"]:
                return dict(result, status="awaiting", reason="Human decision references required",
                            excluded=sorted(excluded))
            result["completed"].append(stage)
        except (ValueError, OSError, TypeError, KeyError) as err:
            result.pop("digest", None)
            return dict(result, reason=str(err), missing=[])
    return dict(result, stage="complete", status="complete", agent=None, skill=None)


def record_decision(root, key, stage, role, by, reference, expected):
    state = evaluate(root, key)
    require(state["status"] == "awaiting" and stage == state["stage"] and role in state["missing"],
            "No matching outstanding gate")
    require(expected == state["digest"], "Stale digest. Review the current evidence again.")
    require(actor(by) not in state["excluded"], "Choose an independent approver")
    require(meaningful(reference), "Supply an external approval reference")
    directory = path_for(root, key) / "decisions"
    directory.mkdir(exist_ok=True)
    save_new(directory / f"{stage}-{role}-{expected}.json",
             dict(stage=stage, role=role, by=by, reference=reference, digest=expected))
