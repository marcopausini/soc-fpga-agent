"""Call adapter (specification §2.5): issues and logs each call.

Backends (SYRA.R17): `cli` issues `claude -p` (SYRA.R10) through the process runner it is given, the only route
to a process, and reads its `stream-json` output: the reply is the text of every assistant message, in order; `replay` reads a recorded reply in place from a map of call name to reply file; `fake` gives the
scripted replies of a test. `replay` and `fake` start no process and are logged as such. The map or script is one
YAML file, `calls:` name -> entry; an entry may name its own `backend`, so that one run mixes replayed and fake
calls. Replay entry: `reply` (a file holding the reply text, or its YAML block), `usage` (the four counts) or
`usage_log` and `usage_name` (an entry of a recorded `usage.jsonl`). Fake entry: `replies`, in order, each with
`text` or `yaml` (in-process tests also `fn`, a function of the call), and optionally `usage`, `exit`, `is_error`, `timeout`, `stop_reason`, `cost`.

Every reply takes one path: cut (SYRA.R16), exactly one closed `yaml` block, YAML that parses, the reply schema
(SYRA.R15). Bounds: SYRA.R13 before a call, SYRA.R14 after it.
"""
import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema

from syr.common import BoundStop, CallStop, load_yaml, sha256_file, sha256_text, write
from syr.config import schema

COUNTS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
FLAGS = ["--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
         "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
TIMEOUT = 3600


@dataclass
class Call:
    name: str             # call name, also the key of the replay map: triage, items-fix, border-1, ...
    stage: str
    bound: str            # key of `bounds.call`
    system: Path
    task: Path
    inputs: list          # input files, in order
    reply_schema: str     # reply-<form>


@dataclass
class Result:
    text: str = ""
    usage: dict = field(default_factory=dict)
    cost: float = None
    exit: int = 0
    is_error: bool = False
    timeout: bool = False
    stop_reason: str = None
    duration_ms: int = 0
    cli_version: str = None
    raw: str = None
    stream: str = None
    note: str = ""


def summed(usage):
    return sum(int((usage or {}).get(k) or 0) for k in COUNTS)


def logged_sum(paths):
    total = 0
    for p in paths:
        p = Path(p)
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    total += int(json.loads(line).get("summed") or 0)
    return total


def message(task_path, inputs):
    """SYRA.R11: the task prompt followed by each input file as <input name="<file>">…</input>."""
    parts = [Path(task_path).read_text(encoding="utf-8").rstrip()]
    for f in inputs:
        f = Path(f)
        parts.append(f'<input name="{f.name}">\n{f.read_text(encoding="utf-8").rstrip()}\n</input>')
    return "\n\n".join(parts) + "\n"


FENCE_OPEN = re.compile(r"^\s*```ya?ml\s*$")
FENCE_CLOSE = re.compile(r"^\s*```\s*$")


def blocks(text):
    """-> (closed blocks, cut): the fenced yaml blocks; cut when an opening fence has no closing fence."""
    out, cur = [], None
    for line in (text or "").splitlines():
        if cur is None:
            if FENCE_OPEN.match(line):
                cur = []
        elif FENCE_CLOSE.match(line):
            out.append("\n".join(cur) + "\n")
            cur = None
        else:
            cur.append(line)
    return out, cur is not None


def normalize(reply, form):
    """Keys and passage numbers as strings, so that the reply schema and the checks see one form."""
    if not isinstance(reply, dict):
        return reply
    if form == "reply-triage" and isinstance(reply.get("triage"), dict):
        reply["triage"] = {str(k): v for k, v in reply["triage"].items()}
    for it in reply.get("items") or []:
        if isinstance(it, dict):
            for k in ("key", "id"):
                if k in it and it[k] is not None and not isinstance(it[k], str):
                    it[k] = str(it[k])
            for a in it.get("source") or []:
                if isinstance(a, dict) and "passage" in a:
                    a["passage"] = str(a["passage"])
    for x in reply.get("no_item") or []:
        if isinstance(x, dict) and "passage" in x:
            x["passage"] = str(x["passage"])
    return reply


def parse_reply(text, form):
    """-> (reply or None, outcome): outcome `ok`, `cut`, or `failed: <why>`."""
    bl, cut = blocks(text)
    if cut:
        return None, "cut: an opening yaml fence without its closing fence"
    if len(bl) != 1:
        return None, f"failed: {len(bl)} closed yaml blocks, expected exactly one"
    try:
        reply = load_yaml(bl[0], text=True)
    except Exception as e:  # noqa: BLE001
        return None, f"failed: YAML does not parse: {str(e)[:200]}"
    reply = normalize(reply, form)
    errs = sorted(jsonschema.Draft202012Validator(schema(form)).iter_errors(reply), key=lambda e: list(map(str, e.absolute_path)))
    if errs:
        e = errs[0]
        return None, f"failed: reply schema {form}: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message[:200]}"
    return reply, "ok"


def read_cli_output(out):
    """The result object and the reply text of `claude -p` output: one JSON object, or a `stream-json` stream.

    In a stream, the reply text is the text of every assistant message in order: a reply over the CLI's output limit
    of one turn is continued in a further turn, and the result object holds only the last turn's text.
    Returns (None, None) when no result object is found."""
    out = out.strip()
    if not out:
        return None, None
    try:
        d = json.loads(out)
        return (d, None) if isinstance(d, dict) else (None, None)
    except json.JSONDecodeError:
        pass
    result, texts, seen = None, [], False
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            return None, None
        if e.get("type") == "assistant":
            seen = True
            for c in (e.get("message") or {}).get("content") or []:
                if c.get("type") == "text":
                    texts.append(c.get("text") or "")
        elif e.get("type") == "result":
            result = e
    if result is None:
        return None, None
    return result, ("".join(texts) if seen else None)


class Backends:
    def __init__(self, default, calls_map=None, runner=None):
        self.default = default
        self.map = calls_map or {}
        self.runner = runner or subprocess.run
        self.fake_used = {}
        self._cli_version = None

    def backend_of(self, name):
        return (self.map.get(name) or {}).get("backend") or self.default

    def cli_version(self):
        if self._cli_version is None:
            try:
                r = self.runner(["claude", "--version"], capture_output=True, text=True, timeout=60)
                self._cli_version = (r.stdout or "").strip() or "unknown"
            except Exception:  # noqa: BLE001
                self._cli_version = "unknown"
        return self._cli_version

    def run(self, call, msg, model, effort):
        b = self.backend_of(call.name)
        if b == "cli":
            return self._cli(call, msg, model, effort)
        if b == "replay":
            return self._replay(call)
        if b == "fake":
            return self._fake(call)
        return Result(exit=1, note=f"unknown backend {b}")

    def _cli(self, call, msg, model, effort):
        argv = ["claude", "-p", *FLAGS, "--model", model, "--effort", effort,
                "--system-prompt", Path(call.system).read_text(encoding="utf-8")]
        ver = self.cli_version()
        t0 = time.monotonic()
        try:
            r = self.runner(argv, input=msg, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return Result(timeout=True, cli_version=ver, duration_ms=int((time.monotonic() - t0) * 1000), note="timeout")
        res = Result(exit=r.returncode, cli_version=ver, duration_ms=int((time.monotonic() - t0) * 1000))
        d, text = read_cli_output(r.stdout or "")
        if d is None:
            d, res.raw = {}, r.stdout
            if not r.returncode:
                res.is_error, res.note = True, "output is not JSON"
        else:
            res.raw = json.dumps(d, ensure_ascii=False, indent=1)
        if text is not None:
            res.stream = r.stdout
        res.text = text if text is not None else (d.get("result") or "")
        res.usage = {k: int((d.get("usage") or {}).get(k) or 0) for k in COUNTS}
        res.cost = d.get("total_cost_usd")
        res.is_error = res.is_error or bool(d.get("is_error"))
        res.stop_reason = d.get("stop_reason")
        res.duration_ms = d.get("duration_ms") or res.duration_ms
        return res

    def _replay(self, call):
        e = self.map.get(call.name)
        if not e or not e.get("reply"):
            return Result(exit=1, note=f"no recorded reply for call {call.name}")
        p = Path(e["reply"])
        if not p.is_file():
            return Result(exit=1, note=f"recorded reply {p} not found")
        text = p.read_text(encoding="utf-8")
        if p.suffix in (".yaml", ".yml") and not blocks(text)[0]:
            text = "```yaml\n" + text.rstrip() + "\n```\n"
        usage = e.get("usage")
        if usage is None and e.get("usage_log"):
            for line in Path(e["usage_log"]).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    d = json.loads(line)
                    if d.get("name") == e.get("usage_name", call.name):
                        usage = d.get("usage")
        return Result(text=text, usage={k: int((usage or {}).get(k) or 0) for k in COUNTS}, cost=e.get("cost"))

    def _fake(self, call):
        e = self.map.get(call.name) or {}
        replies = e.get("replies") or []
        k = self.fake_used.get(call.name, 0)
        self.fake_used[call.name] = k + 1
        if k >= len(replies):
            return Result(exit=1, note=f"no scripted reply {k + 1} for call {call.name}")
        r = replies[k]
        if callable(r.get("fn")):  # in-process tests: a reply made from the call's inputs
            r = {**r, "yaml": r["fn"](call)}
        text = r.get("text")
        if text is None and "yaml" in r:
            from syr.common import dump_yaml
            text = "```yaml\n" + dump_yaml(r["yaml"]) + "```\n"
        return Result(text=text or "", usage={c: int((r.get("usage") or {}).get(c) or 0) for c in COUNTS},
                      cost=r.get("cost"), exit=int(r.get("exit", 0)), is_error=bool(r.get("is_error")),
                      timeout=bool(r.get("timeout")), stop_reason=r.get("stop_reason"))


class Adapter:
    """Issues the calls of one run; `state` is the `calls` record of the run's `run.json` (SYRA.R29)."""

    def __init__(self, run_dir, cfg, issuer, run_id, backends, run_bound, sum_logs=None, state=None, save=None):
        self.dir = Path(run_dir) / "calls"
        self.log = self.dir / "usage.jsonl"
        self.cfg, self.issuer, self.run_id, self.b = cfg, issuer, run_id, backends
        self.run_bound = run_bound
        self.sum_logs = sum_logs or (lambda: [self.log])
        self.state = state if state is not None else {}
        self.save = save or (lambda: None)
        self.issued = []  # names of the calls issued by this adapter, in order (tests, summary)

    def total(self):
        return logged_sum(self.sum_logs())

    def request_of(self, call):
        return message(call.task, call.inputs)

    def cached(self, call):
        msg = self.request_of(call)
        key = sha256_text(sha256_file(call.system) + msg)
        st = self.state.get(call.name)
        y = self.dir / f"{call.name}.yaml"
        if st and st.get("request") == key and st.get("outcome") == "ok" and y.is_file():
            return load_yaml(y), key
        return None, key

    def issue(self, call):
        reply, key = self.cached(call)
        if reply is not None:
            return normalize(reply, call.reply_schema)
        msg = self.request_of(call)
        write(self.dir / f"{call.name}.request.md", msg)
        for attempt in (1, 2):
            total = self.total()
            if total >= self.run_bound:  # SYRA.R13
                raise BoundStop(f"call {call.name} refused: {total} summed tokens logged, run bound {self.run_bound} (SYRA.R13)",
                                [f"logged sum {total}", f"run bound {self.run_bound}"])
            res = self.b.run(call, msg, self.cfg["model"], self.cfg["effort"])
            suffix = "" if attempt == 1 else ".2"
            write(self.dir / f"{call.name}.reply{suffix}.md", res.text or "")
            if res.raw is not None:
                write(self.dir / f"{call.name}.cli{suffix}.json", res.raw)
            if res.stream is not None:
                write(self.dir / f"{call.name}.stream{suffix}.jsonl", res.stream)
            reply, outcome = None, None
            if res.timeout:
                outcome = "failed: timeout"
            elif res.exit:
                outcome = f"failed: exit status {res.exit}" + (f" ({res.note})" if res.note else "")
            elif res.is_error:
                outcome = "failed: is_error" + (f" ({res.note})" if res.note else "")
            elif res.stop_reason in ("max_tokens", "output_limit"):
                outcome = f"cut: stop reason {res.stop_reason}"
            else:
                reply, outcome = parse_reply(res.text, call.reply_schema)
            self._log(call, res, outcome, attempt)
            self.issued.append(call.name)
            if outcome == "ok":
                write(self.dir / f"{call.name}.yaml", _block(res.text))
                self.state[call.name] = {"request": key, "outcome": "ok"}
                self.save()
            self._after(call, res)  # SYRA.R14
            if outcome == "ok":
                return reply
            if outcome.startswith("cut"):  # SYRA.R16, decision SYRA-08
                self.state[call.name] = {"request": key, "outcome": "cut"}
                self.save()
                raise CallStop(f"call {call.name}: reply cut, not issued again (SYRA.R16); reply kept in calls/{call.name}.reply{suffix}.md",
                               [outcome])
            if attempt == 2:  # SYRA.R15
                self.state[call.name] = {"request": key, "outcome": "failed"}
                self.save()
                raise CallStop(f"call {call.name} failed twice (SYRA.R15): {outcome}", [outcome])

    def _after(self, call, res):
        s = summed(res.usage)
        cb = self.cfg.call_bound(call.bound)
        total = self.total()
        if cb is not None and s > cb:
            raise BoundStop(f"call {call.name}: {s} summed tokens over its call bound {cb} (SYRA.R14)",
                            [f"call sum {s}", f"call bound {cb}", f"run sum {total}", f"run bound {self.run_bound}"])
        if total > self.run_bound:
            raise BoundStop(f"after call {call.name}: run sum {total} over the run bound {self.run_bound} (SYRA.R14)",
                            [f"call sum {s}", f"run sum {total}", f"run bound {self.run_bound}"])

    def _log(self, call, res, outcome, attempt):
        backend = self.b.backend_of(call.name)
        entry = {
            "name": call.name, "stage": call.stage, "backend": backend, "attempt": attempt,
            "model": self.cfg["model"], "effort": self.cfg["effort"],
            "cli_version": res.cli_version if backend == "cli" else None,
            "sha256": {"system": sha256_file(call.system), "task": sha256_file(call.task),
                       "inputs": {Path(f).name: sha256_file(f) for f in call.inputs}},
            "usage": {k: int(res.usage.get(k) or 0) for k in COUNTS}, "summed": summed(res.usage),
            "cost_usd": res.cost, "duration_ms": res.duration_ms, "outcome": outcome,
            "issuer": self.issuer, "run_id": self.run_id,
        }
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _block(text):
    bl, _ = blocks(text)
    return bl[0] if bl else ""


def load_calls_map(path):
    if not path:
        return {}
    d = load_yaml(path) or {}
    return d.get("calls", d)
