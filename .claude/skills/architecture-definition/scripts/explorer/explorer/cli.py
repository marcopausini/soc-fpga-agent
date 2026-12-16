"""`explorer`: generate the explorer page from the files of a thread (specification §2), with its generation report.

  explorer build <inputs.yaml> --out <page.html> [--report <report.json>]
  explorer check <page.html> --screens <folder> [--sizes 1440x900,1920x1080]

`build` reads the files that the inputs file names (`explorer.inputs`), writes the page and the report, and prints a
summary: the counts, the load against its bound, the unresolved identifiers, the values derived and the instances read
from the field `instances`. Exit 0; 1 on an input error.
`check` runs the browser check of the page (`explorer.checks.page_check`): it prints a verdict and the failing items
only. Exit 0 when it passes, 1 when it fails, 2 when no browser can run.
"""
import argparse
import json
import sys

from explorer.inputs import InputError


def summary(rep):
    out = [f"page {rep['page']}"]
    if rep.get("gate"):
        out.append(f"gate {rep['gate']}: {rep['doubts']} doubts ({rep['major']} major, {rep['minor']} minor) in "
                   f"{len(rep['groups'])} groups; {rep['full_form']} in full form, {rep['consent_list']} on the consent "
                   f"list; {rep['clusters']} clusters; {rep['withdrawn']} withdrawn")
        out.append(f"words to read {rep['words_to_read']} (limit {rep['words_bound']}); longest major doubt "
                   f"{rep['major_doubt_words']['max']} words (bound {rep['major_doubt_words']['bound']})")
        for f in rep["findings"]:
            out.append("FINDING " + f)
        if rep["derived"]:
            out.append("derived (doubts file lacks them): " + ", ".join(f"{k} {v}" for k, v in rep["derived"].items()))
    out.append(f"unresolved identifiers {rep['unresolved']['count']}")
    out.append(f"items read from the field `instances` {rep['from_field']['count']}")
    if rep["empty_views"]:
        out.append("views with no content: " + ", ".join(rep["empty_views"]))
    out.append(f"files read {len(rep['files_read'])}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="explorer", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("inputs")
    b.add_argument("--out", required=True)
    b.add_argument("--report")
    b.add_argument("--json", action="store_true", help="print the report as JSON")
    c = sub.add_parser("check")
    c.add_argument("page")
    c.add_argument("--screens")
    c.add_argument("--sizes", default="1440x900,1920x1080")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        from explorer.page import build
        try:
            rep = build(a.inputs, a.out, a.report)
        except InputError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(json.dumps(rep, indent=1, ensure_ascii=False) if a.json else summary(rep))
        return 0
    from explorer.checks.page_check import run
    return run(a.page, a.screens, [tuple(int(v) for v in s.split("x")) for s in a.sizes.split(",")])


if __name__ == "__main__":
    sys.exit(main())
