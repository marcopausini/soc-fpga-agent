"""The six defects of the driver found at L2 (WI-031, I3), each on made-up data: D1 `earlier.replace` files that are not
YAML (SYRA.R170), D2 `id` values that are not identifiers (SYRA.R183), D3 identifiers still held by a file of
`earlier.graphs` or `namespace` (SYRA.R170), D4 a sentence child `<sid>/<n>` (SYRA.R219), D5 the condition clause of a
sentence (`graph.condition`), D6 the count of issue items of the import summary (SYRA.R219)."""
import pytest

import i2d_state as st
from support_i2b import edit, fails, import_project, row, run_checks
from syr import earlier, forms, ids as I
from syr.common import Refused, load_yaml

DATE = "2026-12-14"
IO = "syr/graph/io.yaml"


@pytest.fixture
def state(project, monkeypatch):
    st.only_checks(monkeypatch)
    return st.install(project)


def end(project, tmp_path, store=None):
    s = store or project.store()
    earlier.import_end(s, I.new_ids(s, tmp_path / "import-run", 7), DATE)
    s.flush()
    return s


def reserved(project):
    return sorted(r["id"] for r in load_yaml(project.path("syr/stated/reserved.yaml"))["reserved"])


# ---------------------------------------------------------------------------------------------------- D1


def test_d1_replace_files_that_are_not_yaml_are_removed_unread(state, tmp_path):
    """D1: a `.md`, `.py`, `.jsonl` and `.sh` file of `earlier.replace` is removed with no identifier read (a Markdown
    table would not parse as YAML); the `.yaml` files give their identifiers as before."""
    others = {"syr/pilot/notes.md": "| Earlier issue | State |\n|---|---|\n| E1 | open |\n\n- id: ZZZZZ2\n",
              "syr/pilot/run.py": "def f():\n    return {'id': 'ZZZZZ3'}\n",
              "syr/pilot/calls.jsonl": '{"id": "ZZZZZ4"}\n{"id": \n',
              "syr/pilot/run.sh": "#!/bin/sh\necho 'id: ZZZZZ5'\n: [\n"}
    for rel, text in others.items():
        state.write(rel, text)
    state.edit_config(lambda c: c["earlier"]["replace"].extend(others))
    state.commit_all("material of the earlier method")
    end(state, tmp_path)
    assert not any(state.path(r).exists() for r in others)
    assert reserved(state) == ["DAF2VY", "DRD9MQ", "E52JVO"]


@pytest.mark.parametrize("text", ["a: [unclosed\n", "key: 'x\n  - y: z: w\n", "\t- bad: tab\n"])
def test_d1_yaml_file_that_does_not_parse_is_refused_by_name(state, tmp_path, text):
    """D1: a `.yaml` file of `earlier.replace` that does not parse: a named refusal (exit 1 form), no traceback, no write."""
    state.write("syr/pilot/broken.yaml", text)
    state.edit_config(lambda c: c["earlier"]["replace"].append("syr/pilot/broken.yaml"))
    state.commit_all("a broken file")
    s = state.store()
    with pytest.raises(Refused) as e:
        end(state, tmp_path, store=s)
    assert "syr/pilot/broken.yaml" in str(e.value) and "YAML" in str(e.value) and Refused.code == 1
    assert state.path("syr/pilot/broken.yaml").exists()


@pytest.mark.parametrize("doc,expected", [("- id: SCAL22\n- items:\n  - id: SCAL23\n", ["SCAL22", "SCAL23"]),
                                          ("just a scalar\n", []), ("42\n", []), ("a:\n  b:\n    id: SCAL24\n", ["SCAL24"])])
def test_d1_yaml_document_of_any_shape(state, tmp_path, doc, expected):
    """D1: a YAML document of any shape: every `id` value at any depth; a scalar document holds none."""
    state.write("syr/pilot/shape.yaml", doc)
    state.edit_config(lambda c: c["earlier"]["replace"].append("syr/pilot/shape.yaml"))
    state.commit_all("a file of another shape")
    end(state, tmp_path)
    assert not state.path("syr/pilot/shape.yaml").exists()
    assert {r for r in reserved(state) if r.startswith("SCAL")} == set(expected)


# ---------------------------------------------------------------------------------------------------- D2


def test_d2_ids_in_counts_only_identifiers():
    """D2: an `id` value that is not six characters from A-Z and 2-9 is neither counted nor reported."""
    data = {"a": [{"id": "ev"}, {"id": "count"}, {"id": "ABCDE2"}, {"id": "ABCDE1"}, {"id": "abcde2"}, {"id": 234567}]}
    assert forms.ids_in(data) == ["ABCDE2", "234567"]


def test_d2_graph_id_ignores_other_id_values(project, monkeypatch):
    """D2: `graph.id` on a file with `id: ev` three times and `id: count` twice passes; a real identifier twice still fails."""
    pj = import_project(project, monkeypatch)
    edit(pj, IO, lambda g: g.update(extra=[{"id": "ev"}, {"id": "ev"}, {"id": "ev"}, {"id": "count"}, {"id": "count"},
                                           {"id": "REALA2"}, {"id": "REALA2"}]))
    f, _ = run_checks(pj, "graph", ["graph.id"])
    assert fails(f) == [f"FAIL graph.id: identifier REALA2 held 2 times: {IO}, {IO}"]


def test_d2_used_ids_ignores_other_id_values(project, monkeypatch):
    """D2: the identifiers a new one avoids do not include `ev`."""
    pj = import_project(project, monkeypatch)
    edit(pj, IO, lambda g: g.update(extra=[{"id": "ev"}]))
    assert "ev" not in I.used_ids(pj.store())


# ---------------------------------------------------------------------------------------------------- D3


def test_d3_identifier_held_by_a_file_that_stays_is_not_reserved(state, tmp_path):
    """D3: an identifier of a replaced file that a file of `earlier.graphs`, a file of `namespace` or the product tree
    holds is not written to `reserved.yaml`; the others are."""
    state.write_yaml("syr/pilot/other-chapter.yaml", {"rows": [{"id": "DAF2VY"}]})
    state.write_yaml("syr/ns/held.yaml", {"rows": [{"id": "DRD9MQ"}]})
    state.edit_config(lambda c: (c["earlier"]["graphs"].append({"file": "syr/pilot/other-chapter.yaml", "chapter": "9"}),
                                 c["namespace"].append("syr/ns/*.yaml")))
    state.commit_all("files that stay")
    end(state, tmp_path)
    assert reserved(state) == ["E52JVO"]  # DAF2VY: a file of earlier.graphs; DRD9MQ: a file of namespace


def test_d3_identifier_held_by_the_chapter_graph_is_not_reserved_for_a_replaced_file(state, tmp_path):
    """D3: the file of `earlier.graphs` being removed at the end of a chapter does not hold its own identifiers
    against it (SYRA.R173), while another chapter's file does."""
    state.write_yaml("syr/pilot/other-chapter.yaml", {"rows": [{"id": "92VNY4"}]})
    state.edit_config(lambda c: c["earlier"]["graphs"].append({"file": "syr/pilot/other-chapter.yaml", "chapter": "9"}))
    state.commit_all("another chapter")
    s = state.store()
    earlier.chapter_done(s, "3", DATE)
    s.flush()
    assert reserved(state) == sorted(["7M8857", "4TJN8D", "DVI3VR"])


# ---------------------------------------------------------------------------------------------------- D4


def test_d4_sentence_child_of_a_stated_row_resolves_to_its_row(state):
    """D4: `<sid>/<n>` of a stated row resolves to that row; one of no stated row does not."""
    rows = earlier._Rows(state.store())
    assert rows.row("DUT-IF-02") == st.IF02
    assert rows.row("DUT-IF-02/2") == st.IF02 and rows.row("DUT-IF-02/13") == st.IF02
    assert rows.row("NO-SUCH-01/2") is None and rows.row("DUT-IF-02/x") is None


# ---------------------------------------------------------------------------------------------------- D5


def test_d5_condition_clause_opens_the_sentence(project, monkeypatch):
    """D5: a lower-case "when" inside a sentence is not its condition clause, so a reworded text that lacks it passes; a
    sentence opening "When ...," whose reworded text lacks the clause still fails."""
    pj = import_project(project, monkeypatch)
    mid = "The DUT shall answer each host request within 10 µs when the host link is enabled."
    cell = "When the host link is enabled, the DUT shall answer each host request within 10 µs."
    anc_mid = [{"section": "2.1", "exact": mid, "role": "text"}]
    anc_cell = [{"section": "3.2", "exact": cell, "role": "requirement-table-row"}]

    def seed(g):
        row(g, "DUT-IF-01")["tree"] = [
            {"id": "NODEA2", "text": "the DUT shall answer each host request", "source": anc_mid,
             "reworded": "The DUT shall answer each host request within 10 µs."},
            {"id": "NODEB2", "text": "the DUT shall answer each host request", "source": anc_cell,
             "reworded": "The DUT shall answer each host request within 10 µs."}]
    edit(pj, IO, seed)
    f, _ = run_checks(pj, "graph", ["graph.condition"])
    got = fails(f)
    assert len(got) == 1 and got[0].startswith("FAIL graph.condition: NODEB2 reworded lacks the condition clause "
                                                "'When the host link is enabled'"), got


def test_d5_clause_function():
    """D5: the clause of a sentence is read only where the sentence's first word is the keyword, capitalised."""
    from syr.checks import graph as G
    s = "Signal A is held when MODE1, signal B when MODE2, if the DUT is in reset."
    assert G.clause(s) is None
    assert G.clause("If the DUT is in reset, it holds.") == ("if", "If the DUT is in reset")
    assert G.clause("  Where a port exists, it is held.") == ("where", "Where a port exists")
    assert G.clause("when the host link is enabled, x.") is None


# ---------------------------------------------------------------------------------------------------- D6


def test_d6_summary_counts_every_issue_item_and_gives_earlier_findings_apart(project, capsys):
    """D6: the import summary counts every issue item the issue file holds after the import, the earlier findings
    imported apart (here through the dry run, which prints the counts)."""
    assert project.syr("import", "--dry-run") == 0
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("OK import --dry-run"))
    import re
    m = re.search(r"issue items (\d+) \((\d+) of the import, (\d+) earlier findings\)", line)
    assert m, line
    total, mine, earlier_n = map(int, m.groups())
    assert earlier_n > 0 and mine + earlier_n == total


def test_d6_count_without_earlier_findings():
    """D6: no earlier findings imported: the count alone."""
    from types import SimpleNamespace
    from syr.importer import Import
    imp = SimpleNamespace(issue_items=[{}] * 5, counts={})
    Import.count_issue_items(imp, 0)
    assert imp.counts["issue items"] == 5
    Import.count_issue_items(imp, 2)
    assert imp.counts["issue items"] == "5 (3 of the import, 2 earlier findings)"
