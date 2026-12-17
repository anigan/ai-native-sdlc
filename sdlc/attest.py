"""Optional identity binding for decisions.

A decision receipt is a local file, so anyone who can write to the repository can forge one. When
policies/attestation.json is enabled, a receipt counts only if an external system still confirms
the same digest, role and actor. The check runs when a decision is recorded and again every time
the gate is evaluated, so a revoked or expired approval reopens the gate. Off by default.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

OFF = {"enabled": False}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(cfg):
    require(isinstance(cfg, dict) and type(cfg.get("enabled")) is bool, "Set enabled in attestation.json")
    if not cfg["enabled"]:
        return cfg
    require(cfg.get("verifier") in ("github", "stub"), "verifier must be github or stub")
    require(type(cfg.get("ttl_hours")) is int and cfg["ttl_hours"] > 0, "ttl_hours must be a positive integer")
    if cfg["verifier"] == "github":
        require(isinstance(cfg.get("repo"), str) and re.fullmatch(r"[\w.-]+/[\w.-]+", cfg["repo"]),
                "Set repo to owner/name")
        members = cfg.get("role_members", {})
        require(isinstance(members, dict) and all(isinstance(v, list) for v in members.values()),
                "role_members maps each role to a list of logins")
        require(isinstance(cfg.get("codeowner_roles", []), list), "codeowner_roles is a list of roles")
    return cfg


def stamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


class Verifier:
    """Return what an external system attests for a claim, or raise ValueError.

    A claim has change, stage, role, by, digest and reference. The result has digest, role, actor,
    issued_at (ISO 8601) and revoked. check() compares every field with the claim.
    """

    def verify(self, claim):
        raise NotImplementedError


class StubVerifier(Verifier):
    """Offline verifier for tests and the demo. Its store is a local directory, so it proves nothing."""

    def __init__(self, directory):
        self.directory = Path(directory)

    def file(self, reference):
        return self.directory / (hashlib.sha256(reference.encode()).hexdigest()[:32] + ".json")

    def issue(self, reference, digest, role, actor, issued_at=None, revoked=False):
        self.directory.mkdir(parents=True, exist_ok=True)
        issued_at = issued_at or datetime.now(timezone.utc).isoformat()
        self.file(reference).write_text(json.dumps(dict(
            digest=digest, role=role, actor=actor, issued_at=issued_at, revoked=revoked)), encoding="utf-8")

    def revoke(self, reference):
        data = json.loads(self.file(reference).read_text(encoding="utf-8"))
        self.file(reference).write_text(json.dumps(dict(data, revoked=True)), encoding="utf-8")

    def verify(self, claim):
        file = self.file(claim["reference"])
        require(file.is_file(), "No attestation for this reference")
        return json.loads(file.read_text(encoding="utf-8"))


REVIEW = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/([1-9]\d*)#pullrequestreview-([1-9]\d*)")


def gh_api(path):
    done = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60)
    require(done.returncode == 0, "GitHub review lookup failed: " + done.stderr.strip()[:200])
    return json.loads(done.stdout)


def codeowners(text):
    """Individual @logins named anywhere in a CODEOWNERS file. Teams are not expanded."""
    found = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0]
        found.update(m.casefold() for m in re.findall(r"(?<![\w/])@([\w-]+)(?![\w/-])", line))
    return found


class GitHubReviewVerifier(Verifier):
    """Accept an approved pull request review whose body binds a digest and role.

    The reference is the review URL. The reviewer writes `sdlc-digest: SHA256` and `sdlc-role: ROLE`
    in the review body. The reviewer must be listed for that role in the policy, or in CODEOWNERS
    for the roles named in codeowner_roles. A dismissed review is revoked.
    """

    def __init__(self, cfg, fetch=gh_api, owners=None):
        self.cfg, self.fetch = cfg, fetch
        self.owners = owners if owners is not None else self.read_owners

    def read_owners(self):
        for name in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"):
            file = Path(self.cfg.get("codeowners_root", ".")) / name
            if file.is_file():
                return codeowners(file.read_text(encoding="utf-8"))
        return set()

    def verify(self, claim):
        cfg = self.cfg
        match = REVIEW.fullmatch(claim["reference"])
        require(match, "Reference must be a GitHub review URL ending in #pullrequestreview-ID")
        require(match[1].casefold() == cfg["repo"].casefold(), "Review belongs to another repository")
        review = self.fetch(f"repos/{match[1]}/pulls/{match[2]}/reviews/{match[3]}")
        login = str((review.get("user") or {}).get("login", "")).casefold()
        require(login, "Review has no author")
        digest = re.search(r"(?m)^\s*sdlc-digest:\s*([0-9a-f]{64})\s*$", review.get("body") or "")
        role = re.search(r"(?m)^\s*sdlc-role:\s*([\w-]+)\s*$", review.get("body") or "")
        require(digest and role, "Review body must state sdlc-digest and sdlc-role")
        allowed = {str(u).casefold() for u in cfg.get("role_members", {}).get(role[1], [])}
        if role[1] in cfg.get("codeowner_roles", []):
            allowed |= self.owners()
        require(login in allowed, f"{login} may not approve as {role[1]}")
        revoked = review.get("state") != "APPROVED" or claim["reference"] in cfg.get("revoked", [])
        return dict(digest=digest[1], role=role[1], actor=login, issued_at=review.get("submitted_at"),
                    revoked=revoked)


def build(cfg):
    if cfg["verifier"] == "stub":
        return StubVerifier(cfg.get("stub_dir", ".sdlc-attestations"))
    return GitHubReviewVerifier(cfg)


def check(cfg, claim, verifier=None, now=None):
    """Raise ValueError unless an external attestation matches the claim. Do nothing when off."""
    if not cfg.get("enabled"):
        return
    try:
        found = (verifier or build(cfg)).verify(claim)
        require(isinstance(found, dict), "Malformed attestation")
        require(found.get("digest") == claim["digest"], "Attestation covers different evidence")
        require(str(found.get("role", "")).casefold() == claim["role"].casefold(), "Attestation is for another role")
        require(str(found.get("actor", "")).casefold() == claim["by"].casefold(), "Attestation is for another actor")
        require(found.get("revoked") is False, "Attestation was revoked")
        age = (now or datetime.now(timezone.utc)) - stamp(found["issued_at"])
        require(0 <= age.total_seconds() <= cfg["ttl_hours"] * 3600, "Attestation expired or issued in the future")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"Attestation rejected: {exc}") from None
