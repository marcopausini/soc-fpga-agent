"""The device model end to end on the invented part (WI-054, AC-3): every check passes, both views are generated and
rendered, and each part on a clock view links to its part view."""
import re
import shutil
import subprocess

import pytest
import yaml

import archmodel
import check_device
import check_element
import check_recovery
import check_scenarios
import check_structure
import clock_view
import sequence_views
import structure_view

from conftest import PARTS


@pytest.mark.parametrize("pt", PARTS)
def test_device_model_passes(project, pt):
    fails, counts = check_device.check(project, pt)
    assert fails == []
    assert counts["ports"] + counts["profile"] > 0


def test_recovery_with_a_device_fact_passes(project):
    assert check_recovery.check(project, project / "arch/recovery/system.yaml") == []


def test_level1_passes(project):
    assert check_structure.check(project) == []


def test_vendor_method_offered_on_the_driven_element_only(project):
    m = archmodel.load_model(project)
    ids = {x["id"] for x in m["methods"]}
    assert {"QZDEVC.init", "QZDEVC.read_status", "QZDEVC.trim"} <= ids
    assert not any(i.startswith("qz_drv.") for i in ids)


def test_flows_and_module_pass(project):
    assert check_scenarios.check(project, "bringup") == []
    assert check_element.check(project, "bringup", "gainmod") == []


def test_changed_device_model_is_not_approved(project):
    f = project / "arch/model/parts/qz7.yaml"
    d = yaml.safe_load(f.read_text())
    d["states"][0]["entry"] = "power-up, changed"
    f.write_text(yaml.safe_dump(d, sort_keys=False))
    assert any("changed since sya-part-qz7-v1" in x for x in check_structure.check(project))


def test_value_outside_the_device_model_range_fails(project):
    f = project / "arch/model/elements/QZDEVC.yaml"
    f.write_text(f.read_text().replace("frequency:\n    normal: 200\n    fast: 400", "frequency:\n    normal: 200\n    fast: 600"))
    assert any("core_clk: frequency in fast" in x for x in check_structure.check(project))


def test_views_generated_and_rendered(project):
    views = [p.name for p in clock_view.build(project)]
    assert views == ["clock-normal.puml", "clock-fast.puml", "part-qz7.puml", "part-qzcore.puml"]
    structure_view.build(project, None)
    assert [p.name for p in sequence_views.build(project, "bringup")] == ["OPS-01.puml"]
    if shutil.which("plantuml") is None:
        pytest.skip("plantuml not installed: generation checked, rendering not")
    d = project / "arch/views"
    subprocess.run(["plantuml", "-tsvg", *sorted(str(p) for p in d.glob("*.puml"))], check=True, capture_output=True)
    assert ": tick" in (d / "clock-normal.puml").read_text() and ": tick" not in (d / "clock-fast.puml").read_text()
    for mode in ("normal", "fast"):
        svg = (d / f"clock-{mode}.svg").read_text()
        assert set(re.findall(r'href="(part-[^"]+\.svg)"', svg)) == {"part-qz7.svg", "part-qzcore.svg"}
        assert all((d / x).exists() for x in ("part-qz7.svg", "part-qzcore.svg"))
