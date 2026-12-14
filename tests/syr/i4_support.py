"""Helpers of the tests of part I4 (iteration 0, specification §3.6): the made-up project as a new project (no
functional-area file at the configured `areas` path, SYRA.R102), the recorded made-up replies of `fixtures/i4/`, fake
backends and the reads of a run. No project content (SYRA.R57); no model call (backend `fake`)."""
from pathlib import Path

import yaml

from syr.adapter import Backends

FIX = Path(__file__).resolve().parent / "fixtures" / "i4"
USAGE = {"input_tokens": 600, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 300, "output_tokens": 100}
NEW_AREAS = "syr/areas/new-areas.yaml"
FAG = "functional-area-gate"


def new_project(project, commit=True):
    """The fixture project as a new project: `areas` names a path where no file exists."""
    project.edit_config(lambda c: c.update(areas=NEW_AREAS))
    if commit:
        project.commit_all("a new project: no functional-area file")
    return project


def reply(name):
    return yaml.safe_load((FIX / name).read_text(encoding="utf-8"))


def entry(r, usage=None):
    if isinstance(r, dict) and ({"text", "exit", "stop_reason"} & set(r)):
        return {"usage": usage or USAGE, **r}
    return {"yaml": r, "usage": usage or USAGE}


def fake(areas=(), corrective=()):
    """Backends `fake`: the replies of the call `areas` and of its corrective call, in order."""
    calls = {}
    if areas:
        calls["areas"] = {"replies": [entry(r) for r in areas]}
    if corrective:
        calls["areas-corrective"] = {"replies": [entry(r) for r in corrective]}
    return Backends("fake", calls)


def run_dir(project, k=1):
    return project.calls / "areas" / str(k)


def compare(out_or_root, k=1):
    return Path(out_or_root) / "syr" / "areas" / "compare" / str(k)


def load(p):
    return yaml.safe_load(Path(p).read_text(encoding="utf-8"))


def usage_entries(project, k=1):
    p = run_dir(project, k) / "calls" / "usage.jsonl"
    import json
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.is_file() else []


def areas(project, out, k=1, replies=(), corrective=(), *extra):
    return project.syr("areas", "--build", k, *extra, out=out, backends=fake(replies, corrective))


def answer(project, out, k, text):
    """Write the answers file of the functional-area gate under `out` and apply it."""
    p = Path(out) / "syr" / "answers" / f"{FAG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return project.syr("answers", FAG, "--build", k, out=out)


def snapshot(root):
    root = Path(root)
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root).parts}
