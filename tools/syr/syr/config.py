"""Project configuration (specification §2.3) and the workspace a command reads and writes (§2.2).

SYRA.R5: the tools hold no project fact; every one is a field of `<project>/syr/config.yaml`.
SYRA.R6: when a command starts, the configuration is validated against its schema, the SHA-256 of each source the
command reads and the existence of each path; a failure is a stop with exit 1 before any call.
SYRA.R2: with `--out <folder>`, every write goes under the folder and the project is only read; the files that a
run appends to (the issues file new issues go to, `rulings.yaml`) are copied there before their first change.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import jsonschema

from syr.common import PKG, Refused, load_yaml, sha256_file

CONFIG = "syr/config.yaml"


def schema(name):
    return json.loads((PKG / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def schema_errors(data, name):
    """Messages of the schema `name` on `data`, each with the path of the field, in a stable order."""
    v = jsonschema.Draft202012Validator(schema(name))
    out = []
    for e in sorted(v.iter_errors(data), key=lambda e: (list(map(str, e.absolute_path)), e.message)):
        where = ".".join(map(str, e.absolute_path)) or "(root)"
        if e.validator == "required":
            m = re.search(r"'([^']+)' is a required property", e.message)
            if m:
                where = ".".join([*map(str, e.absolute_path), m.group(1)])
        out.append((where, e.message, e))
    return out


class Workspace:
    """The project read, and the folder written: the project itself, or the folder of `--out`."""

    def __init__(self, project, out=None):
        self.project = Path(project).resolve()
        self.out = Path(out).resolve() if out else None

    @property
    def root(self):
        return self.out or self.project

    def read(self, rel):
        """The path to read: the copy under `--out` once a run has written one, else the project's file."""
        rel = Path(rel)
        if self.out and (self.out / rel).exists():
            return self.out / rel
        return self.project / rel

    def write(self, rel, copy=False):
        """The path to write; copy=True copies the project's file there first (a file a run appends to)."""
        rel = Path(rel)
        dst = self.root / rel
        if copy and self.out and not dst.exists() and (self.project / rel).exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.project / rel, dst)
        return dst

    def syr(self, *parts):
        return Path("syr", *parts)


class Config(dict):
    @property
    def bounds_run(self):
        return self["bounds"]["run"]

    def call_bound(self, call_key):
        return (self["bounds"].get("call") or {}).get(call_key)

    def issue_files(self):
        return self["issues"]["files"]

    def new_issues_path(self):
        return self["issues"]["new"]


def git_show(project, revision, path):
    r = subprocess.run(["git", "-C", str(project), "show", f"{revision}:{path}"], capture_output=True)
    if r.returncode:
        raise Refused(f"config: `{path}` not found at revision {revision}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def load(ws, reads=("source",)):
    """Validate and return the configuration (SYRA.R6); `reads` names what the command reads: `source`, `border`,
    `markdown` (the derived copies), or `all`."""
    path = ws.project / CONFIG
    if not path.is_file():
        raise Refused(f"config: {CONFIG} not found in {ws.project}")
    try:
        data = load_yaml(path)
    except Exception as e:  # noqa: BLE001
        raise Refused(f"config: {CONFIG} does not parse: {e}")
    if not isinstance(data, dict):
        raise Refused(f"config: {CONFIG} is not a mapping")
    errs = schema_errors(data, "config")
    if errs:
        raise Refused("config: " + "; ".join(f"field `{w}`: {m}" for w, m, _ in errs), [f"field `{w}`: {m}" for w, m, _ in errs])
    cfg = Config(data)
    fails = []
    for pat_field, pats in (("cite_patterns", cfg["cite_patterns"]), ("stub_pattern", [cfg["stub_pattern"]]),
                            ("issues.number_pattern", [cfg["issues"]["number_pattern"]])):
        for p in pats:
            try:
                re.compile(p)
            except re.error as e:
                fails.append(f"field `{pat_field}`: pattern {p!r} does not compile: {e}")
    for kind, t in cfg["tables"].items():
        for k, p in t.items():
            try:
                re.compile(p)
            except re.error as e:
                fails.append(f"field `tables.{kind}.{k}`: pattern {p!r} does not compile: {e}")
    every = "all" in reads
    paths = [("source.file", cfg["source"]["file"]), ("tree", cfg["tree"]), ("lists", cfg["lists"]), ("areas", cfg["areas"])]
    paths += [(f"issues.files.{i}.path", f["path"]) for i, f in enumerate(cfg["issues"]["files"])]
    if cfg["issues"]["new"] not in [f["path"] for f in cfg["issues"]["files"]]:
        fails.append("field `issues.new`: not the path of one of `issues.files`")
    for k, (field, rel) in enumerate(paths):
        if not ws.read(rel).exists():
            fails.append(f"field `{field}`: path {rel} does not exist")
    for ch, es in (cfg.get("earlier_sets") or {}).items():
        if es.get("revision"):
            r = subprocess.run(["git", "-C", str(ws.project), "cat-file", "-e", f"{es['revision']}:{es['path']}"], capture_output=True)
            if r.returncode:
                fails.append(f"field `earlier_sets.{ch}.path`: {es['path']} not found at revision {es['revision']}")
        elif not (ws.project / es["path"]).exists():
            fails.append(f"field `earlier_sets.{ch}.path`: path {es['path']} does not exist")
    src = ws.project / cfg["source"]["file"]
    if ("source" in reads or every) and src.is_file() and sha256_file(src) != cfg["source"]["sha256"]:
        fails.append(f"field `source.sha256`: SHA-256 of {cfg['source']['file']} differs from the configured one")
    b = cfg.get("border")
    if b:
        if b["guide"] not in b["documents"]:
            fails.append("field `border.guide`: not a key of `border.documents`")
        for key in b["selection"]:
            if key not in b["documents"]:
                fails.append(f"field `border.selection.{key}`: not a key of `border.documents`")
        for key, d in b["documents"].items():
            f = ws.project / d["file"]
            if not f.is_file():
                fails.append(f"field `border.documents.{key}.file`: path {d['file']} does not exist")
            elif ("border" in reads or every) and sha256_file(f) != d["sha256"]:
                fails.append(f"field `border.documents.{key}.sha256`: SHA-256 of {d['file']} differs from the configured one")
        der = b.get("derived")
        if der and not (ws.project / der["folder"]).is_dir():
            fails.append(f"field `border.derived.folder`: path {der['folder']} does not exist")
    elif "border" in reads:
        fails.append("field `border`: missing; the border commands need it")
    if fails:
        raise Refused("config: " + "; ".join(fails), fails)
    return cfg
