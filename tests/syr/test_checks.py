"""Test cases TC-1 to TC-24 (evaluation §3): every check of SYRA.R32 fails on its seeded bad input."""
import yaml
import re

from conftest import base_graph, deep, item, lines_of

from syr import checks as C
from syr import packet as PK
from syr.common import dump_yaml


def a(sec, ex, role="text", v="1.0"):
    return {"version": v, "section": sec, "exact": ex, "role": role}


def new(iid, kind, sec="2.1", ex="The buffer holds 64 frames.", **kw):
    return {"id": iid, "kind": kind, "text": kw.pop("text", "A made-up item."), "source": [a(sec, ex)], **kw, "status": "draft", "level": "system"}


def test_tc_00_base_graph_passes(pj, check_graph):
    code, out = check_graph(base_graph(pj))
    assert code == 0 and not lines_of(out, "FAIL"), out


def test_tc_01_graph_schema(pj, check_graph):
    g = base_graph(pj)
    g["items"] += [
        {k: v for k, v in new("BADAA2", "requirement", type="functional").items() if k != "source"},  # an item without source
        new("BADAA3", "requirement"),  # a requirement without type
        new("BADAA4", "decision", subtype="allocation"),  # an allocation decision without element
        new("BADAA5", "issue"),  # an issue item without iss
        new("BADAA6", "parameter"),  # a parameter without value
        new("BADAA7", "decision", subtype="design", type="functional"),  # a decision with type
    ]
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.schema")
    assert code == 2 and len(f) == 6, f
    for iid in ("BADAA2", "BADAA3", "BADAA4", "BADAA5", "BADAA6", "BADAA7"):
        assert sum(iid in x for x in f) == 1, (iid, f)


def test_tc_02_apply_and_verification_on_parameter_and_decision(pj, check_graph):
    g = base_graph(pj)
    for iid in ("PAAAA4", "DAAAA5"):
        item(g, iid).update(apply="set at build time", verification={"method": "inspection"})
    code, out = check_graph(g)
    assert code == 0 and not lines_of(out, "FAIL"), out


def test_tc_03_graph_vocabulary(pj, check_graph):
    g = base_graph(pj)
    item(g, "DAAAA5")["status"] = "candidate"
    item(g, "RAAAA3")["type"] = "design constraint"
    item(g, "XAAAA6")["area"] = "nowhere"
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.vocabulary")
    assert code == 2 and len(f) == 3, f
    assert any("DAAAA5 status: 'candidate'" in x for x in f)
    assert any("RAAAA3 type: 'design constraint'" in x for x in f)
    assert any("XAAAA6 area: 'nowhere'" in x for x in f)
    assert not lines_of(out, "FAIL graph.schema")


def test_tc_04_graph_link_kind(pj, check_graph):
    g = base_graph(pj)
    item(g, "RAAAA2")["uses"] = ["XAAAA6"]
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.link-kind")
    assert code == 2 and len(f) == 1 and "RAAAA2 (requirement) uses XAAAA6 (context)" in f[0], out


def test_tc_05_graph_direction(pj, check_graph):
    g = base_graph(pj)
    item(g, "XAAAA6")["derives-from"] = ["RAAAA2"]
    code, out = check_graph(g)
    assert code == 2 and len(lines_of(out, "FAIL graph.direction")) == 1, out
    assert "OK graph.link-kind" in out


def test_tc_06_graph_dangling(pj, check_graph):
    g = base_graph(pj)
    item(g, "RAAAA2")["uses"] = ["ZZZZZZ"]
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.dangling")
    assert code == 2 and len(f) == 1 and "ZZZZZZ" in f[0], out


def test_tc_07_graph_cycle(pj, check_graph):
    g = base_graph(pj)
    item(g, "RAAAA2")["derives-from"] = ["RAAAA3"]
    item(g, "RAAAA3")["derives-from"] = ["RAAAA2"]
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.cycle")
    assert code == 2 and len(f) == 1 and "RAAAA2" in f[0] and "RAAAA3" in f[0], out


def test_tc_08_graph_quote(pj, check_graph):
    g = base_graph(pj)
    item(g, "RAAAA2")["source"][0]["exact"] = "The router shall provide two frame portz."  # one character changed
    item(g, "XAAAA6")["source"][0]["section"] = "1.1"  # the quote is only in another section
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.quote")
    assert code == 2 and len(f) == 2, f
    assert any(x.startswith("FAIL graph.quote: RAAAA2") for x in f) and any(x.startswith("FAIL graph.quote: XAAAA6") for x in f)


def test_tc_08_graph_quote_new_source_version(pj, check_graph):
    """SYRA.R63: anchors of version 1 under a configured version 2 in which one quote changed and one vanished."""
    html = pj.read("sources/spec.html")
    html = html.replace("<p>The buffer holds 64 frames.</p>", "<p>The buffer holds 128 frames.</p>")
    html = html.replace("<ul><li>The buffer holds 64 frames.</li></ul>", "<ul><li>The buffer holds 128 frames.</li></ul>")
    html = html.replace("<p>The port buffer shall be placed inside the controller block.</p>\n", "")
    pj.set_source(html, version="2.0")
    g = base_graph(pj)
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.quote")
    assert code == 2 and len(f) == 2, f
    assert any("XAAAA6" in x and "changed in version 2.0" in x for x in f), f
    assert any("DAAAA5" in x and "vanished in version 2.0" in x for x in f), f


def test_tc_09_graph_coverage(pj, check_graph):
    g = base_graph(pj)
    g["without_item"] = [s for s in g["without_item"] if s["exact"] != "The clock of the ports is given in §1.1."]  # neither cited nor listed
    g["without_item"].append({"version": "1.0", "section": "2.1", "exact": "The buffer holds 64 frames."})  # cited and listed
    item(g, "RAAAA2")["source"] = item(g, "RAAAA2")["source"][:1]  # the row RQ-1 citing the chapter not cited
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.coverage")
    assert code == 2 and len(f) == 3, f
    assert any(f"passage {pj.n('The clock of the ports')} of chapter 2 is cited by no item" in x for x in f)
    assert any(f"passage {pj.n('The buffer holds')} of chapter 2 is cited by an item and on without_item" in x for x in f)
    assert any("row `RQ-1`" in x for x in f)


def test_tc_10_graph_tree_ref(pj, check_graph):
    g = base_graph(pj)
    item(g, "DAAAA5")["element"] = "NOPE22"
    code, out = check_graph(g)
    f = lines_of(out, "FAIL graph.tree-ref")
    assert code == 2 and len(f) == 1 and "NOPE22" in f[0]


def test_tc_11_graph_information(pj, check_graph):
    g = base_graph(pj)
    item(g, "RAAAA2")["text"] = "While idle, the router shall provide two frame ports, TBD."
    item(g, "RAAAA3")["text"] = "While running, each port shall transfer frames at the rate PORT_RATE."
    item(g, "XAAAA6")["text"] = "The buffer holds 64 frames, TBD."
    g["items"].append(new("RAAAA9", "requirement", type="functional", area="ports", text="While running, the router shall hold 64 frames."))
    g["items"].append(new("PAAAA9", "parameter", value="64", area="ports", text="BUFFER_SIZE"))
    item(g, "DAAAA5")["uses"] = ["PAAAA9"]
    code, out = check_graph(g)
    assert code == 0, out
    assert any(re.match(r"INFO graph.tbx: 2 items", x) for x in out), out
    assert any(re.match(r"INFO graph.placement: 1 parameters", x) for x in out), out
    assert any(x.startswith("INFO graph.ears: requirement:") and "While 3" in x for x in out), out


def test_tc_12_held_by_open_issue(pj, check_graph):
    g = base_graph(pj)
    g["items"].append(new("BADAA3", "requirement"))  # TC-1's requirement without type
    g["items"].append(new("QAAAA9", "issue", iss="ISS-5", concerns=["BADAA3"]))
    code, out = check_graph(g)
    held = lines_of(out, "HELD graph.schema")
    assert code == 0 and len(held) == 1 and held[0].endswith("(ISS-5)") and not lines_of(out, "FAIL"), out
    # the issue closed: the finding fails
    pj.write("reference/earlier-issues.md", pj.read("reference/earlier-issues.md").replace("| architect | open | |", "| architect | closed | Fixed. |"))
    code, out = check_graph(g)
    assert code == 2 and len(lines_of(out, "FAIL graph.schema")) == 1, out
    # open in the earlier issues file and closed in the file new issues go to (SYRA.R70): fails
    pj.write("reference/earlier-issues.md", pj.read("reference/earlier-issues.md").replace("| architect | closed | Fixed. |", "| architect | open | |"))
    pj.write("syr/issues.md", pj.read("syr/issues.md").rstrip("\n") + "\n| ISS-5 | Is the buffer size fixed? | earlier | architect | closed | Fixed. |\n")
    code, out = check_graph(g)
    assert code == 2 and len(lines_of(out, "FAIL graph.schema")) == 1 and not lines_of(out, "HELD"), out


# ---------------------------------------------------------------- product-tree file
def tree_run(pj, capsys, tree):
    pj.write_yaml("syr/border/test-tree.yaml", tree)
    capsys.readouterr()
    code = pj.syr("check", "tree", "syr/border/test-tree.yaml")
    return code, capsys.readouterr().out.splitlines()


def t_item(tree, iid):
    return next(i for i in tree["items"] if i["id"] == iid)


def test_tc_13_tree_schema_and_id(pj, capsys):
    code, out = tree_run(pj, capsys, pj.tree)
    assert code == 0 and not lines_of(out, "FAIL"), out
    t = deep(pj.tree)
    del t_item(t, "OSCAAA")["origin"]
    t["items"].append(deep(t_item(t, "HOSTAA")))
    code, out = tree_run(pj, capsys, t)
    assert code == 2 and len(lines_of(out, "FAIL tree.schema")) == 1 and "OSCAAA" not in "".join(lines_of(out, "FAIL tree.id"))
    assert len(lines_of(out, "FAIL tree.id")) == 1 and "HOSTAA used twice" in lines_of(out, "FAIL tree.id")[0], out


def test_tc_14_tree_soi_and_parent(pj, capsys):
    def case(edit, check):
        t = deep(pj.tree)
        edit(t)
        code, out = tree_run(pj, capsys, t)
        assert code == 2 and len(lines_of(out, f"FAIL {check}")) == 1, (check, out)
        return lines_of(out, f"FAIL {check}")[0]
    case(lambda t: t_item(t, "ROUTER").pop("soi"), "tree.soi")  # no system of interest
    case(lambda t: (t_item(t, "CTRLAA").update(soi=True), t_item(t, "CTRLAA").pop("parent")), "tree.soi")  # two
    assert "has a parent" in case(lambda t: t_item(t, "ROUTER").update(parent="CTRLAA"), "tree.soi")  # one with a parent
    assert "parent ZZZZZZ missing" in case(lambda t: t_item(t, "PORTAA").update(parent="ZZZZZZ"), "tree.parent")
    assert "cycle" in case(lambda t: (t_item(t, "PORTAA").update(parent="OSCAAA"), t_item(t, "OSCAAA").update(parent="PORTAA")), "tree.parent")
    assert "does not reach the system of interest" in case(lambda t: t_item(t, "CTRLAA").pop("parent"), "tree.parent")


def test_tc_15_tree_ends(pj, capsys):
    for edit, word in ((lambda t: t_item(t, "LINKAA").update(ends=["ROUTER"]), "missing"),
                       (lambda t: t_item(t, "LINKAA").update(ends=["ROUTER", "ROUTER"]), "both ends are ROUTER"),
                       (lambda t: (t["items"].append({**deep(t_item(t, "HOSTAA")), "id": "HOSTBB", "name": "Second host"}),
                                   t_item(t, "LINKAA").update(ends=["HOSTAA", "HOSTBB"])), "both ends are external")):
        t = deep(pj.tree)
        edit(t)
        code, out = tree_run(pj, capsys, t)
        f = lines_of(out, "FAIL tree.ends")
        assert code == 2 and len(f) == 1 and word in f[0], out


def test_tc_16_tree_owner(pj, capsys):
    t = deep(pj.tree)
    t_item(t, "OSCAAA")["owner"] = "SYA"  # on a given element
    t_item(t, "PORTAA")["owner"] = "SYR"  # a value other than SYA on a developed element
    code, out = tree_run(pj, capsys, t)
    f = lines_of(out, "FAIL tree.owner")
    assert code == 2 and len(f) == 2 and any("OSCAAA" in x for x in f) and any("PORTAA" in x and "'SYR'" in x for x in f), out
    assert not lines_of(out, "FAIL tree.schema")


def test_tc_17_tree_document(pj, capsys):
    raw = bytearray(pj.path("reference/earlier-issues.md").read_bytes())
    raw[-2] = ord("X")  # one byte changed
    pj.path("reference/earlier-issues.md").write_bytes(bytes(raw))
    t = deep(pj.tree)
    t["documents"]["gone"] = {"file": "sources/gone.pdf", "sha256": "0" * 64, "form": "pdf"}
    code, out = tree_run(pj, capsys, t)
    f = lines_of(out, "FAIL tree.document")
    assert code == 2 and len(f) == 2 and any("issues: SHA-256" in x for x in f) and any("gone: sources/gone.pdf missing" in x for x in f), out


def test_tc_18_tree_source(pj, capsys):
    t = deep(pj.tree)
    t_item(t, "PORTAA")["sources"][0]["section"] = "1"  # an HTML quote outside its section
    t_item(t, "HOSTAA")["sources"][0]["page"] = 2  # a PDF phrase on another page than cited
    t_item(t, "LINKAA")["sources"].append({"doc": "issues", "issue": "ISS-99", "quote": "duplex"})  # an unknown issue number
    t_item(t, "CTRLAA")["sources"].append({"doc": "issues", "issue": "ISS-3", "quote": "a quote not in the row"})
    code, out = tree_run(pj, capsys, t)
    f = lines_of(out, "FAIL tree.source")
    assert code == 2 and len(f) == 4, out
    for w in ("PORTAA source main: quote not in a passage of section 1", "HOSTAA source guide: phrase not on page 2",
              "issue ISS-99 unknown", "CTRLAA source issues: quote not in the answer of ISS-3"):
        assert any(w in x for x in f), (w, f)
    # OSCAAA cites "The oscillator provides the reference clock.", broken by a hyphen at a line end of page 2: passes
    assert not any("OSCAAA" in x for x in f)


def test_tc_19_tree_lists(pj, capsys):
    t = deep(pj.tree)
    t["exclusions"] = []  # the entry Fan is neither covered nor excluded
    lists = deep(pj.lists)
    lists["entries"][0]["page"] = 3  # Controller is not on page 3
    pj.write_yaml("syr/border/guide-lists.yaml", lists)
    code, out = tree_run(pj, capsys, t)
    f = lines_of(out, "FAIL tree.lists")
    assert code == 2 and len(f) == 2 and any("'Fan' neither covered" in x for x in f) and any("'Controller' not on page 3" in x for x in f), out


# ---------------------------------------------------------------- functional-area file
def areas_run(pj, capsys, text):
    pj.write("syr/areas/areas.yaml", text)
    capsys.readouterr()
    code = pj.syr("check", "areas")
    return code, capsys.readouterr().out.splitlines()


def test_tc_20_areas_mapped_and_used(pj, capsys):
    text = pj.read("syr/areas/areas.yaml")
    text = text.replace('  "2.2": {area: ports}\n', "")  # an unmapped section
    text = text.replace('  "2.1": {area: ports}\n', '  "2.1": {area: ports}\n  "2.1": {area: timing}\n')  # a section key twice
    text = text.replace('  "A": {area: none, note: table chapter}\n', '  "A": {area: none}\n  "9": {area: ports}\n')  # none without a note; unknown
    text = text.replace("sections:\n", "  - id: spare\n    name: Spare\n    subject: nothing\n    basis: [PORTAA]\nsections:\n")
    code, out = areas_run(pj, capsys, text)
    f = lines_of(out, "FAIL areas.mapped")
    assert code == 2 and len(f) == 4, out
    for w in ("section 2.1 mapped twice", "section 2.2 not mapped", "section 9 is not a section of the source", "section A: area none without a note"):
        assert any(w in x for x in f), (w, f)
    u = lines_of(out, "FAIL areas.used")
    assert len(u) == 1 and "'spare'" in u[0]


def test_tc_21_areas_basis_and_name(pj, capsys):
    extra = ""
    for i, (aid, name, basis) in enumerate((("empty", "Empty", "[]"), ("wrongbasis", "Wrong basis", "[NOPE22]"), ("perf", "Performance", "[PORTAA]"),
                                            ("plogic", "Programmable logic", "[PORTAA]"), ("chips", "Clock_chips", "[PORTAA]"))):
        extra += f"  - id: {aid}\n    name: {name}\n    subject: made up\n    basis: {basis}\n"
    text = pj.read("syr/areas/areas.yaml").replace("sections:\n", extra + "sections:\n")
    text += "".join(f'  "1.{k}": {{area: {a}}}\n' for k, a in [])
    code, out = areas_run(pj, capsys, text)
    b, n = lines_of(out, "FAIL areas.basis"), lines_of(out, "FAIL areas.name")
    assert code == 2 and len(b) == 2 and len(n) == 3, out
    assert any("'empty': empty basis" in x for x in b) and any("NOPE22" in x for x in b)
    assert any("'Performance' is the requirement type" in x for x in n)
    assert any("'Programmable logic' is the discipline word" in x for x in n)
    assert any("'Clock_chips' is the discipline word 'clock chips'" in x for x in n)


# ---------------------------------------------------------------- calls
def chapter_units(pj):
    from syr.config import Workspace, load
    ws = Workspace(pj.root)
    cfg = load(ws)
    return PK.units(PK.build(cfg, ws, "2"))


def test_tc_22_call_triage(pj):
    from conftest import good_triage
    t = good_triage(pj)
    ps = pj.chapter_passages()
    del t["triage"][str(ps[0]["n"])]  # a passage missing
    t["triage"]["999"] = "information"  # an extra passage
    t["triage"][str(ps[1]["n"])] = "other"  # category other
    f = C.check_triage(t, ps)
    assert len(f) == 3 and all(x.line().startswith("FAIL call.triage") for x in f)
    assert {x.passage for x in f} == {ps[0]["n"], 999, ps[1]["n"]}


def test_tc_23_call_candidates(pj):
    from conftest import good_items, good_triage
    units = chapter_units(pj)
    tri = good_triage(pj)["triage"]
    c = good_items(pj)
    c["items"].append(deep(c["items"][0]))  # a key twice
    c["items"][1]["source"][0]["passage"] = "999"  # an unknown passage
    c["items"][2]["source"][0]["role"] = "table"  # role table
    c["items"][3]["source"][0]["exact"] = "a quote not in its passage"  # a quote not in its passage
    c["items"] = [i for i in c["items"] if i["key"] != "c5"]  # a content passage neither cited nor under no_item
    c["no_item"].append({"passage": str(pj.n("The router shall provide two")), "reason": "both"})  # one in both
    c["items"] = [i for i in c["items"] if i["key"] != "c6"]  # a row citing the chapter neither cited nor under no_item
    f = [x.line() for x in C.check_candidates(c, units, tri, "2")]
    assert all(x.startswith("FAIL call.candidates") for x in f)
    for w in ("key c1 given 2 times", "c2: passage 999 is not a passage given", "c3: role 'table'", "c4: quote 'a quote not in its passage'",
              f"passage {pj.n('The buffer holds')} of chapter 2 is neither cited nor under no_item",
              f"passage {pj.n('The router shall provide two')} of chapter 2 is cited and under no_item",
              "row `OI-1`"):
        assert sum(w in x for x in f) == 1, (w, f)
    # the unknown passage of c2 leaves its passage uncited
    assert len(f) == 8 and any(f"passage {pj.n('Each port shall')} of chapter 2 is neither" in x for x in f)


def test_tc_24_call_comparison():
    reply = {"pairs": [{"old": "E-1", "new": ["RAAAA2"], "difference": "same"}, {"old": "E-1", "new": [], "difference": "missing"},
                       {"old": "E-3", "new": ["ZZZZZZ"], "difference": "similar"}], "new_only": []}
    f = [x.line() for x in C.check_comparison(reply, ["E-1", "E-2", "E-3"], {"RAAAA2"})]
    assert all(x.startswith("FAIL call.comparison") for x in f)
    assert sum("earlier requirement E-1 paired 2 times" in x for x in f) == 1
    assert sum("earlier requirement E-2 paired 0 times" in x for x in f) == 1
    assert sum("ZZZZZZ is not an item of the graph" in x for x in f) == 1
    assert sum("difference 'similar'" in x for x in f) == 1
    assert len(f) == 4


def test_tc_24_new_only_forms():
    """`new_only` as ids or as `new` and `note` (the form of the pilot's recorded replies, specification §2.4)."""
    from syr.adapter import parse_reply
    reply = {"pairs": [{"old": "E-1", "new": ["RAAAA2"], "difference": "same"}],
             "new_only": ["RAAAA3", {"new": "QQQQQ2", "note": "Agent: no earlier requirement."}]}
    text = "```yaml\n" + yaml.safe_dump(reply) + "```\n"
    assert parse_reply(text, "reply-comparison")[1] == "ok"
    f = [x.line() for x in C.check_comparison(reply, ["E-1"], {"RAAAA2", "RAAAA3"})]
    assert f == ["FAIL call.comparison: new_only QQQQQ2 is not an item of the graph"]
