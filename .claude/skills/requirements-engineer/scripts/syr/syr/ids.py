"""Identifiers of new items and nodes (SYRA.R183) and the seeding of `reserved.yaml` from Git history (SYRA.R206).

SYRA.R183: six characters from `A`–`Z` and `2`–`9`, drawn by a pseudo-random generator seeded with the run's seed,
unused in the passage index, the graph files, `reserved.yaml`, the product-tree file (every item, SYRA.R204) and the
files the configuration's `namespace` names, read in the working files and, except under `--out` in a folder that is
no Git work tree, on the configured base branch; kept for the same key across reruns of the run through the run
folder's `keymap.yaml`. An identifier encodes no kind, place or order.

Provenance: `ids.py` at tag `wi-019-final` (drawer and keymap); the namespace read anew (the configured graph files,
never a glob; every `id` field at any depth; the base branch).
"""
import random
from pathlib import Path

from syr import gitops
from syr.common import dump_yaml, load_yaml, write
from syr.forms import ID_PATTERN, ids_in
from syr.store import glob_match

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ23456789"
PASSAGES = "syr/stated/passages.yaml"
RESERVED = "syr/stated/reserved.yaml"


def namespace_files(store):
    """The paths whose identifiers a new identifier avoids, in a fixed order: the passage index, the configured
    graph files, `reserved.yaml`, the product-tree file, then the `namespace` globs."""
    cfg = store.cfg
    fixed = [PASSAGES, *store.graph_files(), RESERVED, cfg["tree"]]
    return fixed, list(cfg.get("namespace") or [])


def _ids_of_bytes(b):
    try:
        d = load_yaml(b.decode("utf-8"), text=True)
    except Exception:  # noqa: BLE001 - a file that does not parse holds no identifier the check can read
        return set()
    return set(ids_in(d))


def used_ids(store):
    """{identifier: [where]} over the namespace of SYRA.R183: working files (with `--out` over the project), and the
    base branch where `store.reads_base`."""
    fixed, globs = namespace_files(store)
    found = {}

    def add(ids, where):
        for i in ids:
            found.setdefault(i, []).append(where)

    work = list(fixed)
    for g in globs:
        work += [p for p in store.glob(g) if p not in work]
    for rel in work:
        if store.exists(rel):
            add(_ids_of_bytes(store.read_bytes(rel)), rel)
    if store.reads_base:
        base = store.cfg["git"]["base"]
        files = list(fixed)
        for g in globs:
            files += [p for p in store.glob_base(g) if p not in files]
        for rel in files:
            b = store.read_base(rel)
            if b is not None:
                add(_ids_of_bytes(b), f"{base}:{rel}")
    return found


class Drawer:
    """Draws identifiers in a fixed sequence for a seed, skipping those in `used`."""

    def __init__(self, seed, used):
        self.rng = random.Random(f"syr-ids-{seed}")
        self.used = set(used)

    def draw(self):
        while True:
            i = "".join(self.rng.choice(ALPHABET) for _ in range(6))
            if i not in self.used:
                self.used.add(i)
                return i


class Ids:
    """The identifiers of one run folder: `ids.get(key)` gives the key's identifier, drawn once and kept in
    `<run folder>/keymap.yaml` across reruns (SYRA.R183). Keys are strings chosen by the caller, unique in the run
    folder (for example `<call>/<key of the reply>`)."""

    def __init__(self, run_folder, seed, used):
        self.path = Path(run_folder) / "keymap.yaml"
        self.keymap = load_keymap(self.path)
        self.drawer = Drawer(seed, set(used) | set(self.keymap.values()))

    def get(self, key):
        key = str(key)
        if key not in self.keymap:
            self.keymap[key] = self.drawer.draw()
            self.save()
        return self.keymap[key]

    def assign(self, keys):
        """Identifiers for keys, in the order given: {key: identifier}."""
        return {str(k): self.get(k) for k in keys}

    def save(self):
        write(self.path, dump_yaml(self.keymap))


def new_ids(store, run_folder, seed):
    """The `Ids` of a run folder over the namespace read now (SYRA.R183)."""
    return Ids(run_folder, seed, used_ids(store))


def load_keymap(path):
    p = Path(path)
    if not p.is_file():
        return {}
    d = load_yaml(p) or {}
    return {str(k): str(v) for k, v in d.items()}


# ------------------------------------------------------------------ SYRA.R206


def history_ids(project, prefix="syr/"):
    """{identifier: first file} of every value of an `id` field of a YAML file under `prefix`, in any commit of any
    local or remote-tracking branch; only values of the identifier pattern (a reading of SYRA.R206: the identifiers
    SYRA.R183 draws; question and ruling numbers are not identifiers of the namespace)."""
    seen_blobs, out = set(), {}
    for c in gitops.commits(project):
        r = gitops.git(project, "ls-tree", "-r", c, "--", prefix)
        for line in r.stdout.splitlines():
            meta, path = line.split("\t", 1)
            blob = meta.split()[2]
            if not path.endswith((".yaml", ".yml")) or blob in seen_blobs:
                continue
            seen_blobs.add(blob)
            b = gitops.git(project, "cat-file", "blob", blob, binary=True).stdout
            for i in _ids_of_bytes(b):
                if ID_PATTERN.fullmatch(i):
                    out.setdefault(i, path)
    return out


def held_ids(store, prefix="syr/"):
    """Identifiers that a file holds in the working tree (with `--out` over the project) or at the head of any branch:
    the YAML files under `prefix`, the product-tree file and the `namespace` files (so that a reserved identifier
    never fails `graph.id` against a file that holds it)."""
    globs = [prefix + "**/*.yaml", prefix + "**/*.yml", *(store.cfg.get("namespace") or [])]
    held = set()
    work = {r for g in globs for r in store.glob(g)}
    if store.exists(store.cfg["tree"]):
        work.add(store.cfg["tree"])
    for rel in sorted(work):
        held |= _ids_of_bytes(store.read_bytes(rel))
    for _, sha in gitops.heads(store.project):
        for path in gitops.ls_tree(store.project, sha):
            if (path == store.cfg["tree"] or (path.startswith(prefix) and path.endswith((".yaml", ".yml")))
                    or any(glob_match(path, g) for g in globs[2:])):
                b = gitops.show(store.project, sha, path)
                if b is not None:
                    held |= _ids_of_bytes(b)
    return held


def reserve_history(store, date):
    """SYRA.R206 (`syr import --reserve-history`): stage in `reserved.yaml` each identifier of the project's Git history
    under `syr/` that no file holds in the working tree or at the head of any branch, and that `reserved.yaml` does
    not yet hold. Returns the identifiers added, in order."""
    hist = history_ids(store.project)
    held = held_ids(store)
    data = store.read_yaml(RESERVED) or {"reserved": []}
    have = {str(r.get("id")) for r in data.get("reserved") or []}
    added = []
    for i in sorted(hist):
        if i in held or i in have:
            continue
        data.setdefault("reserved", []).append({"id": i, "file": hist[i], "date": date})
        added.append(i)
    if added:
        store.write_yaml(RESERVED, data)
    return added


def reserve(store, ids_files, date):
    """Stage in `reserved.yaml` identifiers of removed files (SYRA.R114, SYRA.R170, SYRA.R173): `ids_files` is
    [(identifier, file it came from)]; an identifier already reserved is not added again. Returns those added."""
    data = store.read_yaml(RESERVED) or {"reserved": []}
    have = {str(r.get("id")) for r in data.get("reserved") or []}
    added = []
    for i, f in ids_files:
        if i not in have:
            data.setdefault("reserved", []).append({"id": i, "file": f, "date": date})
            have.add(i)
            added.append(i)
    if added:
        store.write_yaml(RESERVED, data)
    return added

