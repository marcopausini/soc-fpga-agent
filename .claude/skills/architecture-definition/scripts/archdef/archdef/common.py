"""Shared helpers: the exit statuses of ADA.R16, the stops, deterministic YAML and JSON, hashes, text helpers.

Provenance: the conventions of `.claude/skills/requirements-engineer/scripts/syr/syr/common.py` (exit statuses as constants, `Stop` with its code,
deterministic YAML with keys in the order given and no line folding), written for this package; no code of the trial.
"""
import hashlib
import json
import re
from pathlib import Path

import yaml

OK, ERROR, CHECKS, CALL = 0, 1, 2, 4  # exit statuses of ADA.R16
PKG = Path(__file__).resolve().parent
LEVELS = ("system", "pl", "ps")  # from the highest level down (AD §7 `level`)


class Stop(Exception):
    """A stop of a command, with its exit status (ADA.R16)."""
    code = ERROR


class Refused(Stop):
    """Exit 1: an error, a refused input, a refused write (ADA.R4, ADA.R5)."""
    code = ERROR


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
    """Deterministic YAML: keys in the order given, no line folding (ADA.R6)."""
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096, default_flow_style=False)


def dump_json(data):
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_text(s):
    return sha256_bytes(s.encode("utf-8"))


def item_hash(item):
    """SHA-256 of an item's canonical form (keys sorted), the first 12 digits: what a link records of its target when it
    is used, so that a later change of the target is found (AD §10; ADA.R55)."""
    return sha256_text(json.dumps(item, sort_keys=True, ensure_ascii=False))[:12]


def collapse(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def blank(v):
    """True for None, an empty or blank string, and a list or mapping whose members are all blank."""
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, dict)):
        return not v or all(blank(x) for x in (v.values() if isinstance(v, dict) else v))
    return False


def level_rank(level):
    """0 for `system`, the highest level; 1 for `pl`; 2 for `ps` (AD §7 `level`: an issue takes the highest)."""
    return LEVELS.index(level or "system")


def uniq(xs):
    return list(dict.fromkeys(x for x in xs if x is not None))


def write_atomic(path, text):
    """Writes a file whole or not at all: a temporary file in the same folder, then renamed over the path. A reader in
    another thread or process (the PL and PS levels running together, ADA.R120) sees the old file or the new one, never
    a part of it."""
    import os
    import tempfile
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

