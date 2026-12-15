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
