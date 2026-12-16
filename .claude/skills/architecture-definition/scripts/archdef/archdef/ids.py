"""Identifiers of new items and nodes (ADA.R7): the one identifier script at every level (AD §7).

Six characters from `A`-`Z` and `2`-`9`, drawn by a pseudo-random generator seeded with the run's seed, unused in:
- the files that the configuration's `namespace.files` names (paths relative to the project);
- the `syr` agent's namespace files, `reserved.yaml` and `keymap.yaml`, as `namespace.syr` names them (default
  `syr/stated/reserved.yaml`);
- the agent's own files: the graph files and tree additions of the thread, every file under the folders of the
  configured layout that hold its records (`layout.Layout.own_paths`), the approved product-tree file;
- in a project run, the same files on the configured base branch (`git.base`) and on each open run branch the
  configuration names (`namespace.open_runs`, WI-031's run branch), read by `git show <branch>:<path>`, never
  checked out.

The configuration's `namespace` is read here as `{files, syr, open_runs}` (specification §2.4 names the three; the
schema of the configuration is part 2 of I3a).

An identifier is any six-character word of that alphabet in a file's text, a wider reading than the `id` fields: an
identifier that only looks taken is skipped, never one in use drawn.

Provenance: `trial/ids.py` (alphabet, pattern, a directory read whole), changed: the drawer is seeded (the trial drew
with `secrets`, which ADA.R6 and ADA.R7 forbid) and its sequence fixed per seed, as `.claude/skills/requirements-engineer/scripts/syr/syr/ids.py` does
(`Drawer`, read, not imported); the namespace of ADA.R7 in place of the trial's paths on the command line; the
branches read.
"""
import random
import re
import subprocess
from pathlib import Path

from archdef.common import Refused

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ23456789"
WORD = re.compile(r"(?<![A-Za-z0-9])[A-Z2-9]{6}(?![A-Za-z0-9])")
SYR_NAMESPACE = ("syr/stated/reserved.yaml", "syr/stated/keymap.yaml")


def ids_in_text(text):
    return set(WORD.findall(text or ""))


def own_paths(cfg):
    """The project paths of the namespace of ADA.R7, in a fixed order (files and folders)."""
    th = (cfg.get("thread") or {}).get("name")
    ns = cfg.get("namespace") or {}
    out = list(ns.get("files") or [])
    out += list(ns.get("syr") or SYR_NAMESPACE)
    if cfg.get("tree"):
        out.append(cfg["tree"])
    if th:
        from archdef.layout import Layout
        out += Layout(cfg).own_paths()
    return list(dict.fromkeys(out))


def _files(root, rel):
    p = Path(root) / rel
    if p.is_dir():
        return sorted(f for f in p.rglob("*") if f.is_file() and f.suffix in (".yaml", ".yml", ".md", ".json"))
    return [p] if p.is_file() else []


def used_in_work_tree(root, cfg):
    """{identifier: [where]} of the working files of the project."""
    found = {}
    for rel in own_paths(cfg):
        for f in _files(root, rel):
            for i in ids_in_text(f.read_text(encoding="utf-8", errors="replace")):
                found.setdefault(i, []).append(str(f.relative_to(root)))
    return found


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.returncode, r.stdout


def branch_files(root, branch, rels):
    """The files of `rels` (files or folders) on a branch: [path]. A branch that does not exist is refused (exit 1):
    a configured branch that cannot be read would let a taken identifier through."""
    code, _ = git(root, "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}")
    if code != 0:
        raise Refused(f"the configured branch {branch} cannot be read in {root}")
    code, out = git(root, "ls-tree", "-r", "--name-only", branch, "--", *rels)
    return [x for x in out.splitlines() if x.strip()]


def used_on_branches(root, cfg):
    """{identifier: [branch:path]} on the base branch and the open run branches of the configuration."""
    g = cfg.get("git") or {}
    runs = (cfg.get("namespace") or {}).get("open_runs") or []
    branches = [b for b in [g.get("base"), *runs] if b]
    found, rels = {}, own_paths(cfg)
    for b in dict.fromkeys(branches):
        for rel in branch_files(root, b, rels):
            code, text = git(root, "show", f"{b}:{rel}")
            if code == 0:
                for i in ids_in_text(text):
                    found.setdefault(i, []).append(f"{b}:{rel}")
    return found


def namespace(root, cfg, project_run=True):
    """{identifier: [where]}: the namespace of ADA.R7 (the branches only in a project run)."""
    found = used_in_work_tree(root, cfg)
    if project_run:
        for i, w in used_on_branches(root, cfg).items():
            found.setdefault(i, []).extend(w)
    return found


class Drawer:
    """Draws identifiers in a fixed sequence for a seed, skipping those taken (ADA.R6, ADA.R7)."""

    def __init__(self, seed, taken=()):
        self.rng = random.Random(f"archdef-ids-{seed}")
        self.taken = set(taken)

    def draw(self):
        while True:
            i = "".join(self.rng.choice(ALPHABET) for _ in range(6))
            if i not in self.taken:
                self.taken.add(i)
                return i

    def take(self, n):
        return [self.draw() for _ in range(n)]
