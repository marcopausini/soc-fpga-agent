"""Command line of the system views.

  views layer context --project <project>     build layer 1 (the skeleton) from the system context
  views compose --project <project> [--upto N] [--out <file>]
  views check --project <project>             each layer against its files; composition; coverage

Exit 0 done, 1 error, 2 a check failure.
"""
import argparse
import json
import sys
import tempfile

from views import layers as L
from views.compose import compose


def main(argv=None):
    ap = argparse.ArgumentParser(prog="views")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("layer")
    a.add_argument("key", choices=sorted(L.BUILDERS))
    a.add_argument("--project", required=True)
    c = sub.add_parser("compose")
    c.add_argument("--project", required=True)
    c.add_argument("--upto", type=int)
    c.add_argument("--out")
    k = sub.add_parser("check")
    k.add_argument("--project", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "layer":
            p, ly = L.write(args.project, args.key)
            kinds = {}
            for it in ly["items"]:
                kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
            print(f"written {p}: layer {ly['layer']} {ly['name']}, " + ", ".join(f"{v} {k}" for k, v in kinds.items())
                  + f", from {ly['built_from']}")
            return 0
        if args.cmd == "compose":
            out, report, errors = compose(args.project, args.out, args.upto)
            print("\n".join(report + [f"FAIL {e}" for e in errors]))
            return 2 if errors else 0
        if args.cmd == "check":
            fails = []
            for p, ly in L.read_all(args.project):
                key = next((k for k, (n, _, _) in L.BUILDERS.items() if n == ly.get("layer")), None)
                if key is None:
                    fails.append(f"{p.name}: no builder for layer {ly.get('layer')}")
                    continue
                fresh = L.BUILDERS[key][2](args.project)
                if json.dumps(fresh, sort_keys=True) != json.dumps(ly, sort_keys=True):
                    fails.append(f"{p.name}: differs from its work products; rebuild it (views layer {key})")
                else:
                    print(f"OK {p.name} matches {', '.join(ly['built_from'])}")
            with tempfile.TemporaryDirectory() as t:
                out, report, errors = compose(args.project, f"{t}/page.html")
            fails += errors
            fails += [r for r in report if r.startswith(("COVERAGE", "CROSSING"))]
            print("\n".join(f"FAIL {f}" for f in fails) or "OK composition and coverage")
            return 2 if fails else 0
    except L.Stop as e:
        print(f"views: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
