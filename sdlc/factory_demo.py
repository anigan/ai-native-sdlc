"""Three synthetic features built at once by a scripted agent. No model is called."""
import json
from pathlib import Path
import sys

from . import branches, factory
from .branches import commit, commit_id, git
from .demo import CONTENT
from .engine import CLARIFY, ROOT, answer, ask, clarifications, declare, record_decision

ITEMS = [dict(id="DEMO-1", title="Filter delivery events", author="author", source="fixture/issue/1", risks=["identity"]),
         dict(id="DEMO-2", title="Export delivery events", author="author", source="fixture/issue/2", risks=["routine"]),
         dict(id="DEMO-3", title="Sort filtered events", author="author", source="fixture/issue/3", risks=["routine"],
              depends_on=["DEMO-1"])]
PRODUCT = {"DEMO-1": "query.py", "DEMO-2": "export.py", "DEMO-3": "query.py"}
AGENT = [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; "
         "from sdlc.factory_demo import agent; agent(Path.cwd(), *sys.argv[2:])", str(ROOT), "{id}", "{stage}"]


def agent(folder, key, stage):
    """Stand in for an assistant: fill one stage and stop."""
    own = folder / "artifacts" / key
    if key == "DEMO-2" and stage == "intent" and not clarifications(own)["items"]:
        ask(folder / "artifacts", key, stage, "assumption", "Exports contain metadata only, never payload bodies")
        return
    names = {"intent": ["intent.md"], "design": ["spec.md", "threat-model.md"], "plan": ["plan.md"],
             "build": ["build.md"], "test": ["tests.md"], "review": ["review.md"]}[stage]
    for name in names:
        file = own / name
        text = file.read_text(encoding="utf-8")
        for content in CONTENT[name]:
            text = text.replace("[TODO]", content, 1)
        for item in clarifications(own)["items"]:
            if item["stage"] == stage:
                text += f"\nSettled by {item['id']}.\n"
        file.write_text(text, encoding="utf-8")
    if stage in CLARIFY:
        declare(folder / "artifacts", key, stage)

    def update(name, **values):
        file = own / (name + ".json")
        file.write_text(json.dumps(dict(json.loads(file.read_text(encoding="utf-8")), **values)), encoding="utf-8")

    if stage == "plan":
        update("scope", paths=["app/" + PRODUCT[key]])
    elif stage == "build":
        file = folder / "app" / PRODUCT[key]
        file.parent.mkdir(exist_ok=True)
        before = file.read_text(encoding="utf-8") if file.exists() else ""
        file.write_text(before + f"# {key}\n", encoding="utf-8")
    elif stage in ("test", "review"):
        revision = json.loads((own / "build.json").read_text(encoding="utf-8"))["revision"]
        if stage == "test":
            update("test", revision=revision, passed=True, run="fixture/41",
                   acceptance={"AC-1": "test_scope", "AC-2": "test_bad"})
        else:
            update("review", revision=revision, open_blockers=0)


def new_repo(folder, items=ITEMS):
    repo = folder / "project"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    for name, value in {"user.name": "Factory Fixture", "user.email": "fixture@example.invalid",
                        "commit.gpgsign": "false", "core.hooksPath": ".git/no-hooks"}.items():
        git(repo, "config", name, value)
    (repo / "README.md").write_text("Fixture\n", encoding="utf-8")
    (repo / "backlog.json").write_text(json.dumps(items), encoding="utf-8")
    commit(repo, "fixture", ".")
    return repo


def options(**values):
    return dict(factory.settings(), enabled=True, isolation="host", verify=[[sys.executable, "-c", "pass"]], **values)


def decide(repo):
    """Play the human reviewers of the fixture. A real factory has no such step."""
    made = 0
    for row in branches.survey(repo, commit_id(repo, "main")):
        if row["status"] == "clarify":
            for item in row["questions"]:
                answer(Path(row["path"]) / "artifacts", row["id"], item["id"], "demo-owner", confirmed=True)
                made += 1
        if row["status"] == "awaiting" and not row["landed"] and row["stage"] != "release":
            role = row["missing"][0]
            record_decision(Path(row["path"]) / "artifacts", row["id"], row["stage"], role, "demo-" + role,
                            "fixture/review/" + role, row["digest"])
            made += 1
    return made


def walk(root):
    repo, cfg, landed = new_repo(root), options(), []
    yield "Simulation only | Three features, scripted agent, simulated reviewers"
    for _ in range(40):
        lines = []
        moves = factory.one_pass(repo, cfg, commit_id(repo, "main"), AGENT, lines.append)
        yield from lines
        result = factory.train(repo, cfg, commit_id(repo, "main"))
        if result["held"]:
            raise ValueError(f"Demo change held: {result['held']}")
        for key in result["land_in_order"]:
            git(repo, "merge", "--no-ff", "--no-edit", branches.PREFIX + key)
            landed.append(key)
            yield f"{key}: landed on main by a simulated person"
        if not decide(repo) and not moves and not result["land_in_order"]:
            break
    if landed != ["DEMO-2", "DEMO-1", "DEMO-3"]:
        raise ValueError(f"Unexpected landing order {landed}")
    yield "Landed " + " -> ".join(landed) + " | DEMO-3 waited for DEMO-1, DEMO-2 ran alongside"

