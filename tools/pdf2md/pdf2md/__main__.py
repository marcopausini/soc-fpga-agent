"""pdf2md command line.
  pdf2md convert <pdf> --out <derived> [--rules register,electrical]   exit 0 written; 1 error
  pdf2md check <derived>/<stem> [--source <pdf>] [--json]              exit 0 no finding; 2 findings; 1 error"""
import argparse, json, sys

from .check import check, format_report
from .convert import convert


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pdf2md")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert", help="write or rewrite the derived folder of a PDF and derived/INDEX.md")
    c.add_argument("pdf")
    c.add_argument("--out", required=True, help="the derived/ folder of the project")
    c.add_argument("--rules", default="", help="domain rule sets of the table check: register, electrical")
    k = sub.add_parser("check", help="check a derived folder against its PDF")
    k.add_argument("folder")
    k.add_argument("--source", help="the PDF; default: <project>/sources/<file> from the manifest")
    k.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "convert":
            rules = [r for r in a.rules.split(",") if r]
            out = convert(a.pdf, a.out, {"rules": rules})
            print(f"written {out}")
            return 0
        r = check(a.folder, a.source)
        print(json.dumps(r, indent=1, ensure_ascii=False) if a.json else format_report(r))
        return 2 if (r["findings"] or r["suspect_tables"]) else 0
    except Exception as e:  # noqa: BLE001 — exit status 1 on any error, message on stderr
        print(f"pdf2md: error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
