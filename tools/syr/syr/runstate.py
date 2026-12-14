"""Run folders under the configured call-records folder (specification §1 Terms, §2.2): `run.json`, the resume
(SYRA.R29), the stop report and the summary (SYRA.R30, SYRA.R168), the driver events of a run (SYRA.R213).

A run folder is named by its unit of work, so that a new start of the same command finds it again: `import/`,
`split/<k>/`, `reconcile/<section>/`, `propose/<section>/`, `areas/<k>/`, `answers/<gate>/` (`folder_name`).

`run.json`: `folder`, `mode` (`project` or `out`), `seed` (the configured one or one drawn at the first start, kept
on resume; §1 Terms), `starts` (run id, command line, date of each start), `stages` (per finished stage: the
SHA-256 of its inputs and outputs, its outcome), `calls` (per call name: its stage, the SHA-256 of its request, its
outcome; written by the adapter), `events` (per driver event: name, run id, paths, commit or null, tokens), and any
field a command adds through `data`.

Provenance: `runstate.py` at tag `wi-019-final`; the folder per unit of work, the summary, the events.
"""
import datetime
import json
import secrets
import shutil
from pathlib import Path

from syr.common import TOOL, dump_json, sha256_bytes, sha256_file, write


def new_run_id():
    return datetime.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3)


def folder_name(command, unit=None):
    """The run folder of a unit of work: `import`, `split/<k>`, `reconcile/<section>`, `propose/<section>`,
    `areas/<k>`, `answers/<gate>`."""
    return command if unit is None else f"{command}/{unit}"


def _jsonable(v):
    return v if isinstance(v, (str, int, float, bool, type(None))) else str(v)


class Run:
    """The record of one run folder. `argv` is the command line (for `starts` and the resume command)."""

    def __init__(self, calls_dir, folder, argv, cfg, mode):
        self.calls_dir = Path(calls_dir)
        self.folder = str(folder)
        self.dir = self.calls_dir / self.folder
        self.path = self.dir / "run.json"
        self.argv = list(argv)
        self.cfg = cfg
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
        self.run_id = new_run_id()
        d = self.data
        d.setdefault("folder", self.folder)
        d["mode"] = mode
        if "seed" not in d:
            d["seed"] = cfg.get("seed") if cfg.get("seed") is not None else secrets.randbelow(2 ** 31)
        d.setdefault("starts", []).append({"run_id": self.run_id, "command": " ".join(self.argv),
                                           "date": datetime.datetime.now().isoformat(timespec="seconds")})
        for k in ("stages", "calls"):
            d.setdefault(k, {})
        d.setdefault("events", [])
        self.summary = Summary(self)
        self.outcome = None
        self.save()

    @property
    def seed(self):
        return self.data["seed"]

    def save(self):
        write(self.path, dump_json(self.data))

    # ------------------------------------------------------------ stages (SYRA.R29)
    def rel(self, p):
        try:
            return Path(p).resolve().relative_to(self.dir.resolve()).as_posix()
        except ValueError:
            return str(p)

    def sig(self, things):
        """{label: SHA-256} of the inputs or outputs of a stage: a Path (labelled by its path in the run folder,
        None when absent), or a (label, bytes or str or None) pair, the label `project:<path>` for a project file
        read through the store."""
        out = {}
        for t in things:
            if isinstance(t, tuple):
                label, data = t
                if data is None:
                    out[str(label)] = None
                else:
                    out[str(label)] = sha256_bytes(data.encode("utf-8") if isinstance(data, str) else data)
            else:
                p = Path(t)
                out[self.rel(p)] = sha256_file(p) if p.is_file() else None
        return out

    def done(self, stage, inputs):
        """True when the stage finished with these inputs and its outputs in the run folder are as recorded."""
        rec = self.data["stages"].get(stage)
        if not rec or rec.get("outcome") != "done" or rec.get("inputs") != self.sig(inputs):
            return False
        for label, sha in (rec.get("outputs") or {}).items():
            if label.startswith("project:"):
                continue  # a project file: it is an input of the stage that reads it
            p = self.dir / label
            if (sha256_file(p) if p.is_file() else None) != sha:
                return False
        return True

    def finish(self, stage, inputs, outputs, outcome="done"):
        self.data["stages"][stage] = {"inputs": self.sig(inputs), "outputs": self.sig(outputs), "outcome": outcome}
        self.save()

    def discard_from(self, stage, order):
        """`--from <stage>` (SYRA.R29): the stage and those after it in `order` discarded; their files in the run
        folder and the records of their calls moved to `<date>/` of the run folder. Returns the stages discarded."""
        from syr.common import Refused
        if stage not in order:
            raise Refused(f"--from {stage}: no such stage; the stages are {', '.join(order)}")
        gone = order[order.index(stage):]
        day = self.dir / datetime.date.today().isoformat()
        moved = set()
        for st in gone:
            rec = self.data["stages"].pop(st, None) or {}
            names = [lbl for lbl in (rec.get("outputs") or {}) if not lbl.startswith("project:") and not Path(lbl).is_absolute()]
            for name, c in list(self.data["calls"].items()):
                if c.get("stage") == st:
                    names += [p.relative_to(self.dir).as_posix() for p in sorted((self.dir / "calls").glob(f"{name}.*"))]
                    del self.data["calls"][name]
            for lbl in names:
                p = self.dir / lbl
                if p.is_file() and lbl not in moved:
                    dst = day / lbl
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), str(dst))
                    moved.add(lbl)
        self.save()
        return gone

    # ------------------------------------------------------------ driver events (SYRA.R213)
    def event_begin(self, name):
        self.data["events"].append({"name": name, "run_id": self.run_id, "paths": [], "commit": None, "tokens": 0,
                                    "ended": False})
        self.save()
        return len(self.data["events"]) - 1

    def event_end(self, k, paths, commit, tokens):
        e = self.data["events"][k]
        e.update({"paths": sorted(paths), "commit": commit, "tokens": tokens, "ended": True})
        self.save()

    # ------------------------------------------------------------ reports (SYRA.R30, SYRA.R168)
    def resume_command(self):
        argv, skip = [], False
        for a in self.argv:
            if skip:
                skip = False
                continue
            if a == "--from":
                skip = True
                continue
            if a.startswith("--from="):
                continue
            argv.append(a)
        return f"uv run --project {TOOL} syr " + " ".join(argv)

    def write_stop(self, why, evidence, tokens):
        """SYRA.R30: `stop.md`: why the run stopped, the evidence, the tokens against the bounds, the command that
        resumes."""
        L = ["# Stop report", "", f"Run folder: {self.dir}", f"Run id: {self.run_id}", "", f"Why: {why}", "", "Evidence:", ""]
        L += [f"- {e}" for e in evidence or ["(none)"]]
        L += ["", "Tokens against the bounds:", ""] + [f"- {k}: {_jsonable(v)}" for k, v in tokens.items()]
        L += ["", "Resume:", "", f"    {self.resume_command()}", ""]
        return write(self.dir / "stop.md", "\n".join(L))


class Summary:
    """`summary.md` of a run folder: its run folder (SYRA.R168), outcome, sections that the command adds, and the
    runs of the call-records folder whose events have no commit (SYRA.R168)."""

    def __init__(self, run):
        self.run = run
        self.sections = {}

    def add(self, section, line):
        self.sections.setdefault(section, []).append(str(line))

    def write(self, outcome):
        r = self.run
        L = [f"# Summary: {r.data['folder']}", "", f"Run folder: {r.dir}", f"Run id: {r.run_id}",
             f"Command: syr {' '.join(r.argv)}", f"Mode: {r.data['mode']}", f"Seed: {r.seed}", f"Outcome: {outcome}", ""]
        for title, lines in self.sections.items():
            L += [f"## {title}", ""] + [f"- {x}" for x in lines] + [""]
        pending = runs_without_commit(r.calls_dir)
        L += ["## Runs without commit", ""]
        L += [f"- {p}" for p in pending] if pending else ["- none"]
        L.append("")
        return write(r.dir / "summary.md", "\n".join(L))


def runs_without_commit(calls_dir):
    """SYRA.R168: the run folders of project runs whose driver events have no commit (a stopped event, or one that
    committed nothing), as `<folder>: <event>` lines."""
    out = []
    for p in sorted(Path(calls_dir).rglob("run.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("mode") != "project":
            continue
        for e in d.get("events") or []:
            if not e.get("commit"):
                state = "stopped before its commit" if not e.get("ended") else "no commit"
                out.append(f"{d.get('folder', p.parent)}: event {e.get('name')} of run {e.get('run_id')} ({state})")
    return out
