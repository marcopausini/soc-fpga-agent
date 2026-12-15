"""The product tree of a thread: the approved product-tree file joined with the thread's additions (`<thread>-tree.yaml`:
new elements and interfaces, fields added by identifier; specification §2.3), in memory. The approved file is read
only (ADA.R5).

Readings the checks and generators share (AD §7):
- the PS and the PL: an element at level system whose element children are all at level ps is a PS, all at level
  pl a PL (the trial's reading of the border tree); a PS-PL interface has one end in the subtree of a PS (or a ps
  element) and the other in the subtree of a PL (or a pl element), at any level;
- a PL module: a developed element at level pl with a `key`; a type element: a PL module that an element names by
  `instance-of`; an instance element: an element with `instance-of`;
- a PS component: an element at level ps whose `class` is a class of a PS component, `service` or `given` (AD §1: a
  part of the PS software other than a driver of a PL module or a flow; AD §7 Functions of a PS component). The flow
  layer (`flow-layer`), the register access layer (`register-access-layer`) and a driver (`driver`) are not PS
  components, whatever their position (ADA.R67, ADA.R108).

Provenance: `trial/arch_rules.py` (`tree_items`, `ps_pl_roots`, `is_ps_pl`, `Modules`), changed: the joined tree with
its additions; the subtree reading of a PS-PL interface at any level (AD §7 HSI); type and instance elements by
`instance-of` (P-6 d) in place of the trial's field `instances` of a module.
"""
import copy

from archdef.common import load_yaml

PS_COMPONENT_CLASSES = ("service", "given")  # AD §1, §7; the classes of the other PS elements are not components


def level(x):
    return (x or {}).get("level") or "system"


class Tree:
    def __init__(self, approved=None, additions=()):
        self.approved = approved or {}
        self.additions = [a for a in additions if a]
        items = [copy.deepcopy(i) for i in (self.approved.get("items") or []) if isinstance(i, dict)]
        self.added_ids = set()
        for a in self.additions:
            for i in a.get("items") or []:
                if isinstance(i, dict):
                    items.append(copy.deepcopy(i))
                    self.added_ids.add(i.get("id"))
        self.items = items
        self.by = {}
        for i in items:
            self.by.setdefault(i.get("id"), i)
        for a in self.additions:
            for iid, fields in (a.get("fields") or {}).items():
                if iid in self.by and isinstance(fields, dict):
                    self.by[iid].update(copy.deepcopy(fields))
        self.by_key = {i["key"]: i for i in items if i.get("key")}

    @classmethod
    def load(cls, approved=None, additions=()):
        return cls(load_yaml(approved) if approved else {}, [load_yaml(a) for a in additions])

    # ---- lookups
    def get(self, ref):
        """An item by identifier or key."""
        return self.by.get(ref) or self.by_key.get(ref)

    def elements(self):
        return [i for i in self.items if i.get("kind") == "element"]

    def interfaces(self):
        return [i for i in self.items if i.get("kind") == "interface"]

    def externals(self):
        return [i for i in self.items if i.get("kind") == "external"]

    def children(self, eid):
        return [i for i in self.items if i.get("parent") == eid and i.get("kind") in ("element", "external")]

    def ancestors(self, eid):
        out, cur, seen = [], self.by.get(eid), set()
        while cur is not None and cur.get("parent") and cur["parent"] not in seen:
            seen.add(cur["parent"])
            out.append(cur["parent"])
            cur = self.by.get(cur["parent"])
        return out

    # ---- PS and PL
    def ps_pl_roots(self):
        kids = {}
        for i in self.elements():
            p = self.by.get(i.get("parent"))
            if p is not None and level(p) == "system" and level(i) in ("pl", "ps"):
                kids.setdefault(p.get("id"), set()).add(level(i))
        return ({k for k, v in kids.items() if v == {"ps"}}, {k for k, v in kids.items() if v == {"pl"}})

    def side(self, eid):
        """`ps` or `pl` for an element in the subtree of a PS or a PL, or at that level; None otherwise."""
        ps, pl = self.ps_pl_roots()
        e = self.by.get(eid)
        if e is None or e.get("kind") != "element":
            return None
        chain = [eid] + self.ancestors(eid)
        if any(x in ps for x in chain):
            return "ps"
        if any(x in pl for x in chain):
            return "pl"
        return level(e) if level(e) in ("pl", "ps") else None

    def is_ps_pl(self, i):
        ends = i.get("ends") or []
        if i.get("kind") != "interface" or len(ends) != 2:
            return False
        return {self.side(ends[0]), self.side(ends[1])} == {"ps", "pl"}

    def ps_pl_between(self, a, b):
        """The PS-PL interfaces whose ends are a and b, either order."""
        return [i for i in self.interfaces() if set(i.get("ends") or []) == {a, b} and self.is_ps_pl(i)]

    # ---- PL modules and instances
    def is_pl_module(self, e):
        return (e or {}).get("kind") == "element" and level(e) == "pl" and e.get("origin") == "developed" \
            and bool(e.get("key")) and not e.get("instance-of")

    def instances_of(self, tid):
        return [i for i in self.elements() if i.get("instance-of") == tid]

    def type_of(self, eid):
        """The type element of an instance element, or the element itself."""
        e = self.by.get(eid) or self.by_key.get(eid)
        if e is None:
            return None
        return self.by.get(e.get("instance-of")) if e.get("instance-of") else e

    def is_ps_component(self, e):
        return (e or {}).get("kind") == "element" and level(e) == "ps" and (e or {}).get("class") in PS_COMPONENT_CLASSES

    def method(self, mod, name):
        return next((m for m in (mod or {}).get("methods") or [] if isinstance(m, dict) and m.get("name") == name), None)

    def function(self, comp, name):
        return next((f for f in (comp or {}).get("functions") or [] if isinstance(f, dict) and f.get("name") == name), None)
