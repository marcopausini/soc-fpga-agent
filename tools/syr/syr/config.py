"""Project configuration `<project>/syr/config.yaml` (specification §2.3).

SYRA.R73: the fields of §2.3, held by `schemas/config.schema.json`. SYRA.R5: the tools hold no project fact.
SYRA.R6: when a command starts, the configuration is validated against its schema, the SHA-256 of the source and the
existence of each path; a failure stops the command with exit 1 before any call, each failure naming its field.
SYRA.R102: for `syr areas`, `syr answers functional-area-gate` and `syr config --check`, a missing `areas` path is
information. SYRA.R100: the call-records folder outside the project's Git work tree (checked in `cli`, through
`gitops`, before any write).

The configuration is read through the store, so that under `--out` a configuration in the folder is read first
(SYRA.R218).

Existence, as built (each a reading of SYRA.R6 named in the report of I2a):
- a graph file of `graph` that the import has not yet written is no failure (§2.3 `graph`);
- the file new issues go to may be absent: the driver writes it; the other issues files must exist;
- `earlier.replace` and `earlier.graphs` files may be absent: the import or the last unit of a chapter removes
  them (SYRA.R170, SYRA.R173), after which every command still starts; `earlier.findings` and `earlier.rulings`
  are checked by `syr import` only, the command that reads them;
- the `adopt` files may be absent: the import adopts only an existing passage index or graph file (SYRA.R108,
  SYRA.R114), and the import removes the adopted graph file when `earlier.replace` names it (SYRA.R170);
- the `calls` folder must exist (the lock and the run folders are written in it).
"""
import re
from pathlib import Path

from syr.common import Refused, sha256_bytes
from syr.forms import schema_errors

CONFIG = "syr/config.yaml"
GRAPH_DIR = "syr/graph/"
KINDS = ("split", "reconcile", "propose", "corrective", "areas", "areas-corrective")
RUN_KINDS = ("split", "reconcile", "propose", "areas")
AREAS_INFO = ("config", "areas", "answers functional-area-gate")  # SYRA.R102


class Config(dict):
    """The validated configuration; `info` holds the information lines of the validation (SYRA.R102)."""

    def __init__(self, data, project):
        super().__init__(data)
        self.project = Path(project)
        self.info = []

    # calls (§2.3 `model`, `effort`, `bounds`; SYRA-38)
    def model(self, kind):
        return self["model"][kind]

    def effort(self, kind):
        return self["effort"][kind]

    def call_bound(self, kind):
        """The call bound of a call kind, or None: a call without a bound is capped by its run bound only."""
        return (self["bounds"].get("call") or {}).get(kind)

    def run_bound(self, command):
        return self["bounds"]["run"][command]

    # paths
    @property
    def calls_dir(self):
        """The call-records folder, resolved against the project folder when relative."""
        p = Path(self["calls"])
        return (p if p.is_absolute() else self.project / p).resolve()

    def area_files(self):
        """{area id: graph file}, `none` included, in the configured order."""
        return dict(self["graph"]["areas"])

    def graph_files(self):
        """Every graph file of the agent, in a fixed order: the area files as configured, then the parameters file
        and the issue file. Never a glob (SYRA-17 b)."""
        g = self["graph"]
        return [*g["areas"].values(), g["parameters"], g["issues"]]

    def issue_files(self):
        return list(self["issues"]["files"])

    @property
    def new_issues(self):
        """The file new issues go to."""
        return self["issues"]["new"]


def _compile(fails, field, pattern, groups=0):
    try:
        rx = re.compile(pattern)
    except re.error as e:
        fails.append(f"field `{field}`: pattern {pattern!r} does not compile: {e}")
        return None
    if rx.groups < groups:
        fails.append(f"field `{field}`: pattern {pattern!r} has no group {groups}")
    return rx


def load(store, command="config"):
    """Validate and return the configuration (SYRA.R6). `command` is the command line's name, such as `split` or
    `answers functional-area-gate` (SYRA.R102). Raises `Refused` (exit 1) naming each failing field."""
    rel = CONFIG
    if not store.exists(rel):
        raise Refused(f"config: {CONFIG} not found in {store.project}")
    try:
        data = store.read_yaml(rel)
    except Exception as e:  # noqa: BLE001
        raise Refused(f"config: {CONFIG} does not parse: {e}")
    if not isinstance(data, dict):
        raise Refused(f"config: {CONFIG} is not a mapping")
    errs = schema_errors(data, "config")
    if errs:
        lines = [f"field `{w}`: {m}" for w, m in errs]
        raise Refused("config: " + "; ".join(lines), lines)
    cfg = Config(data, store.project)
    fails = []

    # patterns (§2.3)
    for kind, t in cfg["tables"].items():
        for k in ("id", "cite", "heading", "withdrawn", "open"):
            if k in t:
                _compile(fails, f"tables.{kind}.{k}", t[k])
        if "code_pattern" in t:
            _compile(fails, f"tables.{kind}.code_pattern", t["code_pattern"], groups=1)
    for i, p in enumerate(cfg["cite_patterns"]):
        _compile(fails, f"cite_patterns.{i}", p, groups=1)
    _compile(fails, "stub_pattern", cfg["stub_pattern"])
    _compile(fails, "config_item_pattern", cfg["config_item_pattern"])
    _compile(fails, "issues.number_pattern", cfg["issues"]["number_pattern"], groups=1)
    for i, f in enumerate(cfg["issues"]["files"]):
        if "cite" in f:
            _compile(fails, f"issues.files.{i}.cite", f["cite"])

    # issues files
    paths = [f["path"] for f in cfg["issues"]["files"]]
    if cfg.new_issues not in paths:
        fails.append("field `issues.new`: not the path of one of `issues.files`")
    for i, p in enumerate(paths):
        if p != cfg.new_issues and not store.exists(p):
            fails.append(f"field `issues.files.{i}.path`: path {p} does not exist")

    # graph files (SYRA-17 b): in syr/graph/, each once; a file not yet written is no failure
    seen = set()
    for field, p in [*((f"graph.areas.{a}", p) for a, p in cfg["graph"]["areas"].items()),
                     ("graph.parameters", cfg["graph"]["parameters"]), ("graph.issues", cfg["graph"]["issues"])]:
        if not p.startswith(GRAPH_DIR) or "/" in p[len(GRAPH_DIR):] or not p.endswith(".yaml"):
            fails.append(f"field `{field}`: {p} is not a YAML file of {GRAPH_DIR}")
        if p in seen:
            fails.append(f"field `{field}`: {p} named twice")
        seen.add(p)

    # paths that must exist
    must = [("source.file", cfg["source"]["file"]), ("tree", cfg["tree"])]
    if cfg.get("lists"):
        must.append(("lists", cfg["lists"]))
    earlier = cfg.get("earlier") or {}
    if command == "import":
        for i, f in enumerate(earlier.get("findings") or []):
            must += [(f"earlier.findings.{i}.files.{j}", p) for j, p in enumerate(f["files"])]
            must.append((f"earlier.findings.{i}.answers", f["answers"]))
        if earlier.get("rulings"):
            must.append(("earlier.rulings", earlier["rulings"]))
    for field, p in must:
        if not store.exists(p):
            fails.append(f"field `{field}`: path {p} does not exist")
    if not store.exists(cfg["areas"]):
        msg = f"field `areas`: path {cfg['areas']} does not exist"
        if command in AREAS_INFO:
            cfg.info.append(msg + " (information, SYRA.R102)")
        else:
            fails.append(msg)
    if not cfg.calls_dir.is_dir():
        fails.append(f"field `calls`: folder {cfg['calls']} does not exist")

    # the source's SHA-256
    src = cfg["source"]["file"]
    if store.exists(src) and sha256_bytes(store.read_bytes(src)) != cfg["source"]["sha256"]:
        fails.append(f"field `source.sha256`: SHA-256 of {src} differs from the configured one")

    if fails:
        raise Refused("config: " + "; ".join(fails), fails)
    return cfg
