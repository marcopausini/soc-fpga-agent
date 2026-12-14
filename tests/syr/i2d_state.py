"""Fixtures of part I2d (views, review page, answers, earlier outputs): a made-up state of the graph files of the
fixture project, in the forms of specification §2.4, as the import, the split and the reconcile of unit 2.1 would
leave them; no project content (SYRA.R57). The files are in `fixtures/i2d/`:

- `graph/io.yaml`: rows DUT-IF-01 (cites §2.1), DUT-IF-02 (§2.1, §2.2), DUT-IF-03 (§2.2, §4.1), DUT-IF-06 (§2.1a,
  taken as §2.1, SYRA.R205; `element` the draft product-tree element), each with a tree; DUT-IF-02 with a reworded
  node whose subject is not the system (SYRA.R122); the withdrawn row DUT-IF-07 `rejected`; two proposals of unit 2.1,
  the second quoting two passages; DUT-IF-02 with an `ext-ref`;
- `graph/control.yaml`, `graph/power.yaml`, `graph/none.yaml`: DUT-DBG-04, DUT-PWR-05 (TBD), DUT-GEN-08 (no tree);
- `graph/parameters.yaml`: P_VMIN, P_BAUD;
- `graph/issues.yaml`: findings ISS-14 (packed, with a reworded text, on node NBBBC2 of DUT-IF-02), ISS-15
  (contradiction, on DUT-IF-01 and DUT-IF-06), ISS-16 (ambiguous, on DUT-IF-03), ISS-17 (assumption, on DUT-IF-01);
- `issues-rows.md`: their rows, appended to the file new issues go to.

The stated rows carry the identifiers the import adopts from `syr/stated/graph.yaml` (SYRA.R114). Every graph file
passes its schema (`test_i2d_state_forms`).
"""
import shutil
from pathlib import Path

from syr import forms
from syr.common import load_yaml

HERE = Path(__file__).resolve().parent / "fixtures" / "i2d"
GRAPH = ("io", "control", "power", "none", "parameters", "issues")

IF01, IF02, IF03, IF06, IF07, DBG04, PWR05, GEN08 = "765HSU", "S829ZV", "6FR5ID", "7OUVF4", "WDGGG2", "GLZAYU", "CE6U43", "SJB6AG"
N01, N02, N02A, N02B, N03, N06 = "NAAAA2", "NBBBA2", "NBBBB2", "NBBBC2", "NCCCA2", "NFFFA2"
PROP_A, PROP_B = "PRAAA2", "PRBBB2"


def install(project, commit=True):
    """Copy the graph files into the project, append the issue rows; commit on `run` (the guard of SYRA.R188)."""
    for name in GRAPH:
        shutil.copyfile(HERE / "graph" / f"{name}.yaml", project.path(f"syr/graph/{name}.yaml"))
    issues = project.path("syr/issues.md")
    issues.write_text(issues.read_text(encoding="utf-8") + (HERE / "issues-rows.md").read_text(encoding="utf-8"),
                      encoding="utf-8")
    if commit:
        project.commit_all("i2d: graph state of unit 2.1")
    return project


def graph(project, name, out=None):
    root = out if out is not None else project.root
    return load_yaml(Path(root) / f"syr/graph/{name}.yaml")


def find(data, ident):
    """The item of a graph file with an identifier, wherever it stands."""
    for kind, it, _ in forms.walk_graph(data, "graph"):
        if it.get("id") == ident:
            return it
    for it in (data or {}).get("issues") or []:
        if it.get("id") == ident:
            return it
    return None


def items_record(**kw):
    """The record of gate items-2.1, as `syr reconcile` would hand it to `review.write_gate`."""
    rec = {"gate": "items-2.1", "unit": "2.1", "packet_rows": [IF01, IF02, IF06, IF03], "first_rows": [],
           "findings": [
               {"issue": "ISS-14", "question": "Do the settings held after reset name the baud rate only?",
                "options": [{"key": "a", "text": "The baud rate only", "effect": "reworded"},
                            {"key": "b", "text": "All settings", "effect": "close"},
                            {"key": "c", "text": "Ask the author", "effect": "open"}],
                "recommendation": "a", "reason": "The cell names the settings as a whole."},
               {"issue": "ISS-15", "question": "Is the response time stated twice with another condition?",
                "options": [{"key": "a", "text": "The row governs", "effect": "close"},
                            {"key": "b", "text": f"{IF06} replaced by {IF01}", "effect": f"supersede {IF06}"},
                            {"key": "c", "text": "Ask the author", "effect": "open"}],
                "recommendation": "a", "reason": "The table row is the requirement."},
               {"issue": "ISS-16", "question": "Are the ports disabled or held in reset?",
                "options": [{"key": "a", "text": "Disabled", "effect": "close"},
                            {"key": "b", "text": "Ask the author", "effect": "open"}],
                "recommendation": "a", "reason": "The row says disabled."}]}
    rec.update(kw)
    return rec


def proposals_record(**kw):
    rec = {"gate": "proposals-2.1", "unit": "2.1", "packet_rows": [IF01, IF02, IF06, IF03],
           "proposals": [{"id": PROP_A, "reason": "Stated only in the text of 2.1."},
                         {"id": PROP_B, "reason": "Stated only in the list of 2.1."}]}
    rec.update(kw)
    return rec


def only_checks(monkeypatch, **fns):
    """The check registry holding only the stand-in graph checks given (name with `_` for `.`), so that the tests of
    this part read no check of another part: `only_checks(monkeypatch, graph_number=fn)`."""
    from syr import checks
    monkeypatch.setattr(checks, "_REGISTRY", {k.replace("_", ".", 1): ("graph", f) for k, f in fns.items()})
    monkeypatch.setattr(checks, "load_checks", lambda: None)


def write_gate(project, record, run=None, out=None, commit=True):
    """The page of a gate written as `syr reconcile` or `syr propose` writes it (`review.write_gate`), flushed, and
    committed on `run` in a project run."""
    from syr import review
    s = project.store(out=out)
    review.write_gate(s, record, run=run)
    s.flush()
    if commit and out is None:
        project.commit_all(f"page of {record['gate']}")
    return s


def answer(project, gate, text, out=None):
    """The session's part (SYRA.R55): the answers file written verbatim, then `syr answers <gate>`."""
    root = out if out is not None else project.root
    p = Path(root) / f"syr/answers/{gate}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return project.syr("answers", gate, out=out)


def run_json(project, folder):
    import json
    return json.loads((project.calls / folder / "run.json").read_text(encoding="utf-8"))
