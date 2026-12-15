"""Gate view data against the doubts file and the seeded cases of evaluation §3 (EE6, EE7, EE8, EE10 at L1)."""
from collections import defaultdict

import yaml

from conftest import FIXTURE

GROUPS = {"requirements", "elements", "behaviour", "decisions", "holds"}


def doubts_file(name="g1-doubts.yaml"):
    return yaml.safe_load((FIXTURE / "project/architecture/irrigation/gate" / name).read_text())


# ---------------------------------------------------------------- EE7: group, class, spread, rank
def test_values_read_from_the_doubts_file(fx):
    _, rep, d = fx.build()
    page = {x["n"]: x for x in d["gate"]["doubts"]}
    raw = doubts_file()["doubts"]
    assert len(page) == len(raw) == 30          # no doubt dropped (EE8)
    for r in raw:
        x = page[r["number"]]
        assert (x["group"], x["cls"], x["spread"], x["rank"], x["form"]) == \
            (r["group"], r["class"], r["spread"], r["rank"], r["form"])
        assert x["derived"] == []
    assert rep["derived"] == {} and rep["derived_doubts"] == {}
    assert {g["key"] for g in d["gate"]["groups"]} == GROUPS
    assert "Rank: major doubts first, then by spread" in d["gate"]["rule"]


def independent_spread(fx, changes):
    """The spread computed from the raw files of the fixture, apart from the explorer's model: the changed items and
    every item that names one of them in a link field or a step, transitively."""
    files = ["project/syr/graph/irrigation-system.yaml", "project/syr/graph/irrigation-pl.yaml",
             "project/syr/graph/irrigation-ps.yaml", "project/syr/graph/irrigation-bench.yaml"]
    links = ("derives-from", "realizes", "uses", "held", "assumptions", "supersedes", "allocated-to", "governs",
             "element", "instance-of")
    rev = defaultdict(set)
    items = []
    for f in files:
        items += fx.load(f)["items"]
    items += fx.load("project/syr/tree/product-tree.yaml")["items"]
    syr = fx.load("project/syr/graph/irrigation.yaml")
    for r in syr["rows"]:
        items.append(r)
        stack = [(r["id"], n) for n in r.get("tree") or []]
        while stack:
            parent, n = stack.pop()
            rev[parent].add(n["id"])
            stack += [(n["id"], c) for c in n.get("children") or []]
    items += syr["proposals"]
    for it in items:
        for k in links:
            v = it.get(k) or []
            for t in (v if isinstance(v, list) else [v]):
                rev[t].add(it["id"])
        for st in it.get("steps") or []:
            for k in ("item", "element", "via"):
                if st.get(k):
                    rev[st[k]].add(it["id"])
        for e in it.get("ends") or []:
            rev[e].add(it["id"])
    seen, todo = set(), list(changes)
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += rev[x]
    return len(seen)


def test_derived_values_for_a_file_in_the_trial_form(fx):
    _, rep, d = fx.build("inputs-derived.yaml")
    page = {x["n"]: x for x in d["gate"]["doubts"]}
    x1, x2, x3, x4 = page["X-1"], page["X-2"], page["X-3"], page["X-4"]
    # container named as context: left out with its 40 dependents
    assert x1["spread"] == 2 and "PLE8D9" in x1["context"] and "PLE8D9" not in x1["changes"]
    assert x2["spread"] == 10
    assert x1["cls"] == x2["cls"] == "minor" and x2["rank"] < x1["rank"]
    for x in page.values():
        assert x["spread"] == independent_spread(fx, x["changes"])
        assert set(x["derived"]) >= {"spread", "class", "group", "rank", "form", "changes"}
    # recommendation against a ruling of an earlier gate: major, the ruling and why shown
    assert x3["cls"] == "major" and x3["spread"] < 50
    assert "recommendation against a ruling of an earlier gate" in x3["why_major"]
    assert x3["against"]["text"] == "No: the console is not a safety device." and x3["against"]["why"]
    assert x4["cls"] == "major" and "operational scenario the source does not state" in x4["why_major"]
    # majors first, then spread
    ranks = sorted(page.values(), key=lambda x: x["rank"])
    assert [x["cls"] for x in ranks] == sorted([x["cls"] for x in ranks], key=lambda c: c != "major")
    assert rep["derived"]["spread"] == 5 and set(rep["derived_doubts"]) == set(page)


# ---------------------------------------------------------------- EE8: load bound
def _set_major(fx, n_major):
    f = "project/architecture/irrigation/gate/g1-doubts.yaml"
    doc = fx.load(f)
    for x in doc["doubts"]:
        if x["rank"] == 21:
            x["class"] = "major" if n_major == 21 else "minor"
    fx.dump(f, doc)


def test_21_major_doubts_warn_and_go_on_the_consent_list(fx):
    _set_major(fx, 21)
    _, rep, d = fx.build()
    g = d["gate"]
    assert g["major"] == 21 and len(g["doubts"]) == 30
    assert any("21 major doubts, above the bound of 20" in a for a in g["above"])
    assert any("21 major doubts" in f for f in rep["findings"])
    d21 = next(x for x in g["doubts"] if x["rank"] == 21)
    assert d21["cls"] == "major" and d21["form"] == "consent"
    assert d21["n"] in [e["n"] for e in g["entries"] if e["form"] == "consent"]


def test_20_major_doubts_no_warning(fx):
    _, rep, d = fx.build()
    assert d["gate"]["major"] == 20 and d["gate"]["above"] == [] and rep["findings"] == []


def pad_words(fx, target):
    """Pad the reason of a doubt on the consent list until the words to read are the target."""
    f = "project/architecture/irrigation/gate/g1-doubts.yaml"
    _, _, d = fx.build()
    base = d["gate"]["words"]
    doc = fx.load(f)
    x = next(x for x in doc["doubts"] if x["rank"] == 30)
    x["reason"] = x["reason"] + " " + " ".join(["filler"] * (target - base))
    fx.dump(f, doc)
    return fx.build()


def test_6100_words_warn(fx):
    _, rep, d = pad_words(fx, 6100)
    assert d["gate"]["words"] == 6100
    assert any("6,100 words to read, above the limit of 6,000" in a for a in d["gate"]["above"])
    assert any("6,100 words" in f for f in rep["findings"])


def test_5900_words_no_warning(fx):
    _, rep, d = pad_words(fx, 5900)
    assert d["gate"]["words"] == 5900 and d["gate"]["above"] == [] and rep["findings"] == []


# ---------------------------------------------------------------- EE6: parts of each doubt
def test_parts_of_each_doubt(fx):
    _, _, d = fx.build()
    page = {x["n"]: x for x in d["gate"]["doubts"]}
    for r in doubts_file()["doubts"]:
        x = page[r["number"]]
        assert x["q"] == r["question"]
        assert [o["text"] for o in x["opts"]] == [o["text"] for o in r["options"]]
        assert [bool(o["edit"]) for o in x["opts"]] == [bool(o.get("edit")) for o in r["options"]]
        assert x["rec_i"] == [o["label"] for o in r["options"]].index(r["recommendation"])
        assert x["why"] == r.get("reason", "")
        assert len(x["evidence"]) == len(r["evidence"])
        assert x["changes"] == r["changes"]
    lacking = [x for x in page.values() if x["lacks"]]
    assert [x["lacks"] for x in lacking] == [["reason"]]
    w = d["gate"]["withdrawn"]
    assert w == [{"n": "D-31", "q": "Is the console clock the time base of the schedule?",
                  "why": "Its premise no longer holds: the schedule decision puts the clock in the PS software."}]


def test_cluster_and_ruling(fx):
    _, _, d = fx.build()
    g = d["gate"]
    assert len(g["clusters"]) == 1
    c = g["clusters"][0]
    assert len(c["members"]) == 3 and len(c["differ"]) == 1 and c["question"]
    assert [e["n"] for e in g["entries"]].count(c["lead"]) == 1
    assert not set(c["members"][1:]) & {e["n"] for e in g["entries"]}
    ruled = [x for x in g["doubts"] if x["rulings"]]
    assert ruled and ruled[0]["rulings"][0] == {"gate": "items gate of requirements analysis", "row": "ISS-3",
                                                "text": "No: the console is not a safety device.", "date": "2026-11-30"}


def test_proposals_at_g1(fx):
    _, _, d = fx.build()
    g = d["gate"]
    ps = {p["row"]: p for p in g["proposals"]}
    assert set(ps) == {"P-1", "P-2"}
    assert ps["P-1"]["answer"]["text"] == "Keep: log both the start and the end." and ps["P-1"]["one_by_one"]
    assert ps["P-2"]["answer"] is None and g["propSet"]["text"] == "Every recommendation."
    assert g["propOneByOne"] == 1          # rows of the answers file of the proposals, the set row aside
    assert all(p["request"]["unit"] == "2.3" and p["alloc"] == ["PSW6C7"] for p in ps.values())


def test_proposals_in_the_drivers_request_form_with_earlier(fx):
    """The driver's request file (`unit`, `requests` with proposals by identifier and `earlier`, D-15 of the interface
    agreement with the syr agent): each proposal shown with its request, a carried draft marked `earlier`."""
    inp = fx.load("inputs-g1.yaml")
    rel = "project/architecture/irrigation/requests/9.9.yaml"
    fx.dump(rel, {"unit": "9.9", "requests": [
        {"id": "RQX2Y3", "need": "A made-up need of unit 9.9.", "passages": ["PSD5V6"], "waiting": ["CHC5E6"],
         "proposals": ["PRA8H9", "PRZZ22"], "earlier": ["PRA8H9"]}]})
    inp["proposals"] = [rel]
    fx.dump("inputs-g1.yaml", inp)
    _, _, d = fx.build()
    ps = {p["id"]: p for p in d["gate"]["proposals"]}
    assert set(ps) == {"PRA8H9", "PRZZ22"}
    assert ps["PRA8H9"]["earlier"] is True and ps["PRZZ22"]["earlier"] is False
    assert all(p["request"]["unit"] == "9.9" and p["request"]["text"] == "A made-up need of unit 9.9."
               for p in ps.values())


def test_status_counts_against_the_model(fx):
    _, _, d = fx.build()
    st = d["gate"]["status"]
    rows = {(k, lv): c for k, lv, c in st["rows"]}
    # independent count from the fixture: 12 requirements (7 system, 3 pl, 2 ps), 3 decisions, 4 issues, ...
    assert sum(c for (k, _), c in rows.items() if k == "requirement") == 12
    assert rows[("requirement", "system")] == 7 and rows[("requirement", "pl")] == 3 and rows[("requirement", "ps")] == 2
    assert rows[("decision", "system")] == 3
    assert rows[("parameter", "system")] == 3 and rows[("parameter", "pl")] == 1
    assert sum(c for (k, _), c in rows.items() if k == "issue") == 4
    assert st["open_issues"] == 2 and st["held"] == 3 and st["failures"] == 2
    tree = {(k, lv): c for k, lv, c in st["tree"]}
    assert tree[("interface", "system")] == 4 and sum(c for (k, _), c in tree.items() if k == "element") == 8


# ---------------------------------------------------------------- EE10: answers, outcome, ledger
def test_answers_verbatim_with_date(fx):
    _, _, d = fx.build()
    page = {x["n"]: x for x in d["gate"]["doubts"]}
    text = (fx.arch / "answers/g1.md").read_text()
    for line in text.splitlines()[4:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        x = page[cells[0]]
        assert x["answer"]["text"] == cells[1] and x["answer"]["date"] == cells[2]
        assert cells[1] in text
    assert sum(1 for x in page.values() if x["answer"]) == 3
    # D-3 sends the question to another party: left open with the party asked (current ledger of G1)
    assert page["D-3"]["answer"]["form"] == "open" and page["D-3"]["answer"]["party"] == "hydraulics lead"
    assert d["gate"]["outcome"] is None


def write_all_answers(fx):
    rows = ["| Doubt | Answer | Date |", "|---|---|---|"]
    expect = {"keep": 0, "change": 0, "reject": 0, "open": 0}
    for k in range(1, 31):
        f = ["keep", "change", "reject", "open"][k % 4]
        expect[f] += 1
        text = {"keep": "Keep.", "change": "Change: as option b says.", "reject": "Reject: the source is clear.",
                "open": "Open: ask the hydraulics lead."}[f]
        rows.append(f"| D-{k} | {text} | 2026-12-12 |")
    (fx.arch / "answers/g1.md").write_text("# Answers of gate G1\n\n" + "\n".join(rows) + "\n")
    return expect


def test_outcome_when_every_doubt_is_answered(fx):
    expect = write_all_answers(fx)
    _, _, d = fx.build()
    o = d["gate"]["outcome"]
    assert (o["kept"], o["changed"], o["rejected"], o["open"]) == \
        (expect["keep"], expect["change"], expect["reject"], expect["open"])
    assert {x["n"]: x["party"] for x in o["opened"]}["D-3"] == "hydraulics lead"
    assert all(x["party"] == "hydraulics lead" for x in o["opened"])


def test_ledger_of_the_gate_before(fx):
    _, _, d = fx.build("inputs-g2.yaml")
    led = d["gate"]["ledgers"]
    assert len(led) == 1 and led[0]["gate"] == "G1"
    rows = {r["row"]: r for r in led[0]["rows"]}
    assert rows["D-2"]["changed"] == ["RPA2Y3"] and rows["D-2"]["added"] == ["PPA2B4"] and rows["D-2"]["outcome"] == "edit"
    assert rows["D-3"]["party"] == "hydraulics lead" and rows["D-3"]["issue"] == "ISF7R8"
    assert rows["D-2"]["date"] == "2026-12-11"
    items = d["items"]
    assert items["RPA2Y3"]["ch"] == [{"gate": "G1", "row": "D-2"}] and items["PPA2B4"]["ch"] == [{"gate": "G1", "row": "D-2"}]
    assert not any("ch" in v for k, v in items.items() if k not in ("RPA2Y3", "PPA2B4"))
    assert items["RPA2Y3"]["ans"][0]["text"] == "Change: allocate the open command to each valve driver instance, not to the type."


def test_g2_page(fx):
    _, rep, d = fx.build("inputs-g2.yaml")
    assert d["meta"]["levels"] == ["pl", "ps"] and len(d["gate"]["doubts"]) == 6
    assert d["gate"]["proposals"] == []
    assert d["items"]["RPA2Y3"]["rul"][0]["text"].startswith("Change: allocate")


def test_ledger_of_the_current_gate_leaves_an_answer_open(fx):
    """An answer the ledger of the current gate records as sent to another party is left open, with the party asked,
    whatever form its words take (EXP.R48)."""
    f = fx.arch / "answers/g1.md"
    f.write_text(f.read_text().replace("| D-3 | Open: ask the hydraulics lead which flow limit each valve takes. |",
                                       "| D-3 | Keep, once the flow limit is known. |"))
    _, _, d = fx.build()
    a = {x["n"]: x["answer"] for x in d["gate"]["doubts"]}["D-3"]
    assert a["text"] == "Keep, once the flow limit is known." and a["form"] == "open" and a["party"] == "hydraulics lead"
