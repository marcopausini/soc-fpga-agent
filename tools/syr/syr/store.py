"""Access to the files of a project (specification §2.2): every read and write of a project file goes through here.

Reads (SYRA.R218): under `--out <folder>`, a file of the tree is read from the folder where it exists there, as absent
where the folder's `syr/removed.yaml` names it, and otherwise from the project; without `--out`, from the project.

Writes are staged and written at `flush()`, the end of a driver event (§1 Terms), so that a refused write stops the
command before any write (SYRA-17 b; SYRA.R97) and the event's files are known for its commit (SYRA.R213). A
staged file is read back by the reads of the same process. Under `--out`, each file of the tree that the project
holds is copied into the folder before the first write to it, a removal is made only under the folder and, for a
file only the project holds, recorded in the folder's `syr/removed.yaml` and listed for the summary (SYRA.R218).

What may be written (SYRA.R97): the files of the tree of §2.2 (the configured graph files only, SYRA-17 b; the
file new issues go to; `rulings.yaml`; the passage index and `reserved.yaml`; `views.md`; `review/<gate>.md|yaml`;
`areas/compare/<k>/` files), the functional-area file only through `allow_areas` (SYRA.R220); what may be removed:
the files of `earlier.replace` and `earlier.graphs` (§3.9). Nothing else: no source, no product-tree file, no file
of `syr/answers/` (the session writes those, SYRA.R55).

Graph files are found only through the configured list, never by a glob (SYRA-17 b); `graph_files()` gives it.
"""
import datetime
import re
import shutil
from pathlib import Path, PurePosixPath

from syr.common import Refused, dump_yaml, load_yaml
from syr import gitops

REMOVED = "syr/removed.yaml"
FIXED = ("syr/rulings.yaml", "syr/stated/passages.yaml", "syr/stated/reserved.yaml", "syr/views.md")
AREA_RUN_FILES = ("proposal.yaml", "issues.md", "questions.yaml", "gate.md")


def glob_match(path, pattern):
    """True when a POSIX path matches a glob pattern as `Path.glob` reads it: `*` and `?` within one folder, `**/`
    any number of folders."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        else:
            c = pattern[i]
            out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
            i += 1
    return re.fullmatch(out, path) is not None


def norm(rel):
    """A path of the project tree as a POSIX string relative to the project root; absolute paths and `..` refused."""
    p = PurePosixPath(str(rel).replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts:
        raise Refused(f"store: {rel} is not a path inside the project")
    return str(p)


class Store:
    """The project read and the folder written. `cfg` is set once the configuration is loaded (`config.load`)."""

    def __init__(self, project, out=None):
        self.project = Path(project).resolve()
        self.out = Path(out).resolve() if out else None
        self.cfg = None
        self._pending = {}       # rel -> bytes, or None for a removal; in staging order
        self._allow_areas = set()
        self.touched = []        # rels written or removed since the last `take_touched()`
        self.removals = []       # (rel, how) of this process, for the summary
        self._removed = set(self._load_removed())

    # ---------------------------------------------------------------- modes
    @property
    def project_run(self):
        """A project run writes in the project and commits (§1, D-8); a run under `--out` does neither."""
        return self.out is None

    @property
    def reads_base(self):
        """SYRA.R183: the base branch is read, except under `--out` in a folder that is no Git work tree."""
        return not (self.out is not None and not gitops.is_work_tree(self.out))

    # ---------------------------------------------------------------- reads
    def _load_removed(self):
        if not self.out:
            return []
        p = self.out / REMOVED
        if not p.is_file():
            return []
        d = load_yaml(p) or {}
        return [norm(x) for x in d.get("removed") or []]

    def path(self, rel):
        """The file to read for `rel`, or None where it is absent (staged files aside)."""
        rel = norm(rel)
        if self.out:
            if (self.out / rel).exists():
                return self.out / rel
            if rel in self._removed:
                return None
        p = self.project / rel
        return p if p.exists() else None

    def exists(self, rel):
        rel = norm(rel)
        if rel in self._pending:
            return self._pending[rel] is not None
        return self.path(rel) is not None

    def read_bytes(self, rel):
        rel = norm(rel)
        if rel in self._pending:
            if self._pending[rel] is None:
                raise FileNotFoundError(rel)
            return self._pending[rel]
        p = self.path(rel)
        if p is None:
            raise FileNotFoundError(rel)
        return p.read_bytes()

    def read_text(self, rel, default=None):
        """The text of a file; `default` where it is absent, or FileNotFoundError when no default is given."""
        try:
            return self.read_bytes(rel).decode("utf-8")
        except FileNotFoundError:
            if default is not None:
                return default
            raise

    def read_yaml(self, rel, default=None):
        """The YAML of a file; `default` where it is absent (None by default)."""
        if not self.exists(rel):
            return default
        return load_yaml(self.read_text(rel), text=True)

    def glob(self, pattern):
        """The working files matching a glob pattern relative to the project root (the `namespace` files), with
        the `--out` folder over the project; never used for graph files (SYRA-17 b)."""
        found = set()
        for root in [self.project] + ([self.out] if self.out else []):
            for p in root.glob(pattern):
                if p.is_file():
                    found.add(p.relative_to(root).as_posix())
        found |= {r for r, b in self._pending.items() if b is not None and glob_match(r, pattern)}
        return sorted(r for r in found if self.exists(r))

    def read_base(self, rel):
        """The bytes of `rel` on the configured base branch, or None where it is absent there or where the base
        branch is not read (SYRA.R183, SYRA.R221)."""
        if not self.reads_base:
            return None
        return gitops.show(self.project, self.cfg["git"]["base"], norm(rel))

    def glob_base(self, pattern):
        """Files of the base branch matching a glob pattern ([] where the base branch is not read)."""
        if not self.reads_base:
            return []
        return [p for p in gitops.ls_tree(self.project, self.cfg["git"]["base"]) if glob_match(p, pattern)]

    # ---------------------------------------------------------------- graph files (SYRA-17 b)
    def graph_files(self):
        """The configured graph files, in order; never a glob."""
        return self.cfg.graph_files()

    def read_graph(self, rel):
        """A configured graph file, or None where it is not yet written."""
        self._check_graph(norm(rel))
        return self.read_yaml(rel)

    def _check_graph(self, rel):
        if rel.startswith("syr/graph/") and rel not in self.cfg.graph_files():
            raise Refused(f"graph file {rel} is not in the configured `graph` list (SYRA-17 b); nothing written",
                          [f"file {rel}"])

    # ---------------------------------------------------------------- what may be written or removed (SYRA.R97)
    def allow_areas(self):
        """Allow the write of the functional-area file, for SYRA.R220 only."""
        self._allow_areas.add(norm(self.cfg["areas"]))

    def writable(self, rel):
        rel = norm(rel)
        self._check_graph(rel)
        if rel in self._allow_areas:
            return True
        if rel in (norm(self.cfg["source"]["file"]), norm(self.cfg["tree"]), norm(self.cfg["areas"]), "syr/config.yaml"):
            return False
        if rel.startswith("sources/") or rel.startswith("syr/answers/"):
            return False
        if rel in FIXED or rel == norm(self.cfg.new_issues) or rel in self.cfg.graph_files():
            return True
        parts = rel.split("/")
        if len(parts) == 3 and parts[:2] == ["syr", "review"] and parts[2].endswith((".md", ".yaml")):
            return True
        if len(parts) == 5 and parts[:3] == ["syr", "areas", "compare"] and parts[4] in AREA_RUN_FILES:
            return True
        return False

    def removable(self, rel):
        rel = norm(rel)
        e = self.cfg.get("earlier") or {}
        names = [norm(p) for p in e.get("replace") or []] + [norm(g["file"]) for g in e.get("graphs") or []]
        return rel in names

    def check_writes(self, rels):
        """Refuse (exit 1, nothing written) when any of the paths may not be written."""
        for rel in rels:
            if not self.writable(rel):
                raise Refused(f"store: {rel} is not a file the agent writes (SYRA.R97); nothing written", [f"file {rel}"])

    # ---------------------------------------------------------------- staged writes
    def write_bytes(self, rel, data):
        rel = norm(rel)
        self.check_writes([rel])
        self._pending.pop(rel, None)
        self._pending[rel] = bytes(data)

    def write_text(self, rel, text):
        self.write_bytes(rel, text.encode("utf-8"))

    def write_yaml(self, rel, data):
        self.write_text(rel, dump_yaml(data))

    def remove(self, rel):
        rel = norm(rel)
        if not self.removable(rel):
            raise Refused(f"store: {rel} is not a file §3.9 names for removal (SYRA.R97); nothing written", [f"file {rel}"])
        self._pending.pop(rel, None)
        self._pending[rel] = None

    def pending(self):
        """The staged paths, in staging order."""
        return list(self._pending)

    def discard(self):
        """Drop the staged writes (a stopped event writes nothing)."""
        self._pending.clear()

    def flush(self):
        """Write the staged files and make the staged removals; return the paths written or removed."""
        done = []
        removed_changed = False
        for rel, data in list(self._pending.items()):
            if data is None:
                removed_changed |= self._do_remove(rel)
            else:
                self._do_write(rel, data)
                if rel in self._removed:
                    self._removed.discard(rel)
                    removed_changed = True
            done.append(rel)
        self._pending.clear()
        if removed_changed:
            self._save_removed()
        self.touched += [r for r in done if r not in self.touched]
        return done

    def take_touched(self):
        """The paths written or removed since the last call, and reset."""
        t, self.touched = self.touched, []
        return t

    def _do_write(self, rel, data):
        if self.out:
            dst = self.out / rel
            src = self.project / rel
            if not dst.exists() and src.is_file() and rel not in self._removed:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)  # SYRA.R218: copied before the first write
        else:
            dst = self.project / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)

    def _do_remove(self, rel):
        """-> True when `removed.yaml` changed."""
        if not self.out:
            p = self.project / rel
            if p.exists():
                p.unlink()
                self.removals.append((rel, "removed"))
            return False
        changed = False
        if (self.out / rel).exists():
            (self.out / rel).unlink()
            self.removals.append((rel, "removed under --out"))
        if (self.project / rel).exists() and rel not in self._removed:
            self._removed.add(rel)
            self.removals.append((rel, f"only the project holds it: not removed, named in {REMOVED} under --out"))
            changed = True
        return changed

    def _save_removed(self):
        p = self.out / REMOVED
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(dump_yaml({"removed": sorted(self._removed)}), encoding="utf-8")
        if REMOVED not in self.touched:
            self.touched.append(REMOVED)


def today():
    return datetime.date.today().isoformat()
