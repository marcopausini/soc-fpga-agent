"""The record of a run in its run folder: `run.json` (SYRA.R29), the stop report and the summary (SYRA.R30)."""
import datetime
import json
import secrets
import shutil
from pathlib import Path

from syr.common import dump_json, sha256_file, write


def new_run_id():
    return datetime.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(2)


class Run:
    def __init__(self, folder, command, cfg):
        self.dir = Path(folder)
        self.path = self.dir / "run.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
        self.run_id = new_run_id()
        d = self.data
        d.setdefault("command", command)
        if "seed" not in d:
            d["seed"] = cfg.get("seed") if cfg.get("seed") is not None else secrets.randbelow(2 ** 31)
        d.setdefault("starts", []).append(self.run_id)
        for k in ("stages", "calls", "issues"):
            d.setdefault(k, {})
        d.setdefault("pending", [])

    @property
    def seed(self):
        return self.data["seed"]

    def save(self):
        write(self.path, dump_json(self.data))

    def rel(self, p):
        try:
            return str(Path(p).relative_to(self.dir))
        except ValueError:
            return str(p)

    def sig(self, paths):
        out = {}
        for p in paths:
            p = Path(p)
            out[self.rel(p)] = sha256_file(p) if p.is_file() else None
        return out

    def done(self, stage, inputs):
        rec = self.data["stages"].get(stage)
        if not rec or rec.get("inputs") != self.sig(inputs):
            return False
        for rel, sha in (rec.get("outputs") or {}).items():
            p = self.dir / rel if not Path(rel).is_absolute() else Path(rel)
            if not p.is_file() or sha256_file(p) != sha:
                return False
        return True

    def finish(self, stage, inputs, outputs, outcome="done"):
        self.data["stages"][stage] = {"inputs": self.sig(inputs), "outputs": self.sig(outputs), "outcome": outcome}
        self.save()

    def discard(self, stages, files_of):
        """`--from <stage>`: the stages from it on are discarded, their files moved to `<date>/`."""
        day = self.dir / datetime.date.today().isoformat()
        for st in stages:
            rec = self.data["stages"].pop(st, None)
            names = set((rec or {}).get("outputs") or {}) | set(files_of(st))
            for rel in sorted(names):
                p = Path(rel) if Path(rel).is_absolute() else self.dir / rel
                if p.is_file():
                    dst = day / (p.name if Path(rel).is_absolute() else rel)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), str(dst))
        self.save()


def stop_report(folder, why, evidence, tokens, resume):
    L = ["# Stop report", "", f"Why: {why}", "", "Evidence:", ""] + [f"- {e}" for e in evidence or ["(none)"]]
    L += ["", "Tokens against the bounds:", ""] + [f"- {k}: {v}" for k, v in tokens.items()]
    L += ["", "Resume:", "", f"    {resume}", ""]
    return write(Path(folder) / "stop.md", "\n".join(L))
