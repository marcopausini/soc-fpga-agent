"""The write guard (ADA.R4, ADA.R5) and the file-write trace.

Every file the capability writes goes through `Store.write(rel, text)`: `rel` is a path relative to the project; the
file is written under the project, or under `--out` with the same relative path. A path outside the configured
layout is refused with exit 1, and so is, before that, a path that the `syr` agent writes, the approved
product-tree file, a file of the pinned copy of the existing design or a file of `sources/` (ADA.R5). Each write is
recorded (`Store.trace`: path and SHA-256), the file-write trace of ADE14.

Allowed paths: the files of the configured layout of the thread (`layout.Layout.patterns`; the keys and their
defaults, the tree of specification §2.3, in `archdef/layout.py`), and `<spec>/{spec.yaml, spec.trace.yaml}` for each
module of the configuration (`spec` with `{module}`).
The run folders under the call-records folder and the explorer's page are written by part 2 (REUSE.md).

New: the trial wrote where its arguments said.
"""
import fnmatch
import re
from pathlib import Path, PurePosixPath

from archdef.common import Refused, sha256_text, write_atomic
from archdef.layout import Layout


def allowed_patterns(cfg):
    pats = Layout(cfg).patterns()
    spec = cfg.get("spec")
    if spec:
        for mod in (cfg.get("thread") or {}).get("modules") or []:
            d = spec.replace("{module}", mod.get("key") or "")
            pats.append(re.escape(d.rstrip("/")) + r"/spec(\.trace)?\.yaml")
    return [re.compile("^" + p + "$") for p in pats]


def forbidden(cfg, rel):
    """The reason ADA.R5 refuses a path, or None."""
    own = set(Layout(cfg).graphs())
    if rel == cfg.get("tree"):
        return "the approved product-tree file"
    if rel.startswith("syr/") and rel not in own:
        return "a file the syr agent writes"
    copy = (cfg.get("existing") or {}).get("copy")
    if copy and (rel == copy.rstrip("/") or rel.startswith(copy.rstrip("/") + "/")):
        return "a file of the pinned copy of the existing design"
    if rel == "sources" or rel.startswith("sources/"):
        return "a file of sources/"
    for g in (cfg.get("namespace") or {}).get("syr") or []:
        if fnmatch.fnmatch(rel, g):
            return "a namespace file of the syr agent"
    return None


def normal(rel):
    p = PurePosixPath(str(rel).replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts:
        raise Refused(f"refused write: {rel} is not a path inside the project")
    return str(p)


class Store:
    def __init__(self, project, cfg, out=None):
        self.project = Path(project)
        self.cfg = cfg
        self.out = Path(out) if out else None
        self.patterns = allowed_patterns(cfg)
        self.trace = []   # [(rel, sha256)]

    @property
    def root(self):
        return self.out or self.project

    def check(self, rel):
        rel = normal(rel)
        why = forbidden(self.cfg, rel)
        if why:
            raise Refused(f"refused write: {rel} is {why} (ADA.R5)")
        if not any(p.match(rel) for p in self.patterns):
            raise Refused(f"refused write: {rel} is outside the files of the configured layout (ADA.R4)")
        return rel

    def write(self, rel, text):
        rel = self.check(rel)
        p = self.root / rel
        write_atomic(p, text)
        self.trace.append((rel, sha256_text(text)))
        return p

    def read(self, rel):
        """A project file: under `--out` where written there, else in the project."""
        for base in ([self.out] if self.out else []) + [self.project]:
            p = base / rel
            if p.is_file():
                return p.read_text(encoding="utf-8")
        return None
