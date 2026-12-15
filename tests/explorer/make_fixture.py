"""Writes the made-up L1 fixture of the explorer (evaluation §3): a greenhouse irrigation controller. No project content.

  python3 tests/explorer/make_fixture.py tests/explorer/fixture

The files it writes are committed; a seeded case is named in the comment at the head of its file."""
import sys, yaml
from pathlib import Path
root = Path(sys.argv[1])
P = root / "project"
def w(rel, data, header=None):
    f = P / rel; f.parent.mkdir(parents=True, exist_ok=True)
    txt = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=110)
    f.write_text((header + "\n" if header else "") + txt, encoding="utf-8")
def t(rel, text):
    f = P / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding="utf-8")
HDR = "# Made-up fixture of the explorer (evaluation §3): a greenhouse irrigation controller. No project content."
SRC = {"version": "3", "hash": "5f1e0c9a7b3d2e4f6a8b0c1d3e5f7a9b1c3d5e7f9a0b2c4d6e8f0a1b3c5d7e9f"}

# ---------------------------------------------------------------- product tree
tree = {"documents": {"spec": {"file": "sources/greenhouse-spec.html", "sha256": SRC["hash"], "form": "html", "version": "3"}},
 "items": [
  {"id": "SOI2A3", "kind": "element", "name": "Greenhouse controller", "soi": True, "origin": "developed", "level": "system",
   "sources": [{"section": "1", "exact": "The greenhouse controller waters four beds."}]},
  {"id": "PSE4B5", "kind": "element", "name": "Processing system", "parent": "SOI2A3", "origin": "given", "level": "system"},
  {"id": "PSW6C7", "kind": "element", "name": "PS software", "parent": "PSE4B5", "origin": "developed", "owner": "SWA", "level": "ps", "key": "ps_sw"},
  {"id": "PLE8D9", "kind": "element", "name": "Programmable logic", "parent": "SOI2A3", "origin": "developed", "owner": "SYA", "level": "system"},
  {"id": "VDT2E3", "kind": "element", "name": "Valve driver", "parent": "PLE8D9", "origin": "developed", "owner": "PLA", "level": "pl", "key": "valve_drv"},
  {"id": "VDN4F5", "kind": "element", "name": "Valve driver north", "parent": "PLE8D9", "origin": "developed", "owner": "PLA", "level": "pl",
   "instance-of": "VDT2E3", "role": "drives the valves of the north beds"},
  {"id": "VDS6G7", "kind": "element", "name": "Valve driver south", "parent": "PLE8D9", "origin": "developed", "owner": "PLA", "level": "pl",
   "instance-of": "VDT2E3", "role": "drives the valves of the south beds"},
  {"id": "SHB8H9", "kind": "element", "name": "Sensor hub", "parent": "PLE8D9", "origin": "developed", "owner": "PLA", "level": "pl", "key": "sensor_hub"},
  {"id": "PMP2J3", "kind": "external", "name": "Water pump unit"},
  {"id": "OPC4K5", "kind": "external", "name": "Operator console"},
  {"id": "IFN6L7", "kind": "interface", "name": "North valve drive", "ends": ["VDN4F5", "PMP2J3"], "level": "system"},
  {"id": "IFS8M9", "kind": "interface", "name": "South valve drive", "ends": ["VDS6G7", "PMP2J3"], "level": "system"},
  {"id": "IFR2N3", "kind": "interface", "name": "Sensor register bus", "ends": ["PSW6C7", "SHB8H9"], "level": "system",
   "hsi": {"class": "full", "blocks": ["SENSE"], "apply": "immediate", "timing": "one read per sampling period"}},
  {"id": "IFO4P5", "kind": "interface", "name": "Operator link", "ends": ["OPC4K5", "PSW6C7"], "level": "system"},
 ]}
w("syr/tree/product-tree.yaml", tree, HDR)
w("syr/graph/irrigation-tree.yaml", {"items": [
  {"id": "VDT2E3", "methods": [
    {"name": "open_valve", "purpose": "Opens the valve of one bed", "registers": ["regs/valve.yaml#CTRL.OPEN"], "precondition": "the driver is idle",
     "completion": "the open bit is written", "idempotency": "idempotent", "derives-from": ["RPA2Y3"]},
    {"name": "read_state", "purpose": "Reads the state of the valve", "returns": "open or closed", "registers": ["regs/valve.yaml#STATUS.STATE"],
     "derives-from": ["RPB3Z4"]}]},
  {"id": "SHB8H9", "methods": [{"name": "read_moisture", "purpose": "Reads the last moisture sample of one bed", "returns": "moisture", "derives-from": ["RQD6F7"]}]},
  {"id": "PSW6C7", "functions": [{"name": "notify_console", "purpose": "Sends a message to the operator console"}]},
 ]}, HDR + "\n# Product-tree additions of the thread: fields added by identifier.")

# ---------------------------------------------------------------- SYR graph (the syr agent's form) and passages
def src(sec, q): return [{"section": sec, "exact": q, "role": "requirement-table-row"}]
w("syr/graph/irrigation.yaml", {"header": {"source": SRC, "level": "system", "status": "draft", "area": {"id": "water", "name": "Watering"}},
 "rows": [
  {"id": "RQA2B3", "sid": "IRG-01", "text": "When a watering cycle starts, the controller shall open the valves of the scheduled beds and report the start to the operator console.",
   "source": src("2.1", "When a watering cycle starts, the controller shall open the valves of the scheduled beds and report the start to the operator console."), "type": "functional",
   "tree": [{"id": "CHA3C4", "when": "When a watering cycle starts,", "text": "the controller shall", "children": [
       {"id": "CHB4D5", "text": "open the valves of the scheduled beds", "source": src("2.1", "open the valves of the scheduled beds")},
       {"id": "CHC5E6", "text": "report the start to the operator console", "source": src("2.1", "report the start to the operator console")}]}]},
  {"id": "RQD6F7", "sid": "IRG-02", "text": "The controller shall measure the soil moisture of each bed every sampling period.", "uses": ["PAR3Q4"],
   "source": src("2.2", "The controller shall measure the soil moisture of each bed every sampling period."), "type": "functional"},
  {"id": "RQE7G8", "sid": "IRG-03", "text": "The controller shall stop the pump when no valve is open.",
   "source": src("2.3", "The controller shall stop the pump when no valve is open."), "type": "functional"},
 ],
 "proposals": [{"id": "PRA8H9", "text": "The controller shall log the start and the end of each watering cycle.", "type": "functional",
   "source": src("2.3", "each cycle is recorded")}]}, HDR)
w("syr/graph/issues.yaml", {"header": {"source": SRC, "level": "system", "status": "draft"}, "issues": [
  {"id": "ISA2K3", "iss": "ISS-1", "subtype": "gap", "concerns": ["RQD6F7"], "text": "Which moisture range does the sensor hub SHB8H9 report?",
   "source": src("2.2", "soil moisture of each bed")},
  {"id": "ISC4M5", "iss": "ISS-3", "subtype": "gap", "concerns": ["OPC4K5"], "text": "Is the operator console a safety device?",
   "answer": "No: the console is not a safety device (items gate, 2026-11-30)."},
 ]}, HDR)
w("syr/graph/parameters.yaml", {"header": {"source": SRC, "level": "system", "status": "draft"}, "parameters": [
  {"id": "PAR2P3", "name": "Valve open time limit", "value": "2", "unit": "s", "source": src("2.1", "within 2 s")},
  {"id": "PAR3Q4", "name": "Moisture sampling period", "value": "10", "unit": "min", "source": src("2.2", "every 10 min")},
  {"id": "PAR4R5", "name": "Flush wait deadline", "value": "30", "unit": "s"},
 ]}, HDR)
w("syr/stated/passages.yaml", {"source": SRC, "passages": [
  {"id": "PSA2S3", "n": 1, "section": "2.1", "block": "p", "text": "When a watering cycle starts, the controller shall open the valves of the scheduled beds and report the start to the operator console.", "anchor": "s2-1-p1"},
  {"id": "PSB3T4", "n": 2, "section": "2.1", "block": "p", "text": "A watering cycle starts at the times of the schedule that the operator sets.", "anchor": "s2-1-p2"},
  {"id": "PSC4U5", "n": 3, "section": "2.2", "block": "p", "text": "The controller shall measure the soil moisture of each bed every sampling period.", "anchor": "s2-2-p1"},
  {"id": "PSD5V6", "n": 4, "section": "2.3", "block": "p", "text": "The controller shall stop the pump when no valve is open, and each cycle is recorded.", "anchor": "s2-3-p1"},
  {"id": "PSE6W7", "n": 5, "section": "2.4", "block": "p", "text": "The valve drivers are built in programmable logic, one per side of the greenhouse.", "anchor": "s2-4-p1"},
 ]}, HDR)
w("architecture/irrigation/ledgers/design-statements.yaml", {"rows": [
  {"passage": "PSE6W7", "outcome": "taken up", "item": "DCC4U5"}, {"passage": "PSB3T4", "outcome": "no design content"}]}, HDR)

# ---------------------------------------------------------------- architecture definition: system, pl, ps
def opt(name, text, chosen, ev, evid):
    return {"name": name, "text": text, "chosen": chosen, "evaluation": ev, "evidence": evid}
system = {"level": "system", "status": "draft", "source": SRC, "items": [
  {"id": "CHB4D5", "allocated-to": ["VDN4F5", "VDS6G7"]},
  {"id": "CHC5E6", "allocated-to": ["PSW6C7"]},
  {"id": "RQD6F7", "allocated-to": ["SHB8H9", "IFR2N3"]},
  {"id": "PRA8H9", "allocated-to": ["PSW6C7"]},
  {"id": "DCA2S3", "kind": "decision", "subtype": "architecture", "project_wide": True,
   "text": "The PS software schedules the watering cycles.", "question": "Which element schedules the watering cycles?",
   "criteria": ["works while the console is off", "cost"],
   "options": [opt("PS software", "the PS software holds the schedule", True, {"works while the console is off": "yes", "cost": "low"}, "passage:PSB3T4"),
               opt("PL sequencer", "a sequencer in programmable logic", False, {"works while the console is off": "yes", "cost": "high"}, "item:PLE8D9"),
               opt("Operator console", "the console starts each cycle", False, {"works while the console is off": "no", "cost": "lowest"}, "common practice of greenhouse controllers")],
   "choice": "The PS software holds the schedule.", "rationale": "It keeps watering while the console is off, at a low cost.",
   "assumptions": ["ISB3L4"], "consequences": "The PS software needs a real-time clock.", "confirmation": "Run the scheduled-watering scenario on the bench.",
   "summary": "In the context of the watering schedule, we chose the PS software over a PL sequencer and the console, to keep watering while the console is off.",
   "governs": ["PSW6C7"], "realizes": ["RQA2B3"], "status": "draft"},
  {"id": "DCB3T4", "kind": "decision", "subtype": "design", "text": "Valve coils are driven active high.", "question": "Which polarity drives the valve coils?",
   "criteria": ["fail-safe"], "options": [opt("active high", "drive high to open", True, "not fail-safe", "passage:PSE6W7"), opt("active low", "drive low to open", False, "fail-safe", "passage:PSE6W7")],
   "choice": "Drive high to open.", "rationale": "Simplest wiring.", "consequences": "A cut wire closes the valve.", "confirmation": "Bench test of one valve.",
   "summary": "Valve coils driven active high", "governs": ["VDT2E3"], "superseded_by": ["DCC4U5"], "status": "approved"},
  {"id": "DCC4U5", "kind": "decision", "subtype": "design", "text": "Valve coils are driven active low.", "question": "Which polarity drives the valve coils?",
   "criteria": ["fail-safe"], "options": [opt("active low", "drive low to open", True, "fail-safe", "passage:PSE6W7"), opt("active high", "drive high to open", False, "not fail-safe", "item:DCB3T4")],
   "choice": "Drive low to open.", "rationale": "A cut wire must not open a valve.", "consequences": "The valve driver inverts the open command.", "confirmation": "Bench test of one valve with a cut wire.",
   "summary": "Valve coils driven active low, fail-safe", "governs": ["VDT2E3"], "supersedes": ["DCB3T4"], "status": "draft",
   "source": [{"section": "2.4", "exact": "The valve drivers are built in programmable logic"}]},
  {"id": "ISB3L4", "kind": "issue", "iss": "ISS-2", "subtype": "assumption", "text": "The PS keeps its clock across a power cut.", "concerns": ["DCA2S3"],
   "answer": "Yes: the PS clock has a backup cell (items gate, 2026-11-30)."},
  {"id": "OSA2V3", "kind": "context", "subtype": "operational-scenario", "text": "Scheduled watering: at a time of the schedule, the controller opens the valves of the scheduled beds, runs the pump and reports the cycle.",
   "source": [{"section": "2.1", "exact": "A watering cycle starts at the times of the schedule that the operator sets."}],
   "instances": [{"name": "both beds", "elements": ["VDN4F5", "VDS6G7"]}]},
  {"id": "OSB3W4", "kind": "context", "subtype": "operational-scenario", "status": "draft",
   "text": "Manual flush: the operator asks to flush one bed; the controller opens its valve and reports when it is open."},
  {"id": "SFA4X5", "kind": "scenario", "text": "Scheduled watering across the controller", "derives-from": ["OSA2V3"], "scope": ["PSW6C7", "VDN4F5", "VDS6G7"],
   "trigger": "A time of the schedule is reached.", "preconditions": "The pump is stopped.", "outcome": "The scheduled beds are watered and the console shows the cycle.",
   "test_case": "Bench test with two beds scheduled.", "instances": [{"name": "both beds", "elements": ["VDN4F5", "VDS6G7"]}],
   "steps": [{"element": "PSW6C7", "item": "CHC5E6", "via": "IFO4P5"}, {"element": "VDN4F5", "item": "CHB4D5", "via": "IFN6L7"},
             {"element": "VDS6G7", "item": "CHB4D5", "via": "IFS8M9"}],
   "realizes": ["CHB4D5", "CHC5E6"]},
]}
w("syr/graph/irrigation-system.yaml", system, HDR)
pl = {"level": "pl", "status": "draft", "items": [
  {"id": "RPA2Y3", "kind": "requirement", "basis": "derived", "text": "The valve driver shall drive the valve coil within the coil drive time of the open command.",
   "derives-from": ["CHB4D5"], "allocated-to": ["VDT2E3"], "uses": ["PPA2B4"], "held": ["DCC4U5"], "type": "performance"},
  {"id": "RPB3Z4", "kind": "requirement", "basis": "derived", "text": "The valve driver shall report the state of its valve.", "derives-from": ["CHB4D5"], "allocated-to": ["VDT2E3"], "type": "functional"},
  {"id": "RPC4A5", "kind": "requirement", "basis": "derived", "text": "The sensor hub shall filter each moisture sample.", "allocated-to": ["SHB8H9"], "type": "functional",
   "note": "Agent's note: no source passage asks for a filter; written from the existing design."},
  {"id": "PPA2B4", "kind": "parameter", "text": "Coil drive time", "value": {"all": "50"}, "unit": "ms", "derives-from": ["RPA2Y3"]},
  {"id": "ISF7R8", "kind": "issue", "iss": "ISS-4", "subtype": "gap", "text": "Asked of the hydraulics lead: what flow limit does each valve take?", "concerns": ["RPB3Z4"]},
]}
w("syr/graph/irrigation-pl.yaml", pl, HDR)
ps = {"level": "ps", "status": "draft", "items": [
  {"id": "RSA2C5", "kind": "requirement", "basis": "derived", "text": "The PS software shall flush a bed on an operator request.", "derives-from": ["CHC5E6"], "allocated-to": ["PSW6C7"], "type": "functional"},
  {"id": "RSB3D6", "kind": "requirement", "basis": "derived", "text": "The PS software shall wait for the valve state before it reports a flush.", "derives-from": ["CHC5E6"], "allocated-to": ["PSW6C7"], "type": "functional"},
  {"id": "SFB5E7", "kind": "scenario", "text": "Manual flush of one bed", "derives-from": ["OSB3W4"], "scope": ["PSW6C7", "VDT2E3"],
   "trigger": "The operator asks to flush one bed.", "preconditions": "No watering cycle runs.", "outcome": "The bed is flushed, or a flush fault is reported.",
   "test_case": "Bench test: flush the north bed.", "instances": [{"name": "both beds", "elements": ["VDN4F5", "VDS6G7"]}],
   "steps": [{"call": "valve_drv.open_valve", "args": ["VDN4F5"], "instance": "VDN4F5"},
             {"call": "valve_drv.read_state", "predicate": {"read": "valve_drv.read_state", "value": "open"}, "deadline": "PAR4R5",
              "on_expiry": "report a flush fault to the operator console"},
             {"call": "ps_sw.notify_console", "guard": "the valve is open", "via": "IFO4P5"}],
   "realizes": ["RSA2C5", "RSB3D6"]},
]}
w("syr/graph/irrigation-ps.yaml", ps, HDR)

# ---------------------------------------------------------------- module specification and trace
w("spec/valve_drv/spec.yaml", {"module": "valve_drv", "ports": [{"name": "coil", "direction": "out", "width": 1}], "behaviour": [{"row": "open", "within": "coil drive time"}]}, HDR)
w("spec/valve_drv/spec.trace.yaml", {"fields": {"/ports/0": ["RPA2Y3"], "/behaviour/0": ["RPA2Y3", "PPA2B4"], "/status": ["RPB3Z4"]}, "ids": {"m1a2b3c": "VDT2E3"}}, HDR)

# ---------------------------------------------------------------- layout (presentation only)
w("architecture/irrigation/explorer-layout.yaml", {"categories": {
   "drive": {"name": "Valve drive", "ids": ["IFN6L7", "IFS8M9"]}, "bus": {"name": "Register bus", "ids": ["IFR2N3"]},
   "operator": {"name": "Operator link", "ids": ["IFO4P5"]}},
   "aliases": {"SOI2A3": "Controller"}}, HDR + "\n# Layout file of the block diagram: presentation only.")

# ---------------------------------------------------------------- gate files
a = "architecture/irrigation/"
w(a + "check/failures.yaml", {"failures": [
  {"rule": "allocation", "item": "RQE7G8", "issue": None},
  {"rule": "derivation", "item": "RPC4A5", "issue": "ISA2K3", "cause": "gap"}]}, HDR)
w(a + "gate/g1-sample.yaml", {"seed": 7, "sections": [{"section": "2.1", "what": "watering cycle"}]}, HDR)
w(a + "requests/2.3.yaml", {"unit": "2.3", "request": "An obligation to record each watering cycle, which only the text of section 2.3 states.",
   "passages": ["PSD5V6"], "waits": ["CHC5E6"],
   "proposals": [{"id": "PRA8H9", "number": "P-1", "allocation": ["PSW6C7"]},
                 {"id": "PRB9Q2", "number": "P-2", "text": "The controller shall keep the record of the cycles for 30 days.", "allocation": ["PSW6C7"]}]}, HDR)
t(a + "answers/g1-proposals.md", "# Answers to the proposals of G1\n\nDate: 2026-12-11\n\n| Proposal | Answer |\n|---|---|\n| P-1 | Keep: log both the start and the end. |\n| set | Every recommendation. |\n")
t(a + "answers/g1.md", "# Answers of gate G1\n\n| Doubt | Answer | Date |\n|---|---|---|\n| D-2 | Change: allocate the open command to each valve driver instance, not to the type. | 2026-12-10 |\n"
  "| D-3 | Open: ask the hydraulics lead which flow limit each valve takes. | 2026-12-10 |\n| D-4 | Keep. | 2026-12-10 |\n")
w(a + "ledgers/applied-g1.yaml", {"gate": "G1", "date": "2026-12-11", "rows": [
  {"doubt": "D-2", "answer": "Change: allocate the open command to each valve driver instance, not to the type.", "outcome": "edit", "changed": ["RPA2Y3"], "added": ["PPA2B4"]},
  {"doubt": "D-3", "answer": "Open: ask the hydraulics lead which flow limit each valve takes.", "outcome": "open", "party": "hydraulics lead", "issue": "ISF7R8"},
  {"doubt": "D-4", "answer": "Keep.", "outcome": "answer", "changed": [], "added": []}]}, HDR)

# 30 doubts of G1
GR = ["requirements", "elements", "behaviour", "decisions", "holds"]
topics = {
 "requirements": [("Should the open command of the valves be allocated to each instance of the valve driver or to its type?", ["CHB4D5", "VDT2E3"], ["VDN4F5"]),
                  ("Does the report of a cycle start belong to the PS software alone?", ["CHC5E6"], ["PSW6C7"]),
                  ("Should the moisture measurement be allocated to the sensor hub?", ["RQD6F7"], ["SHB8H9"]),
                  ("Is the pump stop a requirement of the PS software or of the valve drivers?", ["RQE7G8"], []),
                  ("Should the proposed cycle record be allocated to the PS software?", ["PRA8H9"], ["PSW6C7"]),
                  ("Does the sampling period bind the sensor hub or the PS software?", ["PAR3Q4", "RQD6F7"], []),
                  ("Should the filter of the moisture samples be kept as a requirement of the sensor hub?", ["RPC4A5"], ["SHB8H9"])],
 "elements": [("Should the north and south valve drivers be two instances of one module?", ["VDN4F5", "VDS6G7"], ["VDT2E3"]),
              ("Does the sensor register bus need a full HSI class?", ["IFR2N3"], []),
              ("Should the operator link end at the PS software?", ["IFO4P5"], ["OPC4K5"]),
              ("Is the water pump unit an external system?", ["PMP2J3"], []),
              ("Does the north valve drive end at the instance element?", ["IFN6L7"], ["VDN4F5"]),
              ("Does the south valve drive end at the instance element?", ["IFS8M9"], ["VDS6G7"])],
 "behaviour": [("Is the manual flush an operational scenario of the thread although the source does not state it?", ["OSB3W4"], []),
               ("Should the scheduled watering run on both beds as one instance set?", ["OSA2V3", "SFA4X5"], []),
               ("Should the flush wait for the valve state before it reports?", ["SFB5E7", "RSB3D6"], []),
               ("Does the flush scenario need an off-nominal branch on expiry?", ["SFB5E7"], ["PAR4R5"]),
               ("Should the scheduled watering report each bed to the console?", ["SFA4X5", "CHC5E6"], []),
               ("Does the flush deadline need its own parameter?", ["PAR4R5"], [])],
 "decisions": [("Project-wide decision: which element schedules the watering cycles?", ["DCA2S3"], ["PSW6C7"]),
               ("Should the valve coils be driven active low, superseding the active-high decision?", ["DCC4U5", "DCB3T4"], ["VDT2E3"]),
               ("Is the assumption that the PS keeps its clock across a power cut acceptable?", ["ISB3L4", "DCA2S3"], []),
               ("Should the coil drive time be a parameter of the valve driver?", ["PPA2B4", "RPA2Y3"], []),
               ("Should the polarity decision govern the valve driver type?", ["DCC4U5"], ["VDT2E3"]),
               ("Should the schedule decision realize the watering requirement?", ["DCA2S3", "RQA2B3"], [])],
 "holds": [("Does section 2.3 contradict the pump stop of section 2.1?", ["RQE7G8", "PSD5V6"], []),
           ("Should requirements analysis be asked for the proposals of section 2.3?", ["PRA8H9"], []),
           ("The check of derivation fails on the moisture filter: keep it held by its issue?", ["RPC4A5", "ISA2K3"], []),
           ("Is the moisture range of the sensor hub to be asked of the source author?", ["ISA2K3", "RQD6F7"], []),
           ("Should the gap on the flow limit stay open?", ["ISF7R8"], [])],
}
causes = {"holds": ["contradiction", "open-request", "check", None, None]}
doubts = []
k = 0
for g in GR:
    for j, (q, ch, ctx) in enumerate(topics[g]):
        k += 1
        doubts.append({"g": g, "q": q, "ch": ch, "ctx": ctx, "j": j, "k": k})
# class: 20 major. Majors: first 4 of each group (20).
for d in doubts:
    d["cls"] = "major" if d["j"] < 4 else "minor"
# spread values: majors higher
for d in doubts:
    d["spread"] = (60 - d["k"]) if d["cls"] == "major" else (12 - d["j"])
order = sorted(doubts, key=lambda d: (d["cls"] != "major", -d["spread"], d["k"]))
# renumber D-1.. by rank? keep numbers as rows; ranks from order
num = {}
for r, d in enumerate(order, 1):
    d["rank"] = r
    d["n"] = f"D-{r}"
out = []
for d in order:
    opts = [{"label": "a", "text": "Keep the recommended reading: " + d["q"].lower().rstrip("?") + ", as the model holds it.",
             "edit": {"text": "No change of the model; the issues of the doubt get this answer.", "changes": d["ch"][:1], "adds": []}},
            {"label": "b", "text": "Change it: write the alternative the source allows and hold the items until the next gate.",
             "edit": {"text": "Rewrite the items the doubt changes with the alternative.", "changes": d["ch"], "adds": [{"kind": "issue", "text": "follow-up of the change"}]}}]
    x = {"number": d["n"], "question": d["q"], "options": opts, "recommendation": "a",
         "reason": "The source and the model agree on it, and no ruling of an earlier gate bears on it; the alternative adds work at the next level for no stated need.",
         "changes": d["ch"], "context": d["ctx"], "spread": d["spread"], "class": d["cls"], "group": d["g"], "rank": d["rank"],
         "form": "full" if d["rank"] <= 20 else "consent", "cause": None,
         "evidence": [{"passage": "PSA2S3"}, {"register": "regs/valve.yaml#CTRL.OPEN", "text": "reset value 0"}]}
    if d["g"] == "holds":
        x["cause"] = causes["holds"][d["j"]]
    if d["g"] == "behaviour" and d["j"] == 0:
        x["cause"] = "unstated-scenario"
    if d["g"] == "decisions" and d["j"] == 0:
        x["cause"] = "project-wide"; x["decision"] = "DCA2S3"
        x["options"].append({"label": "c", "text": "The operator console starts each cycle.", "edit": {"text": "Choose the third option of the decision.", "changes": ["DCA2S3"], "adds": []}})
    out.append(x)
byq = {x["question"]: x for x in out}
# seeded: cluster of three asking one question in other words, one with another recommendation
c1 = [byq[topics["elements"][3][0]], byq[topics["elements"][4][0]], byq[topics["elements"][5][0]]]
for x in c1:
    x["cluster"] = "C-1"
c1[2]["recommendation"] = "b"
c1[2]["reason"] = "The instance element is the end only if the type element ends no interface; the model shows both."
# seeded: ruling shown verbatim with its date
r = byq[topics["elements"][2][0]]
r["rulings"] = [{"gate": "items gate of requirements analysis", "row": "ISS-3", "text": "No: the console is not a safety device.", "date": "2026-11-30"}]
# seeded: minor spread, recommendation against that ruling: major
# seeded: a doubt without its reason
nr = byq[topics["behaviour"][5][0]]
del nr["reason"]
# seeded: unknown identifier in the text of a doubt
un = byq[topics["decisions"][4][0]]
un["question"] = "Should the polarity decision govern the valve driver type, as row QZ7X9K of the old record says?"
w(a + "gate/g1-doubts.yaml", {"gate": "G1", "clusters": [{"id": "C-1", "question": "Which element ends each valve drive interface: the pump, the instance element or the type element?"}],
   "doubts": out,
   "withdrawn": [{"number": "D-31", "question": "Is the console clock the time base of the schedule?", "reason": "Its premise no longer holds: the schedule decision puts the clock in the PS software."}]},
  HDR + "\n# Doubts file of gate G1, as the capability writes it (explorer specification §4.4).")
print("doubts", len(out), "major", sum(1 for x in out if x["class"] == "major"))

# ---------------------------------------------------------------- seeded: doubts file in the trial's form (no spread, class, group, rank)
alpha = "ABCDEFGHJKLMNPQRSTUVWXYZ"
def gid(prefix, n):  # made-up identifiers of six characters with a letter and a digit
    return prefix + alpha[n // 24 % 24] + str(2 + n % 8) + alpha[n % 24]
extra_reqs = [{"id": gid("QX", n) + "2", "kind": "requirement", "basis": "derived",
               "text": f"The programmable logic shall hold spare function {n + 1} of the bench build.", "allocated-to": ["PLE8D9"],
               "derives-from": ["RQA2B3"]} for n in range(40)]
for r in extra_reqs:
    r["id"] = r["id"][:6]
extra_pars = [{"id": f"UP{alpha[n]}{2 + n % 8}{alpha[(n * 5) % 24]}7"[:6], "kind": "parameter", "text": f"Unused bench constant {n + 1}",
               "value": str(n), "unit": "s"} for n in range(12)]
w("syr/graph/irrigation-bench.yaml", {"level": "system", "status": "draft", "items": extra_reqs + extra_pars},
  HDR + "\n# Seeded case: a container element (Programmable logic) with 40 dependents, and parameters no item uses.")
derived = {"gate": "G1", "doubts": [
  {"number": "X-1", "question": "Should two bench requirements leave the programmable logic?", "items": ["PLE8D9", extra_reqs[0]["id"], extra_reqs[1]["id"]],
   "options": ["a. Keep them in the programmable logic.", "b. Move them to the PS software."], "recommendation": "a. Keep them in the programmable logic.",
   "reason": "The bench build needs them there."},
  {"number": "X-2", "question": "Should the ten unused bench constants be removed?", "items": [p["id"] for p in extra_pars[:10]],
   "options": ["a. Remove them.", "b. Keep them for the next bench build."], "recommendation": "a. Remove them.", "reason": "No item uses them."},
  {"number": "X-3", "question": "Should the operator console be treated as a safety device?", "items": ["OPC4K5", "IFO4P5"],
   "options": ["a. Yes, add a safety requirement on the operator link.", "b. No, keep the console a plain external."],
   "recommendation": "a. Yes, add a safety requirement on the operator link.",
   "reason": "The console now starts flushes, which the earlier ruling did not foresee.",
   "against_ruling": {"gate": "items gate of requirements analysis", "row": "ISS-3", "text": "No: the console is not a safety device.",
                      "date": "2026-11-30", "why": "The recommendation makes the console a safety device, which the ruling excluded."}},
  {"number": "X-4", "question": "Should the manual flush be kept although the source does not state it?", "items": ["OSB3W4"], "cause": "unstated-scenario",
   "options": ["a. Keep it as a scenario of the thread.", "b. Remove it."], "recommendation": "a. Keep it as a scenario of the thread.",
   "reason": "The operators use it on every bench."},
  {"number": "X-5", "question": "Should the sensor register bus carry the sampling period?", "items": ["IFR2N3", "PAR3Q4"],
   "options": ["a. Yes.", "b. No, the PS software keeps it."], "recommendation": "b. No, the PS software keeps it.", "reason": "The period is a setting of the software."},
]}
w(a + "gate/g1-doubts-derived.yaml", derived, HDR + "\n# Seeded case: a doubts file in the trial's form, without spread, class, group, rank and form.")

# ---------------------------------------------------------------- G2: doubts of the PL and PS levels, ruling passed to the level
g2 = {"gate": "G2", "doubts": []}
g2q = [("Should the valve driver report its state on a status register?", ["RPB3Z4"], [], "elements", "major"),
       ("Is the coil drive time of 50 ms enough for the valves of the north beds?", ["PPA2B4"], ["VDN4F5"], "requirements", "major"),
       ("Should the flush wait report a fault on expiry?", ["SFB5E7"], [], "behaviour", "minor"),
       ("Should the PS software flush one bed at a time?", ["RSA2C5"], [], "requirements", "minor"),
       ("Is the flow limit of each valve still open?", ["ISF7R8"], [], "holds", "minor"),
       ("Should the polarity decision be approved now?", ["DCC4U5"], [], "decisions", "minor")]
for k, (q, ch, ctx, g, c) in enumerate(g2q, 1):
    g2["doubts"].append({"number": f"D-{k}", "question": q, "options": [{"label": "a", "text": "Keep the model as it is."},
        {"label": "b", "text": "Change the model as the question says."}], "recommendation": "a", "reason": "The level holds no need for the change.",
        "changes": ch, "context": ctx, "spread": 10 - k, "class": c, "group": g, "rank": k, "form": "full",
        "evidence": [{"passage": "PSE6W7"}]})
w(a + "gate/g2-doubts.yaml", g2, HDR)
w(a + "rulings/pl.yaml", {"level": "pl", "rulings": [{"gate": "G1", "id": "D-2", "items": ["RPA2Y3", "PPA2B4"], "question": "Allocation of the open command",
   "answer": "Change: allocate the open command to each valve driver instance, not to the type.", "date": "2026-12-10"}]}, HDR)

# ---------------------------------------------------------------- inputs files
common = {"thread": "irrigation", "tree": "project/syr/tree/product-tree.yaml", "tree_additions": ["project/syr/graph/irrigation-tree.yaml"],
          "graphs": ["project/syr/graph/irrigation.yaml", "project/syr/graph/issues.yaml", "project/syr/graph/parameters.yaml",
                     "project/syr/graph/irrigation-system.yaml", "project/syr/graph/irrigation-pl.yaml", "project/syr/graph/irrigation-ps.yaml"],
          "passages": ["project/syr/stated/passages.yaml"], "design_statements": "project/" + a + "ledgers/design-statements.yaml",
          "specs": [{"spec": "project/spec/valve_drv/spec.yaml", "trace": "project/spec/valve_drv/spec.trace.yaml"}],
          "layout": "project/" + a + "explorer-layout.yaml", "checks": "project/" + a + "check/failures.yaml"}
g1 = dict(common, gate="G1", levels=["system"], doubts="project/" + a + "gate/g1-doubts.yaml", answers="project/" + a + "answers/g1.md",
          ledgers=["project/" + a + "ledgers/applied-g1.yaml"], proposals=["project/" + a + "requests/2.3.yaml"],
          proposals_answers="project/" + a + "answers/g1-proposals.md", sample="project/" + a + "gate/g1-sample.yaml")
(root / "inputs-g1.yaml").write_text(HDR + "\n# Inputs file of the gate page of G1.\n" + yaml.safe_dump(g1, sort_keys=False))
der = dict(common, gate="G1", levels=["system"], doubts="project/" + a + "gate/g1-doubts-derived.yaml")
der["graphs"] = common["graphs"] + ["project/syr/graph/irrigation-bench.yaml"]
(root / "inputs-derived.yaml").write_text(HDR + "\n# Inputs file of the seeded doubts file in the trial's form.\n" + yaml.safe_dump(der, sort_keys=False))
g2m = dict(common, gate="G2", levels=["pl", "ps"], doubts="project/" + a + "gate/g2-doubts.yaml",
           earlier_answers=["project/" + a + "answers/g1.md"], ledgers=["project/" + a + "ledgers/applied-g1.yaml"],
           rulings=["project/" + a + "rulings/pl.yaml"])
(root / "inputs-g2.yaml").write_text(HDR + "\n# Inputs file of the gate page of G2.\n" + yaml.safe_dump(g2m, sort_keys=False))
print("written", root)
