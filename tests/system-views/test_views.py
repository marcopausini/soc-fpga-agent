"""Tests of the system views (specification `agent/system-views/specification.md` §3, §4) on the made-up project."""
import json

from views import cli
from views import compose as C
from views import geometry as G
from views import layers as L


def build(project):
    assert cli.main(["layer", "context", "--project", str(project)]) == 0
    return json.loads(L.layer_path(project, "context").read_text())


def test_layer1_holds_approved_items_only(project):
    ly = build(project)
    ids = {i["id"] for i in ly["items"]}
    assert "DRAFTE" not in ids and {"SYSDUT", "IFHOST", "DEVFW"} <= ids
    assert ly["layer"] == 1 and list(ly["built_from"]) == ["syr/context/product-tree.yaml"]
    assert ly["exclusions"][0]["name"] == "Fan"


def test_compose_and_check_pass(project, capsys):
    build(project)
    assert cli.main(["compose", "--project", str(project)]) == 0
    page = project / ".projections" / "dut-views.html"
    assert page.is_file() and "/*DATA*/" not in page.read_text()
    assert cli.main(["check", "--project", str(project)]) == 0
    assert "OK composition and coverage" in capsys.readouterr().out


def test_same_bytes(project):
    build(project)
    out, _, err = C.compose(project)
    first = out.read_bytes()
    out, _, err = C.compose(project)
    assert not err and out.read_bytes() == first


def test_check_fails_on_stale_layer(project):
    build(project)
    tree = project / "syr/context/product-tree.yaml"
    tree.write_text(tree.read_text().replace("name: Memory,", "name: Main memory,"))
    assert cli.main(["check", "--project", str(project)]) == 2


def test_dangling_anchor_fails(project):
    build(project)
    extra = {"layer": 2, "name": "Functional areas", "process": "SYR", "activity": "Functional-area grouping",
             "built_from": {}, "views": [],
             "items": [{"id": "AREA1", "kind": "area", "anchors": ["NOSUCH"]}]}
    (project / L.LAYER_DIR / "02-functional-areas.json").write_text(json.dumps(extra))
    out, _, errors = C.compose(project)
    assert out is None and any("NOSUCH" in e for e in errors)


def test_delegated_interface_is_drawn_to_its_inner_part(project):
    ly = build(project)
    items = {i["id"]: i for i in C.drawing_tree(ly)["items"]}
    assert items["IFHOST"]["ends"] == ["DEVCPU", "EXTHST"]
    assert items["IFHOST"]["ends_true"] == ["SYSDUT", "EXTHST"]
    assert items["IFPWR"]["ends"] == ["SYSDUT", "EXTPSU"]


def test_line_kind_is_first_flow_item(project):
    ly = build(project)
    m = G.Model(C.drawing_tree(ly), {})
    assert m.cat["IFPWR"] == "energy" and m.cat["IFCFG"] == "control"


def test_context_has_no_frame_and_all_drawn(project):
    build(project)
    out, report, errors = C.compose(project)
    assert not errors
    assert any("0 lines crossing" in r for r in report)
    assert not [r for r in report if r.startswith(("COVERAGE", "CROSSING"))]


def test_page_name():
    assert C.page_name("/x/soc-fpga-sfu") == "sfu-views"
    assert C.page_name("/x/other") == "other-views"


def _node():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        return None
    r = subprocess.run([node, "-e", "require('playwright')"], capture_output=True)
    return node if r.returncode == 0 else None


def test_page_check_passes_and_fails_on_seeded_error(project, tmp_path):
    import os
    import subprocess

    import pytest
    node = _node()
    if not node:
        pytest.skip("node with playwright not available")
    build(project)
    out, _, _ = C.compose(project)
    script = str(C.ASSETS / "check_page.mjs")
    env = dict(os.environ)
    ok = subprocess.run([node, script, str(out), str(tmp_path / "s1"), "1440", "900"], capture_output=True, text=True, env=env)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = tmp_path / "bad.html"
    bad.write_text(out.read_text().replace("</body>", "<img src=\"https://example.invalid/x.png\"></body>"))
    r = subprocess.run([node, script, str(bad), str(tmp_path / "s2"), "1440", "900"], capture_output=True, text=True, env=env)
    assert r.returncode == 1 and "URL loaded" in r.stdout


def test_layer2_areas_anchor_to_the_skeleton(project):
    build(project)
    assert cli.main(["layer", "areas", "--project", str(project)]) == 0
    ly = json.loads(L.layer_path(project, "areas").read_text())
    assert [i["id"] for i in ly["items"]] == ["host-link", "clocking"]
    assert ly["sections"][2] == {"section": "3", "area": "clocking", "note": "Also host-link."}
    out, _, errors = C.compose(project)
    assert not errors and '"host-link"' in out.read_text()
    assert cli.main(["check", "--project", str(project)]) == 0


def test_layer2_dangling_basis_fails(project):
    build(project)
    f = project / "syr/areas/areas.yaml"
    f.write_text(f.read_text().replace("DEVPLL", "NOSUCH"))
    assert cli.main(["layer", "areas", "--project", str(project)]) == 0
    out, _, errors = C.compose(project)
    assert out is None and any("NOSUCH" in e for e in errors)


def test_layer3_rows_anchor_to_their_areas(project):
    build(project)
    assert cli.main(["layer", "areas", "--project", str(project)]) == 0
    assert cli.main(["layer", "requirements", "--project", str(project)]) == 0
    ly = json.loads(L.layer_path(project, "requirements").read_text())
    by = {i["id"]: i for i in ly["items"]}
    assert by["RQ0001"]["anchors"] == ["host-link"] and by["RQ0001"]["name"] == "DUT-HST-01"
    assert by["RQ0003"]["anchors"] == [] and by["RQ0003"]["area"] == "none"
    assert by["PA0001"]["kind"] == "parameter" and by["IS0001"]["anchors"] == ["clocking"]
    assert len(ly["built_from"]) == 5
    out, _, errors = C.compose(project)
    assert not errors and '"DUT-CLK-01"' in out.read_text()
    assert cli.main(["check", "--project", str(project)]) == 0


def test_layer3_row_on_unknown_area_fails(project):
    build(project)
    assert cli.main(["layer", "areas", "--project", str(project)]) == 0
    cfg = project / "syr/config.yaml"
    cfg.write_text(cfg.read_text().replace("    clocking: syr/graph/clocking.yaml", "    timing: syr/graph/clocking.yaml"))
    assert cli.main(["layer", "requirements", "--project", str(project)]) == 0
    out, _, errors = C.compose(project)
    assert out is None and any("timing" in e for e in errors)


def test_layer4_subrequirements_nest_under_their_row(project):
    build(project)
    for k in ("areas", "requirements", "subrequirements"):
        assert cli.main(["layer", k, "--project", str(project)]) == 0
    ly = json.loads(L.layer_path(project, "subrequirements").read_text())
    by = {i["id"]: i for i in ly["items"]}
    assert by["SB0002"]["parent"] == "SB0001" and by["SB0002"]["anchors"] == ["RQ0001"]
    assert by["RW0001"]["kind"] == "reworded-subrequirement" and by["RW0001"]["issue"] == "ISS-1"
    assert ly["not_requirement"] == [{"row": "RQ0001", "exact": "from the host", "why": "an external system"}]
    out, _, errors = C.compose(project)
    assert not errors and "SB0002" in out.read_text()
    assert cli.main(["check", "--project", str(project)]) == 0


def test_layer3_row_keeps_its_own_status(project):
    build(project)
    assert cli.main(["layer", "areas", "--project", str(project)]) == 0
    f = project / "syr/graph/clocking.yaml"
    f.write_text(f.read_text().replace("  sid: DUT-CLK-01\n", "  sid: DUT-CLK-01\n  status: rejected\n", 1))
    assert cli.main(["layer", "requirements", "--project", str(project)]) == 0
    by = {i["id"]: i for i in json.loads(L.layer_path(project, "requirements").read_text())["items"]}
    assert by["RQ0002"]["status"] == "rejected" and by["RQ0001"]["status"] == "draft"
