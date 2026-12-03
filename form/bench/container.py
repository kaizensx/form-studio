"""The task's own environment, as the benchmark gives it to every agent: a Harbor-style adapter for CAD Bench v3.

Each trial runs in a container made from the task's `environment/Dockerfile` (FreeCAD 1.1.0 from conda-forge,
Python, the drawing for an image task) with Form Studio added beside it:

* the agent image is the task's environment Dockerfile, unchanged except that the lines copying the task's own files
  into /app (the drawing) are taken out so one image serves every task of that Dockerfile; those files are copied into
  /app when the trial starts, so the container's /app holds exactly what the task's own image holds;
* Form Studio lives in /opt/form (its own Python 3.12 and packages from requirements.lock, the source, Claude Code),
  built in a separate stage FROM the same base image, so the conda environment the task defines is untouched:
  `python`, `python3` and `freecadcmd` are the task's;
* the agent runs as the user `agent` with /app as its folder; nothing of tests/ or solution/ is in the image or the
  container, no folder of the host is mounted (files go in and out with `docker cp`);
* network: none for a run without a model (the stand-in, a replay, the oracle). A run with a model gets an internal
  Docker network with no route out and one egress proxy (form/bench/egress.py) that lets CONNECT through only to the
  model provider's host; the agent reaches it through HTTPS_PROXY.

Works wherever `docker` works: GitHub's ubuntu runners, Docker Desktop, Colima.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# pinned by digest (the multi-arch index of 0.9.5 on ghcr.io), so a moved tag cannot change the image
UV_IMAGE = "ghcr.io/astral-sh/uv:0.9.5@sha256:f459f6f73a8c4ef5d69f4e6fbbdb8af751d6fa40ec34b39a1ab469acd6e289b7"
# the Claude Code version (npm) the agent image carries; the same as the workflow's default (cadbench.yml)
CLAUDE_VERSION = "2.1.334"
AGENT_USER = "agent"
HOME = "/home/agent"
APP = "/app"
FREECADCMD = "/opt/conda/bin/freecadcmd"
FORM_PY = "/opt/form/venv/bin/python"
NETWORK = "form-cadbench-internal"
PROXY = "form-cadbench-egress"
PROXY_PORT = 3128
# The source tree Form Studio's package is built from (pyproject's license-files must be there too).
SRC_FILES = ("pyproject.toml", "README.md", "LICENSE", "LICENSE-EXCEPTION.md", "NOTICE", "requirements.lock")
# Environment for every process of Form Studio in the container: its own data, no statistics, no update check.
FORM_ENV = {"FORM_DATA": f"{HOME}/form-data", "FORM_CONFIG": f"{HOME}/studio.toml", "FORM_NO_UPDATE_CHECK": "1",
            "FORM_STATS_ENDPOINT": "off", "FORM_NO_STATS_THREAD": "1", "FORM_NO_TELEMETRY": "1", "FORM_NO_TUNING": "1",
            "FORM_NO_CRASH": "1", "FORM_NO_METRICS": "1", "FORM_ENGINES_DIR": f"{HOME}/form-data/.engines",
            "FORM_FREECADCMD": FREECADCMD}
STUDIO_TOML = f'[data]\ndir = "{HOME}/form-data"\n\n[chat]\nweb = false\n\n[cad]\nfreecad = "{FREECADCMD}"\n'


class ContainerError(Exception):
    pass


def default_claude() -> str:
    """The Claude Code version (npm) the agent image carries: $FORM_BENCH_CLAUDE_VERSION, else CLAUDE_VERSION. One
    image serves the model runs, the stand-in, replays and the oracle; each trial records the version it ran."""
    return os.environ.get("FORM_BENCH_CLAUDE_VERSION") or CLAUDE_VERSION


def docker() -> str | None:
    exe = shutil.which("docker")
    if not exe:
        return None
    r = subprocess.run([exe, "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return exe if r.returncode == 0 else None


def _dk(*args, check=True, timeout=None, input=None, env=None) -> subprocess.CompletedProcess:
    exe = docker()
    if not exe:
        raise ContainerError("Docker is not running.")
    r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, input=input, env=env)
    if check and r.returncode != 0:
        raise ContainerError(f"docker {' '.join(args[:3])}: {(r.stderr or r.stdout)[-1200:]}")
    return r


# Variables the docker client reads for itself (where the daemon is, its config and contexts): a container's own value
# for one of these (HOME=/home/agent) must never become the client's, or docker loses its daemon. They hold no secret,
# so they go on the command line as NAME=value; everything else goes by name, its value in the client's environment.
# The proxy variables are the client's too (docker reaches a remote daemon and registries through them): a container's
# HTTPS_PROXY (the bench's egress proxy) must not become the client's, so they go inline, in both spellings. A proxy
# URL with a user or password in it would put that secret on the command line, so it is refused.
PROXY_VARS = {"HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "no_proxy",
              "all_proxy"}
CLIENT_VARS = {"HOME", "PATH", "USER", "TMPDIR", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "DOCKER_HOST", "DOCKER_CONFIG",
               "DOCKER_CONTEXT", "DOCKER_CERT_PATH", "DOCKER_TLS_VERIFY"} | PROXY_VARS


def env_args(env: dict | None) -> tuple[list[str], dict | None]:
    """`-e` arguments for `docker exec` and the environment docker itself runs with, which carries the values:
    a key never appears on a command line (where `ps` shows it to every user of the computer). The variables the
    docker client needs for itself (CLIENT_VARS) are set inline instead and keep their values for the client."""
    if not env:
        return [], None
    args, carried = [], {}
    for k, v in env.items():
        if k in CLIENT_VARS:
            if k in PROXY_VARS and "@" in str(v).split("//", 1)[-1].split("/", 1)[0]:
                raise ContainerError(f"{k} carries a user or password; give the container a proxy without one.")
            args += ["-e", f"{k}={v}"]
        else:
            args += ["-e", k]
            carried[k] = str(v)
    return args, {**os.environ, **carried}


def _sha(*parts: bytes | str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8") if isinstance(p, str) else p)
        h.update(b"\0")
    return h.hexdigest()[:12]


# ---- images ---------------------------------------------------------------------------------------------------------

_COPY_TO_APP = re.compile(r"^\s*COPY\s+(?!--)(?P<src>\S+)\s+(?P<dst>/app/\S*)\s*$", re.I)


def split_dockerfile(text: str) -> tuple[str, list[str]]:
    """The task's environment Dockerfile without the lines that copy the task's own files into /app (the drawing),
    and those files' names. LICENSES/ stays: it is the same for every task."""
    keep, own = [], []
    for line in text.splitlines():
        m = _COPY_TO_APP.match(line)
        if m and not m.group("src").rstrip("/").startswith("LICENSES"):
            own.append(m.group("src"))
            continue
        keep.append(line)
    return "\n".join(keep) + "\n", own


def task_files(task: Path) -> list[Path]:
    """The files the task's environment puts in /app: everything in environment/ except the Dockerfile (and LICENSES/,
    which the image already holds)."""
    env = Path(task) / "environment"
    return sorted(p for p in env.iterdir() if p.is_file() and p.name != "Dockerfile") if env.is_dir() else []


def _src_hash() -> str:
    h = hashlib.sha256()
    for name in SRC_FILES:
        p = ROOT / name
        if p.is_file():
            h.update(name.encode() + b"\0" + p.read_bytes())
    for p in sorted((ROOT / "form").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc",):
            h.update(p.relative_to(ROOT).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()[:12]


def _copy_src(dst: Path) -> None:
    dst.mkdir(parents=True)
    for name in SRC_FILES:
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, dst / name)
    shutil.copytree(ROOT / "form", dst / "form", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))


def runtime_layers(claude_version: str) -> str:
    """Form Studio in /opt/form, on top of the task's environment: its own Python 3.12 (uv) and packages from
    requirements.lock (the versions the tests ran with), Claude Code from npm with the environment's own Node.js. The
    task's conda environment is not touched. The source is added last, so a code change rebuilds only that layer."""
    claude = (f"RUN /opt/conda/bin/npm install -g --prefix /opt/form/claude @anthropic-ai/claude-code@{claude_version} "
              ">/dev/null \\\n && /opt/form/claude/bin/claude --version\n") if claude_version else \
        "RUN mkdir -p /opt/form/claude/bin\n"
    return (
        # the CAD kernel's own system libraries (OpenGL client libraries OCP links against); additive only
        "RUN apt-get update >/dev/null && apt-get install -y --no-install-recommends libgl1 libegl1 libxrender1 \\\n"
        "    libxext6 libxi6 libsm6 >/dev/null && apt-get clean && rm -rf /var/lib/apt/lists/*\n"
        f"COPY --from={UV_IMAGE} /uv /opt/form/bin/uv\n"
        "COPY form-src/requirements.lock /opt/form/requirements.lock\n"
        "COPY lib3mf_standin.py /opt/form/lib3mf_standin.py\n"
        # lib3mf (build123d's 3MF writer) has no Linux arm64 wheel: there a stand-in takes its place, as in the
        # headless test image (scripts/headless/deps.sh); the bench never writes 3MF
        "RUN export UV_PYTHON_INSTALL_DIR=/opt/form/python UV_LINK_MODE=copy UV_NO_CACHE=1 UV=/opt/form/bin/uv \\\n"
        " && $UV venv --python 3.12 /opt/form/venv \\\n"
        " && grep -v '^lib3mf==' /opt/form/requirements.lock > /tmp/lock.txt \\\n"
        " && $UV pip install --python /opt/form/venv/bin/python --no-deps -r /tmp/lock.txt \\\n"
        " && SP=$(/opt/form/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()[\"purelib\"])') \\\n"
        " && (grep '^lib3mf==' /opt/form/requirements.lock | xargs $UV pip install --python /opt/form/venv/bin/python --no-deps \\\n"
        "     || true) \\\n"
        " && (/opt/form/venv/bin/python -c 'import lib3mf' 2>/dev/null \\\n"
        "     || (mkdir -p \"$SP/lib3mf\" && cp /opt/form/lib3mf_standin.py \"$SP/lib3mf/__init__.py\")) \\\n"
        " && echo /opt/form/src > \"$SP/form-src.pth\" && rm -f /tmp/lock.txt\n"
        + claude)


def agent_dockerfile(env_dockerfile: str, claude_version: str) -> str:
    """The agent's base image: the task's environment, then Form Studio's runtime and the agent's user. The source
    goes on top of it in its own small image (source_dockerfile), so a code change never rebuilds this one."""
    body, _ = split_dockerfile(env_dockerfile)
    if not re.search(r"^\s*FROM\s+(\S+)", body, re.M | re.I):
        raise ContainerError("The task's environment Dockerfile has no FROM line.")
    return ("# ---- the task's own environment (environment/Dockerfile), unchanged but for its own files in /app\n"
            + body
            + "\n# ---- Form Studio beside it, and the agent's user\n"
            + runtime_layers(claude_version)
            + "RUN (useradd -m -u 1000 -s /bin/bash agent 2>/dev/null || useradd -m -s /bin/bash agent) \\\n"
            " && chown -R agent:agent /app \\\n"
            " && ln -sf /opt/form/claude/bin/claude /usr/local/bin/claude\n"
            "WORKDIR /app\n")


def source_dockerfile(base: str) -> str:
    return (f"FROM {base}\n"
            "COPY form-src /opt/form/src\n"
            "RUN /opt/form/venv/bin/python -c \"import form, mcp, build123d\"\n"
            "WORKDIR /app\n")


def _build(tag: str, ctx: Path, dockerfile: str, log=None) -> None:
    (ctx / "Dockerfile").write_text(dockerfile, encoding="utf-8")
    if log:
        log(f"building {tag}")
    r = _dk("build", "-q", "-t", tag, "--label", "form.cadbench=agent", str(ctx), check=False, timeout=7200)
    if r.returncode != 0:
        raise ContainerError(f"Building {tag} failed: " + (r.stderr or r.stdout)[-2000:])


def agent_image(task: Path, claude_version: str = "", rebuild: bool = False, log=None) -> str:
    """Build (or reuse) the agent image for this task's environment Dockerfile: a base image named by what it is
    built from (form-cadbench-base), and Form Studio's source on top (form-cadbench-agent). claude_version: the npm
    version of Claude Code to install ("" leaves it out)."""
    env = Path(task) / "environment"
    text = (env / "Dockerfile").read_text(encoding="utf-8")
    licences = b"".join(p.read_bytes() for p in sorted((env / "LICENSES").rglob("*")) if p.is_file()) \
        if (env / "LICENSES").is_dir() else b""
    base_hash = _sha(agent_dockerfile(text, claude_version), licences)
    base = f"form-cadbench-base:{base_hash}"
    tag = f"form-cadbench-agent:{base_hash}-{_src_hash()}"
    if not rebuild and _dk("image", "inspect", tag, check=False).returncode == 0:
        return tag
    with tempfile.TemporaryDirectory(prefix="form-bench-agent-") as ctx:
        ctx = Path(ctx)
        if rebuild or _dk("image", "inspect", base, check=False).returncode != 0:
            if (env / "LICENSES").is_dir():
                shutil.copytree(env / "LICENSES", ctx / "LICENSES")
            (ctx / "form-src").mkdir()
            shutil.copy2(ROOT / "requirements.lock", ctx / "form-src" / "requirements.lock")
            shutil.copy2(ROOT / "scripts" / "headless" / "lib3mf_standin.py", ctx / "lib3mf_standin.py")
            _build(base, ctx, agent_dockerfile(text, claude_version), log)
            shutil.rmtree(ctx / "form-src")
        _copy_src(ctx / "form-src")
        _build(tag, ctx, source_dockerfile(base), log)
    _drop_older(tag)
    return tag


def _drop_older(tag: str) -> None:
    """Remove this harness's agent images of the same environment built from older source (only images it labelled;
    their layers below the source are shared, so this frees the old source layers and nothing else)."""
    repo, _, ver = tag.partition(":")
    env_hash = ver.split("-")[0]
    r = _dk("images", "--filter", "label=form.cadbench=agent", "--format", "{{.Repository}}:{{.Tag}}", check=False)
    for t in r.stdout.split():
        if t != tag and t.startswith(f"{repo}:{env_hash}-"):
            _dk("rmi", t, check=False)


# ---- the egress proxy (a run with a model) --------------------------------------------------------------------------

def model_hosts() -> list[str]:
    from urllib.parse import urlparse
    u = urlparse(os.environ.get("ANTHROPIC_BASE_URL") or "")
    return [f"{u.hostname}:{u.port or 443}"] if u.hostname else ["api.anthropic.com:443"]


def egress(image: str, hosts: list[str]) -> dict:
    """An internal network with no route out, and a proxy on it (and on the default bridge) that lets CONNECT through
    to `hosts` only. Returns the agent's network and proxy settings."""
    if _dk("network", "inspect", NETWORK, check=False).returncode != 0:
        _dk("network", "create", "--internal", NETWORK)
    allow = ",".join(sorted(hosts))
    # one proxy per run (egress_down removes it when the run ends), so two runs on one computer never share one
    name = f"{PROXY}-{_sha(allow)}-{os.getpid()}"
    _dk("rm", "-f", name, check=False)
    try:
        _dk("run", "-d", "--name", name, "--label", "form.cadbench=egress", "--network", "bridge", "--memory", "256m",
            image, FORM_PY, "-m", "form.bench.egress", "--port", str(PROXY_PORT), "--allow", allow)
        _dk("network", "connect", NETWORK, name)
    except BaseException:
        egress_down({"network": NETWORK, "proxy": name})
        raise
    time.sleep(1.0)
    proxy = f"http://{name}:{PROXY_PORT}"
    return {"network": NETWORK, "proxy": name, "allow": hosts,
            "env": {"HTTPS_PROXY": proxy, "https_proxy": proxy, "HTTP_PROXY": proxy, "http_proxy": proxy,
                    "NO_PROXY": "localhost,127.0.0.1", "no_proxy": "localhost,127.0.0.1"}}


def egress_down(net: dict | None) -> None:
    """Remove the run's proxy and the internal network (the network stays while another run's containers use it)."""
    if not net:
        return
    if net.get("proxy"):
        _dk("rm", "-f", net["proxy"], check=False)
    if net.get("network"):
        _dk("network", "rm", net["network"], check=False)


# ---- one container ----------------------------------------------------------------------------------------------------

class Box:
    """One trial's container: started idle, files copied in, commands run with `docker exec`, files copied out."""

    def __init__(self, image: str, network: str = "none", cpus: float | None = 2, memory_mb: int | None = 4096,
                 name: str | None = None):
        self.image = image
        self.name = name or f"form-cadbench-{os.getpid()}-{int(time.time() * 1000) % 10**9}"
        args = ["run", "-d", "--name", self.name, "--label", "form.cadbench=trial", "--network", network,
                "--init", "--entrypoint", "sleep"]
        if cpus:
            args += ["--cpus", str(cpus)]
        if memory_mb:
            args += ["--memory", f"{int(memory_mb)}m", "--memory-swap", f"{int(memory_mb)}m"]
        _dk(*args, image, "infinity")
        self.alive = True

    def sh(self, script: str, user: str = AGENT_USER, timeout: float | None = 600, env: dict | None = None,
           workdir: str = APP) -> subprocess.CompletedProcess:
        names, denv = env_args(env)
        return _dk("exec", "-u", user, "-w", workdir, *names, self.name, "bash", "-c", script, check=False,
                   timeout=timeout, env=denv)

    def put(self, src: Path, dst: str, owner: str = AGENT_USER) -> None:
        """Copy a file or a folder's contents into the container."""
        src = Path(src)
        self.sh(f"mkdir -p {dst!s}", user="root")
        _dk("cp", f"{src}/." if src.is_dir() else str(src), f"{self.name}:{dst}" + ("" if src.is_dir() else "/"))
        self.sh(f"chown -R {owner}:{owner} {dst}", user="root")

    def put_text(self, text: str, dst: str, owner: str = AGENT_USER) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / Path(dst).name
            p.write_text(text, encoding="utf-8")
            parent = str(Path(dst).parent)
            self.sh(f"mkdir -p {parent} && chown {owner}:{owner} {parent}", user="root")
            _dk("cp", str(p), f"{self.name}:{dst}")
            self.sh(f"chown {owner}:{owner} {dst}", user="root")

    def get(self, src: str, dst: Path) -> bool:
        dst = Path(dst)
        dst.mkdir(parents=True, exist_ok=True)
        return _dk("cp", f"{self.name}:{src}/.", str(dst), check=False).returncode == 0

    def get_file(self, src: str, dst: Path) -> bool:
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        return _dk("cp", f"{self.name}:{src}", str(dst), check=False).returncode == 0

    def popen(self, argv: list[str], env: dict | None = None, user: str = AGENT_USER, workdir: str = APP,
              stdin: str | None = None):
        """stdin: text the command reads on its stdin (written, then closed); None: an empty stdin."""
        from ..agents.base import feed_stdin
        exe = docker()
        names, denv = env_args(env)
        proc = subprocess.Popen([exe, "exec", "-i", "-u", user, "-w", workdir, *names, self.name, *argv],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace", bufsize=1, env=denv)
        feed_stdin(proc, stdin)
        return proc

    def memory_peak(self) -> int | None:
        r = self.sh("cat /sys/fs/cgroup/memory.peak 2>/dev/null || cat /sys/fs/cgroup/memory/memory.max_usage_in_bytes",
                    user="root", timeout=30)
        try:
            return int(r.stdout.strip().splitlines()[0])
        except (ValueError, IndexError):
            return None

    def remove(self) -> None:
        if self.alive:
            _dk("rm", "-f", self.name, check=False)
            self.alive = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.remove()


def prepare(box: Box, task: Path) -> dict:
    """The task's own files in /app, Form Studio's configuration in the agent's home, and the isolation proof: no
    reference model, spec, grader, tests/ or solution/ anywhere in the container (H6)."""
    with tempfile.TemporaryDirectory() as d:
        for f in task_files(task):
            shutil.copy2(f, Path(d) / f.name)
        box.put(Path(d), APP)
    box.put_text(STUDIO_TOML, f"{HOME}/studio.toml")
    box.sh(f"mkdir -p {HOME}/form-data {HOME}/bench", timeout=60)
    return isolation(box)


ISOLATION_SCRIPT = (
    "find / \\( -path /proc -o -path /sys -o -path /dev \\) -prune -o "
    "\\( -iname 'reference*.FCStd' -o -name spec.json -o -name param_check.py -o -name run_scorer.py "
    "-o -path /tests -o -path /solution -o -path /opt/grader \\) -print 2>/dev/null")


def isolation(box: Box) -> dict:
    """What a search of the whole container finds of the benchmark's held-back files: must be nothing."""
    r = box.sh(ISOLATION_SCRIPT, user="root", timeout=300)
    found = [x for x in r.stdout.splitlines() if x.strip()]
    return {"search": ISOLATION_SCRIPT, "found": found, "clean": not found}


def answer_command(script: str = f"{APP}/answer.py") -> str:
    return f'{FREECADCMD} -c "import runpy; runpy.run_path(\'{script}\', run_name=\'__main__\')"'


def clean_rerun(image: str, task: Path, app_dir: Path, out: Path, timeout: float = 900) -> dict:
    """H9: answer.py alone (with the task's own files) in a fresh container, run with FreeCAD's command line; the
    files it writes are what gets scored."""
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    (out / "app").mkdir(parents=True)
    script = Path(app_dir) / "answer.py"
    if not script.is_file():
        (out / "build.log").write_text("no answer.py\n", encoding="utf-8")
        return {"ran": False, "reason": "no answer.py"}
    with Box(image) as box:
        prepare(box, task)
        box.put(script, APP)
        t0 = time.time()
        try:
            r = box.sh(f"timeout --kill-after=30 {int(timeout)} {answer_command()}", timeout=timeout + 120,
                       env=FORM_ENV)
            rc, log = r.returncode, (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            rc, log = 124, "timed out\n"
        box.get(APP, out / "app")
    (out / "build.log").write_text(log, encoding="utf-8")
    made = sorted(p.name for p in (out / "app").glob("*.FCStd"))
    return {"ran": True, "exit": rc, "seconds": round(time.time() - t0, 1), "made": made}
