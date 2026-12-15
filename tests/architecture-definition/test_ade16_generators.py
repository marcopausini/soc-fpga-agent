"""ADE16 (ADA.R62 to ADA.R67): the generators on the fixture model, with the module used twice (type element `GAINPL`,
instance elements `GAINLL` and `GAINRR`), and the copies evaluation §4.1 names."""
import copy
import re

from archdef import compare as C
from archdef.checks import products as P
from archdef.checks import rules as R
from archdef.checks import run as CR
from archdef.common import load_yaml
from archdef.generate import listings, spec as S, views as V
from conftest import FIX


def regen(fx):
    """The spec.yaml files of the fixture model as it is now, put in the checker's inputs."""
    m = fx.model()
    for k in fx.specs:
        fx.specs[k] = S.generate(m, k, fx.plm)
    return m


def failing(fx, tmp_path):
    return CR.failing_rules(fx.run(tmp_path))


# ---------------------------------------------------------------------------------------------- ADA.R62 views

def test_each_view_opens_with_its_exceptions(fx):
    files, empty = V.generate(fx.model())
    assert sorted(files) == sorted(n for n, _, _ in V.VIEWS) and empty == []
    for name, text in files.items():
        heads = re.findall(r"^## (.+)$", text, re.M)
        assert heads[:2] == ["Exceptions", "Content"], name
        assert text.startswith(V.MARK)


def test_a_view_lists_what_the_model_lacks_as_exception(fx):
    fx.item("TONEPL")["clocks"][1].pop("reset")
    text = V.generate(fx.model())[0]["clocks-resets.md"]
    exc = text.split("## Exceptions", 1)[1].split("## Content", 1)[0]
    assert "TONEPL" in exc and "None." not in exc


def test_view_with_no_content_says_so(fx):
    fx.item("TONEPL").pop("modes")
    files, empty = V.generate(fx.model())
    assert empty == ["modes-states.md"] and V.view_is_empty(files["modes-states.md"])


# ---------------------------------------------------------------------------------------------- ADA.R63, ADA.R64 spec.yaml

def test_spec_valid_against_the_fixture_schema_and_traced(fx, tmp_path):
    m = regen(fx)
    assert sorted(S.modules(m)) == ["gain", "tone"], "one spec.yaml per developed PL module; none per instance"
    inp = fx.inputs(tmp_path)
    assert R.check_spec_schema(inp) == [] and R.check_spec_trace(inp) == []


def test_spec_files_in_the_fixture_are_the_generated_ones(fx):
    m = fx.model()
    for k in ("gain", "tone"):
        spec, trace = S.generate(m, k, fx.plm)
        assert spec == load_yaml(FIX / f"spec/{k}/spec.yaml") and trace == load_yaml(FIX / f"spec/{k}/spec.trace.yaml")


def test_width_stated_only_in_a_text_is_absent_and_spec_schema_fails(fx, tmp_path):
    for iface, end in (("GNLHST", "GAINLL"), ("GNRXBR", "GAINRR")):
        fx.item(iface)["ports"][end]["signals"][0].pop("width")
    fx.item("PLRAAE")["text"] = "The gain stage shall drive its output samples sixteen bits wide."
    regen(fx)
    out = next(i for i in fx.spec("gain")["interfaces"] if i["name"] == "m_out")
    assert "width" not in out["signals"][0]
    assert failing(fx, tmp_path) == ["spec-schema"]


def test_placed_and_held_requirements_left_out_and_listed(fx):
    m = fx.model()
    gain, gtr = S.generate(m, "gain", fx.plm)
    tone, ttr = S.generate(m, "tone", fx.plm)
    assert {x["id"] for x in gtr["left_out"]} == {"PLRAAF"}, "basis placed"
    assert {x["id"] for x in ttr["left_out"]} == {"PLRAAH"}, "reaches no system item, held by an open issue"
    assert "PLRAAF" not in gtr["ids"].values() and "PLRAAH" not in ttr["ids"].values()
    assert {"id": "PLRAAF", "by": ["ISSPAA"]} in gtr["held"], "the held placed piece of the module"


def test_range_rendered(fx):
    gain, tr = S.generate(fx.model(), "gain", fx.plm)
    mid = next(k for k, v in tr["ids"].items() if v == "PRMSWD")
    assert next(p for p in gain["parameters"] if p["id"] == mid)["range"] == {"minimum": 8, "maximum": 24, "unit": "bit"}


def test_module_used_twice_rendered_from_its_type_and_instances(fx):
    gain, tr = S.generate(fx.model(), "gain", fx.plm)
    assert tr["module"] == "GAINPL" and gain["identity"]["name"] == "gain"
    names = {p["name"]: p["value"] for p in gain["parameters"]}
    assert names["GAIN_L_BASE_ADDRESS"] == "0x1000" and names["GAIN_R_BASE_ADDRESS"] == "0x2000"
    assert names["GAIN_L_GAIN_LEFT_CHANNEL"] == 3 and names["GAIN_R_GAIN_RIGHT_CHANNEL"] == 5
    ports = {i["name"]: i for i in gain["interfaces"]}
    assert set(ports) == {"m_out", "s_axil", "s_in"}, "the ports of the ends of its instance elements"
    assert ports["s_in"]["signals"][0]["width"] == 16 and ports["s_axil"]["signals"][0]["width"] == 32
    assert set(tr["fields"]["/interfaces/0"]) >= {"GAINLL", "GAINRR"}
    assert [c["name"] for c in gain["clocks"]] == ["clk_smp"]
    one = [r for r in gain["requirements"] if r["text"].startswith("For the instance gain_l: ")]
    assert len(one) == 1 and tr["ids"][one[0]["id"]] == "PLRAAD"


def test_instance_width_difference_fails_specification_marks(fx, tmp_path):
    fx.item("GNRXBR")["ports"]["GAINRR"]["signals"][0]["width"] = "PRMAXW"
    regen(fx)
    assert failing(fx, tmp_path) == ["specification-marks"]


def test_absence_of_the_instances_section_reported(fx, tmp_path):
    info = P.info_specification_marks(fx.inputs(tmp_path))
    assert any("no instances section" in x and "gain" in x for x in info)
    plm = copy.deepcopy(fx.plm)
    plm["properties"]["instances"] = {"type": "array"}
    fx.plm = plm
    regen(fx)
    gain = fx.spec("gain")
    assert [i["name"] for i in gain["instances"]] == ["gain_l", "gain_r"]
    assert "GAIN_L_BASE_ADDRESS" not in {p["name"] for p in gain["parameters"]}
    assert not any("no instances section" in x for x in P.info_specification_marks(fx.inputs(tmp_path)))


def test_spec_never_reads_a_fact_from_a_requirement_text(fx):
    before, _ = S.generate(fx.model(), "tone", fx.plm)
    for rid, text in (("PLRAAA", "The tone generator shall produce a 48 kHz tone over a 24-bit port."),
                      ("PLRAAB", "If the step is written twice, the tone generator shall apply it within 9 cycles."),
                      ("PLRAAG", "When the link drains, the tone generator shall stop.")):
        fx.item(rid)["text"] = text
    after, _ = S.generate(fx.model(), "tone", fx.plm)
    # the text is rendered whole and read for nothing else: only the field `text` of a rendered row changes
    drop = lambda rows: [{k: v for k, v in r.items() if k != "text"} for r in rows]
    for k in before:
        if k in ("requirements", "control", "interfaces"):
            assert drop(before[k]) == drop(after[k]), k
        else:
            assert before[k] == after[k], k
    ctl = {r["title"]: r for r in after["control"]}
    assert ctl["Step applied at the next sample"]["ears"] == {"pattern": "event", "condition": "When the step is written"}
    assert ctl["Step applied at the next sample"]["cycle_bound"] == {"value": 1}
    assert ctl["Output held at zero while draining"]["ears"]["pattern"] == "state"


def test_a_control_row_is_one_with_the_field_ears(fx):
    fx.item("PLRAAG").pop("ears")
    spec, _ = S.generate(fx.model(), "tone", fx.plm)
    assert "Output held at zero while draining" not in {r.get("title") for r in spec["control"]}


def test_clocks_of_a_module_with_instances_from_its_instance_elements(fx):
    spec, trace = S.generate(fx.model(), "gain", fx.plm)
    assert spec["clocks"] and "GAINLL" in trace["fields"]["/clocks/0"]
    fx.item("GAINLL").pop("clocks")
    spec2, trace2 = S.generate(fx.model(), "gain", fx.plm)
    assert not spec2["clocks"] and any("GAINLL holds no field `clocks`" in x for x in trace2["information"])


# ---------------------------------------------------------------------------------------------- ADA.R65 losses

def test_loss_counted_fixed_only_where_the_regenerated_spec_holds_it(fx):
    placed = load_yaml(FIX / "existing/spec/gain/spec.yaml")
    m = fx.model()
    before, _ = S.generate(m, "gain", fx.plm)
    lost = C.losses(placed, before)
    assert "/parameters[FIFO_DEPTH]/value" in lost and "/parameters[SAMPLE_WIDTH]/value" not in lost
    # a recorded compare reply claims the loss fixed: it adds the parameter to the model, used by no item, so the
    # regenerated spec.yaml does not hold it
    reply = {"fixed": ["/parameters[FIFO_DEPTH]/value", "/parameters[FIFO_DEPTH]/unit"], "raised": {}}
    fx.add("pl", {"id": "PRMFIF", "kind": "parameter", "text": "FIFO depth", "value": {"all": "64"}, "unit": "word",
                  "derives-from": ["PLRAAE"]})
    after, _ = S.generate(fx.model(), "gain", fx.plm)
    n = C.count(placed, before, after, reply)
    assert "/parameters[FIFO_DEPTH]/value" in n["claimed_not_fixed"] and "/parameters[FIFO_DEPTH]/value" not in n["fixed"]
    # the fix that reaches the spec.yaml: a requirement of the module uses the parameter
    fx.item("PLRAAE")["uses"].append("PRMFIF")
    after2, _ = S.generate(fx.model(), "gain", fx.plm)
    n2 = C.count(placed, before, after2, reply)
    assert "/parameters[FIFO_DEPTH]/value" in n2["fixed"] and not n2["claimed_not_fixed"]


# ---------------------------------------------------------------------------------------------- ADA.R66, ADA.R67

def test_no_register_attribute_in_a_listing(fx):
    m = fx.model()
    for key in ("gain", "tone"):
        text = listings.ral_listing(m, key)
        block = load_yaml(FIX / f"regs/{key}_cfg.yaml")["block"]
        for word in ("addressOffset", "size", "bitWidth", "bitOffset", "RW", "RO"):
            assert not re.search(rf"\b{word}\b", text), (key, word)
        bases = {str(e.get("base_address")) for e in m.tree.instances_of(m.tree.by_key[key]["id"])}
        assert set(re.findall(r"\b0x[0-9A-Fa-f]+\b", text)) <= bases
        for r in block["registers"]:
            assert f"{block['name']}.{r['name']}" in text, "each register by reference"


def test_every_field_of_a_software_component_specification_traced(fx):
    m = fx.model()
    comps = listings.ps_components(m)
    assert comps == ["STORPS"], "the developed PS components by class; the given one, the flow layer and the RAL are not"
    for cid in comps:
        rows = listings.swc_rows(m, cid)
        assert rows and all(tr and all(x in m.by or x in m.tree.by for x in tr) for _, _, tr in rows), cid
        assert listings.swc_spec(m, cid).rstrip().endswith("None.")


def test_untraced_field_listed(fx):
    fx.item("STORPS")["functions"][0].pop("derives-from")
    text = listings.swc_spec(fx.model(), "STORPS")
    assert "function save: purpose" in text.split("## Untraced", 1)[1]
