"""ADE16 (ADA.R62 to ADA.R67) and ADE17 (ADA.R68): the generators and the comparison on the fixture model; ADA.R55 (`archdef
check` runs alone) and ADA.R99, ADA.R100 (no project content)."""
import copy
import re
import subprocess
import sys
from pathlib import Path

import jsonschema
import yaml

from archdef import modelio as M
from archdef.common import Writer, load_yaml
from archdef.generators import compare as GC
from archdef.generators import listings, spec as GS, views as GV
from conftest import CLEAN, FILES, failing_rules

GRAPHS = [CLEAN / FILES[k] for k in ("system", "pl", "ps")]


def model(fx):
    fx.save()
    return M.load_model([fx.root / FILES[k] for k in ("system", "pl", "ps")])["items"], fx.d["tree"]


def gen(fx, key="gain"):
    items, tree = model(fx)
    w = Writer(fx.root, ["specs/*"])
    return GS.generate(key, items, tree, fx.root, w, f"specs/{key}")


def schema_errors(spec):
    s = __import__("json").loads((Path(GS.__file__).parent.parent / "schemas" / "plm-spec.schema.json").read_text())
    return list(jsonschema.Draft202012Validator(s).iter_errors(spec))


def test_each_view_opens_with_its_exceptions_and_cites_ids(fx):
    items, tree = model(fx)
    files, empty = GV.render(GV.Model({"items": items}, tree, (), fx.root))
    assert set(files) == {"pl-structure.md", "clocks-resets.md", "modes-states.md", "budgets.md"} and empty == []
    for name, text in files.items():
        assert text.index("## Exceptions") < text.index("## Content"), name
    assert "instance of" in files["pl-structure.md"] and "base address 0x1000" in files["pl-structure.md"]


def test_a_view_with_no_content_is_reported_empty(fx):
    items, tree = model(fx)
    tree = copy.deepcopy(tree)
    for i in tree["items"]:
        i.pop("modes", None)
    items = [i for i in items if not (i["kind"] == "requirement" and re.match(r"\s*while", i.get("text", ""), re.I))]
    for i in items:
        i.pop("preconditions", None)
    files, empty = GV.render(GV.Model({"items": items}, tree, (), fx.root))
    assert "modes-states.md" in empty and "No content:" in files["modes-states.md"]


def test_spec_of_the_module_used_twice_is_one_file_from_the_type_element(fx):
    spec, trace = gen(fx, "gain")
    assert not schema_errors(spec)
    assert spec["identity"]["name"] == "gain"
    names = [p["name"] for p in spec["parameters"]]
    assert any(n.endswith("BASE_ADDR_GAIN_DL") for n in names) and any(n.endswith("BASE_ADDR_GAIN_UL") for n in names)
    assert any("GAIN_DL" in n or "GAIN_UL" in n for n in names if "BASE" not in n)        # a value that differs per instance
    assert [r["note"] for r in spec["requirements"] if r["id"] == GS.mid("PLREQU")] == ["instance gain_ul"]
    assert any("no instances section" in x for x in trace["information"])
    fields = {k for k in spec if k not in ("format",)}
    assert all(f"/{k}" in trace["fields"] or any(t.startswith(f"/{k}/") for t in trace["fields"]) or not spec[k] for k in fields)


def test_ends_of_the_instances_give_interfaces_signals_and_clocks_and_a_differing_width_fails_marks(fx):
    spec, _ = gen(fx, "gain")
    assert [i["name"] for i in spec["interfaces"]]
    assert any(i["signals"][0]["width"] == 16 for i in spec["interfaces"] if "stream" in i["name"])
    assert spec["clocks"] and spec["clocks"][0]["name"] == "clk_smp"
    from conftest_helpers import marks_width_fault
    marks_width_fault(fx)
    assert failing_rules(fx.check()) == ["spec-marks"]


def test_a_width_stated_only_in_a_requirement_text_is_not_taken(fx):
    for k in ("STROUT", "DATAIF"):
        fx.node(k).pop("signals")
    fx.item("PLREQC")["text"] = "The stream out shall be 24 bits wide."
    spec, trace = gen(fx, "gain")
    assert not any(s["width"] == 24 for i in spec["interfaces"] for s in i["signals"])
    assert not any("PLREQC" in str(v) for k, v in trace["fields"].items() if k.startswith("/interfaces"))


def test_placed_and_held_requirements_are_left_out_and_listed_as_candidates_and_the_range_is_rendered(fx):
    fx.add("pl", {"id": "PLREQH", "kind": "requirement", "type": "functional", "basis": "derived", "text": "A rule that rests on a decision only.",
                  "allocated-to": ["TONEPL"], "derives-from": ["DECDRF"], "held": ["DECDRF"]})
    fx.add("pl", {"id": "ISSHLD", "kind": "issue", "subtype": "gap", "iss": "ISS-98", "text": "An open point.", "concerns": ["PLREQH"]})
    spec, trace = gen(fx, "tone")
    rendered = {trace["ids"][r["id"]] for k in ("requirements", "control") for r in spec[k]}
    assert "PLREQP" not in rendered and "PLREQH" not in rendered and {"PLREQB"} <= rendered
    assert {c["id"] for c in trace["candidates"]} == {"PLREQP", "PLREQH"}
    spec2, _ = gen(fx, "gain")
    assert any(p.get("range") == {"minimum": 8, "maximum": 32, "unit": "bits"} for p in spec["parameters"] + spec2["parameters"])
    assert not schema_errors(spec)


def test_the_generator_reads_no_field_from_requirement_text(fx):
    items, tree = model(fx)
    for i in items:
        if i["kind"] == "requirement":
            i["text"] = "A sentence with the numbers 7 bits and 99 ns and the port word."
    spec, _ = GS.Gen("tone", items, tree, fx.root).run(), None
    assert spec["control"] and spec["control"][0]["cycle_bound"] == {"value": 12}      # from the parameter, not from the text
    assert spec["oracle"]["error_bound"] and any(s["width"] == 16 for i in spec["interfaces"] for s in i["signals"])


def test_a_loss_is_counted_fixed_only_where_the_regenerated_spec_holds_the_fix(fx):
    spec, _ = gen(fx, "gain")
    claims = [{"loss": "L1", "pointer": "/identity/name", "value": "gain"}, {"loss": "L2", "pointer": "/parameters/0/range", "value": {"minimum": 1}}]
    assert GC.losses_fixed(claims, spec) == {"L1": True, "L2": False}


def test_listings_copy_no_register_attribute_and_each_swc_line_is_traced(fx):
    items, tree = model(fx)
    ral = listings.ral_listing(fx.node("TONEPL"), tree, fx.root)
    assert "TONE_CFG.STEP.INC" in ral and not re.search(r"offset|addressOffset|0x[0-9a-f]+|access|\bRW\b|\bRO\b|32 ?bit", ral.split("## Content")[1], re.I)
    for comp in listings.developed_ps_components(tree):
        text = listings.swc_spec(comp, tree, items)
        body = [ln for ln in text.splitlines() if ln.startswith("- ") and "None" not in ln]
        assert body and all(re.search(r"`[A-Z2-9]{6}", ln) for ln in body), comp["id"]


def test_compare_lists_unplaced_pieces_and_decisions_not_reused_and_writes_no_judgement(fx):
    items, _ = model(fx)
    rec = GC.compare(fx.d["pieces"], fx.d["outcomes"], items)
    pieces = {p["id"]: p for p in fx.d["pieces"]["pieces"]}
    unplaced = {p for p, v in pieces.items() if v["outcome"] != "placed"}
    assert {r["piece"] for r in rec["pieces-not-placed"]} == unplaced and unplaced
    assert all(r["reason"] and r["judgement"] == "" for r in rec["pieces-not-placed"] + rec["decisions-not-reused"])
    reused = {r["piece"] for r in fx.d["outcomes"]["rows"] if r.get("item") in ("DECDRF", "DECNEW") and r["outcome"] in ("taken-up", "merged")}
    decisions = {p for p, v in pieces.items() if v["class"] == "decision"}
    assert {r["piece"] for r in rec["decisions-not-reused"]} == decisions - reused
    assert "(to be written)" in GC.render_md(rec) and "Judgement: ." not in GC.render_md(rec)
    rec2 = GC.compare(fx.d["pieces"], fx.d["outcomes"], items, {"p06": "Rightly left out."})
    assert [r["judgement"] for r in rec2["pieces-not-placed"] if r["piece"] == "p06"] == ["Rightly left out."]


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "archdef", *map(str, args)], capture_output=True, text=True)


def test_archdef_check_runs_alone_on_the_fixture_and_exits_2_on_a_failure(fx):
    r = fx.root
    base = [*(r / FILES[k] for k in ("system", "pl", "ps")), "--tree", r / FILES["tree"], "--regs", r, "--passages", r / FILES["passages"],
            "--applied", r / FILES["applied"], "--spec", r / FILES["spec"], "--spec-trace", r / FILES["trace"]]
    ok = run_cli("check", *base)
    assert ok.returncode == 0 and "FAIL" not in ok.stdout and "OK allocation" in ok.stdout, ok.stdout + ok.stderr
    fx.item("PLREQA").pop("allocated-to")
    fx.save()
    bad = run_cli("check", *base)
    assert bad.returncode == 2 and "FAIL allocation" in bad.stdout
    assert run_cli("run", "system").returncode == 1


def test_no_project_content_in_the_package_or_the_tests():
    markers = Path("/home/marco/work/aeo/soc-fpga-sfu/project-markers.txt")
    root = Path(__file__).resolve().parents[2]
    rx = [re.compile(ln.strip()) for ln in markers.read_text().splitlines() if ln.strip() and not ln.startswith("#")] if markers.is_file() else []
    hits = []
    for base in ("tools/architecture-definition", "tests/architecture-definition"):
        for f in (root / base).rglob("*"):
            if f.is_file() and ".venv" not in f.parts and "__pycache__" not in f.parts and f.suffix in (".py", ".yaml", ".md", ".json", ".toml"):
                t = f.read_text(encoding="utf-8", errors="replace")
                hits += [f"{f.name}: {r.pattern}" for r in rx if r.search(t)]
    assert hits == []
    assert not list((root / "tools/architecture-definition/archdef").glob("prompts/*"))   # no prompt yet (ADA.R100: part 2)
