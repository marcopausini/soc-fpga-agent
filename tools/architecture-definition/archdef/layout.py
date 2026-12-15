"""The output tree of the thread (ADA.R4; specification §2.3 and §2.4): every path the driver writes or reads back as
its own, resolved from the configuration field `layout`. The tree is a fact of the project (ADA.R10): a key the
configuration does not give takes its default, the tree of specification §2.3.

Keys of `layout` (each optional; a project-relative template; placeholders in braces):

  key            kind    placeholders          default                                       files
  inputs         folder  {thread}              architecture/{thread}/inputs                  requirements.yaml,
                                                                                             manifest.yaml, **
  placement      folder  {thread}              architecture/{thread}/placement               pieces.yaml, sample.yaml,
                                                                                             sample-reading.md
  issues         file    {thread}              architecture/{thread}/issues.md
  ledgers        folder  {thread}              architecture/{thread}/ledgers                 design-statements.yaml,
                                                                                             placed-outcomes.yaml,
                                                                                             applied-<gate>.yaml
  requests       folder  {thread}              architecture/{thread}/requests                <unit>.yaml
  rulings        file    {thread} {level}      architecture/{thread}/rulings/{level}.yaml
  check          folder  {thread}              architecture/{thread}/check                   failures.yaml
  gate           folder  {thread}              architecture/{thread}/gate                    <gate>-doubts.yaml,
                                                                                             <gate>-lead.yaml,
                                                                                             <gate>-sample.yaml
  page           file    {thread} {gate}       architecture/{thread}/gate/{gate}.html        the explorer's page
  answers        file    {thread} {gate}       architecture/{thread}/answers/{gate}.md       answers of G1 and G2
  proposals      file    {thread}              architecture/{thread}/answers/g1-proposals.md  answers of the G1
                                                                                             proposals
  views          folder  {thread}              architecture/{thread}/views                   <view>.md
  ral            file    {thread} {module}     architecture/{thread}/ral/{module}.md
  swc            file    {thread} {component}  architecture/{thread}/swc/{component}.md
  compare        folder  {thread}              architecture/{thread}/compare                 comparison.md,
                                                                                             judgements.md, losses.yaml
  graph_system   file    {thread}              syr/graph/{thread}-system.yaml               the level files and the
  graph_pl       file    {thread}              syr/graph/{thread}-pl.yaml                   tree additions
  graph_ps       file    {thread}              syr/graph/{thread}-ps.yaml
  graph_tree     file    {thread}              syr/graph/{thread}-tree.yaml

`{gate}` is `g1` or `g2`; `{level}` is `system`, `pl` or `ps`. The placeholder a key's files differ by is required in
it (`rulings` {level}, `page` and `answers` {gate}, `ral` {module}, `swc` {component}). The `spec` folder of a module
stays the configuration's own field `spec` (default `spec/{module}`), and the configuration file is found at
`--config` (default `CONFIG`).

Constraint of the `syr` interface (SYRA.R229): the G1 proposals file sits in a folder named `answers` whose sibling
folder named `requests` holds the thread's request files; `errors` refuses a layout that breaks it.

  Layout(cfg, thread=None)   the resolver of a configuration (a dict or `config.Config`)
  errors(cfg)                [message] of the field `layout`, each naming its fields; empty when valid

New: specification §2.3 fixed the tree in the package; the layout field is decision L of WI-033 (provisional).
"""
import re
from pathlib import PurePosixPath

CONFIG = "architecture/config.yaml"            # the configuration file, relative to the project (`--config`)
SPEC = "spec/{module}"                         # default of the configuration field `spec`

DEFAULTS = {
    "inputs": "architecture/{thread}/inputs",
    "placement": "architecture/{thread}/placement",
    "issues": "architecture/{thread}/issues.md",
    "ledgers": "architecture/{thread}/ledgers",
    "requests": "architecture/{thread}/requests",
    "rulings": "architecture/{thread}/rulings/{level}.yaml",
    "check": "architecture/{thread}/check",
    "gate": "architecture/{thread}/gate",
    "page": "architecture/{thread}/gate/{gate}.html",
    "answers": "architecture/{thread}/answers/{gate}.md",
    "proposals": "architecture/{thread}/answers/g1-proposals.md",
    "views": "architecture/{thread}/views",
    "ral": "architecture/{thread}/ral/{module}.md",
    "swc": "architecture/{thread}/swc/{component}.md",
    "compare": "architecture/{thread}/compare",
    "graph_system": "syr/graph/{thread}-system.yaml",
    "graph_pl": "syr/graph/{thread}-pl.yaml",
    "graph_ps": "syr/graph/{thread}-ps.yaml",
    "graph_tree": "syr/graph/{thread}-tree.yaml",
}

ALLOWED = {k: {"thread"} for k in DEFAULTS}
ALLOWED.update(rulings={"thread", "level"}, page={"thread", "gate"}, answers={"thread", "gate"},
               ral={"thread", "module"}, swc={"thread", "component"})
REQUIRED = {"rulings": "level", "page": "gate", "answers": "gate", "ral": "module", "swc": "component"}
FOLDERS = ("inputs", "placement", "ledgers", "requests", "check", "gate", "views", "compare")
GRAPHS = ("system", "pl", "ps", "tree")
SEG = r"[A-Za-z0-9_.-]+"
_PH = re.compile(r"\{([^{}]*)\}")


def errors(cfg):
    """[message] of the field `layout`: placeholders, path form, and the siblings of SYRA.R229."""
    lay = (cfg or {}).get("layout")
    if lay is None:
        return []
    if not isinstance(lay, dict):
        return ["layout: not a mapping"]
    out = []
    for k, v in lay.items():
        if k not in DEFAULTS:
            out.append(f"layout.{k}: no such key (keys: {', '.join(DEFAULTS)})")
            continue
        if not isinstance(v, str) or not v.strip():
            out.append(f"layout.{k}: not a non-empty path")
            continue
        bad = sorted(set(_PH.findall(v)) - ALLOWED[k])
        if bad:
            out.append(f"layout.{k}: placeholder {', '.join('{' + b + '}' for b in bad)} not allowed here "
                       f"(allowed: {', '.join('{' + a + '}' for a in sorted(ALLOWED[k]))})")
        if k in REQUIRED and "{" + REQUIRED[k] + "}" not in v:
            out.append(f"layout.{k}: lacks the placeholder {{{REQUIRED[k]}}}")
        p = PurePosixPath(v)
        if v.startswith("/") or ".." in p.parts or "\\" in v or v.endswith("/"):
            out.append(f"layout.{k}: {v} is not a relative path inside the project (no '..', no leading or "
                       "trailing '/')")
    if out:
        return out
    lt = Layout(cfg, thread="t")
    req, prop = PurePosixPath(lt.template("requests")), PurePosixPath(lt.template("proposals")).parent
    if not (req.name == "requests" and prop.name == "answers" and req.parent == prop.parent):
        out.append(f"layout.proposals, layout.requests: the G1 proposals file must sit in a folder `answers` whose "
                   f"sibling folder `requests` holds the request files (SYRA.R229); got proposals in {prop}, requests "
                   f"in {req}")
    return out


class Layout:
    """The paths of one thread (project-relative strings, '/' separated)."""

    def __init__(self, cfg, thread=None):
        cfg = cfg or {}
        self.th = thread or ((cfg.get("thread") or {}).get("name") or "")
        self.lay = {**DEFAULTS, **{k: v for k, v in (cfg.get("layout") or {}).items() if k in DEFAULTS}}

    def template(self, key):
        return self.lay[key].replace("{thread}", self.th)

    def _f(self, key, **ph):
        t = self.template(key)
        for k, v in ph.items():
            t = t.replace("{" + k + "}", str(v))
        return t

    # ---- folders and the files in them
    def folder(self, key):
        return self.template(key)

    def inputs(self, name=None):
        return self._join("inputs", name)

    def input_form(self):
        return self.inputs("requirements.yaml")

    def manifest(self):
        return self.inputs("manifest.yaml")

    def placement(self, name):
        return self._join("placement", name)

    def ledger(self, name):
        return self._join("ledgers", name)

    def applied(self, gate):
        return self.ledger(f"applied-{gate}.yaml")

    def requests(self, unit=None):
        return self._join("requests", None if unit is None else f"{unit}.yaml")

    def failures(self):
        return self._join("check", "failures.yaml")

    def gate_file(self, gate, kind):
        """`kind`: doubts, lead or sample."""
        return self._join("gate", f"{gate}-{kind}.yaml")

    def views(self):
        return self.folder("views")

    def compare(self, name=None):
        return self._join("compare", name)

    def _join(self, key, name):
        d = self.folder(key)
        return d if name is None else f"{d}/{name}"

    # ---- files
    def issues(self):
        return self._f("issues")

    def ruling(self, level):
        return self._f("rulings", level=level)

    def page(self, gate):
        return self._f("page", gate=gate)

    def answers(self, gate):
        return self._f("answers", gate=gate)

    def proposals(self):
        return self._f("proposals")

    def ral(self, module):
        return self._f("ral", module=module)

    def swc(self, component):
        return self._f("swc", component=component)

    def graph(self, level):
        """The level file of `level` (system, pl, ps) or the tree additions (`tree`)."""
        return self._f("graph_" + level)

    def graphs(self, levels=GRAPHS):
        return [self.graph(lv) for lv in levels]

    # ---- sets of paths
    def reread_folders(self):
        """The folders whose files the digest of a level covers (ADA.R31), in a fixed order, each once."""
        ds = [self.folder("inputs"), self.folder("ledgers"), self.folder("gate"), self._dir("page"),
              self.folder("requests"), self._dir("rulings"), self._dir("answers"), self._dir("proposals"),
              self.folder("check")]
        return list(dict.fromkeys(ds))

    def _dir(self, key):
        """The folder of a file key, cut before its first placeholder other than {thread}."""
        t = self.template(key)
        parts = PurePosixPath(t).parts[:-1]
        keep = []
        for p in parts:
            if "{" in p:
                break
            keep.append(p)
        return "/".join(keep)

    def own_folders(self):
        """The folders that hold the agent's own files of the thread, other than the graph files, each one not
        under another (the namespace of ADA.R7; the written paths of ADA.R96)."""
        ds = [self.folder(k) if k in FOLDERS else self._dir(k)
              for k in ("issues", "inputs", "placement", "ledgers", "requests", "rulings", "check", "gate", "page",
                        "answers", "proposals", "views", "ral", "swc", "compare")]
        ds = [d for d in dict.fromkeys(ds) if d]
        return [d for d in ds if not any(o != d and d.startswith(o + "/") for o in ds)]

    def own_paths(self):
        """The graph files, then the own folders."""
        return self.graphs() + self.own_folders()

    def patterns(self):
        """Regular expressions (unanchored strings) of every path the driver may write (ADA.R4)."""
        e = re.escape

        def tpl(key, **ph):
            t = e(self.template(key))
            for k, v in ph.items():
                t = t.replace(e("{" + k + "}"), v)
            return t
        return [
            e(self.folder("inputs")) + r"/(" + SEG + "/)*" + SEG,
            e(self.folder("placement")) + r"/(pieces\.yaml|sample\.yaml|sample-reading\.md)",
            tpl("issues"),
            e(self.folder("ledgers")) + r"/(design-statements\.yaml|placed-outcomes\.yaml|applied-" + SEG + r"\.yaml)",
            e(self.folder("requests")) + r"/" + SEG + r"\.yaml",
            tpl("rulings", level=r"(system|pl|ps)"),
            e(self.folder("check")) + r"/failures\.yaml",
            e(self.folder("views")) + r"/" + SEG + r"\.md",
            tpl("ral", module=SEG),
            tpl("swc", component=SEG),
            e(self.folder("gate")) + r"/" + SEG + r"-(doubts|lead|sample)\.yaml",
            tpl("page", gate=r"g[12]"),
            tpl("answers", gate=SEG),
            tpl("proposals"),
            e(self.folder("compare")) + r"/(" + SEG + "/)*" + SEG,
        ] + [e(g) for g in self.graphs()]


def spec_dir(cfg, key):
    """The folder of a module's `spec.yaml` and `spec.trace.yaml`: the configuration's `spec` with `{module}`."""
    return (cfg.get("spec") or SPEC).replace("{module}", key)
