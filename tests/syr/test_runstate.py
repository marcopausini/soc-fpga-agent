"""Run folders, resume and reports (SYRA.R29, SYRA.R30, SYRA.R168), and the exit statuses of the driver (SYRA.R18).

Test cases: TC-109 (the run state's part, on the minimal driver standing in for `syr reconcile`), TC-142, TC-36 (the
exit statuses the foundation gives: 0, 1 for a configuration, a usage and a handler not built, 2 from the check
runner, 3 and 4 from the adapter)."""
import datetime

from minidriver import USAGE, Mini, good, use
from syr import checks as C
from syr.adapter import Backends
from syr.common import Refused


def fake(*names, usage=USAGE):
    return Backends("fake", {n: {"replies": [{"yaml": good(), "usage": usage}]} for n in names})


def test_tc_109_resume(project, tmp_path, monkeypatch):
    """TC-109: a run stopped at its bound after its call, resumed with a raised bound, issues no call; a changed input
    issues the call again; `--from` the call's stage moves its files to `<date>/`; `stop.md` and `summary.md` at the
    stop."""
    out = tmp_path / "out"
    rd = project.calls / "reconcile" / "2.1"
    project.edit_config(lambda c: c["bounds"]["call"].update(reconcile=50))
    mini = Mini(tmp_path, {"reconcile/2.1": [("reconcile-2.1", "reconcile", "rulings: []\n")]}, command="reconcile")
    use(monkeypatch, mini)
    assert project.syr("reconcile", "2.1", out=out, backends=fake("reconcile-2.1")) == 3  # 100 over the call bound 50
    assert (rd / "stop.md").is_file() and (rd / "summary.md").is_file()
    assert "uv run --project" in (rd / "stop.md").read_text() and "syr reconcile 2.1" in (rd / "stop.md").read_text()

    project.edit_config(lambda c: c["bounds"]["call"].update(reconcile=500))
    assert project.syr("reconcile", "2.1", out=out, backends=Backends("fake", {})) == 0  # no scripted reply: no call made
    assert mini.stages == ["reconcile-2.1", "reconcile-2.1"]  # the stage ran again, its call not issued
    assert len((rd / "calls" / "usage.jsonl").read_text().splitlines()) == 1

    assert project.syr("reconcile", "2.1", out=out, backends=Backends("fake", {})) == 0
    assert mini.stages == ["reconcile-2.1"] * 2  # finished stage, inputs unchanged: skipped

    mini.calls["reconcile/2.1"] = [("reconcile-2.1", "reconcile", "rulings: [R1]\n")]  # the input changed
    assert project.syr("reconcile", "2.1", out=out, backends=fake("reconcile-2.1")) == 0
    assert len((rd / "calls" / "usage.jsonl").read_text().splitlines()) == 2

    assert project.syr("reconcile", "2.1", "--from", "reconcile-2.1", out=out, backends=fake("reconcile-2.1")) == 0
    day = rd / datetime.date.today().isoformat()
    assert (day / "outputs" / "reconcile-2.1.yaml").is_file() and (day / "calls" / "reconcile-2.1.request.md").is_file()
    assert len((rd / "calls" / "usage.jsonl").read_text().splitlines()) == 3

    assert project.syr("reconcile", "2.1", "--from", "nostage", out=out, backends=fake()) == 1


def test_tc_109_stop_reports_of_each_stop(project, tmp_path, monkeypatch):
    """TC-109: `stop.md` and `summary.md` at each stop of TC-33 (failed twice), TC-34 (cut) and TC-108 (bound)."""
    cases = {
        "failed": (Backends("fake", {"split-1": {"replies": [{"exit": 1}, {"exit": 1}]}}), 4),
        "cut": (Backends("fake", {"split-1": {"replies": [{"text": "```yaml\nrows:\n"}]}}), 4),
        "bound": (fake("split-1", usage={**USAGE, "output_tokens": 90000}), 3),
    }
    for i, (case, (b, code)) in enumerate(cases.items()):
        folder = f"split/{i + 1}"
        use(monkeypatch, Mini(tmp_path / case, {folder: [("split-1", "split", "a: 1\n")]}))
        assert project.syr("split", "--all", out=tmp_path / "out", backends=b) == code, case
        rd = project.calls / folder
        stop = (rd / "stop.md").read_text()
        for part in ("Why:", "Evidence:", "Tokens against the bounds:", "Resume:"):
            assert part in stop, (case, part)
        assert f"Outcome: stopped, exit {code}" in (rd / "summary.md").read_text()


def test_tc_142_runs_without_commit(project, tmp_path, monkeypatch):
    """TC-142 (SYRA.R168): two runs, the second stopped before its commit: the summary names its run folder and
    lists the second run."""
    def first(ctx):
        run = ctx.run("import")
        with ctx.event(run, "import"):
            ctx.store.write_text("syr/views.md", "# Views\n")
        return 0

    def second(ctx):
        run = ctx.run("split/1")
        with ctx.event(run, "split set 1"):
            ctx.store.write_text("syr/graph/io.yaml", "header: {}\n")
            raise Refused("stopped inside the event")

    use(monkeypatch, first)
    assert project.syr("import") == 0
    s1 = (project.calls / "import" / "summary.md").read_text()
    assert f"Run folder: {project.calls / 'import'}" in s1 and "## Runs without commit\n\n- none" in s1
    use(monkeypatch, second)
    assert project.syr("split", "--all") == 1
    assert not project.path("syr/graph/io.yaml").exists()  # the stopped event wrote nothing
    s2 = (project.calls / "split" / "1" / "summary.md").read_text()
    assert f"Run folder: {project.calls / 'split' / '1'}" in s2
    assert "split/1: event split set 1 of run" in s2 and "stopped before its commit" in s2


def test_tc_36_exit_statuses(project, tmp_path, monkeypatch, capsys):
    """TC-36, the foundation's part (SYRA.R18): 0 done; 1 a configuration refused, a usage error, a handler not built;
    2 check failures from the check runner; 3 a bound; 4 a failed call."""
    assert project.syr("config", "--check") == 0
    assert project.syr("reconcile") == 1  # neither --all nor a section
    assert project.syr("split") == 1  # neither --all nor --rows
    # `import` and `check` are built by I2b (`syr.importer`, `syr.checks.command`): their exit statuses are tested there.
    for cmd in (("split", "--all"), ("reconcile", "--all"), ("propose", "2.1"), ("review", "items-2.1"),
                ("answers", "items-2.1"), ("areas", "--build", "1"), ("areas-compare", "--reference", "x.yaml")):
        assert project.syr(*cmd) == 1, cmd
        assert "not built" in capsys.readouterr().err, cmd

    monkeypatch.setattr(C, "_REGISTRY", {})

    @C.check("test.always", "graph")
    def always(ctx):
        return [C.Finding("test.always", "seeded failure", item="ROWAAA")]

    def check_handler(ctx):
        names, findings = C.run("graph", C.Context(ctx.store))
        print(C.report(names, findings), end="")
        return C.exit_code(findings)

    use(monkeypatch, check_handler)
    assert project.syr("check", "graph") == 2
    assert "FAIL test.always: seeded failure" in capsys.readouterr().out

    use(monkeypatch, Mini(tmp_path, {"split/1": [("split-1", "split", "a: 1\n")]}))
    assert project.syr("split", "--all", out=tmp_path / "o3", backends=fake("split-1", usage={**USAGE, "output_tokens": 90000})) == 3
    use(monkeypatch, Mini(tmp_path, {"split/2": [("split-1", "split", "a: 1\n")]}))
    assert project.syr("split", "--all", out=tmp_path / "o4", backends=Backends("fake", {"split-1": {"replies": [{"exit": 2}, {"exit": 2}]}})) == 4
    project.edit_config(lambda c: c.pop("effort"))
    assert project.syr("config", "--check") == 1


def test_seed_kept_on_resume(project, tmp_path, monkeypatch):
    """§1 Terms: the seed drawn or configured at the first start is written in `run.json` and kept on resume."""
    import json
    project.edit_config(lambda c: c.pop("seed"))
    use(monkeypatch, Mini(tmp_path, {"split/1": [("split-1", "split", "a: 1\n")]}))
    assert project.syr("split", "--all", out=tmp_path / "out", backends=fake("split-1")) == 0
    d1 = json.loads((project.calls / "split" / "1" / "run.json").read_text())
    assert project.syr("split", "--all", out=tmp_path / "out", backends=fake()) == 0
    d2 = json.loads((project.calls / "split" / "1" / "run.json").read_text())
    assert d1["seed"] == d2["seed"] and len(d2["starts"]) == 2
