"""The write guard (ADA.R4, ADA.R5) and the file-write trace.

Every file the capability writes goes through `Store.write(rel, text)`: `rel` is a path relative to the project; the
file is written under the project, or under `--out` with the same relative path. A path outside the tree of
specification §2.3 is refused with exit 1, and so is, before that, a path that the `syr` agent writes, the approved
product-tree file, a file of the pinned copy of the existing design or a file of `sources/` (ADA.R5). Each write is
recorded (`Store.trace`: path and SHA-256), the file-write trace of ADE14.

Allowed paths (§2.3), for the thread `<t>` of the configuration:
  architecture/<t>/inputs/**                          the input form, with the SHA-256 of each SYR file read
  architecture/<t>/placement/{pieces.yaml, sample.yaml, sample-reading.md}
  architecture/<t>/issues.md
  architecture/<t>/ledgers/{design-statements.yaml, placed-outcomes.yaml, applied-<gate>.yaml}
  architecture/<t>/requests/<unit>.yaml, rulings/<level>.yaml, check/failures.yaml
  architecture/<t>/views/<view>.md, ral/<module>.md, swc/<component>.md
  architecture/<t>/gate/<gate>-{doubts,lead,sample}.yaml, gate/<gate>.html (the explorer's page), answers/<gate>.md,
  answers/g1-proposals.md
  architecture/<t>/compare/**
  syr/graph/<t>-{system,pl,ps,tree}.yaml
  <spec>/{spec.yaml, spec.trace.yaml} for each module of the configuration (`spec` with `{module}`)
The run folders under the call-records folder and the explorer's page are written by part 2 (REUSE.md).

New: the trial wrote where its arguments said.
"""
import fnmatch
import re
from pathlib import Path, PurePosixPath

from archdef.common import Refused, sha256_text, write_atomic

SEG = r"[A-Za-z0-9_.-]+"


def allowed_patterns(cfg):
    th = re.escape((cfg.get("thread") or {}).get("name") or "")
    a = f"architecture/{th}/"
    pats = [
        a + r"inputs/(" + SEG + "/)*" + SEG,
        a + r"placement/(pieces\.yaml|sample\.yaml|sample-reading\.md)",
        a + r"issues\.md",
        a + r"ledgers/(design-statements\.yaml|placed-outcomes\.yaml|applied-" + SEG + r"\.yaml)",
        a + r"requests/" + SEG + r"\.yaml",
        a + r"rulings/(system|pl|ps)\.yaml",
        a + r"check/failures\.yaml",
        a + r"(views|ral|swc)/" + SEG + r"\.md",
        a + r"gate/" + SEG + r"-(doubts|lead|sample)\.yaml",
        a + r"gate/g[12]\.html",
        a + r"answers/" + SEG + r"\.md",
        a + r"compare/(" + SEG + "/)*" + SEG,
        rf"syr/graph/{th}-(system|pl|ps|tree)\.yaml",
    ]
    spec = cfg.get("spec")
    if spec:
        for mod in (cfg.get("thread") or {}).get("modules") or []:
            d = spec.replace("{module}", mod.get("key") or "")
            pats.append(re.escape(d.rstrip("/")) + r"/spec(\.trace)?\.yaml")
    return [re.compile("^" + p + "$") for p in pats]


def forbidden(cfg, rel):
    """The reason ADA.R5 refuses a path, or None."""
    th = (cfg.get("thread") or {}).get("name") or ""
    own = {f"syr/graph/{th}-{x}.yaml" for x in ("system", "pl", "ps", "tree")}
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
            raise Refused(f"refused write: {rel} is outside the files of specification §2.3 (ADA.R4)")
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
