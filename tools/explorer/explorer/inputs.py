"""The inputs of the explorer (specification §2) and the traced reading of them (EXP.R1).

The explorer reads the files that an inputs file names, and nothing else (EXP.R1): every read goes through `Reader`,
which records the path, its role among the inputs of §2 and its SHA-256; the generation report lists them. The
inputs file is written by the capability that runs the explorer (`archdef gate`) or by hand; its paths are relative
to its own folder. Keys, each the input of specification §2 named beside it:

  thread: <name>                 the thread, for the heading
  gate: G1 | G2                  the gate of the page; omitted for a page of exploration only
  levels: [system] | [pl, ps]    the levels the gate approves
  tree: <file>                   product tree (approved product-tree file)
  tree_additions: [<file>]       product-tree additions (`<thread>-tree.yaml`): items added or fields added by id
  graphs: [<file>]               graph files of the levels, in any of the forms that `model` reads
  passages: [<file>]             passage records of the source (`passages:`)
  design_statements: <file>      design-statement ledger: one outcome per passage record
  doubts: <file>                 doubts file of the gate
  answers: <file>                answers file of this gate, verbatim
  earlier_answers: [<file>]      answers files of earlier gates
  ledgers: [<file>]              ledgers of applied answers of earlier gates
  proposals: [<file>]            at G1, the requests of proposals (`requests/<unit>.yaml`)
  proposals_answers: <file>      at G1, the answers file of the proposals
  rulings: [<file>]              rulings passed to a level (`rulings/<level>.yaml`)
  checks: <file>                 check outputs (`check/failures.yaml`)
  sample: <file>                 sampled sections of the gate (`gate/<gate>-sample.yaml`)
  specs: [{spec: <file>, trace: <file>}]   module specifications and their trace files
  layout: <file>                 layout file of the block diagram (presentation only)
  bound: {full_form, words, major_words, groups, class_threshold}   the load bound and class threshold set for
                                 the run (specification §4.2, §4.3); defaults 20, 6000, 250, 7, 50
  id_form: <regex>               the form of a generated identifier, to find unresolved ones (default: six
                                 characters of A-Z and 0-9 with a letter and a digit)
"""
import hashlib
from pathlib import Path

import yaml

LIST_KEYS = ("tree_additions", "graphs", "passages", "earlier_answers", "ledgers", "proposals", "rulings", "specs")
FILE_KEYS = ("tree", "design_statements", "doubts", "answers", "proposals_answers", "checks", "sample", "layout")
BOUND = {"full_form": 20, "words": 6000, "major_words": 250, "groups": 7, "class_threshold": 50}
ID_FORM = r"(?=[A-Z0-9]*[0-9])(?=[A-Z0-9]*[A-Z])[A-Z0-9]{6}"


class InputError(Exception):
    pass


class Reader:
    """Reads the input files and records each read: (role, path, sha256)."""

    def __init__(self):
        self.reads = []

    def _note(self, path, role, data):
        self.reads.append({"role": role, "path": str(path), "sha256": hashlib.sha256(data).hexdigest()})

    def text(self, path, role):
        p = Path(path)
        if not p.is_file():
            raise InputError(f"{role}: {p} is not a file")
        data = p.read_bytes()
        self._note(p, role, data)
        return data.decode("utf-8")

    def yaml(self, path, role):
        t = self.text(path, role)
        try:
            return yaml.safe_load(t) or {}
        except yaml.YAMLError as e:
            raise InputError(f"{role}: {path} is not YAML: {e}") from e


class Inputs:
    """The inputs file read: the paths resolved against its folder."""

    def __init__(self, path, reader):
        self.path = Path(path).resolve()
        raw = reader.yaml(self.path, "inputs file")
        if not isinstance(raw, dict):
            raise InputError(f"inputs file {path}: not a mapping")
        base = self.path.parent
        known = set(LIST_KEYS) | set(FILE_KEYS) | {"thread", "gate", "levels", "bound", "id_form", "title"}
        extra = sorted(set(raw) - known)
        if extra:
            raise InputError(f"inputs file {path}: unknown keys {extra}")
        self.thread = str(raw.get("thread") or "")
        self.title = raw.get("title")
        self.gate = str(raw["gate"]).upper() if raw.get("gate") else None
        lv = raw.get("levels") or (["system"] if self.gate == "G1" else ["pl", "ps"] if self.gate == "G2" else [])
        self.levels = [lv] if isinstance(lv, str) else list(lv)
        self.bound = dict(BOUND, **(raw.get("bound") or {}))
        self.id_form = raw.get("id_form") or ID_FORM
        for k in FILE_KEYS:
            setattr(self, k, (base / raw[k]) if raw.get(k) else None)
        for k in LIST_KEYS:
            v = raw.get(k) or []
            if k == "specs":
                setattr(self, k, [{"spec": base / s["spec"], "trace": (base / s["trace"]) if s.get("trace") else None}
                                  for s in v])
            else:
                setattr(self, k, [base / x for x in ([v] if isinstance(v, str) else v)])
        if not self.tree:
            raise InputError(f"inputs file {path}: no product tree (key tree)")

    def files(self):
        """Every file the inputs file names, with its role."""
        out = [("inputs file", self.path)]
        for k in FILE_KEYS:
            if getattr(self, k):
                out.append((k, getattr(self, k)))
        for k in LIST_KEYS:
            for x in getattr(self, k):
                if k == "specs":
                    out.append(("spec", x["spec"]))
                    if x["trace"]:
                        out.append(("spec trace", x["trace"]))
                else:
                    out.append((k, x))
        return out
