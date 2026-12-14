"""Checks of a functional-area list and section map (specification §3.3): `areas.mapped`, `areas.used`,
`areas.basis`, `areas.name`.

The file checked is `ctx.areas_file` (a path of the project tree, or a path on disk: a proposal of iteration 0), the
configured `areas` by default; it is read as written, so that a section key given twice is seen. The sections of the
source are those of its passages (the configured source parsed), `0` included. A basis identifier is looked up in
every item of the product-tree file (SYRA.R204 names the checks that read approved items only; `areas.basis` is not
among them). Each finding names its section or its area, so that the row of an open issue naming `section <n>` or
`area <id>` holds it (SYRA.R217, SYRA.R186); a caller that checks a run's proposal gives the run's `issues.md` to
the issue book (SYRA.R162).

Provenance: the functional-area checks of `checks.py` at tag `wi-019-final`, carried to the runner of this build.
"""
from pathlib import Path

from syr import forms as F
from syr.checks import Finding, check
from syr.common import load_yaml_dups, norm_name

# interim, finding M5: the pilot's list of discipline words (§3.3, `areas.name`)
DISCIPLINES = ("pl", "ps", "fpga fabric", "fpga", "fabric", "processor", "processing system", "programmable logic",
               "clock device", "clock devices", "clock chip", "clock chips", "software", "firmware", "hardware")
RULES = {
    "areas.mapped": "Every section of the source is mapped once, to an area of the file or to none with a note; no unknown section.",
    "areas.used": "Every area is used by a section.",
    "areas.basis": "Every area has a basis, each identifier an item of the product tree.",
    "areas.name": "No area is named after a requirement type or a discipline (interim, finding M5).",
}


class AreasView:
    def __init__(self, ctx):
        self.rel = getattr(ctx, "areas_file", None) or ctx.cfg["areas"]
        st = ctx.store
        text = None
        try:
            if st.exists(self.rel):
                text = st.read_text(self.rel)
        except Exception:  # noqa: BLE001 - a path outside the project tree
            text = None
        if text is None and Path(self.rel).is_absolute() and Path(self.rel).is_file():
            text = Path(self.rel).read_text(encoding="utf-8")
        self.missing = text is None
        self.error, self.data, self.dups = None, None, []
        if text is not None:
            try:
                self.data, self.dups = load_yaml_dups(text)
            except Exception as e:  # noqa: BLE001
                self.error = str(e).splitlines()[0][:160]
        from syr.importer import source_passages
        self.sections = list(dict.fromkeys(p["section"] for p in source_passages(st, ctx.cfg)))
        tree = st.read_yaml(ctx.cfg["tree"]) if st.exists(ctx.cfg["tree"]) else None
        self.tree_ids = {str(i.get("id")) for i in (tree or {}).get("items") or [] if isinstance(i, dict)}
        d = self.data if isinstance(self.data, dict) else {}
        self.smap = {str(k): (v if isinstance(v, dict) else {}) for k, v in (d.get("sections") or {}).items()} \
            if isinstance(d.get("sections"), dict) else {}
        self.areas = [a for a in d.get("areas") or [] if isinstance(a, dict)] if isinstance(d.get("areas"), list) else []


def view(ctx):
    if "_areas_view" not in ctx.__dict__:
        ctx.__dict__["_areas_view"] = AreasView(ctx)
    return ctx.__dict__["_areas_view"]


@check("areas.mapped", "areas")
def areas_mapped(ctx):
    v, out = view(ctx), []
    if v.missing:
        return [Finding("areas.mapped", f"{v.rel} does not exist")]
    if v.error:
        return [Finding("areas.mapped", f"{v.rel} does not parse: {v.error}")]
    for where, msg in F.schema_errors(v.data, "areas"):
        out.append(Finding("areas.mapped", f"{v.rel} {where}: {msg[:200]}"))
    ids = [str(a.get("id")) for a in v.areas]
    for k, line in v.dups:
        if k in v.smap:
            out.append(Finding("areas.mapped", f"section {k} mapped twice (line {line})", section=k))
    for s in v.sections:
        if s not in v.smap:
            out.append(Finding("areas.mapped", f"section {s} not mapped", section=s))
    for s, m in v.smap.items():
        a = str(m.get("area"))
        if s not in v.sections:
            out.append(Finding("areas.mapped", f"section {s} is not a section of the source", section=s))
        elif a == "none":
            if not str(m.get("note", "") or "").strip():
                out.append(Finding("areas.mapped", f"section {s}: area none without a note", section=s))
        elif a not in ids:
            out.append(Finding("areas.mapped", f"section {s}: area {a!r} is not an area of the file", section=s, area=a))
    return out


@check("areas.used", "areas")
def areas_used(ctx):
    v = view(ctx)
    used = {str(m.get("area")) for m in v.smap.values()}
    return [Finding("areas.used", f"area {a.get('id')!r} used by no section", area=str(a.get("id")))
            for a in v.areas if str(a.get("id")) not in used]


@check("areas.basis", "areas")
def areas_basis(ctx):
    v, out = view(ctx), []
    for a in v.areas:
        i = str(a.get("id"))
        if not a.get("basis"):
            out.append(Finding("areas.basis", f"area {i!r}: empty basis", area=i))
        for b in a.get("basis") or []:
            if str(b) not in v.tree_ids:
                out.append(Finding("areas.basis", f"area {i!r}: basis {b} is not in the product tree", area=i))
    return out


@check("areas.name", "areas")
def areas_name(ctx):
    v, out = view(ctx), []
    bad = {norm_name(t): f"the requirement type {t!r}" for t in F.TYPES}
    bad.update({norm_name(t.replace("-", " ")): f"the requirement type {t!r}" for t in F.TYPES})
    bad.update({norm_name(w): f"the discipline word {w!r} (interim, finding M5)" for w in DISCIPLINES})
    for a in v.areas:
        for fld in ("id", "name"):
            w = bad.get(norm_name(a.get(fld, "")))
            if w:
                out.append(Finding("areas.name", f"area {a.get('id')!r}: {fld} {a.get(fld)!r} is {w}", area=str(a.get("id"))))
                break
    return out
