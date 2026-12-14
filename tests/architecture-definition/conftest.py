"""Fixtures of the tests of the architecture-definition package (evaluation 3). The made-up project is
`fixtures/clean/` (a widget card, no project content: ADA.R99); each test works on a copy in a temporary folder.

`Fx` holds the documents of the fixture by key, mutates them and runs the checks on them, as `archdef check` does.
"""
import copy
import shutil
from pathlib import Path

import pytest
import yaml

from archdef.checks import runner
from archdef.common import dump_yaml

CLEAN = Path(__file__).resolve().parent / "fixtures" / "clean"
GRAPHS = {"system": "syr/graph/widget-system.yaml", "pl": "syr/graph/widget-pl.yaml", "ps": "syr/graph/widget-ps.yaml"}
FILES = dict(GRAPHS, tree="syr/graph/widget-tree.yaml", spec="specs/tone/spec.yaml", trace="specs/tone/spec.trace.yaml",
             doubts="architecture/widget/gate/g1-doubts.yaml", pieces="placement/pieces.yaml",
             ledger="ledgers/design-statements.yaml", applied="ledgers/applied-g1.yaml", passages="syr/passages.yaml",
             rulings="syr/rulings.yaml", outcomes="ledgers/placed-outcomes.yaml")


class Fx:
    def __init__(self, root):
        self.root = Path(root)
        self.d = {k: yaml.safe_load((self.root / f).read_text(encoding="utf-8")) for k, f in FILES.items()}

    def item(self, id_):
        for k in ("system", "pl", "ps"):
            for i in self.d[k]["items"]:
                if i["id"] == id_:
                    return i
        raise KeyError(id_)

    def node(self, id_):
        return next(i for i in self.d["tree"]["items"] if i["id"] == id_)

    def add(self, level, item):
        self.d[level]["items"].append(item)
        return item

    def save(self):
        for k, f in FILES.items():
            (self.root / f).write_text(dump_yaml(self.d[k]), encoding="utf-8")

    def check(self, **kw):
        self.save()
        r = self.root
        args = dict(tree=r / FILES["tree"], regs=r, passages=r / FILES["passages"], spec=r / FILES["spec"],
                    spec_trace=r / FILES["trace"], spec_schema=None, views=r / "architecture/widget/views",
                    selection=r / FILES["pieces"], doubts=r / FILES["doubts"], ledger=r / FILES["ledger"],
                    passage_ids=[p["id"] for p in self.d["passages"]["passages"]],
                    ruling_ids=[x["id"] for x in self.d["rulings"]["rulings"]], applied=[r / FILES["applied"]],
                    markdown=r / "architecture")
        args.update(kw)
        return runner.run([r / FILES[k] for k in ("system", "pl", "ps")], **args)


def failing_rules(rep):
    return sorted(n for n, v in rep.rules.items() if v and v["failed"])


@pytest.fixture
def fx(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(CLEAN, root)
    return Fx(root)
