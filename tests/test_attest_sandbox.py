from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from sdlc import attest, branches, engine, factory, sandbox
from sdlc.demo import KEY, fixture
from sdlc.engine import evaluate, record_decision

NOW = datetime(2026, 1, 10, tzinfo=timezone.utc)


class Attestation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = attest.StubVerifier(self.root / "stub")
        fixture(self.root / "artifacts")
        self.artifacts = self.root / "artifacts"
        self.cfg = dict(enabled=True, verifier="stub", ttl_hours=24)

    def on(self):
        return patch.multiple(engine, ATTEST=self.cfg, VERIFIER=self.store)

    def digest(self):
        return evaluate(self.artifacts, KEY)["digest"]

    def issue(self, digest, ref="rev/1", role="product", actor="alice", **kw):
        self.store.issue(ref, digest, role, actor, **kw)

    def test_off_by_default(self):
        self.assertFalse(engine.ATTEST["enabled"])
        record_decision(self.artifacts, KEY, "intent", "product", "alice", "rev/1", self.digest())
        self.assertEqual(evaluate(self.artifacts, KEY)["stage"], "design")

    def test_unattested_receipt_rejected(self):
        with self.on(), self.assertRaisesRegex(ValueError, "Attestation rejected"):
            record_decision(self.artifacts, KEY, "intent", "product", "alice", "rev/1", self.digest())

    def test_mismatch_is_rejected(self):
        digest = self.digest()
        cases = {"digest": dict(digest="0" * 64), "role": dict(role="security"), "actor": dict(actor="mallory"),
                 "revoked": dict(revoked=True)}
        for name, change in cases.items():
            with self.subTest(name):
                self.issue(**dict(dict(digest=digest), **change))
                with self.on(), self.assertRaises(ValueError):
                    record_decision(self.artifacts, KEY, "intent", "product", "alice", "rev/1", digest)

    def test_attested_receipt_accepted_then_revoked_or_expired(self):
        digest = self.digest()
        self.issue(digest)
        with self.on():
            record_decision(self.artifacts, KEY, "intent", "product", "alice", "rev/1", digest)
            self.assertEqual(evaluate(self.artifacts, KEY)["stage"], "design")
            self.store.revoke("rev/1")
            state = evaluate(self.artifacts, KEY)
            self.assertEqual((state["stage"], state["status"]), ("intent", "draft"))
            self.assertIn("revoked", state["reason"])
            self.store.issue("rev/1", digest, "product", "alice",
                             issued_at=(datetime.now(timezone.utc) - timedelta(days=3)).isoformat())
            self.assertIn("expired", evaluate(self.artifacts, KEY)["reason"])

    def test_forged_receipt_does_not_count(self):
        digest = self.digest()
        record_decision(self.artifacts, KEY, "intent", "product", "alice", "rev/1", digest)
        with self.on():
            state = evaluate(self.artifacts, KEY)
            self.assertIn("Attestation rejected", state["reason"])

    def test_ttl_boundary(self):
        claim = dict(change=KEY, stage="intent", role="product", by="alice", digest="a" * 64, reference="r/1")
        self.issue("a" * 64, ref="r/1", issued_at=NOW.isoformat())
        later = NOW + timedelta(hours=24)
        attest.check(self.cfg, claim, self.store, later)
        with self.assertRaisesRegex(ValueError, "expired"):
            attest.check(self.cfg, claim, self.store, later + timedelta(seconds=1))


class GitHubReview(unittest.TestCase):
    URL = "https://github.com/acme/app/pull/7#pullrequestreview-99"
    DIGEST = "b" * 64

    def verifier(self, **review):
        data = dict(state="APPROVED", user=dict(login="Casey"), submitted_at=NOW.isoformat(),
                    body=f"LGTM\nsdlc-digest: {self.DIGEST}\nsdlc-role: code-owner\n")
        data.update(review)
        self.cfg = dict(enabled=True, verifier="github", ttl_hours=48, repo="acme/app",
                        role_members={"product": ["pat"]}, codeowner_roles=["code-owner"])
        return attest.GitHubReviewVerifier(self.cfg, fetch=lambda path: data, owners=lambda: {"casey"})

    def claim(self, **kw):
        return dict(dict(change=KEY, stage="review", role="code-owner", by="casey", digest=self.DIGEST,
                         reference=self.URL), **kw)

    def test_approved_codeowner(self):
        verifier = self.verifier()
        attest.validate(self.cfg)
        attest.check(self.cfg, self.claim(), verifier, NOW)

    def test_rejections(self):
        cases = {"dismissed": (dict(state="DISMISSED"), {}, "revoked"),
                 "other digest": (dict(body="sdlc-digest: " + "c" * 64 + "\nsdlc-role: code-owner"), {}, "different"),
                 "not owner": (dict(user=dict(login="mallory")), dict(by="mallory"), "may not approve"),
                 "wrong actor": ({}, dict(by="pat"), "another actor"),
                 "other repo": ({}, dict(reference=self.URL.replace("acme/app", "evil/app")), "another repository"),
                 "no binding": (dict(body="LGTM"), {}, "must state")}
        for name, (review, claim, text) in cases.items():
            with self.subTest(name):
                verifier = self.verifier(**review)
                with self.assertRaisesRegex(ValueError, text):
                    attest.check(self.cfg, self.claim(**claim), verifier, NOW)

    def test_codeowners_parse(self):
        self.assertEqual(attest.codeowners("* @Alice @acme/team # @no\n/docs/ bob@x.com @carol\n"), {"alice", "carol"})


class Sandbox(unittest.TestCase):
    def cfg(self, **box):
        return dict(isolation="container", sandbox=dict(dict(image="agent:1", engine="docker"), **box))

    def test_gate_files_cover_factory_limits(self):
        self.assertLessEqual({"policies/factory.json", "policies/attestation.json"}, branches.GATE_FILES)

    def test_default_is_container_and_host_is_opt_in(self):
        self.assertEqual(factory.settings()["isolation"], "container")
        self.assertEqual(sandbox.runner_for(dict(isolation="host")).isolation, "host")
        with self.assertRaises(ValueError):
            sandbox.validate(dict(isolation="vm"))
        with self.assertRaisesRegex(ValueError, "image"):
            sandbox.validate(dict(isolation="container"))
        with self.assertRaisesRegex(ValueError, "allowlist"):
            sandbox.validate(self.cfg(network="allowlist"))

    def test_command_line_isolation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"AWS_SECRET": "x", "KEEP": "1", "GH_TOKEN": "t"}):
            runner = sandbox.ContainerRunner(self.cfg(env_allow=["KEEP"]))
            argv = runner.argv("docker", "n", tmp, ["agent", "go"], Path(tmp) / "m", Path(tmp) / "o", Path(tmp) / "p")
            text = " ".join(argv)
            self.assertIn("--network none", text)
            self.assertIn("--cap-drop ALL", text)
            self.assertIn("KEEP=1", text)
            self.assertNotIn("AWS_SECRET", text)
            self.assertNotIn("GH_TOKEN", text)
            self.assertIn("dst=/gitmirror,readonly", text)
            self.assertIn("dst=/work/.git,readonly", text)
            self.assertEqual(argv[-2:], ["agent", "go"])
            proxy = sandbox.ContainerRunner(self.cfg(network="allowlist", network_name="egress", proxy="http://p:3128",
                                                     allow_hosts=["api.example.com"]))
            line = " ".join(proxy.argv("docker", "n", tmp, ["a"], tmp, tmp, tmp))
            self.assertIn("--network egress", line)
            self.assertIn("HTTPS_PROXY=http://p:3128", line)

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_mirror_is_read_only_copy_without_remotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "r"
            repo.mkdir()
            run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
            run("init", "-q")
            run("-c", "user.name=a", "-c", "user.email=a@b", "commit", "-q", "--allow-empty", "-m", "x")
            run("remote", "add", "origin", "https://secret@example.com/x.git")
            copy, objects, placeholder = sandbox.ContainerRunner(self.cfg()).mirror(repo, tmp)
            self.assertNotIn("secret", (copy / "config").read_text())
            self.assertTrue((copy / "HEAD").is_file() and objects.is_dir() and placeholder.is_file())
            self.assertFalse((copy / "hooks").exists())

    def test_process_tree_is_killed(self):
        code = ("import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', "
                "'import time; time.sleep(60)']); print('x', flush=True); time.sleep(60)")
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "log"
            start = time.time()
            self.assertIn("stopped after", factory.execute([sys.executable, "-c", code], Path(tmp), log, 0.03))
            self.assertLess(time.time() - start, 30)


if __name__ == "__main__":
    unittest.main()
