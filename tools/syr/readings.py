"""Second and third readings (process.md §7.3): packets (selection 8), submission once, comparison, currency, audit."""
import json
import re
from decimal import Decimal, InvalidOperation
import subprocess
from pathlib import Path

import model as M
import store
from store import words_of

KINDS = ("context", "figure", "source", "requirement", "third")

SHOWN = {
    "context": ("the whole listing, the start conditions", "the first draft of the stated part, every writer field",
                "the stated part, again: rows of system of interest, edge parts, external interfaces, outside elements"),
    "figure": ("the figure statement and its geometry", "the body, the first reading",
               "the items of the elements read (§5.4), each with its labels, relation, direction, graphic basis, sure or unsure"),
    "source": ("every statement of the scope with its header row, caption and headings; the confirmed context and lists, each row "
               "with its confirmed fields only; the start conditions",
               "the writer's parts, reasons, why_not of rows, unconfirmed rows, issues",
               "the words the source establishes as an obligation of the system itself, by their own words or their context "
               "(process.md §5.2, Normative meaning: obligation wording is not needed), with the entity or evidence where one can "
               "be named; quote each run of words as it stands in the statement's Text, and where a short run (\"and\") occurs "
               "more than once give its place as `at` [start, end] in characters of the Text"),
    "requirement": ("per requirement: the text, the cited words by role, the header, caption and headings they stand under, the parts of "
                    "the cited statements (words, type, kind, ground), each answer it cites (the issue's question, the answer verbatim, "
                    "and of the analysis of that issue only the text of the admissible answer the answer names, with the issue named), "
                    "each condition row its `Where` clause names, with its confirmed fields",
                    "the method, the hold, issues not closed, every analysis, reasons, the other readings",
                    "added, changed, lost; not single; usable alone; each requirement part of a cited statement carried; the observation; the method"),
    "third": ("the requirements of the sample with their cited words, and the statements of the sample",
              "every writer field beyond text and cited words; the earlier readings; the hold; issues not closed",
              "what is wrong, missing or unusable; with each finding every kind of the list of process.md §11.3 it is of "
              "(words added, changed or lost; two properties in one; part not carried; typed against normative meaning; "
              "not verifiable as written; property stated twice; question not raised), or none"),
}
ROLE = {"context": "context-reader", "figure": "figure-reader", "source": "source-reader",
        "requirement": "requirement-reader", "third": "third-reader"}
RESULT = {
    "context": '{"item": "<row name>", "part": "edge|interface|outside", "side": ..., "far_end": ..., "entries": [{"what": ..., "direction": ...}], "basis": [...]}',
    "figure": '{"item": "<figure id>", "fact": ..., "labels": [...], "relation": ..., "direction": ..., "basis": ..., "sure": "yes" or "unsure: <why>"}',
    "source": '{"item": "<statement id>", "required": [{"words": "<verbatim>", "at": [<start>, <end>] (only where the words occur more than once), "entity": "<row or evidence>"}], "undecided": ["<verbatim>"]}',
    "requirement": '{"item": "<requirement id>", "findings": [{"what": "added|changed|lost|not single|not usable alone|part not carried|contradicts|no observation", "words": "..."}], "observation": ..., "method": "test|demonstration|inspection|analysis"}',
    "third": '{"item": "<id>", "findings": [{"what": "wrong|missing|unusable", "words": "...", "kinds": ["<kinds of process.md §11.3>"] or []}]}',
}

STRIP_ROW = ("why_not", "issue", "by", "reason", "basis_note", "status")


def _stmt(s):
    return {k: s.get(k) for k in ("id", "kind", "section", "text", "cells", "table", "header_row", "headings",
                                  "labels", "alt", "geometry", "caption", "covered") if s.get(k) is not None}


def _confirmed_row(row, keyfield):
    out = {}
    for k, v in row.items():
        if k in STRIP_ROW:
            continue
        out[k] = v
    return out


def packet_content(R, kind, scope):
    S = R["S"]
    if kind == "context":
        return {"statements": [_stmt(s) for s in R["statements"]],
                "start": [{k: x.get(k) for k in ("field", "words")} for x in R["start"] if x.get("field") != "methodology"]}
    if kind == "figure":
        figs = [s for s in M.scope_stmts(R, scope) if s.get("kind") == "figure"]
        return {"figures": [_stmt(s) for s in figs]}
    if kind == "source":
        sts = M.scope_stmts(R, scope)
        under = sorted({h for s in sts for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")] if h and h in S}
                       - {s["id"] for s in sts})
        ctx = [_confirmed_row(c, "name") for c in R["context"] if c.get("status") == "confirmed"]
        conds = [_confirmed_row(c, "dimension") for c in R["conditions"] if c.get("status") == "confirmed"]
        return {"statements": [_stmt(s) for s in sts], "standing_under": [_stmt(S[h]) for h in under],
                "context": ctx, "conditions": conds,
                "start": [{k: x.get(k) for k in ("field", "words")} for x in R["start"] if x.get("field") != "methodology"]}
    if kind in ("requirement", "third"):
        reqs = M.scope_reqs(R, scope)
        out = []
        for r in reqs:
            cited, seen = [], set()
            for c in r.get("citations") or []:
                e = {"role": c.get("role"), "words": words_of(c)}
                if c.get("statement") in S:
                    s = S[c["statement"]]
                    e["statement"] = _stmt(s)
                    e["under"] = [_stmt(S[h]) for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")] if h and h in S]
                    if kind == "requirement" and s["id"] not in seen:
                        e["parts"] = [{k: p.get(k) for k in ("words", "type", "kind", "ground")} for p in R["PARTS"].get(s["id"], [])]
                    seen.add(s["id"])
                elif c.get("item"):
                    it = next((i for i in R["items"] if M.item_key(i) == c["item"]), {})
                    e["item"] = {k: it.get(k) for k in ("figure", "fact", "labels", "relation", "direction")}
                cited.append(e)
            answers = []
            for a in r.get("answers") or []:
                i = R["ISS"].get(a, {})
                ch = M.chosen(R, i)
                answers.append({"issue": a, "question": i.get("question"), "answer": M.answer_words(i),
                                "admissible answer named": ({"issue": a, "text": ch.get("text")} if ch else None)})
            x = {"id": r["id"], "text": r.get("text"), "cited": cited, "answers": answers}
            # each condition row its `Where` clause names, with its confirmed fields (§7.3, G1-43)
            dims = set(M.where_dims(r.get("text")))
            named = [_confirmed_row(c, "dimension") for c in R["conditions"] if c.get("status") == "confirmed"
                     and (c.get("dimension") in dims or _names_condition(c, r.get("text")))]
            if kind == "requirement" and named:
                x["conditions"] = named
            if r.get("object"):
                x["object"] = r["object"]
            out.append(x)
        body = {"requirements": out}
        if kind == "third":
            body["statements"] = [_stmt(s) for s in M.scope_stmts(R, scope) if not scope or scope.startswith(("ids:", "section:"))]
        return body
    raise store.Refused(f"unknown reading kind {kind}")


def _names_condition(c, text):
    """A requirement text names a condition row when it holds the row's dimension or one of its several-word wordings, as
    whole words, case ignored (a bare alternative such as "FPGA" or "A" names nothing by itself)."""
    w = c.get("wordings") or {}
    phrases = [y for v in (w.values() if isinstance(w, dict) else [w]) for y in (v if isinstance(v, list) else [v])]
    cands = [c.get("dimension") or ""] + [str(y) for y in phrases if isinstance(y, str) and len(y.split()) > 1]
    return any(x and re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", text or "", flags=re.I) for x in cands)


def items_of(kind, content):
    if kind == "context":
        return ["stated part"]
    if kind == "figure":
        return [f["id"] for f in content["figures"]]
    if kind == "source":
        return [s["id"] for s in content["statements"]]
    ids = [r["id"] for r in content["requirements"]]
    if kind == "third":
        ids += [s["id"] for s in content.get("statements") or []]
    return ids


def launch_text(d):
    """The exact prompt a reader is started with: the packet path and nothing else (CA-1, review point 7)."""
    d = Path(d).resolve()
    return f"Make the blind reading of the packet {d}. Read {d / 'README.md'} first; open nothing outside {d}."


def first_prompt(path):
    """The text of the first user message of a transcript: the prompt a subagent was started with."""
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "user" and not e.get("isMeta"):
            c = (e.get("message") or {}).get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return "".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return None


# ---- values of a correction (C4, specification §4; evaluation EC-24)
# A candidate list for the reader of a requirement reading made again after a correction: computed from the fields the packet
# shows, and nothing else; it never records an item read, passes a requirement or settles a finding.

UNITS = ("Hz", "kHz", "MHz", "GHz", "THz", "s", "ms", "µs", "μs", "us", "ns", "ps", "fs", "seconds", "second", "minutes",
         "minute", "hours", "hour", "V", "mV", "µV", "μV", "kV", "A", "mA", "µA", "μA", "W", "mW", "µW", "μW", "kW", "dB", "dBm",
         "dBc", "dBFS", "dBi", "%", "ppm", "ppb", "bit", "bits", "kbit", "Kbit", "Mbit", "Gbit", "b", "B", "byte", "bytes", "kB",
         "KB", "KiB", "MB", "MiB", "GB", "GiB", "TB", "kb", "Kb", "Mb", "Gb", "bps", "kbps", "Mbps", "Gbps", "Tbps", "b/s",
         "kb/s", "Mb/s", "Gb/s", "kbit/s", "Mbit/s", "Gbit/s", "sps", "ksps", "Msps", "Gsps", "kSPS", "MSPS", "GSPS", "S/s",
         "kS/s", "MS/s", "GS/s", "°C", "℃", "K", "Ω", "kΩ", "MΩ", "ohm", "ohms", "m", "mm", "cm", "µm", "μm", "nm", "km", "g",
         "kg", "lanes", "lane", "channels", "channel", "bins", "bin", "samples", "sample", "cycles", "cycle", "words", "word",
         "ports", "port", "frames", "frame", "packets", "packet", "times")
_NUM = r"[-+−]?(?:\d{1,3}(?:[,\u2009\u202f]\d{3})+|\d+)(?:\.\d+)?"
_VALUE = re.compile(r"(?<![\w.\-/])(?P<n>" + _NUM + r")(?:\s?(?P<u>" + "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
                    + r")(?![\w/]))?(?!\w|\.\d)")
_UNIT_SAME = {"μ": "µ", "℃": "°C", "us": "µs", "ohm": "Ω", "ohms": "Ω", "seconds": "s", "second": "s", "bits": "bit",
              "bytes": "byte", "bps": "b/s", "kbps": "kb/s", "Mbps": "Mb/s", "Gbps": "Gb/s", "Tbps": "Tb/s", "kbit/s": "kb/s",
              "Mbit/s": "Mb/s", "Gbit/s": "Gb/s", "kbit": "kb", "Kbit": "kb", "Kb": "kb", "Mbit": "Mb", "Gbit": "Gb",
              "minutes": "minute", "hours": "hour"}
_SPS = {"sps": "S/s", "ksps": "kS/s", "msps": "MS/s", "gsps": "GS/s"}


def _unit(u):
    if not u:
        return ""
    u = u.replace("μ", "µ")
    if u.lower() in _SPS:
        return _SPS[u.lower()]
    u = _UNIT_SAME.get(u, u)
    if u in ("lanes", "channels", "bins", "samples", "cycles", "words", "ports", "frames", "packets"):
        u = u[:-1]
    return u


def values(text):
    """The values of a text: each number with its unit (none for a bare number), keyed so that `10 MHz`, `10MHz` and
    `10.0 MHz` are one value and `5,760` is `5760`."""
    out = {}
    for m in _VALUE.finditer(text or ""):
        n = re.sub(r"[,\u2009\u202f]", "", m.group("n")).replace("−", "-")
        try:
            n = format(Decimal(n).normalize(), "f")
        except InvalidOperation:
            continue
        out.setdefault((n, _unit(m.group("u"))), m.group(0).strip())
    return out


def _texts_of_stmt(s):
    return [s.get("text") or ""] + [str(c) for c in s.get("cells") or []] + [s.get("caption") or ""] if isinstance(s, dict) else []


def correction_values(req):
    """For one requirement of a packet: the values of its cited words the text lost, the values of the text found neither
    in the cited words nor in the headings they stand under nor in a cited answer (added), and of those, a lost and an added
    value with the same number or, alone in their unit, the same unit (changed)."""
    cited, beside = {}, {}
    for c in req.get("cited") or []:
        for w in c.get("words") or []:
            cited.update(values(w))
        it = c.get("item") or {}
        for w in [it.get("fact") or ""] + [str(x) for x in it.get("labels") or []]:
            cited.update(values(w))
        for h in c.get("under") or []:
            for w in _texts_of_stmt(h):
                beside.update(values(w))
    for a in req.get("answers") or []:
        aw = a.get("answer")
        for w in ([aw] if isinstance(aw, str) else list(aw or [])):
            beside.update(values(w))
        named = a.get("admissible answer named") or {}
        beside.update(values(named.get("text") or ""))
    text = values(req.get("text"))
    lost = {k: v for k, v in cited.items() if k not in text}
    added = {k: v for k, v in text.items() if k not in cited and k not in beside}
    out = []
    for k in sorted(lost):
        a = next((x for x in sorted(added) if x[0] == k[0] and x[1] != k[1]), None)
        if a:
            out.append({"what": "changed", "from": lost.pop(k), "to": added.pop(a), "differs in": "unit"})
    for u in sorted({k[1] for k in lost} & {k[1] for k in added} - {""}):
        ls, ad = [k for k in lost if k[1] == u], [k for k in added if k[1] == u]
        if len(ls) == 1 and len(ad) == 1:
            out.append({"what": "changed", "from": lost.pop(ls[0]), "to": added.pop(ad[0]), "differs in": "number"})
    out += [{"what": "lost", "value": v, "from": "cited words"} for _, v in sorted(lost.items())]
    out += [{"what": "added", "value": v, "in": "text"} for _, v in sorted(added.items())]
    return out


VALUES_NOTE = ("Candidates computed by the tool from the fields shown in this packet, not findings: per requirement, a value "
               "(a number with its unit) of the cited words not in the text (lost), a value of the text found neither in the "
               "cited words, the headings they stand under nor a cited answer (added), and a lost and an added value with the "
               "same number or alone in their unit (changed). Read each requirement as asked; a candidate decides nothing, and "
               "a requirement with no candidate is read the same way.")


def values_of_correction(R, kind, scope, content, reread=None):
    """C4: for a requirement reading made again after a correction (`--reread`), the candidate list of each requirement."""
    if kind != "requirement" or not reread:
        return {}
    per = [{"requirement": r["id"], "values": v} for r in content.get("requirements") or [] for v in [correction_values(r)] if v]
    return {"values_of_correction": {"note": VALUES_NOTE, "requirements": per}}


# Additions to a packet by reading kind: each a function (R, kind, scope, content, reread=None) -> {key: value} merged into
# packet.json and named in its README. It reads only `content`, the shown fields (selection 8), and adds no item.
PACKET_EXTRAS = [values_of_correction]


def make_packet(ws, R, kind, scope, tag, rules_text, instance=None, model="opus", reread=None, occasion=None):
    if kind not in KINDS:
        raise store.Refused(f"reading kind must be one of {', '.join(KINDS)}")
    pk = Path(ws) / "syr" / "packets"
    pk.mkdir(parents=True, exist_ok=True)
    n = 1 + sum(1 for d in pk.iterdir() if d.name.startswith(kind + "-"))
    n = max(n, 1 + sum(1 for rd in R["readings"] if rd["header"].get("kind") == kind))
    rid = f"{kind}-{n}"
    while (pk / rid).exists() or (Path(ws) / store.REC / "readings" / f"{rid}.jsonl").exists():
        n += 1
        rid = f"{kind}-{n}"
    content = packet_content(M.live_rows(R), kind, scope)
    extras = {}
    for extra in PACKET_EXTRAS:
        extras.update(extra(R, kind, scope, content, reread=reread) or {})
    items = items_of(kind, content)
    content.update(extras)
    if not items:
        raise store.Refused(f"the scope {scope!r} gives no item for a {kind} reading")
    d = pk / rid
    d.mkdir()
    body = json.dumps(content, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    (d / "packet.json").write_text(body, encoding="utf-8")
    meta = {"reading": rid, "kind": kind, "scope": scope, "tag": tag, "revision": R["rev"], "items": items,
            "packet_sha256": store.sha256(body.encode("utf-8")), "launch": launch_text(d), "reread": reread,
            "occasion": occasion}
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    shown, withheld, asked = SHOWN[kind]
    readme = f"""# Reading {rid}

Kind: {kind} reading (process.md §7.3). Revision read: tag `{tag}` ({R['rev']}). Scope: {scope or 'all'}. Items: {len(items)}.

## What you are shown

{shown}. All of it is in `packet.json` in this directory; read nothing else. Put any working file (a script, a draft of
your result) in `work/` of this directory, never elsewhere. A hook blocks every call outside this directory before it runs:
read with Read, and begin each shell command with `cd {d.resolve()} && `. Every path you open is also audited.
{_extras_text(extras)}
## What is withheld from you

{withheld}. This packet omits them on purpose (selection 8 of process.md §9.1).

## What you are asked

{asked}.

## Result format

{"One JSON object per line, one line per fact read; `item` is the figure it is read from; every figure of `meta.json` \"items\" at least once:" if kind == "figure" else "One JSON object per line, one line per item read, every item of `meta.json` \"items\" once:"}

    {RESULT[kind]}

Quote source words verbatim.

## Submit

Pipe the lines to the tool, once (a second submit is refused):

    cd {Path(ws).resolve()} && python3 {Path(__file__).resolve().parent / 'syr.py'} reading submit {rid} - --instance {instance or rid + '-reader'} --model {model} <<'EOF'
    <your result lines>
    EOF

## The methodology sections you apply (process.md at the pinned revision)

{rules_text}
"""
    (d / "work").mkdir()
    (d / "README.md").write_text(readme, encoding="utf-8")
    return rid, d, items


def _extras_text(extras):
    if not extras:
        return ""
    out = "\n## Candidates computed by the tool\n\n"
    for k, v in extras.items():
        out += f"`packet.json` \"{k}\": {v.get('note') if isinstance(v, dict) else ''}\n"
    return out


def submit(ws, rid, lines, by):
    d = Path(ws) / "syr" / "packets" / rid
    out = Path(ws) / store.REC / "readings" / f"{rid}.jsonl"
    if out.exists():
        raise store.Refused(f"reading {rid} is already recorded: a reading is written once")
    if not (d / "meta.json").is_file():
        raise store.Refused(f"no packet {rid}")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    body = (d / "packet.json").read_bytes()
    if store.sha256(body) != meta["packet_sha256"]:
        raise store.Refused(f"packet {rid} changed since it was built")
    rows = [json.loads(x) for x in lines if x.strip()]
    if not rows:
        raise store.Refused("no result lines")
    if meta["kind"] == "context":
        # the context reader drafts the stated part again: it names its own rows (README format), one line per row
        names = [r.get("item") for r in rows]
        if not all(isinstance(n, str) and n.strip() for n in names):
            raise store.Refused("a context reading names each row in `item`")
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:
            raise store.Refused(f"rows named twice: {dup[:5]}")
    else:
        unknown = [r.get("item") for r in rows if r.get("item") not in meta["items"]]
        if unknown:
            raise store.Refused(f"items not in the packet: {unknown[:5]}")
    for k in ("role", "instance", "model"):
        if not by.get(k):
            raise store.Refused(f"reader {k} missing")
    header = {"reading": rid, "kind": meta["kind"], "scope": meta["scope"], "tag": meta["tag"], "revision": meta["revision"],
              "packet_sha256": meta["packet_sha256"], "by": by, "items": meta["items"], "reread": meta.get("reread"),
              "occasion": meta.get("occasion")}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(store.dump([header] + rows), encoding="utf-8")
    return out


# ---- comparison

_PUNCT = ".,;:!?()[]{}\"'«»“”‘’|·—–…*"
CONNECTIVES = {"and", "or", "as well as"}


def _tokens(text):
    """The words of a Text, each at its place (§7.3, G1-42): a separator the listing puts between labels or cells, and
    punctuation, are no words; a token keeps the signs inside it ("10.5", "-3", "1,024")."""
    out = []
    for m in re.finditer(r"\S+", text):
        a, b = m.start(), m.end()
        while a < b and text[a] in _PUNCT:
            a += 1
        while b > a and text[b - 1] in _PUNCT:
            b -= 1
        if a < b and re.search(r"\w", text[a:b]):
            out.append((a, b))
    return out


def _place(text, w):
    """Where quoted words stand in the Text: at their place where given (`at`), else their first occurrence."""
    at = getattr(w, "at", None)
    if at and text[at[0]:at[1]] == w:
        return at[0]
    return text.find(w)


def _chars(text, words):
    out = set()
    for w in words:
        i = _place(text, w)
        if i >= 0:
            out |= set(range(i, i + len(w)))
    return out


def _cover(text, toks, words):
    idx = set()
    for w in words:
        i = _place(text, w)
        if i < 0:
            continue
        j = i + len(w)
        idx |= {k for k, (a, b) in enumerate(toks) if a < j and i < b}
    return idx


def _lone_connectives(text, toks, idx, both):
    """Token indexes of a connective ("and", "or", "as well as") that stands alone between two runs both readings require:
    a difference of cut, and no difference (§7.3, G1-42)."""
    out = set()
    run = []
    for k in sorted(idx) + [None]:
        if run and (k is None or k != run[-1] + 1):
            words = " ".join(text[a:b] for a, b in (toks[x] for x in run)).lower()
            if words in CONNECTIVES and run[0] - 1 in both and run[-1] + 1 in both:
                out |= set(run)
            run = []
        if k is not None:
            run.append(k)
    return out


def _runs(text, toks, idx, chars=None):
    return [w for w, _ in _runs_at(text, toks, idx, chars)]


def _runs_at(text, toks, idx, chars=None):
    """Runs of consecutive tokens, each given as the words of the side that quoted them (no stop or separator it did not
    quote), with their character span in the text: a short run such as "and" is placed where it was compared, not at its
    first occurrence (CA-9, unit 11.3, SFU-11.3-58.2)."""
    out, cur = [], []
    for k in sorted(idx):
        if cur and k != cur[-1] + 1:
            out.append(cur)
            cur = []
        cur.append(k)
    if cur:
        out.append(cur)
    res = []
    for r in out:
        a, b = toks[r[0]][0], toks[r[-1]][1]
        if chars:
            inside = [c for c in range(a, b) if c in chars]
            if inside:
                a, b = inside[0], inside[-1] + 1
        w = text[a:b]
        lead = len(w) - len(w.lstrip())
        res.append((w.strip(), [a + lead, a + lead + len(w.strip())]))
    return res


def compare(ws, R, rd):
    h = rd["header"]
    kind = h.get("kind")
    diffs = []
    if kind == "source":
        for x in rd["results"]:
            s = R["S"].get(x["item"])
            if not s:
                continue
            t, toks = s["text"], _tokens(s["text"])
            rw = [w for q in x.get("required") or [] for w in (words_of(q) if isinstance(q, dict) else words_of(q))]
            uw = [w for q in x.get("undecided") or [] for w in (words_of(q) if isinstance(q, dict) else words_of(q))]
            ww = [w for p in M.cur(R, s["id"]) if p.get("type") == "requirement" for w in words_of(p)]
            reader, undecided, writer = _cover(t, toks, rw), _cover(t, toks, uw), _cover(t, toks, ww)
            lone = _lone_connectives(t, toks, reader ^ writer, reader & writer)
            reader, writer = reader - lone, writer - lone
            closed, cw = set(), []
            for i in M.issues_on(R, s["id"]):
                if i.get("status") == "closed":
                    for it in i.get("items") or []:
                        if it.get("ref") == s["id"] and it.get("as") == "question":
                            cw += words_of(it) or [t]
            closed = _cover(t, toks, cw)
            for words, at in _runs_at(t, toks, ((reader | undecided) ^ writer) & closed, _chars(t, cw)):
                diffs.append({"item": s["id"], "difference": "words a closed issue has in question", "words": words, "at": at,
                              "settle": "by its answer, by lookup; counted"})
            for words, at in _runs_at(t, toks, reader - writer - closed, _chars(t, rw)):
                diffs.append({"item": s["id"], "difference": "required by the reader only", "words": words, "at": at,
                              "settle": "part added, marked as added by the reading; the writer's part of another type on these words cut"})
            for words, at in _runs_at(t, toks, writer - reader - closed - undecided, _chars(t, ww)):
                diffs.append({"item": s["id"], "difference": "required by the writer only", "words": words, "at": at,
                              "settle": "kept, counted; removed only by an answer"})
            for words, at in _runs_at(t, toks, undecided - writer - closed, _chars(t, uw)):
                diffs.append({"item": s["id"], "difference": "the reader's undecided", "words": words, "at": at,
                              "settle": "`open` part with an issue"})
    elif kind in ("requirement", "third"):
        for x in rd["results"]:
            fs = x.get("findings") or []
            whats = [f.get("what") for f in fs]
            seen = {}
            for f in fs:
                w = f.get("what")
                seen[w] = seen.get(w, 0) + 1
                # one difference per finding: two findings of one kind on an item are two differences (pair run gap, F-317b)
                name = w if whats.count(w) == 1 else f"{w} ({seen[w]} of {whats.count(w)})"
                diffs.append({"item": x["item"], "difference": name, "words": f.get("words"), "kinds": f.get("kinds"),
                              "settle": "corrected once and read again, or an issue of its family" if kind == "requirement"
                              else "corrected or raised; counted as yield"})
            r = R["REQ"].get(x["item"])
            if r and x.get("method") and x["method"] != r.get("method"):
                diffs.append({"item": x["item"], "difference": f"method: writer {r.get('method')}, reader {x['method']}",
                              "settle": "the reader applies the four questions again; that result stands"})
    elif kind == "figure":
        def key(i):
            return (i.get("figure") or i.get("item"), tuple(i.get("labels") or []), i.get("relation"), i.get("direction"))
        figs = set(rd["header"].get("items") or []) or {x.get("item") for x in rd["results"]}
        first = {key(i): i for i in R["items"] if i.get("figure") in figs}
        second = {key({**x, "figure": x["item"]}): x for x in rd["results"]}
        for k in sorted(set(first) | set(second), key=str):
            a, b = first.get(k), second.get(k)
            if a and b and a.get("sure") == "yes" and b.get("sure") == "yes":
                continue
            why = "one reading only" if not (a and b) else "unsure in a reading"
            diffs.append({"item": k[0], "difference": why, "fact": (a or b).get("fact"), "settle": "the item is `unsure`"})
    elif kind == "context":
        # a name of draft 1 is its row name or an other name the row records with its sameness (§4.2 "Names")
        rows = {c["name"]: c for c in R["context"]}
        alias = {}
        for c in R["context"]:
            for o in c.get("other_names") or []:
                n = o.get("name") if isinstance(o, dict) else o
                if n and (not isinstance(o, dict) or "unsure" not in str(o.get("sameness", ""))):
                    alias.setdefault(n, c["name"])
        alias.update({n: n for n in rows})

        def canon(n):
            return alias.get(n, n) if isinstance(n, str) else n
        draft2 = {}
        for x in rd["results"]:
            draft2.setdefault(canon(x["item"]), x)
        for n in sorted(set(draft2) | set(rows)):
            a, b = rows.get(n), draft2.get(n)
            if not a or not b:
                diffs.append({"item": n if a else b["item"], "difference": "row in one draft only", "settle": "an issue on the row, put on V1"})
                continue
            part = a.get("part") or b.get("part")

            def norm(x, f):
                v = x.get(f) or None
                if f == "side":
                    # §4.2 gives a side to edge parts; an outside element is outside without one (L4, F-a351)
                    return "outside" if v is None and part == "outside" else v
                # a far end given as one name or as a list of names is the same far end (L4, F-a351)
                v = [v] if isinstance(v, str) else v
                return tuple(sorted(canon(e) for e in v)) if v else None
            for f in ("side", "far_end"):
                if norm(a, f) != norm(b, f):
                    diffs.append({"item": n, "difference": f"different {f}", "settle": "an issue on the row, put on V1"})
            da = {e.get("direction") for e in a.get("entries") or []}
            db = {e.get("direction") for e in b.get("entries") or []}
            if da != db:
                diffs.append({"item": n, "difference": "different direction", "settle": "an issue on the row, put on V1"})
    return diffs


# ---- currency (§7.3: three occasions)

def _row(c):
    return {k: v for k, v in c.items() if k != "by"} if c else None


def _source_rows(R, sid):
    """Context and condition rows whose change selects the statement (§4.2): its Text holds one of their names, or the ground
    or kind of one of its parts names them."""
    s = R["S"].get(sid)
    if not s:
        return set()
    out = set()
    for c in R["context"]:
        if any(store.holds_name(M.stmt_all(s), n) for n in M.row_names(R, c["name"])) or any(
                c["name"] in (p.get("names") or []) for p in M.cur(R, sid)):
            out.add(("context", c["name"]))
    for d in R["conditions"]:
        if store.holds_name(M.stmt_all(s), d["dimension"]):
            out.add(("condition", d["dimension"]))
    return out


def _rests(R, sid):
    """The statements outside it on which the types of a statement's parts rest (§5.2; `rests_on`)."""
    return {x for p in M.cur(R, sid) for x in p.get("rests_on") or []}


def _sig_source(R, sid, rows=None, rests=None):
    """The inputs of a source reading: the statement, what it stands under, the start conditions, the rows that select it.
    Not its parts: a change of parts leaves the reading current (§7.3, G1-42); a row that a new part names and that did not
    change is no input changed (pair run gap, F-0309)."""
    s = R["S"].get(sid)
    if not s:
        return None
    under = [R["S"][h].get("text") for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")] if h and h in R["S"]]
    rows = _source_rows(R, sid) if rows is None else rows
    rv = {f"{k}:{n}": _row(R["CTX"].get(n) if k == "context" else R["COND"].get(n)) for k, n in sorted(rows)}
    start = [(x.get("field"), x.get("words")) for x in R["start"] if x.get("field") != "methodology"]
    # a statement a part's type rests on, reworded (a new source version, §7.4; G1-43): compared by its text at both
    # revisions, so recording `rests_on` (the migration) changes nothing
    rests = _rests(R, sid) if rests is None else rests
    rt = {x: M.stmt_all(R["S"][x]) if x in R["S"] else None for x in sorted(rests)}
    return M.jdump({"text": s.get("text"), "cells": s.get("cells"), "under": under, "rows": rv, "start": start, "rests_on": rt})


def _sig_req(R, rid):
    r = R["REQ"].get(rid)
    if not r:
        return None
    cited = sorted({c["statement"] for c in r.get("citations") or [] if c.get("statement")})
    parts = {}
    for c in r.get("citations") or []:
        sid = c.get("statement")
        if sid:
            parts.setdefault(sid, sorted(M.jdump({k: p.get(k) for k in ("words", "type", "kind", "ground")})
                                         for p in M.cur(R, sid) if store.overlaps(R["S"].get(sid), words_of(p), words_of(c))))
    under = {}
    for sid in cited:
        s = R["S"].get(sid) or {}
        under[sid] = [R["S"][h].get("text") for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")]
                      if h and h in R["S"]]
    answers = {a: M.answer_words(R["ISS"].get(a, {})) for a in r.get("answers") or []}
    conds = {d: _row(R["COND"].get(d)) for d in M.where_dims(r.get("text"))}
    return M.jdump({"text": r.get("text"), "object": r.get("object"), "citations": r.get("citations"),
                    "statements": {s: R["S"].get(s, {}).get("text") for s in cited}, "parts": parts, "under": under,
                    "answers": answers, "conditions": conds})


def _sig_figure(R, fid):
    s = R["S"].get(fid)
    return M.jdump(s) if s else None


def _sig_context(R, _):
    # §7.3: the version of each analysed source; a source kept for reference is not read (§7.1), so its record is no input
    return M.jdump({"sources": [(s.get("id"), s.get("sha256")) for s in R["sources"] if s.get("analysed", True)],
                    "start": [(x.get("field"), x.get("words")) for x in R["start"] if x.get("field") != "methodology"]})


def _sig_a10(R, name):
    sel = M.sel_name(R, name)
    f = {}
    for sid in sel["statements"]:
        f[sid] = sorted(w for p in M.cur(R, sid) if p.get("type") == "requirement" for w in words_of(p))
    for rid in sel["requirements"]:
        f[rid] = [R["REQ"][rid].get("text"), M.where_dims(R["REQ"][rid].get("text"))]
    return M.jdump(f)


SIG = {"source": _sig_source, "requirement": _sig_req, "figure": _sig_figure, "context": _sig_context, "a10": _sig_a10}

# what a second reading is asked, by the kinds of a third reading's findings (§7.3 "A verification fails")
ASKED = {"source": {"typed against normative meaning"},
         "requirement": {"words added, changed or lost", "two properties in one", "part not carried", "not verifiable as written"}}
FOUND_AS = {"added": "words added, changed or lost", "changed": "words added, changed or lost", "lost": "words added, changed or lost",
            "not single": "two properties in one", "part not carried": "part not carried", "not usable alone": "not verifiable as written",
            "no observation": "not verifiable as written"}


def _ancestor(ws, a, b):
    """Revision a is b or an ancestor of b."""
    if a == b:
        return True
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=ws, capture_output=True).returncode == 0


def _standing(R, rd):
    """The findings of a third reading that stand (§11.3): each (item, finding, settlement), settled `corrected` or raised in
    an issue."""
    names = {rd["file"], rd["header"].get("reading"), rd["file"][:-6]}
    out = []
    for x in rd["results"]:
        fs = x.get("findings") or []
        whats = [f.get("what") for f in fs]
        seen = {}
        for f in fs:
            w = f.get("what")
            seen[w] = seen.get(w, 0) + 1
            name = w if whats.count(w) == 1 else f"{w} ({seen[w]} of {whats.count(w)})"
            st = [y for y in R["settlements"] if y.get("reading") in names and y.get("item") == x.get("item")
                  and str(y.get("difference", "")).startswith(str(name))]
            if st and str(st[-1].get("settled", "")).startswith(("corrected", "issue ")):
                out.append((x.get("item"), f, st[-1]))
    return out


def _item_changed(R_then, R_now, item):
    if item in R_now["REQ"] or item in R_then["REQ"]:
        a, b = R_then["REQ"].get(item) or {}, R_now["REQ"].get(item) or {}
        return (a.get("text"), a.get("method"), a.get("withdrawn")) != (b.get("text"), b.get("method"), b.get("withdrawn"))
    pa = sorted(M.jdump({k: p.get(k) for k in ("words", "type", "kind", "ground")}) for p in M.cur(R_then, item))
    pb = sorted(M.jdump({k: p.get(k) for k in ("words", "type", "kind", "ground")}) for p in M.cur(R_now, item))
    return pa != pb


def occasions(ws, R, cache):
    """{(reading kind, item): [why]} for the second and the third occasion of §7.3: a verification that fails, settled by a
    change of the item; new evidence that challenges a result (a cause that can recur, with its selector; a finding reference
    settled by a revision that changes a reading)."""
    out = {}
    for rd in R["readings"]:
        if rd["header"].get("kind") != "third":
            continue
        rev = rd["header"].get("revision")
        if rev not in cache:
            cache[rev] = store.load(ws, rev)
        for item, f, st in _standing(R, rd):
            kinds = set(f.get("kinds") or [])
            for rk, asked in ASKED.items():
                if not kinds & asked:
                    continue
                changed = str(st.get("settled", "")).startswith("corrected") or (
                    (lambda m: bool(m) and not M.not_closed(R["ISS"].get(m.group(1), {"status": "open"}))
                     and _item_changed(cache[rev], R, item))(re.match(r"issue (I-[0-9a-f]{4})", str(st.get("settled", "")))))
                if changed:
                    out.setdefault((rk, item), []).append(("verification failed", rd["file"], rev))
            if st.get("recurs") and st.get("selector") and st.get("reading_kind") in ("source", "requirement"):
                try:
                    sel = ([s["id"] for s in M.scope_stmts(R, st["selector"])] if st["reading_kind"] == "source"
                           else [r["id"] for r in M.scope_reqs(R, st["selector"])])
                except store.Refused:
                    sel = []
                for x in sel:
                    out.setdefault((st["reading_kind"], x), []).append(("new evidence", rd["file"], rev))
    for f in R["findings"]:
        if M.settled(f) and f.get("reading_kind") in ("source", "requirement"):
            for x in f.get("items") or []:
                out.setdefault((f["reading_kind"], x), []).append(("new evidence", f["id"], f["settled_by"]["revision"]))
    return out


def currency(ws, R, cache=None):
    """Per (kind, item) the latest reading, and whether it is current; withdrawn requirements need none."""
    cache = cache if cache is not None else {}
    latest = {}
    for rd in R["readings"]:
        kind = rd["header"].get("kind")
        for x in rd["results"]:
            latest[(kind, x.get("item"))] = rd
    occ = occasions(ws, R, cache)
    out = []
    for (kind, item), rd in sorted(latest.items(), key=lambda kv: (kv[0][0] or "", str(kv[0][1]))):
        if kind == "third":
            continue
        if kind == "requirement" and item in R["REQ"] and not M.live(R["REQ"][item]):
            continue
        fn = SIG.get(kind)
        if not fn:
            continue
        rev = rd["header"].get("revision")
        if rev not in cache:
            cache[rev] = store.load(ws, rev)
        if kind == "source":
            rows = _source_rows(cache[rev], item) | _source_rows(R, item)
            rests = _rests(cache[rev], item) | _rests(R, item)
            then, now = _sig_source(cache[rev], item, rows, rests), _sig_source(R, item, rows, rests)
        else:
            then, now = fn(cache[rev], item), fn(R, item)
        changed = []
        if then != now:
            a, b = (json.loads(x) if x else {} for x in (then, now))
            changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k)) if isinstance(a, dict) and isinstance(b, dict) and \
                kind not in ("figure", "a10") else [{"figure": "figure statement", "a10": "selection or its fields"}.get(kind, "item")]
            if now is None:
                changed = ["item gone"]
        for why, src, srev in occ.get((kind, item), []):
            # the occasion reaches the readings made before the evidence, not a reading made again after it
            if rev and srev and _ancestor(ws, rev, srev):
                changed.append(f"{why} ({src})")
        out.append({"kind": kind, "item": item, "reading": rd["file"], "current": not changed and now is not None,
                    "inputs_changed": changed})
    return out


def not_read(R):
    """Statements with parts and live requirements with no reading of their kind."""
    read = {(rd["header"].get("kind"), x.get("item")) for rd in R["readings"] for x in rd["results"]}
    out = [("source", s) for s in sorted(R["PARTS"]) if ("source", s) not in read]
    out += [("requirement", r["id"]) for r in R["requirements"] if M.live(r) and ("requirement", r["id"]) not in read]
    return out


# ---- audit of a transcript

def tool_calls(path):
    calls = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("type") == "tool_use" and "name" in x:
                calls.append((x["name"], x.get("input") or {}))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                walk(json.loads(line))
            except json.JSONDecodeError:
                continue
    return calls


# a real path in a command: an absolute path under a root directory, or a relative path into the records or packets;
# a slash inside quoted text ("ADC/DAC", "T0/R0") is not a path (L3 run, TC-10: the audit flagged such text)
_ABS = re.compile(r"(?<![\w.~-])/(?:home|tmp|etc|root|var|opt|mnt|srv|usr|dev)(?:/[^\s'\"<>|;&)(]*)?")
_REL = re.compile(r"(?<![\w/.-])(?:\.\./)*(?:syr/(?:records|packets)[^\s'\"<>|;&)(]*)")
_W_PY = re.compile(r"open\([^)]*records[^)]*,\s*['\"][wax]")
_W_SH = re.compile(r"(>>?\s*[^\s|;&]*syr/records|\bsed\s+-i[^|;&\n]*syr/records|\btee\b[^|;&\n]*syr/records"
                   r"|\b(?:mv|cp|rm)\b[^|;&\n]*syr/records)")


def _cmd_paths(cmd, cwd):
    out = _ABS.findall(cmd)
    out += [str((Path(cwd) / m).resolve()) if cwd else m for m in _REL.findall(cmd)]
    return out


def audit(path, role, packet=None, ws=None):
    """Files read or written per tool call, and breaches: a reader that opens anything outside its packet (its `work/`
    included in the packet), the methodology file and the tool; a writer that writes the records not through `put`."""
    files, breaches, selections = [], [], []
    pk = str(Path(packet).resolve()) if packet else None
    tool = str(Path(__file__).resolve().parent)
    root = str(Path(pk).parents[2]) if pk else None  # the workspace root, entered to run the submit
    # the reader's own tool output the harness spilled to a file and named in a result of this transcript (L4 s61r: a false
    # positive), and the methodology repository the tool reads process.md from (named in SYR_METHODOLOGY_REPO=...)
    own = set(re.findall(r"(?:saved to|Full output saved to):?\s*(/[^\s\"'<>\\]+)", Path(path).read_text(encoding="utf-8")))
    meth = {m.rstrip("/") for m in re.findall(r"SYR_METHODOLOGY_REPO=['\"]?(/[^\s'\"]+)", Path(path).read_text(encoding="utf-8"))}

    # the tool the packet's README names for the submit (the reader may run another clone's tool than the auditor's)
    named = set()
    if pk and (Path(pk) / "README.md").is_file():
        named = {str(Path(x).resolve().parent) for x in re.findall(r"python3 (/\S+/syr\.py)", (Path(pk) / "README.md").read_text())}

    def inside(p):
        if p.startswith("/dev/"):
            return True
        if any(str(Path(p).resolve()).startswith(t) for t in named):
            return True
        rp = str(Path(p).resolve())
        return bool(pk and (rp == pk or rp.startswith(pk + "/"))) or Path(p).name == "process.md" or rp.startswith(tool) \
            or rp.startswith("/dev/") or rp.startswith("/usr/") or (root is not None and rp == root) \
            or p in own or rp in own or p.rstrip("/") in meth
    if role == "reader" and pk:
        mp = Path(pk) / "meta.json"
        want = json.loads(mp.read_text()).get("launch") if mp.is_file() else None
        got = first_prompt(path)
        if want and (got or "").strip() != want.strip():
            breaches.append(f"prompt: the reader was not started with the tool's launch text ({(got or '')[:80]!r}…)")
    for name, inp in tool_calls(path):
        if name == "SubagentHandback":
            continue
        p = inp.get("file_path") or inp.get("path") or inp.get("notebook_path")
        cmd = inp.get("command")
        if p:
            files.append((name, p))
        if cmd:
            files.append((name, cmd))
            if re.search(r"(?:syr\.py|\$\{?SYR\}?)\s+(?:sel|get|find)\b", cmd):
                selections.append(cmd)
        if role == "reader":
            if p and not inside(p):
                breaches.append(f"{name} {p}: outside the packet" + (" (scratch: use the packet's work/)" if p.startswith("/tmp") else ""))
            if name in ("Write", "Edit", "NotebookEdit", "MultiEdit") and p and not str(Path(p).resolve()).startswith(str(Path(pk or "/nonexistent") / "work")):
                breaches.append(f"{name} {p}: a reader writes only its working files in the packet's work/ and its result through `reading submit`")
            if cmd:
                for q in _cmd_paths(cmd, root):
                    if not inside(q):
                        breaches.append(f"Bash {q}: outside the packet" + (" (scratch: use the packet's work/)" if q.startswith("/tmp") else ""))
        elif role == "writer":
            if name in ("Write", "Edit", "NotebookEdit", "MultiEdit") and p and "syr/records" in p:
                breaches.append(f"{name} {p}: a write to the records not through `put`")
            if cmd and (_W_PY.search(cmd) or _W_SH.search(cmd)):
                m = _W_PY.search(cmd) or _W_SH.search(cmd)
                breaches.append(f"Bash …{cmd[max(0, m.start() - 40):m.end() + 20]}…: a write to the records not through `put`")
    breaches = list(dict.fromkeys(breaches))
    return {"files": files, "breaches": breaches, "selections": selections}
