"""CA-10 of WI-033: the defects of the second L2 shakedown pass that the specification settles as harness defects.

- The module specifications, their register access layer listings, and the specifications the checks, the gate and
  the compare stage read are those of the developed PL modules of the thread, the modules the configuration `thread`
  names (ADA.R9; AD §11 "the `spec.yaml` of each developed module of the thread"; specification §1, other threads
  not in scope), not every developed PL module of the product tree.

Made-up fixtures only.
"""
from archdef.cli import check_inputs, config, main
from archdef.common import dump_yaml, load_yaml
from archdef.generate import spec as S

OTHER = {"id": "MIXRPL", "kind": "element", "name": "Mixer of another thread", "level": "pl", "key": "mixer",
         "origin": "developed", "owner": "PLA", "parent": "PLFABR"}


def with_other_module(project):
    """The fixture project with a developed PL module that the thread does not name, in the approved product tree."""
    p = project / "syr/product-tree.yaml"
    tree = load_yaml(p)
    tree["items"].append(dict(OTHER))
    p.write_text(dump_yaml(tree), encoding="utf-8")
    return project


def test_generate_writes_the_specifications_of_the_thread_modules_only(project, tmp_path, capsys):
    with_other_module(project)
    out = tmp_path / "out"
    assert main(["generate", "--project", str(project), "--out", str(out)]) == 0, capsys.readouterr().err
    assert (out / "spec/tone/spec.yaml").is_file() and (out / "spec/gain/spec.yaml").is_file()
    assert not (out / "spec/mixer").exists()
    assert not (out / "architecture/widget/ral/mixer.md").exists()


def test_the_modules_of_the_thread_are_those_the_configuration_names(project):
    with_other_module(project)
    cfg = config(project)
    m = check_inputs(project, cfg).model
    assert m.tree.is_pl_module(m.tree.by["MIXRPL"])
    assert S.modules(m, cfg) == ["gain", "tone"]


def test_the_checks_read_no_specification_of_a_module_outside_the_thread(project):
    """In a project run the specification of another thread's module may lie at its configured path: the checks of
    this thread do not read it."""
    with_other_module(project)
    (project / "spec/mixer").mkdir(parents=True)
    (project / "spec/mixer/spec.yaml").write_text(dump_yaml({"format": "spec/1"}), encoding="utf-8")
    names = [n for n, _, _ in check_inputs(project, config(project)).specs]
    assert names and not any("/mixer/" in n for n in names)


# ---------------------------------------------------------------------------------------------- `element` on items

def test_a_reply_item_with_element_is_merged_without_it(tmp_path):
    """AD §7 `element`: "Only where `SYR` writes it ...; this process does not write it"; the graph schema holds no
    `element` on an item (ADA.R50). A reply that carries it on an item (the L2 placement replay carried the trial's
    field on 1,157 items, each a failure of the rule `schema`) is normalised before the merge (ADA.R30): the field is
    dropped, and the item's `allocated-to` or `governs` is kept as the reply gives it."""
    import shutil
    from archdef.checks import run as CR
    from test_ade5_6_7_12_levels import FIX, HERE
    src = HERE / "fixtures/replies/place"
    rep = tmp_path / "replies"
    shutil.copytree(src, rep)
    p = rep / "place-batch-1.yaml"
    text = p.read_text(encoding="utf-8")
    text = text.replace("- key: p02\n  level: pl\n  kind: requirement\n",
                        "- key: p02\n  level: pl\n  kind: requirement\n  element: TONEPL\n  allocated-to: [TONEPL]\n")
    text = text.replace("- key: p04\n  level: pl\n  kind: decision\n",
                        "- key: p04\n  level: pl\n  kind: decision\n  element: GAINPL\n  governs: [GAINPL]\n")
    assert text.count("element: ") == 2
    p.write_text(text, encoding="utf-8")
    project = tmp_path / "project"
    shutil.copytree(FIX, project)
    for lv in ("system", "pl", "ps"):
        (project / f"syr/graph/widget-{lv}.yaml").unlink()
    for d in ("ledgers", "gate", "answers", "views", "ral", "swc", "compare", "check"):
        shutil.rmtree(project / "architecture/widget" / d, ignore_errors=True)
    (project / "architecture/widget/issues.md").unlink()
    shutil.rmtree(project / "spec")
    out = tmp_path / "out"
    assert main(["place", "--project", str(project), "--out", str(out), "--backend",
                 f"replay:{rep / 'map.yaml'}"]) == 0
    items = [it for lv in ("system", "pl", "ps")
             for it in (load_yaml(out / f"syr/graph/widget-{lv}.yaml") or {}).get("items") or []]
    assert items and not [it["id"] for it in items if "element" in it]
    by_text = {it.get("text"): it for it in items}
    assert by_text["The tone runs at the set step."]["allocated-to"] == ["TONEPL"]
    assert "GAINPL" in by_text["The gain register is cleared on read."]["governs"]
    res = CR.run(check_inputs(project, config(project), out), only={"schema"})
    every = [m for m in res["fail"]["schema"] or []] + [m for m, _ in res["held"]["schema"] or []]
    assert not [m for m in every if "'element' was unexpected" in m]


# ---------------------------------------------------------------------------------------------- the decision form

ITEM_FORMS = ("requirement", "parameter", "decision", "context", "issue", "scenario")


def form_sections():
    import re
    from archdef.common import PKG
    text = (PKG / "prompts/forms.md").read_text(encoding="utf-8")
    out = {}
    for kind in ITEM_FORMS:
        sec = re.search(rf"(?ms)^## {kind}\n(.*?)(?=^## |\Z)", text).group(1)
        fields = sec.split("```yaml")[0]
        example = sec.split("```yaml")[1].split("```")[0] if "```yaml" in sec else ""
        out[kind] = (fields, example)
    return out


def test_each_item_form_shows_only_the_links_its_kind_may_start():
    """ADA.R28: a request carries the form of a kind, its fields; the fields of a decision are those of AD §6, and the
    links of AD §7 start at the kinds the link table names (`derives-from` at a requirement, a scenario or a parameter;
    a premise of a decision is an issue of subtype assumption named in `assumptions`, AD §6). The L2 pass held 42
    failures of `link-kind` on decisions that derive from an issue or a decision, the field the decision form showed."""
    import re
    import yaml
    from archdef.checks.rules import LINKS
    for kind, (fields, example) in form_sections().items():
        for link, (frm, _) in LINKS.items():
            if re.search(rf"(?<![\w-]){re.escape(link)} \[", fields):
                assert kind in frm, f"the {kind} form shows the link {link}, which starts at {sorted(frm)} only"
        for it in (yaml.safe_load(example) or {}).get("items") or []:
            for link, (frm, _) in LINKS.items():
                if link in it:
                    assert kind in frm, f"the {kind} example carries the link {link}"
    assert re.search(r"(?<![\w-])assumptions \[", form_sections()["decision"][0]), \
        "the decision form shows `assumptions` (AD §6)"


# ---------------------------------------------------------------------------------------------- the split of ADA.R61

def test_a_held_failure_on_a_reuse_candidate_is_reported_apart_whatever_its_message(fx, tmp_path):
    """ADA.R61: the failures of reuse candidates apart from those of items the level wrote or took up. The L2 pass
    reported its 1,322 held `schema` failures as written, 1,127 of them on reuse candidates of the PL and PS levels: the
    split read the item from the message, which for `schema` names the file and the path, not the item."""
    from archdef import correct
    from archdef.checks import run as CR
    placed = next(it for lv in ("system", "pl", "ps") for it in fx.graphs[lv]["items"]
                  if any(isinstance(s, dict) and s.get("role") == "placed" for s in it.get("source") or []))
    placed["bogus"] = "a field the graph schema does not hold"
    fx.add("system", {"id": "HLDSCH", "kind": "issue", "subtype": "gap", "iss": "ISS-991", "check": ["schema"],
                      "text": "The check schema fails on these items after its corrective call.",
                      "concerns": [placed["id"]]})
    res = CR.run(fx.inputs(tmp_path), only={"schema"})
    assert any("'bogus' was unexpected" in msg for msg, _ in res["held"]["schema"])
    out = correct.failures(None, res, fx.model())["rules"]["schema"]
    held = [x for xs in out.get("placed", {}).get("held", {}).values() for x in xs]
    assert any("'bogus' was unexpected" in x for x in held), out
