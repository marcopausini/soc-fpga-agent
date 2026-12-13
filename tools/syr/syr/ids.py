"""Identifiers of new items (SYRA.R4): six characters from A-Z and 2-9, drawn by a pseudo-random generator seeded
with the run's seed, unused in the product-tree file, every chapter graph and every border build of the project,
and kept for the same key across reruns through the keymap. An identifier encodes no kind, place or order."""
import random
from pathlib import Path

from syr.common import load_yaml

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ23456789"


def _ids_of(path):
    try:
        d = load_yaml(path)
    except Exception:  # noqa: BLE001
        return set()
    if not isinstance(d, dict):
        return set()
    out = {str(i.get("id")) for i in d.get("items") or [] if isinstance(i, dict) and i.get("id")}
    if path.name == "keymap.yaml":
        out |= {str(v) for v in d.values()}
    if path.name == "run.json" and isinstance(d.get("keymap"), dict):
        out |= {str(v) for v in d["keymap"].values()}
    return out


def used_ids(cfg, ws):
    """Identifiers used in the project (and under `--out`): the product-tree file, every chapter graph and keymap,
    every border build."""
    roots = [ws.project] + ([ws.out] if ws.out else [])
    used = set()
    for root in roots:
        files = [root / cfg["tree"]]
        files += sorted((root / "syr" / "graph").glob("*.yaml"))
        files += sorted((root / "syr" / "graph").glob("*/keymap.yaml"))
        files += sorted((root / "syr" / "border" / "compare").glob("*/product-tree.yaml"))
        files += sorted((root / "syr" / "border" / "compare").glob("*/run.json"))
        for f in files:
            if f.is_file():
                used |= _ids_of(f)
    return used


class Drawer:
    def __init__(self, seed, used, salt=""):
        self.rng = random.Random(f"{seed}{salt}")
        self.used = set(used)

    def draw(self):
        while True:
            i = "".join(self.rng.choice(ALPHABET) for _ in range(6))
            if i not in self.used:
                self.used.add(i)
                return i


def assign(keymap, keys, drawer):
    """Give each key without an identifier a new one, in the order of `keys`; keep the others."""
    drawer.used |= set(keymap.values())
    for k in keys:
        if k not in keymap:
            keymap[k] = drawer.draw()
    return keymap


def load_keymap(path):
    p = Path(path)
    if not p.is_file():
        return {}
    d = load_yaml(p) or {}
    return {str(k): str(v) for k, v in d.items()}
