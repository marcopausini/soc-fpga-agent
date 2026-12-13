"""A derived Markdown copy of a PDF source, in the form of the capability `pdf-sources` (its specification §2):
every block preceded by `<!-- b:<id> p:<page> -->` or `<!-- b:<id> p:<first>-<last> -->`; `manifest.json` beside it
with `markdown_sha256`. Read by the Markdown form of a border build (SYRA.R48, SYRA.R66) and by `syr border-diff`."""
import json
import re
from pathlib import Path

from syr.common import collapse, sha256_text

MARK = re.compile(r"^<!-- b:(\d{4}) p:(\d+)(?:-(\d+))? -->\s*$")


def folder_of(derived, pdf_file):
    stem = Path(pdf_file).stem
    return Path(derived) / stem


def md_path(folder):
    return Path(folder) / f"{Path(folder).name}.md"


def blocks(folder):
    """[{id, first, last, text, table}] in file order."""
    text = md_path(folder).read_text(encoding="utf-8")
    out, cur = [], None
    for line in text.splitlines():
        m = MARK.match(line)
        if m:
            if cur:
                out.append(cur)
            first = int(m.group(2))
            cur = {"id": m.group(1), "first": first, "last": int(m.group(3) or first), "lines": []}
        elif cur is not None:
            cur["lines"].append(line)
    if cur:
        out.append(cur)
    for b in out:
        body = "\n".join(b.pop("lines")).strip("\n")
        b["text"] = body
        b["table"] = bool(re.search(r"^\s*\|.*\|\s*$", body, re.M) or "<table" in body.lower())
    return out


def on_pages(b, pages):
    return any(b["first"] <= p <= b["last"] for p in pages)


def headings(folder):
    """[(level, page, title)] of the copy's Markdown headings, the page that of their block."""
    out = []
    for b in blocks(folder):
        for line in b["text"].splitlines():
            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            if m:
                out.append((len(m.group(1)), b["first"], collapse(m.group(2))))
    return out


def markdown_sha256(folder):
    return sha256_text(md_path(folder).read_text(encoding="utf-8"))


def manifest(folder):
    p = Path(folder) / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
