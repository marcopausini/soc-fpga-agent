"""WI-050 S3: the view of one procedure of the software page, static (no step player: S4).

`render_procedure(data, proc_id, refs=None) -> html` renders one procedure of `software.json` (from
`software_reader.py`): black box, sequence diagram (SVG laid out here, at build time), the C-procedure and
test-procedure slots, open points and issues. The lead session hooks it into `software.html` at `#<procedure id>`.

Identifiers are link targets only. Their names come from `refs` (identifier -> {kind, label, ...}), built by
`build_refs(P)` from the loader (`loader.Project`); without `refs`, an identifier shows as "not stated" and goes to
`findings`. `python3 sw_procedure.py [--project <the project repository>] [--data <software.json>] [--out <folder>]` writes
`<out>/sw-procedure-preview.html` for one procedure with the page frame of `common.py` and the shared `assets/`.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

from common import esc, short, plain, page_head, topbar, load

HERE = Path(__file__).resolve().parent
LEVEL = {'user-goal': 'user goal', 'summary': 'summary goal', 'subfunction': 'subfunction'}

# ----------------------------------------------------------------------------- names of identifiers

def build_refs(P):
    """Identifier -> {kind, label[, owner, status, href]} from the work products the loader reads."""
    refs = {}
    for rid, r in P.req.items():
        refs[rid] = {'kind': 'requirement', 'label': plain(r.get('text_w') or r.get('row_text') or ''),
                     'href': f'requirements.html#{rid}'}
    for iid, i in P.issues.items():
        refs[iid] = {'kind': 'issue', 'label': plain(i['question']), 'owner': i.get('owner') or '',
                     'status': i.get('status') or '', 'href': f'requirements.html#{iid}', 'file': i['file']}
    for sid, d in P.sd.items():
        refs[sid] = {'kind': 'decision', 'label': plain(d.get('question') or ''), 'href': f'system.html#{sid}'}
    files = {}
    for rc, f in (getattr(P, 'rc', None) or {}).items():
        if f not in files:
            try:
                doc = load(P.sfu / 'arch/recovery' / f)
                files[f] = {x.get('id'): x for x in ((doc or {}).get('candidates') if isinstance(doc, dict) else doc) or []
                            if isinstance(x, dict)}
            except Exception:                   # an unreadable recovery file: no name read
                files[f] = {}
        name = ((files[f].get(rc) or {}).get('content') or {}).get('name')
        refs[rc] = {'kind': 'recovery case', 'label': plain(name) if name else '', 'href': f'../arch/recovery/{f}#{rc}'}
    for oid, s in P.scenarios.items():
        refs[oid] = {'kind': 'scenario', 'label': plain(s.get('name') or ''), 'href': f'system.html#{oid}'}
    return refs


class Names:
    """Looks up the name of an identifier; a missing one is 'not stated' and a finding."""

    def __init__(self, refs, proc_id, procs):
        self.refs, self.pid, self.procs = refs or {}, proc_id, procs
        self.findings = []

    def ref(self, tid, src, kind=None):
        r = self.refs.get(tid)
        if r and r.get('label'):
            return r
        self.findings.append({'file': src.split('#')[0], 'key': src.split('#')[-1],
                              'what': f'{self.pid}: no name for the {kind or "identifier"} {tid} in the data given to the view'})
        return {'kind': kind or '', 'label': '', 'href': (r or {}).get('href')}

    def link(self, tid, src, kind=None, n=70, cls='id'):
        r = self.ref(tid, src, kind)
        label = short(r['label'], n) if r['label'] else 'not stated'
        title = r['label'] or 'name not stated'
        href = r.get('href') or (f'requirements.html#{tid}' if kind in ('requirement', 'issue') else None)
        if href:
            return f'<a class="{cls}" href="{esc(href)}" title="{esc(title)}">{esc(label)}</a>'
        return f'<span class="{cls}" title="{esc(title)}">{esc(label)}</span>'


def V(x):
    """The value of a {v, src} cell, or None."""
    return x.get('v') if isinstance(x, dict) else x


# ----------------------------------------------------------------------------- sequence diagram

CH = {'sans': 6.9, 'mono': 7.6}            # mean glyph width at 13 px, for the build-time line breaks


def wrap(text, width_px, font='sans'):
    n = max(8, int(width_px / CH[font]))
    lines, cur = [], ''
    for w in str(text).split():
        if cur and len(cur) + 1 + len(w) > n:
            lines.append(cur)
            cur = w
        else:
            cur = f'{cur} {w}' if cur else w
    if cur:
        lines.append(cur)
    return lines or ['']


INVOKE_NAMES = {}   # procedure id -> name, set by render_procedure (an invoke step shows the name, not the identifier)
EXCLUDED = {'elements': set(), 'invokes': set()}   # the thread's excludes (arch/threads/<thread>.yaml), set by software.py
SW_ISSUES = {'answer': set(), 'wait': set()}   # issue ids the release README lists for the SW team, set by software.py
METHODS = {}        # method id -> software.json method, set by render_procedure (a call step shows its registers and value)


def step_regs(s):
    """(heading, [html]) for a call step: the registers its method writes or reads and the value formula, as spec.yaml states them."""
    if s.get('kind') != 'call':
        return None
    from sw_drivers import reg_text
    m = METHODS.get(V(s.get('call')))
    if m is None:
        return 'Registers', ['not stated (no method specification)']
    acc = V(m.get('access'))
    head = {'write': 'Registers written', 'read': 'Registers read'}.get(acc, 'Registers')
    regs = m.get('registers')
    out = [reg_text(r) for r in regs] if isinstance(regs, list) and regs else (['none'] if isinstance(regs, list) else ['not stated'])
    vf = m.get('value_formula')
    if isinstance(vf, list) and vf:
        out += [f'<span class="swp-val">value</span> <span class="mono">{esc(V(f))}</span>' for f in vf if V(f)]
    elif acc == 'write':
        out.append('<span class="swp-val">value</span> not stated')
    return head, out


def named(text):
    """A procedure identifier in quoted text shown by the procedure's name (exact lookup; unknown ids stay)."""
    if not text:
        return text
    return re.sub(r'\b(?:OPS|WSF)-\d+\b', lambda m: f'“{INVOKE_NAMES[m.group(0)]}”' if INVOKE_NAMES.get(m.group(0)) else m.group(0), text)


def step_label(s):
    k = s.get('kind')
    if k == 'call':
        args = ', '.join(f"{V(a['name'])} = {V(a['value'])}" for a in s.get('arguments') or [])
        return f"{V(s['call'])}({args})", 'mono'
    if k == 'reply':
        return named(V(s.get('reply'))) or 'not stated', 'sans'
    if k == 'invoke':                                   # a step that runs another procedure: no `to` lifeline
        args = '; '.join(f"{V(a['name'])} = {V(a['value'])}" for a in s.get('arguments') or [])
        return ('invokes ' + (INVOKE_NAMES.get(V(s.get('invoke'))) or 'a procedure (name not stated)')
                + (f' ({args})' if args else '')), 'sans'
    return named(V(s.get('message'))) or 'not stated', 'sans'


def short_label(s):
    """The diagram's label of a step: the first clause of the text as written (up to ':' ';' or ', after'), a call by its
    method and parameter names; the full text stays in the step panel and the hover title."""
    k = s.get('kind')
    if k == 'call':
        names = ', '.join(str(V(a['name'])) for a in s.get('arguments') or [])
        return f"{V(s['call'])}({names})", 'mono'
    text, font = step_label(s)
    cut = re.split(r'(?:[:;]\s|,\s(?=after\b)|\s\(|\.\s)', text, maxsplit=1)[0].strip()
    return (cut + ' …' if cut != text.strip() else cut), font


def excluded(s, pid):
    """True when the thread excludes this step: a call to a method of an excluded element, or an excluded invoke."""
    if s.get('kind') == 'call':
        mid = str(V(s.get('call')) or '')
        m = METHODS.get(mid) or {}
        el = {mid.split('.', 1)[0], V((m.get('element') or {}).get('id')), V(m.get('module'))}
        return bool(el & EXCLUDED['elements'])
    if s.get('kind') == 'invoke':
        return (pid, V(s.get('invoke'))) in EXCLUDED['invokes']
    return False


def flat_steps(steps):
    out = []
    for s in steps:
        out.append(s)
        for a in s.get('alternatives') or []:
            out.extend(flat_steps(a.get('outcome') or []))
    return out


def diagram(p, names):
    lls = p.get('lifelines') or []
    col = {V(l['id']): i for i, l in enumerate(lls)}
    for s in flat_steps(p.get('steps') or []):          # a lifeline a step names but the flow's list lacks
        for end in ('from', 'to'):
            if not s.get(end):
                continue
            eid = V(s[end]['id'])
            if eid not in col:
                col[eid] = len(lls)
                lls.append(s[end])
                names.findings.append({'file': s['src'].split('#')[0], 'key': s['src'].split('#')[-1] + '.' + end,
                                       'what': f'{p["id"]["v"]}: step {s["number"]} names {eid}, not in the lifelines'})
    COL, LEFT, TOP, HEAD = (250 if len(lls) <= 5 else 180), 74, 12, 50
    width = LEFT + COL * len(lls) + 10
    cx = lambda i: LEFT + COL * i + COL // 2
    fail = p.get('on_call_failure') or {}
    fcode, ftext = V(fail.get('code')), V(fail.get('text'))
    parts, rows = [], []
    y = TOP + HEAD + 26

    def msg(s, depth):
        nonlocal y
        a = col[V(s['from']['id'])]
        b = col[V(s['to']['id'])] if s.get('to') else a      # an invoke step is a self message
        text, font = short_label(s)
        full = step_label(s)[0]
        ex = excluded(s, V(p['id']))
        if ex:
            text = text + '  · not in this thread'
        x1, x2 = cx(a), cx(b)
        span = max(abs(x2 - x1) - 24, int(COL * 3))
        lines = wrap(text, span, font)
        if s.get('kind') == 'invoke':
            return ref(s, depth)
        fail_tag = False                                   # the bar states the call failure once for every call
        h = 18 * len(lines) + 16
        tx = (x1 + x2) / 2 if a != b else x1 + 60
        g = [f'<g class="q-msg q-{esc(s.get("kind"))}{" q-ex" if ex else ""}" data-step="{esc(s["number"])}" tabindex="0" role="button" '
             f'aria-label="Step {esc(s["number"])}">',
             f'<rect class="q-hit" x="{6 + 10 * depth}" y="{y - 6}" width="{width - 12 - 20 * depth}" height="{h + 6}"/>',
             f'<text class="q-no" x="{12 + 10 * depth}" y="{y + 14}">{esc(s["number"])}</text>']
        for i, ln in enumerate(lines):
            g.append(f'<text class="q-lbl q-{font}" x="{tx}" y="{y + 14 + 18 * i}" text-anchor="middle">{esc(ln)}</text>')
        ay = y + 18 * len(lines) + 6
        if a == b:                                         # a self message
            g.append(f'<path class="q-arr" d="M{x1} {ay} h40 v14 h-40" marker-end="url(#ah)"/>')
            ay += 14
        else:
            dash = ' q-dash' if s.get('kind') == 'reply' else ''
            end = x2 - 6 if x2 > x1 else x2 + 6
            g.append(f'<line class="q-arr{dash}" x1="{x1}" y1="{ay}" x2="{end}" y2="{ay}" marker-end="url(#ah)"/>')
        if fail_tag:
            g.append(f'<text class="q-fail" x="{tx}" y="{ay + 17}" text-anchor="middle"><title>{esc(ftext)}</title>'
                     f'on failure: {esc(fcode)}</text>')
        g.append('</g>')
        parts.append(''.join(g))
        rows.append(s)
        y += h + 8
        for alt in s.get('alternatives') or []:
            frame(alt, depth)

    def ref(s, depth):
        """An invoke step as a UML interaction use: a 'ref' frame across the lifelines, the procedure's name, a link to it."""
        nonlocal y
        pid = V(s.get('invoke'))
        name = INVOKE_NAMES.get(pid) or 'a procedure (name not stated)'
        x0, x1 = LEFT - 4, width - 8 - 10 * depth
        h = 34
        exi = excluded(s, V(p['id']))
        if exi:
            name = name + '  · not in this thread'
        parts.append(f'<g class="q-msg q-invoke{" q-ex" if exi else ""}" data-step="{esc(s["number"])}" tabindex="0" role="button" aria-label="Step {esc(s["number"])}">'
                     f'<rect class="q-hit" x="{6 + 10 * depth}" y="{y - 6}" width="{width - 12 - 20 * depth}" height="{h + 12}"/>'
                     f'<text class="q-no" x="{12 + 10 * depth}" y="{y + 20}">{esc(s["number"])}</text>'
                     f'<rect class="q-ref" x="{x0}" y="{y}" width="{x1 - x0}" height="{h}"/>'
                     f'<path class="q-tab" d="M{x0} {y} h40 v12 l-8 8 h-32 z"/>'
                     f'<text class="q-altk" x="{x0 + 8}" y="{y + 15}">ref</text>'
                     f'<a href="#{esc(pid)}"><text class="q-refn" x="{x0 + 56}" y="{y + 22}">{esc(name)}</text></a></g>')
        rows.append(s)
        y += h + 14
        for alt in s.get('alternatives') or []:
            frame(alt, depth)

    def frame(alt, depth):
        nonlocal y
        inner = alt.get('outcome') or []
        x0, x1 = 3 + 10 * depth, width - 3 - 10 * depth
        cond = named(V(alt.get('condition'))) or 'not stated'
        cshort = re.split(r'(?:[:;]\s|\s\(|\.\s)', cond, maxsplit=1)[0].strip()
        clines = wrap(f'[{cshort}{" …" if cshort != cond.strip() else ""}]', x1 - x0 - 70)[:1]
        top = y
        if len(inner) == 1 and inner[0].get('kind') == 'reply' and not inner[0].get('alternatives'):
            # an alternative that only replies: one line, "alt [condition] → first clause of the reply"
            r = inner[0]
            rs = short_label(r)[0]
            line = f'[{cshort}{" …" if cshort != cond.strip() else ""}]  →  {rs}'
            wl = wrap(line, x1 - x0 - 70)
            line = wl[0] + (' …' if len(wl) > 1 and not wl[0].endswith('…') else '')
            h = 30
            parts.append(f'<g class="q-msg q-alt1" data-step="{esc(r["number"])}" tabindex="0" role="button" '
                         f'aria-label="Step {esc(r["number"])}"><title>{esc(cond)} → {esc(step_label(r)[0])}</title>'
                         f'<rect class="q-hit" x="{x0}" y="{top}" width="{x1 - x0}" height="{h}"/>'
                         f'<rect class="q-frm" x="{x0}" y="{top}" width="{x1 - x0}" height="{h}"/>'
                         f'<path class="q-tab" d="M{x0} {top} h40 v12 l-8 8 h-32 z"/>'
                         f'<text class="q-altk" x="{x0 + 6}" y="{top + 15}">alt</text>'
                         f'<text class="q-cond" x="{x0 + 52}" y="{top + 19}">{esc(line)}</text></g>')
            rows.append(r)
            y += h + 10
            return
        y += 12 + 18 * len(clines) + 6
        for s in inner:
            msg(s, depth + 1)
        if not inner:
            y += 20
        bottom = y
        y += 12
        parts.insert(0, f'<g class="q-alt"><rect class="q-frm" x="{x0}" y="{top}" width="{x1 - x0}" height="{bottom - top}"/>'
                        f'<path class="q-tab" d="M{x0} {top} h40 v12 l-8 8 h-32 z"/>'
                        f'<text class="q-altk" x="{x0 + 6}" y="{top + 15}">alt</text>'
                        + ''.join(f'<text class="q-cond" x="{x0 + 52}" y="{top + 16 + 18 * i}">{esc(c)}</text>'
                                  for i, c in enumerate(clines)) + '</g>')

    for s in p.get('steps') or []:
        msg(s, 0)
    height = y + 10
    heads = []
    for i, l in enumerate(lls):
        nm = V(l.get('name')) or 'not stated'
        nl = wrap(nm, COL - 40)[:2]
        heads.append(f'<g class="q-ll"><line class="q-life" x1="{cx(i)}" y1="{TOP + HEAD}" x2="{cx(i)}" y2="{height}"/>'
                     f'<rect class="q-head" x="{cx(i) - (COL - 30) // 2}" y="{TOP}" width="{COL - 30}" height="{HEAD}" rx="3"/>'
                     f'<title>{esc(nm)}</title>'
                     + ''.join(f'<text class="q-hn" x="{cx(i)}" y="{TOP + (HEAD // 2) + 5 + 17 * (k - (len(nl) - 1) / 2)}" '
                               f'text-anchor="middle">{esc(t)}</text>' for k, t in enumerate(nl)) + '</g>')
    svg = (f'<svg class="seq" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
           f'style="min-width:{int(width * 0.85)}px;max-width:{width}px" '
           f'aria-label="Sequence diagram of {esc(V(p["name"]))}"><defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" '
           f'markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="q-ahp"/></marker></defs>'
           + ''.join(heads) + ''.join(parts) + '</svg>')
    return svg, rows


# ----------------------------------------------------------------------------- the view

def step_detail(s, names, first):
    reqs, iss = [], []
    for t in s.get('traces') or []:
        tid = V(t['target'])
        src = t['target'].get('src', s['src'])
        if t.get('kind') == 'issue':
            iss.append(names.link(tid, src, 'issue', 90))
        elif t.get('kind') == 'requirement':
            reqs.append(names.link(tid, src, 'requirement', 90))
        else:
            reqs.append(names.link(tid, src, t.get('kind'), 90))
    text, font = step_label(s)
    who = (f"{esc(V(s['from']['name']) or 'not stated')} → {esc(V(s['to']['name']) or 'not stated')}" if s.get('to')
           else f"{esc(V(s['from']['name']) or 'not stated')} (invokes a procedure)")
    lst = lambda xs: ''.join(f'<li>{x}</li>' for x in xs) or '<li class="muted">none</li>'
    rg = step_regs(s)
    reg_html = f'<div class="swp-dr"><div class="swp-k">{rg[0]}</div><ul>{lst(rg[1])}</ul></div>' if rg else ''
    return (f'<div class="swp-det" data-step="{esc(s["number"])}"{"" if first else " hidden"}>'
            f'<div class="swp-dh"><span class="swp-no">{esc(s["number"])}</span><span class="swp-who">{who}</span>'
            f'<span class="swp-dc {"mono" if font == "mono" else ""}">{esc(text)}</span></div>'
            f'{reg_html}<div class="swp-dg"><div><div class="swp-k">Requirements</div><ul>{lst(reqs)}</ul></div>'
            f'<div><div class="swp-k">Issues</div><ul>{lst(iss)}</ul></div></div></div>')


def issue_row(tid, src, names):
    r = names.ref(tid, src, 'issue')
    label = short(r['label'], 90) if r['label'] else 'not stated'
    owner = r.get('owner') or 'not stated'
    status = r.get('status') or 'not stated'
    href = r.get('href') or f'requirements.html#{tid}'
    return (f'<li class="swp-iss st-{esc(status.split()[0] if status else "")}"><a class="id" href="{esc(href)}" '
            f'title="{esc(r["label"] or "name not stated")}">{esc(label)}</a>'
            f'<span class="swp-meta"><span class="swp-st">{esc(status)}</span><span class="swp-own" title="Owner, as the issue table states it">'
            f'{esc(owner)}</span></span></li>')


def render_procedure(data, proc_id, refs=None, findings=None):
    """One procedure of software.json as HTML (a <section id="<proc_id>">). `findings`, if a list, gets the gaps."""
    procs = data['procedures']
    p = procs[proc_id]
    names = Names(refs, proc_id, procs)
    INVOKE_NAMES.update({k: V(q.get('name')) for k, q in procs.items()})
    METHODS.update(data.get('methods') or {})
    METHODS.update(data.get('interface_methods') or {})

    # black box
    actor = V((p.get('actor') or {}).get('name')) or 'not stated'
    parents = []
    for g in p.get('parent_goals') or []:
        gid, gn = V(g['id']), V(g['name']) or 'not stated'
        lvl = LEVEL.get(V(g.get('level')), V(g.get('level')) or '')
        a = (f'<a class="id" href="#{esc(gid)}">{esc(gn)}</a>' if gid in procs else esc(gn))
        parents.append(f'{a}' + (f' <span class="muted">({esc(lvl)})</span>' if lvl else ''))
    level = V(p.get('goal_level'))
    bb = [('Actor', esc(actor)), ('Goal level', esc(LEVEL.get(level, level) or 'not stated')),
          ('Trigger', esc(V(p.get('trigger')) or 'not stated')), ('Outcome', esc(V(p.get('outcome')) or 'not stated')),
          ('Parent goal', '<br>'.join(parents) or 'not stated')]
    pre = [V(x) for x in p.get('preconditions') or []]
    if pre:
        bb.insert(2, ('Precondition', '<br>'.join(esc(x) for x in pre)))
    blackbox = ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in bb)

    # sequence diagram
    svg, rows = diagram(p, names)
    details = ''.join(step_detail(s, names, i == 0) for i, s in enumerate(rows))
    note = V(p.get('note'))
    note_html = (f'<span class="swp-note" tabindex="0">Flow note<span class="swp-pop" role="tooltip">{esc(note)}</span></span>'
                 if note else '')
    fail = p.get('on_call_failure') or {}
    fail_html = (f'<span class="swp-fail" title="{esc(V(fail.get("text")) or "")}">on call failure: '
                 f'<b>{esc(V(fail.get("code")))}</b></span>' if V(fail.get('code')) else '')

    # open points and issues: the flow's anchors and the issues its steps trace to
    iss, other = {}, []
    for a in p.get('anchors') or []:
        tid, kind = V(a['target']), a.get('kind')
        if kind == 'issue':
            iss.setdefault(tid, a['target'].get('src'))
        else:
            other.append((tid, kind, a['target'].get('src')))
    for s in flat_steps(p.get('steps') or []):
        for t in s.get('traces') or []:
            if t.get('kind') == 'issue':
                iss.setdefault(V(t['target']), t['target'].get('src'))
    sw, wait, rest = [], [], []
    for tid, src in iss.items():
        r = names.ref(tid, src, 'issue')
        if tid in SW_ISSUES['wait']:                    # the release README's lists win over the owner text
            wait.append(issue_row(tid, src, names))
        elif tid in SW_ISSUES['answer'] or 'software team' in (r.get('owner') or ''):
            sw.append(issue_row(tid, src, names))
        else:
            rest.append(issue_row(tid, src, names))
    anchors = []
    for tid, kind, src in other:
        if kind == 'file reference':
            oid = tid.split('#')[-1]
            if oid in (refs or {}):
                anchors.append(('scenario', names.link(oid, src, 'scenario', 80)))
            else:
                anchors.append(('file', f'<span class="mono">{esc(tid.split("@")[0])}</span>'))
        else:
            anchors.append((kind, names.link(tid, src, kind, 80)))
    anc_html = ''.join(f'<li><span class="swp-kind">{esc(k)}</span>{v}</li>' for k, v in anchors) or '<li class="muted">none</li>'

    slots = ''.join(f'<div class="swp-slot"><span>{t}</span><span class="swp-ny">not yet</span></div>'
                    for t in ('C procedure', 'Test procedure'))

    if findings is not None:
        findings.extend(names.findings)
    pid = esc(proc_id)
    return f'''<section class="swp" id="{pid}" data-procedure="{pid}">
<header class="swp-h"><div class="eyebrow">Procedure</div><h2>{esc(V(p['name']) or 'not stated')}</h2>
<span class="swp-lvl">{esc(LEVEL.get(level, level) or 'not stated')}</span></header>
<div class="swp-grid">
<aside class="swp-side">
<div class="swp-card frame"><div class="swp-ch">Black box</div><dl class="swp-bb">{blackbox}</dl></div>
<div class="swp-card frame"><div class="swp-ch">Realisation</div>{slots}</div>
<div class="swp-card frame"><div class="swp-ch">Issues the software team answers</div>
<ul class="swp-list">{''.join(sw) or '<li class="muted">none among the issues of this flow</li>'}</ul>
<div class="swp-ch">Issues the software team waits for</div>
<ul class="swp-list">{''.join(wait) or '<li class="muted">none among the issues of this flow</li>'}</ul>
<div class="swp-ch">Other issues of this flow</div><ul class="swp-list">{''.join(rest) or '<li class="muted">none</li>'}</ul>
<div class="swp-ch">Anchors</div><ul class="swp-list swp-anc">{anc_html}</ul></div>
</aside>
<div class="swp-main frame">
<div class="swp-bar"><span class="swp-ch">Procedure specification</span><span class="swp-leg"><span class="lg-call">call</span>
<span class="lg-msg">message</span><span class="lg-rep">reply</span></span>{fail_html}{note_html}</div>
<div class="swp-scroll">{svg}</div>
<div class="swp-dets">{details}</div>
</div>
</div>
</section>'''


# ----------------------------------------------------------------------------- preview page

def preview(data, proc_id, refs, modules, out):
    findings = []
    body = render_procedure(data, proc_id, refs, findings)
    name = data['procedures'][proc_id]['name']['v']
    html = (page_head(f'{name} · procedure', css_href='assets/site.css', theme='light')
            .replace('</head>', '<link rel="stylesheet" href="assets/sw_procedure.css">\n</head>')
            + '<body class="swp-page">' + topbar('software', modules) + f'<main class="sheet swp-sheet">{body}</main>'
            + '<script src="assets/sw_procedure.js"></script></body></html>\n')
    out.mkdir(parents=True, exist_ok=True)
    (out / 'assets').mkdir(exist_ok=True)
    for f in ('sw_procedure.css', 'sw_procedure.js'):
        shutil.copy(HERE / 'assets' / f, out / 'assets' / f)
    (out / 'sw-procedure-preview.html').write_text(html, encoding='utf-8')
    return findings


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--project', required=True)
    ap.add_argument('--data', required=True, help='<out>/data/software.json')
    ap.add_argument('--out', required=True)
    ap.add_argument('--procedure', required=True)
    a = ap.parse_args()
    from loader import Project
    P = Project(a.project)
    data = json.loads(Path(a.data).read_text(encoding='utf-8'))
    findings = preview(data, a.procedure, build_refs(P), P.modules, Path(a.out))
    p = data['procedures'][a.procedure]
    print(f'{a.procedure}: {len(flat_steps(p["steps"]))} steps; {len(findings)} findings')
    for f in findings:
        print(f"  {f['file']} | {f['key']} | {f['what']}")


if __name__ == '__main__':
    main()
