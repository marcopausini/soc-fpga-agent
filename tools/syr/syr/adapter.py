"""Call adapter (specification §2.5): issues and logs each call of a run folder.

SYRA.R10: backend `cli` runs `claude -p --tools "" --setting-sources "" --strict-mcp-config --disable-slash-commands
--no-session-persistence --output-format stream-json --verbose --model <model> --effort <effort> --system-prompt
<system>`, with no `--fallback-model`, the model and effort of the call's kind (`model`, `effort` of §2.3; SYRA-38),
and takes as the reply the text of every assistant message of the stream, in order.
SYRA.R11: the message is the task prompt followed by each input file as `<input name="<file>">…</input>`.
SYRA.R12: one line per call in the run folder's `calls/usage.jsonl`.
SYRA.R13: a call is refused (exit 3) when the summed tokens logged for the run are at or over the run bound.
SYRA.R14: the run stops before the next call (exit 3) when a call ends over its call bound or the run over its run
bound.
SYRA.R15: a failed call (exit status not 0, `is_error`, a timeout, not exactly one closed `yaml` block, YAML that
does not parse, a reply that fails its reply schema), its reply not cut, is issued once more; a second failure stops
the run (exit 4).
SYRA.R190: a cut reply (an opening `yaml` fence without its closing fence, or the stop reason of the output limit on
the last assistant message or on the result) stops the run (exit 4), not issued again, the reply kept (SYRA-08).
SYRA.R17: backends `cli`, `replay` (a map from call name to a recorded reply file, read in place) and `fake`
(scripted replies); `replay` and `fake` start no process and are logged as such.
SYRA.R105: `corrective()` issues the one corrective call of a call, carrying the failing items by key, each check's
message, the text of the rule and the inputs of the call; `merge_by_key()` merges its items by key.
SYRA.R29: a call whose request is unchanged and whose reply is recorded is not issued again (`run.json` `calls`).
SYRA.R31: `dry()` writes a request to `dry-run/` and its sizes to `dry-run/sizes.json`, issuing nothing.

The run bound is summed over the usage logs that `logs` gives: by default the run folder's own; a command whose run
spans several run folders (`syr split --all`, `syr reconcile --all`) passes the logs of every run folder it opens.

Backend map or script (`--backend replay:<file>`, `--backend fake:<file>`): one YAML file, `calls:` call name ->
entry; an entry may name its own `backend`. Replay entry: `reply` (a file holding the reply text, or its YAML block;
relative to the map file), `usage` (the four counts) or `usage_log` and `usage_name` (an entry of a recorded
`usage.jsonl`), optionally `cost`. Fake entry: `replies`, in order, each with `text` or `yaml` (in-process tests also
`fn`, a function of the call giving the YAML), and optionally `usage`, `exit`, `is_error`, `timeout`, `stop_reason`,
`cost`.

Provenance: `adapter.py` at tag `wi-019-final`; per call kind model, effort and bound; the stop reason of the last
assistant message; the corrective call and the dry run.
"""
import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from syr.common import BoundStop, CallStop, Refused, dump_json, dump_yaml, load_yaml, sha256_file, sha256_text, write
from syr.forms import schema, schema_errors

COUNTS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
FLAGS = ["--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
         "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
TIMEOUT = 3600  # seconds; SYRA.R15 names a timeout, no configuration field holds its value
CUT_REASONS = ("max_tokens",)  # the stop reason of the output limit
KINDS = ("split", "reconcile", "propose", "corrective", "areas", "areas-corrective")


@dataclass
class Call:
    name: str               # unique in its run folder; also the key of the replay map
    kind: str               # call kind of §2.3: model, effort and call bound
    stage: str              # the stage of the run that issues it (SYRA.R29)
    system: Path            # system prompt file
    task: Path              # task prompt file
    inputs: list            # input files, in order (SYRA.R11)
    reply_schema: object = None  # name of `syr/schemas/<name>.schema.json`, a schema, or None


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
    stream: str = None
    note: str = ""


def summed(usage):
    return sum(int((usage or {}).get(k) or 0) for k in COUNTS)


def logged_sum(paths):
    """The summed tokens of every entry of the usage logs given."""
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


def parse_reply(text, reply_schema=None):
    """-> (reply or None, outcome): outcome `ok`, `cut: …` or `failed: …` (SYRA.R15, SYRA.R190)."""
    bl, cut = blocks(text)
    if cut:
        return None, "cut: an opening yaml fence without its closing fence"
    if len(bl) != 1:
        return None, f"failed: {len(bl)} closed yaml blocks, expected exactly one"
    try:
        reply = load_yaml(bl[0], text=True)
    except Exception as e:  # noqa: BLE001
        return None, f"failed: YAML does not parse: {str(e)[:200]}"
    if reply_schema is not None:
        errs = schema_errors(reply, reply_schema)
        if errs:
            w, m = errs[0]
            name = reply_schema if isinstance(reply_schema, str) else reply_schema.get("title", "reply schema")
            return None, f"failed: reply schema {name}: {w}: {m[:200]}"
    return reply, "ok"


def read_stream(out):
    """The result object, the reply text and the stop reason of `claude -p --output-format stream-json` output.

    The reply text is the text of every assistant message, in order (SYRA.R10): a reply over the output limit of one
    turn is continued in a further turn, and the result object holds only the last turn's text. The stop reason is
    that of the output limit where the last assistant message or the result carries it (SYRA.R190), else the
    result's. Returns (None, None, None) when the output is no stream with a result object."""
    out = (out or "").strip()
    if not out:
        return None, None, None
    result, texts, last_stop = None, [], None
    seen = False
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            return None, None, None
        if not isinstance(e, dict):
            continue
        if e.get("type") == "assistant":
            seen = True
            m = e.get("message") or {}
            last_stop = m.get("stop_reason")
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "text":
                    texts.append(c.get("text") or "")
        elif e.get("type") == "result":
            result = e
    if result is None:
        return None, None, None
    stop = last_stop if last_stop in CUT_REASONS else result.get("stop_reason")
    return result, ("".join(texts) if seen else (result.get("result") or "")), stop


class Backends:
    """The backends of one command: `default` (`cli`, `replay` or `fake`) and the map or script of calls."""

    def __init__(self, default="cli", calls_map=None, base=None):
        self.default = default
        self.map = calls_map or {}
        self.base = Path(base) if base else Path.cwd()
        self.fake_used = {}
        self._cli_version = None

    @classmethod
    def from_option(cls, option):
        """`--backend cli`, `--backend replay:<file>`, `--backend fake:<file>`."""
        option = option or "cli"
        kind, _, path = option.partition(":")
        if kind not in ("cli", "replay", "fake"):
            raise Refused(f"--backend {option}: the backends are cli, replay:<file>, fake:<file> (SYRA.R17)")
        if kind == "cli":
            return cls("cli")
        if not path:
            raise Refused(f"--backend {kind} needs its file: --backend {kind}:<file>")
        p = Path(path).resolve()
        if not p.is_file():
            raise Refused(f"--backend {option}: file {p} not found")
        d = load_yaml(p) or {}
        return cls(kind, d.get("calls", d), p.parent)

    def backend_of(self, name):
        return (self.map.get(name) or {}).get("backend") or self.default

    def cli_version(self):
        if self._cli_version is None:
            try:
                r = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60)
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
            r = subprocess.run(argv, input=msg, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            return Result(timeout=True, cli_version=ver, stream=out or None,
                          duration_ms=int((time.monotonic() - t0) * 1000), note="timeout")
        res = Result(exit=r.returncode, cli_version=ver, duration_ms=int((time.monotonic() - t0) * 1000),
                     stream=r.stdout or None)
        d, text, stop = read_stream(r.stdout)
        if d is None:
            d = {}
            if not r.returncode:
                res.is_error, res.note = True, "output is no stream-json stream with a result"
        res.text = text or ""
        res.usage = {k: int((d.get("usage") or {}).get(k) or 0) for k in COUNTS}
        res.cost = d.get("total_cost_usd")
        res.is_error = res.is_error or bool(d.get("is_error"))
        res.stop_reason = stop
        res.duration_ms = d.get("duration_ms") or res.duration_ms
        return res

    def _replay(self, call):
        e = self.map.get(call.name)
        if not e or not e.get("reply"):
            return Result(exit=1, note=f"no recorded reply for call {call.name}")
        p = Path(e["reply"])
        p = p if p.is_absolute() else self.base / p
        if not p.is_file():
            return Result(exit=1, note=f"recorded reply {p} not found")
        text = p.read_text(encoding="utf-8")
        if p.suffix in (".yaml", ".yml") and not blocks(text)[0]:
            text = "```yaml\n" + text.rstrip() + "\n```\n"
        usage = e.get("usage")
        if usage is None and e.get("usage_log"):
            log = Path(e["usage_log"])
            log = log if log.is_absolute() else self.base / log
            for line in log.read_text(encoding="utf-8").splitlines():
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
        if callable(r.get("fn")):
            r = {**r, "yaml": r["fn"](call)}
        text = r.get("text")
        if text is None and "yaml" in r:
            text = "```yaml\n" + dump_yaml(r["yaml"]) + "```\n"
        return Result(text=text or "", usage={c: int((r.get("usage") or {}).get(c) or 0) for c in COUNTS},
                      cost=r.get("cost"), exit=int(r.get("exit", 0)), is_error=bool(r.get("is_error")),
                      timeout=bool(r.get("timeout")), stop_reason=r.get("stop_reason"))


class Adapter:
    """Issues the calls of one run folder (`run`, a `runstate.Run`). `command` names the run bound (`bounds.run`):
    `split`, `reconcile`, `propose` or `areas`; `issuer` is the command line, logged with the run id (SYRA.R12);
    `logs` gives the usage logs the run bound sums (default: this run folder's)."""

    def __init__(self, run, cfg, backends, command, issuer, logs=None):
        self.run, self.cfg, self.b = run, cfg, backends
        self.dir = Path(run.dir) / "calls"
        self.log = self.dir / "usage.jsonl"
        self.command, self.issuer = command, issuer
        self.logs = logs or (lambda: [self.log])
        self.entries = []   # usage entries logged by this adapter, in order (the trailer of SYRA.R165)
        self.issued = []    # names of the calls issued, in order

    @property
    def run_bound(self):
        return self.cfg.run_bound(self.command)

    def total(self):
        return logged_sum(self.logs())

    def tokens(self):
        """The tokens against the bounds, for a stop report (SYRA.R30)."""
        t = {"run sum": self.total(), "run bound": self.run_bound}
        t.update({f"call bound {k}": v for k, v in (self.cfg["bounds"].get("call") or {}).items()})
        return t

    def request_key(self, call, msg):
        return sha256_text("\n".join([sha256_file(call.system), self.cfg.model(call.kind), self.cfg.effort(call.kind), msg]))

    def issue(self, call):
        """Issue a call and return its reply (a parsed YAML block that passed its reply schema), or raise
        `BoundStop` (exit 3) or `CallStop` (exit 4)."""
        msg = message(call.task, call.inputs)
        key = self.request_key(call, msg)
        st = self.run.data["calls"].get(call.name)
        recorded = self.dir / f"{call.name}.yaml"
        if st and st.get("request") == key:
            if st.get("outcome") == "ok" and recorded.is_file():  # SYRA.R29
                return load_yaml(recorded)
            if st.get("outcome") == "cut":  # SYRA.R190 with SYRA.R29: the same request is cut again
                raise CallStop(f"call {call.name}: its reply was cut and its request is unchanged; not issued again "
                               f"(SYRA.R190, SYRA.R29); reply kept in calls/{call.name}.reply*.md", [st.get("detail", "cut")])
        write(self.dir / f"{call.name}.request.md", msg)
        model, effort = self.cfg.model(call.kind), self.cfg.effort(call.kind)
        for attempt in (1, 2):
            total = self.total()
            if total >= self.run_bound:  # SYRA.R13
                raise BoundStop(f"call {call.name} refused: {total} summed tokens logged for the run, at or over the "
                                f"run bound {self.run_bound} (SYRA.R13)",
                                [f"logged sum {total}", f"run bound {self.run_bound} (bounds.run.{self.command})"])
            res = self.b.run(call, msg, model, effort)
            suffix = "" if attempt == 1 else ".2"
            write(self.dir / f"{call.name}.reply{suffix}.md", res.text or "")
            if res.stream is not None:
                write(self.dir / f"{call.name}.stream{suffix}.jsonl", res.stream)
            reply, outcome = None, None
            if res.timeout:
                outcome = "failed: timeout"
            elif res.exit:
                outcome = f"failed: exit status {res.exit}" + (f" ({res.note})" if res.note else "")
            elif res.is_error:
                outcome = "failed: is_error" + (f" ({res.note})" if res.note else "")
            elif res.stop_reason in CUT_REASONS:
                outcome = f"cut: stop reason {res.stop_reason}"
            else:
                reply, outcome = parse_reply(res.text, call.reply_schema)
            self._log(call, res, outcome, attempt, model, effort)
            self.issued.append(call.name)
            rec = {"stage": call.stage, "request": key, "outcome": outcome.split(":")[0], "detail": outcome}
            self.run.data["calls"][call.name] = rec
            if outcome == "ok":
                bl, _ = blocks(res.text)
                write(recorded, bl[0])
            self.run.save()
            if outcome.startswith("cut"):  # SYRA.R190, SYRA-08
                raise CallStop(f"call {call.name}: reply cut, not issued again (SYRA.R190); reply kept in "
                               f"calls/{call.name}.reply{suffix}.md", [outcome])
            self._bounds(call, res)  # SYRA.R14: before the next call
            if outcome == "ok":
                return reply
            if attempt == 2:  # SYRA.R15
                raise CallStop(f"call {call.name} failed twice (SYRA.R15): {outcome}", [outcome])

    def _bounds(self, call, res):
        s = summed(res.usage)
        cb = self.cfg.call_bound(call.kind)
        total = self.total()
        if cb is not None and s > cb:
            raise BoundStop(f"call {call.name}: {s} summed tokens, over its call bound {cb} (bounds.call.{call.kind}) (SYRA.R14)",
                            [f"call sum {s}", f"call bound {cb}", f"run sum {total}", f"run bound {self.run_bound}"])
        if total > self.run_bound:
            raise BoundStop(f"after call {call.name}: run sum {total}, over the run bound {self.run_bound} "
                            f"(bounds.run.{self.command}) (SYRA.R14)",
                            [f"call sum {s}", f"run sum {total}", f"run bound {self.run_bound}"])

    def _log(self, call, res, outcome, attempt, model, effort):
        backend = self.b.backend_of(call.name)
        entry = {
            "name": call.name, "stage": call.stage, "kind": call.kind, "backend": backend, "attempt": attempt,
            "model": model, "effort": effort,
            "cli_version": res.cli_version if backend == "cli" else None,
            "sha256": {"system": sha256_file(call.system), "task": sha256_file(call.task),
                       "inputs": {Path(f).name: sha256_file(f) for f in call.inputs}},
            "usage": {k: int(res.usage.get(k) or 0) for k in COUNTS}, "summed": summed(res.usage),
            "cost_usd": res.cost, "duration_ms": res.duration_ms, "outcome": outcome,
            "issuer": self.issuer, "run_id": self.run.run_id,
        }
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.entries.append(entry)

    # ------------------------------------------------------------ SYRA.R105, SYRA.R153
    def corrective(self, call, failures, rules, task, kind=None):
        """Issue the one corrective call of `call` (SYRA.R105): its inputs are a file of the failures (each failing
        item by key with every check's message: `failures` is [{key, item, checks: [{check, message}]}]) and the
        rule texts, then the inputs of the call; its task prompt is `task`; its kind `corrective` (or
        `areas-corrective` for iteration 0, SYRA.R153). Returns its reply."""
        name = f"{call.name}-corrective"
        f = self.run.dir / "inputs" / f"{name}.failures.yaml"
        write(f, dump_yaml({"failures": failures, "rules": list(rules)}))
        c = Call(name=name, kind=kind or ("areas-corrective" if call.kind == "areas" else "corrective"),
                 stage=call.stage, system=call.system, task=Path(task), inputs=[f, *call.inputs],
                 reply_schema=call.reply_schema)
        return self.issue(c)

    # ------------------------------------------------------------ SYRA.R31, SYRA.R195
    def dry(self, call, estimate=None):
        """Write the request of a call to `dry-run/` and its sizes to `dry-run/sizes.json`; issue nothing (SYRA.R31).
        Sizes in characters (the token count of a request is not known without a call); `estimate` is a mapping the
        caller adds for a size it estimates, with its basis (SYRA.R195). The output estimate is `dry_run.output` of
        the call's kind, marked as an estimate."""
        msg = message(call.task, call.inputs)
        d = self.run.dir / "dry-run"
        write(d / f"{call.name}.request.md", msg)
        sizes_p = d / "sizes.json"
        sizes = json.loads(sizes_p.read_text(encoding="utf-8")) if sizes_p.is_file() else {}
        rec = {"kind": call.kind, "request_chars": len(msg),
               "system_chars": len(Path(call.system).read_text(encoding="utf-8")),
               "inputs_chars": {Path(f).name: len(Path(f).read_text(encoding="utf-8")) for f in call.inputs},
               "output_tokens": {"value": self.cfg["dry_run"]["output"][call.kind],
                                 "estimate": f"dry_run.output.{call.kind} of the configuration (SYRA.R195)"}}
        if estimate:
            rec["estimate"] = estimate
        sizes[call.name] = rec
        write(sizes_p, dump_json(sizes))
        return rec


def merge_by_key(items, corrected, key="key"):
    """SYRA.R105: the items of a reply with each item of the corrective reply put in place of the item of the same
    key. Returns (merged items, keys replaced, items of the corrective reply whose key the reply did not hold)."""
    by_key = {str(c.get(key)): c for c in corrected or [] if isinstance(c, dict)}
    out, replaced = [], []
    for it in items or []:
        k = str(it.get(key)) if isinstance(it, dict) else None
        if k in by_key:
            out.append(by_key[k])
            replaced.append(k)
        else:
            out.append(it)
    extra = [c for k, c in by_key.items() if k not in replaced]
    return out, replaced, extra


def reply_schema(name):
    """A reply schema of the package, by name (`syr/schemas/<name>.schema.json`)."""
    return schema(name)
