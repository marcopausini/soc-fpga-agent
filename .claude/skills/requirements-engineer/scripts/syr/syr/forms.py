"""Data forms of specification §2.4 (SYRA.R74, SYRA.R191): their schemas, vocabularies, loaders and writers.

The schemas are in `syr/schemas/`, one per form:

| Form | Schema |
|---|---|
| Graph file of an area or of `none` | `graph` |
| Graph file of the parameters | `parameters` |
| Graph file of the issue items | `issues-graph` |
| Passage index | `passages` |
| `reserved.yaml` | `reserved` |
| `syr/removed.yaml` under `--out` | `removed` |
| `rulings.yaml` | `rulings` |
| Questions file | `questions` |
| Product-tree file, guide lists, functional-area file (inputs) | `product-tree`, `guide-lists`, `areas` |
| Project configuration | `config` |

The reply schemas of the archived model calls are at tag `design-record-v1`.

Every file is read and written through `store.Store`; `load`/`dump` here only give the form. Writers emit YAML
deterministically (SYRA.R98): keys in the order the form gives them, no folding.
"""
import json
import re

import jsonschema

from syr.common import PKG, dump_yaml, load_yaml

# vocabularies (method §4; SYRA.R8; §2.4)
STATUS = ("draft", "approved", "baselined", "frozen", "rejected", "superseded")  # SYRA.R8
TYPES = ("functional", "performance", "interface", "operational", "quality", "environmental", "design-constraint", "compliance")
VERIFICATION = ("inspection", "analysis", "demonstration", "test")
SUBTYPES = ("assumption", "contradiction", "gap")
MARKS = ("contradiction", "condition-added", "value-added", "packed", "ambiguous", "tbx", "assumption", "stub", "check")
SUBTYPE_OF_MARK = {"contradiction": "contradiction", "condition-added": "contradiction", "value-added": "contradiction",
                   "packed": "gap", "ambiguous": "gap", "tbx": "gap", "stub": "gap", "check": "gap",
                   "assumption": "assumption"}  # §2.4, M-4 interim (finding M15)
ROLES = ("text", "requirement-table-row", "parameters-index-row", "open-issue-row")
LINKS = ("uses", "concerns", "replaces")
LEVEL = "system"
ID_PATTERN = re.compile(r"^[A-Z2-9]{6}$")

# item kinds by place in the graph files (SYRA-19): the kind and the basis are not written
ROW, CHILD, REWORDED, PROPOSAL, PARAMETER, ISSUE, OLD = "stated", "child", "reworded-child", "proposed", "parameter", "issue", "old-node"

_SCHEMAS = {}


def schema(name):
    """The JSON schema `syr/schemas/<name>.schema.json`."""
    if name not in _SCHEMAS:
        _SCHEMAS[name] = json.loads((PKG / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
    return _SCHEMAS[name]


def schema_errors(data, name_or_schema):
    """[(where, message)] of a schema on `data`, in a stable order; `where` the dotted path of the field, a missing
    required field named with its own name."""
    s = schema(name_or_schema) if isinstance(name_or_schema, str) else name_or_schema
    v = jsonschema.Draft202012Validator(s)
    out = []
    for e in sorted(v.iter_errors(data), key=lambda e: (list(map(str, e.absolute_path)), e.message)):
        where = ".".join(map(str, e.absolute_path)) or "(root)"
        if e.validator == "required":
            m = re.search(r"'([^']+)' is a required property", e.message)
            if m:
                where = ".".join([*map(str, e.absolute_path), m.group(1)])
        out.append((where, e.message))
    return out


def graph_schema_name(cfg, rel):
    """The schema of a configured graph file: `parameters`, `issues-graph`, or `graph` for an area or `none`."""
    g = cfg["graph"]
    if str(rel) == g["parameters"]:
        return "parameters"
    if str(rel) == g["issues"]:
        return "issues-graph"
    return "graph"


def header(cfg, status="draft", area=None):
    """The header of a graph file (§2.4, SYRA.R116): source version and SHA-256, level, status, area."""
    h = {"source": {"version": cfg["source"]["version"], "sha256": cfg["source"]["sha256"]}, "level": LEVEL, "status": status}
    if area is not None:
        h["area"] = {"id": area["id"], "name": area["name"]}
    return h


def dump(data):
    return dump_yaml(data)


def load(text):
    return load_yaml(text, text=True)


# walking the graph files


def walk_children(nodes, path=(), parent=None):
    """Yield (node, path of nodes from the top, parent node) for a tree, depth first in order; reworded children
    are not yielded here (`walk_graph` gives them)."""
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        p = (*path, n)
        yield n, p, parent
        yield from walk_children(n.get("subrequirements"), p, n)


def walk_graph(g, schema_name="graph"):
    """Yield (kind, item, holder) for every item of a graph file: rows, their tree nodes, reworded children, old
    nodes (`old_tree`, R222), proposals; parameters; issue items. `holder` is the row, node or file part above."""
    if not isinstance(g, dict):
        return
    if schema_name == "parameters":
        for p in g.get("parameters") or []:
            yield PARAMETER, p, None
        return
    if schema_name == "issues-graph":
        for i in g.get("issues") or []:
            yield ISSUE, i, None
        return
    for r in g.get("rows") or []:
        if not isinstance(r, dict):
            continue
        yield ROW, r, None
        for rc in r.get("reworded_subrequirements") or []:
            yield REWORDED, rc, r
        for n, _, parent in walk_children(r.get("subrequirements")):
            yield CHILD, n, parent or r
            for rc in n.get("reworded_subrequirements") or []:
                yield REWORDED, rc, n
        for n, _, parent in walk_children(r.get("old_tree")):
            yield OLD, n, parent or r
            for rc in n.get("reworded_subrequirements") or []:
                yield REWORDED, rc, n
    for p in g.get("proposals") or []:
        yield PROPOSAL, p, None


def ids_in(data):
    """Every value of an `id` field anywhere in a YAML structure that is an identifier (SYRA.R183: six characters from
    `A`-`Z` and `2`-`9`), as strings, in document order; any other `id` value (`ev`, `count`) is not one."""
    out = []

    def visit(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "id" and isinstance(v, (str, int)):
                    if ID_PATTERN.fullmatch(str(v)):
                        out.append(str(v))
                else:
                    visit(v)
        elif isinstance(x, list):
            for v in x:
                visit(v)

    visit(data)
    return out
