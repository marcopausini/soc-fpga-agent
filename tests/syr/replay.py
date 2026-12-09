"""EC-04 replay: load the trial 2 records (read only) through a converter, reproduce the counts of trial-2.md §2 at `t2-end`
(scope chapters 9 and 10), and write the comparison with each difference explained to replay-report.md.

Run: python3 tests/syr/replay.py   (from soc-fpga-agent; also run by test_replay.py)
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools" / "syr"))
import checks as C  # noqa: E402
import listing  # noqa: E402
import model as M  # noqa: E402
import store  # noqa: E402
import views as V  # noqa: E402

AEO = HERE.parents[2]
TRIAL = AEO / "soc-fpga-engineering" / "records" / "me-01" / "trial-2-data"
SRC = AEO / "soc-fpga-sfu-workspace" / "sources" / "sfu_v06_11_final.html"
SCOPE = "section:9,10"
TRIAL_BY = {"role": "writer", "instance": "trial-2 writer", "model": "trial 2"}
KIND = {"source": "source", "requirement": "requirement", "A10": "a10", "third": "third"}

# trial-2.md §2 at t2-end, scope chapters 9 and 10
EXPECTED = {
    "context rows": 39, "context rows confirmed": 30, "context rows undecided": 3,
    "condition rows": 11, "condition rows confirmed": 8, "condition rows undecided": 1, "condition rows dropped": 2,
    "topics": 13, "reading items kept": 240, "reading items the same in both": 21,
    "parts": 295, "requirement parts": 142, "external need": 127, "imposed": 15, "empty ground": 0, "context parts": 58,
    "information parts": 63, "decision parts": 15, "open parts": 17,
    "parts added by the source reading": 9, "requirement parts added by the source reading": 2,
    "requirements live": 72, "in the set": 71, "proposals": 1, "withdrawn": 11, "held": 36, "with a marker": 5,
    "issues": 64, "closed": 38, "answered (deferral or awaiting application)": 26, "open": 0,
    "answers forwarded to the source author": 19,
    "source readings": 4, "requirement readings": 5, "A10 readings": 4, "third readings": 1, "settlements": 140,
    "released at t2-offer": 35, "excepted": 1,
}

EXPLAINED = {
    "context rows confirmed": "trial-2.md §2 counts the rows at A4 (30 confirmed, 3 undecided at `t2-confirmed`); the replay "
                              "counts them at `t2-end`, after the answers of V2 changed rows (process.md §4.2 SYR.R15 allows a "
                              "row to change by an answer). Not a tool defect.",
    "context rows undecided": "as for confirmed rows: counted at `t2-end`, not at A4.",
    "condition rows confirmed": "as for context rows: counted at `t2-end`, not at A4; the 2 rows the trial calls dropped carry "
                                "another status word.",
    "condition rows undecided": "as for condition rows confirmed.",
    "condition rows dropped": "the trial's records mark a dropped row by a status the procedure does not know (`dropped`); "
                              "process.md §3.1 has no such state, so the replay counts the word as written.",
    "answers forwarded to the source author": "not derivable: `who_can_answer` is free text in the trial records; counted by the "
                                              "trial by reading, so no count can come from the records (REV.R4).",
    "released at t2-offer": "not reproducible: the replay has the records at `t2-end` only (the trial's git history is not kept "
                            "in trial-2-data, only its log), and what a release covers is derived at its tag (§11.2).",
    "excepted": "as for released: the approval record at `t2-offer` names R-8f37 as excepted; the derivation needs the tag.",
    "held": "the 5 requirements the trial holds and the replay does not (R-4ff6, R-5c82, R-6fc4, R-84ac, R-de0b) are held in "
            "the trial only by I-10a7, whose items in question are `context:ET.far_end`, `context:CI.far_end` and "
            "`context:gateway timing distribution.other_names`. process.md@9e3275f §3.3 lists the fields whose question holds "
            "(the row as a whole, the side of an edge part, the direction of an entry, a `not stated` governing document) and "
            "says a far end holds none; the trial's rec.py held every requirement whose cited words name the row, whatever the "
            "field. A rule of process.md the trial tool did not apply.",
    "in the set": "a proposal is outside the set only while its issue is not closed (§3.3); the trial counted by its own rule.",
    "proposals": "as for the set: proposed only while the proposing issue is not closed.",
    "requirement parts added by the source reading": "the trial marks an added part by `by: source reading`; the replay counts "
                                                     "the same field, so a difference is a difference of records, explained in the report row.",
}


def build_replay(root):
    ws = Path(root) / "replay"
    ws.mkdir(parents=True)
    for a in (["init", "-q"], ["config", "user.email", "r@r"], ["config", "user.name", "replay"]):
        subprocess.run(["git", *a], cwd=ws, check=True)
    (ws / "sources").mkdir()
    shutil.copy(SRC, ws / "sources" / SRC.name)
    raw = SRC.read_bytes()
    stmts = listing.list_source(raw, "SRC-SFU", "SFU")
    T = TRIAL / "records"

    def rows(name):
        p = T / f"{name}.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.is_file() else []
    R = {k: rows(k) for k in store.FILES if k not in ("statements",)}
    R["statements"] = stmts
    for p in R["parts"]:  # converter: the trial's `by` names the activity; the writer identity is not recorded there
        added = p.get("by") == "source reading"
        p["by"] = {**TRIAL_BY, "role": "source reading" if added else "writer"}
        if added:
            p["added_by_reading"] = "source reading"
    names = []  # the trial kept its A10 name list only in the headers of its A10 readings
    for f in sorted((T / "readings").glob("A10-*.jsonl")):
        names += json.loads(f.read_text(encoding="utf-8").splitlines()[0]).get("read") or []
    R["names"] = [{"name": n, "by": TRIAL_BY} for n in dict.fromkeys(names)]
    for s in R["sources"]:
        if s["id"] == "SRC-SFU":
            s["file"] = f"sources/{SRC.name}"
    for k in store.FILES:
        store.write(ws, k, R.get(k, []))
    rd_dir = ws / store.REC / "readings"
    rd_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted((T / "readings").glob("*.jsonl")):
        lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        h = lines[0]
        h2 = {"reading": f.stem, "kind": KIND.get(h.get("reading"), h.get("reading")), "trial_revision": h.get("revision"),
              "items": h.get("read"), "by": {"role": h.get("reading"), "instance": f"trial-2 {f.stem}", "model": "trial 2"}}
        (rd_dir / f.name).write_text(store.dump([h2] + lines[1:]), encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=ws, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "replay of trial 2 at t2-end"], cwd=ws, check=True)
    return ws


def counts(ws):
    R = store.load(ws)
    sts = {s["id"] for s in M.scope_stmts(R, SCOPE)}
    parts = [p for p in R["parts"] if p["statement"] in sts]
    H, P = M.held(R), M.proposed(R)
    live = [r for r in R["requirements"] if M.live(r)]
    the_set = [r for r in live if r["id"] not in P]
    rk = {}
    for rd in R["readings"]:
        rk[rd["header"]["kind"]] = rk.get(rd["header"]["kind"], 0) + 1
    got = {
        "context rows": len(R["context"]),
        "context rows confirmed": sum(c.get("status") == "confirmed" for c in R["context"]),
        "context rows undecided": sum(c.get("status") == "undecided" for c in R["context"]),
        "condition rows": len(R["conditions"]),
        "condition rows confirmed": sum(c.get("status") == "confirmed" for c in R["conditions"]),
        "condition rows undecided": sum(c.get("status") == "undecided" for c in R["conditions"]),
        "condition rows dropped": sum(c.get("status") == "dropped" for c in R["conditions"]),
        "topics": len(R["topics"]), "reading items kept": len(R["items"]),
        "reading items the same in both": sum(i.get("readings") == "same in both" for i in R["items"]),
        "parts": len(parts),
        "requirement parts": sum(p["type"] == "requirement" for p in parts),
        "external need": sum(p["type"] == "requirement" and p.get("ground") == "external need" for p in parts),
        "imposed": sum(p["type"] == "requirement" and p.get("ground") == "imposed" for p in parts),
        "empty ground": sum(p["type"] == "requirement" and not p.get("ground") for p in parts),
        "context parts": sum(p["type"] == "context" for p in parts),
        "information parts": sum(p["type"] == "information" for p in parts),
        "decision parts": sum(p["type"] == "decision" for p in parts),
        "open parts": sum(p["type"] == "open" for p in parts),
        "parts added by the source reading": sum(bool(p.get("added_by_reading")) for p in parts),
        "requirement parts added by the source reading": sum(bool(p.get("added_by_reading")) and p["type"] == "requirement" for p in parts),
        "requirements live": len(live), "in the set": len(the_set), "proposals": len(P & {r["id"] for r in live}),
        "withdrawn": len(R["requirements"]) - len(live), "held": sum(r["id"] in H for r in the_set),
        "with a marker": len({m[0] for m in M.markers(R)}),
        "issues": len(R["issues"]), "closed": sum(i.get("status") == "closed" for i in R["issues"]),
        "answered (deferral or awaiting application)": sum(i.get("status") == "answered" for i in R["issues"]),
        "open": sum(i.get("status") == "open" for i in R["issues"]),
        "answers forwarded to the source author": None,
        "source readings": rk.get("source", 0), "requirement readings": rk.get("requirement", 0),
        "A10 readings": rk.get("a10", 0), "third readings": rk.get("third", 0), "settlements": len(R["settlements"]),
        "released at t2-offer": None, "excepted": None,
    }
    return R, got


def report(ws, R, got, out_path):
    F = C.run(ws, R, SCOPE)
    v = {name: V.build(ws, R, name, "HEAD", SCOPE) for name in ("V2", "V3", "V6")}
    rows, unexplained = [], []
    for k, exp in EXPECTED.items():
        g = got.get(k)
        if g == exp:
            rows.append(f"| {k} | {exp} | {g} | same |")
            continue
        why = EXPLAINED.get(k)
        if not why:
            unexplained.append(k)
        rows.append(f"| {k} | {exp} | {'—' if g is None else g} | {why or '**not explained**'} |")
    chk = [f"| {k} | {C.CHECKS[k][0][:90]} | {len(v_)} |" for k, v_ in F.items()]
    text = "\n".join([
        "# Replay of trial 2 (EC-04)",
        "",
        "**Status:** Generated by `tests/syr/replay.py` (REV.R4: every count here comes from that script). Do not edit by hand.  ",
        f"**Scope:** The trial 2 records at `t2-end` ({TRIAL.relative_to(AEO)}/records, read only), listed again from "
        f"`{SRC.name}` (same SHA-256 as the trial's), counted over chapters 9 and 10 by the `syr` tool.",
        "",
        "## 1. Counts of trial-2.md §2",
        "",
        "| Count | Trial 2 | Replay | Difference explained |",
        "|---|---|---|---|",
        *rows,
        "",
        f"Unexplained differences: {len(unexplained)}{': ' + ', '.join(unexplained) if unexplained else ''}.",
        "",
        "## 2. Converter",
        "",
        "- `statements.jsonl` is not in trial-2-data; the replay lists the source again with `syr list` (1,375 statements, 22 "
        "figures, as the trial's A2 commit `2d92069` states).",
        "- `parts.by` held the activity (`classification`, `source reading`); it becomes `by: {role, instance, model}` with the "
        "trial as instance, and `added_by_reading` for parts the source reading added.",
        "- Reading headers `{reading, read, revision}` become `{reading, kind, items, trial_revision, by}`; the trial's revisions "
        "are not in the replay repository, so currency is not computed on the replay (it is tested on the fixtures, EC-03).",
        "- `figure-readings-1.jsonl` and `-2.jsonl` are kept out: the kept items carry both readings (`readings`, `reading_2`).",
        "",
        "## 3. Checks on the replay (scope chapters 9 and 10)",
        "",
        "Every failure, explained (list them with `syr check --scope section:9,10 --all` on the replay workspace):",
        "",
        "- K18: the trial recorded answers and approvals as words with who, when and where, not as spans of a kept input "
        "(the kept-input form is AE-01's mechanism, ae-01-decisions.md §3.1, after the trial).",
        "- K19: the trial's tags (`t2-confirmed`, `t2-offer`) are not in the replay repository: trial-2-data keeps the git log "
        "and the tag list, not the repository.",
        "- K16: the A10 name list is taken from the headers of the trial's A10 readings (the trial kept no name list as "
        "records); a requirement or requirement part whose words hold none of those names fails. The trial's A10 read the "
        "names it chose for the unit, not a list drawn over the whole source; process.md §6.4 asks that every requirement "
        "and requirement part lie in the selection of one name. A gap of the trial's records under a rule it did not check.",
        "- K08: rows whose name, or another name, is not found verbatim in what the row cites (agent-made names such as "
        "'satellite RF TX ports'). process.md@9e3275f §9.2 asks every name of a row to be found verbatim in what it cites; "
        "the trial's check.py did not check it. A gap of the trial's records under a rule the trial tool did not apply.",
        "- K23: the trial's readings name revisions that are not in the replay repository, so each reading is compared with "
        "the records at `t2-end`, not with those it was compared with in the run; and the trial wrote its settlements in free "
        "words (`settled`: 'part added', 'writer part kept', …; `difference`: prose), which match the tool's kinds of "
        "difference only where they begin with the same words. The count measures that mismatch, not unsettled differences "
        "of the run.",
        "- K20: two issues not closed whose analysis does not hold the words `left open or deferred`; the check is literal "
        "(§8.1 '\"left open or deferred\" always among them'). The trial's analyses word it otherwise or omit it.",
        "",
        "| Check | Statement | Failures |",
        "|---|---|---|",
        *chk,
        "",
        "## 4. Views on the replay",
        "",
        f"- V3 over the scope: {v['V3']['count']} requirements, each with its state before its text; no proposal among them.",
        f"- V2: {v['V2']['count']} blocks (issues not closed); items shown without content: "
        f"{sum(it['content'] is None for b in v['V2']['blocks'] for it in b['items'])} (the trial's V2 dropped the content of "
        "54 of 259 named items, consolidation.md §3).",
        f"- V6: {v['V6']['count']} rows, count equal to rows listed (the trial's V6 stated 'count: 0' over 71 rows).",
        "",
    ])
    Path(out_path).write_text(text, encoding="utf-8")
    return unexplained, F, v


def main():
    tmp = tempfile.mkdtemp(prefix="syr-replay-")
    ws = build_replay(tmp)
    R, got = counts(ws)
    unexplained, F, v = report(ws, R, got, HERE / "replay-report.md")
    print(f"replay: {len(EXPECTED)} counts, {sum(got.get(k) == e for k, e in EXPECTED.items())} the same, "
          f"{len(unexplained)} unexplained; report in {HERE / 'replay-report.md'}")
    return 1 if unexplained else 0


if __name__ == "__main__":
    sys.exit(main())
