"""Page kind: the module page (modules/<module>.html), one per module with arch/modules/<module>/spec.yaml.

Iteration 2 (WI-050, 2026-12-19): an overview first, details on demand. The first screen holds the module as a system
of interest (ISO/IEC/IEEE 42010): its context view after level 1 (arch/model/system.yaml and arch/model/elements/, as
on main), its place in the system, and its life-cycle strip with the states of the home page. The sections below hold
the white box: requirements, specification, registers, driver methods, flows, micro-architecture and RTL, verification,
decisions, issues. Texts of requirements, statements and registers show on hover and click, not on the first screen.

Two baselines are read and named: level 1 (current, candidate) for the context, the flows, the methods and the
allocations; the module specification (spec.md, spec.yaml, regs/, testplan.yaml) as released at sya-<thread>-v1, an
older baseline once the architecture changed after the tag. Where the two differ the page shows both, never a merge.
"""
import html
import json
import re
import subprocess
from collections import OrderedDict, defaultdict
from pathlib import Path

from common import load, THREAD, PROJ, pres, esc, short, plain, as_list, page_head, theme_switch, stale_banner, freshness
from links import Links, kind_word
from states import STATE_LABEL, STATE_WORD, BASE_PATH, lifecycle, wp, legacy_issue

HERE = Path(__file__).resolve().parent
INFERRED = 'State inferred from files and Git tags: no work product records it.'
LOC_WORD = {'PL': 'PL', 'PS': 'PS', 'RFSoC': 'RFSoC block', 'card': 'on the card', 'external': 'external', 'other': ''}
LOC_KIND = {'PL': 'stream', 'PS': 'ctl', 'RFSoC': 'call', 'card': 'ext', 'external': 'ext', 'other': 'ext'}


# ============================================================================= level 1, as the module page reads it

class Level1:
    """System architecture of the whole system (arch/model/system.yaml and arch/model/elements/*.yaml): elements, interfaces,
    clocks, resets, syncs, methods, flows, system decisions and allocations; and the thread file's selection."""

    def __init__(self, D):
        self.D = D
        self.el = D.l1_elements
        l1 = D.l1 or {}
        self.ifaces, self.clocks, self.resets, self.syncs, self.methods = (OrderedDict() for _ in range(5))
        for e in self.el.values():
            f = f'{D.l1_dir}/{e["id"]}.yaml'
            for i in e.get('interfaces') or []:
                self.ifaces.setdefault(i['id'], {**i, 'file': f})
            for key, store in (('clocks', self.clocks), ('resets', self.resets), ('syncs', self.syncs)):
                for c in e.get(key) or []:
                    store.setdefault(c['id'], {**c, 'holder': e['id'], 'file': f, 'sk': key[:-1]})
            for mt in e.get('methods') or []:
                self.methods.setdefault(mt['id'], {**mt, 'file': f})
        ops = {s['id']: s for s in (D.opscon or {}).get('scenarios') or []}
        self.flows = OrderedDict()
        for f in (l1.get('flows') or []) + (l1.get('subfunctions') or []):
            fid = f.get('id') or f.get('scenario')
            o = ops.get(fid, {})
            self.flows[fid] = {**o, **f, 'id': fid, 'name': f.get('name') or o.get('name', ''),
                               'level': f.get('level') or o.get('level', ''), 'actor': f.get('actor') or o.get('actor')}
        self.sd = OrderedDict((d['id'], d) for d in l1.get('decisions') or [])
        self.allocs = l1.get('allocations') or []
        th = D.thread_doc or {}
        self.thread_scen = list(th.get('scenarios') or [])
        self.was = {mp['to']: mp['was'] for mp in th.get('mapping') or [] if mp.get('to')}
        # spec interface (thread model at the tag) -> level-1 interface: the same ends in the same order, else the
        # same pair of ends when only one level-1 interface has it
        self.spec2l1 = {}
        for tid, ti in D.ifaces.items():
            ends = ti.get('ends') or []
            exact = [k for k, v in self.ifaces.items() if v['ends'] == ends]
            pair = [k for k, v in self.ifaces.items() if set(v['ends']) == set(ends)]
            hit = exact[0] if len(exact) == 1 else (pair[0] if len(pair) == 1 else None)
            if hit:
                self.spec2l1[tid] = hit
        self.l12spec = {v: k for k, v in self.spec2l1.items()}
        # the PL and PS blocks (device model part types) and what is allocated to them; the RFSoC holding them; the card
        pt = {e.get('part_type'): k for k, e in self.el.items() if isinstance(e.get('part_type'), str)}
        self.pl_id, self.ps_id = pt.get('programmable_logic'), pt.get('processing_system')
        self.pl_roots = {self.pl_id} | {k for k, e in self.el.items() if e.get('allocated_to') == self.pl_id and self.pl_id}
        self.ps_roots = {self.ps_id} | {k for k, e in self.el.items() if e.get('allocated_to') == self.ps_id and self.ps_id}
        self.rfsoc = (self.el.get(self.pl_id) or {}).get('parent')
        self.card = (D.ptree.get(self.rfsoc) or {}).get('parent')
        self.containers = (self.pl_roots | self.ps_roots | {self.rfsoc, self.card}) - {None}

    def name(self, eid):
        if eid in self.el:
            return self.el[eid].get('name', eid)
        if eid in self.D.ptree:
            return self.D.ptree[eid].get('name', eid)
        return self.D.name(eid)

    def chain(self, eid):
        out, cur = [], eid
        while cur and cur not in out:
            out.append(cur)
            cur = (self.el.get(cur) or {}).get('parent')
        return out

    def place(self, eid):
        """Where an element sits: PL, PS, RFSoC (a block of the RFSoC), card, external."""
        if eid in self.el:
            ch = set(self.chain(eid))
            if ch & self.pl_roots:
                return 'PL'
            if ch & self.ps_roots:
                return 'PS'
            if self.rfsoc in ch and eid != self.rfsoc:
                return 'RFSoC'
        p = self.D.ptree.get(eid)
        if p:
            if p.get('kind') == 'external':
                return 'external'
            if self.card and (p.get('parent') == self.card or eid == self.card):
                return 'card'
        return 'other'

    @staticmethod
    def consumes(store, m):
        return [c for c in store.values()
                if any(str(x) == m or str(x).startswith(m + '.') for x in c.get('consumers') or [])]


def context_model(D, V, m):
    """The neighbours of module m at system architecture, each interface with its side and, where the module specification has the
    interface, the direction of its ports; the clocks, resets and syncs it consumes, by source; its children."""
    spec = D.specs[m]
    sp_if = {i['id']: i for i in spec.get('interfaces') or []}
    items = []
    for iid, i in V.ifaces.items():
        ends = i.get('ends') or []
        if m not in ends:
            continue
        other = next((x for x in ends if x != m), m)
        loc = V.place(other)
        sid = iid if iid in sp_if else V.l12spec.get(iid)
        sid = sid if sid in sp_if else None
        ports = (sp_if.get(sid) or {}).get('ports') or []
        dirs = {p.get('direction') for p in ports}
        direction = 'in' if dirs == {'in'} else 'out' if dirs == {'out'} else 'both' if dirs else None
        side = 'top' if loc == 'PS' else ('left' if ends[0] == other else 'right')
        items.append({'id': iid, 'other': other, 'loc': loc, 'side': side, 'spec': sid, 'dir': direction,
                      'ports': ports, 'items': i.get('items') or [], 'basis': i.get('basis') or [],
                      'methods': i.get('methods') or [], 'file': i['file'], 'kind': LOC_KIND.get(loc, 'ext')})
    first = {}
    for it in items:                                  # one box per element: all its interfaces on the side of the first
        first.setdefault(it['other'], it['side'])
    for it in items:
        it['side'] = first[it['other']]
    mapped = {it['spec'] for it in items if it['spec']}
    spec_only = [s for s in sp_if if s not in mapped]
    sigs = OrderedDict()
    for store in (V.clocks, V.resets, V.syncs):
        for c in V.consumes(store, m):
            src = c.get('source') if isinstance(c.get('source'), str) else c['holder']
            sigs.setdefault(src, []).append(c)
    children = [x for x, v in V.el.items() if v.get('parent') == m]
    return {'items': items, 'spec_only': spec_only, 'sigs': sigs, 'children': children}


# ============================================================================= links of a module page

class ModLinks(Links):
    """Links of one module page: its own items in the page (#id), system architecture items in the system explorer, the other
    modules on their pages; the rest as the shared Links resolves them."""

    def __init__(self, D, V, me, local=None):
        super().__init__(D, 'module', local=local or {})
        self.V, self.me = V, me
        self.shown_flows = set()
        self.frozen = None
        self.labels = {}
        self.in_prose = False

    def module_href(self, m, anchor=None):
        a = anchor or m
        return '#' + a if m == self.me else f'{m}.html#{a}'

    def element_href(self, e):
        if e == self.me:
            return '#' + e
        if e in self.D.specs:
            return f'{e}.html#{e}'
        return f'{self.sys_page}#{e}'

    def label(self, tok):
        """The words a reader sees for a reference identifier (WI-062 round 1: identifiers never as text)."""
        D, V = self.D, self.V
        if tok in self.labels:
            return self.labels[tok]
        if tok in D.issues:
            return words(D.issues[tok]['question'])
        if tok in D.req:
            return words(D.req[tok].get('text_w', ''))
        if tok in D.sid2id and D.sid2id[tok] in D.req:
            return words(D.req[D.sid2id[tok]].get('text_w', ''))
        if tok in V.flows:
            return clip(V.flows[tok].get('name', ''), LABEL_N)
        if tok in D.keys:
            return D.keytext.get(tok) or f'{D.keys[tok][0]} · {D.keys[tok][1]}'
        if tok in V.sd:
            return words(V.sd[tok].get('question', ''))
        if str(tok).startswith('RC-'):
            return 'recovery candidate'
        if tok in V.el:
            return V.name(tok)
        if tok in D.ptree:
            return D.ptree[tok].get('name', '')
        if tok in getattr(D, 'scenarios', {}):
            return clip(D.scenarios[tok].get('name', ''), LABEL_N)
        return ''

    def a(self, tok, text=None, cls=''):
        hd, _, rest = str(tok).partition('.')
        if text is None and rest and is_ref(hd):           # a method of an element with an opaque key: its name
            text = f'{self.V.name(hd)}.{rest}'
        if text is None and is_ref(tok):
            lab = ('issue' if self.in_prose and tok in self.D.issues else self.label(tok)) or 'text not stated'
            if lab:
                r = self.resolve(tok)
                if not r:
                    return f'<span class="id ref" data-ref="{esc(tok)}" title="{esc(tok)}">{esc(lab)}</span>'
                href, kind, title = r
                return (f'<a class="id ref k-{kind} {cls}" data-ref="{esc(tok)}" href="{esc(href)}" '
                        f'title="{esc(tok + (" · " + title if title else ""))}">{esc(lab)}</a>')
        return super().a(tok, text, cls)

    def linkify(self, s_):
        self.in_prose = True
        try:
            return super().linkify(s_)
        finally:
            self.in_prose = False

    def count(self, items, noun):
        lst = [str(t) for t in as_list(items)]
        if not lst:
            return ''
        names = '; '.join(self.label(t) or t for t in lst)
        return (f'<a class="id cnta" href="#{esc(lst[0])}" title="{esc(names)}">{len(lst)} {esc(noun)}{"s" if len(lst) > 1 else ""}</a>')

    def ids(self, items, sep=' '):
        lst = [str(t) for t in as_list(items)]
        if any(is_ref(t) for t in lst):
            return '<span class="refl">' + '<span class="rsep">; </span>'.join(self.a(t) for t in lst) + '</span>'
        return super().ids(items, sep)

    def resolve(self, tok):
        D, V = self.D, self.V
        if tok in D.issues:
            if self.frozen is not None and tok not in self.frozen:    # cited only inside another issue's text
                iss = D.issues[tok]
                return f"{self.src}{iss['file']}#{tok}", 'issue', f"{tok} ({iss['status']}), in {iss['file']}"
            return super().resolve(tok)
        if tok in self.local:
            return '#' + tok, self.local[tok], ''
        if f'{self.me}.{tok}' in V.methods:
            return f'#{self.me}.{tok}', 'method', V.methods[f'{self.me}.{tok}'].get('purpose', '')
        if tok in V.methods:
            el = V.methods[tok].get('element') or tok.split('.')[0]
            href = self.module_href(el, tok) if el in D.specs else f'{self.sys_page}#{tok}'
            return href, 'method', V.methods[tok].get('purpose', '')
        if tok in D.keys:
            km, sec = D.keys[tok]
            return self.module_href(km, tok), 'key', f'{km} specification, {sec}'
        if tok in V.flows:
            href = '#' + tok if tok in self.shown_flows else f'{self.sys_page}#{tok}'
            return href, 'scenario', V.flows[tok].get('name', '')
        if tok in V.el:
            return self.element_href(tok), 'element', V.name(tok)
        if tok in V.ifaces:
            return f'{self.sys_page}#{tok}', 'interface', '; '.join(map(str, V.ifaces[tok].get('items') or []))
        for store in (V.clocks, V.resets, V.syncs):
            if tok in store:
                return f'{self.sys_page}#{tok}', 'clock', store[tok].get('note', '')
        if tok in V.sd:
            return f'{self.sys_page}#{tok}', 'decision', 'system decision: ' + V.sd[tok].get('question', '')
        page, self.page = self.page, 'module-other'     # no shortcut of the first-iteration module, no in-page flow
        try:
            return super().resolve(tok)
        finally:
            self.page = page


# ============================================================================= small helpers

def tip(html_text):
    return f' data-tip="{esc(html_text)}"'


def svg_text(x, y, s, cls='', anchor='start', extra=''):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" {extra}>{esc(s)}</text>'


def clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[:max(1, n - 1)] + '…'


def arrowhead(x, y, direction, cls=''):
    pts = {'right': f'{x},{y} {x - 8},{y - 4} {x - 8},{y + 4}', 'left': f'{x},{y} {x + 8},{y - 4} {x + 8},{y + 4}',
           'down': f'{x},{y} {x - 4},{y - 8} {x + 4},{y - 8}', 'up': f'{x},{y} {x - 4},{y + 8} {x + 4},{y + 8}'}[direction]
    return f'<polygon class="ah {cls}" points="{pts}"/>'


REF = re.compile(r'(ISS|SD|OS|RC)-\d+|' + (pres('project', 'id_pattern') + '|' if pres('project', 'id_pattern') else '') + r'[A-Z]{2,4}-[A-Z]?\d+|(?=[0-9A-Z]{6}$)(?=.*\d)(?=.*[A-Z])[0-9A-Z]{6}')
LABEL_N = 46


KNOWN_KEYS = set()      # six-character keys of the requirement graph and the product tree, letters only included


def is_ref(tok):
    """A reference identifier (issue, requirement, key, flow, decision, opaque element key), not a name used in code."""
    return bool(REF.fullmatch(str(tok))) or str(tok) in KNOWN_KEYS


def words(text, n=LABEL_N):
    """Prose for a label: identifiers, Markdown and paths left out, clipped at n characters."""
    t = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', str(text or '')).replace('`', '').replace('**', '')
    t = re.sub(r'\(\s*\)|\[\s*\]', '', ' '.join(w for w in t.split() if not is_ref(w.strip('.,;:()[]'))))
    return clip(re.sub(r'\s+', ' ', t).strip(' ,;:-'), n)


def cref(i):
    """Copy-reference button of an item: the identifier is copied, never shown."""
    return f'<button type="button" class="cref" data-ref="{esc(i)}" title="copy reference {esc(i)}" aria-label="copy reference {esc(i)}">⧉</button>'


def selfa(i, cls=''):
    if is_ref(i):
        return cref(i)
    return f'<a class="self {cls}" href="#{esc(i)}">{esc(i)}</a>'


def glyph(state):
    return f'<span class="glyph st-{esc(state)}"></span>'


def state_tip(title, c, extra=''):
    return (f'<b>{esc(title)}</b> · {esc(STATE_LABEL.get(c["state"], c["state"]))}'
            + (f' · {esc(c["label"])}' if c.get('label') else '')
            + (f'<br>{esc(c["note"])}' if c.get('note') else '')
            + (f'<br>older baseline: tag {esc(c["base"][0])}, {c["base"][1]} commits since it changed {BASE_PATH}/'
               if c.get('base') else '')
            + extra
            + f'<br><span class="mono">basis: {esc(c.get("basis", ""))}</span><br><i>{INFERRED}</i>')


def req_tip(D, rid):
    r = D.req.get(rid)
    if not r:
        return f'<b>{esc(rid)}</b><br>not in syr/graph'
    return (f'<b>{esc(rid)}</b> · {esc(kind_word(r))}' + (f' of {esc(r["sid"])}' if r.get('sid') else '')
            + f' · {esc(r.get("area", ""))} · {esc(r.get("status", ""))}<br>{esc(plain(r.get("text_w", "")))}'
            + f'<br><span class="mono">{esc(r.get("file", ""))}</span>')


def key_tip(key, text, basis='', extra=''):
    return (f'<b>{esc(key)}</b>{extra}<br>{esc(plain(text))}'
            + (f'<br><span class="mono">basis: {esc(plain(basis))}</span>' if basis else ''))


STOPW = set('the a an of does do is are was were what how which when who where in at to from and or after before by for '
            'with on it its this that than then beyond while into out be as not no'.split())


def content_words(text, n=4):
    ws = [w for w in re.sub(r'[`?,.;:()"]', ' ', str(text)).split() if w.lower() not in STOPW]
    return ' '.join(ws[:n])


LEAD_KIND = re.compile(r'^(TBD|Gap|Contradiction|Ambiguous)\b[^:(]{0,24}:\s*(.*)', re.S | re.I)


def issue_kind(q):
    """The kind of an issue: a leading word (TBD: ..., Gap: ...) or the kinds named in its first parenthesis (gap, TBD,
    µarch, ...); 'question' if none."""
    lead = LEAD_KIND.match(q)
    if lead:
        k = lead.group(1)
        return k if k == 'TBD' else k.lower()
    m = re.search(r'\(([^()]{0,160})\)', q[:400])
    head = m.group(1) if m else ''
    found = [k for k in ('TBD', 'gap', 'ambiguous', 'conflicting', 'contradiction', 'µarch', 'difference') if re.search(rf'\b{k}', head, re.I) or (k == 'µarch' and 'µarch' in head)]
    return ', '.join(found) or 'question'


def issue_concerns(q):
    """What an issue concerns, at most 4 words: the subject before its first parenthesis, paths reduced to their last
    segment, comma-separated items added while they fit; for 'TBD: ...' the first content words after the colon."""
    lead = LEAD_KIND.match(q)
    if lead:
        return content_words(lead.group(2))
    head = re.split(r'\(|:', q, 1)[0].replace('`', '').strip()
    out = []
    for item in head.split(','):
        item = re.sub(r'\s+of the thread\b.*', '', item)
        ws = [w.rstrip('/').split('/')[-1] if '/' in w else w for w in item.split()]
        if ws and len(out) + len(ws) <= 4:
            out += ws
        elif not out:
            out = ws[:4]
            break
        else:
            break
    while out and out[-1].lower() in STOPW:
        out.pop()
    return ' '.join(out) or content_words(q)


def decision_kind(q):
    t = q.lower()
    for kind, rx in (('reset', r'\breset'), ('registers', r'\bregisters?\b'), ('interface', r'carried|samples? of|\bgap\b'),
                     ('range, format', r'range|width|resolution|precision|word|format|units|encoded'),
                     ('timing', r'\bwhen\b|how soon|from which sample|take effect'),
                     ('ownership', r'\bwho\b|\bowns?\b|which (module|block|components?)|\bwhere\b')):
        if re.search(rx, t):
            return kind
    return 'behaviour'


def wrap_words(s, n, lines):
    out, cur = [], ''
    for w in str(s).split():
        if cur and len(cur) + 1 + len(w) > n:
            out.append(cur)
            cur = w
        else:
            cur = (cur + ' ' + w).strip()
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:n - 1] + '…'
    return out


# ============================================================================= first screen: context view

def by_element(items):
    """The interfaces of one side grouped by the element at the other end: one box per element."""
    g = OrderedDict()
    for it in items:
        g.setdefault(it['other'], []).append(it)
    return list(g.values())


def context_svg(D, V, L, m, C):
    """The module as system of interest: neighbours left (they feed it), right (it feeds them), PS above, clock, reset
    and sync sources below. Arrows only where the module specification gives the port direction."""
    W = 830
    LX0, LX1, RX0, RX1, MX0, MX1 = 8, 206, 624, 822, 332, 498
    left = [i for i in C['items'] if i['side'] == 'left']
    right = [i for i in C['items'] if i['side'] == 'right']
    top = [i for i in C['items'] if i['side'] == 'top']
    BH, LP, GAP = 46, 26, 8
    lgroups, rgroups, tgroups = by_element(left), by_element(right), by_element(top)

    def gh(g):                       # a box is as high as its lines need: one line each, 26 units apart
        return max(BH, 14 + LP * len(g))

    def tot(gs):
        return sum(gh(g) for g in gs) + GAP * max(0, len(gs) - 1)
    content = max(3 * 58 - 14, tot(lgroups), tot(rgroups))
    MY0 = 100 if top else 40
    MY1 = MY0 + 14 + content + 14
    srcs = list(C['sigs'].items())
    SY = MY1 + 62
    H = SY + BH + 8 if srcs else MY1 + 10
    o = [f'<svg class="ctx l1ctx" viewBox="0 0 {W} {H}" role="img" aria-label="Context view of {esc(m)} at system architecture">']
    o.append(f'<rect class="soi-bound" x="{MX0 - 18}" y="{MY0 - 18}" width="{MX1 - MX0 + 36}" height="{MY1 - MY0 + 36}"/>')

    def nbox(eid, x, y, w, sub, h=BH):
        href = L.element_href(eid)
        dy = (h - BH) / 2
        loc = V.place(eid)
        name = V.name(eid)
        t = f'<b>{esc(eid)}</b> · {esc(name)}<br>{esc(LOC_WORD.get(loc, "") or "outside system architecture")}'
        return (f'<g class="ext nb loc-{loc}" data-k="{esc(eid)}"{tip(t)}><a href="{esc(href)}">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="2"/>'
                + svg_text(x + 9, y + dy + 19, clip(name if is_ref(eid) else eid, int((w - 26 - 7.6 * len(sub)) / 8.2)), 'b' if is_ref(eid) else 'mono b')
                + svg_text(x + w - 8, y + dy + 19, sub, 'tag', 'end')
                + ('' if is_ref(eid) else svg_text(x + 9, y + dy + 37, clip(name, int((w - 16) / 7.0)), 'small'))
                + '</a></g>')

    def if_tip(it):
        d = {'in': 'into the module', 'out': 'out of the module', 'both': 'both ways'}.get(it['dir'], 'not given by the specification')
        ports = ', '.join(f'{p.get("name")} ({p.get("direction")}, {p.get("width")})' for p in it['ports'])
        return (f'<b>{esc(it["id"])}</b> · {esc(it["other"])} ({esc(LOC_WORD.get(it["loc"], ""))})<br>'
                + esc('; '.join(map(str, it['items'])))
                + f'<br>direction: {esc(d)}'
                + (f'<br>specification (older baseline): {esc(it["spec"])} · ports {esc(ports)}' if it['spec']
                   else '<br>not in the module specification')
                + (f'<br>methods: {esc(", ".join(it["methods"]))}' if it['methods'] else '')
                + f'<br><span class="mono">{esc(it["file"])} · basis {esc(" ".join(map(str, it["basis"])))}</span>')

    def side(groups, x0, x1, is_left):
        y = MY0 + 14 + (content - tot(groups)) / 2
        for g in groups:
            h = gh(g)
            o.append(nbox(g[0]['other'], x0, y, x1 - x0, LOC_WORD.get(g[0]['loc'], ''), h))
            xa, xb = (x1, MX0) if is_left else (MX1, x0)
            for k, it in enumerate(g):            # several interfaces: several lines to the same box
                cy = y + h / 2 + (k - (len(g) - 1) / 2) * LP
                cls = f'ifl k-{it["kind"]}' + ('' if it['spec'] else ' nospec')
                o.append(f'<g class="{cls}" data-k="{esc(it["id"])}"{tip(if_tip(it))}>'
                         f'<line x1="{xa}" y1="{cy:.1f}" x2="{xb}" y2="{cy:.1f}"/>'
                         f'<rect class="hitl" x="{xa}" y="{cy - 9:.1f}" width="{xb - xa}" height="18"/>'
                         + (arrowhead(MX0 - 5 if is_left else MX1 + 5, cy, 'right' if is_left else 'left') if it['dir'] in ('in', 'both') else '')
                         + (arrowhead(x1 + 1 if is_left else x0 - 1, cy, 'left' if is_left else 'right') if it['dir'] in ('out', 'both') else '')
                         + f'<rect class="pt" x="{(MX0 if is_left else MX1) - 4}" y="{cy - 4:.1f}" width="8" height="8"/>'
                         + svg_text((xa + xb) / 2, cy - 7, clip(it['id'], 16), 'mono iflabel', 'middle')
                         + '</g>')
            y += h + GAP

    side(lgroups, LX0, LX1, True)
    side(rgroups, RX0, RX1, False)
    if tgroups:     # PS neighbours above: the driver over the PS-PL control interface; one box, one line per interface
        tws = [max(200, 150 * len(g)) for g in tgroups]
        xs = W / 2 - (sum(tws) + 16 * (len(tws) - 1)) / 2
        for g, tw in zip(tgroups, tws):
            x = xs
            xs += tw + 16
            o.append(nbox(g[0]['other'], x, 8, tw, 'PS'))
            for k, it in enumerate(g):
                cx = x + tw * (k + 1) / (len(g) + 1)
                cls = f'ifl k-{it["kind"]}' + ('' if it['spec'] else ' nospec')
                o.append(f'<g class="{cls}" data-k="{esc(it["id"])}"{tip(if_tip(it))}>'
                         f'<line x1="{cx:.1f}" y1="{8 + BH}" x2="{cx:.1f}" y2="{MY0}"/>'
                         f'<rect class="hitl" x="{cx - 9:.1f}" y="{8 + BH}" width="18" height="{MY0 - 8 - BH}"/>'
                         + (arrowhead(cx, MY0 - 5, 'down') if it['dir'] in ('in', 'both') else '')
                         + f'<rect class="pt" x="{cx - 4:.1f}" y="{MY0 - 4}" width="8" height="8"/>'
                         + svg_text(cx + 10, (8 + BH + MY0) / 2 + 4, it['id'], 'mono iflabel')
                         + '</g>')
    e = V.el.get(m, {})
    mid, cyc = (MX0 + MX1) / 2, (MY0 + MY1) / 2
    o.append(f'<g class="soi" data-k="{esc(m)}"><rect x="{MX0}" y="{MY0}" width="{MX1 - MX0}" height="{MY1 - MY0}"/>')
    o.append(svg_text(mid, cyc - 18, m, 'mono title', 'middle'))
    for k, ln in enumerate(wrap_words(e.get('name', ''), 19, 2)):
        o.append(svg_text(mid, cyc + 4 + k * 17, ln, 'small', 'middle'))
    o.append(svg_text(mid, cyc + 44, f'{e.get("kind", "")} · {e.get("origin", "")}', 'tag', 'middle'))
    if C['children']:
        o.append(svg_text(mid, MY1 - 30, 'contains', 'tag', 'middle'))
        o.append(svg_text(mid, MY1 - 12, ', '.join(C['children']), 'mono small', 'middle'))
    o.append('</g>')
    if srcs:    # clock, reset and sync sources below
        bw = min(200, (W - 20) / len(srcs) - 14)
        x0 = W / 2 - (len(srcs) * (bw + 14) - 14) / 2
        px = [MX0 + (MX1 - MX0) * (k + 1) / (len(srcs) + 1) for k in range(len(srcs))]
        for k, (src, lst) in enumerate(srcs):
            x = x0 + k * (bw + 14)
            kinds = {c['sk'] for c in lst}
            kc = 'clock' if kinds == {'clock'} else 'reset' if kinds == {'reset'} else 'sig'
            t = (f'<b>{esc(src)}</b> · {esc(V.name(src))}<br>'
                 + '<br>'.join(f'{esc(c["sk"])} <span class="mono">{esc(c["id"])}</span>: {esc(short(c.get("note", ""), 140))}'
                               for c in lst)
                 + f'<br><span class="mono">{esc(lst[0]["file"])}</span>')
            tx = x + bw / 2
            o.append(f'<g class="ifl k-{kc}" data-k="sig-{esc(src)}"{tip(t)}>'
                     f'<polyline points="{tx:.1f},{SY} {tx:.1f},{SY - 24} {px[k]:.1f},{SY - 24} {px[k]:.1f},{MY1 + 5}"/>'
                     + arrowhead(px[k], MY1 + 5, 'up') + '</g>')
            o.append(f'<g class="ext nb src" data-k="{esc(src)}"{tip(t)}><a href="{esc(L.element_href(src))}">'
                     f'<rect x="{x:.1f}" y="{SY}" width="{bw:.1f}" height="{BH}" rx="2"/>'
                     + svg_text(x + 9, SY + 19, clip(src, 14), 'mono b')
                     + svg_text(x + 9, SY + 37, clip(' '.join(c['id'] for c in lst), int((bw - 14) / 7.6)), 'mono small')
                     + '</a></g>')
    o.append('</svg>')
    return ''.join(o), H


# ============================================================================= first screen: place in the system

def place_svg(D, V, L, m, C):
    """The module's place: the card, the RFSoC with its PS and PL, the devices on the card, the external systems;
    one square per element, the module filled, its neighbours marked."""
    W = 520
    nb = {it['other'] for it in C['items']} | set(C['sigs'])
    groups = OrderedDict([('PS', []), ('PL', []), ('RFSoC', []), ('card', []), ('external', [])])
    for eid in V.el:
        if eid in V.containers:
            continue
        loc = V.place(eid)
        if loc in groups:
            groups[loc].append(eid)
    for eid, p in D.ptree.items():
        if p.get('kind') == 'external' and eid not in groups['external']:
            groups['external'].append(eid)
    for g in groups.values():
        g.sort(key=lambda x: (0 if x == m else 1 if x in nb else 2, x))
    SQ, P = 15, 19

    def squares(ids, x, y, w):
        per = max(1, int((w - 16) // P))
        out = []
        for k, eid in enumerate(ids):
            r, c = divmod(k, per)
            cls = 'pm' + (' me' if eid == m else ' nbr' if eid in nb else '')
            t = (f'<b>{esc(eid)}</b> · {esc(V.name(eid))}<br>{esc(LOC_WORD.get(V.place(eid), ""))}'
                 + (' · this module' if eid == m else ' · neighbour of ' + esc(m) if eid in nb else ''))
            out.append(f'<a class="{cls}" href="{esc(L.element_href(eid))}"{tip(t)}><rect x="{x + 8 + c * P}" y="{y + r * P}" '
                       f'width="{SQ}" height="{SQ}"/></a>')
        rows = -(-len(ids) // per) if ids else 0
        return ''.join(out), rows * P

    o, o_in = [], []
    ry = 28
    ps_sq, ps_h = squares(groups['PS'], 18, ry + 30, 196)
    pl_sq, pl_h = squares(groups['PL'], 222, ry + 30, 196)
    rf_sq, rf_h = squares(groups['RFSoC'], 426, ry + 30, 86)
    inner_h = max(ps_h, pl_h, rf_h) + 30
    o_in.append(f'<rect class="fr rfsoc" x="8" y="{ry}" width="{W - 16}" height="{inner_h + 30}"/>')
    o_in.append(svg_text(16, ry + 17, clip(V.name(V.rfsoc), 48), 'frl'))
    for label, x, w, sq in (('PS', 18, 196, ps_sq), ('PL', 222, 196, pl_sq), ('RF · GTY', 426, 86, rf_sq)):
        here = ' here' if label == V.place(m) else ''
        o_in.append(f'<rect class="fr sub{here}" x="{x}" y="{ry + 24}" width="{w}" height="{inner_h}"/>')
        o_in.append(svg_text(x + 6, ry + 24 + inner_h - 6, label, 'frl'))
        o_in.append(sq)
    dy = ry + inner_h + 30 + 8
    dev_sq, dev_h = squares(groups['card'], 0, dy + 20, W - 8)
    o_in.append(svg_text(16, dy + 14, 'devices on the card', 'frl'))
    o_in.append(dev_sq)
    card_h = dy + 20 + dev_h + 4
    o.append(f'<rect class="fr card" x="0" y="0" width="{W}" height="{card_h}"/>')
    o.append(svg_text(8, 18, clip(V.name(V.card), 54), 'frl'))
    o.extend(o_in)
    ey = card_h + 6
    ext_sq, ext_h = squares(groups['external'], -8, ey + 20, W + 8)
    o.append(svg_text(0, ey + 14, 'external systems', 'frl'))
    o.append(ext_sq)
    H = ey + 20 + ext_h + 2
    return (f'<svg class="place" viewBox="0 0 {W} {H}" role="img" aria-label="Place of {esc(m)} in the system">'
            + ''.join(o) + '</svg>')


# ============================================================================= flows: sequence diagram and mini context

def flatten(steps, depth=0, prefix=''):
    rows, frames = [], []
    for k, st in enumerate(steps, 1):
        num = f'{prefix}{k}'
        rows.append({'st': st, 'num': num, 'depth': depth})
        alts = st.get('alt') or []
        if alts:
            fr = {'depth': depth + 1, 'branches': []}
            for b, br in enumerate(alts):
                sub_rows, sub_frames = flatten(br.get('steps') or [], depth + 1, f'{num}.{"abcdefgh"[b]}')
                fr['branches'].append({'when': br.get('when', ''), 'start': len(rows), 'n': len(sub_rows)})
                for r in sub_rows:
                    r.setdefault('when', br.get('when', ''))
                rows.extend(sub_rows)
                for f in sub_frames:
                    for bb in f['branches']:
                        bb['start'] += len(rows) - len(sub_rows)
                frames.extend(sub_frames)
            frames.append(fr)
    return rows, frames


def seq_svg(V, L, m, scn, rows, frames):
    """Sequence diagram of one flow, drawn at its natural size (the box scrolls; no text below 12 px)."""
    lanes = list(scn.get('lifelines') or [])
    for r in rows:
        for k in ('from', 'to'):
            v = r['st'].get(k)
            if v and v not in lanes:
                lanes.append(v)
    n = len(lanes)
    sp = 124
    W = int(64 + sp * n)
    x = {l: 54 + sp * i + sp / 2 for i, l in enumerate(lanes)}
    starts, ends = defaultdict(list), defaultdict(int)
    for f in frames:
        for b in f['branches']:
            starts[b['start']].append(b)
            if b['n']:
                ends[b['start'] + b['n'] - 1] += 1
    y = 82
    for i, r in enumerate(rows):
        y += 26 * len(starts.get(i, []))
        kind = 'invoke' if 'invoke' in r['st'] else 'wait' if 'wait' in r['st'] else 'row'
        r['y'] = y + (6 if kind != 'row' else 0)
        y += 40 if kind != 'row' else 32
        y += 10 * ends.get(i, 0)
    H = int(y + 24)
    o = [f'<svg class="seq" viewBox="0 0 {W} {H}" style="width:{W}px" data-scn="{esc(scn["id"])}" role="img" '
         f'aria-label="Sequence diagram {esc(scn["id"])}">']
    for f in frames:
        brs = [b for b in f['branches'] if b['n']]
        if not brs:
            continue
        involved = set()
        for b in brs:
            for r in rows[b['start']:b['start'] + b['n']]:
                involved.update(v for v in (r['st'].get('from'), r['st'].get('to')) if v)
        xs = [x[v] for v in involved if v in x] or [x[lanes[0]]]
        pad = 10 * f['depth']
        fx0, fx1 = max(4, min(xs) - sp / 2 + pad), min(W - 4, max(xs) + sp / 2 - pad)
        fy0 = rows[brs[0]['start']]['y'] - 40
        last = brs[-1]
        fy1 = rows[last['start'] + last['n'] - 1]['y'] + 14
        o.append(f'<g class="frame"><rect x="{fx0:.1f}" y="{fy0:.1f}" width="{fx1 - fx0:.1f}" height="{fy1 - fy0:.1f}"/>'
                 f'<path class="tag" d="M{fx0:.1f},{fy0:.1f} h34 v14 l-6,6 h-28 z"/>' + svg_text(fx0 + 5, fy0 + 15, 'alt', 'lbl b'))
        for j, b in enumerate(brs):
            by = rows[b['start']]['y'] - 40
            if j:
                o.append(f'<line class="sep" x1="{fx0:.1f}" y1="{by:.1f}" x2="{fx1:.1f}" y2="{by:.1f}"/>')
            o.append(f'<g><title>{esc(flow_names(V, b["when"]))}</title>' + svg_text(fx0 + 42, by + 15, f'[{short(flow_names(V, b["when"]), max(12, min(72, int((W - fx0 - 60) / 6.6))))}]', 'guard') + '</g>')
        o.append('</g>')
    for l in lanes:
        cls = 'lane' + (' self' if l == m else '')
        o.append(f'<g class="{cls}"><line x1="{x[l]:.1f}" y1="52" x2="{x[l]:.1f}" y2="{H - 8}"/>'
                 f'<a href="{esc(L.element_href(l))}"><title>{esc(l)}: {esc(V.name(l))}</title>'
                 f'<rect x="{x[l] - sp / 2 + 5:.1f}" y="10" width="{sp - 10:.1f}" height="42" rx="2"/>'
                 + (svg_text(x[l], 36, clip(V.name(l), 13), 'b', 'middle') if is_ref(l) else
                    svg_text(x[l], 28, clip(l, 14), 'mono b', 'middle') + svg_text(x[l], 45, clip(V.name(l), 15), 'lname', 'middle'))
                 + '</a></g>')
    for i, r in enumerate(rows):
        st = r['st']
        y = r['y']
        f, t = st.get('from'), st.get('to')
        o.append(f'<g class="srow" data-i="{i}" id="{esc(scn["id"])}-s{esc(r["num"])}">')
        o.append(f'<rect class="hit" x="0" y="{y - 22}" width="{W}" height="30"/>')
        o.append(svg_text(6, y + 4, r['num'], 'mono stepno'))
        if 'invoke' in st:
            inv = st['invoke']
            xa, xb = x[lanes[0]] - sp / 2 + 10, x[lanes[-1]] + sp / 2 - 10
            href, _, _ = L.resolve(inv) or ('#', '', '')
            o.append(f'<rect class="ref" x="{xa:.1f}" y="{y - 18}" width="{xb - xa:.1f}" height="28"/>'
                     f'<path class="tag" d="M{xa:.1f},{y - 18} h32 v12 l-5,5 h-27 z"/>' + svg_text(xa + 4, y - 4, 'ref', 'lbl b')
                     + f'<a href="{esc(href)}">' + svg_text((xa + xb) / 2, y + 1,
                                                          V.flows.get(inv, {}).get("name", "") or 'flow not stated', 'lbl', 'middle') + '</a>')
        elif 'wait' in st:
            w = st['wait']
            cond = w.get('condition', '') if isinstance(w, dict) else str(w)
            xa = x.get(f, 60)
            txt = 'wait: ' + short(flow_names(V, cond), 80)
            tw = min(len(txt) * 6.6 + 16, W - xa - 10)
            o.append(f'<rect class="wait" x="{xa - 8:.1f}" y="{y - 17}" width="{tw:.1f}" height="24" rx="10"/>' + svg_text(xa + 2, y, txt, 'lbl'))
        elif f in x and t in x:
            kind = 'call' if 'call' in st else 'reply' if 'reply' in st else 'msg'
            x1, x2 = x[f], x[t]
            label = st.get('call') or st.get('reply') or st.get('message') or ''
            if kind == 'call':
                label = label.split('.', 1)[1] if '.' in label else label
            dirn = 'right' if x2 > x1 else 'left'
            xe = x2 - 3 if dirn == 'right' else x2 + 3
            o.append(f'<line class="msg {kind}" x1="{x1:.1f}" y1="{y}" x2="{xe:.1f}" y2="{y}"/>')
            o.append(arrowhead(xe, y, dirn, kind))
            lx = min(x1, x2) + 8
            full = flow_names(V, label)
            span = W - lx - 12                          # one text per row: kept inside the diagram, full text on hover
            txt = short(full, max(10, min(72, int(span / (7.6 if kind == 'call' else 6.6)))))
            if kind == 'call':
                href, _, _ = L.resolve(st['call']) or ('#', '', '')
                o.append(f'<a href="{esc(href)}"><title>{esc(full)}()</title>' + svg_text(lx, y - 6, txt + '()', 'mono lbl') + '</a>')
            else:
                o.append(f'<g><title>{esc(full)}</title>' + svg_text(lx, y - 6, txt, 'lbl' + (' it' if kind == 'reply' else '')) + '</g>')
        o.append('</g>')
    o.append('</svg>')
    return ''.join(o)


def flow_names(V, text):
    """Flow identifiers in drawn text replaced by the flow name in quotes (identifiers never as text)."""
    return re.sub(r'\b(?:OPS|WSF|OS)-\d+\b', lambda mm: f'“{V.flows[mm.group(0)]["name"]}”' if mm.group(0) in V.flows else mm.group(0), str(text))


def context_mini(V, m, C):
    """The context view, small, for the flow player: lit by the active step."""
    W, H = 420, 270
    left = [i for i in C['items'] if i['side'] == 'left']
    right = [i for i in C['items'] if i['side'] == 'right']
    top = [i for i in C['items'] if i['side'] == 'top']
    lg, rg, tg = by_element(left), by_element(right), by_element(top)
    y0, pitch, bh, gap = 64, 28, 22, 6

    def gh(g):
        return max(bh, 8 + 10 * len(g))

    def tot(gs):
        return sum(gh(g) for g in gs) + gap * max(0, len(gs) - 1)
    content = max(2 * pitch, tot(lg), tot(rg))
    my0, my1 = y0 - 4, y0 + content
    o = [f'<svg class="ctxmini" viewBox="0 0 {W} {H}" role="img" aria-label="Context view, active step">']

    def box(eid, x, y, w, h, cls='ext'):
        lab = clip(V.name(eid) if is_ref(eid) else eid, int((w - 8) / 7.9))
        return (f'<g class="{cls}" data-k="{esc(eid)}"><title>{esc(eid)}: {esc(V.name(eid))}</title>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="2"/>'
                + svg_text(x + w / 2, y + h / 2 + 4.5, lab, 'mono', 'middle') + '</g>')
    for grp, bx, lx0, lx1 in ((lg, 4, 112, 160), (rg, 308, 260, 308)):
        y = y0 + (content - tot(grp)) / 2
        for g in grp:
            h = gh(g)
            for k, it in enumerate(g):
                cy = y + h / 2 + (k - (len(g) - 1) / 2) * 10
                o.append(f'<g class="ifl k-{it["kind"]}" data-k="{esc(it["id"])}"><line x1="{lx0}" y1="{cy:.1f}" x2="{lx1}" y2="{cy:.1f}"/></g>')
            o.append(box(g[0]['other'], bx, y, 108, h))
            y += h + gap
    tw = min(150, (W - 20) / max(1, len(tg)) - 10)
    for k, g in enumerate(tg):
        x = W / 2 - (len(tg) * (tw + 10) - 10) / 2 + k * (tw + 10)
        for j, it in enumerate(g):
            cx = x + tw * (j + 1) / (len(g) + 1)
            o.append(f'<g class="ifl k-{it["kind"]}" data-k="{esc(it["id"])}"><line x1="{cx:.1f}" y1="36" x2="{cx:.1f}" y2="{my0}"/></g>')
        o.append(box(g[0]['other'], x, 8, tw, 26))
    o.append(box(m, 160, my0, 100, my1 - my0, 'soi'))
    o.append(f'<g class="elsewhere" data-k="__else"><rect x="4" y="{H - 52}" width="{W - 8}" height="46" rx="2"/>'
             f'<text x="14" y="{H - 33}" class="lbl caps">elsewhere in the system</text>'
             f'<text x="14" y="{H - 14}" class="mono elsetext"></text></g>')
    o.append('</svg>')
    return ''.join(o)


def lit_keys(m, C, st, V=None):
    """Keys of the mini context that a step lights: the module, the neighbour, the interface between them; a call
    lights the interface whose methods hold the called method (system architecture)."""
    f, t = st.get('from'), st.get('to')
    if m not in (f, t):
        return {'else': [V.name(x) if V and is_ref(x) else x for x in (f, t) if x]}
    other = t if f == m else f
    keys = [m]
    if other:
        direct = [it['id'] for it in C['items'] if it['other'] == other]
        if direct:
            keys += direct + [other]
        call = st.get('call')
        for it in C['items']:
            if call and call in it['methods'] and it['id'] not in keys:
                keys += [it['id'], it['other']]
    return {'lit': keys}


# ============================================================================= registers

def bitfields(regs):
    """WaveDrom bit-field SVG per register, rendered at build time (bit-field, MIT)."""
    req = {}
    for r in regs['block']['registers']:
        size = r['options'].get('size', 32)
        fields = sorted(r.get('fields') or [], key=lambda f: f['options']['bitOffset'])
        out, pos = [], 0
        for f in fields:
            off, w = f['options']['bitOffset'], f['options']['bitWidth']
            if off > pos:
                out.append({'bits': off - pos})
            out.append({'name': f['name'], 'bits': w, 'attr': f['options'].get('access', '')})
            pos = off + w
        if pos < size:
            out.append({'bits': size - pos})
        req[r['name']] = {'fields': out, 'opt': {'hspace': 1040, 'vspace': 74, 'lanes': 1, 'bits': size,
                                                  'fontsize': 14, 'fontfamily': 'var(--mono)', 'compact': False}}
    try:
        res = subprocess.run(['node', str(HERE / 'bitfield_render.js')], input=json.dumps(req),
                             capture_output=True, text=True, check=True)
        svgs = json.loads(res.stdout)
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError) as e:
        stderr = getattr(e, 'stderr', '') or ''
        raise SystemExit(f'bit-field: register diagrams not rendered ({e}) {stderr.strip()[:300]}\n'
                         'install it (npm i -g bit-field) and put its folder on NODE_PATH (specification §3 rule 7)')
    for k, s in svgs.items():
        s = s.replace('<svg ', '<svg class="bitfield" role="img" aria-label="bit fields of ' + k + '" ', 1)
        s = re.sub(r' width="\d+" height="\d+"', lambda mm: mm.group(0).split(' height')[0].replace('width', 'data-w'), s, 1)
        svgs[k] = s
    return svgs


# ============================================================================= sections

def section_head(num, title, state=None, fact='', basis=''):
    st = (f'<span class="sstate"{tip(basis) if basis else ""}>{glyph(state)}<span class="stw st-{state}">'
          f'{esc(STATE_WORD.get(state, state))}</span></span>') if state else ''
    return (f'<header class="sec-h"><span class="secno">{num:02d}</span><h2>{esc(title)}</h2>{st}'
            + (f'<span class="sfact">{fact}</span>' if fact else '') + '<span class="dimline"></span></header>')


def pstate(state, base=False, tipt=''):
    """The state of one part of a section, beside the heading of its panel."""
    return (f'<span class="pstate"{tip(tipt) if tipt else ""}>{glyph(state)}<span class="stw st-{state}">'
            f'{esc(STATE_WORD.get(state, state))}</span>'
            + ('<span class="obk" title="older baseline"></span>' if base else '') + '</span>')


def empty_state(state, what, basis):
    """A section with no work product shows its state, never an empty frame."""
    return (f'<div class="mstate frame">{glyph(state)}<span class="stw st-{state}">{esc(STATE_WORD.get(state, state))}</span>'
            f'<span class="mwhat">{esc(what)}</span><span class="mono mbasis">{esc(basis)}</span></div>')


def tbl(head, rows_html, cls='bt'):
    return (f'<table class="{cls}"><thead><tr>{"".join(f"<th>{h}</th>" for h in head)}</tr></thead>'
            f'<tbody>{"".join(rows_html)}</tbody></table>')


def stream_svg(D, V, L, m, spec, C):
    """AXI4-Stream view of the module (WI-062 round 2, architect 2026-12-20 18:07): every AXI4-Stream interface of the
    specification with its signals, one line per element of a port array, connected to the neighbour that level 1 puts
    at its other end; the beat layout of tdata where the port format states it (SSR units, I low, Q high). Nothing is
    drawn that the specification does not state."""
    sifs = [i for i in spec.get('interfaces') or [] if str(i.get('protocol', '')).startswith('AXI4-Stream')]
    if not sifs:
        return ''
    prm = {p['id']: p for p in spec.get('parameters') or []}
    ssr = prm.get('SSR', {}).get('value')
    by_spec = {it['spec']: it for it in C['items'] if it.get('spec')}

    def ports_of(i):
        """(name, base, elements, port): 'x[2]' is an array of 2; 'x[0]', 'x[1]' listed apart are its elements, one each."""
        out = []
        ps = i.get('ports') or []
        bases = [re.sub(r'\[\d+\]$', '', str(p.get('name', ''))) for p in ps]
        for p, base in zip(ps, bases):
            nm = str(p.get('name', ''))
            mm = re.match(r'(.+)\[(\d+)\]$', nm)
            if mm and (bases.count(base) > 1 or mm.group(2) == '0'):
                one = [(nm, nm, 1, p)]               # one element, drawn under its own indexed name
            else:
                one = [(nm, mm.group(1) if mm else nm, int(mm.group(2)) if mm else 1, p)]
            bw = re.match(r'tdata (.+?) and tvalid (\d+)', str(p.get('width', '')))
            if bw:                                    # a bundle "tdata W and tvalid 1": one arrow per signal (architect 19:13)
                n0, b0, k0, _ = one[0]
                for k in range(k0):
                    for sig, w in (('tdata', bw.group(1)), ('tvalid', bw.group(2))):
                        nm2 = f'{b0}[{k}].{sig}' if k0 > 1 else f'{b0}.{sig}'
                        out.append((nm2, nm2, 1, {**p, 'name': nm2, 'width': w}))
            else:
                out += one
        return out

    def elem_names(i):
        txt = ' '.join(str(p.get('format', '')) for p in i.get('ports') or [])
        mm = re.search(r'index 0 (?:sub-band )?([A-Z])\b.*?(?:index )?1 (?:sub-band )?([A-Z])\b', txt)
        return [mm.group(1), mm.group(2)] if mm else None

    def neighbour(i):
        it = by_spec.get(i['id'])
        if it:
            return it['other']
        mm = re.search(r'\b(?:from|to) ([a-z][a-z0-9_]+)', str(i.get('protocol', '')))
        return mm.group(1) if mm else None
    def draw(gname, gl):
        ins = [i for i in gl if all(p.get('direction') == 'in' for p in i.get('ports') or [])]
        outs = [i for i in gl if i not in ins]
        LH, GAP = 30, 26
        def nlines(lst):
            return sum(n for i in lst for _, _, n, _ in ports_of(i)) + 2 * max(0, len(lst) - 1)
        rows = max(nlines(ins), nlines(outs), 2)
        W = 1360
        top = 70
        H = top + rows * LH + 40
        MX0, MX1 = 560, 800                       # module box
        o = [f'<svg class="strm" viewBox="0 0 {W} {H}" role="img" aria-label="AXI4-Stream interfaces of {esc(gname)}">',
             '<defs><marker id="sah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="12" markerHeight="12" markerUnits="userSpaceOnUse" orient="auto">'
             '<path d="M0,0 L10,5 L0,10 z" class="sahp"/></marker></defs>']
        o.append(f'<rect class="smod" x="{MX0}" y="{top - 14}" width="{MX1 - MX0}" height="{rows * LH + 12}" rx="3"/>'
                 + svg_text((MX0 + MX1) / 2, top + rows * LH / 2 - 4, gname.split(' (')[0], 'mono b big', 'middle')
                 + svg_text((MX0 + MX1) / 2, top + rows * LH / 2 + 16, f'SSR = {ssr}' if ssr is not None else 'SSR not stated', 'ssr', 'middle')
                 + (svg_text((MX0 + MX1) / 2, top + rows * LH / 2 + 36, gname.split(' (')[1].rstrip(')'), 'lname', 'middle') if ' (' in gname else ''))
    
        def side(lst, left):
            y = top + 6
            nb_x0, nb_x1 = (20, 250) if left else (W - 250, W - 20)
            for i in lst:
                pl = ports_of(i)
                n_ = sum(n for _, _, n, _ in pl)
                names = elem_names(i)
                nb = neighbour(i)
                y0 = y
                o.append(f'<g class="sif" data-if="{esc(i["id"])}">')
                for nm, base, n, p in pl:
                    for k in range(n):
                        yy = y + 6
                        wide = 'tdata' in base or 'tdata' in str(p.get('width', ''))
                        x_a, x_b = (nb_x1, MX0) if left else (MX1, nb_x0)
                        fan = 'same port as' in str(p.get('format', ''))
                        o.append(f'<line class="sig {"bus" if wide else "bit"}{" fan" if fan else ""}" x1="{x_a}" y1="{yy}" x2="{x_b}" y2="{yy}" marker-end="url(#sah)"/>')
                        lab = f'{base}[{k}]' if n > 1 else base
                        ix = re.search(r'\[(\d+)\]$', nm)
                        kk = int(ix.group(1)) if (ix and n == 1) else k
                        ix = ix or re.search(r'\[(\d+)\]\.t(?:data|valid)$', nm)
                        kk = int(ix.group(1)) if (ix and n == 1) else k
                        el = f' · {names[kk]}' if names and (n > 1 or ix) and kk < len(names) else ''
                        o.append(svg_text((MX0 - 18) if left else (MX1 + 10), yy - 6, lab + el, 'mono sl', 'end' if left else 'start'))
                        w_ = re.sub(r'\s*x\s*', '×', str(p.get('width', '')).replace(' per element', '').replace(', per element', '').strip())
                        w_ = '' if w_ == '1' else w_          # a one-bit signal: no width text
                        room = (MX0 - 18) - (nb_x1 + 10)      # px between the two labels of a line
                        if w_ and (len(lab + el) + len(w_) + 3) * 7.9 > room:
                            w_ = ''                           # no overlap: the width stays in the port table
                        if w_:
                            o.append(svg_text((nb_x1 + 10) if left else (nb_x0 - 20), yy - 6, w_, 'mono sw2', 'start' if left else 'end'))
                        y += LH
                h = y - y0 - 6
                o.append(f'<rect class="snb" x="{nb_x0}" y="{y0 - 6}" width="{nb_x1 - nb_x0}" height="{max(h, 24)}" rx="3"/>')
                o.append(f'<a href="{esc(L.element_href(nb)) if nb else "#"}">' + svg_text((nb_x0 + nb_x1) / 2, y0 + h / 2 - 2, nb or 'not stated', 'mono b', 'middle')
                         + svg_text((nb_x0 + nb_x1) / 2, y0 + h / 2 + 15, clip(V.name(nb), 28) if nb else '', 'lname', 'middle') + '</a>')
                fan_i = any('same port as' in str(p.get('format', '')) for p in i.get('ports') or [])
                o.append(svg_text((MX0 - 18) if left else (MX1 + 10), y0 - 22, i['id'] + (' · fan-out of the output stream' if fan_i else ''), 'mono sid', 'end' if left else 'start'))
                o.append('</g>')
                y += LH
        side(ins, True)
        side(outs, False)
        o.append('</svg>')
        return o
    # instances (WI-062): where the protocol names the instance ("input of <m>_dl", "the UL instance",
    # "each instance"), one module box per instance; else one box
    def inst_of(i):
        pr = str(i.get('protocol', ''))
        mm = re.search(r'\b(?:input|output) of (' + re.escape(m) + r'_\w+)', pr)
        if mm:
            return [mm.group(1)]
        mm = re.search(r'\bthe ([A-Z]{2}) instance\b', pr)
        if mm:
            return [f'{m}_{mm.group(1).lower()}']
        if re.search(r'\beach instance\b', pr):
            return ['*']
        return [m]
    groups = OrderedDict()
    for i in sifs:
        for g in inst_of(i):
            if g != '*':
                groups.setdefault(g, [])
    for i in sifs:
        for g in inst_of(i):
            for gg in (list(groups) if g == '*' else [g]):
                groups.setdefault(gg, []).append(i)
    o = []
    for gname, glist in groups.items():
        o += draw(gname if (gname != m or len(groups) == 1) else f'{m} (both instances)', glist)

    proto = OrderedDict()
    for i in sifs:
        proto.setdefault(i.get('protocol', ''), []).append(i['id'])
    # beat layout: one tdata beat of one element, where the format states SSR units with I low and Q high
    beat = ''
    for i in sifs:
        for nm, base, n, p in ports_of(i):
            fmt = str(p.get('format', ''))
            wm = re.match(r'(\d+)\s*x\s*(\w+)', str(p.get('width', '')))
            if 'tdata' in base and wm and 'I in the low half' in fmt and isinstance(ssr, int) and int(wm.group(1)) == 2 * ssr:
                wt = wm.group(2)
                cells = []
                for k in reversed(range(ssr)):
                    for part in ('Q', 'I'):
                        cells.append(f'<div class="bcell b{part}"><span class="mono">{part}</span><span class="muted mono">{esc(wt)}</span></div>')
                units = ''.join(f'<div class="bunit"><div class="bu-h mono">unit {k} · sample 3b+{k}</div><div class="bu-c">'
                                + ''.join(f'<div class="bcell b{part}"><span class="mono">{part}</span> <span class="muted mono">{esc(wt)}</span></div>' for part in ('Q', 'I'))
                                + '</div></div>' for k in reversed(range(ssr)))
                beat = (f'<div class="beat"><div class="bt-h"><span class="mono b">{esc(base)}</span> · one beat (b) of one stream · '
                        f'{esc(wm.group(1))} × {esc(wt)} bits · MSB left</div><div class="bt-row">{units}</div>'
                        f'<div class="bt-f">{L.linkify(fmt)}</div></div>')
                break
        if beat:
            break
    ptxt = ''.join(f'<li><span class="mono">{esc(", ".join(ids))}</span>: {L.linkify(pr)}</li>' for pr, ids in proto.items())
    ssr_p = prm.get('SSR')
    ssr_line = (f'<div class="ssrline"><span class="ssrbig mono">SSR = {esc(ssr)}</span> {esc(ssr_p.get("unit", ""))}</div>' if ssr_p
                else '<div class="ssrline miss">SSR not stated in the specification</div>')
    return (f'<div class="panel frame strmp" id="streams"><h3>Stream interfaces · AXI4-Stream <span class="cnt num">{len(sifs)}</span>'
            f'<span class="src mono">spec.yaml interfaces, parameters · neighbours: system architecture</span></h3>'
            f'{ssr_line}<div class="strmwrap">{"".join(o)}</div>{beat}<ul class="proto">{ptxt}</ul></div>')


def proto_tag(spec, sid):
    """Short protocol of a spec interface for the first-screen list: AXI4-Stream with the SSR, AXI4-Lite, else its id."""
    i = next((x for x in spec.get('interfaces') or [] if x['id'] == sid), {})
    pr = str(i.get('protocol', ''))
    ssr = next((p.get('value') for p in spec.get('parameters') or [] if p['id'] == 'SSR'), None)
    if pr.startswith('AXI4-Stream'):
        return f'<a href="#streams">AXI4-Stream · SSR {esc(ssr)}</a>' if ssr is not None else '<a href="#streams">AXI4-Stream</a>'
    if pr.startswith('AXI4-Lite'):
        return 'AXI4-Lite'
    return esc(clip(re.split(r'[,;(]', pr)[0].strip(), 24)) if pr else esc(sid)

def window_regs(D, m, regs):
    """The register window of the module: where regs/<m>_map.yaml lists sub-blocks, the registers of every block
    (regs/<block lower case>.yaml) at sub-block offset + register offset; else regs/<m>.yaml as it is (WI-062 round 3:
    the page showed only the first block, PHASE_INC and AMPLITUDE were missing)."""
    rdir = D.sfu / f'arch/modules/{m}/regs'
    mp = rdir / f'{m}_map.yaml'
    if not mp.exists():
        return regs
    mb = (load(mp) or {}).get('block') or {}
    out = []
    for sb in mb.get('subBlocks') or []:
        f = rdir / f'{str(sb.get("blockName", "")).lower()}.yaml'
        if not f.exists():
            continue
        base = (sb.get('options') or {}).get('addressOffset', 0)
        for r in ((load(f) or {}).get('block') or {}).get('registers') or []:
            r2 = dict(r)
            r2['options'] = {**r['options'], 'addressOffset': base + r['options'].get('addressOffset', 0)}
            r2['subblock'] = sb.get('name')
            out.append(r2)
    if not out:
        return regs
    return {'block': {'name': mb.get('name', m), 'registers': out}}

def build_module(D, m):
    V = getattr(D, '_level1', None)
    if V is None:
        V = D._level1 = Level1(D)
    spec = D.specs[m]
    regs = window_regs(D, m, D.regs.get(m))
    tests = D.tests.get(m) or {}
    md = D.specmd.get(m) or []
    pre = spec.get('key_prefix', '')
    sdir = f'arch/modules/{m}'
    rel_tag = D.release_tag or ''
    _vs = sorted((int(t.rsplit('-v', 1)[1]), t) for t in D.tags if re.fullmatch(rf'sya-{re.escape(THREAD)}-v\d+', t))
    rel_tag = _vs[-1][1] if _vs else rel_tag
    local = {}
    for sec in ('parameters', 'clocks', 'resets', 'interfaces', 'budgets'):
        for x in spec.get(sec) or []:
            local[x['id']] = 'local'
    for r in (regs or {}).get('block', {}).get('registers') or []:
        local[r['name']] = 'reg'
        for f in r.get('fields') or []:
            local[f'{r["name"]}.{f["name"]}'] = 'reg'
    local[m] = 'element'
    if not hasattr(D, 'keytext'):
        KNOWN_KEYS.update(k for k in list(D.req) + list(D.ptree) + list(V.el) if re.fullmatch(r'[0-9A-Z]{6}', str(k)))
        D.keytext = {}
        for mm in D.specs:
            for sec_ in D.specmd.get(mm) or []:
                for r_ in sec_['rows']:
                    if r_.get('Key'):
                        D.keytext[r_['Key']] = words(r_.get('Statement', ''))
            for d_ in D.specs[mm].get('decisions') or []:
                D.keytext[d_['id']] = words(d_.get('question', ''))
            for t_ in (D.tests.get(mm) or {}).get('testpoints') or []:
                D.keytext[t_['id']] = clip(t_.get('name', ''), LABEL_N)
    L = ModLinks(D, V, m, local)
    C = context_model(D, V, m)
    built, dirty = freshness(D)
    e = V.el.get(m) or {'id': m, 'name': m}
    cols, lrows = lifecycle(D, L)
    myrow = next((r for r in lrows if r['id'] == m), None)
    drvrow = next((r for r in lrows if r['id'] == f'{m}_drv'), None)
    cells = myrow['cells'] if myrow else {}
    nocell = {'state': 'none', 'basis': f'no row of {m} in system architecture', 'label': ''}
    l1c = wp(D, [D.l1_file, D.l1_dir], 'sya-level1-v*', what=f'{D.l1_file} and {D.l1_dir}/')
    l1w = STATE_WORD.get(l1c['state'], l1c['state'])
    l1tip = state_tip('System architecture', l1c)

    # flows of level 1 with a step at the module
    shown = []
    for f in V.flows.values():
        rws, _ = flatten(f.get('steps') or [])
        if any(m in (r['st'].get('from'), r['st'].get('to')) for r in rws):
            shown.append(f)
    L.shown_flows = {f['id'] for f in shown}

    reqrows = [r for s in md for r in s['rows'] if re.match(rf'{pre}-R\d+$', r.get('Key', ''))]
    accrows = [r for s in md for r in s['rows'] if re.match(rf'{pre}-V\d+$', r.get('Key', ''))]
    tps = tests.get('testpoints') or []
    shows = defaultdict(list)
    for t in tps:
        for x in as_list(t.get('shows')):
            shows[x].append(t['id'])
    meth_l1 = [mt for k, mt in V.methods.items() if (mt.get('element') or k.split('.')[0]) == m]
    meth_spec = {mt['id']: mt for mt in spec.get('methods') or []}
    allocated = [a for a in V.allocs if m in (a.get('to') or [])]
    pla = cells.get('PLA') or nocell
    spec_base = pla.get('base')
    base_word = (f'{rel_tag} · older baseline' if spec_base else rel_tag) if rel_tag else 'no release tag'

    def base_mark():
        return '<span class="obk" title="older baseline"></span>' if spec_base else ''

    body = OrderedDict()

    # 01 requirements ---------------------------------------------------------------------------------------------------
    by_area = OrderedDict()
    for a in allocated:
        by_area.setdefault((D.req.get(a['requirement']) or {}).get('area', '?'), []).append(a)
    ar = []
    reach = {a['requirement']: [r['Key'] for r in reqrows if re.search(rf'\b{re.escape(a["requirement"])}\b', r.get('Basis', ''))]
             for a in allocated}
    n_reach = sum(1 for v in reach.values() if v)
    reach_txt = f'{n_reach} of {len(allocated)} allocated reach the module specification'
    for area, lst in by_area.items():
        rows = []
        for a in lst:
            rid = a['requirement']
            rq = D.req.get(rid) or {}
            down = reach[rid]
            tpx = list(OrderedDict.fromkeys(t for k in down for t in shows.get(k, [])))
            others = [x for x in a['to'] if x != m]
            rows.append(f'<tr id="alloc-{esc(rid)}" class="{"" if down else "noreach"}"{tip(req_tip(D, rid) + ("" if down else "<br>no module requirement names it: does not reach the module specification"))}><td>{cref(rid)} {L.a(rid)}</td>'
                        f'<td class="nw">{esc(kind_word(rq) if rq else "?")}</td>'
                        f'<td class="num">{L.count(down, "module requirement") or "<span class=miss>not reached</span>"}</td><td class="num">{L.count(tpx, "test point")}</td>'
                        f'<td class="num"{tip("also allocated to: " + esc(", ".join(others))) if others else ""}>{len(others)}</td></tr>')
        ad = D.area_defs.get(area, {})
        nr = sum(1 for a in lst if not reach[a['requirement']])
        aname = 'no area' if str(area).lower() in ('none', '?', '') else str(area)
        ar.append(f'<details class="area"><summary><span class="mono">{esc(aname)}</span> '
                  f'<span class="muted">{esc(clip(ad.get("name", ""), 60))}</span> <span class="cnt num">{len(lst)}</span>'
                  + (f'<span class="miss nrc">{nr} not reached</span>' if nr else '') + '</summary>'
                  + tbl(['requirement', 'kind', 'module reqs', 'test points', 'also to'], rows, 'bt comp') + '</details>')
    mr = []
    for r in reqrows:
        k = r['Key']
        mr.append(f'<tr id="{esc(k)}" data-xp="{esc(k)}" class="xpr"{tip(key_tip(k, r.get("Statement", ""), r.get("Basis", "")))}>'
                  f'<td>{cref(k)} {esc(words(r.get("Statement", ""), 70))}</td><td class="nw">{esc(r.get("Kind", ""))}</td><td class="nw">{esc(r.get("Verification", ""))}</td>'
                  f'<td>{L.ids(shows.get(k, [])) or "<span class=miss>none</span>"}</td></tr>'
                  f'<tr class="xt" id="xp-{esc(k)}" hidden><td colspan="4">{L.linkify(r.get("Statement", ""))}'
                  f'<div class="bas">basis: {L.linkify(r.get("Basis", ""))}</div></td></tr>')
    plr = cells.get('PLR') or nocell
    body['requirements'] = ('Requirements', plr['state'], f'{len(allocated)} allocated · {len(reqrows)} module reqs · {reach_txt}',
        state_tip('PLR · PL requirements analysis', plr),
        '<div class="rq rq1">'
        f'<div class="panel frame"><h3>Allocated to {esc(m)} <span class="cnt num">{len(allocated)}</span>'
        f'<span class="src mono"{tip(l1tip)}>{esc(D.l1_file)}</span>{pstate(l1c["state"], False, l1tip)}</h3>'
        f'<div class="reachline"><span class="mono num">{n_reach}</span> of <span class="mono num">{len(allocated)}</span> allocated reach the module specification</div>{"".join(ar) or empty_state("none", "no allocation", D.l1_file)}</div>'
        f'<div class="panel frame"><h3>Module requirements <span class="cnt num">{len(reqrows)}</span>'
        f'<span class="src mono">{esc(sdir)}/spec.md · {esc(base_word)}</span>{pstate(plr["state"], bool(spec_base), state_tip("PLR · module requirements", plr))}</h3>'
        + (tbl(['requirement', 'kind', 'method', 'test points'], mr, 'bt comp') if mr else empty_state('none', 'no module requirement', f'{sdir}/spec.md'))
        + '</div></div>')

    # 02 specification ----------------------------------------------------------------------------------------------------
    def val(v):
        if isinstance(v, dict):
            return ''.join(f'<span class="sat"><span class="satk">{esc(k.upper())}</span> <span class="num">{L.linkify(str(x))}</span></span>' for k, x in v.items())
        s = str(v)
        if re.fullmatch(r'ISS-\d+', s):
            r_ = L.resolve(s)
            return (f'<a class="id heldby" href="{esc(r_[0]) if r_ else "#"}" title="{esc(s)}: {esc(words(D.issues[s]["question"], 120)) if s in D.issues else ""}">'
                    f'held by an issue</a>{cref(s)}')
        return f'<span class="num">{L.linkify(short(s, 60))}</span>'

    def btxt(x):
        return ' '.join(map(str, as_list(x.get('basis'))))
    prm = [f'<tr id="{esc(p["id"])}"{tip(key_tip(p["id"], "range: " + str(p.get("range", "")) + " · unit: " + str(p.get("unit", "")), btxt(p)))}>'
           f'<td class="mono b">{selfa(p["id"])}</td><td>{val(p.get("value"))}</td><td class="muted">{esc(short(str(p.get("unit", "")), 34))}</td></tr>'
           for p in spec.get('parameters') or []]

    def src_of(store, i):
        c = store.get(i) or {}
        return c.get('source') if isinstance(c.get('source'), str) else c.get('holder', '')
    clk = [f'<tr id="{esc(c["id"])}"{tip(key_tip(c["id"], (V.clocks.get(c["id"]) or {}).get("note", "not in system architecture"), btxt(c)))}>'
           f'<td class="mono b">{selfa(c["id"])}</td><td>{val(c.get("period"))}</td><td>{L.a(src_of(V.clocks, c["id"])) if src_of(V.clocks, c["id"]) else "<span class=muted>not in system architecture</span>"}</td></tr>'
           for c in spec.get('clocks') or []]
    rst = [f'<tr id="{esc(r["id"])}"{tip(key_tip(r["id"], (V.resets.get(r["id"]) or {}).get("note", "not in system architecture"), btxt(r)))}>'
           f'<td class="mono b">{selfa(r["id"])}</td><td>{L.a(r.get("clock"))}</td><td>{L.a(src_of(V.resets, r["id"])) if src_of(V.resets, r["id"]) else "<span class=muted>not in system architecture</span>"}</td></tr>'
           for r in spec.get('resets') or []]
    bud = [f'<tr id="{esc(b["id"])}"{tip(key_tip(b["id"], str(b.get("unit", "")), btxt(b)))}>'
           f'<td class="mono b">{selfa(b["id"])}</td><td>{val(b.get("value"))}</td><td class="muted">{esc(short(str(b.get("unit", "")), 34))}</td></tr>'
           for b in spec.get('budgets') or []]
    ifr = []
    for i in spec.get('interfaces') or []:
        now = i['id'] if i['id'] in V.ifaces else V.spec2l1.get(i['id'])
        nowc = (f'<span class="now">system architecture: {L.a(now)}</span>' if now and now in V.ifaces else '<span class="now gone">not in system architecture</span>')
        ifr.append(f'<tr class="ifhead" id="{esc(i["id"])}"{tip(key_tip(i["id"], i.get("protocol", ""), btxt(i)))}>'
                   f'<td colspan="2"><span class="mono b">{selfa(i["id"])}</span></td><td colspan="2">{nowc}</td></tr>')
        for p in i.get('ports') or []:
            d = p.get('direction', '')
            ifr.append(f'<tr{tip(key_tip(p.get("name", ""), str(p.get("format", ""))))}><td class="mono">{esc(p.get("name"))}</td>'
                       f'<td><span class="dir d-{esc(d)}">{esc(d)}</span></td><td class="mono num">{L.linkify(str(p.get("width", "")))}</td>'
                       f'<td class="muted">{esc(short(str(p.get("format", "")), 34))}</td></tr>')
    stm, nst = [], 0
    for s in md:
        rws = [r for r in s['rows'] if r.get('Key') and not re.match(rf'{pre}-[RV]\d+$', r['Key'])]
        if not rws:
            continue
        nst += len(rws)
        chips = ''.join(f'<a class="kc" href="#{esc(r["Key"])}" data-ref="{esc(r["Key"])}"{tip(key_tip(r["Key"], r.get("Statement", ""), r.get("Basis", "")))}>{esc(words(r.get("Statement", ""), 34))}</a>' for r in rws)
        stm.append(f'<div class="stsec"><div class="sth"><span class="stt">{esc(s["title"])}</span><span class="cnt num">{len(rws)}</span></div>'
                   f'<div class="chips">{chips}</div><details class="stx"><summary>texts</summary><dl class="kv">'
                   + ''.join(f'<div id="{esc(r["Key"])}"><dt class="mono">{selfa(r["Key"])}</dt><dd>{L.linkify(r.get("Statement", ""))}'
                             f'<span class="bas"> · {L.linkify(r.get("Basis", ""))}</span></dd></div>' for r in rws)
                   + '</dl></details></div>')
    body['spec'] = ('Specification', pla['state'],
        f'{len(spec.get("parameters") or [])} parameters · {len(spec.get("interfaces") or [])} interfaces · {nst} statements',
        state_tip('PLA · PL architectural design', pla),
        f'<div class="srcline mono">{esc(sdir)}/spec.yaml, spec.md · {esc(base_word)} {base_mark()}</div>'
        + stream_svg(D, V, L, m, spec, C) +
        '<div class="grid3">'
        f'<div class="panel frame"><h3>Parameters</h3>{tbl(["id", "value", "unit"], prm, "bt comp")}</div>'
        f'<div class="panel frame"><h3>Clocks</h3>{tbl(["clock", "period", "source"], clk, "bt comp")}'
        f'<h3>Resets</h3>{tbl(["reset", "domain", "source"], rst, "bt comp")}'
        f'<h3>Budgets</h3>{tbl(["id", "value", "unit"], bud, "bt comp") if bud else "<span class=muted>none</span>"}</div>'
        f'<div class="panel frame"><h3>Interfaces and ports</h3>{tbl(["port", "dir", "width", "format"], ifr, "bt comp porttab")}</div>'
        '</div>'
        f'<div class="panel frame"><h3>Statements <span class="cnt num">{nst}</span></h3><div class="stgrid">{"".join(stm)}</div></div>')

    # 03 registers -----------------------------------------------------------------------------------------------------------
    touch = defaultdict(list)
    for mt in spec.get('methods') or []:
        for r in mt.get('registers') or []:
            touch[r].append(mt['id'])
            touch[r.split('.')[0]].append(mt['id'])
            if '.' not in r:        # a whole-register reference: every field of the register
                for rg in (regs or {}).get('block', {}).get('registers') or []:
                    if rg['name'] == r:
                        for f in rg.get('fields') or []:
                            touch[f'{r}.{f["name"]}'].append(mt['id'])
    if regs:
        bf = bitfields(regs)
        rr, mapstrip = [], []
        rp = D.sfu / f'{sdir}/regs/{m}.yaml'
        hdr = [l.lstrip('# ').strip() for l in rp.read_text(encoding='utf-8').splitlines() if l.startswith('#') and 'placeholder' in l]
        for r in regs['block']['registers']:
            op = r['options']
            mts = list(OrderedDict.fromkeys(touch.get(r['name'], [])))
            rt = key_tip(r['name'], r.get('description', ''), extra=f' · +0x{op["addressOffset"]:02X} · {esc(op.get("access"))}')
            mapstrip.append(f'<a class="mapcell" href="#{esc(r["name"])}" data-reg="{esc(r["name"])}"{tip(rt)}><span class="mono num off">0x{op["addressOffset"]:02X}</span>'
                            f'<span class="mono">{esc(r["name"])}</span><span class="nf num">{len(r.get("fields") or [])} fields</span></a>')
            mapstrip[-1] = mapstrip[-1].replace('0x{0:02X}'.format(op["addressOffset"]), '0x{0:03X}'.format(op["addressOffset"])) if op["addressOffset"] > 0xFF else mapstrip[-1]
            frows = []
            for f in sorted(r.get('fields') or [], key=lambda f: -f['options']['bitOffset']):
                fo = f['options']
                fid = f'{r["name"]}.{f["name"]}'
                bits = f'{fo["bitOffset"] + fo["bitWidth"] - 1}' + (f':{fo["bitOffset"]}' if fo['bitWidth'] > 1 else '')
                frows.append(f'<tr id="{esc(fid)}" class="xpr" data-xp="{esc(fid)}"{tip(key_tip(fid, f.get("description", "")))}>'
                             f'<td class="mono num">{bits}</td><td class="mono b">{selfa(fid)}</td><td class="mono">{esc(fo.get("access"))}</td>'
                             f'<td class="mono">{esc(fo.get("hwAccess"))}</td><td class="mono num">0x{fo.get("resetValue", 0):X}</td>'
                             f'<td>{" ".join(L.a(x, x.split(".", 1)[1]) for x in OrderedDict.fromkeys(touch.get(fid, [])))}</td></tr>'
                             f'<tr class="xt" id="xp-{esc(fid)}" hidden><td></td><td colspan="5">{L.linkify(f.get("description", ""))}</td></tr>')
            rr.append(f'<article class="reg frame" id="{esc(r["name"])}"><header class="xpr" data-xp="{esc(r["name"])}"{tip(rt)}><span class="mono regname">{selfa(r["name"])}</span>'
                      f'<span class="mono num off">+0x{op["addressOffset"]:02X}</span>'
                      f'<span class="facts mono">{op.get("size")} bit · {esc(op.get("access"))} · hw {esc(op.get("hwAccess"))} · reset 0x{op.get("resetValue", 0):X}</span>'
                      f'<span class="by">{" ".join(L.a(x, x.split(".", 1)[1]) for x in mts) or "<span class=muted>no method</span>"}</span></header>'
                      f'<div class="regbody" id="xp-{esc(r["name"])}" hidden><div class="bfwrap">{bf.get(r["name"], "")}</div>'
                      f'{tbl(["bits", "field", "access", "hw", "reset", "methods"], frows, "bt comp fields")}</div></article>')
        regs_html = (f'<div class="mapstrip"><span class="maplabel">block <span class="mono">{esc(regs["block"]["name"])}</span></span>{"".join(mapstrip)}'
                     + (f'<span class="mapnote"{tip(esc("; ".join(hdr)))}>offsets: placeholder</span>' if hdr else '') + '</div>'
                     + f'<div class="srcline mono">{esc(sdir)}/regs/{"" if (D.sfu / sdir / "regs" / (m + "_map.yaml")).exists() else esc(m) + ".yaml"} · {esc(base_word)} {pstate(pla["state"], bool(spec_base))} · bit fields on click</div>'
                     + f'<div class="regs">{"".join(rr)}</div>')
        nreg = len(regs['block']['registers'])
    else:
        regs_html = empty_state('none', 'no register file', f'{sdir}/regs/{m}.yaml')
        nreg = 0
    body['registers'] = ('Registers', pla['state'] if regs else 'none', f'{nreg} registers', state_tip('PLA · register file', pla), regs_html)

    # 04 driver methods ---------------------------------------------------------------------------------------------------------
    swa = (drvrow or {}).get('cells', {}).get('SWA') or {'state': 'none', 'basis': f'no element {m}_drv in system architecture', 'label': ''}
    swr = (drvrow or {}).get('cells', {}).get('SWR') or {'state': 'none', 'basis': '', 'label': ''}
    drv = f'{m}_drv' if f'{m}_drv' in V.el else None
    calls_in = defaultdict(list)
    for f in shown:
        for r in flatten(f.get('steps') or [])[0]:
            c = r['st'].get('call')
            if c and f['id'] not in calls_in[c]:
                calls_in[c].append(f['id'])
    if meth_l1:
        regcols = [(r['name'], f['name']) for r in (regs or {}).get('block', {}).get('registers') or [] for f in r.get('fields') or []]
        mrows = []
        for mt in meth_l1:
            sp = meth_spec.get(mt['id']) or {}
            used = set(sp.get('registers') or [])
            params = ' '.join(f'<span class="pchip"{tip(key_tip(p.get("name", ""), str(p.get("range", ""))))}>{esc(p.get("name"))}</span>'
                              for p in mt.get('parameters') or []) or '<span class="muted">none</span>'
            mtip = (f'<b>{esc(mt["id"])}</b><br>{esc(plain(mt.get("purpose", "")))}<br>precondition: {esc(plain(str(mt.get("precondition", ""))))}'
                    f'<br>completion: {esc(plain(str(mt.get("completion", ""))))}<br>idempotent: {esc(mt.get("idempotent"))}'
                    f'<br><span class="mono">{esc(mt["file"])}</span>')
            mrows.append(f'<tr id="{esc(mt["id"])}" class="xpr" data-xp="{esc(mt["id"])}"{tip(mtip)}><td class="mono b">{selfa(mt["id"])}</td>'
                         f'<td>{params}</td>'
                         + ''.join(f'<td class="dot">{"●" if (f"{a}.{b}" in used or a in used) else ""}</td>' for a, b in regcols)
                         + f'<td>{L.ids(calls_in.get(mt["id"], [])) or ("<span class=miss>not in spec.yaml</span>" if not sp else "<span class=muted>none</span>")}</td></tr>'
                         f'<tr class="xt" id="xp-{esc(mt["id"])}" hidden><td></td><td colspan="{len(regcols) + 2}">'
                         f'<dl class="kv tight"><div><dt>purpose</dt><dd>{L.linkify(mt.get("purpose", ""))}</dd></div>'
                         f'<div><dt>precondition</dt><dd>{L.linkify(str(mt.get("precondition", "")))}</dd></div>'
                         f'<div><dt>completion</dt><dd>{L.linkify(str(mt.get("completion", "")))}</dd></div>'
                         f'<div><dt>basis</dt><dd class="bas">{L.ids(mt.get("basis"))}</dd></div></dl></td></tr>')
        head = (['method', 'parameters'] + [f'<a class="id" href="#{esc(a)}.{esc(b)}">{esc(a)}.{esc(b)}</a>' for a, b in regcols] + ['called in'])
        mx = ('<table class="bt matrix meths2"><thead><tr>' + ''.join(
            f'<th class="{"vert" if 1 < k <= len(regcols) + 1 else ""}">{h}</th>' for k, h in enumerate(head))
              + f'</tr></thead><tbody>{"".join(mrows)}</tbody></table>')
        order = []
        for f in shown:
            rws, _ = flatten(f.get('steps') or [])
            calls = [(r['num'], r['st']['call'], r.get('when')) for r in rws if str(r['st'].get('call', '')).startswith(m + '.')]
            if calls:
                order.append(f'<li><a class="id k-scenario sname" href="#{esc(f["id"])}" title="{esc(f["id"])}">{esc(clip(f["name"], 48))}</a>'
                             '<ol class="callseq">' + ''.join(
                                 f'<li{tip("only when: " + esc(w)) if w else ""}><span class="mono stepno">{esc(nn)}</span>'
                                 f'{L.a(c, c.split(".", 1)[1])}{"<span class=alt>alt</span>" if w else ""}</li>' for nn, c, w in calls) + '</ol></li>')
        meth_html = (f'<div class="srcline mono">{esc(D.l1_dir)}/{esc(m)}.yaml methods · {esc(STATE_WORD.get(swa["state"], ""))}; register fields: {esc(sdir)}/spec.yaml '
                     f'· {esc(base_word)} {base_mark()}</div>'
                     f'<div class="mgrid"><div class="panel frame"><h3>Method × register field{pstate(swa["state"], bool(spec_base), state_tip("SWA · driver methods", swa))}</h3><div class="mxwrap">{mx}</div></div>'
                     f'<div class="panel frame"><h3>Call order in the flows{pstate(l1c["state"], False, l1tip)}</h3><ol class="orders">{"".join(order) or "<li class=muted>no call</li>"}</ol></div></div>')
    else:
        meth_html = empty_state(swa['state'], 'no driver methods', swa.get('basis', ''))
    body['methods'] = ('Driver methods', swa['state'], f'{len(meth_l1)} methods · {esc(drv or "no driver")} · SWR {esc(STATE_WORD.get(swr["state"], swr["state"]))}',
                       state_tip('SWA · software architectural design (driver)', swa,
                                 f'<br>SWR: {esc(STATE_LABEL.get(swr["state"], swr["state"]))}: {esc(swr.get("basis", ""))}'),
                       meth_html)

    # 05 flows --------------------------------------------------------------------------------------------------------------------
    if shown:
        tabs, panes, cardsets, data = [], [], [], {}
        default = max(shown, key=lambda s: sum(1 for r in flatten(s.get('steps') or [])[0] if m in (r['st'].get('to'), r['st'].get('from'))))
        for s in shown:
            rws, frs = flatten(s.get('steps') or [])
            nmod = sum(1 for r in rws if m in (r['st'].get('to'), r['st'].get('from')))
            on = s is default
            inth = s['id'] in V.thread_scen
            ttip = (f'<b>{esc(s["id"])}</b> {esc(s["name"])}<br>{nmod} steps at {esc(m)}'
                    + (f'<br>in thread {esc(THREAD)}' if inth else '<br>not in thread ' + esc(THREAD))
                    + '')
            tabs.append(f'<button type="button" role="tab" class="tab{" on" if on else ""}" data-scn="{esc(s["id"])}" '
                        f'aria-selected="{"true" if on else "false"}"{tip(ttip)}>'
                        f'{esc(clip(s["name"], 34))}<span class="tabn num">{nmod}</span></button>')
            cards_s, lit = [], []
            for i, r in enumerate(rws):
                st = r['st']
                f, t = st.get('from'), st.get('to')
                lit.append(lit_keys(m, C, st, V))
                if 'call' in st:
                    act, short_act = f'calls {L.a(st["call"])}', st['call'].split('.', 1)[-1] + '()'
                elif 'reply' in st:
                    act, short_act = f'replies: {L.linkify(st["reply"])}', short(st['reply'], 48)
                elif 'message' in st:
                    act, short_act = f'message: {L.linkify(st["message"])}', short(st['message'], 48)
                elif 'wait' in st:
                    w = st['wait']
                    act = f'waits: {L.linkify(w.get("condition", "") if isinstance(w, dict) else w)}' + (
                        f' (deadline: {L.a(w["issue"])})' if isinstance(w, dict) and w.get('issue') else '')
                    short_act = 'wait'
                elif 'invoke' in st:
                    act = f'invokes {L.a(st["invoke"])} {esc(V.flows.get(st["invoke"], {}).get("name", ""))}'
                    short_act = 'ref ' + V.flows.get(st['invoke'], {}).get('name', '')
                else:
                    act, short_act = '', ''
                args = ''.join(f'<li><span class="mono b">{esc(k)}</span> {L.linkify(str(v))}</li>' for k, v in (st.get('args') or {}).items())
                here = m in (f, t)
                cards_s.append(f'<div class="stepcard" data-scn="{esc(s["id"])}" data-i="{i}" hidden>'
                               f'<div class="sc-h"><span class="mono stepbig">{esc(r["num"])}</span><span class="of">step {i + 1} of {len(rws)}</span>'
                               + ('<span class="chip alt">alt</span>' if r['depth'] else '')
                               + (f'<span class="chip here">at {esc(m)}</span>' if here else '') + '</div>'
                               + (f'<div class="when">only when: {L.linkify(r.get("when", ""))}</div>' if r['depth'] else '')
                               + f'<div class="sc-who">{L.a(f) if f else ""}{" → " + L.a(t) if t else ""}</div>'
                               f'<div class="sc-act">{act}</div>' + (f'<ul class="args">{args}</ul>' if args else '')
                               + f'<div class="bas">traces {L.ids(st.get("traces"))}</div></div>')
            data[s['id']] = lit
            meta = (f'<div class="flowmeta"><span class="mono b">{selfa(s["id"])}</span> <span class="fname">{esc(s["name"])}</span>'
                    f'<span class="fchips"><span class="fchip">{esc(s.get("level") or "flow")}</span>'
                    + (f'<span class="fchip">actor {L.a(s.get("actor"))}</span>' if s.get('actor') else '')
                    + (f'<span class="fchip">thread {esc(THREAD)}</span>' if inth else '<span class="fchip muted">not in the thread</span>')
                                        + '</span>'
                    f'<details class="more"><summary>goal, trigger, outcome</summary><dl class="kv tight">'
                    + ''.join(f'<div><dt>{k.replace("_", " ")}</dt><dd>{L.linkify(str(s.get(k) or ""))}</dd></div>'
                              for k in ('goal', 'trigger', 'outcome', 'on_call_failure') if s.get(k))
                    + f'<div><dt>anchors</dt><dd>{L.ids(s.get("anchors"))}</dd></div></dl></details></div>')
            panes.append(f'<div class="flowpane" data-scn="{esc(s["id"])}" id="{esc(s["id"])}" {"" if on else "hidden"}>{meta}'
                         f'<div class="flowgrid">'
                         f'<div class="seqwrap">{seq_svg(V, L, m, s, rws, frs)}</div></div></div>')
            cardsets.append(''.join(cards_s))
        flowjson = json.dumps(data).replace('</', '<\\/')
        flows_html = (f'<div class="srcline mono">{esc(D.l1_file)} flows and subfunctions · {esc(l1w)}</div>'
                      f'<div class="tabs" role="tablist">{"".join(tabs)}</div>'
                      f'<div class="player frame" id="player" tabindex="0" aria-label="Flow player">'
                      f'<div class="ctrl"><button type="button" data-act="first" title="first step">◀◀</button>'
                      f'<button type="button" data-act="prev" title="previous step (←)">◀</button>'
                      f'<button type="button" data-act="play" title="play / pause">▶ play</button>'
                      f'<button type="button" data-act="next" title="next step (→)">▶</button>'
                      f'<button type="button" data-act="nexthere" title="next step at {esc(m)}">next at {esc(m)} ▶▶</button>'
                      f'<span class="pos mono num" id="pos"></span></div>'
                      f'<div class="nowgrid"><div class="cards">{"".join(cardsets)}</div>'
                      f'<div class="ctxbox"><div class="lbl caps">context view · active step</div>{context_mini(V, m, C)}</div></div></div>'
                      f'{"".join(panes)}<script type="application/json" id="flowdata">{flowjson}</script>')
        flow_state = l1c['state']
    else:
        flows_html = empty_state('none', 'no flow of system architecture has a step at this module', D.l1_file)
        flow_state = 'none'
    nthr = sum(1 for s in shown if s['id'] in V.thread_scen)
    body['flows'] = ('Flows', flow_state, f'{len(shown)} flows · {nthr} in thread {esc(THREAD)}',
                     f'<b>Flows of system architecture</b><br>{esc(D.l1_file)} flows and subfunctions with a step at {esc(m)}; '
                     f'system architecture: {esc(l1w)}<br><span class="mono">basis: {esc(l1c["basis"])}</span><br><i>{INFERRED}</i>', flows_html)

    # 06 micro-architecture and RTL ------------------------------------------------------------------------------------------------
    plm = cells.get('PLM') or nocell
    rtl = cells.get('RTL') or nocell
    stmt_of = {r['Key']: r.get('Statement', '') for s in md for r in s['rows'] if r.get('Key')}
    left = [k for k, t in stmt_of.items() if 'µarch' in t]
    held = [(p['id'], p['value']) for sec in ('parameters', 'budgets') for p in spec.get(sec) or []
            if isinstance(p.get('value'), str) and re.fullmatch(r'ISS-\d+', p['value'])]
    body['uarch'] = ('Micro-architecture · RTL', plm['state'], f'PLM {esc(STATE_WORD.get(plm["state"], ""))} · RTL {esc(STATE_WORD.get(rtl["state"], ""))}',
                     state_tip('PLM · PL micro-architecture design', plm),
                     '<div class="grid2">'
                     + f'<div>{empty_state(plm["state"], "PLM · " + D.processes.get("PLM", {}).get("name", "PL micro-architecture design"), plm.get("basis", ""))}'
                     + f'<div id="rtl">{empty_state(rtl["state"], "RTL · " + D.processes.get("RTL", {}).get("name", "RTL coding"), rtl.get("basis", ""))}</div></div>'
                     + f'<div class="panel frame"><h3>Left to the micro-architecture <span class="cnt num">{len(left) + len(held)}</span></h3>'
                     + '<div class="chips">' + ''.join(f'<a class="kc" href="#{esc(k)}" data-ref="{esc(k)}"{tip(key_tip(k, stmt_of[k]))}>{esc(words(stmt_of[k], 34))}</a>' for k in left)
                     + ''.join(f'<span class="kc held"><a class="self" href="#{esc(p)}">{esc(p)}</a> held by an issue {cref(i)}</span>' for p, i in held) + '</div>'
                     + '<div class="srcline mono">statements of spec.md naming the µarch · values of spec.yaml held by an issue</div></div></div>')

    # 07 verification and golden model --------------------------------------------------------------------------------------------
    ruv = cells.get('RUV') or nocell
    gma = cells.get('GMA') or nocell
    if tps:
        cov = []
        for r in reqrows:
            k = r['Key']
            cov.append(f'<tr class="{"" if shows.get(k) else "uncov"}"{tip(key_tip(k, r.get("Statement", "")))}><td>{L.a(k)}</td>'
                       + ''.join(f'<td class="dot">{"●" if k in as_list(t.get("shows")) else ""}</td>' for t in tps) + '</tr>')
        covt = ('<table class="bt matrix cover"><thead><tr><th>requirement</th>'
                + ''.join(f'<th class="vert"><a class="id" href="#{esc(t["id"])}" title="{esc(t["id"])}">{esc(clip(t.get("name", ""), 30))}</a></th>' for t in tps)
                + f'</tr></thead><tbody>{"".join(cov)}</tbody></table>')
        tpr = []
        for t in tps:
            tpr.append(f'<tr id="{esc(t["id"])}" class="xpr" data-xp="{esc(t["id"])}"{tip(key_tip(t["id"], t.get("stimulus", ""), extra=" · " + esc(t.get("name", ""))))}>'
                       f'<td class="mono b">{selfa(t["id"])}</td><td>{esc(t.get("name", ""))}</td>'
                       f'<td class="mono nw">{esc(t.get("test") or ("check: " + str(t.get("check", ""))))}</td><td>{L.ids(as_list(t.get("shows")))}</td></tr>'
                       f'<tr class="xt" id="xp-{esc(t["id"])}" hidden><td></td><td colspan="3">{L.linkify(t.get("stimulus", ""))}</td></tr>')
        unc = [r['Key'] for r in reqrows if not shows.get(r['Key'])]
        acc = ''.join(f'<a class="kc" href="#{esc(r["Key"])}" data-ref="{esc(r["Key"])}"{tip(key_tip(r["Key"], r.get("Statement", ""), r.get("Basis", "")))}>{esc(words(r.get("Statement", ""), 34))}</a>' for r in accrows)
        accdl = ''.join(f'<div id="{esc(r["Key"])}"><dt class="mono">{selfa(r["Key"])}</dt><dd>{L.linkify(r.get("Statement", ""))}</dd></div>' for r in accrows)
        ver_html = (f'<div class="srcline mono">{esc(sdir)}/testplan.yaml ({esc(tests.get("format"))}) · {esc(base_word)} {base_mark()} · no testbench · no result</div>'
                    f'<div class="vgrid"><div class="panel frame"><h3>Requirement × test point '
                    f'<span class="cnt num">{len(reqrows) - len(unc)}/{len(reqrows)}</span></h3><div class="mxwrap">{covt}</div></div>'
                    f'<div class="panel frame"><h3>Test points <span class="cnt num">{len(tps)}</span></h3>{tbl(["", "test point", "test", "shows"], tpr, "bt comp")}'
                    f'<h3>Acceptance statements <span class="cnt num">{len(accrows)}</span></h3><div class="chips">{acc}</div>'
                    f'<details class="stx"><summary>texts</summary><dl class="kv">{accdl}</dl></details></div></div>')
    else:
        ver_html = empty_state(ruv['state'], 'no unit test plan', f'{sdir}/testplan.yaml')
    gdir = D.sfu / 'model' / m
    lg_iss = legacy_issue(D, m)
    gfiles = sorted(p for p in gdir.glob('*') if p.is_file()) if gdir.is_dir() else []
    if gfiles:
        gm = (f'<div class="panel frame" id="golden"><h3>Golden model{pstate(gma["state"], False, state_tip("GMA · golden model", gma))}'
              f'<span class="src mono">model/{esc(m)}/</span>'
              + (f'<a class="id heldby" href="{esc((L.resolve(lg_iss["id"]) or ["#"])[0])}" title="{esc(lg_iss["id"])}">earlier specification, see issue</a>{cref(lg_iss["id"])}' if lg_iss else '') + '</h3><div class="chips">'
              + ''.join(f'<a class="kc mono" href="{esc(L.src)}model/{esc(m)}/{esc(p.name)}">{esc(p.name)}</a>' for p in gfiles) + '</div></div>')
    else:
        gm = f'<div id="golden">{empty_state(gma["state"], "GMA · golden model (Python reference model)", gma.get("basis", ""))}</div>'
    body['verification'] = ('Verification', ruv['state'], f'{len(tps)} test points · golden model {esc(STATE_WORD.get(gma["state"], ""))}',
                            state_tip('RUV · RTL unit verification', ruv), ver_html + gm)

    # 08 decisions --------------------------------------------------------------------------------------------------------------------
    dr = []
    for d in spec.get('decisions') or []:
        ch = d.get('choice', '')
        q = plain(d.get('question', ''))
        dtip = (f'<b>{esc(d["id"])}</b> · {esc(q)}<br>'
                + '<br>'.join(('✓ ' if o_ == ch else '○ ') + esc(plain(o_)) for o_ in d.get('options') or [])
                + f'<br><i>{esc(plain(d.get("rationale", "")))}</i>')
        dr.append(f'<tr id="{esc(d["id"])}" class="xpr" data-xp="{esc(d["id"])}"{tip(dtip)}><td class="mono b">{selfa(d["id"])}</td>'
                  f'<td class="nw">{esc(decision_kind(q))}</td><td>{esc(words(q, 70))}</td>'
                  f'<td class="num">{len(d.get("options") or [])}</td></tr>'
                  f'<tr class="xt" id="xp-{esc(d["id"])}" hidden><td></td><td colspan="3"><div class="qtext">{L.linkify(d.get("question", ""))}</div>'
                  '<ol class="opts">'
                  + ''.join(f'<li class="{"chosen" if o_ == ch else ""}"><span class="mark">{"✓" if o_ == ch else "○"}</span>{L.linkify(o_)}</li>' for o_ in d.get('options') or [])
                  + f'</ol><div class="rat">{L.linkify(d.get("rationale", ""))}</div><div class="bas">anchors {L.ids(d.get("anchors"))}</div></td></tr>')
    sysd = [d for d in V.sd.values() if re.search(rf'\b{re.escape(m)}\b', json.dumps(d))]
    sr = []
    for d in sysd:
        q = plain(d.get('question', ''))
        stip = ('<b>' + esc(d['id']) + '</b> · ' + esc(q) + '<br>' + esc(plain(d.get('choice', ''))))
        sr.append(f'<tr id="sd-{esc(d["id"])}" class="xpr" data-xp="sd-{esc(d["id"])}"{tip(stip)}><td>{cref(d["id"])}</td>'
                  f'<td class="nw">{esc(decision_kind(q))}</td><td>{esc(words(q, 70))}</td><td>{esc(d.get("status", ""))}</td></tr>'
                  f'<tr class="xt" id="xp-sd-{esc(d["id"])}" hidden><td></td><td colspan="3"><div class="qtext">{L.linkify(d.get("question", ""))}</div>'
                  f'<div class="rat">{L.linkify(str(d.get("choice", "")))}</div></td></tr>')
    sstat = ', '.join(OrderedDict.fromkeys(str(d.get('status', '')) for d in sysd)) or 'none'
    body['decisions'] = ('Decisions', pla['state'] if dr else 'none', f'{len(dr)} module · {len(sysd)} system',
                         state_tip('Module decisions (spec.yaml)', pla),
                         '<div class="grid2 decg">'
                         f'<div class="panel frame"><h3>Module decisions <span class="cnt num">{len(dr)}</span><span class="src mono">{esc(sdir)}/spec.yaml · {esc(base_word)}</span>'
                         f'{pstate(pla["state"], bool(spec_base), state_tip("Module decisions (spec.yaml)", pla))}</h3>'
                         + (tbl(['', 'kind', 'concerns', 'options'], dr, 'bt comp fixed dec2') if dr else empty_state('none', 'no module decision', f'{sdir}/spec.yaml'))
                         + f'</div><div class="panel frame"><h3>System decisions naming {esc(m)} <span class="cnt num">{len(sysd)}</span><span class="src mono"{tip(l1tip)}>{esc(D.l1_file)}</span>'
                         f'<span class="pstate"><span class="stw st-candidate">status {esc(sstat)}</span></span></h3>'
                         + (tbl(['', 'kind', 'concerns', 'status'], sr, 'bt comp fixed dec2') if sr else '<span class="muted">none</span>') + '</div></div>')

    # first screen: life-cycle strip, context view, place, interfaces ----------------------------------------------------------------
    strip_def = [('PLR', 'Requirements', '#requirements', cells.get('PLR')), ('PLA', 'Architecture', '#spec', cells.get('PLA')),
                 ('PLM', 'Micro-architecture', '#uarch', cells.get('PLM')), ('RTL', 'RTL', '#rtl', cells.get('RTL')),
                 ('RUV', 'Unit verification', '#verification', cells.get('RUV')), ('GMA', 'Golden model', '#golden', cells.get('GMA')),
                 ('SWA', 'Driver', '#methods', swa)]
    tiles = []
    for code, name, href, c in strip_def:
        c = c or nocell
        st = c['state']
        extra = (f'<br>SWR: {esc(STATE_LABEL.get(swr["state"], swr["state"]))}' if code == 'SWA' else '')
        fact = c.get('label') or ''
        more = f'<span class="lcx">{reach_txt}</span>' if code == 'PLR' else ''
        tiles.append(f'<a class="lct st-{st}" href="{href}"{tip(state_tip(code + " · " + D.processes.get(code, {}).get("name", name), c, extra))}>'
                     f'<span class="lcc mono">{code}</span><span class="lcn">{esc(name)}</span>'
                     f'{"<span class=obk title=older&#32;baseline></span>" if c.get("base") else ""}'
                     f'<span class="lcg">{glyph(st)}</span><span class="lcs2 st-{st}">{esc(STATE_WORD.get(st, st))}</span>'
                     f'<span class="lcf">{esc(fact)}</span>{more}</a>')
    legend = ('<div class="legend mleg" aria-label="Legend">'
              + ''.join(f'<span class="lg">{glyph(s_)}{t}</span>' for s_, t in
                        (('released', 'released'), ('approved', 'approved'), ('candidate', 'candidate'), ('planned', 'planned'),
                         ('decision', 'by decision'), ('legacy', 'earlier specification'), ('none', 'no work product')))
              + '<span class="lg"><span class="obk"></span>older baseline</span></div>')
    ctx, _ = context_svg(D, V, L, m, C)
    lg = []
    for it in C['items']:
        arrow = {'in': '←', 'out': '→', 'both': '↔'}.get(it['dir'], '·')     # seen from the module
        lg.append(f'<li class="lgi" data-ref="{esc(it["id"])}"><span class="sw k-{it["kind"]}{" nospec" if not it["spec"] else ""}"></span>'
                  f'<span class="mono b">{L.a(it["id"])}</span><span class="dirw">{arrow}</span><span class="mono">{L.a(it["other"])}</span>'
                  + (f'<span class="spec mono">{proto_tag(spec, it["spec"])}</span>' if it['spec'] else '<span class="spec none">not in spec</span>')
                  + '</li>')
    for s in C['spec_only']:
        lg.append(f'<li class="lgi gone" data-ref="{esc(s)}"><span class="sw gone"></span><span class="mono">{L.a(s)}</span>'
                  f'<span class="spec none">spec only · not in system architecture</span></li>')
    place = place_svg(D, V, L, m, C)

    # 09 issues (last, so that every issue linked above is listed) ------------------------------------------------------------------
    # an issue counts for the module when it names the module (identifier or files) or one of its interfaces;
    # issues that only flows of the module cite are listed apart, "via flows"
    names = [m] + [it['id'] for it in C['items']] + [i['id'] for i in spec.get('interfaces') or []]
    nrx = re.compile('|'.join(rf'\b{re.escape(n)}\b' for n in OrderedDict.fromkeys(names)))
    direct = {i['id'] for i in D.issues.values() if nrx.search(i['question'])}
    # WI-062 role test: an issue the specification itself cites (a value held by it, a statement naming it) is listed too
    cited = set(re.findall(r'ISS-\d+', json.dumps(spec) + json.dumps(md) + json.dumps(regs or {}) + json.dumps(tests or {}, default=str)))
    direct |= {x for x in cited if x in D.issues}
    via = OrderedDict()
    for f in shown:
        for tok in OrderedDict.fromkeys(re.findall(r'ISS-\d+', json.dumps(f))):
            if tok in D.issues and tok not in direct:
                via.setdefault(tok, []).append(f['id'])
    L.frozen = direct | set(via)

    def iss_order(ids):
        return sorted((D.issues[x] for x in ids), key=lambda i: (not i['status'].startswith('open'), -i['num']))

    def iss_rows(lst, last):
        out = []
        for i in lst:
            op = i['status'].startswith('open')
            q = plain(i['question'])
            cells_ = last(i)
            out.append(f'<tr id="{esc(i["id"])}" class="xpr" data-xp="{esc(i["id"])}"{tip(key_tip(i["id"], q, extra=" · " + esc(i["status"]) + " · " + esc(i["file"])))}>'
                       f'<td class="mono b">{selfa(i["id"])}</td><td><span class="chip st-{"open" if op else "closed"}">{esc(i["status"])}</span></td>'
                       f'<td class="nw">{esc(issue_kind(i["question"]))}</td><td>{esc(words(i["question"], 70))}</td>{cells_}</tr>'
                       f'<tr class="xt" id="xp-{esc(i["id"])}" hidden><td></td><td colspan="4"><p>{L.linkify(i["question"])}</p>'
                       + (f'<p class="answer"><span class="lbl">answer</span> {L.linkify(i["answer"])}</p>' if i['answer'] else '')
                       + f'<p class="bas mono">{esc(i["file"])}</p></td></tr>')
        return out
    ilist = iss_order(direct)
    isr = iss_rows(ilist, lambda i: f'<td>{esc(i["owner"])}</td>')
    vlist = iss_order(via)
    vr = iss_rows(vlist, lambda i: f'<td>{L.ids(via[i["id"]])}</td>')
    nopen = sum(1 for i in ilist if i['status'].startswith('open'))
    vopen = sum(1 for i in vlist if i['status'].startswith('open'))
    body['issues'] = ('Issues', None, f'{nopen} open · {len(ilist) - nopen} closed · {len(vlist)} via flows', '',
                      (f'<div class="srcline mono">naming {esc(m)}, its files or its interfaces · {esc(" · ".join(D.cfg["issues"]["files"][k]["path"] for k in range(len(D.cfg["issues"]["files"]))))}</div>'
                       + (tbl(['', 'status', 'kind', 'concerns', 'owner'], isr[:2 * nopen], 'bt comp fixed iss2')
                          + (f'<details class="closedi"><summary>{len(ilist) - nopen} closed</summary>'
                             + tbl(['', 'status', 'kind', 'concerns', 'owner'], isr[2 * nopen:], 'bt comp fixed iss2') + '</details>'
                             if len(ilist) > nopen else '') if isr
                          else '<div class="mstate frame"><span class="mwhat">no issue names this module</span></div>')
                       + f'<h3 class="viah">Via flows <span class="cnt num">{len(vlist)}</span><span class="src mono">{vopen} open · cited by a flow of {esc(m)}, not naming the module</span></h3>'
                       + (tbl(['', 'status', 'kind', 'concerns', 'flows'], vr, 'bt comp fixed iss2') if vr else '<span class="muted">none</span>')))

    # ------------------------------------------------------------------ assemble
    # tabs (WI-062 round 1): the work of the PL engineer first, then the verification engineer, then the trace and the records
    TAB_ORDER = ['spec', 'registers', 'methods', 'flows', 'verification', 'requirements', 'decisions', 'issues', 'uarch']
    secs = [x for x in TAB_ORDER if x in body] + [x for x in body if x not in TAB_ORDER]
    nums = {sid: k + 1 for k, sid in enumerate(secs)}
    nav = []
    navfact = {'requirements': f'{len(allocated)} allocated · {len(reqrows)} module', 'spec': f'{nst} statements',
               'registers': f'{nreg} registers', 'methods': f'{len(meth_l1)} methods',
               'flows': f'{len(shown)} flows · {nthr} in thread', 'uarch': STATE_WORD.get(plm['state'], ''),
               'verification': f'{len(tps)} test points', 'decisions': f'{len(dr)} module · {len(sysd)} system',
               'issues': f'{nopen} open · {len(ilist) - nopen} closed · {len(vlist)} via flows'}
    for sid in secs:
        title, state, fact, btip, _ = body[sid]
        nav.append(f'<a class="nv" role="tab" data-tab="{sid}" href="#{sid}"{tip(btip) if btip else ""}><span class="mono nvn">{nums[sid]:02d}</span>'
                   + (glyph(state) if state else '') + f'<span class="nvt">{esc(title)}</span><span class="nvf">{esc(navfact.get(sid, ""))}</span></a>')
    mods = list(D.specs)
    o = [page_head(f'{m} · module · {PROJ} projections', '../assets/site.css', 'light', '../') + '\n']
    o.append(f'<body class="module modpage overview tabbed" data-rev="{D.rev}" data-built="{esc(built)}">')
    o.append('<nav class="topbar" aria-label="Pages"><a class="home mono" href="../index.html">' + esc(PROJ) + '</a>'
             '<a class="tb" href="../index.html">Life cycle</a><a class="tb" href="../system.html">System explorer</a>'
             '<a class="tb" href="../requirements.html">Requirements</a><a class="tb" href="../software.html">Software</a>'
             '<span class="crumb">Modules</span>'
             + ''.join(f'<a class="tb mono{" on" if x == m else ""}" href="{esc(x)}.html"{" aria-current=page" if x == m else ""}>{esc(x)}</a>' for x in mods)
             + '<span class="tb-fill"></span>' + theme_switch() + '</nav>')
    o.append('<div class="sheet">')
    o.append(stale_banner())
    o.append(f'''<div class="mfirst">
<header class="ovhead mhead titleblock mod" id="{esc(m)}">
  <div>
    <div class="eyebrow">Module · {esc(V.place(m))} · {" · ".join(L.a(x) if is_ref(x) else L.a(x) + ' <span class="en">' + esc(clip(V.name(x), 40)) + '</span>' for x in V.chain(m)[1:] + ([V.card] if V.card else []))}</div>
    <h1><span class="mono">{esc(m)}</span> <span class="h1name">{esc(e.get("name", ""))}</span></h1>
  </div>
  <dl class="rev">
    <div><dt>Built from</dt><dd class="mono">{esc(D.sfu.name)} @ {esc(D.rev_short)}</dd></div>
    <div><dt>Specification</dt><dd class="mono">{esc(rel_tag or "no tag")} {base_mark()}</dd></div>
    <div><dt>Commit date</dt><dd class="mono num">{esc(D.rev_date[:16].replace("T", " "))}</dd></div>
    <div><dt>Page built</dt><dd class="mono num">{esc(built)} {dirty}</dd></div>
  </dl>
</header>
<section class="lcrow" aria-label="Life cycle of {esc(m)}">{"".join(tiles)}</section>
{legend}
<div class="mmain">
  <figure class="mctx frame" aria-label="Context view">
    <figcaption class="mcap"><span class="mct">Context view</span><span class="src mono"{tip(l1tip)}>system architecture · {esc(D.l1_dir)}/ · {esc(l1w)}</span></figcaption>
    {ctx}
    <div class="ctxleg"><span class="lg"><span class="sw k-ctl"></span>PS</span><span class="lg"><span class="sw k-stream"></span>PL</span><span class="lg"><span class="sw k-call"></span>RFSoC block</span><span class="lg"><span class="sw k-ext"></span>outside the RFSoC</span><span class="lg"><span class="sw k-clock"></span>clock</span><span class="lg"><span class="sw k-reset"></span>reset</span><span class="lg"><span class="sw nospec"></span>not in the specification</span><span class="lg">▸ direction: specification</span></div>
  </figure>
  <div class="mside">
    <figure class="mplace frame" aria-label="Place in the system">
      <figcaption class="mcap"><span class="mct">Place in the system</span><span class="plg"><span class="pmk me"></span>{esc(m)}<span class="pmk nbr"></span>neighbour<span class="pmk"></span>element</span></figcaption>
      {place}
    </figure>
    <div class="mifl frame"><div class="mcap"><span class="mct">Interfaces <span class="cnt num">{len(C["items"])}</span></span><span class="src mono">system architecture · spec {esc(rel_tag)}</span></div>
    <ol class="iflegend">{"".join(lg)}</ol></div>
  </div>
</div>
<nav class="mnav" role="tablist" aria-label="Sections">{"".join(nav)}</nav>
</div>''')
    for sid in secs:
        title, state, fact, btip, html_ = body[sid]
        o.append(f'<section class="block msec" id="{sid}">' + section_head(nums[sid], title, state, fact, btip) + html_ + '</section>')
    o.append('</div><div class="tip" id="tip" role="tooltip" hidden></div>')
    o.append('<script src="../assets/latest-rev.js"></script><script src="../assets/module.js"></script>'
             '<script src="../assets/site.js"></script></body></html>')
    page = '\n'.join(o)
    for tok in set(L.used_issues) - L.frozen:      # cited here, not listed here: the link goes to the issue table
        iss = D.issues[tok]
        page = re.sub(rf'(<a class="id[^"]*"[^>]*?)href="#{tok}"', lambda mm: f'{mm.group(1)}href="{L.src}{iss["file"]}#{tok}"', page)
    return check_anchors(page, m)


def check_anchors(page, m):
    """An in-page identifier link without its target becomes plain text and is named in the build log."""
    ids = set(re.findall(r'\sid="([^"]+)"', page))
    bad = set()

    def fix(mm):
        tgt = html.unescape(mm.group(2)[1:])
        if not tgt or tgt in ids:
            return mm.group(0)
        bad.add(tgt)
        return f'<span class="id">{mm.group(4)}</span>'
    page = re.sub(r'<a class="id[^"]*"([^>]*?)href="(#[^"]*)"([^>]*)>(.*?)</a>', fix, page)
    if bad:
        print(f'modules/{m}.html: {len(bad)} in-page link(s) without a target, shown as text: {" ".join(sorted(bad))}')
    return page
