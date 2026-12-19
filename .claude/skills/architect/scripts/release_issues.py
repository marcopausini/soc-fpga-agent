# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""The open issues of a thread by owner, for its release (spec process.md §8, AD-20; SYR §1.1, SYR-28).

Usage:
  uv run release_issues.py <project> <thread>     # Markdown table on stdout, one row per open issue, ordered by owner
  uv run release_issues.py --selftest
An issue belongs to the thread when an item of the thread's view cites it (archmodel.py: the thread file, its flows
and subfunctions, the slices of its elements, the device models of their part types, the allocations of its
requirements) or a file of `arch/modules/<element>/` of one of its elements does, or an issue item of `syr/graph/`
concerns one of the thread's requirements. Read from `syr/issues.md` (columns
by header name: ID, Question or finding, Kind, Owner, Status) and `syr/config.yaml` (`issues.owners`).
Exit 0 when every open issue listed names owners of `issues.owners`; 2 when one does not (the release gate fails);
1 on an error.
"""
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel

ISS = re.compile(r"\bISS-\d+\b")


def cells(line: str) -> list[str]:
    s = line.strip().strip("|")
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def read_issues(project: Path) -> dict[str, dict]:
    """{number: {question, kind, owner, status}} of the table of `syr/issues.md` whose header has an ID column."""
    out: dict[str, dict] = {}
    head = None
    for line in (project / "syr/issues.md").read_text(encoding="utf-8").splitlines():
        if not line.lstrip().startswith("|"):
            head = None
            continue
        c = cells(line)
        if head is None:
            head = c if "ID" in c else []
            continue
        if not head or not c or not ISS.fullmatch(c[0]):
            continue
        r = dict(zip(head, c))
        out[r["ID"]] = {"question": r.get("Question or finding", ""), "kind": r.get("Kind", ""),
                        "owner": r.get("Owner", ""), "status": r.get("Status", "").lower()}
    return out


def owners_of(text: str) -> list[str]:
    """As `issues.owners_of` of the `requirements-engineer` tool: `bench (a); software team (b)` -> both."""
    return [re.sub(r"\s*\([^)]*\)\s*$", "", p).strip() for p in (text or "").split(";") if p.strip()]


def thread_issues(project: Path, thread: str) -> set[str]:
    v = archmodel.thread_view(project, thread)
    texts = [archmodel.dump(v), (project / f"arch/threads/{thread}.yaml").read_text(encoding="utf-8")]
    m = archmodel.load_model(project)
    parts = set()
    for e in v["elements"]:
        s = archmodel.element_slice(project, e)
        texts.append(archmodel.dump(s))
        if s and s["element"].get("part_type"):
            pt = s["element"]["part_type"]
            parts |= set(pt if isinstance(pt, list) else [pt])
        d = project / "arch/modules" / e
        if d.is_dir():
            texts += [f.read_text(encoding="utf-8", errors="replace") for f in sorted(d.rglob("*")) if f.is_file()]
    for pt in sorted(parts):
        if pt in m["parts"]:
            texts.append(archmodel.dump(m["parts"][pt]))
    reqs = set(v["requirements"])
    texts += [archmodel.dump(a) for a in m.get("allocations") or [] if a.get("requirement") in reqs]
    found = {x for t in texts for x in ISS.findall(t)}
    for g in sorted((project / "syr/graph").glob("*.yaml")):   # issue items of SYR on the thread's requirements
        for it in ((yaml.safe_load(g.read_text(encoding="utf-8")) or {}).get("issues") or []):
            if isinstance(it, dict) and it.get("iss") and reqs & set(it.get("concerns") or []):
                found.add(str(it["iss"]))
    return found


def table(project: Path, thread: str) -> tuple[str, int]:
    iss = read_issues(project)
    cfg = yaml.safe_load((project / "syr/config.yaml").read_text(encoding="utf-8")) or {}
    allowed = set(((cfg.get("issues") or {}).get("owners") or {}).keys())
    nums = sorted((n for n in thread_issues(project, thread) if n in iss and iss[n]["status"] == "open"),
                  key=lambda n: (iss[n]["owner"], int(n.split("-")[1])))
    rows = ["| Owner | Issue | Kind | Question or finding |", "|---|---|---|---|"]
    bad = 0
    for n in nums:
        r = iss[n]
        names = owners_of(r["owner"])
        miss = not names or not allowed or any(x not in allowed for x in names)
        bad += miss
        q = r["question"] if len(r["question"]) <= 160 else r["question"][:157] + "..."
        rows.append(f"| {r['owner'] or '(none)'}{' (not allowed)' if miss else ''} | {n} | {r['kind']} | {q.replace('|', chr(92) + '|')} |")
    counts = {}
    for n in nums:
        for o in owners_of(iss[n]["owner"]) or ["(none)"]:
            counts[o] = counts.get(o, 0) + 1
    summary = f"{len(nums)} open issues of thread {thread}: " + ", ".join(f"{o} {k}" for o, k in sorted(counts.items()))
    unknown = sorted(n for n in thread_issues(project, thread) if n not in iss)
    tail = [summary] + ([f"cited but not in syr/issues.md: {', '.join(unknown)}"] if unknown else []) + \
        ([f"FAIL: {bad} open issues without an owner of issues.owners"] if bad else [])
    return "\n".join(rows + [""] + tail) + "\n", bad


def selftest() -> int:
    ok = True

    def expect(name: str, got, want) -> None:
        nonlocal ok
        hit = got == want
        print(f"{'OK  ' if hit else 'MISS'} {name}" + ("" if hit else f"  got {got!r}, want {want!r}"))
        ok &= hit

    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        docs = archmodel.fixture()
        docs["model"]["allocations"].append({"requirement": "BBBBBB", "issue": "ISS-3"})
        docs["model"]["parts"]["xchip"]["profile"][0]["issue"] = "ISS-4"
        w = docs["model"]["subfunctions"][0]
        w["lifelines"].append("DEVDEV")
        w["steps"].append({"from": "app", "to": "DEVDEV", "call": "DEVDEV.init", "traces": ["BBBBBB"]})
        archmodel.write_fixture(p, docs)
        (p / "arch/modules/mod").mkdir(parents=True)
        (p / "arch/modules/mod/spec.yaml").write_text("latency: {tbd: ISS-2}\n")
        (p / "syr/graph/i.yaml").write_text("issues:\n- {id: IIIIII, iss: ISS-6, concerns: [AAAAAA]}\n- {id: JJJJJJ, iss: ISS-5, concerns: [ZZZZZZ]}\n")
        (p / "syr/config.yaml").write_text("issues:\n  owners:\n    bench: the lab\n    software team: the SW team\n")
        (p / "syr/issues.md").write_text(
            "| ID | Question or finding | Raised by | Kind | Owner | Status | Answer |\n|---|---|---|---|---|---|---|\n"
            "| ISS-1 | Lock time? | t | tbd-value | bench | open | |\n"
            "| ISS-2 | Latency? | t | microarchitecture | PL team | open | |\n"
            "| ISS-3 | Which element? | t | architecture | bench (a); software team (b) | open | |\n"
            "| ISS-4 | Rate? | t | tbd-device | bench | closed | 2 GHz |\n"
            "| ISS-5 | Not cited | t | tool | bench | open | |\n"
            "| ISS-6 | On a requirement | t | finding | bench | open | |\n")
        expect("issues of the thread: flow, module folder, allocation, device model, graph item",
               sorted(thread_issues(p, "t")), ["ISS-1", "ISS-2", "ISS-3", "ISS-4", "ISS-6"])
        out, bad = table(p, "t")
        lines = out.splitlines()
        expect("open only, ordered by owner; an owner not configured marked",
               [ln.split(" | ")[1] for ln in lines[2:6]], ["ISS-2", "ISS-1", "ISS-6", "ISS-3"])
        expect("not allowed marked", "PL team (not allowed)" in lines[2], True)
        expect("one failure", bad, 1)
        expect("summary per owner", lines[-2], "4 open issues of thread t: PL team 1, bench 3, software team 1")
    print("selftest " + ("passed" if ok else "FAILED"))
    return 0 if ok else 2


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 3:
        print(__doc__)
        return 1
    try:
        out, bad = table(Path(argv[1]), argv[2])
    except (ValueError, OSError) as e:
        print(f"error: {e}")
        return 1
    sys.stdout.write(out)
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
