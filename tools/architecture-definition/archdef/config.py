"""The project configuration (specification §2.4) and the checks at the start of a command (ADA.R8 to ADA.R11).

  load(project, config=None)    the configuration at `config` (project-relative, `--config`; default
                                `layout.CONFIG`), validated against `schemas/config.schema.json` and its field
                                `layout` checked (`layout.errors`; exit 1 naming the field on a failure)
  Config(project, d, out)       accessors: model, effort, reply bound and time-out of a call kind, run bound of a
                                command, total bound, parallel
  check(cfg)                    ADA.R11 and ADA.R8: every configured path exists; the SHA-256 of each `SYR` file
                                the input adapter read is unchanged (the manifest `inputs/manifest.yaml`); the
                                call-records folder lies outside the Git work tree of the project. Returns the list
                                of failures; `require` raises them as one stop with exit 1, before any call or write.

Readings (named in REUSE.md):
- "the SHA-256 of each source and input file it reads" (ADA.R11): the files of `SYR` that the input adapter read,
  recorded with their SHA-256 in the manifest of the layout's `inputs` folder (ADA.R14, specification §2.3
  "inputs/ ... with the SHA-256 of each SYR file read"), and the files the configuration names with a `sha256`
  (`existing.sha256`, `regs_sha256`). `archdef inputs` itself re-reads the `SYR` files and does not compare them.
- A call kind with no entry takes the entry `default` of `model`, `effort` and `bounds.timeout`; a reply bound absent
  for a kind means no split by bound for it.

New: the trial's `runconfig.py` read a run configuration with no schema; the fields are those of §2.4.
"""
import hashlib
import subprocess
from pathlib import Path

from archdef import layout as LY
from archdef.common import Refused, load_yaml
from archdef.forms import schema_errors

COMMANDS = ("place", "run-system", "run-pl", "run-ps", "gate", "answers")
MAX_PARALLEL = 10


def path_of(project, config=None):
    """The configuration file: `config` relative to the project (`--config`), else `layout.CONFIG`."""
    return Path(project) / (config or LY.CONFIG)


def load(project, config=None):
    p = path_of(project, config)
    if not p.is_file():
        raise Refused(f"no configuration at {p} (ADA.R9)")
    d = load_yaml(p) or {}
    errs = schema_errors(d, "config")
    if errs:
        raise Refused("configuration " + str(p) + " fails its schema (ADA.R11): " +
                      "; ".join(f"{'/'.join(map(str, w)) or '(top)'}: {m}" for w, _, m in errs[:10]))
    lerrs = LY.errors(d)
    if lerrs:
        raise Refused("configuration " + str(p) + ": the field layout is refused (ADA.R11): " + "; ".join(lerrs))
    if int(d.get("parallel", 1)) > MAX_PARALLEL:
        raise Refused(f"configuration: parallel {d['parallel']} is over {MAX_PARALLEL} (ADA.R26)")
    return d


class Config(dict):
    """The configuration with its accessors; `project` the project root, `out` the `--out` folder or None."""

    def __init__(self, project, d, out=None):
        super().__init__(d)
        self.project = Path(project)
        self.out = Path(out) if out else None

    @property
    def thread(self):
        return self["thread"]["name"]

    @property
    def evaluation(self):
        return self.out is not None

    def _per_kind(self, field, kind):
        v = self.get(field) or {}
        if isinstance(v, str):
            return v
        return v.get(kind, v.get("default"))

    def model(self, kind):
        return self._per_kind("model", kind)

    def effort(self, kind):
        return self._per_kind("effort", kind)

    def timeout(self, kind):
        t = (self.get("bounds") or {}).get("timeout") or {}
        return float(t.get(kind, t.get("default", 3600)))

    def reply_bound(self, kind):
        """{kind of item: largest number} of a call kind, or {} (ADA.R21)."""
        return dict(((self.get("bounds") or {}).get("reply") or {}).get(kind) or {})

    def run_bound(self, command):
        return int(((self.get("bounds") or {}).get("run") or {}).get(command) or 0) or None

    def total_bound(self):
        b = self.get("bounds") or {}
        return int(b.get("total") or 0) or None, int(b.get("spent_before") or 0)

    @property
    def parallel(self):
        return int(self.get("parallel") or 1)

    def calls_dir(self):
        c = Path(self["calls"])
        return c if c.is_absolute() else (self.project / c).resolve()


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git_toplevel(path):
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    r = subprocess.run(["git", "-C", str(p), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 else None


def configured_paths(cfg):
    """[(field, relative path)] of every path the configuration names that must exist."""
    out = [("tree", cfg.get("tree")), ("regs", cfg.get("regs")), ("plm_schema", cfg.get("plm_schema"))]
    ex = cfg.get("existing") or {}
    if ex.get("copy"):
        out.append(("existing.copy", ex["copy"]))
    if ex.get("selection"):
        out.append(("existing.selection", ex["selection"]))
    for i, f in enumerate((cfg.get("namespace") or {}).get("files") or []):
        out.append((f"namespace.files[{i}]", f))
    for i, f in enumerate(cfg.get("issues") or []):
        out.append((f"issues[{i}]", f))
    syr = cfg.get("syr") or {}
    for k, v in sorted((syr.get("files") or {}).items()):
        for j, f in enumerate(v if isinstance(v, list) else [v]):
            out.append((f"syr.files.{k}[{j}]", f))
    for i, f in enumerate(syr.get("answers") or []):
        out.append((f"syr.answers[{i}]", f))
    for k, v in sorted((cfg.get("stand_in") or {}).items()):
        out.append((f"stand_in.{k}", v))
    return [(k, v) for k, v in out if v]


def check(cfg):
    """-> [failure] of ADA.R11 and ADA.R8."""
    fails = []
    root = cfg.project
    for field, rel in configured_paths(cfg):
        if not (root / rel).exists():
            fails.append(f"{field}: path {rel} does not exist")
    ex = cfg.get("existing") or {}
    if ex.get("layout") and cfg.get("spec"):        # ADA.R65 compares the generated specification with the existing one
        probe = "M0DULE"
        gen = Path(str(cfg["spec"]).replace("{module}", probe)) / "spec.yaml"
        if Path(str(ex["layout"]).replace("{module}", probe)) == gen:
            fails.append(f"existing.layout: {ex['layout']} is the path of the generated specification (field `spec`, "
                         f"{cfg['spec']}): `generate` would overwrite the existing module specification that the "
                         "comparison reads (ADA.R65); name the existing specification at another path")
    for field, (rel, sha) in (("existing.sha256", ((cfg.get("existing") or {}).get("copy"), (cfg.get("existing") or {}).get("sha256"))),):
        if rel and sha and (root / rel).is_file() and sha256_file(root / rel) != sha:
            fails.append(f"{field}: the SHA-256 of {rel} changed")
    mrel = LY.Layout(cfg).manifest()
    man = root / mrel
    if cfg.out is not None and (cfg.out / mrel).is_file():
        man = cfg.out / mrel
    if man.is_file():
        for rel, sha in ((load_yaml(man) or {}).get("read") or {}).items():
            p = root / rel
            if not p.is_file():
                fails.append(f"input {rel}: read by the input adapter, now missing")
            elif sha256_file(p) != sha:
                fails.append(f"input {rel}: its SHA-256 changed since the input adapter read it (run archdef inputs)")
    calls = cfg.calls_dir()
    top = git_toplevel(root)
    if top is not None:
        try:
            calls.resolve().relative_to(top)
            fails.append(f"calls: the call-records folder {calls} lies inside the Git work tree {top} (ADA.R8)")
        except ValueError:
            pass
    if cfg.out is not None:
        otop = git_toplevel(cfg.out)
        if otop is not None:
            fails.append(f"--out {cfg.out}: lies inside the Git work tree {otop}; a disposable copy is outside every "
                         "repository")
    return fails


def require(project, out=None, config=None):
    """Load and check; raise `Refused` (exit 1) before any call or write on a failure."""
    cfg = Config(project, load(project, config), out)
    fails = check(cfg)
    if fails:
        raise Refused("configuration check failed (ADA.R11, ADA.R8):\n  " + "\n  ".join(fails))
    return cfg
