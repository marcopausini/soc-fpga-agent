"""Run configuration of the tools (ADA.R9, ADA.R10): every project value is read from the configuration.

Provenance: the trial's `runconfig.py`, ported. The validation of the configuration against its schema (ADA.R11) and
`archdef config --check` are part 2.
"""
from pathlib import Path

import yaml

MISSING = object()


class ConfigError(SystemExit):
    pass


def load(p):
    if p is None:
        return {"_dir": Path.cwd()}
    p = Path(p)
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(cfg, dict):
        raise ConfigError(f"configuration {p}: not a mapping")
    cfg["_dir"] = p.resolve().parent
    cfg["_file"] = str(p)
    return cfg


def get(cfg, dotted, default=MISSING):
    cur = cfg
    for k in dotted.split("."):
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            if default is MISSING:
                raise ConfigError(f"configuration {cfg.get('_file', '(none)')}: no value at '{dotted}'")
            return default
    return cur


def path(cfg, dotted, default=MISSING):
    v = get(cfg, dotted, default)
    if v is None:
        return None
    p = Path(str(v)).expanduser()
    return p if p.is_absolute() else (Path(cfg.get("_dir", Path.cwd())) / p)
