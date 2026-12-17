"""Where agent commands run: in a container (default) or, by explicit opt-in, on the host.

The container runner gives an agent its own worktree and nothing else. It passes no host
credentials, only environment variables named in an allowlist, a read-only mirror of the git
metadata, and no network unless the policy allows one. Both runners end the whole process tree.
"""
import contextlib
import os
from pathlib import Path
import shutil
import signal as signals
import subprocess
import sys
import tempfile
import uuid

WARNING = ("WARNING: isolation is 'host'. The agent runs as your user, shares .git and sees your environment "
           "and credentials. Use 'container' for unattended runs.")
MODES = ("container", "host")
NETWORKS = ("none", "allowlist", "default")
ENGINES = ("docker", "podman")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(cfg):
    """Check the isolation and sandbox settings of factory.json. Returns the effective mode."""
    mode = cfg.get("isolation", "container")
    require(mode in MODES, "isolation must be container or host")
    box = cfg.get("sandbox", {})
    require(isinstance(box, dict), "sandbox must be an object")
    if mode == "container":
        require(isinstance(box.get("image"), str) and box["image"], "Set sandbox.image to a prebuilt agent image")
        require(box.get("engine", "auto") in ("auto", *ENGINES), "sandbox.engine must be auto, docker or podman")
        require(box.get("network", "none") in NETWORKS, "sandbox.network must be none, allowlist or default")
        names = box.get("env_allow", [])
        require(isinstance(names, list) and all(isinstance(n, str) and n.isidentifier() for n in names),
                "sandbox.env_allow lists variable names")
        if box.get("network", "none") == "allowlist":
            require(box.get("network_name") and box.get("proxy") and box.get("allow_hosts"),
                    "network allowlist needs network_name (an internal network), proxy and allow_hosts")
    return mode


def kill_tree(child):
    """End a process and everything it started, on Windows and POSIX."""
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        if os.name == "posix":
            os.killpg(child.pid, signals.SIGKILL)
        else:
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            child.kill()


class Job:
    """A running agent. stop() ends it and anything it left behind."""

    def __init__(self, child, cleanup=None, scratch=None):
        self.child, self.cleanup, self.scratch = child, cleanup, scratch

    def wait(self, timeout=None):
        return self.child.wait(timeout=timeout)

    def stop(self):
        if self.cleanup:
            with contextlib.suppress(Exception):
                self.cleanup()
        kill_tree(self.child)

    def close(self):
        if self.scratch:
            shutil.rmtree(self.scratch, ignore_errors=True)


def spawn(command, cwd, out, env=None):
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    return subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out,
                            stderr=subprocess.STDOUT, start_new_session=os.name == "posix", creationflags=flags)


class HostRunner:
    isolation = "host"
    warned = False

    def __init__(self, cfg=None):
        pass

    def start(self, command, cwd, out, repo=None):
        if not HostRunner.warned:
            HostRunner.warned = True
            print(WARNING, file=sys.stderr)
        return Job(spawn(command, cwd, out))


def engine_for(box):
    choice = box.get("engine", "auto")
    for name in ENGINES if choice == "auto" else [choice]:
        if shutil.which(name):
            return name
    raise ValueError("No container engine found. Install rootless podman or docker, or set isolation to host")


def git_dir(path, *args):
    done = subprocess.run(["git", "rev-parse", "--path-format=absolute", *args], cwd=path, capture_output=True,
                          text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    require(done.returncode == 0, "Not a git worktree")
    return Path(done.stdout.strip())


class ContainerRunner:
    isolation = "container"
    DEFAULT_ENV = {"HOME": "/tmp/home", "LANG": "C.UTF-8", "CI": "1", "PYTHONDONTWRITEBYTECODE": "1"}

    def __init__(self, cfg):
        self.box = cfg.get("sandbox", {})

    def mirror(self, cwd, scratch):
        """A read-only stand-in for .git: refs and HEAD are copied, objects are shared read-only.

        It holds no remotes, credentials or hooks, so nothing in it can reach the host or other
        worktrees. The agent can read history but cannot commit. The factory commits on the host.
        """
        gitdir, common = git_dir(cwd, "--git-dir"), git_dir(cwd, "--git-common-dir")
        copy = Path(scratch) / "git"
        copy.mkdir()
        shutil.copy2(gitdir / "HEAD", copy / "HEAD")
        for name in ("index",):
            if (gitdir / name).is_file():
                shutil.copy2(gitdir / name, copy / name)
        shutil.copytree(common / "refs", copy / "refs")
        if (common / "packed-refs").is_file():
            shutil.copy2(common / "packed-refs", copy / "packed-refs")
        (copy / "objects" / "info").mkdir(parents=True)
        (copy / "objects" / "info" / "alternates").write_text("/gitobjects\n", encoding="utf-8", newline="\n")
        (copy / "config").write_text("[core]\n\trepositoryformatversion = 0\n\tbare = false\n", encoding="utf-8",
                                     newline="\n")
        placeholder = Path(scratch) / "dotgit"
        placeholder.write_text("", encoding="utf-8")
        return copy, common / "objects", placeholder

    def environment(self):
        env = dict(self.DEFAULT_ENV)
        for name in self.box.get("env_allow", []):
            if name in os.environ:
                env[name] = os.environ[name]
        return env

    def argv(self, engine, name, cwd, command, mirror, objects, placeholder):
        box = self.box
        mode = box.get("network", "none")
        args = [engine, "run", "--rm", "--name", name, "--init", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--pids-limit", str(box.get("pids", 512)),
                "--memory", box.get("memory", "4g"), "--read-only", "--tmpfs", "/tmp:rw,exec,size=1g",
                "--network", "none" if mode == "none" else box.get("network_name", "bridge") if mode == "allowlist"
                else "bridge"]
        if engine == "docker" and os.name == "posix":
            args += ["--user", f"{os.getuid()}:{os.getgid()}"]
        elif engine == "podman":
            args += ["--userns", "keep-id"]
        env = self.environment()
        if mode == "allowlist":
            hosts = ",".join(box["allow_hosts"])
            env.update(HTTP_PROXY=box["proxy"], HTTPS_PROXY=box["proxy"], http_proxy=box["proxy"],
                       https_proxy=box["proxy"], NO_PROXY="", no_proxy="", SDLC_ALLOW_HOSTS=hosts)
        env.update(GIT_DIR="/gitmirror", GIT_WORK_TREE="/work")
        for key, value in env.items():
            args += ["-e", f"{key}={value}"]
        for src, dst, ro in ((cwd, "/work", False), (mirror, "/gitmirror", True), (objects, "/gitobjects", True),
                             (placeholder, "/work/.git", True)):
            args += ["--mount", f"type=bind,src={src},dst={dst}" + (",readonly" if ro else "")]
        return args + ["-w", "/work", box["image"], *command]

    def start(self, command, cwd, out, repo=None):
        engine = engine_for(self.box)
        scratch = tempfile.mkdtemp(prefix="sdlc-sandbox-")
        name = "sdlc-" + uuid.uuid4().hex[:12]

        def cleanup():
            subprocess.run([engine, "kill", name], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60)

        try:
            copy, objects, placeholder = self.mirror(cwd, scratch)
            argv = self.argv(engine, name, str(cwd), command, copy, objects, placeholder)
            # The client runs with a minimal environment so host variables never reach the agent.
            keep = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "HOME", "USERPROFILE",
                                                                   "XDG_RUNTIME_DIR", "DOCKER_HOST")}
            child = spawn(argv, cwd, out, keep)
        except BaseException:
            shutil.rmtree(scratch, ignore_errors=True)
            raise
        job = Job(child, cleanup, scratch)
        return job


def runner_for(cfg):
    mode = validate(cfg)
    return ContainerRunner(cfg) if mode == "container" else HostRunner(cfg)
