"""A minimal driver for the tests of the foundation: a handler that opens run folders, runs stages and issues calls
through the adapter, standing in for the handlers that the other parts of the build add. It is registered for a
test by patching `cli.resolve`."""
from pathlib import Path

from syr import cli
from syr.adapter import Call
from syr.common import dump_yaml, write

REPLY_SCHEMA = {"title": "reply-test", "type": "object", "required": ["rows"],
                "properties": {"rows": {"type": "array", "items": {"type": "object", "required": ["key"]}}}}
USAGE = {"input_tokens": 60, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 20, "output_tokens": 20}  # 100


def prompts(folder):
    folder = Path(folder)
    write(folder / "system.md", "You are the made-up system prompt of the tests.\n")
    write(folder / "task.md", "Split the rows of the input. Reply with one fenced YAML block.\n")
    write(folder / "corrective.md", "Correct the failing items of the input.\n")
    return folder / "system.md", folder / "task.md", folder / "corrective.md"


def good(keys=("k1", "k2")):
    return {"rows": [{"key": k, "text": f"text of {k}"} for k in keys]}


def use(monkeypatch, handler):
    """Register `handler` for every command of the test."""
    monkeypatch.setattr(cli, "resolve", lambda command: handler)


class Mini:
    """`calls` per run folder: {folder: [(name, kind, input text)]}; one stage per call, its input the call's input
    file; `stages` records the stages run (not skipped) in order."""

    def __init__(self, tmp, calls, command="split", events=False):
        self.tmp = Path(tmp)
        self.system, self.task, self.corr = prompts(self.tmp / "prompts")
        self.calls, self.command, self.events = calls, command, events
        self.stages, self.replies = [], {}

    def input_file(self, run, name, text):
        p = run.dir / "inputs" / f"{name}.yaml"
        if not p.is_file() or p.read_text(encoding="utf-8") != text:
            write(p, text)
        return p

    def __call__(self, ctx):
        order_all = {f: [n for n, _, _ in cs] for f, cs in self.calls.items()}
        for folder, cs in self.calls.items():
            run = ctx.run(folder)
            if getattr(ctx.args, "from_stage", None):
                run.discard_from(ctx.args.from_stage, order_all[folder])
            ad = ctx.adapter(run, command=self.command)
            for name, kind, text in cs:
                inp = self.input_file(run, name, text)
                call = Call(name=name, kind=kind, stage=name, system=self.system, task=self.task, inputs=[inp],
                            reply_schema=REPLY_SCHEMA)
                if getattr(ctx.args, "dry_run", False):
                    ad.dry(call)
                    continue
                out = run.dir / "outputs" / f"{name}.yaml"
                if run.done(name, [inp]):
                    continue
                self.stages.append(name)
                reply = ad.issue(call)
                self.replies[name] = reply
                write(out, dump_yaml(reply))
                run.finish(name, [inp], [out])
        return 0
