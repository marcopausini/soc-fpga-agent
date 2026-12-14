"""Fixtures of level L1 (evaluation §3): the made-up project of `fixtures/project/`, copied for each test into a
temporary folder and made a Git repository, and a fake `claude` executable. No project content (SYRA.R57): the
source, issues, product tree, areas and earlier outputs are invented for the tests; the system of interest is
"the DUT".

The project (`fixtures/project/`), as the fixture list of evaluation §3 states it:
- `sources/spec.html`: four chapters; a requirement table (section 3.2) with live rows, a withdrawn row
  (DUT-IF-07), a row citing one section (DUT-IF-01), a row citing two sections of one area (DUT-IF-02), a row citing
  sections of two areas (DUT-IF-03), a row citing only a stub section (DUT-DBG-04), a row holding TBD (DUT-PWR-05),
  a row citing a lettered section `2.1a` the section map lacks (DUT-IF-06); a parameters index (3.1); an
  open-issue table (3.3) with an open row naming a row (OI-1), one naming a section a live row cites (OI-2), one
  whose number a live row's source cell names (OI-3), one naming a section in which live rows lie (OI-4), one
  naming only a parameter's name (OI-5), an open row naming nothing (OI-6) and a closed row (OI-7); a parent section
  with passages of its own and two subsections (2, 2.1, 2.2); a section of table rows no row cites (3.3) and ones a
  row cites or names (3.1, 3.2); section 0 (front matter) and chapter headers with their heading only (1, 3); one
  stub section (1.2); cross-references (2.2, 4.2); a third chapter holding only rows of the configured tables (3);
  two equal passages (4.2);
- `syr/stated/passages.yaml`, `syr/stated/graph.yaml`: an existing passage index and flat graph to adopt (earlier
  form), the index with one passage edited (2.2), one added in the source (4.1), one removed (4.1), and the graph
  with items of basis `sentence-child`;
- `syr/tree/`: a product tree with two external items, an interface with an external end and a note, two developed
  elements (one with a note), an element `DRAFTE` with `status: draft` and owner `SYR`; guide lists;
  `syr/areas/areas.yaml`: the functional-area file; two issues files, `syr/issues.md` (the file new issues go to,
  ISS-6 to ISS-12) and `syr/reference/earlier-issues.md` (ISS-1 to ISS-5, ISS-4 and ISS-5 open);
- earlier outputs: the flat import graph and a pilot tree to replace (`earlier.replace`); two files of answered
  findings (`syr/pilot/3.1/`, `syr/pilot/3.2/`), one finding raised on a sentence child, with their answers files
  (`syr/answers/pilot*-answers.md`), the second's rule taking the recommendation of a question left unanswered;
  a rulings file of earlier gates (`syr/pilot/rulings.yaml`); a graph file of an earlier method for chapter 3
  (`syr/graph/3.yaml`), its two open issues on items anchored in 3.1 and 3.2; an architecture-definition graph of
  another schema in `syr/graph/` (`architecture.yaml`), in `namespace`, not in the `graph` list;
- `syr/config.yaml`: the configuration naming them, its call-records folder `../calls` outside the project.

`project` (the fixture): the copy at `<tmp>/project`, a Git repository with branches `main` and `run`, `run`
checked out; `main` holds one commit more, which adds ISS-13 to the file new issues go to (the base branch's issue
of TC-42). Git is isolated from the user's configuration.

`fake_claude`: puts `fixtures/bin/claude` first on `PATH` and gives its scenario and log (adapter tests).

A part of the build adds its fixtures in a subfolder of its own under `fixtures/`.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from syr import cli
from syr.common import dump_yaml

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROJECT = FIXTURES / "project"
BIN = FIXTURES / "bin"
GIT_ENV = {"GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
           "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch, tmp_path_factory):
    """Git without the user's or the system's configuration, with a fixed identity."""
    home = tmp_path_factory.mktemp("home")
    (home / ".gitconfig").write_text("[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    for k, v in GIT_ENV.items():
        monkeypatch.setenv(k, v)


def git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


class Project:
    """The made-up project of a test: paths, files, Git and the `syr` command."""

    def __init__(self, root, calls):
        self.root, self.calls = root, calls

    # files
    def path(self, rel):
        return self.root / rel

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def yaml(self, rel):
        return yaml.safe_load(self.read(rel))

    def write_yaml(self, rel, data):
        return self.write(rel, dump_yaml(data))

    @property
    def config(self):
        return self.yaml("syr/config.yaml")

    def set_config(self, cfg):
        self.write_yaml("syr/config.yaml", cfg)

    def edit_config(self, fn):
        c = self.config
        fn(c)
        self.set_config(c)
        return c

    # git
    def git(self, *args):
        return git(self.root, *args)

    def commit_all(self, message="test change"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def head(self):
        return self.git("rev-parse", "HEAD").strip()

    # the command
    def syr(self, *argv, out=None, backends=None):
        """Run `syr <argv> --project <project> [--out <out>]` in process; returns the exit status."""
        args = [*map(str, argv), "--project", str(self.root)]
        if out is not None:
            args += ["--out", str(out)]
        return cli.main(args, backends=backends)

    def store(self, out=None):
        """A store with the configuration loaded (as a command does at its start)."""
        from syr.config import load
        from syr.store import Store
        s = Store(self.root, out)
        s.cfg = load(s, "test")
        return s


def make_project(base):
    root = base / "project"
    shutil.copytree(PROJECT, root)
    calls = base / "calls"
    calls.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "made-up project")
    git(root, "branch", "run")
    p = root / "syr" / "issues.md"
    p.write_text(p.read_text(encoding="utf-8") + "| ISS-13 | Is the debug port documented? | border call | project authority | open | |\n",
                 encoding="utf-8")
    git(root, "commit", "-q", "-am", "ISS-13 on main only")
    git(root, "checkout", "-q", "run")
    return Project(root, calls)


@pytest.fixture
def project(tmp_path):
    return make_project(tmp_path)


class FakeClaude:
    def __init__(self, folder):
        self.scenario = folder / "scenario.json"
        self.log = folder / "calls.jsonl"
        self.set([])

    def set(self, responses):
        self.scenario.write_text(json.dumps(responses), encoding="utf-8")
        n = Path(str(self.scenario) + ".n")
        if n.exists():
            n.unlink()

    def calls(self):
        if not self.log.is_file():
            return []
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines() if x.strip()]


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    folder = tmp_path / "fake-claude"
    folder.mkdir()
    fc = FakeClaude(folder)
    monkeypatch.setenv("PATH", str(BIN) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("SYR_FAKE_CLAUDE", str(fc.scenario))
    monkeypatch.setenv("SYR_FAKE_CLAUDE_LOG", str(fc.log))
    assert shutil.which("claude") == str(BIN / "claude")
    return fc


def yaml_reply(data):
    """The text of a reply holding one fenced YAML block."""
    return "```yaml\n" + dump_yaml(data) + "```\n"


sys.path.insert(0, str(Path(__file__).resolve().parent))
