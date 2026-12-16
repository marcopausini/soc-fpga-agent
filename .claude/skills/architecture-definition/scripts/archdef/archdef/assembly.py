"""The functions of the assembly that part 1 of I3a builds (specification §3.5): what the script writes on the model
after the replies are merged. The merging of replies, the stages that call these functions and the `prepare` stage
are part 2 (REUSE.md, "Left for part 2"); each function here works on a model in memory and is tested on the fixture.

  write_held(m)                 ADA.R51  `held` on each item from the draft decisions its derives-from reaches
  issue_level(m, issue)         ADA.R52  the highest level of the items an issue concerns (system, then pl, then ps)
  place_issues(m, docs)         ADA.R52  each issue this process writes moved to the level file of that level
  allocate_from_leaves(m)       ADA.R53  inner nodes and stated requirements allocated from their leaves
  allocate_system(t, ...)       ADA.R105 the interaction of the PL and the PS to their PS-PL interface, else each element
  set_basis(m)                  ADA.R110 `basis` of each requirement at level pl or ps
  IssueNumbers                  ADA.R54  the next free issue number; the row in the issues list with its raiser
  write_instances(...)          ADA.R126 the type element and instance elements of each module of `thread`

Readings (the specification leaves them to the script, named in REUSE.md):
- "the highest level" (ADA.R52): the order of AD §7 `level`, system, pl, ps; an issue that concerns a pl item and
  a ps item goes to pl. A product-tree item counts with its level (no level: system).
- "upstream item" (ADA.R110): an item at a higher level in that order than the requirement (for a pl or ps
  requirement, an item at level system; for a ps requirement also one at level pl). A candidate is a requirement
  with a source anchor of role `placed`.
- "where the leaves share their targets" (ADA.R53): every leaf allocated, all to the same targets.

New: the trial wrote `held` by hand in its calls (MF-18), the level of an issue from the calling stage (MF-5) and no
`basis` (MF-55); the issue numbering follows `.claude/skills/requirements-engineer/scripts/syr/syr/issues.py` (`next_free`, the row form), read, not imported.
"""
import copy
import re
import subprocess
from pathlib import Path

from archdef.common import Refused, level_rank
from archdef.layout import Layout
from archdef.tree import level as tree_level

ISS_RE = re.compile(r"\bISS-(\d+)\b")


# ---------------------------------------------------------------- ADA.R51
def draft_decisions_reached(m, iid, seen=None):
    seen = set() if seen is None else seen
    out = set()
    for t in (m.by.get(iid) or {}).get("derives-from") or []:
        if t in seen:
            continue
        seen.add(t)
        x = m.by.get(t)
        if x is None:
            continue
        if x.get("kind") == "decision" and x.get("status") == "draft":
            out.add(t)
        out |= draft_decisions_reached(m, t, seen)
    return out


def write_held(m):
    """Sets `held` on each item this process writes to the draft decisions its derives-from reaches (removed where
    none). -> {id: held list} of the items whose `held` changed."""
    changed = {}
    for it in m.own():
        new = sorted(draft_decisions_reached(m, it.get("id")))
        old = it.get("held") or []
        if new:
            it["held"] = new
        else:
            it.pop("held", None)
        if new != old:
            changed[it.get("id")] = new
    return changed


def is_open(issue):
    """ADA.R51: open until an answers file holds its answer (the answer is written on the issue when applied)."""
    return not issue.get("answer") and issue.get("status") not in ("rejected", "superseded")


# ---------------------------------------------------------------- ADA.R52
def level_of(m, ref):
    if ref in m.by:
        return m.by[ref].get("level") or "system"
    t = m.tree.get(ref)
    return tree_level(t) if t else None


def issue_level(m, issue):
    lvs = [lv for lv in (level_of(m, r) for r in issue.get("concerns") or []) if lv]
    return min(lvs, key=level_rank) if lvs else "system"


def place_issues(m):
    """Gives each issue this process writes the level of `issue_level` (ADA.R52). -> {id: (old, new)} of the moves."""
    moves = {}
    for it in m.own():
        if it.get("kind") != "issue":
            continue
        lv = issue_level(m, it)
        if (it.get("level") or "system") != lv:
            moves[it["id"]] = (it.get("level") or "system", lv)
            it["level"] = lv
    return moves


# ---------------------------------------------------------------- ADA.R53
def allocate_from_leaves(m):
    """-> [{id, allocated-to}] for each stated requirement and inner node of SYR, not allocated, whose leaves are all
    allocated to the same targets; the entries of the `allocated` section of the system file."""
    out = []
    for it in m.items:
        if not it.get("_syr") or it.get("kind") != "requirement" or it.get("allocated-to"):
            continue
        if it.get("basis") not in ("stated", "child", "reworded-child") or not m.children(it["id"]):
            continue
        leaves = m.leaves(it["id"])
        sets = {tuple(sorted(lf.get("allocated-to") or [])) for lf in leaves}
        if len(sets) == 1 and () not in sets:
            out.append({"id": it["id"], "allocated-to": list(next(iter(sets)))})
    return out


# ---------------------------------------------------------------- ADA.R105
def allocate_system(t, elements, interaction=False):
    """The targets of a requirement of SYR at the system level: the PS-PL interface between the PS and the PL where its
    obligation is their interaction (a call states it), else each element it bears on. An interaction with no PS-PL
    interface between the elements is refused: the tree lacks the interface."""
    elements = list(dict.fromkeys(elements))
    if not interaction:
        return elements
    sides = {e: t.side(e) for e in elements}
    if sorted(s for s in sides.values() if s) != ["pl", "ps"]:
        raise Refused(f"interaction of the PL and the PS on {elements}: the elements are not one PS and one PL")
    hits = []
    for i in t.interfaces():
        if not t.is_ps_pl(i):
            continue
        ends = i.get("ends") or []
        if all(any(x == e or x in t.ancestors(e) or e in t.ancestors(x) for e in elements) for x in ends):
            hits.append(i["id"])
    if not hits:
        raise Refused(f"interaction of the PL and the PS on {elements}: no PS-PL interface between them in the tree")
    exact = [h for h in hits if set(t.by[h].get("ends") or []) == set(elements)]
    return sorted(exact or hits)


# ---------------------------------------------------------------- ADA.R110
def is_candidate(it):
    return any(isinstance(s, dict) and s.get("role") == "placed" for s in it.get("source") or [])


def has_upstream(m, it):
    rank = level_rank(it.get("level"))
    for t in it.get("derives-from") or []:
        x = m.by.get(t)
        if x is not None and level_rank(x.get("level")) < rank:
            return True
    return False


def set_basis(m):
    """Sets `basis` on each requirement at level pl or ps. -> {id: basis} of the changes."""
    changed = {}
    for it in m.own():
        if it.get("kind") != "requirement" or (it.get("level") or "system") not in ("pl", "ps"):
            continue
        new = "placed" if is_candidate(it) and not has_upstream(m, it) else "derived"
        if it.get("basis") != new:
            changed[it["id"]] = new
            it["basis"] = new
    return changed


# ---------------------------------------------------------------- ADA.R54
def _git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.returncode, r.stdout


class IssueNumbers:
    """The issue numbers in use: every issues file the configuration names (`issues`), the thread's issues list, the
    `syr` agent's namespace files, and the same files on the open run branches of the configuration."""

    def __init__(self, root, cfg, branch_texts=None, out=None):
        self.root, self.cfg = Path(root), cfg
        self.out = Path(out) if out else None
        self.list_path = Layout(cfg).issues()
        ns = cfg.get("namespace") or {}
        self.files = list(dict.fromkeys([*(cfg.get("issues") or []), self.list_path, *(ns.get("syr") or [])]))
        self.used = {}
        for rel in self.files:
            for base in [self.root] + ([self.out] if self.out else []):     # the issues list is written under `--out`
                p = base / rel
                if p.is_file():
                    self._add(p.read_text(encoding="utf-8"), rel)
        if branch_texts is None:
            branch_texts = self._branches(ns.get("open_runs") or [])
        for where, text in branch_texts:
            self._add(text, where)

    def _add(self, text, where):
        for n in ISS_RE.findall(text or ""):
            self.used.setdefault(int(n), []).append(where)

    def _branches(self, branches):
        out = []
        for b in branches:
            if _git(self.root, "rev-parse", "--verify", "--quiet", f"{b}^{{commit}}")[0] != 0:
                raise Refused(f"the configured open run branch {b} cannot be read in {self.root}")
            for rel in self.files:
                code, text = _git(self.root, "show", f"{b}:{rel}")
                if code == 0:
                    out.append((f"{b}:{rel}", text))
        return out

    def next_free(self):
        n = max(self.used, default=0) + 1
        self.used[n] = ["(drawn)"]
        return f"ISS-{n}"

    def row(self, iss, question, raised_by, owner="project authority", status="open", answer=""):
        cells = [iss, question, raised_by, owner, status, answer]
        return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"

    def raise_issue(self, store, question, raised_by, owner="project authority"):
        """Draws the next free number and lists the issue in the thread's issues list with its raiser. -> number."""
        iss = self.next_free()
        text = store.read(self.list_path) or ("| Number | Question | Raised by | Owner | Status | Answer |\n"
                                              "|---|---|---|---|---|---|\n")
        if not text.endswith("\n"):
            text += "\n"
        store.write(self.list_path, text + self.row(iss, question, raised_by, owner) + "\n")
        return iss


# ---------------------------------------------------------------- ADA.R126
def write_instances(cfg, tree, additions, drawer, adopted=None):
    """Writes into the thread's tree additions, for each module of `thread` with instances, its type element (where
    the tree lacks it) and one instance element per instance not yet there, with its name and role, linked
    `instance-of` to the type element. -> (additions, [new ids]).

    An element of the tree that already holds the key of an instance (an element of the approved file, or of the
    additions, without `instance-of`) is that instance element: it is linked `instance-of` to the type element (a
    field added by identifier for an element of the approved file, ADA.R5), its role added where it has none, and its
    identifier appended to `adopted` (CA-3 of WI-033: a project tree that names the instances before this process)."""
    from archdef.tree import Tree
    add = copy.deepcopy(additions) or {}
    add.setdefault("thread", (cfg.get("thread") or {}).get("name"))
    items = add.setdefault("items", [])
    new = []
    t = Tree(tree.approved, [add])
    ps, pl = t.ps_pl_roots()
    for mod in (cfg.get("thread") or {}).get("modules") or []:
        if not mod.get("instances"):
            continue
        typ = t.by_key.get(mod["key"])
        if typ is None:
            parent = (cfg.get("thread") or {}).get("pl") or (next(iter(pl)) if len(pl) == 1 else None)
            if parent is None:
                raise Refused(f"module {mod['key']}: no single PL in the tree to place its type element under "
                              "(configuration thread.pl)")
            typ = {"id": drawer.draw(), "kind": "element", "name": mod.get("name") or mod["key"], "level": "pl",
                   "key": mod["key"], "origin": "developed", "owner": "PLA", "parent": parent}
            items.append(typ)
            new.append(typ["id"])
            t = Tree(tree.approved, [add])
        have = {i.get("key") for i in t.instances_of(typ["id"])}
        for inst in mod["instances"]:
            if inst["name"] in have:
                continue
            old = t.by_key.get(inst["name"])
            if old is not None and old.get("kind") == "element" and not old.get("instance-of") \
                    and old.get("id") != typ["id"]:
                link = {"instance-of": typ["id"]}
                if inst.get("role") and not old.get("role"):
                    link["role"] = inst["role"]
                mine = next((i for i in items if i.get("id") == old["id"]), None)
                if mine is not None:
                    mine.update(link)
                else:
                    add.setdefault("fields", {}).setdefault(old["id"], {}).update(link)
                if adopted is not None:
                    adopted.append(old["id"])
                continue
            e = {"id": drawer.draw(), "kind": "element", "name": f"{typ.get('name')}, {inst['name']}", "level": "pl",
                 "key": inst["name"], "origin": "developed", "owner": "PLA", "parent": typ.get("parent"),
                 "instance-of": typ["id"],
                 "role": inst.get("role")}
            items.append({k: v for k, v in e.items() if v is not None})
            new.append(e["id"])
        t = Tree(tree.approved, [add])
    return add, new

