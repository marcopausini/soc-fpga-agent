"""The fixture project of evaluation §3.1, made up (`fixtures/project/`), loaded into memory so that a test can change
one document and check it (`Fx`), and the helpers the tests share."""
import copy
import json
import shutil
from pathlib import Path

import pytest

from archdef.checks import run as CR
from archdef.common import load_yaml
from archdef.model import Model


def pytest_configure(config):
    """A base temporary folder of this run alone. pytest's default, `/tmp/pytest-of-<user>/pytest-<n>`, keeps the last
    three runs of the user and removes older ones when a run starts: a test session started meanwhile from another
    working tree (another build, another work item) removed the folders of a run still going, and a test failed at a
    random point. Not where `--basetemp` is given."""
    if not config.option.basetemp and not hasattr(config, "workerinput"):
        import tempfile
        config.option.basetemp = tempfile.mkdtemp(prefix="archdef-tests-")

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures" / "project"
TH = "widget"
LEVELS = ("system", "pl", "ps")
MODULES = ("gain", "tone")
VIEW_NAMES = ("pl-structure.md", "clocks-resets.md", "modes-states.md", "budgets.md")


def _walk_input(doc):
    for a in doc.get("areas") or []:
        for r in a.get("rows") or []:
            yield r
            stack = list(r.get("tree") or [])
            while stack:
                n = stack.pop(0)
                yield n
                stack += list(n.get("children") or [])
        yield from a.get("proposals") or []
    yield from doc.get("issues") or []
    yield from doc.get("parameters") or []


class Fx:
    """The documents of the fixture in memory: change one, then `inputs(tmp)` gives the checker's inputs."""

    def __init__(self):
        self.cfg = load_yaml(FIX / "architecture/config.yaml")
        self.graphs = {lv: load_yaml(FIX / f"syr/graph/{TH}-{lv}.yaml") for lv in LEVELS}
        self.input = load_yaml(FIX / f"architecture/{TH}/inputs/requirements.yaml")
        self.tree = load_yaml(FIX / "syr/product-tree.yaml")
        self.adds = load_yaml(FIX / f"syr/graph/{TH}-tree.yaml")
        self.specs = {k: (load_yaml(FIX / f"spec/{k}/spec.yaml"), load_yaml(FIX / f"spec/{k}/spec.trace.yaml"))
                      for k in MODULES}
        self.plm = json.loads((FIX / "plm/spec.schema.json").read_text(encoding="utf-8"))
        self.views = {v: (FIX / f"architecture/{TH}/views/{v}").read_text(encoding="utf-8") for v in VIEW_NAMES}
        self.doubts = load_yaml(FIX / f"architecture/{TH}/gate/g1-doubts.yaml")
        self.statements = load_yaml(FIX / f"architecture/{TH}/ledgers/design-statements.yaml")
        self.pieces = load_yaml(FIX / f"architecture/{TH}/placement/pieces.yaml")
        self.applied = [load_yaml(FIX / f"architecture/{TH}/ledgers/applied-g1.yaml")]
        self.hand = {}

    # ---- lookups of a document to change
    def item(self, iid):
        for lv in LEVELS:
            for it in self.graphs[lv].get("items") or []:
                if it.get("id") == iid:
                    return it
        for it in (self.adds.get("items") or []) + (self.tree.get("items") or []):
            if it.get("id") == iid:
                return it
        for it in _walk_input(self.input):
            if it.get("id") == iid:
                return it
        raise KeyError(iid)

    def fields(self, iid):
        return self.adds.setdefault("fields", {}).setdefault(iid, {})

    def step(self, flow, sid):
        return next(s for s in self.item(flow)["steps"] if s.get("id") == sid)

    def add(self, level, item):
        self.graphs[level]["items"].append(item)

    def spec(self, key):
        return self.specs[key][0]

    def trace(self, key):
        return self.specs[key][1]

    def model(self):
        return Model.from_docs(graphs=[(f"{TH}-{lv}.yaml", copy.deepcopy(self.graphs[lv])) for lv in LEVELS],
                               inputs=[("requirements.yaml", copy.deepcopy(self.input))],
                               tree=copy.deepcopy(self.tree), additions=[copy.deepcopy(self.adds)])

    def inputs(self, tmp):
        tmp = Path(tmp)
        views = tmp / "views"
        if views.exists():
            shutil.rmtree(views)
        views.mkdir(parents=True)
        for name, text in self.views.items():
            (views / name).write_text(text, encoding="utf-8")
        hand = tmp / "hand"
        hand.mkdir(exist_ok=True)
        for name, text in self.hand.items():
            (hand / name).write_text(text, encoding="utf-8")
        return CR.Inputs(model=self.model(), regs_root=FIX,
                         specs=[(f"spec/{k}/spec.yaml", copy.deepcopy(s), copy.deepcopy(t))
                                for k, (s, t) in self.specs.items()],
                         plm_schema=self.plm, views_dir=views, doubts=[("g1-doubts.yaml", copy.deepcopy(self.doubts))],
                         statements=copy.deepcopy(self.statements), pieces=copy.deepcopy(self.pieces),
                         applied=copy.deepcopy(self.applied), hand_dirs=[hand])

    def run(self, tmp):
        return CR.run(self.inputs(tmp))


@pytest.fixture
def fx():
    return Fx()


@pytest.fixture
def project(tmp_path):
    """A copy of the fixture project in a temporary folder (for the commands that write)."""
    dst = tmp_path / "project"
    shutil.copytree(FIX, dst)
    return dst
