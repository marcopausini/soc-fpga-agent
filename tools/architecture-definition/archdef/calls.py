"""The call issuer and the run folder (specification §3.2, ADA.R17 to ADA.R33).

  RunFolder(calls_dir, thread, command, seed)   the run folder of one run of a command that issues calls:
                        `run.json` (stages finished with the SHA-256 of their inputs and outputs, calls with their
                        request hash and outcome), `calls/` (requests, replies, streams, `usage.jsonl`), `summary.md`,
                        `stop.md`, `dry-run/`. A new start of the same command reuses the last run folder whose run is
                        not complete (resume, ADA.R31).
  Call                  one call: name, kind, level, stage, system prompt file, task text, named inputs, reply schema,
                        and its `work` (the groups or pieces it covers) with `render(work)` that builds its task and
                        inputs for a part of the work (split, ADA.R23, ADA.R24).
  Issuer                issues calls through the call adapter, at most `parallel` at a time (ADA.R26); logs one whole
                        line per call from one writer (ADA.R18 to ADA.R20); splits work over the reply bound before
                        issuing (ADA.R23), splits a call that times out or is cut in two and never issues the same
                        request again (ADA.R24); issues a failed call once more, then stops (exit 4, ADA.R25); warns
                        at the run bound and the total bound and goes on (ADA.R27); does not issue again a call whose
                        request is unchanged and whose reply is recorded (ADA.R31); `--dry-run` writes the requests and
                        their sizes and issues nothing (ADA.R33).
  Backends              the call adapter of the `syr` agent (`syr.adapter.Backends`: `--backend` parsing, the `replay`
                        backend, the stream reader and the reply parser), used, not copied (ADA-06), with the gaps of
                        its `cli` and `fake` backends against §3.2 filled here: `DISABLE_PROMPT_CACHING=1` in the
                        environment of a `cli` call (ADA.R17), the time-out of the call kind (ADA.R22; the `syr`
                        adapter has one fixed value), the usage of the stream messages received before a time-out,
                        marked partial (ADA.R19), and in `fake` the delays and the stream messages of a time-out.

Readings (named in REUSE.md):
- The log writer is the issuer: the `syr` adapter's own `Adapter.issue` and its log are not used (specification §9,
  the gap of SYRA.R12 against ADA.R18 and ADA.R20); `Backends.run` is the call adapter.
- The reply bound of a call kind is per kind of item; a call states which kind of item its work counts
  (`Call.bound_item`), and the work is split into parts of at most that bound, in order.
- A reply of a split call is the merge of the replies of its parts: lists joined in order, mappings merged key by key
  at every depth, other values taken from the first part; a key that two parts define is renamed in the later part
  (`merge_replies`, CA-9).

Provenance: `trial/run_call.py` (one call through `claude -p`, its log line), replaced as the table of specification
§4 states; the `syr` adapter used for what it meets.
"""
import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from syr.adapter import Backends as SyrBackends, COUNTS, CUT_REASONS, FLAGS, Result, blocks, parse_reply, summed

from archdef.common import CALL, Stop, dump_json, dump_yaml, load_yaml, sha256_text, write_atomic

ENV = {"DISABLE_PROMPT_CACHING": "1"}


class CallStop(Stop):
    """Exit 4: a stage stopped on a call that failed twice or could not be split further (ADA.R16)."""
    code = CALL


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


# ---------------------------------------------------------------------------------------------- backends

def partial_usage(stream_text):
    """The usage counts of the assistant messages of a stream received so far, summed; None where none carries any."""
    tot, seen = {k: 0 for k in COUNTS}, False
    for line in (stream_text or "").splitlines():
        try:
            e = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(e, dict) and e.get("type") == "assistant":
            u = (e.get("message") or {}).get("usage")
            if isinstance(u, dict):
                seen = True
                for k in COUNTS:
                    tot[k] += int(u.get(k) or 0)
    return tot if seen else None


class Backends(SyrBackends):
    """The backends `cli`, `replay`, `fake` (ADA.R32). `spawn` starts the `cli` process (a fake in the tests of
    ADE2, which records its arguments and environment)."""

    def __init__(self, default="cli", calls_map=None, base=None, spawn=None):
        super().__init__(default, calls_map, base)
        self.spawn = spawn or subprocess.Popen
        self.lock = threading.Lock()

    @classmethod
    def from_option(cls, option, spawn=None):
        b = SyrBackends.from_option.__func__(cls, option)
        b.spawn = spawn or subprocess.Popen
        b.lock = threading.Lock()
        return b

    def argv(self, call, model, effort):
        return ["claude", "-p", *FLAGS, "--model", model, "--effort", effort,
                "--system-prompt", Path(call.system).read_text(encoding="utf-8")]

    def run(self, call, msg, model, effort, timeout=3600.0):
        b = self.backend_of(call.name)
        if b == "cli":
            return self._cli_t(call, msg, model, effort, timeout)
        if b == "replay":
            return self._replay(call)
        if b == "fake":
            return self._fake_t(call, timeout)
        return Result(exit=1, note=f"unknown backend {b}")

    def _cli_t(self, call, msg, model, effort, timeout):
        """ADA.R17: no tools, no setting sources, no MCP servers, no slash commands, no session persistence,
        `stream-json`, prompt caching disabled; ADA.R22 the time-out of the call kind; ADA.R19 partial usage."""
        argv = self.argv(call, model, effort)
        env = {**os.environ, **ENV}
        ver = self.cli_version() if self.spawn is subprocess.Popen else "fake-spawn"
        t0 = time.monotonic()
        p = self.spawn(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        try:
            out, _ = p.communicate(msg, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            p.kill()
            try:
                rest, _ = p.communicate(timeout=10)
            except Exception:  # noqa: BLE001
                rest = ""
            out = (e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) + (rest or "")
            return Result(timeout=True, cli_version=ver, stream=out or None, usage=partial_usage(out) or {},
                          duration_ms=int((time.monotonic() - t0) * 1000), note="timeout")
        from syr.adapter import read_stream
        res = Result(exit=p.returncode, cli_version=ver, duration_ms=int((time.monotonic() - t0) * 1000),
                     stream=out or None)
        d, text, stop = read_stream(out)
        if d is None:
            d = {}
            if not p.returncode:
                res.is_error, res.note = True, "output is no stream-json stream with a result"
        res.text = text or ""
        res.usage = {k: int((d.get("usage") or {}).get(k) or 0) for k in COUNTS} if d.get("usage") else (partial_usage(out) or {})
        res.cost = d.get("total_cost_usd")
        res.is_error = res.is_error or bool(d.get("is_error"))
        res.stop_reason = stop
        return res

    def _fake_t(self, call, timeout):
        """Scripted replies (ADA.R32): each with `text` or `yaml` (or `fn`), and optionally `usage`, `delay` (s),
        `timeout` (with `stream_usage`: the usage of the stream messages received before it), `exit`, `is_error`,
        `stop_reason`, `cost`. A reply entry may also be chosen by the size of the call's work (`by_work`)."""
        with self.lock:
            e = self.map.get(call.name) or self.map.get(call.base) or {}
            replies = e.get("replies") or []
            k = self.fake_used.get(call.name, 0)
            self.fake_used[call.name] = k + 1
        if callable(e.get("fn")):
            r = e["fn"](call, k)
        elif k < len(replies):
            r = replies[k]
        else:
            return Result(exit=1, note=f"no scripted reply {k + 1} for call {call.name}")
        if r.get("delay"):
            time.sleep(float(r["delay"]))
        if r.get("timeout"):
            su = r.get("stream_usage")
            stream = None
            if su:
                stream = "\n".join(json.dumps({"type": "assistant", "message": {"usage": u, "content": []}}) for u in su)
            return Result(timeout=True, usage=partial_usage(stream) or {}, stream=stream, note="timeout")
        if callable(r.get("fn")):
            r = {**r, "yaml": r["fn"](call)}
        text = r.get("text")
        if text is None and "yaml" in r:
            text = "```yaml\n" + dump_yaml(r["yaml"]) + "```\n"
        return Result(text=text or "", usage={c: int(r["usage"].get(c) or 0) for c in COUNTS} if r.get("usage") else {},
                      cost=r.get("cost"), exit=int(r.get("exit", 0)), is_error=bool(r.get("is_error")),
                      stop_reason=r.get("stop_reason"))


# ---------------------------------------------------------------------------------------------- run folder

class RunFolder:
    def __init__(self, calls_dir, thread, command, seed=None, run_id=None, fresh=False):
        self.root = Path(calls_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        prefix = f"{thread}-{command}-"
        if run_id is None:
            olds = sorted((p for p in self.root.glob(prefix + "*") if (p / "run.json").is_file()),
                          key=lambda p: int(p.name.rsplit("-", 1)[1]) if p.name.rsplit("-", 1)[1].isdigit() else 0)
            last = olds[-1] if olds else None
            if last is not None and not fresh and not json.loads((last / "run.json").read_text()).get("complete"):
                run_id = last.name
            else:
                n = int(last.name.rsplit("-", 1)[1]) + 1 if last is not None else 1
                run_id = f"{prefix}{n}"
        self.run_id = run_id
        self.dir = self.root / run_id
        self.calls = self.dir / "calls"
        self.calls.mkdir(parents=True, exist_ok=True)
        p = self.dir / "run.json"
        self.data = json.loads(p.read_text()) if p.is_file() else {
            "run_id": run_id, "command": command, "thread": thread, "seed": seed, "started": now(),
            "stages": {}, "order": [], "calls": {}, "complete": False}
        self.resumed = p.is_file()
        self.lock = threading.Lock()
        self.save()

    def save(self):
        with self.lock:
            write_atomic(self.dir / "run.json", dump_json(self.data))

    # ADA.R31: stages finished, with the SHA-256 of their inputs and outputs
    def stage_done(self, name, inputs_sha, outputs_sha):
        self.data["stages"][name] = {"inputs": inputs_sha, "outputs": outputs_sha, "finished": now()}
        if name not in self.data["order"]:
            self.data["order"].append(name)
        self.save()

    def stage_current(self, name, inputs_sha):
        s = self.data["stages"].get(name)
        return bool(s) and s.get("inputs") == inputs_sha

    def finish(self):
        self.data["complete"] = True
        self.data["ended"] = now()
        self.save()


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# ---------------------------------------------------------------------------------------------- calls

@dataclass
class Call:
    name: str
    kind: str
    level: str
    stage: str
    system: Path
    render: object                   # render(work) -> (task text, [(input name, text)])
    work: list = field(default_factory=lambda: [None])
    reply_schema: object = None
    bound_item: str = None           # the kind of item the work counts, for the reply bound
    base: str = None                 # the name before a split (for the fake map)

    def __post_init__(self):
        self.base = self.base or self.name


# The sections a reply of a kind holds: a reply of the kind with another top-level section fails (ADA.R25).
KIND_SECTIONS = {"consolidate": ("clusters", "verdicts", "against", "merges"), "match": ("requests", "allocations")}
GENERIC = ("items", "tree", "allocations", "outcomes", "statements", "requests", "doubts")


def reply_schema(kind):
    """The reply schema of a call kind (`schemas/reply.schema.json`): the generic reply form, its sections typed, a
    request without `need` or `passages` failing (D-11); `consolidate` its own sections. None for a kind without a
    form (the tests' own kinds)."""
    import copy as _c
    from archdef.common import PKG
    if kind not in KIND_SECTIONS and not (PKG / f"prompts/{kind}.md").is_file():
        return None
    s = _c.deepcopy(json.loads((PKG / "schemas/reply.schema.json").read_text(encoding="utf-8")))
    keep = KIND_SECTIONS.get(kind, GENERIC)
    s["properties"] = {k: v for k, v in s["properties"].items() if k in keep}
    if kind == "compare":                              # the losses fixed or raised (ADA.R65), with its items
        s["properties"]["compare"] = {"type": "object", "properties": {"fixed": {"type": "array"},
                                                                       "raised": {"type": "object"}}}
    if kind == "match":                                # the answer of each request by its `id` (ADA.R48)
        s["properties"]["requests"] = {"type": "array", "items": {"type": "object", "required": ["id"]}}
    s["additionalProperties"] = False                  # a section the kind does not hold fails the call (ADA.R25)
    s["title"] = f"reply-{kind}"
    return s


def message(task, inputs):
    parts = [task.rstrip()]
    for name, text in inputs:
        parts.append(f'<input name="{name}">\n{text.rstrip()}\n</input>')
    return "\n\n".join(parts) + "\n"


def defined_keys(reply):
    """The keys a reply defines: `key` of an entry of `items`, `ref` of an entry of `tree.items`."""
    r = reply or {}
    out = {str(it["key"]) for it in r.get("items") or [] if isinstance(it, dict) and it.get("key") is not None}
    t = r.get("tree") if isinstance(r.get("tree"), dict) else {}
    return out | {str(it["ref"]) for it in t.get("items") or [] if isinstance(it, dict) and it.get("ref") is not None}


def rekey(r, ren):
    """The reply `r` with each key of `ren` renamed: the `key` of an entry of `items`, the `ref` of an entry of
    `tree.items`, and every `key:<k>` value and mapping key."""
    def walk(v):
        if isinstance(v, dict):
            return {walk(k) if isinstance(k, str) else k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, str) and v.startswith("key:") and v[4:] in ren:
            return "key:" + ren[v[4:]]
        return v
    out = walk(r)
    for it in out.get("items") or []:
        if isinstance(it, dict) and it.get("key") is not None and str(it["key"]) in ren:
            it["key"] = ren[str(it["key"])]
    t = out.get("tree") if isinstance(out.get("tree"), dict) else {}
    for it in t.get("items") or []:
        if isinstance(it, dict) and it.get("ref") is not None and str(it["ref"]) in ren:
            it["ref"] = ren[str(it["ref"])]
    return out


def deep_merge(a, b):
    """Lists joined in order, mappings merged key by key, other values taken from the first."""
    if isinstance(a, list) and isinstance(b, list):
        return a + b
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = deep_merge(out[k], v) if k in out else v
        return out
    return a


def merge_replies(replies, tags=None):
    """The reply of a split call (ADA.R23, ADA.R24): the replies of its parts merged, lists joined, mappings merged
    key by key at every depth. A key that a part defines and an earlier part defined too is renamed in that part to
    `<tag>.<key>` (its definition and every `key:<key>` of the part), so that the parts' items stay apart; a key
    defined by one part only keeps its name, and so its identifier (CA-9 of WI-033, finding 7)."""
    import copy as _c
    out, seen = {}, set()
    for n, r in enumerate(replies):
        r = _c.deepcopy(r or {})
        tag = (tags[n] if tags else f"p{n + 1}")
        clash = defined_keys(r) & seen
        if clash:
            r = rekey(r, {k: f"{tag}.{k}" for k in clash})
        seen |= defined_keys(r)
        out = deep_merge(out, r) if out else r
    return out


def chunks(work, n):
    return [work[i:i + n] for i in range(0, len(work), n)] if n and len(work) > n else [list(work)]


class Issuer:
    """Issues the calls of one run folder. `command` names the run bound (`place`, `run-system`, ...); `issuer` the
    command line, logged with the run id (ADA.R18)."""

    def __init__(self, run, cfg, backends, command, issuer, dry=False, echo=None):
        self.run, self.cfg, self.b = run, cfg, backends
        self.command, self.issuer, self.dry = command, issuer, dry
        self.log = run.calls / "usage.jsonl"
        self.wlock = threading.Lock()       # the one writer of usage.jsonl (ADA.R20)
        self.slock = threading.Lock()
        self.running = {}                   # call name -> partial usage sum
        self.warnings = []
        self.warned = set()
        self.issued = []                    # request hashes issued, in order
        self.spans = []                     # (name, start, end) monotonic, for the parallel test
        self.echo = echo or (lambda s: None)
        self.sizes = {}

    # ---- logging
    def write_line(self, entry):
        with self.wlock:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def logged(self, path=None):
        p = Path(path or self.log)
        if not p.is_file():
            return 0
        with self.wlock:                    # not while another call's thread appends its line (a torn line)
            lines = [x for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        tot = 0
        for n, x in enumerate(lines):
            try:
                tot += int(json.loads(x).get("summed") or 0)
            except ValueError:
                if p == Path(self.log) or n < len(lines) - 1:      # only the last line of another run's log may be torn
                    raise
        return tot

    def all_logged(self):
        return sum(self.logged(p) for p in self.run.root.glob("*/calls/usage.jsonl"))

    def warn_bounds(self):
        """ADA.R27: a warning with the sum and the bound, written to the summary and the output; never a stop."""
        with self.slock:
            running = sum(self.running.values())
        rb = self.cfg.run_bound(self.command)
        s = self.logged() + running
        if rb and s >= rb and "run" not in self.warned:
            self.warned.add("run")
            self.warnings.append(f"WARNING run bound: {s} summed tokens for this run of {self.command}, bound {rb} "
                                 "(ADA.R27); the run goes on")
            self.echo(self.warnings[-1])
        tb, before = self.cfg.total_bound()
        t = self.all_logged() + running + before
        if tb and t >= tb and "total" not in self.warned:
            self.warned.add("total")
            self.warnings.append(f"WARNING total bound: {t} summed tokens over every run folder with {before} spent "
                                 f"before, bound {tb} (ADA.R27); the run goes on")
            self.echo(self.warnings[-1])

    def _entry(self, call, res, outcome, attempt, model, effort, t0, t1, req, ins_sha, task_sha, usage_mark):
        backend = self.b.backend_of(call.name)
        usage = {k: int((res.usage or {}).get(k) or 0) for k in COUNTS}
        return {"name": call.name, "level": call.level, "stage": call.stage, "kind": call.kind, "backend": backend,
                "attempt": attempt, "model": model, "effort": effort,
                "cli_version": res.cli_version if backend == "cli" else None,
                "sha256": {"system": sha256_text(Path(call.system).read_text(encoding="utf-8")), "task": task_sha,
                           "inputs": ins_sha, "request": req},
                "usage": usage if usage_mark != "not reported" else None, "usage_mark": usage_mark,
                "summed": summed(usage), "cost_usd": res.cost, "start": t0, "end": t1, "outcome": outcome,
                "cause": None if outcome == "ok" else outcome, "issuer": self.issuer, "run_id": self.run.run_id}

    # ---- the plan of a call over the reply bound (ADA.R23)
    def plan(self, call):
        bound = self.cfg.reply_bound(call.kind).get(call.bound_item) if call.bound_item else None
        parts = chunks(list(call.work), bound) if call.work != [None] else [[None]]
        if len(parts) == 1:
            return [call]
        return [Call(name=f"{call.name}.p{i + 1}", kind=call.kind, level=call.level, stage=call.stage,
                     system=call.system, render=call.render, work=p, reply_schema=call.reply_schema,
                     bound_item=call.bound_item, base=call.base) for i, p in enumerate(parts)]

    def bound_text(self, call):
        b = self.cfg.reply_bound(call.kind)
        if not b:
            return ""
        return ("\n\nReply bound of this call (ADA.R21): write at most " +
                ", ".join(f"{n} items of kind {k}" for k, n in sorted(b.items())) + ".\n")

    def build(self, call):
        task, inputs = call.render(call.work if call.work != [None] else None)
        task = task.rstrip() + self.bound_text(call)
        return task, inputs, message(task, inputs)

    # ---- issue
    def issue_all(self, calls):
        """Issue the calls, at most `parallel` at a time (ADA.R26). -> {name: reply}, in the order given."""
        planned = []
        for c in calls:
            parts = self.plan(c)
            planned.append((c, parts))
        flat = [p for _, parts in planned for p in parts]
        names = [p.name for p in flat]
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:                             # one request, reply and record per name (ADA.R6, ADA.R31)
            raise ValueError(f"more than one call named {', '.join(dup)}")
        built = {p.name: self.build(p) for p in flat}    # every request rendered before any is issued, in order
        if self.dry:
            for p in flat:
                self.dry_one(p, built[p.name])
            return {}
        with ThreadPoolExecutor(max_workers=max(1, min(self.cfg.parallel, 10))) as ex:
            futs = [ex.submit(self.issue_one, p, built[p.name]) for p in flat]
            results = [f.result() for f in futs]
        by = dict(zip([p.name for p in flat], results))
        return {c.name: merge_replies([by[p.name] for p in parts], [p.name.rsplit(".", 1)[1] for p in parts])
                if len(parts) > 1 else by[parts[0].name] for c, parts in planned}

    def issue_one(self, call, built=None):
        task, inputs, msg = built or self.build(call)
        model, effort = self.cfg.model(call.kind), self.cfg.effort(call.kind)
        req = sha256_text("\n".join([Path(call.system).read_text(encoding="utf-8"), model, effort, msg]))
        st = self.run.data["calls"].get(call.name)
        recorded = self.run.calls / f"{call.name}.yaml"
        if st and st.get("request") == req and st.get("outcome") == "ok" and recorded.is_file():   # ADA.R31
            return load_yaml(recorded)
        if st and st.get("request") == req and st.get("outcome") in ("timeout", "cut"):
            return self.split(call, st["outcome"])                                                  # ADA.R24
        (self.run.calls / f"{call.name}.request.md").write_text(msg, encoding="utf-8")
        ins_sha = {n: sha256_text(t) for n, t in inputs}
        task_sha = sha256_text(task)
        for attempt in (1, 2):
            self.warn_bounds()
            t0m, t0 = time.monotonic(), now()
            with self.slock:
                self.running[call.name] = 0
                self.issued.append(req)
            res = self.b.run(call, msg, model, effort, self.cfg.timeout(call.kind))
            t1m, t1 = time.monotonic(), now()
            with self.slock:
                self.running.pop(call.name, None)
                self.spans.append((call.name, t0m, t1m))
            sfx = "" if attempt == 1 else ".2"
            (self.run.calls / f"{call.name}.reply{sfx}.md").write_text(res.text or "", encoding="utf-8")
            if res.stream is not None:
                (self.run.calls / f"{call.name}.stream{sfx}.jsonl").write_text(res.stream, encoding="utf-8")
            reply, outcome = None, None
            mark = "complete"
            if res.timeout:
                outcome = "timeout"
                mark = "partial" if res.usage else "not reported"
            elif res.stop_reason in CUT_REASONS or (res.text and blocks(res.text)[1]):
                outcome = "cut"
            elif res.exit:
                outcome = f"failed: exit status {res.exit}" + (f" ({res.note})" if res.note else "")
                mark = "complete" if res.usage else "not reported"
            elif res.is_error:
                outcome = "failed: is_error" + (f" ({res.note})" if res.note else "")
                mark = "complete" if res.usage else "not reported"
            else:
                reply, outcome = parse_reply(res.text, call.reply_schema)
            self.write_line(self._entry(call, res, outcome, attempt, model, effort, t0, t1, req, ins_sha, task_sha, mark))
            with self.slock:
                self.run.data["calls"][call.name] = {"stage": call.stage, "request": req,
                                                     "outcome": outcome.split(":")[0], "detail": outcome}
                if outcome == "ok":
                    recorded.write_text(blocks(res.text)[0][0], encoding="utf-8")
                self.run.save()
            self.warn_bounds()
            if outcome == "ok":
                return reply
            if outcome in ("timeout", "cut"):
                return self.split(call, outcome)
            if attempt == 2:                                                                      # ADA.R25
                self.stop(call, f"call {call.name} failed twice (ADA.R25): {outcome}")

    def split(self, call, why):
        """ADA.R24: the work in two calls, never the same request again; one group or one piece stops (exit 4)."""
        work = list(call.work) if call.work != [None] else [None]
        if len(work) < 2:
            self.stop(call, f"call {call.name} over one group or piece: {why}; it cannot be split (ADA.R24)")
        h = len(work) // 2
        parts = [Call(name=f"{call.name}.s{i + 1}", kind=call.kind, level=call.level, stage=call.stage,
                      system=call.system, render=call.render, work=w, reply_schema=call.reply_schema,
                      bound_item=call.bound_item, base=call.base) for i, w in enumerate((work[:h], work[h:]))]
        return merge_replies([self.issue_one(p) for p in parts], ["s1", "s2"])

    def stop(self, call, text):
        self.write_stop(text, call)
        raise CallStop(text)

    def write_stop(self, text, call=None):
        o = [f"# Stop report: {self.run.run_id}", "", text, ""]
        if call is not None:
            o += [f"- Call: {call.name} ({call.kind}, stage {call.stage}, level {call.level})",
                  f"- Request: calls/{call.name}.request.md", f"- Log: calls/usage.jsonl"]
        o += [f"- Summed tokens of the run: {self.logged()}", "",
              f"Resume: start the same command again; the stages finished and the calls with a recorded reply are not "
              "issued again (ADA.R31)."]
        (self.run.dir / "stop.md").write_text("\n".join(o) + "\n", encoding="utf-8")

    # ---- dry run (ADA.R33)
    def dry_one(self, call, built=None):
        task, inputs, msg = built or self.build(call)
        d = self.run.dir / "dry-run"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{call.name}.request.md").write_text(msg, encoding="utf-8")
        in_tok = (len(msg) + len(Path(call.system).read_text(encoding="utf-8"))) // 4
        rb = self.cfg.reply_bound(call.kind)
        n = len(call.work) if call.work != [None] else 1
        out_tok = max(500, 150 * n)
        self.sizes[call.name] = {"kind": call.kind, "stage": call.stage, "request_chars": len(msg),
                                 "input_tokens": {"value": in_tok, "estimate": "characters / 4"},
                                 "output_tokens": {"value": out_tok,
                                                   "estimate": "150 tokens per unit of work, at least 500"
                                                   + (f"; reply bound {rb}" if rb else "")}}

    def dry_summary(self):
        total = sum(s["input_tokens"]["value"] + s["output_tokens"]["value"] for s in self.sizes.values())
        d = self.run.dir / "dry-run"
        d.mkdir(parents=True, exist_ok=True)
        (d / "sizes.json").write_text(dump_json({"calls": self.sizes, "expected_summed_tokens":
                                                 {"value": total, "estimate": "sum of the estimates of each call"}}),
                                      encoding="utf-8")
        return total

    def summary_lines(self):
        if not self.dry:              # ADA.R27 also for a run resumed with no new call (CA-11): the bounds tested here
            self.warn_bounds()
        o = [f"- Run folder: {self.run.dir}", f"- Summed tokens logged for this run: {self.logged()}"]
        return o + [f"- {w}" for w in self.warnings]
