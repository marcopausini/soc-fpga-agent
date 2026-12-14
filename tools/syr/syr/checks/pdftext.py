"""PDF text of a product-tree document for `tree.source` and `tree.lists` (specification §3.3): page text, a phrase
on a page, the outline.

Pages are physical page numbers from 1. A phrase is compared with whitespace collapsed, a word broken by a hyphen
at a line end joined (or the hyphen kept), and the ligatures replaced by their letters; case is kept.

Provenance: `pdftext.py` at tag `wi-019-final` (the WI-016 trial tool), kept as it was; moved under `syr/checks/`.
"""
import re
from functools import lru_cache

from pypdf import PdfReader

from syr.common import sha256_file

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}


def norm(text, keep_hyphen=False):
    for k, v in LIGATURES.items():
        text = text.replace(k, v)
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1-\2" if keep_hyphen else r"\1\2", text)
    return re.sub(r"\s+", " ", text).strip()


@lru_cache(maxsize=32)
def _reader(path, sha):
    return PdfReader(path)


def reader(path):
    return _reader(str(path), sha256_file(path))


@lru_cache(maxsize=4096)
def _page_text(path, sha, n):
    return _reader(path, sha).pages[n - 1].extract_text() or ""


def page_text(path, n):
    return _page_text(str(path), sha256_file(path), n)


def page_count(path):
    return len(reader(path).pages)


def outline(path):
    """[(level, page, title)] in document order."""
    r = reader(path)
    out = []

    def walk(items, level):
        for it in items:
            if isinstance(it, list):
                walk(it, level + 1)
            else:
                try:
                    page = r.get_destination_page_number(it) + 1
                except Exception:  # noqa: BLE001
                    page = 0
                out.append((level, page, " ".join(str(it.title).split())))
    walk(r.outline, 1)
    return out


def on_page(path, n, phrase):
    if not 1 <= int(n) <= page_count(path):
        return False
    q, text = norm(phrase), page_text(path, int(n))
    return bool(q) and (q in norm(text) or q in norm(text, keep_hyphen=True))
