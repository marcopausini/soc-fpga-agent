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
    th = cfg.thread
    dirty = [ln[3:] for ln in git(root, "status", "--porcelain").stdout.splitlines()
             if ln[3:].startswith((f"architecture/{th}/", f"syr/graph/{th}-"))]
    if dirty:
        raise Refused("uncommitted changes in paths the command writes (ADA.R96): " + ", ".join(sorted(dirty)))


def commit(cfg, rels, event, trailer):
    root = cfg.project
    rels = sorted(set(rels))
    if not rels:
        return None
    git(root, "add", "--", *rels, check=True)
    msg = f"[archdef] {event}\n\n" + "\n".join(f"{k}: {v}" for k, v in trailer.items()) + "\n"
    git(root, "commit", "-q", "-m", msg, "--", *rels, check=True)
    return git(root, "rev-parse", "HEAD").stdout.strip()
