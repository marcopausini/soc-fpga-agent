"""Layer models (specification §2, §3 rule 2): one JSON file per activity, built from its work products only.

A layer is written to `<project>/.projections/layers/<nn>-<name>.json`. Layer 1, the skeleton, is built from the
system context and product tree file of `SYR`; its anchors are the identifiers of that file.
"""
import json
import subprocess
from pathlib import Path

import yaml

LAYER_DIR = ".projections/layers"


class Stop(Exception):
    """An error that stops the command, with its message."""


def revision(project, rel):
    """'<short hash> <date>' of the last commit that changed `rel`, with a mark when the file has uncommitted changes."""
    git = ["git", "-C", str(project)]
    rev = subprocess.run(git + ["log", "-1", "--format=%h %cs", "--", rel], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(git + ["status", "--porcelain", "--", rel], capture_output=True, text=True).stdout.strip()
    return (rev or "uncommitted") + (" (with uncommitted changes)" if dirty and rev else "")


def config(project):
    p = Path(project) / "syr/config.yaml"
    if not p.is_file():
        raise Stop(f"{p} does not exist")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def context_layer(project):
    """Layer 1, the skeleton: the approved items of the system context and product tree file, with its documents
    and exclusions. Nothing is added that the file does not hold."""
    project = Path(project)
    rel = config(project).get("tree")
    if not rel:
        raise Stop("syr/config.yaml names no `tree`")
    path = project / rel
    if not path.is_file():
        raise Stop(f"{rel} does not exist")
    tree = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = [i for i in tree.get("items") or [] if i.get("status") in (None, "approved")]
    return {
        "layer": 1,
        "name": "System context",
        "process": "SYR",
        "activity": "System context definition",
        "built_from": {rel: revision(project, rel)},
        "views": [{"id": "context", "name": "Context view"}, {"id": "first-level", "name": "First-level white-box view"}],
        "items": items,
        "documents": tree.get("documents") or {},
        "exclusions": tree.get("exclusions") or [],
    }


BUILDERS = {"context": (1, "system-context", context_layer)}


def layer_path(project, key):
    n, name, _ = BUILDERS[key]
    return Path(project) / LAYER_DIR / f"{n:02d}-{name}.json"


def dumps(layer):
    return json.dumps(layer, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def write(project, key):
    layer = BUILDERS[key][2](project)
    p = layer_path(project, key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dumps(layer), encoding="utf-8")
    return p, layer


def read_all(project):
    d = Path(project) / LAYER_DIR
    out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        out.append((p, json.loads(p.read_text(encoding="utf-8"))))
    return out
