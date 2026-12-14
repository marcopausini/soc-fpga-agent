"""Identifiers of new items and nodes (ADA.R7).

Six characters from `A`-`Z` and `2`-`9`, drawn by a generator seeded with the run's seed, unused in the files that the
configuration's `namespace` names, in the `syr` agent's namespace files (`reserved.yaml`, `keymap.yaml`), in the agent's
own files and, in a project run, on the configured base branch and on the open run branches that the configuration
names. The identifier encodes no kind, place or order. The keymap keeps one identifier per key across reruns.

Provenance: the trial's `ids.py` (random `secrets` draw, used identifiers read from files) is replaced: the draw is
seeded (ADA.R6, byte-identical reruns) and the namespace is read from the configuration and from Git branches. The
`syr` agent's `ids.py` is not imported (its package is a separate project); the namespace rule it states (SYRA.R183)
is followed here. Sources that name no file are not an error.
"""
import fnmatch
import random
import re
import subprocess
from pathlib import Path

import yaml

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ23456789"
PATTERN = re.compile(r"\b[A-Z2-9]{6}\b")


def ids_in_text(text):
    return set(PATTERN.findall(text))


def git(project, *args):
    return subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True)


def branch_files(project, branch, globs):
    """{path: text} of the files of `branch` that match one of `globs` (read with git, never checked out)."""
    r = git(project, "ls-tree", "-r", "--name-only", branch)
    if r.returncode != 0:
        return {}
    out = {}
    for path in r.stdout.splitlines():
        if any(fnmatch.fnmatch(path, g) for g in globs):
            c = git(project, "show", f"{branch}:{path}")
            if c.returncode == 0:
                out[path] = c.stdout
    return out


def used_ids(project, namespace_globs, own_globs=(), branches=(), run_branch_check=True):
    """{identifier: [where]} over the working files that match the globs (the configuration's `namespace` files, the `syr`
    agent's namespace files among them, and the agent's own files) and over the files of each branch named."""
    project = Path(project)
    found = {}
    globs = list(namespace_globs) + list(own_globs)
    for g in globs:
        for f in sorted(project.glob(g)):
            if f.is_file():
                for i in ids_in_text(f.read_text(encoding="utf-8", errors="replace")):
                    found.setdefault(i, []).append(f.relative_to(project).as_posix())
    if run_branch_check:
        for b in branches:
            for path, text in sorted(branch_files(project, b, globs).items()):
                for i in ids_in_text(text):
                    found.setdefault(i, []).append(f"{b}:{path}")
    return found


class Drawer:
    """Draws identifiers in a fixed sequence for a seed, skipping those in `used`."""

    def __init__(self, seed, used):
        self.rng = random.Random(f"archdef-ids-{seed}")
        self.used = set(used)

    def draw(self):
        while True:
            i = "".join(self.rng.choice(ALPHABET) for _ in range(6))
            if i not in self.used:
                self.used.add(i)
                return i


class Ids:
    """`get(key)` gives the key's identifier, drawn once and kept in the keymap across reruns."""

    def __init__(self, keymap_path, seed, used):
        self.path = Path(keymap_path)
        self.keymap = {}
        if self.path.is_file():
            self.keymap = {str(k): str(v) for k, v in (yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}).items()}
        self.drawer = Drawer(seed, set(used) | set(self.keymap.values()))

    def get(self, key):
        key = str(key)
        if key not in self.keymap:
            self.keymap[key] = self.drawer.draw()
        return self.keymap[key]

    def dump(self):
        return yaml.safe_dump(self.keymap, sort_keys=True, allow_unicode=True)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.dump(), encoding="utf-8")


def refused_on_branches(project, identifier, namespace_globs, branches):
    """The branches on which `identifier` is already taken (ADA.R7: an identifier taken on another configured run branch is
    refused)."""
    return [w.split(":", 1)[0] for w in used_ids(project, namespace_globs, (), branches).get(identifier, []) if ":" in w]
