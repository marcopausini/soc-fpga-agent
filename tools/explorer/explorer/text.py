"""Identifiers in text (EXP.R5, EXP.R6): the tokens of a text that name an item, and those of the identifier form that
name none. The page script (`assets/explorer.js`, `tokens`) splits text by the same rule, so that the page marks as
unresolved what the generation report lists.

A token is a run of letters, digits and `_ . / -` that starts and ends with a letter or digit. A token joined by "/"
that names no item is split at the "/". A token names an item when it is the identifier of an item or a passage, or
the number of an issue. A token that names nothing and has the identifier form of the inputs file is unresolved.
"""
import re

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]*[A-Za-z0-9]|[A-Za-z0-9]")
SUB = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*[A-Za-z0-9]|[A-Za-z0-9]")


def tokens(text, resolve):
    """(start, end, token, resolved id or None) for each token of the text."""
    text = str(text or "")
    for m in TOKEN.finditer(text):
        tok = m.group(0)
        if "/" in tok and resolve(tok) is None:
            for s in SUB.finditer(text, m.start(), m.end()):
                yield s.start(), s.end(), s.group(0), resolve(s.group(0))
        else:
            yield m.start(), m.end(), tok, resolve(tok)


class Scanner:
    def __init__(self, model, id_form):
        self.m = model
        self.form = re.compile(id_form)
        self.unresolved = {}      # token -> [where]

    def unresolved_in(self, text):
        out = []
        for _, _, tok, r in tokens(text, self.m.resolve):
            if r is None and self.form.fullmatch(tok):
                out.append(tok)
        return out

    def scan(self, text, where):
        for tok in self.unresolved_in(text):
            self.unresolved.setdefault(tok, [])
            if where not in self.unresolved[tok]:
                self.unresolved[tok].append(where)

    def ids_in(self, text):
        return [r for _, _, _, r in tokens(text, self.m.resolve) if r]


def plain(text, model):
    """The text as the page renders it, for the count of words: each identifier that names an item shown as its
    label followed by its identifier (EXP.R5)."""
    text = str(text or "")
    out, pos = [], 0
    for s, e, tok, r in tokens(text, model.resolve):
        if r is None:
            continue
        out.append(text[pos:s])
        out.append(f"{model.label(r)} {tok}")
        pos = e
    out.append(text[pos:])
    return "".join(out)


def count_words(text):
    return len(str(text or "").split())
