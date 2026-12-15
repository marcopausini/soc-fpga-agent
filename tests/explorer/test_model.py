"""The model read from the files of the fixture, and the data of the views other than the gate view (EE1, EE3, EE4,
EE12, EE14, EE15 at L1; the marked fallback of specification §2)."""
import json
import subprocess
import sys
import textwrap

from conftest import FIXTURE


# ---------------------------------------------------------------- EE1: regeneration and file access
def test_regeneration_shows_each_change(fx):
    _, _, d0 = fx.build()
    f = "project/syr/graph/irrigation-pl.yaml"
    doc = fx.load(f)
    doc["items"][1]["text"] = "The valve driver shall report the state of its valve within one sampling period."
    doc["items"][2]["status"] = "approved"
    fx.dump(f, doc)
    with open(fx.arch / "answers/g1.md", "a") as h:
        h.write("| D-5 | Keep: two instances of one module. | 2026-12-13 |\n")
    _, _, d1 = fx.build()
    assert d0["items"]["RPB3Z4"]["text"] != d1["items"]["RPB3Z4"]["text"]
    assert d1["items"]["RPB3Z4"]["text"].endswith("within one sampling period.")
    assert (d0["items"]["RPC4A5"]["s"], d1["items"]["RPC4A5"]["s"]) == ("draft", "approved")
    a = {x["n"]: x["answer"] for x in d1["gate"]["doubts"]}
    assert a["D-5"]["text"] == "Keep: two instances of one module." and a["D-5"]["date"] == "2026-12-13"
    assert {x["n"]: x["answer"] for x in d0["gate"]["doubts"]}["D-5"] is None


def test_generator_opens_only_the_files_of_its_inputs(fx, tmp_path):
    """File access traced with an audit hook (EE1): every file the generator opens is a file the inputs file names,
    the package's own page assets, the output files or a file of the Python installation."""
    out = tmp_path / "trace"
    prog = textwrap.dedent(f"""
        import sys, json, os
        opened = []
        def hook(ev, args):
            if ev == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
                opened.append(os.path.realpath(os.fsdecode(args[0])))
        from explorer.page import build
        from explorer.inputs import Inputs, Reader
        import explorer.checks.page_check, playwright  # imported before the hook: not part of the run
        sys.addaudithook(hook)
        build({str(fx.root / "inputs-g1.yaml")!r}, {str(out / "p.html")!r}, {str(out / "p.json")!r})
        sys.addaudithook(lambda *a: None)
        print(json.dumps(opened))
    """)
    r = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, check=True)
    opened = set(json.loads(r.stdout.strip().splitlines()[-1]))
    from explorer.inputs import Inputs, Reader
    import explorer
    named = {str(p.resolve()) for _, p in Inputs(fx.root / "inputs-g1.yaml", Reader()).files()}
    pkg = str((__import__("pathlib").Path(explorer.__file__).parent / "assets").resolve())
    allowed_prefixes = (pkg, str(out.resolve()), sys.prefix, sys.base_prefix, "/proc", "/dev", "/etc", "/usr")
    in_fixture = {p for p in opened if p.startswith(str(fx.root.resolve()))}
    assert in_fixture == named
    assert not [p for p in opened if p not in named and not p.startswith(allowed_prefixes)]


# ---------------------------------------------------------------- EE3: holds
def test_holders_against_the_model(fx):
    _, rep, d = fx.build()
    held = {i: v["h"] for i, v in d["items"].items() if v.get("h")}
    # from the fixture: an open gap concerns IRG-02; a draft decision holds the coil drive requirement; an open
    # gap (asked of the hydraulics lead) concerns the state report; answered issues hold nothing
    assert held == {"RQD6F7": ["ISA2K3"], "RPA2Y3": ["DCC4U5"], "RPB3Z4": ["ISF7R8"]}
    assert rep["model"]["held"] == 3


# ---------------------------------------------------------------- EE4: unresolved identifiers
def test_unknown_identifier_reported(fx):
    _, rep, d = fx.build()
    assert set(rep["unresolved"]["identifiers"]) == {"QZ7X9K"}
    assert any(w.startswith("doubt D-") for w in rep["unresolved"]["identifiers"]["QZ7X9K"])
    assert d["unresolved"] == rep["unresolved"]["identifiers"]


def test_each_item_links_to_its_line(fx):
    _, _, d = fx.build()
    files = d["meta"]["files"]
    out_dir = fx.root / "out"
    for i, it in d["items"].items():
        if "#" in i:
            continue
        path = (out_dir / files[it["f"]]).resolve()
        lines = path.read_text().splitlines()
        assert i in lines[it["ln"] - 1], (i, path, it["ln"])


# ---------------------------------------------------------------- EE12: trace
def test_trace_marks(fx):
    _, _, d = fx.build()
    mk = {i: v["mk"] for i, v in d["items"].items() if v.get("mk")}
    assert mk["RPC4A5"]["orphan"] and not mk["RPC4A5"]["childless"]
    assert mk["RQE7G8"]["childless"] and not mk["RQE7G8"]["orphan"]
    assert set(mk) == {"RPC4A5", "RQE7G8"}
    assert d["items"]["RPA2Y3"]["sf"] == [{"spec": "valve_drv", "field": "/ports/0"}, {"spec": "valve_drv", "field": "/behaviour/0"}]


def test_child_reading_and_links(fx):
    _, _, d = fx.build()
    it = d["items"]
    assert it["CHB4D5"]["reading"] == "When a watering cycle starts, the controller shall open the valves of the scheduled beds"
    assert it["CHB4D5"]["derives-from"] == ["CHA3C4"] and it["CHA3C4"]["derives-from"] == ["RQA2B3"]
    # link-only entry of the system file merged on the item of the SYR file
    assert it["CHB4D5"]["allocated-to"] == ["VDN4F5", "VDS6G7"]
    assert set(it["CHB4D5"]["dn"]["derives-from"]) == {"RPA2Y3", "RPB3Z4"}


# ---------------------------------------------------------------- EE14: interfaces
def test_interface_categories_and_direction(fx):
    _, _, d = fx.build()
    cats = {i: v["cat"] for i, v in d["items"].items() if v["kind"] == "interface"}
    assert cats == {"IFN6L7": "drive", "IFS8M9": "drive", "IFR2N3": "bus", "IFO4P5": "operator"}
    assert d["legend"] == {"bus": "Register bus", "drive": "Valve drive", "operator": "Operator link"}
    assert d["legendSource"] == "the layout file"
    assert not any("dir" in v for v in d["items"].values())


# ---------------------------------------------------------------- EE15: scenarios
def test_scenarios(fx):
    _, _, d = fx.build()
    ops = {o["id"]: o for o in d["ops"]}
    assert set(ops) == {"OSA2V3", "OSB3W4"}
    assert ops["OSA2V3"]["stated"] and not ops["OSB3W4"]["stated"]
    assert d["items"]["OSB3W4"]["unst"] and "unst" not in d["items"]["OSA2V3"]
    assert ops["OSA2V3"]["sets"] == [{"name": "both beds", "members": [{"id": "VDN4F5", "from_field": False},
                                                                        {"id": "VDS6G7", "from_field": False}]}]
    fl = {f["id"]: f for f in d["flows"]}
    st = fl["SFB5E7"]["steps"]
    assert [s["n"] for s in st] == [1, 2, 3]
    assert st[0]["call"]["name"] == "open_valve" and st[0]["call"]["element"] == "VDT2E3" and st[0]["instance"] == "VDN4F5"
    assert st[1]["wait"] == {"read": "valve_drv.read_state", "value": "open", "deadline": "PAR4R5",
                             "on_expiry": "report a flush fault to the operator console"}
    assert st[2]["guard"] == "the valve is open" and st[2]["call"]["kind"] == "function"
    assert [s.get("via") for s in fl["SFA4X5"]["steps"]] == ["IFO4P5", "IFN6L7", "IFS8M9"]
    assert d["dirs"][0]["name"] == "both beds"
    assert set(d["dirs"][0]["elements"]) >= {"VDN4F5", "VDS6G7", "PSW6C7", "PMP2J3"}


# ---------------------------------------------------------------- specification §2: the marked fallback
def test_instances_read_from_the_field_instances(fx):
    t = "project/syr/tree/product-tree.yaml"
    doc = fx.load(t)
    doc["items"] = [x for x in doc["items"] if x["id"] not in ("VDN4F5", "VDS6G7")]
    for x in doc["items"]:
        if x["id"] == "VDT2E3":
            x["instances"] = [{"name": "north", "note": "north beds"}, {"name": "south", "note": "south beds"}]
        if x["id"] in ("IFN6L7", "IFS8M9"):
            x["ends"] = ["VDT2E3", "PMP2J3"]
    fx.dump(t, doc)
    s = "project/syr/graph/irrigation-system.yaml"
    sd = fx.load(s)
    for x in sd["items"]:
        if x["id"] == "CHB4D5":
            x["allocated-to"] = ["VDT2E3"]
        if x.get("instances"):
            x["instances"] = [{"name": "north", "elements": ["valve_drv"]}]
        if x["id"] == "SFA4X5":
            x["steps"] = [st for st in x["steps"] if st["element"] == "PSW6C7"] + [{"element": "VDT2E3", "item": "CHB4D5", "via": "IFN6L7"}]
            x["scope"] = ["PSW6C7", "VDT2E3"]
    fx.dump(s, sd)
    p = "project/syr/graph/irrigation-ps.yaml"
    pd = fx.load(p)
    for x in pd["items"]:
        if x.get("instances"):
            x["instances"] = [{"name": "north", "elements": ["valve_drv"]}]
            x["steps"][0]["instance"] = "VDT2E3"
    fx.dump(p, pd)
    _, rep, d = fx.build()
    assert rep["from_field"]["count"] >= 2
    assert {x["id"] for x in rep["from_field"]["items"]} == {"VDT2E3#north", "VDT2E3#south"}
    assert d["items"]["VDT2E3#north"]["from_field"] and d["items"]["VDT2E3#north"]["inst_of"] == "VDT2E3"
    ops = {o["id"]: o for o in d["ops"]}
    assert ops["OSA2V3"]["sets"][0]["members"] == [{"id": "VDT2E3#north", "from_field": True, "as": "valve_drv"}]
    # not boxes of their own in the diagram
    for v in d["views"].values():
        assert not any("#" in n["id"] for n in v["nodes"])


def test_inputs_file_rejects_unknown_keys(tmp_path):
    import pytest
    from explorer.inputs import InputError, Inputs, Reader
    f = tmp_path / "i.yaml"
    f.write_text("tree: x.yaml\nunknown: 1\n")
    with pytest.raises(InputError):
        Inputs(f, Reader())


def test_cli_build(fx):
    r = subprocess.run([sys.executable, "-m", "explorer", "build", str(fx.root / "inputs-g1.yaml"), "--out",
                        str(fx.root / "out/cli.html")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "gate G1: 30 doubts (20 major, 10 minor) in 5 groups" in r.stdout
    assert "unresolved identifiers 1" in r.stdout
    assert FIXTURE.exists()
