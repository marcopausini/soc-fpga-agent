"""Git of a project run (specification §3.8): the guard (SYRA.R188), one commit per driver event (SYRA.R213) with
its trailer (SYRA.R165), the base branch read (SYRA.R183, SYRA.R221), and SYRA.R100's test of the call-records
folder.

SYRA.R166: nothing here creates, switches, merges, pushes or tags a branch; the only writing Git commands are
`git add` and `git commit` of the event's own paths.
"""
import subprocess
from pathlib import Path

from syr.common import PKG, Refused, sha256_file


def git(cwd, *args, check=False, binary=False):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=not binary)
    if check and r.returncode:
        err = r.stderr.decode(errors="replace") if binary else r.stderr
        raise Refused(f"git {' '.join(args)}: {err.strip()}")
    return r


def is_work_tree(path):
    """True when `path` lies in a Git work tree."""
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    r = git(p, "rev-parse", "--is-inside-work-tree")
    return r.returncode == 0 and r.stdout.strip() == "true"


def top(path):
    """The root of the Git work tree that holds `path`, or None."""
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    r = git(p, "rev-parse", "--show-toplevel")
    return Path(r.stdout.strip()).resolve() if r.returncode == 0 else None


def branch(project):
    r = git(project, "symbolic-ref", "--quiet", "--short", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else None


def show(project, rev, rel):
    """The bytes of `rel` at revision `rev`, or None where it is absent there."""
    r = git(project, "show", f"{rev}:{rel}", binary=True)
    return r.stdout if r.returncode == 0 else None


def ls_tree(project, rev, prefix=None):
    """The file paths at revision `rev` ([] where the revision is unknown)."""
    args = ["ls-tree", "-r", "--name-only", rev] + (["--", prefix] if prefix else [])
    r = git(project, *args)
    return r.stdout.splitlines() if r.returncode == 0 else []


def heads(project):
    """Every local and remote-tracking branch: [(name, commit)]."""
    r = git(project, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads", "refs/remotes")
    out = []
    for line in r.stdout.splitlines():
        name, sha = line.rsplit(" ", 1)
        if not name.endswith("/HEAD"):
            out.append((name, sha))
    return out


def commits(project):
    """Every commit of every local and remote-tracking branch."""
    r = git(project, "rev-list", "--branches", "--remotes")
    return r.stdout.split() if r.returncode == 0 else []


def changed_paths(project):
    """The paths with uncommitted changes (staged, unstaged or untracked), relative to the work-tree root."""
    r = git(project, "status", "--porcelain=v1", "-z", "--untracked-files=all", check=True)
    out, parts, i = [], r.stdout.split("\0"), 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if not e:
            continue
        code, path = e[:2], e[3:]
        out.append(path)
        if code[0] in "RC":  # a rename names its source next
            out.append(parts[i])
            i += 1
    return out


# ------------------------------------------------------------------ SYRA.R100


def calls_inside(project, calls_dir, out=None):
    """SYRA.R100 and AC-14: a reason why the call-records folder may not be used, or None. It may not lie in the
    Git work tree of the project, in the project folder, nor under `--out` (SYRA.R97: no call record there)."""
    calls_dir = Path(calls_dir).resolve()
    t = top(Path(project))
    for where, root in (("the Git work tree of the project", t), ("the project folder", Path(project).resolve()),
                        ("the --out folder", Path(out).resolve() if out else None)):
        if root is None:
            continue
        try:
            calls_dir.relative_to(root)
            return f"the call-records folder {calls_dir} lies inside {where} ({root}) (SYRA.R100)"
        except ValueError:
            pass
    return None


# ------------------------------------------------------------------ SYRA.R188


def _under(path, prefixes):
    return any(path == p or (p.endswith("/") and path.startswith(p)) for p in prefixes)


def guard(project, cfg, writes, answers_file=None):
    """SYRA.R188, in a project run only (the caller does not call it under `--out`): exit 1 before any call or write
    when the branch is not `git.branch`, or the work tree holds uncommitted changes in a path the command writes
    (`writes`: paths, a prefix ending with `/` standing for a folder), or in `syr/answers/` other than the answers
    file the command applies."""
    project = Path(project).resolve()
    t = top(project)
    if t is None:
        raise Refused(f"project {project} is no Git work tree: a project run needs one (SYRA.R188); use --out for an evaluation run")
    want = cfg["git"]["branch"]
    have = branch(project)
    if have != want:
        raise Refused(f"the project is on branch {have!r}, the configured `git.branch` is {want!r} (SYRA.R188); nothing written",
                      [f"branch {have}", f"git.branch {want}"])
    rel_project = project.relative_to(t).as_posix()
    pre = "" if rel_project in ("", ".") else rel_project + "/"
    bad = []
    for p in changed_paths(project):
        if pre and not p.startswith(pre):
            continue
        rel = p[len(pre):]
        if rel.startswith("syr/answers/"):
            if rel != answers_file:
                bad.append(rel)
        elif _under(rel, writes):
            bad.append(rel)
    if bad:
        raise Refused("uncommitted changes in paths the command writes (SYRA.R188); nothing written: " + ", ".join(sorted(bad)),
                      [f"uncommitted {b}" for b in sorted(bad)])


# ------------------------------------------------------------------ SYRA.R213, SYRA.R165


def driver_revision():
    """The Git revision of the driver (`soc-fpga-agent`), `+changes` when its package has uncommitted changes."""
    r = git(PKG, "rev-parse", "HEAD")
    if r.returncode:
        return "unknown"
    rev = r.stdout.strip()
    d = git(PKG, "status", "--porcelain", "--", ".")
    return rev + ("+changes" if d.stdout.strip() else "")


def prompt_hashes():
    """{prompt file: SHA-256} of every prompt of the package (SYRA.R58), in name order."""
    d = PKG / "prompts"
    if not d.is_dir():
        return {}
    return {p.relative_to(d).as_posix(): sha256_file(p) for p in sorted(d.rglob("*")) if p.is_file()}


def trailer(run_id, seed, tokens, run_folder, cfg, calls=None):
    """The trailer lines of SYRA.R165: run id, driver revision, the SHA-256 of each prompt, model, effort, seed, the
    summed tokens of the event's calls, the run folder. `calls` are the usage entries of the event's calls; the
    model and effort are theirs, else the configured ones of every call kind."""
    lines = [f"Syr-Run: {run_id}", f"Syr-Driver: {driver_revision()}"]
    ph = prompt_hashes()
    lines += [f"Syr-Prompt: {n} {h}" for n, h in ph.items()] or ["Syr-Prompt: none"]
    if calls:
        models = sorted({f"{e['kind']}={e['model']}" for e in calls})
        efforts = sorted({f"{e['kind']}={e['effort']}" for e in calls})
    else:
        models = [f"{k}={v}" for k, v in cfg["model"].items()]
        efforts = [f"{k}={v}" for k, v in cfg["effort"].items()]
    lines += [f"Syr-Model: {', '.join(models)}", f"Syr-Effort: {', '.join(efforts)}",
              f"Syr-Seed: {seed}", f"Syr-Tokens: {tokens}", f"Syr-Run-Folder: {run_folder}"]
    return lines


def commit(project, paths, subject, trailer_lines):
    """SYRA.R213: one commit of the event's paths only (written or removed), with its trailer; other changes of the
    work tree, staged or not, are left as they are. Returns the commit's SHA, or None where `paths` is empty."""
    project = Path(project).resolve()
    tracked = set(git(project, "ls-files", "-z", "--", *sorted(set(paths))).stdout.split("\0")) if paths else set()
    paths = sorted(p for p in set(paths) if (project / p).exists() or p in tracked)
    if not paths:
        return None
    git(project, "add", "-A", "--", *paths, check=True)
    msg = subject + "\n\n" + "\n".join(trailer_lines) + "\n"
    git(project, "commit", "--quiet", "--allow-empty", "-m", msg, "--only", "--", *paths, check=True)
    return git(project, "rev-parse", "HEAD", check=True).stdout.strip()
