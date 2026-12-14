"""`syr`: the commands of the driver (specification §3.1, SYRA.R18) and what every command does before its handler.

Exit statuses (SYRA.R18): 0 done, 1 error, 2 check failures (`syr check`), 3 stopped at a bound, 4 stopped on a
failed or cut call. Every command takes `--project <workspace>` (default: the current folder) and an optional
`--out <folder>`.

Start of every command, in this order, each a stop with exit 1 before any call or write:
1. the arguments; 2. the configuration (SYRA.R6, SYRA.R102), read through the store (SYRA.R218); 3. the call-records
folder outside the project's Git work tree, the project folder and `--out` (SYRA.R100, SYRA.R97); 4. in a project
run of a command that writes, the Git guard (SYRA.R188); 5. the lock (SYRA.R214), held to the exit, except for
`syr config --check`, which is SYRA.R6 and SYRA.R100 alone. Then the command's handler.

Handlers. The table `COMMANDS` names each command's handler as `module:function`, imported when the command runs;
a module not yet built gives exit 1 "not built". A part of the build adds its module; it changes this file only to
register a handler the table does not name. A handler is `function(ctx) -> exit status` (`Context` below); it
raises a `common.Stop` to stop. `syr config --check` is built here.
"""
import argparse
import importlib
import sys
from contextlib import contextmanager
from pathlib import Path

from syr import gitops
from syr.common import ERROR, OK, Refused, Stop
from syr.config import load as load_config
from syr.lock import Lock
from syr.runstate import Run
from syr.store import Store

# command -> (handler, the paths it writes for the guard of SYRA.R188 as a function of (cfg, args), or None for a
# command that writes no project file)
COMMANDS = {
    "config": ("syr.cli:config_check", None),
    "import": ("syr.importer:run_import", lambda c, a: ["syr/stated/", c.new_issues, "syr/rulings.yaml",
                                                         *c.graph_files(), *_earlier(c, "replace")]),
    "split": ("syr.split:run_split", lambda c, a: [*c.graph_files(), c.new_issues]),
    "reconcile": ("syr.reconcile:run_reconcile", lambda c, a: [*c.graph_files(), c.new_issues, "syr/stated/reserved.yaml",
                                                              "syr/views.md", "syr/review/", *_earlier(c, "graphs")]),
    "propose": ("syr.propose:run_propose", lambda c, a: [*c.graph_files(), c.new_issues, "syr/views.md", "syr/review/"]),
    "review": ("syr.review:run_review", lambda c, a: ["syr/views.md", "syr/review/"]),
    "answers": ("syr.answers:run_answers", lambda c, a: [*c.graph_files(), c.new_issues, "syr/rulings.yaml", "syr/views.md",
                                                        "syr/review/", "syr/areas/compare/", c["areas"]]),
    "check": ("syr.checks.command:run_check", None),
    "areas": ("syr.areas:run_areas", lambda c, a: ["syr/areas/compare/"]),
    "areas-compare": ("syr.areas_compare:run_areas_compare", None),
}
FAG = "functional-area-gate"


def _earlier(cfg, key):
    e = cfg.get("earlier") or {}
    return [p if isinstance(p, str) else p["file"] for p in e.get(key) or []]


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(f"usage: {message}")


def parser():
    ap = _Parser(prog="syr", description="Driver of the SYR method of the SoC-FPGA agent (specification §3.1).")
    sub = ap.add_subparsers(dest="command", metavar="<command>", parser_class=_Parser)

    def cmd(name, help_):
        p = sub.add_parser(name, help=help_, description=help_)
        p.add_argument("--project", default=".", help="the project workspace (default: the current folder)")
        p.add_argument("--out", help="evaluation run: write the project tree under this folder; nothing committed (SYRA.R218)")
        return p

    def calls(p):
        p.add_argument("--dry-run", action="store_true", help="run to the first call; write the requests and their sizes (SYRA.R31)")
        p.add_argument("--from", dest="from_stage", metavar="<stage>", help="discard this stage and those after it (SYRA.R29)")
        p.add_argument("--backend", default="cli", metavar="cli|replay:<file>|fake:<file>", help="call backend (SYRA.R17)")

    p = cmd("config", "Validate the configuration: SYRA.R6 and SYRA.R100 alone")
    p.add_argument("--check", action="store_true", required=True)
    p = cmd("import", "Iteration Import (§3.2.2)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--reserve-history", action="store_true", help="reserve the identifiers of the Git history (SYRA.R206)")
    p = cmd("split", "Iteration Split, in sets (§3.2.3)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true")
    g.add_argument("--rows", nargs="+", metavar="<sid>")
    calls(p)
    p = cmd("reconcile", "Iteration Reconcile, one unit after another in source order (§3.2.4)")
    p.add_argument("--all", action="store_true")
    p.add_argument("sections", nargs="*", metavar="<section>")
    calls(p)
    p = cmd("propose", "Iteration Propose for one unit (§3.2.5)")
    p.add_argument("section", metavar="<section>")
    calls(p)
    p = cmd("review", "Write the views and the review page of a gate again from the graph files (§3.4)")
    p.add_argument("gate", metavar="<gate>")
    p = cmd("answers", "Apply the answers file of a gate (§3.5)")
    p.add_argument("gate", metavar="<gate>")
    p.add_argument("--build", type=int, metavar="<k>", help="the run of iteration 0, for functional-area-gate")
    p = cmd("check", "Run the checks of a work product (§3.3): graph, tree <file>, areas [--file <proposal>]")
    p.add_argument("product", choices=["graph", "tree", "areas"])
    p.add_argument("target", nargs="?", metavar="<file>")
    p.add_argument("--file", metavar="<proposal>")
    p = cmd("areas", "Iteration 0 (§3.6)")
    p.add_argument("--build", type=int, required=True, metavar="<k>")
    calls(p)
    p = cmd("areas-compare", "Compare the runs of iteration 0 with a functional-area file (SYRA.R161)")
    p.add_argument("--reference", required=True, metavar="<file>")
    return ap


def check_args(a):
    if a.command == "reconcile" and bool(a.all) == bool(a.sections):
        raise Refused("usage: syr reconcile (--all | <section>…)")
    if a.command == "check" and a.product == "tree" and not a.target:
        raise Refused("usage: syr check tree <file>")
    if a.command == "answers" and (a.gate == FAG) != (a.build is not None):
        raise Refused(f"usage: syr answers {FAG} --build <k>; --build only for {FAG}")


def command_key(a):
    """The command's name for SYRA.R102: `answers functional-area-gate` for that gate."""
    return f"answers {FAG}" if a.command == "answers" and a.gate == FAG else a.command


class Context:
    """What a handler receives.

    - `args` (argparse namespace), `argv` (the command line after `syr`), `command`;
    - `store` (`store.Store`, with `store.cfg`), `cfg` (`config.Config`);
    - `backends` (`adapter.Backends`, from `--backend` or given by a test);
    - `run(folder)`: open the run folder `folder` (`runstate.folder_name`) and return its `runstate.Run`;
    - `adapter(run, command=None, logs=None)`: the `adapter.Adapter` of a run folder; the run bound
      `bounds.run.<command>` (default: this command), summed over `logs` (default: the usage logs of every run
      folder this command opened);
    - `event(run, name, extra=())`: a driver event (context manager): at its end the staged files are written and,
      in a project run, committed with `extra` (the answers file applied) in one commit with its trailer
      (SYRA.R213, SYRA.R165); a stop inside it writes nothing (the staged files are dropped);
    - `info(line)`: an information line, printed and written to the summary.
    """

    def __init__(self, args, argv, store, cfg, backends=None):
        self.args, self.argv, self.command = args, list(argv), args.command
        self.store, self.cfg = store, cfg
        self._backends = backends
        self.runs, self.adapters = [], []
        self.lock = None
        self.infos = list(cfg.info) if cfg is not None else []

    @property
    def backends(self):
        if self._backends is None:
            from syr.adapter import Backends
            self._backends = Backends.from_option(getattr(self.args, "backend", "cli"))
        return self._backends

    def run(self, folder):
        r = Run(self.cfg.calls_dir, folder, self.argv, self.cfg, "project" if self.store.project_run else "out")
        self.runs.append(r)
        return r

    def usage_logs(self):
        return [r.dir / "calls" / "usage.jsonl" for r in self.runs]

    def adapter(self, run, command=None, logs=None):
        from syr.adapter import Adapter
        issuer = "syr " + " ".join(self.argv)
        a = Adapter(run, self.cfg, self.backends, command or self.command, issuer, logs=logs or self.usage_logs)
        self.adapters.append(a)
        return a

    def _entries(self):
        return [e for a in self.adapters for e in a.entries]

    @contextmanager
    def event(self, run, name, extra=()):
        k = run.event_begin(name)
        n0 = len(self._entries())
        try:
            yield
        except BaseException:
            self.store.discard()
            raise
        self.store.flush()
        paths = self.store.take_touched() + [p for p in extra if p]
        calls = self._entries()[n0:]
        tokens = sum(int(e.get("summed") or 0) for e in calls)
        sha = None
        if self.store.project_run:
            lines = gitops.trailer(run.run_id, run.seed, tokens, run.dir, self.cfg, calls)
            sha = gitops.commit(self.store.project, paths, f"syr {self.command}: {name}", lines)
        run.event_end(k, paths, sha, tokens)

    def info(self, line):
        self.infos.append(line)
        print(f"INFO {line}")

    def finish(self, outcome):
        """Write the summary of every run folder opened (SYRA.R30, SYRA.R168), with the lock taken over (SYRA.R214),
        the removals (SYRA.R218) and the information lines."""
        lock_line = self.lock.summary_line() if self.lock else None
        for i, r in enumerate(self.runs):
            last = i == len(self.runs) - 1
            if last:
                for line in self.infos:
                    r.summary.add("Information", line)
                for rel, how in self.store.removals:
                    r.summary.add("Removals", f"{rel}: {how}")
                if lock_line:
                    r.summary.add("Lock", lock_line)
            for a in self.adapters:
                if a.run is r:
                    for e in a.entries:
                        r.summary.add("Calls", f"{e['name']} ({e['kind']}, attempt {e['attempt']}): {e['outcome']}, "
                                               f"{e['summed']} tokens")
            r.summary.write(outcome if last else "done")


def config_check(ctx):
    """`syr config --check`: SYRA.R6 and SYRA.R100 alone (both done before the handler)."""
    print("OK config")
    return OK


def resolve(command):
    target = COMMANDS[command][0]
    mod, fn = target.split(":")
    try:
        m = importlib.import_module(mod)
    except ModuleNotFoundError as e:
        if e.name and (mod == e.name or mod.startswith(e.name + ".")):
            raise Refused(f"syr {command}: not built")
        raise
    if not hasattr(m, fn):
        raise Refused(f"syr {command}: not built ({target})")
    return getattr(m, fn)


def main(argv=None, backends=None):
    """The entry point. `backends`, given in process by a test, replaces the backends of `--backend`."""
    argv = sys.argv[1:] if argv is None else list(argv)
    ctx = None
    try:
        a = parser().parse_args(argv)
        if not a.command:
            parser().print_help()
            return ERROR
        check_args(a)
        store = Store(a.project, a.out)
        cfg = load_config(store, command_key(a))  # SYRA.R6, SYRA.R102
        store.cfg = cfg
        why = gitops.calls_inside(store.project, cfg.calls_dir, store.out)  # SYRA.R100
        if why:
            raise Refused(why + "; nothing written")
        for line in cfg.info:
            print(f"INFO {line}")
        ctx = Context(a, argv, store, cfg, backends)
        writes = COMMANDS[a.command][1]
        if writes is not None and store.project_run:  # SYRA.R188
            answers_file = f"syr/answers/{a.gate}.md" if a.command == "answers" else None
            gitops.guard(store.project, cfg, writes(cfg, a), answers_file)
        if a.command == "config":
            return config_check(ctx)
        handler = resolve(a.command)
        ctx.lock = Lock(cfg.calls_dir, store.project, "syr " + " ".join(argv))  # SYRA.R214
        with ctx.lock:
            try:
                code = handler(ctx)
            except Stop as e:
                stopped(ctx, e)
                raise
            ctx.finish("done" if code == OK else f"exit {code}")
            return code
    except Stop as e:
        print(f"syr: {e}", file=sys.stderr)
        return e.code


def stopped(ctx, e):
    """SYRA.R30: the stop report and the summary of the run folder the stop happened in."""
    if not ctx.runs:
        return
    r = ctx.runs[-1]
    tokens = {}
    for ad in ctx.adapters:
        if ad.run is r:
            tokens = ad.tokens()
    if not tokens and ctx.command in ctx.cfg["bounds"]["run"]:
        from syr.adapter import logged_sum
        tokens = {"run sum": logged_sum(ctx.usage_logs()), "run bound": ctx.cfg.run_bound(ctx.command)}
    r.write_stop(str(e), e.evidence, tokens)
    ctx.finish(f"stopped, exit {e.code}: {e}")

if __name__ == "__main__":
    sys.exit(main())
