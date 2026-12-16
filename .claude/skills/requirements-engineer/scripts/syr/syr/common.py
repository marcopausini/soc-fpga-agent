"""Shared helpers: the exit statuses of SYRA.R18, the stops, deterministic YAML and JSON, hashes, text helpers.

Provenance: `common.py` at tag `wi-019-final`, kept; the section helpers of the chapter run removed.
"""
import hashlib
import json
import re
from pathlib import Path

import yaml

OK, ERROR, CHECKS, BOUND, CALL = 0, 1, 2, 3, 4  # exit statuses of SYRA.R18
PKG = Path(__file__).resolve().parent
TOOL = PKG.parent  # .claude/skills/requirements-engineer/scripts/syr, the `uv` project


class Stop(Exception):
    """A stop of a command, with its exit status (SYRA.R18) and its evidence."""
    code = ERROR

    def __init__(self, message, evidence=None):
        super().__init__(message)
        self.evidence = list(evidence or [])


class Refused(Stop):
    """Exit 1: an error, a refused input or configuration, a guard."""
    code = ERROR


class BoundStop(Stop):
    """Exit 3: stopped at a bound (SYRA.R13, SYRA.R14)."""
    code = BOUND


class CallStop(Stop):
    """Exit 4: stopped on a failed or cut call (SYRA.R15, SYRA.R190)."""
    code = CALL


class _DupLoader(yaml.SafeLoader):
    """Safe loader that records every mapping key given twice (areas.mapped needs it), section numbers as strings."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            if isinstance(key_node, yaml.ScalarNode) and key_node.tag in ("tag:yaml.org,2002:int", "tag:yaml.org,2002:float"):
                key_node.tag = "tag:yaml.org,2002:str"  # a section number stays as written
            k = self.construct_object(key_node, deep=deep)
            try:
                if k in seen:
                    self.duplicates.append((str(k), key_node.start_mark.line + 1))
                seen.add(k)
            except TypeError:
                pass
        return super().construct_mapping(node, deep=deep)


def load_yaml_dups(text):
    """-> (data, [(key, line)]) with every key given twice in a mapping."""
    loader = _DupLoader(text)
    loader.duplicates = []
    try:
        data = loader.get_single_data()
    finally:
        loader.dispose()
    return data, loader.duplicates


def load_yaml(path_or_text, text=False):
    raw = path_or_text if text else Path(path_or_text).read_text(encoding="utf-8")
    return yaml.safe_load(raw)


class _Dumper(yaml.SafeDumper):
    pass


def _str_rep(dumper, data):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_rep)


def dump_yaml(data):
    """Deterministic YAML: keys in the order given, no line folding (SYRA.R98)."""
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096, default_flow_style=False)


def dump_json(data):
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def write(path, text):
    """Write a file outside the project tree (run folders). Project files go through `store.Store`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_text(s):
    return sha256_bytes(s.encode("utf-8"))


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def collapse(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def sort_key(section):
    """Order of section numbers: numeric parts as numbers, other parts after them."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in str(section).split(".")]


def norm_name(s):
    """Case, spacing, `_` and `-` aside (areas.name)."""
    return re.sub(r"[\s_\-]+", " ", str(s).strip().lower())


def is_within(path, folder):
    """True when `path` is `folder` or lies under it (both resolved)."""
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
        return True
    except ValueError:
        return False
