"""The output tree held in the configuration field `layout` (`archdef/layout.py`; ADA.R4, ADA.R7, ADA.R10, ADA.R96)
and the option `--config`: the fake-backend chain of the end-to-end tests (system level, G1, its answers, PL and PS,
G2, generate, compare) on the `arch/` layout of `examples/layout-arch.yaml`, each file at its configured path and none
at a default one; the refusal of a layout that parts `requests/` from the `answers/` folder of the G1 proposals
(SYRA.R229) or lacks a placeholder; the identifier namespace and the uncommitted-change check over the configured
folders."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from archdef import config as CF, gitops, ids as I
from archdef.cli import main
from archdef.common import Refused, load_yaml
from archdef.layout import DEFAULTS, Layout, errors
from archdef.store import Store
from test_ade11_12_pl_ps import R
from test_ade18_gate import EXPLORER, review
from test_ade5_6_7_12_levels import FIX, MAP, OWN

PKG_ROOT = Path(__file__).resolve().parents[2] / "tools/architecture-definition"
EXAMPLE = PKG_ROOT / "examples/layout-arch.yaml"
CONF = "arch/model/config.yaml"
TH = "widget"


def arch_layout():
    return load_yaml(EXAMPLE)["layout"]


@pytest.fixture
def sfu(tmp_path):
    """The fixture project before the thread's first run, moved to the `arch/` layout: the input form and the
    selection of the existing design under `arch/model/widget/`, the configuration at `arch/model/config.yaml` with
    the example's `layout`, `spec: arch/modules/{module}`, an explorer, and no folder `architecture/` left."""
    p = tmp_path / "project"
    shutil.copytree(FIX, p)
    for rel in OWN:
        (p / rel).unlink()
    old = p / "architecture" / TH
    new = p / "arch/model" / TH
    new.mkdir(parents=True)
    for d in ("inputs", "placement"):
        shutil.move(str(old / d), str(new / d))
    c = load_yaml(p / "architecture/config.yaml")
    shutil.rmtree(p / "architecture")
    shutil.rmtree(p / "spec")
    c["layout"] = arch_layout()
    c["spec"] = "arch/modules/{module}"
    c["existing"]["selection"] = f"arch/model/{TH}/placement/pieces.yaml"
    (tmp_path / "explorer.py").write_text(EXPLORER)
    c["explorer"] = [sys.executable, str(tmp_path / "explorer.py")]
    c["syr"]["review"] = "syr/review"
    (p / CONF).write_text(yaml.safe_dump(c, sort_keys=False))
    return p


def cmd(*args, project, out=None, backend=None):
    a = list(args) + ["--project", str(project), "--config", CONF]
    if out is not None:
        a += ["--out", str(out)]
    if backend:
        a += ["--backend", backend]
    return main(a)


def fake(tmp_path, name, calls):
    f = tmp_path / f"{name}.yaml"
    f.write_text(yaml.safe_dump({"calls": calls}))
    return f"fake:{f}"


def files(root):
    return sorted(str(q.relative_to(root)) for q in Path(root).rglob("*") if q.is_file())


def write_answers(path, doc):
    """The answers of a gate as a stand-in fills them: every doubt in full form at its recommendation, consent,
    the stand-in's approval row."""
    rows = {d["number"]: d["recommendation"] for d in doc["doubts"] if d["form"] == "full"}
    L = ["# Answers", "", "| Row | Answer |", "|---|---|"] + [f"| {n} | {a} |" for n, a in sorted(rows.items())]
    L += ["| consent | yes |", "| approval | Approved as a set (stand-in). |", "| review time | 10 min |"]
    path.write_text("\n".join(L) + "\n")


def test_the_chain_writes_every_file_at_its_configured_path(sfu, tmp_path):
    p, out = sfu, tmp_path / "out"
    m = "arch/model/widget"
    assert cmd("config", "--check", project=p) == 0
    assert cmd("run", "system", project=p, out=out, backend=f"replay:{MAP}") == 0
    for u in ("2", "3", "4"):
        review(p, u)
    empty = {"clusters": [], "verdicts": [], "against": [], "merges": {"issues": [], "parameters": []}}
    assert cmd("gate", "G1", project=p, out=out,
               backend=fake(tmp_path, "g1", {"g1-consolidate": {"replies": [{"yaml": empty}] * 3}})) == 0
    for rel in (f"{m}/gate/g1-doubts.yaml", f"{m}/gate/g1-sample.yaml", "arch/review/widget/g1.html",
                "arch/answers/widget/g1.md", f"{m}/answers/g1-proposals.md"):
        assert (out / rel).is_file(), rel
    reqs = sorted((out / m / "requests").glob("*.yaml"))
    assert reqs, "the request files sit beside the answers folder of the G1 proposals (SYRA.R229)"
    write_answers(out / "arch/answers/widget/g1.md", load_yaml(out / m / "gate/g1-doubts.yaml"))
    assert cmd("answers", "G1", project=p, out=out, backend=fake(tmp_path, "amend", {})) == 0
    assert load_yaml(out / m / "ledgers/applied-g1.yaml")["approval"]["by"] == "stand-in"
    for lv in ("pl", "ps"):
        assert cmd("run", lv, project=p, out=out, backend=f"replay:{R / lv / 'map.yaml'}") == 0
    assert cmd("gate", "G2", project=p, out=out,
               backend=fake(tmp_path, "g2", {"g2-consolidate": {"replies": [{"yaml": {"clusters": []}}] * 3}})) == 0
    assert cmd("generate", project=p, out=out) == 0
    assert cmd("compare", project=p, out=out) == 0

    got = files(out)
    want = ["syr/graph/widget-system.yaml", "arch/model/widget-pl.yaml", "arch/model/widget-tree.yaml", f"{m}/issues.md", f"{m}/check/failures.yaml",
            f"{m}/ledgers/design-statements.yaml", f"{m}/ledgers/applied-g1.yaml", f"{m}/gate/g2-doubts.yaml",
            "arch/review/widget/g2.html", "arch/answers/widget/g2.md", "arch/views/widget/pl-structure.md",
            "arch/modules/gain/spec.yaml", "arch/modules/gain/spec.trace.yaml", "arch/modules/gain/ral.md",
            "arch/modules/tone/spec.yaml", "arch/modules/tone/ral.md", f"{m}/requests/2.yaml",
            "arch/comparison/widget/comparison.md", "arch/comparison/widget/losses.yaml"]
    for rel in want:
        assert rel in got, rel
    stray = [f for f in got if not (f.startswith("arch/") or f == "syr/graph/widget-system.yaml")]
    assert stray == [], stray
    assert not (p / "architecture").exists() and not (p / "arch/review").exists()      # nothing in the project
    led = load_yaml(out / m / "ledgers/applied-g1.yaml")
    assert led["answers"] == "arch/answers/widget/g1.md"


def test_a_layout_that_parts_requests_from_the_proposals_answers_is_refused(sfu, capsys):
    c = load_yaml(sfu / CONF)
    c["layout"]["proposals"] = "arch/answers/{thread}/g1-proposals.md"            # answers/ not beside requests/
    (sfu / CONF).write_text(yaml.safe_dump(c, sort_keys=False))
    assert cmd("config", "--check", project=sfu) == 1
    err = capsys.readouterr().err
    assert "layout.proposals, layout.requests" in err and "SYRA.R229" in err
    with pytest.raises(Refused):
        CF.load(sfu, CONF)
    for bad in ({"requests": "arch/model/{thread}/asks"},                     # the folder is not named requests
                {"proposals": "arch/model/{thread}/replies/g1-proposals.md"}):  # nor the other named answers
        assert any("SYRA.R229" in e for e in errors({"layout": {**arch_layout(), **bad}}))


def test_a_layout_without_its_placeholder_or_with_a_wrong_one_is_refused(sfu, capsys):
    assert errors({"layout": {"page": "arch/review/{thread}.html"}}) == [
        "layout.page: lacks the placeholder {gate}"]
    assert any(e.startswith("layout.views: placeholder {module}") for e in
               errors({"layout": {"views": "arch/views/{module}"}}))
    assert any(e.startswith("layout.inputs:") for e in errors({"layout": {"inputs": "../elsewhere"}}))
    c = load_yaml(sfu / CONF)
    c["layout"]["ral"] = "arch/modules/ral.md"
    (sfu / CONF).write_text(yaml.safe_dump(c, sort_keys=False))
    assert cmd("config", "--check", project=sfu) == 1
    assert "layout.ral: lacks the placeholder {module}" in capsys.readouterr().err
    c["layout"] = {"answer": "x"}                                              # an unknown key: the schema
    (sfu / CONF).write_text(yaml.safe_dump(c, sort_keys=False))
    with pytest.raises(Refused, match="layout"):
        CF.load(sfu, CONF)


def test_the_write_guard_follows_the_layout(sfu):
    """ADA.R4: the guard allows the configured paths of every key (the PS level file and a component specification,
    which the chain above does not write, among them) and refuses the default ones."""
    cfg = CF.load(sfu, CONF)
    st = Store(sfu, cfg, sfu.parent / "o")
    for rel in ("arch/model/widget-ps.yaml", "arch/components/storage.md", "arch/model/widget/rulings/pl.yaml",
                "arch/model/widget/placement/sample-reading.md", "arch/comparison/widget/judgements.md",
                "arch/model/widget/inputs/manifest.yaml", "arch/review/widget/g2.html"):
        assert st.check(rel) == rel
    for rel in ("architecture/widget/swc/storage.md", "syr/graph/widget-ps.yaml", "arch/review/widget/g3.html",
                "arch/answers/widget/sub/g1.md"):
        with pytest.raises(Refused):
            st.check(rel)


def test_defaults_are_the_tree_of_specification_2_3():
    lay = Layout({"thread": {"name": TH}})
    assert lay.graphs() == list(OWN)
    assert lay.own_folders() == ["architecture/widget"]
    assert lay.page("g1") == "architecture/widget/gate/g1.html"
    assert lay.proposals() == "architecture/widget/answers/g1-proposals.md"
    assert errors({"layout": dict(DEFAULTS)}) == []
    assert errors({"layout": arch_layout()}) == []


def test_config_option_finds_the_configuration_where_it_is_kept(sfu, capsys):
    assert main(["config", "--check", "--project", str(sfu)]) == 1                # not at architecture/config.yaml
    assert "no configuration" in capsys.readouterr().err
    assert cmd("config", "--check", project=sfu) == 0
    assert CF.path_of(sfu) == sfu / "architecture/config.yaml"
    assert CF.path_of(sfu, CONF) == sfu / CONF
    assert CF.require(sfu, None, CONF).thread == TH


def test_the_identifier_namespace_covers_the_configured_folders(sfu):
    """ADA.R7 with the `arch/` layout: an identifier present only in a working record under `arch/model/<thread>/`,
    or only in a level file at `arch/model/<thread>-pl.yaml`, is never drawn; under the default layout the same files
    lie outside the namespace (the test reads what the layout adds)."""
    cfg = CF.load(sfu, CONF)
    first = I.Drawer(7).take(2)
    (sfu / "arch/model/widget/rulings").mkdir(parents=True)
    (sfu / "arch/model/widget/rulings/system.yaml").write_text(f"rulings:\n- {{text: kept, item: {first[0]}}}\n")
    (sfu / "arch/model/widget-pl.yaml").write_text(f"items:\n- {{id: {first[1]}}}\n")
    ns = I.namespace(sfu, cfg, project_run=False)
    assert first[0] in ns and first[1] in ns
    assert "arch/model/widget/rulings/system.yaml" in ns[first[0]]
    assert I.Drawer(7, ns).take(2) != first and not set(I.Drawer(7, ns).take(2)) & set(first)
    plain = {k: v for k, v in cfg.items() if k != "layout"}
    assert first[0] not in I.namespace(sfu, plain, project_run=False)


def test_an_uncommitted_file_in_a_configured_folder_refuses_a_project_command(sfu):
    """ADA.R96 with the `arch/` layout: a lead's doubts file left uncommitted under `arch/model/<thread>/gate/`, a
    folder that Git does not track yet, refuses the gate (exit 1, the path named)."""
    def git(*a):
        subprocess.run(["git", "-C", str(sfu), *a], check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "Test")
    git("add", "-A")
    git("commit", "-qm", "fixture")
    git("checkout", "-qb", "run-widget")
    cfg = CF.Config(sfu, CF.load(sfu, CONF), None)
    gitops.require_branch(cfg, "gate")                                         # clean: no refusal
    (sfu / "arch/model/widget/gate").mkdir(parents=True)
    (sfu / "arch/model/widget/gate/g1-lead.yaml").write_text("doubts: []\n")
    with pytest.raises(Refused, match="arch/model/widget/gate/g1-lead.yaml"):
        gitops.require_branch(cfg, "gate")
