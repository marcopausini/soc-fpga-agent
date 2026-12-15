"""Git of a project run (ADA.R95, ADA.R96): the driver creates, switches, merges, pushes or tags no branch.

  require_branch(cfg, command)   exit 1 before any call where the project is not on `git.branch`, or has uncommitted
                                 changes in a path the command writes (ADA.R96)
  commit(cfg, paths, event, trailer)  one commit of the files of one driver event, with its trailer (ADA.R95)
"""
import subprocess

from archdef.common import Refused


def git(root, *args, check=False):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if check and r.returncode:
        raise Refused(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r


def require_branch(cfg, command):
    root = cfg.project
    b = git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if b != cfg["git"]["branch"]:
        raise Refused(f"project run on branch {b!r}, not the configured run branch {cfg['git']['branch']!r} (ADA.R96)")
    from archdef.layout import Layout
    lay = Layout(cfg)
    own = tuple(d + "/" for d in lay.own_folders())
    graphs = set(lay.graphs())
    dirty = [ln[3:] for ln in git(root, "status", "--porcelain", "--untracked-files=all").stdout.splitlines()
             if ln[3:].startswith(own) or ln[3:] in graphs]
    if dirty and (other_level_holds(cfg) or other_level_running(cfg, command)):
        dirty = []                            # files the other level writes under the lock of ADA.R120
    if dirty:
        raise Refused("uncommitted changes in paths the command writes (ADA.R96): " + ", ".join(sorted(dirty)))


def other_level_holds(cfg):
    """True where another command holds the lock of the thread's level files (ADA.R120, ADA.R96)."""
    import fcntl
    from pathlib import Path
    p = Path(cfg.calls_dir()) / f"{cfg.thread}-levels.lock"
    if not p.is_file():
        return False
    with open(p, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def other_level_running(cfg, command):
    """For `run pl` and `run ps`: True where the other level's last run folder is not complete (the two levels started
    together write the same files, each under the lock of ADA.R120, ADA.R96)."""
    import json
    from pathlib import Path
    other = {"run-pl": "run-ps", "run-ps": "run-pl"}.get(command)
    if not other:
        return False
    runs = sorted(Path(cfg.calls_dir()).glob(f"{cfg.thread}-{other}-*/run.json"),
                  key=lambda p: int(p.parent.name.rsplit("-", 1)[1]) if p.parent.name.rsplit("-", 1)[1].isdigit() else 0)
    return bool(runs) and not json.loads(runs[-1].read_text()).get("complete")


def commit(cfg, rels, event, trailer):
    root = cfg.project
    rels = sorted(set(rels))
    if not rels:
        return None
    git(root, "add", "--", *rels, check=True)
    if git(root, "diff", "--cached", "--quiet", "--", *rels).returncode == 0:
        return None                                    # the event changed no file (rewritten with the same bytes)
    msg = f"[archdef] {event}\n\n" + "\n".join(f"{k}: {v}" for k, v in trailer.items()) + "\n"
    git(root, "commit", "-q", "-m", msg, "--", *rels, check=True)
    return git(root, "rev-parse", "HEAD").stdout.strip()
