"""CA-16 of WI-033: the lead's decisions on the CA-15 questions, within the rules as they stand.

- QA, AD §5 "Outcome at a level" (taken up, "kept with its identifier"), ADA.R118: an outcome `taken-up` that names an
  item other than the piece's own is refused; the piece keeps no outcome and goes to the `takeup` stage.
- QB, AD §3 PL ("the registers by reference by script"), AD §7 Instances, ADA.R34: the `prepare` stage of the PL level
  sets the register list of each PL module of the thread that has none.
- AD §7 Instances, ADA.R63: the `struct` task puts the clocks of a module used more than once on its instance elements.

Made-up fixtures only.
"""
from test_ade5_6_7_12_levels import fresh  # noqa: F401  (fixture)
from test_ade_ca9_request_check import bare_merger


def _placed():
    return {"id": "PLCAAA", "kind": "requirement", "text": "p", "level": "pl", "source": [{"role": "placed", "ref": "x"}]}


def test_a_piece_taken_up_as_another_item_is_refused_and_left_without_an_outcome():
    placed_it = _placed()
    new = {"id": "REQAAN", "kind": "requirement", "text": "n", "level": "pl", "derives-from": ["SYSAAA"]}
    mg = bare_merger({"pl": [placed_it, new]}, {"P01": {"id": "P01", "items": ["PLCAAA"]}}, "pl")
    mg.merge("pl-derive-gain", {"outcomes": [{"piece": "P01", "outcome": "taken-up", "item": "REQAAN"}]}, "derive")
    assert mg.outcomes["outcomes"] == []                          # no outcome: the takeup stage gets the piece
    assert any("P01" in r and "REQAAN" in r and "taken up" in r for r in mg.refused), mg.refused
    assert placed_it.get("status") is None                        # the placed item is not changed


def test_a_piece_taken_up_as_its_own_item_keeps_its_outcome():
    placed_it = _placed()
    mg = bare_merger({"pl": [placed_it]}, {"P01": {"id": "P01", "items": ["PLCAAA"]}}, "pl")
    mg.merge("pl-derive-gain", {"outcomes": [{"piece": "P01", "outcome": "taken-up", "item": "PLCAAA"}]}, "derive")
    assert [o["piece"] for o in mg.outcomes["outcomes"]] == ["P01"] and mg.refused == []


# ---- QB: the register list of a PL module set by script at the PL level's `prepare` (AD §3 PL, §7 Instances, ADA.R34)

def _register_setup(fresh, tmp_path, spec_names=None):
    import yaml
    from archdef.common import load_yaml
    from test_ade11_12_pl_ps import ready
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    regs = fresh / "existing/rtl/gain/regs"
    regs.mkdir(parents=True)
    (regs / "gain.yaml").write_text(yaml.safe_dump({"block": {"name": "GAIN", "registers": [{"name": "CTRL"}]}}))
    (regs / "gain_cfg.yaml").write_text(yaml.safe_dump({"block": {"name": "GAIN_CFG", "registers": [{"name": "VALUE"}]}}))
    (regs / "gain_map.yaml").write_text(yaml.safe_dump({"block": {"name": "GAIN_MAP", "subBlocks": [
        {"name": "GAIN", "blockName": "GAIN"}, {"name": "GAIN_CFG", "blockName": "GAIN_CFG"}]}}))
    for base in (out, fresh):                                  # the effective tree additions: drop gain's list
        tp = base / "syr/graph/widget-tree.yaml"
        if tp.is_file():
            t = load_yaml(tp)
            for f in list((t.get("fields") or {}).values()) + list(t.get("items") or []):
                if isinstance(f, dict) and f.get("register_list") == "regs/gain_cfg.yaml":
                    f.pop("register_list")
            tp.write_text(yaml.safe_dump(t, sort_keys=False))
            break
    pp = next(b / "architecture/widget/placement/pieces.yaml" for b in (out, fresh)
              if (b / "architecture/widget/placement/pieces.yaml").is_file())
    pc = load_yaml(pp)
    for n, f in enumerate(("gain.yaml", "gain_cfg.yaml", "gain_map.yaml")):
        pc["pieces"].append({"id": f"PR{n}", "anchor": f"rtl/gain/regs/{f}#x:1", "kind": "register-list", "text": "r",
                             "outcome": "referenced", "reason": "Referenced to the register list of its module.",
                             "by": "script"})
    pp.write_text(yaml.safe_dump(pc, sort_keys=False))
    sp = fresh / "existing/spec/gain/spec.yaml"
    s = load_yaml(sp)
    s.pop("registers", None)
    if spec_names:
        s["registers"] = {"file": spec_names}
    sp.write_text(yaml.safe_dump(s, sort_keys=False))
    return out


def _gain_list(tmp_path, out):
    from archdef.common import load_yaml
    req = (tmp_path / "calls/widget-run-pl-1/calls/pl-struct-gain.request.md").read_text()
    fields = load_yaml(out / "syr/graph/widget-tree.yaml").get("fields") or {}
    return req, [f["register_list"] for f in fields.values() if str(f.get("register_list")).startswith("existing/")]


def test_the_register_list_a_module_specification_names_is_set_by_script(fresh, tmp_path):
    from test_ade11_12_pl_ps import run
    out = _register_setup(fresh, tmp_path, spec_names="../../rtl/gain/regs/gain_map.yaml")
    assert run("pl", fresh, out) == 0
    req, got = _gain_list(tmp_path, out)
    assert got == ["existing/rtl/gain/regs/gain_map.yaml"]
    assert "existing/rtl/gain/regs/gain_map.yaml" in req                       # the call reads it (registers.yaml)
    assert "existing/rtl/gain/regs/gain.yaml#GAIN.CTRL" in req                 # the map's sub-blocks, by reference
    assert "existing/rtl/gain/regs/gain_cfg.yaml#GAIN_CFG.VALUE" in req


def test_where_no_module_specification_names_one_the_configuration_list_is_set(fresh, tmp_path):
    from test_ade11_12_pl_ps import run
    out = _register_setup(fresh, tmp_path)
    assert run("pl", fresh, out) == 0
    _, got = _gain_list(tmp_path, out)
    assert got == ["existing/rtl/gain/regs/gain_cfg.yaml"]


# ---- the clocks of a module used more than once: on its instance elements (AD §7 Instances, ADA.R63)

def test_the_struct_task_puts_the_clocks_of_a_module_used_more_than_once_on_its_instance_elements():
    from archdef.levels import task_text
    text = " ".join(task_text("struct")[0].split())
    assert "a module used more than once" in text
    assert "`clocks` and `resets` on each instance element" in text


# ---- the SYR output of the whole-document run (CA-16, read only): a condition node; the existing specification path

def test_the_input_form_takes_a_condition_node_with_when_and_no_text():
    import jsonschema
    from archdef.forms import schema
    v = jsonschema.Draft202012Validator({"$ref": "#/$defs/node", "$defs": schema("input")["$defs"]})
    a = [{"passage": "PSGAAA", "version": "v", "section": "1", "exact": "When the port is set the card shall copy", "role": "requirement-table-row"}]
    node = {"id": "NODAAA", "when": "When the port is set", "source": a,
            "children": [{"id": "NODAAB", "text": "the card shall copy the bins", "source": a}]}
    assert [e.message for e in v.iter_errors(node)] == []
    assert list(v.iter_errors({"id": "NODAAC", "source": a}))          # neither `when` nor `text`: refused


def test_the_configuration_check_refuses_an_existing_specification_at_the_generated_path(fresh):
    from archdef import config as CF
    raw = CF.load(fresh)
    raw["existing"]["layout"] = "spec/{module}/spec.yaml"            # the field `spec` is `spec/{module}`
    fails = CF.check(CF.Config(fresh, raw, None))
    assert any(f.startswith("existing.layout:") and "generated" in f for f in fails), fails


def test_the_issues_on_the_thread_rows_are_written_also_with_no_unit():
    from archdef.inputs import build
    pas = [{"id": "PSGAAA", "n": 1, "section": "18.2", "text": "The card shall copy the bins of the port."}]
    anc = [{"section": "18.2", "exact": "The card shall copy the bins", "role": "requirement-table-row"}]
    rec = {"source": {"version": "v1", "hash": "h"}, "passages": pas, "parameters": [],
           "areas": [{"area": "ports", "name": "Ports", "rows": [
               {"id": "REQAAA", "sid": "C-1", "text": "The card shall copy the bins of the port.", "source": anc,
                "tree": [{"id": "NODAAA", "text": "The card shall copy the bins", "source": anc}]},
               {"id": "REQAAB", "sid": "C-2", "text": "Another row.", "source": anc}]}],
           "issues": [{"id": "ISSAAA", "iss": "ISS-1", "subtype": "gap", "concerns": ["NODAAA"], "source": anc},
                      {"id": "ISSAAB", "iss": "ISS-2", "subtype": "gap", "concerns": ["REQAAB"], "source": anc}]}
    cfg = {"thread": {"name": "t", "units": ["6.5"], "requirements": ["REQAAA"]}}
    form = build(rec, cfg)
    assert [i["id"] for i in form["issues"]] == ["ISSAAA"]
