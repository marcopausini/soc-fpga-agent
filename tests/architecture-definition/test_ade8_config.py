"""ADE8: the configuration checks at the start of a command (ADA.R8 to ADA.R11) and the exit codes (ADA.R16)."""
import subprocess

import yaml

from archdef.cli import main
from archdef.config import load, path_of


def edit(project, fn):
    p = path_of(project)
    d = yaml.safe_load(p.read_text())
    fn(d)
    p.write_text(yaml.safe_dump(d, sort_keys=False))


def run(project, capsys, *extra):
    code = main(["config", "--check", "--project", str(project), *extra])
    return code, capsys.readouterr().err


def test_clean_configuration_passes(project, capsys):
    assert run(project, capsys)[0] == 0
    assert load(project)["parallel"] == 10


def test_a_field_missing_named(project, capsys):
    edit(project, lambda d: d.pop("bounds"))
    code, err = run(project, capsys)
    assert code == 1 and "bounds" in err


def test_a_missing_path_named(project, capsys):
    edit(project, lambda d: d.update(regs="nowhere"))
    code, err = run(project, capsys)
    assert code == 1 and "regs: path nowhere does not exist" in err


def test_an_input_whose_sha256_changed_named(project, capsys):
    man = project / "architecture/widget/inputs/manifest.yaml"
    man.write_text("read:\n  syr/product-tree.yaml: " + "0" * 64 + "\n")
    code, err = run(project, capsys)
    assert code == 1 and "syr/product-tree.yaml: its SHA-256 changed" in err


def test_call_records_inside_the_git_work_tree(project, capsys):
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    edit(project, lambda d: d.update(calls="calls"))
    code, err = run(project, capsys)
    assert code == 1 and "ADA.R8" in err
    assert not (project / "calls").exists(), "nothing written before the stop"


def test_unknown_field_refused(project, capsys):
    edit(project, lambda d: d.update(colour="blue"))
    assert run(project, capsys)[0] == 1
