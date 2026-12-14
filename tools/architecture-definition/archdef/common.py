"""Shared helpers: YAML in and out, hashes, and the writer that confines a command's writes (ADA.R4, ADA.R5)."""
import fnmatch
import hashlib
from pathlib import Path

import yaml


class Refused(Exception):
    """A write the capability must not make (ADA.R4, ADA.R5)."""


def load_yaml(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def dump_yaml(doc):
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


class Writer:
    """Every file a command writes goes through here. `root` is the project (or `--out` folder); `allowed` are glob
    patterns of paths relative to it (the tree of specification §2.3); `protected` are patterns that are never
    written (the files of the `syr` agent, the approved product-tree file, the pinned copy, `sources/`; ADA.R5).
    Writes are byte-deterministic (ADA.R6) and recorded in `trace` for the tests (ADE14, file-write trace)."""

    def __init__(self, root, allowed, protected=()):
        self.root = Path(root)
        self.allowed = list(allowed)
        self.protected = list(protected)
        self.trace = []

    def check(self, rel):
        rel = Path(rel).as_posix()
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise Refused(f"{rel}: outside the root")
        if any(fnmatch.fnmatch(rel, p) for p in self.protected):
            raise Refused(f"{rel}: a file the capability never writes (ADA.R5)")
        if not any(fnmatch.fnmatch(rel, p) for p in self.allowed):
            raise Refused(f"{rel}: not a file of the tree of specification 2.3 (ADA.R4)")
        return rel

    def write(self, rel, text):
        rel = self.check(rel)
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        self.trace.append(rel)
        return rel


def project_allowed(thread, spec_pattern="*/*/spec*.yaml"):
    """Patterns of the tree of specification 2.3 for one thread (explorer's page excluded: `archdef gate`, part 2)."""
    return [f"architecture/{thread}/*", f"architecture/{thread}/**/*", f"syr/graph/{thread}-system.yaml",
            f"syr/graph/{thread}-pl.yaml", f"syr/graph/{thread}-ps.yaml", f"syr/graph/{thread}-tree.yaml", spec_pattern]


DEFAULT_PROTECTED = ["syr/stated/*", "syr/areas/*", "syr/tree/*", "syr/issues.md", "syr/config.yaml", "sources/*",
                     "sources/**/*", "existing/*", "existing/**/*"]
