"""ADE2 to ADE4: the call cases of evaluation §3.3 on the `fake` backend, the arguments and environment of the `cli`
backend recorded by a fake process, splits, failures, parallel calls and bounds (ADA.R17 to ADA.R27)."""
import json
import subprocess

import pytest

from archdef import calls as K
from archdef.config import Config

FLAGS_EXPECTED = ["--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
                  "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
FIELDS = {"name", "level", "stage", "backend", "model", "effort", "cli_version", "sha256", "usage", "summed",
          "cost_usd", "start", "end", "outcome", "cause", "issuer", "run_id"}


def cfg(tmp_path, **over):
    d = {"thread": {"name": "widget"}, "model": {"default": "claude-opus-5-5"}, "effort": {"default": "high"},
         "bounds": {"reply": {"derive": {"requirement": 45}}, "timeout": {"default": 30},
                    "run": {"run-pl": 1000}, "total": 10 ** 9, "spent_before": 0},
         "parallel": 10, "calls": str(tmp_path / "calls")}
    d.update(over)
    return Config(tmp_path, d)


def system(tmp_path):
    p = tmp_path / "system.md"
    p.write_text("System prompt of the test.\n")
    return p


def call(tmp_path, name="c1", work=None, kind="derive", bound_item=None):
    def render(w):
        return f"Task over {len(w) if w else 0} items.", [("work.yaml", json.dumps(w))]
    return K.Call(name=name, kind=kind, level="pl", stage="derive", system=system(tmp_path), render=render,
                  work=work if work is not None else [None], bound_item=bound_item)


def issuer(tmp_path, script, c=None, command="run-pl"):
    c = c or cfg(tmp_path)
    run = K.RunFolder(c.calls_dir(), "widget", command, 7)
    b = K.Backends("fake", script, tmp_path)
    return K.Issuer(run, c, b, command, f"archdef {command}"), run


def lines(run):
    return [json.loads(x) for x in (run.calls / "usage.jsonl").read_text().splitlines()]


U = {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 50}


# ---------------------------------------------------------------------------------------------- ADE2

def test_a_call_with_reply_and_usage_logs_every_field(tmp_path):
    iss, run = issuer(tmp_path, {"c1": {"replies": [{"yaml": {"items": [1]}, "usage": U, "cost": 0.5}]}})
    out = iss.issue_all([call(tmp_path)])
    assert out == {"c1": {"items": [1]}}
    (ln,) = lines(run)
    assert FIELDS <= set(ln) and ln["summed"] == 150 and ln["outcome"] == "ok" and ln["usage_mark"] == "complete"
    assert set(ln["sha256"]) >= {"system", "task", "inputs"} and "work.yaml" in ln["sha256"]["inputs"]
    assert ln["backend"] == "fake" and ln["issuer"] == "archdef run-pl" and ln["run_id"] == run.run_id


class FakeProc:
    """A fake `claude` process: records its arguments and environment, prints a stream."""
    seen = []

    def __init__(self, argv, env=None, **kw):
        FakeProc.seen.append((argv, env))
        self.returncode = 0

    def communicate(self, msg, timeout=None):
        s = [{"type": "assistant", "message": {"content": [{"type": "text", "text": "```yaml\nok: 1\n```\n"}],
                                               "usage": U}},
             {"type": "result", "usage": U, "total_cost_usd": 0.1, "is_error": False}]
        return "\n".join(json.dumps(x) for x in s), ""


def test_cli_backend_arguments_and_environment(tmp_path):
    c = cfg(tmp_path)
    run = K.RunFolder(c.calls_dir(), "widget", "run-pl", 7)
    b = K.Backends("cli", {}, tmp_path, spawn=FakeProc)
    iss = K.Issuer(run, c, b, "run-pl", "archdef run pl")
    FakeProc.seen.clear()
    assert iss.issue_all([call(tmp_path)]) == {"c1": {"ok": 1}}
    argv, env = FakeProc.seen[0]
    assert argv[:2] == ["claude", "-p"] and argv[2:12] == FLAGS_EXPECTED
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5" and argv[argv.index("--effort") + 1] == "high"
    assert env["DISABLE_PROMPT_CACHING"] == "1"
    assert lines(run)[0]["backend"] == "cli"


class SlowProc(FakeProc):
    def communicate(self, msg, timeout=None):
        if timeout is not None and timeout < 5:
            s = "\n".join(json.dumps({"type": "assistant", "message": {"usage": U, "content": []}}) for _ in range(2))
            raise subprocess.TimeoutExpired("claude", timeout, output=s)
        return "", ""

    def kill(self):
        pass


def test_cli_time_out_of_the_kind_with_partial_usage(tmp_path):
    c = cfg(tmp_path)
    c["bounds"]["timeout"] = {"default": 1}
    run = K.RunFolder(c.calls_dir(), "widget", "run-pl", 7)
    iss = K.Issuer(run, c, K.Backends("cli", {}, tmp_path, spawn=SlowProc), "run-pl", "x")
    with pytest.raises(K.CallStop):
        iss.issue_all([call(tmp_path)])
    ln = lines(run)[0]
    assert ln["outcome"] == "timeout" and ln["usage_mark"] == "partial" and ln["summed"] == 300


def test_time_out_after_two_stream_messages_split_not_reissued(tmp_path):
    script = {"c1": {"replies": [{"timeout": True, "stream_usage": [U, U]}]},
              "c1.s1": {"replies": [{"yaml": {"items": ["a"]}, "usage": U}]},
              "c1.s2": {"replies": [{"yaml": {"items": ["b"]}, "usage": U}]}}
    iss, run = issuer(tmp_path, script)
    out = iss.issue_all([call(tmp_path, work=["x", "y", "z", "w"])])
    assert out["c1"] == {"items": ["a", "b"]}
    ls = lines(run)
    assert ls[0]["outcome"] == "timeout" and ls[0]["usage_mark"] == "partial" and ls[0]["summed"] == 300
    assert [x["name"] for x in ls] == ["c1", "c1.s1", "c1.s2"]
    assert len(iss.issued) == len(set(iss.issued)), "no request hash issued twice (ADE3)"


def test_failure_with_no_stream_retried_then_exit_4(tmp_path):
    iss, run = issuer(tmp_path, {"c1": {"replies": [{"exit": 1}, {"exit": 1}]}})
    with pytest.raises(K.CallStop) as e:
        iss.issue_all([call(tmp_path)])
    assert e.value.code == 4
    ls = lines(run)
    assert [x["attempt"] for x in ls] == [1, 2] and all(x["usage_mark"] == "not reported" for x in ls)
    assert all(x["cause"].startswith("failed: exit status 1") for x in ls)
    assert (run.dir / "stop.md").is_file()


def test_failure_then_success(tmp_path):
    iss, run = issuer(tmp_path, {"c1": {"replies": [{"text": "no block"}, {"yaml": {"a": 1}}]}})
    assert iss.issue_all([call(tmp_path)]) == {"c1": {"a": 1}}


# ---------------------------------------------------------------------------------------------- ADE3

def test_cut_reply_split_as_a_time_out(tmp_path):
    script = {"c1": {"replies": [{"text": "```yaml\nitems: [1\n", "stop_reason": "max_tokens"}]},
              "c1.s1": {"replies": [{"yaml": {"items": [1]}}]}, "c1.s2": {"replies": [{"yaml": {"items": [2]}}]}}
    iss, run = issuer(tmp_path, script)
    assert iss.issue_all([call(tmp_path, work=[1, 2])])["c1"] == {"items": [1, 2]}
    assert lines(run)[0]["outcome"] == "cut"
    assert len(iss.issued) == len(set(iss.issued))


def test_a_call_over_one_piece_that_times_out_stops(tmp_path):
    iss, run = issuer(tmp_path, {"c1": {"replies": [{"timeout": True}]}})
    with pytest.raises(K.CallStop) as e:
        iss.issue_all([call(tmp_path, work=["one"])])
    assert e.value.code == 4 and "cannot be split" in (run.dir / "stop.md").read_text()
    assert lines(run)[0]["usage_mark"] == "not reported"


def test_work_of_100_items_for_a_bound_of_45_is_three_calls(tmp_path):
    def fn(c, k):
        return {"yaml": {"n": [len(c.work)]}}
    iss, run = issuer(tmp_path, {"c1": {"fn": fn}})
    out = iss.issue_all([call(tmp_path, work=list(range(100)), bound_item="requirement")])
    assert out["c1"]["n"] == [45, 45, 10]
    reqs = sorted(run.calls.glob("c1.p*.request.md"))
    assert len(reqs) == 3 and all("at most 45 items of kind requirement" in r.read_text() for r in reqs)


# ---------------------------------------------------------------------------------------------- ADE4

def test_25_calls_of_2_s_at_most_10_running(tmp_path):
    script = {f"c{i}": {"replies": [{"yaml": {"i": i}, "delay": 0.4, "usage": U}]} for i in range(25)}
    iss, run = issuer(tmp_path, script)
    iss.issue_all([call(tmp_path, name=f"c{i}") for i in range(25)])
    ls = lines(run)
    assert len(ls) == 25 and all(json.loads(json.dumps(x)) == x for x in ls)
    ev = sorted([(s, 1) for _, s, _ in iss.spans] + [(e, -1) for _, _, e in iss.spans], key=lambda x: (x[0], x[1]))
    cur = peak = 0
    for _, d in ev:
        cur += d
        peak = max(peak, cur)
    assert peak <= 10 and peak >= 5


def test_run_bound_with_calls_still_running_is_a_warning(tmp_path):
    script = {f"c{i}": {"replies": [{"yaml": {"i": i}, "delay": 0.1 * i, "usage": U}]} for i in range(12)}
    iss, run = issuer(tmp_path, script)
    out = iss.issue_all([call(tmp_path, name=f"c{i}") for i in range(12)])
    assert len(out) == 12
    w = [x for x in iss.warnings if x.startswith("WARNING run bound")]
    assert len(w) == 1 and "bound 1000" in w[0]


@pytest.mark.parametrize("command", ["place", "gate", "answers"])
def test_run_and_total_bounds_of_each_command(tmp_path, command):
    c = cfg(tmp_path)
    c["bounds"]["run"] = {command: 200}
    c["bounds"]["total"] = 500
    c["bounds"]["spent_before"] = 300
    iss, run = issuer(tmp_path, {"c1": {"replies": [{"yaml": {"a": 1}, "usage": U}]},
                                 "c2": {"replies": [{"yaml": {"a": 2}, "usage": U}]}}, c, command)
    iss.issue_all([call(tmp_path, "c1"), call(tmp_path, "c2")])
    kinds = sorted(w.split(":")[0] for w in iss.warnings)
    assert kinds == ["WARNING run bound", "WARNING total bound"]


def test_parallel_12_refused(tmp_path, project):
    from archdef.cli import main
    p = project / "architecture/config.yaml"
    p.write_text(p.read_text().replace("parallel: 10", "parallel: 12"))
    assert main(["config", "--check", "--project", str(project)]) == 1


def test_a_reply_failing_its_kinds_schema_is_a_failed_call(tmp_path):
    """ADA.R25 with the reply schema of the kind (D-11: a request without `need` fails)."""
    bad = {"yaml": {"requests": [{"passages": ["PASAAA"]}]}, "usage": U}
    iss, run = issuer(tmp_path, {"c1": {"replies": [bad, bad]}})
    c = call(tmp_path, kind="design")
    c.reply_schema = K.reply_schema("design")
    with pytest.raises(K.CallStop):
        iss.issue_all([c])
    assert "reply schema reply-design" in lines(run)[0]["cause"]
    good = {"yaml": {"requests": [{"need": "A need.", "passages": ["PASAAA"]}]}, "usage": U}
    iss, run = issuer(tmp_path / "b", {"c1": {"replies": [good]}})
    c = call(tmp_path, kind="design")
    c.reply_schema = K.reply_schema("design")
    assert iss.issue_all([c])["c1"]["requests"][0]["need"] == "A need."
