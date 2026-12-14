"""Git of a project run and the lock (specification §3.8, SYRA.R213, SYRA.R165, SYRA.R166, SYRA.R188, SYRA.R214), on
the made-up Git repository of the fixture.

Test cases: TC-140 (the commit of each driver event and its trailer, on stand-in handlers: the import, split,
reconcile, answers and review handlers are built by the other parts), TC-141, TC-166 (the lock's part; the order of
the calls, SYRA.R215, is the calls' part)."""
import json
import socket
import subprocess
import sys

from minidriver import USAGE, Mini, good, use
from syr.adapter import Backends
from syr.common import Refused


def commit_paths(project, rev="HEAD"):
    out = project.git("show", "--name-status", "--format=", rev).split("\n")
    return sorted(line.split("\t", 1)[1] for line in out if line.strip())


def commit_message(project, rev="HEAD"):
    return project.git("log", "-1", "--format=%B", rev)


def refs(project):
    """Branch names, tags with their commits, remotes, the checked-out branch (a commit moves the branch's tip only)."""
    return project.git("for-each-ref", "--format=%(refname)", "refs/heads") + \
        project.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/tags", "refs/remotes") + \
        project.git("remote", "-v") + project.git("symbolic-ref", "HEAD")


def test_tc_140_one_commit_per_event(project, tmp_path, monkeypatch):
    """TC-140 (SYRA.R213, SYRA.R165): each driver event one commit holding only the paths it wrote or removed, with
    the trailer; an applied answers file in the commit of its event, alone in it where the event changes nothing
    else; a page written again in a commit of its own; an unrelated change of the work tree left out."""
    project.write("notes.txt", "a note of the project authority\n")  # unrelated, uncommitted
    n0 = int(project.git("rev-list", "--count", "HEAD"))
    mini = Mini(tmp_path, {"split/1": [("split-1", "split", "a: 1\n")]})

    def handler(ctx):
        if ctx.command == "import":
            run = ctx.run("import")
            with ctx.event(run, "import"):
                ctx.store.write_yaml("syr/graph/io.yaml", {"header": {"status": "draft"}})
                ctx.store.write_text("syr/stated/reserved.yaml", "reserved: []\n")
                ctx.store.remove("syr/pilot/split-tree/split-tree.yaml")
        elif ctx.command == "split":
            run = ctx.run("split/1")
            with ctx.event(run, "split set 1"):
                mini(ctx)
                ctx.store.write_yaml("syr/graph/io.yaml", {"header": {"status": "draft"}, "rows": []})
        elif ctx.command == "answers":
            run = ctx.run(f"answers/{ctx.args.gate}")
            gate_file = f"syr/answers/{ctx.args.gate}.md"
            with ctx.event(run, f"answers {ctx.args.gate}", extra=[gate_file]):
                if ctx.args.gate == "items-2.1":
                    ctx.store.write_text("syr/rulings.yaml", "rulings: []\n")
        elif ctx.command == "review":
            run = ctx.run(f"review/{ctx.args.gate}")
            with ctx.event(run, f"review {ctx.args.gate}"):
                ctx.store.write_text(f"syr/review/{ctx.args.gate}.md", "# Review page, written again\n")
        return 0

    use(monkeypatch, handler)
    assert project.syr("import") == 0
    assert commit_paths(project) == ["syr/graph/io.yaml", "syr/pilot/split-tree/split-tree.yaml", "syr/stated/reserved.yaml"]
    assert "D\tsyr/pilot/split-tree/split-tree.yaml" in project.git("show", "--name-status", "--format=", "HEAD")
    assert project.syr("split", "--all", backends=Backends("fake", {"split-1": {"replies": [{"yaml": good(), "usage": USAGE}]}})) == 0
    assert commit_paths(project) == ["syr/graph/io.yaml"]
    msg = commit_message(project)
    run = json.loads((project.calls / "split" / "1" / "run.json").read_text())
    for line in (f"Syr-Run: {run['starts'][-1]['run_id']}", "Syr-Driver: ", "Syr-Prompt: ", "Syr-Model: split=claude-opus-5-5",
                 "Syr-Effort: split=high", f"Syr-Seed: {run['seed']}", "Syr-Tokens: 100",
                 f"Syr-Run-Folder: {project.calls / 'split' / '1'}"):
        assert line in msg, line
    assert run["events"][-1]["commit"] == project.head()

    project.write("syr/answers/items-2.1.md", "Q0y\ntime: 5\n")
    assert project.syr("answers", "items-2.1") == 0
    assert commit_paths(project) == ["syr/answers/items-2.1.md", "syr/rulings.yaml"]
    project.write("syr/answers/items-2.2.md", "Q0n\ntime: 3\n")
    assert project.syr("answers", "items-2.2") == 0
    assert commit_paths(project) == ["syr/answers/items-2.2.md"]
    assert "Syr-Tokens: 0" in commit_message(project) and "Syr-Model: split=claude-opus-5-5, reconcile=" in commit_message(project)
    assert project.syr("review", "items-2.1") == 0
    assert commit_paths(project) == ["syr/review/items-2.1.md"]
    assert int(project.git("rev-list", "--count", "HEAD")) == n0 + 5
    assert project.git("status", "--porcelain") == "?? notes.txt\n"


def test_tc_141_guard(project, tmp_path, monkeypatch, capsys):
    """TC-141 (SYRA.R188, SYRA.R166): started on `main` while `git.branch` is `run`; an uncommitted change in
    `syr/graph/`; one in another answers file: exit 1 before any call or write. An unrelated uncommitted path, and
    `syr answers` with its own answers file uncommitted: the command runs. Under `--out` in a folder that is no Git
    work tree: no branch check. Branches, tags, remotes and the checked-out branch unchanged."""
    ran = []

    def handler(ctx):
        ran.append(ctx.command)
        run = ctx.run(ctx.command)
        with ctx.event(run, ctx.command):
            ctx.store.write_text("syr/views.md", f"# Views {len(ran)}\n")
        return 0

    use(monkeypatch, handler)
    project.git("tag", "fixture-tag")
    project.git("remote", "add", "origin", str(tmp_path / "nowhere.git"))
    before = refs(project)

    project.git("checkout", "-q", "main")
    assert project.syr("split", "--all") == 1
    assert "SYRA.R188" in capsys.readouterr().err
    project.git("checkout", "-q", "run")

    project.write("syr/graph/io.yaml", "header: {}\n")
    assert project.syr("split", "--all") == 1
    assert "syr/graph/io.yaml" in capsys.readouterr().err
    project.path("syr/graph/io.yaml").unlink()

    project.write("syr/answers/items-2.2.md", "Q0y\n")
    assert project.syr("answers", "items-2.1") == 1
    assert "syr/answers/items-2.2.md" in capsys.readouterr().err
    project.path("syr/answers/items-2.2.md").unlink()
    assert ran == [] and list(project.calls.iterdir()) == []

    project.write("notes.txt", "unrelated\n")
    assert project.syr("split", "--all") == 0
    project.write("syr/answers/items-2.1.md", "Q0y\n")
    assert project.syr("answers", "items-2.1") == 0
    assert ran == ["split", "answers"]

    project.git("checkout", "-q", "main")
    out = tmp_path / "out"
    assert project.syr("split", "--all", out=out) == 0  # no branch check under --out
    assert (out / "syr" / "views.md").is_file()
    project.git("checkout", "-q", "run")
    assert refs(project) == before


def test_tc_141_guard_on_a_rename(project):
    """SYRA.R188: a staged rename into a path the command writes is a change of that path."""
    from syr import gitops
    project.git("mv", "syr/pilot/rulings.yaml", "syr/rulings.yaml")
    s = project.store()
    try:
        gitops.guard(project.root, s.cfg, ["syr/rulings.yaml"])
        raise AssertionError("not refused")
    except Refused as e:
        assert "syr/rulings.yaml" in str(e)


def test_tc_166_lock(project, tmp_path, monkeypatch, capsys):
    """TC-166, the lock's part (SYRA.R214): `syr answers` started while another driver process runs exits 1 before
    any call or write; a lock left by a process that no longer runs is taken over and named in the summary."""
    def handler(ctx):
        run = ctx.run(f"answers/{ctx.args.gate}")
        with ctx.event(run, "answers"):
            ctx.store.write_text("syr/rulings.yaml", "rulings: []\n")
        return 0

    use(monkeypatch, handler)
    lock = project.calls / "lock"
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        lock.write_text(json.dumps({"pid": other.pid, "host": socket.gethostname(), "project": str(project.root),
                                    "command": "syr reconcile --all", "started": "2026-01-01T00:00:00"}))
        project.write("syr/answers/items-2.1.md", "Q0y\n")
        head = project.head()
        assert project.syr("answers", "items-2.1") == 1
        assert "SYRA.R214" in capsys.readouterr().err
        assert project.head() == head and not project.path("syr/rulings.yaml").exists()
        assert [p.name for p in project.calls.iterdir()] == ["lock"]
    finally:
        other.kill()
        other.wait()
    assert project.syr("answers", "items-2.1") == 0  # the process no longer runs: its lock taken over
    summary = (project.calls / "answers" / "items-2.1" / "summary.md").read_text()
    assert f"Lock taken over: {lock} named process {other.pid}" in summary
    assert not lock.exists()  # released at the exit
