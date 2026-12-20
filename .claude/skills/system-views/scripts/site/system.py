"""Page kind: the system explorer (system.html), iteration 2: level 1 of the whole system as the work products hold
it today, four zoom levels, one diagram each, laid out and routed at build time.

  0 CONTEXT   the card (system of interest) and its external elements          syr/context/product-tree.yaml
  1 <soi>     the parts of the card; the RFSoC opens in place                    product tree (interfaces typed)
  2 <device>  the RFSoC: PS and PL inside it, the RF tiles and GTY quads; the    arch/model/elements/*.yaml
              card parts and external elements as ports on its frame
  3 L3:<id>   one element as a black box with its interfaces, clocks and resets, arch/model/elements/*.yaml
              and its neighbours; a module with a specification links to its module page
The operational scenarios are the flows of level 1 (arch/model/system.yaml flows, subfunctions), grouped by the
thread file (arch/threads/<thread>.yaml scenarios); each is played step by step over level 2. The released thread
(tag sya-<thread>-v1) is marked as such: its scenarios OS-xx, its elements and interfaces, never drawn as current.
Layout and routing: geometry.py of the system-views skill (read only): Model, Builder and Router. This module adds the
placement of each level, the bundling of parallel interfaces (levels 0 and 1), the folding of an element nested in a
module (a vendor IP inside a developed module) onto that module, and the PS-to-PL control interfaces drawn as one bus."""
import copy
import heapq
import json
import re
from collections import OrderedDict, defaultdict

from common import THREAD, PROJ, APP, pres, esc, git, short as clip, plain, page_head, topbar, stale_banner, built_time
from states import wp, commits_since, APPROVAL, BASE_PATH

import geometry as G   # read only; build.py puts the skill folder on sys.path (see --skill-views)

CTX = G.CTX
# drawing categories of a level-1 interface: the model gives no kind, so the line is drawn by the kinds of its two
# ends (a drawing rule, stated in the legend), never by a kind the file does not give
TCATS = ('tcall', 'tctl', 'tpath', 'tside')
G.KINDS = tuple(k for k in G.KINDS if k not in TCATS + ('bundle',)) + TCATS + ('bundle',)
G.T_PORT = 16.5           # port labels: 12 px at the smallest scale of the main views
G.T_TITLE = 16.5          # block titles, as drawn
G.T_FULL = 16.5           # interface labels, as drawn (the label box was measured at 12.5 and the text overran it)
AUTO_CARD = False

# short drawing names (as the aliases of the system-views presentation file; the full name is on the hover card)
ALIAS = {str(k): v for k, v in (pres('aliases') or {}).items()}


# the two base blocks of the RFSoC regions are named by what they are, not by their identifier (change 7)
BASES = {'ps': 'PS hardware', 'pl': 'PL fabric'}


def short_of(it):
    return ALIAS.get(it['id']) or alias(it['name'])


def alias(name):
    """Short drawing name: the name without a trailing parenthesis longer than four characters."""
    m = re.match(r'^(.*?)\s*\(([^()]*)\)$', name)
    if m and len(m.group(2)) > 4:
        return m.group(1)
    return name


def id_lines(x, width, size=G.T_TITLE):
    """An identifier as drawn in a block: one line, or broken after an underscore when it does not fit."""
    if G.tw(x, size, True) <= width or '_' not in x:
        return [x]
    parts = re.findall(r'[^_]+_?', x)
    out, cur = [], ''
    for p in parts:
        if cur and G.tw(cur + p, size, True) > width:
            out.append(cur)
            cur = p
        else:
            cur += p
    out.append(cur)
    return out


# ----------------------------------------------------------------------------- level 1 as the page reads it

class Level1:
    """Product tree (context and card) + system architecture (arch/model/system.yaml and arch/model/elements/*.yaml) + the thread
    file + the released thread (tag), as one drawing source."""

    def __init__(self, P):
        self.P = P
        self.E = P.l1_elements
        self.tree, self.tree_file = P.tree, P.tree_file
        self.pt = {i['id']: i for i in P.tree['items']}
        self.soi = next(i['id'] for i in P.tree['items'] if i.get('soi'))
        self.rfsoc = self.E['ps']['parent']
        self.l1 = P.l1 or {}
        self.l1_file, self.l1_dir = P.l1_file, P.l1_dir
        self.ifs, self.clocks, self.resets, self.syncs, self.methods = (OrderedDict() for _ in range(5))
        for e in self.E.values():
            for i in e.get('interfaces') or []:
                self.ifs[i['id']] = {**i, 'owner': e['id']}
            for k, d in (('clocks', self.clocks), ('resets', self.resets), ('syncs', self.syncs)):
                for c in e.get(k) or []:
                    d.setdefault(c['id'], {**c, 'owner': e['id']})
            for mm in e.get('methods') or []:
                self.methods[mm['id']] = {**mm, 'owner': e['id']}
        self.mif = {}                           # method -> the interface that lists it
        for i in self.ifs.values():
            for mm in i.get('methods') or []:
                self.mif.setdefault(mm, i['id'])
        self.alloc = defaultdict(list)
        for a in self.l1.get('allocations') or []:
            for t in a.get('to') or []:
                self.alloc[t].append(str(a['requirement']))
        self.decisions = OrderedDict((d['id'], d) for d in self.l1.get('decisions') or [])
        self._flows()
        self._release()

    # ---- structure
    def chain(self, x):
        out = []
        while x in self.E:
            out.append(x)
            x = self.E[x].get('parent')
        return out

    def drawn(self, x):
        """The block an element is drawn as at levels 2 and 3: itself, or the developed element or IP it is nested in."""
        e = self.E.get(x)
        if not e:
            return x
        p = e.get('parent')
        if p in self.E and self.E[p]['kind'] in ('pl-module', 'ps-component', 'ip'):
            return self.drawn(p)
        return x

    def group(self, x):
        """PS, PL or RFSoC for an element drawn inside the RFSoC; None outside it."""
        if x == 'ps':
            return 'PS'
        if x == 'pl':
            return 'PL'
        ch = self.chain(x)
        if self.rfsoc not in [self.E[c].get('parent') for c in ch]:
            return None
        kinds = {self.E[c]['kind'] for c in ch}
        if 'ps-software' in kinds:
            return 'PS'
        if 'pl-firmware' in kinds:
            return 'PL'
        return 'RFSoC'

    def rfsoc_blocks(self):
        return [x for x in self.E if self.drawn(x) == x and self.group(x)
                and self.E[x]['kind'] not in ('pl-firmware', 'ps-software')]

    def card_parts(self):
        return [i['id'] for i in self.tree['items'] if i.get('parent') == self.soi and i['kind'] == 'element']

    def kind(self, x):
        if x in self.E:
            return self.E[x]['kind']
        return 'external' if self.pt.get(x, {}).get('kind') == 'external' else 'part'

    def tcat(self, ends):
        """tcall: PS component to PS component; tctl: PS to PL, or a PS component to a device; tpath: both ends in
        the PL or the RF and GTY blocks of the RFSoC; tside: to a card part or an external element."""
        k = [self.kind(e) for e in ends]
        g = [self.group(e) for e in ends]
        if k == ['ps-component', 'ps-component']:
            return 'tcall'
        if set(g) == {'PS', 'PL'} or ('ps-component' in k and any(x in ('pl-module', 'ip', 'device', 'block') for x in k)):
            return 'tctl'
        if all(x in ('PL', 'RFSoC') for x in g):
            return 'tpath'
        return 'tside'

    def is_bus(self, i):
        """A PS-to-PL control interface: a PS component to a PL module or IP (drawn as one bus at level 2)."""
        a, b = i['ends']
        return ({self.group(a), self.group(b)} == {'PS', 'PL'} and 'ps-component' in (self.kind(a), self.kind(b))
                and 'ps' not in (a, b) and 'pl' not in (a, b))

    def name(self, x):
        if x in self.E:
            return self.E[x]['name']
        if x in self.pt:
            return self.pt[x]['name']
        return x

    # ---- flows of level 1, the thread, their states
    def _flows(self):
        P = self.P
        ops = OrderedDict((s['id'], s) for s in (P.opscon or {}).get('scenarios') or [])
        self.ops = ops
        raw = (P.sfu / self.l1_file).read_text(encoding='utf-8').splitlines() if self.l1 else []
        comments = {}
        for n, line in enumerate(raw):
            m = re.match(r'^- (?:scenario|id): (\S+)', line)
            if m:
                j, c = n - 1, []
                while j >= 0 and raw[j].startswith('#'):
                    c.insert(0, raw[j].lstrip('# '))
                    j -= 1
                comments[m.group(1)] = ' '.join(c)
        self.flows = OrderedDict()
        for f in (self.l1.get('flows') or []) + (self.l1.get('subfunctions') or []):
            fid = f.get('scenario') or f['id']
            o = ops.get(fid, {})
            text = comments.get(fid, '') + ' ' + str(f.get('note') or '')
            hit = APPROVAL.search(text)
            state = 'approved' if hit else 'candidate'
            why = (text[hit.start():hit.start() + 140].split(';')[0] if hit else
                   'no approval in its note or in the comment above it')
            self.flows[fid] = {'id': fid, 'flow': f, 'name': f.get('name') or o.get('name') or fid,
                               'level': f.get('level') or o.get('level') or '', 'actor': f.get('actor') or o.get('actor'),
                               'goal': f.get('goal') or '', 'trigger': f.get('trigger') or o.get('trigger') or '',
                               'outcome': f.get('outcome') or o.get('outcome') or '',
                               'satisfies': f.get('satisfies') or o.get('satisfies') or [],
                               'state': state, 'why': why}
        td = P.thread_doc or {}
        self.thread_file = P.thread_file
        self.thread_sel = list(td.get('scenarios') or [])
        self.thread_map = {m['was']: m['to'] for m in td.get('mapping') or []}
        self.thread_state = wp(P, [P.thread_file], f'sya-{THREAD}-v*', 'thread')['state'] if td else 'none'
        self.invoked_by = defaultdict(list)

        def walk(sts, fid):
            for st in sts:
                if st.get('invoke'):
                    self.invoked_by[st['invoke']].append(fid)
                for a in st.get('alt') or []:
                    walk(a.get('steps') or [], fid)
        for fid, f in self.flows.items():
            walk(f['flow'].get('steps') or [], fid)

    # ---- the released thread (tag sya-<thread>-v1): what it held, and where it went in level 1
    def _release(self):
        P = self.P
        self.rel_tag = P.release_tag
        self.rel_since = commits_since(P, self.rel_tag) if self.rel_tag else 0
        rm = P.model or {}
        self.rel_el = OrderedDict((e['id'], e) for e in rm.get('elements') or [])
        self.rel_if = OrderedDict((i['id'], i) for i in rm.get('interfaces') or [])
        self.rel_clk = OrderedDict((c['id'], c) for c in (rm.get('clocks') or []) + (rm.get('resets') or []))
        self.rel_meth = OrderedDict((m['id'], m) for m in rm.get('methods') or [])
        self.rel_os = OrderedDict((s['id'], s) for s in (P.scen or {}).get('scenarios') or [])
        self.rel_file = P.model_file
        self.rel_scen_file = P.scen_file
        # an element of the release as level 1 draws it: the same identifier, or for a device the product-tree
        # element it refined (its parent)
        self.rel_to_l1 = {}
        for x, e in self.rel_el.items():
            if x in self.E:
                self.rel_to_l1[x] = x
            elif e.get('kind') == 'device' and e.get('parent') in self.E:
                self.rel_to_l1[x] = e['parent']
        self.os_of = {v: k for k, v in self.thread_map.items()}       # system architecture flow -> released OS


# ----------------------------------------------------------------------------- step paths

def step_router(M):
    """The interfaces a step crosses: the cheapest chain of system architecture interfaces between its two lifelines; a call ends
    on the interface that lists its method. A component of the PS software reaches the PS it runs on (the allocation
    of sfu_software), at a higher cost than an interface. Inferred from the model, not stated per step."""
    adj = defaultdict(list)
    for i in M.ifs.values():
        a, b = i['ends']
        adj[a].append((b, i['id'], 1.0))
        adj[b].append((a, i['id'], 1.0))
    for x in M.E:
        if M.group(x) == 'PS' and x != 'ps' and M.E[x]['kind'] == 'ps-component':
            adj[x].append(('ps', None, 1.6))
            adj['ps'].append((x, None, 1.6))

    def path(s, t):
        if s == t:
            return [s], []
        dist, prev, q = {s: 0}, {}, [(0, s)]
        while q:
            d, x = heapq.heappop(q)
            if x == t:
                break
            if d > dist[x]:
                continue
            for y, f, c in adj[x]:
                if d + c < dist.get(y, 1e9):
                    dist[y], prev[y] = d + c, (x, f)
                    heapq.heappush(q, (d + c, y))
        if t not in prev:
            return None, None
        nodes, legs = [t], []
        while nodes[-1] in prev:
            x, f = prev[nodes[-1]]
            legs.append(f)
            nodes.append(x)
        return nodes[::-1], legs[::-1]

    def route(st):
        s, t = st.get('from'), st.get('to')
        if not (s and t):
            return ([s] if s else []), [], 'none'
        meth = st.get('call')
        if meth and meth in M.mif:
            i = M.ifs[M.mif[meth]]
            near = [e for e in i['ends'] if e != t]
            if near and t in i['ends']:
                nodes, legs = path(s, near[0])
                if nodes is not None:
                    return nodes + [t], legs + [i['id']], 'method'
        nodes, legs = path(s, t)
        if nodes is None:
            return [s, t], [], 'unrouted'
        return nodes, legs, 'path'
    return route


def stated_router(M):
    """WI-050 A1.2 (no inferred fact, Q5, D10 a): the interface a step crosses only where system architecture states it: a call
    whose method is listed by exactly one interface whose two ends are the step's sender and receiver ('stated'), or the one interface that lists the method and ends at
    the receiver (that leg only: 'partial'). Any other step
    (a reply, a message, a call whose method no such interface lists) has no stated path: 'unstated'; its two
    lifelines are lit, no line. No route is derived."""
    def route(st):
        s, t = st.get('from'), st.get('to')
        if not (s and t):
            return ([s] if s else []), [], 'none'
        meth = st.get('call')
        if meth:
            hit = [i['id'] for i in M.ifs.values() if meth in (i.get('methods') or []) and set(i['ends']) == {s, t}]
            if len(hit) == 1:
                return [s, t], hit, 'stated'
            # the one interface that lists the method and ends at the receiver: that leg is stated; the way from the
            # sender to its near end is not ('partial': shown as "path not stated" for that part)
            near = [i for i in M.ifs.values() if meth in (i.get('methods') or []) and t in i['ends'] and s not in i['ends']]
            if len(near) == 1:
                n = [e for e in near[0]['ends'] if e != t][0]
                return [s, n, t], [None, near[0]['id']], 'partial'
        return ([s, t] if s != t else [s]), [], 'unstated'
    return route


def scenarios(M):
    route = stated_router(M)
    out, unrouted = [], []

    def conv(st):
        o = {'from': st.get('from'), 'to': st.get('to'), 'traces': [str(t) for t in st.get('traces') or []]}
        for k in ('call', 'message', 'reply', 'invoke'):
            if k in st:
                o['k'], o['t'] = k, str(st[k])
        if 'wait' in st:
            o['k'] = 'wait'
            w = st['wait']
            o['t'] = w.get('condition') if isinstance(w, dict) else str(w)
            if isinstance(w, dict) and w.get('issue'):
                o['issue'] = w['issue']
        if st.get('args'):
            o['args'] = {k: str(v) for k, v in st['args'].items()}
        hops, legs, how = route(st)
        o['hops'], o['legs'], o['how'] = hops, legs, how
        o['via'] = [x for x in legs if x]
        if how == 'unrouted':
            unrouted.append(f"{o['from']}->{o['to']}")
        if st.get('alt'):
            o['alt'] = [{'when': a.get('when'), 'steps': [conv(x) for x in a.get('steps') or []]} for a in st['alt']]
        return o
    for fid, f in M.flows.items():
        F = f['flow']
        out.append({'id': fid, 'name': f['name'], 'level': f['level'], 'actor': f['actor'], 'goal': f['goal'],
                    'trigger': f['trigger'], 'outcome': f['outcome'], 'satisfies': [str(x) for x in f['satisfies']],
                    'fail': F.get('on_call_failure'), 'lifelines': F.get('lifelines') or [],
                    'state': f['state'], 'why': f['why'], 'thread': fid in M.thread_sel,
                    'v1': M.os_of.get(fid), 'invokedBy': M.invoked_by.get(fid, []),
                    'steps': [conv(x) for x in F.get('steps') or []]})
    return out, sorted(set(unrouted))


def thread_sets(M, scen):
    """Elements of the thread today (lifelines and every element a step crosses, with their parents) and of the
    released thread (its elements and lifelines as system architecture draws them)."""
    today = set()

    def walk(sts):
        for st in sts:
            today.update(x for x in st['hops'] if x)
            for a in st.get('alt') or []:
                walk(a['steps'])
    for s in scen:
        if s['thread']:
            today.update(s['lifelines'])
            walk(s['steps'])
    for x in list(today):
        today.update(M.chain(x))
    today.add(M.soi)
    rel = set(M.rel_to_l1.values())
    for s in M.rel_os.values():
        rel.update(M.rel_to_l1.get(x, x) for x in s.get('lifelines') or [])
    for x in list(rel):
        rel.update(M.chain(x))
    rel.add(M.soi)
    return today, rel


# ----------------------------------------------------------------------------- builder with bundles, fixed sides, bus lanes

_CUR = {'b': None}


def _hit(seg, r):
    (x1, y1), (x2, y2) = seg
    return r[0] < max(x1, x2) and r[0] + r[2] > min(x1, x2) and r[1] < max(y1, y2) and r[1] + r[3] > min(y1, y2)


def place_label(pts, text, taken, size, mono=False):
    """An interface label on its line, with a gap: the box is the text plus 11 px each side, the line is hidden under it,
    and no bend of its own line comes within 4 px of the box. The first pass also keeps every other line 4 px away;
    where parallel lines 10 px apart leave no such place, the second pass lets them run under the box (never over the
    text: the box is opaque and drawn above the lines)."""
    b = _CUR['b']
    others = [o['pts'] for o in b._out if o['pts'] is not pts] if b else []
    segs = list(zip(pts, pts[1:]))
    order = sorted(segs, key=lambda sg: -(abs(sg[0][0] - sg[1][0]) + abs(sg[0][1] - sg[1][1])))
    variants = [[text]]
    if ' ' in text:                                   # a long name on two lines when one line does not fit
        sp = [i for i, ch in enumerate(text) if ch == ' ']
        k = min(sp, key=lambda i: abs(i - len(text) / 2))
        variants.append([text[:k], text[k + 1:]])
    for strict in (True, False):
        for lines in variants:
            w = max(G.tw(t, size, mono) for t in lines) + 22
            h = len(lines) * (size + 4) + 10
            for a, c in order:
                L = abs(a[0] - c[0]) + abs(a[1] - c[1])
                if L < (w if a[1] == c[1] else h) + 24:
                    continue
                for frac in (0.5, 0.35, 0.65, 0.25, 0.75, 0.18, 0.82, 0.12, 0.88):
                    mx, my = a[0] + (c[0] - a[0]) * frac, a[1] + (c[1] - a[1]) * frac
                    box = (mx - w / 2, my - h / 2, w, h)
                    if any(G.overlaps(box, t) for t in taken):
                        continue
                    wide = (box[0] - 4, box[1] - 4, w + 8, h + 8)
                    if strict and any(_hit(sg, wide) for o in others for sg in zip(o, o[1:])):
                        continue
                    if any(_hit(sg, wide) for sg in segs if sg != (a, c)):
                        continue
                    return {'text': text, 'lines': lines, 'x': mx, 'y': my, 'w': w, 'h': h, 'box': box, 'size': size,
                            'under': not strict}
    if b:
        b.warnings.append(f'label {text!r}: no place')
    return None


G.place_label = place_label


class Builder(G.Builder):
    def __init__(self, m, layout, bundle=False, sides=None, prefix=''):
        super().__init__(m, layout)
        self.bundle, self.sides, self.prefix = bundle, sides or {}, prefix
        self.members = {}
        self._out = []

    def build(self, c):
        _CUR['b'] = self
        self._out = []
        return super().build(c)

    def edge_out(self, e, pts, kind):
        o = super().edge_out(e, pts, kind)
        self._out.append(o)
        return o

    def far_side(self, c, far):
        if far in self.sides:
            return self.sides[far]
        return super().far_side(c, far)

    def _synth(self, c, key, fs, ends):
        bid = f'{self.prefix}{c}~' + '~'.join(key)
        cats = {self.m.cat[f['id']] for f in fs}
        self.m.items[bid] = {'id': bid, 'kind': 'interface', 'name': f'{len(fs)} interfaces', 'ends': ends}
        self.m.cat[bid] = cats.pop() if len(cats) == 1 else 'bundle'
        self.members[bid] = [f['id'] for f in fs]
        return {'id': bid, 'ends': ends}

    def edges_of(self, c):
        internal, boundary, selfp = super().edges_of(c)
        if not self.bundle:
            return internal, boundary, selfp
        gi = OrderedDict()
        for f, a, b in internal:
            gi.setdefault(tuple(sorted((a, b))), []).append((f, a, b))
        internal2 = []
        for key, lst in gi.items():
            if len(lst) == 1:
                internal2.append(lst[0])
            else:
                internal2.append((self._synth(c, key, [x[0] for x in lst], list(key)), key[0], key[1]))
        gb = OrderedDict()
        for f, inner, far in boundary:
            gb.setdefault((inner, self.lifted(c, far)), []).append((f, inner, far))
        boundary2 = []
        for key, lst in gb.items():
            if len(lst) == 1:
                boundary2.append(lst[0])
            else:
                boundary2.append((self._synth(c, key, [x[0] for x in lst], [key[0], lst[0][2]]), key[0], lst[0][2]))
        gs = OrderedDict()
        for f, far in selfp:
            gs.setdefault(self.lifted(c, far), []).append((f, far))
        selfp2 = []
        for key, lst in gs.items():
            if len(lst) == 1:
                selfp2.append(lst[0])
            else:
                selfp2.append((self._synth(c, ('self', key), [x[0] for x in lst], [c, lst[0][1]]), lst[0][1]))
        return internal2, boundary2, selfp2


class LaneRouter(G.Router):
    """The router of geometry, told where the bus runs: a line may cross a lane, not run along it."""
    lanes = []           # [(x0, y0, x1, y1)], horizontal or vertical
    keep_out = []        # [(x, y, w, h)]: headings and the frame tab, which no line may cross

    def __init__(self, W, H):
        super().__init__(W, H)
        for r in self.keep_out:
            self.block(r, 6)
        for x0, y0, x1, y1 in self.lanes:
            if y0 == y1:
                cells = [(i, round(y0 / G.G)) for i in range(int(x0 // G.G), int(x1 // G.G) + 1)]
            elif x0 == x1:
                cells = [(round(x0 / G.G), j) for j in range(int(y0 // G.G), int(y1 // G.G) + 1)]
            else:
                continue
            for _ in range(4):
                self.mark(cells)


def free_x(lo, hi, forbidden, margin=16, least=40):
    """The stretches of [lo, hi] outside the forbidden intervals (each widened by margin), longer than `least`."""
    iv = sorted((a - margin, b + margin) for a, b in forbidden)
    out, x = [], lo
    for a, b in iv:
        if a - x >= least:
            out.append((x, a))
        x = max(x, b)
    if hi - x >= least:
        out.append((x, hi))
    return out


def build_with_lanes(b, c, lanes, stub=10, down=(), zones=None):
    """Build a view with the lanes of the bus known to the router and a shorter straight stub out of a block side
    (level 2 has narrow gaps between its rows). zones: the frame, the headings (x0, x1, y0, y1) that no line crosses:
    the ports on the top side are moved onto the stretches outside them, and the end of a line on the top side of a
    block below a heading is moved past it."""
    keep, keep_stub, keep_facing, keep_sp = G.Router, G.STUB, G.facing, G.side_point
    seen = {}
    if zones:
        fx, fy, fw, fh = zones['frame']
        free = free_x(fx + 40, fx + fw - 40, [(h[0], h[1]) for h in zones['heads']])
        total = sum(b_ - a_ for a_, b_ in free)

        def side_point(r, side, t):
            x, y = keep_sp(r, side, t)
            if side != 'top':
                return (x, y)
            if list(r) == list(zones['frame']):             # a port on the frame: onto a free stretch, order kept
                if x in seen:
                    return (seen[x], y)
                near = [(k, v) for k, v in seen.items() if 0 < x - k <= 20.5]
                if near:
                    nx = near[-1][1] + (x - near[-1][0])
                else:
                    u = (x - (fx + 40)) / max(1.0, fw - 80) * total
                    nx = free[-1][1]
                    for a_, b_ in free:
                        if u <= b_ - a_:
                            nx = a_ + u
                            break
                        u -= b_ - a_
                    nx = round(nx / G.G) * G.G
                seen[x] = nx
                return (nx, y)
            for h in zones['heads']:                          # the top of a block just under a heading
                if h[3] <= r[1] <= h[3] + 50 and r[0] < h[1] + 16 and r[0] + r[2] > h[0] - 16 and h[0] - 16 <= x <= h[1] + 16:
                    nx = min(round((h[1] + 20) / G.G) * G.G, r[0] + r[2] - 10)
                    return (nx, y)
            return (x, y)
        G.side_point = side_point
        LaneRouter.keep_out = [(h[0], h[2], h[1] - h[0], h[3] - h[2]) for h in zones['heads']]

    def facing(ra, rb):                     # a flat block in a stack (RF tile, driver): lines leave by its left or right
        if list(ra) in down and rb[1] + rb[3] / 2 < ra[1]:
            return 'bottom'                 # the PS block: its drivers sit above it; its lines leave underneath
        if ra[3] <= 20:
            return 'right' if rb[0] + rb[2] / 2 > ra[0] + ra[2] / 2 else 'left'
        return keep_facing(ra, rb)
    LaneRouter.lanes = lanes
    G.Router, G.STUB, G.facing = LaneRouter, stub, facing
    try:
        return b.build(c)
    finally:
        G.Router, G.STUB, G.facing, G.side_point = keep, keep_stub, keep_facing, keep_sp
        LaneRouter.keep_out = []


# ----------------------------------------------------------------------------- placement rules

W0, H0 = 200, 60


def box(x, y, w=W0, h=H0):
    return [x, y, w, h]


def spec_from(nodes, pad=(190, 130), frame_pad=60):
    snap = lambda v: round(v / G.G) * G.G
    x0 = min(r[0] for r in nodes.values())
    y0 = min(r[1] for r in nodes.values())
    nodes = {k: [r[0] - x0, r[1] - y0, r[2], r[3]] for k, r in nodes.items()}
    x1 = max(r[0] + r[2] for r in nodes.values())
    y1 = max(r[1] + r[3] for r in nodes.values())
    mx, my = pad
    fx, fy = frame_pad if isinstance(frame_pad, tuple) else (frame_pad, frame_pad)
    out = {k: [snap(r[0] + mx), snap(r[1] + my), snap(r[2]), snap(r[3])] for k, r in nodes.items()}
    frame = [mx - fx, my - fy, snap(x1 + 2 * fx), snap(y1 + 2 * fy)]
    return {'canvas': [snap(x1 + 2 * mx), snap(y1 + 2 * my)], 'frame': frame, 'nodes': out, 'shift': (mx - x0, my - y0)}


SIDES = {str(k): v for k, v in (pres('layout', 'context_sides') or {}).items()}


def place_context(m):
    side = defaultdict(list)
    for n in m.children[CTX]:
        if n != m.soi:
            side[SIDES.get(n, 'bottom')].append(n)
    cw, ch = 560, 440
    gx = 230
    cx, cy = W0 + gx, 140
    nodes = {m.soi: box(cx, cy, cw, ch)}
    for i, n in enumerate(side['left']):
        nodes[n] = box(0, cy + ch / 2 - (len(side['left']) * 130 - 70) / 2 + i * 130)
    for i, n in enumerate(side['right']):
        nodes[n] = box(cx + cw + gx, cy + ch / 2 - (len(side['right']) * 100 - 40) / 2 + i * 100)
    for i, n in enumerate(side['top']):
        nodes[n] = box(cx + cw / 2 - (len(side['top']) * 260 - 60) / 2 + i * 260, 0)
    for i, n in enumerate(side['bottom']):
        nodes[n] = box(cx + cw / 2 - (len(side['bottom']) * 260 - 60) / 2 + i * 260, cy + ch + 140)
    sp = spec_from(nodes, pad=(60, 60))
    sp['frame'] = None
    return sp


def place_card(m):
    """System architecture: the RFSoC in the middle (it opens into level 2); memories, storage and power on its left; the analog
    front ends and the mezzanine card on its right (where the RF and optical interfaces leave); the clock devices
    underneath, in the order of the clock chain."""
    nodes = {}
    w = 160

    def column(ids, x, y0, wd, h, g):
        y = y0
        for n in ids:
            nodes[n] = box(x, y, wd, h)
            y += h + g
        return y - g
    left = [str(x) for x in pres('layout', 'card_left', default=[]) if str(x) in m.items]
    right = [str(x) for x in pres('layout', 'card_right', default=[]) if str(x) in m.items]
    bottom = [str(x) for x in pres('layout', 'card_bottom', default=[]) if str(x) in m.items]
    y1 = column(left, 0, 0, w, 56, 30)
    rw, rh = 460, max(y1, 420)
    nodes[str(pres('programmable_device'))] = box(w + 90, 0, rw, rh)
    xr = w + 90 + rw + 90
    column(right, xr, 40, w, 70, 70)
    yb = rh + 110
    bw = (rw + 2 * 90 + 2 * w - 3 * 50) / 4
    for i, n in enumerate(bottom):
        nodes[n] = box(i * (bw + 50), yb, bw, 56)
    missing = [k for k in m.children[m.soi] if k not in nodes]
    for i, n in enumerate(missing):
        nodes[n] = box(xr, yb + i * 80, w, 56)
    return spec_from(nodes, pad=(190, 110), frame_pad=50)


# the order of the datapath, DL from the OBG link to the RF interface (the level-1 interfaces give it)
LAY = pres('layout', default={})
DL = list(LAY.get('datapath_dl') or [])
SPAN = tuple(LAY.get('datapath_span') or ())     # blocks on both the DL and the UL path
WIDE = list(LAY.get('datapath_wide') or DL[:1])
UL = LAY.get('datapath_ul') or {}
SIDE1 = [(k, r) for r, k in enumerate(LAY.get('side1') or [])]
SIDE2 = [(k, r) for r, k in enumerate(LAY.get('side2') or [])]
L2SIDES = {str(k): v for k, v in (LAY.get('level2_sides') or {}).items()}


def wid(x, size=G.T_TITLE, maxw=150):
    lines = id_lines(x, maxw, size)
    return max(G.tw(l, size, True) for l in lines) + 20, len(lines)


def place_rfsoc(M, kids):
    """Level 2: the PS on the left: the application element on top of its drivers, one driver per row in the order of the blocks they
    drive, the PS block underneath; the PL on the right, its datapath top to bottom: the OBG link on top, the DL path
    down the left column, the UL path up the right column, the RF interface at the bottom; the blocks beside the path
    in two columns at its right, the RF tiles in the outer one (the analog front ends are on the right of the RFSoC);
    the PL block at the bottom. Returns the blocks, the PS and PL group rectangles and the x of the lanes."""
    n = {}
    ps_kids = [k for k in kids if M.group(k) == 'PS' and k not in ('ps', APP)]
    order = {m: i for i, m in enumerate(DL + ([UL['element']] if UL else []) + [k for k, _ in SIDE1 + SIDE2])}

    def dkey(d):
        tgt = [e for i in M.ifs.values() if d in i['ends'] and M.is_bus(i) for e in i['ends'] if e != d]
        t = M.drawn(tgt[0]) if tgt else None
        return (0, order.get(t, 50), d) if t else (1, 0 if M.E[d].get('interfaces') else 1, d)
    drivers = sorted(ps_kids, key=dkey)
    dw = max(G.tw(d, G.T_TITLE, True) for d in drivers) + 20
    dh, pitch, y0 = 22, 25, 62
    call = 10
    xd = 34
    ps_w = xd + dw
    n[APP] = box(0, 0, ps_w, 42)
    for i, d in enumerate(drivers):
        n[d] = box(xd, y0 + i * pitch, dw, dh)
    y_ps = y0 + (len(drivers) - 1) * pitch + dh + 30
    n['ps'] = box(0, y_ps, ps_w, 36)
    # PL: the datapath in two columns, seven rows
    trunk = ps_w + 40
    x0 = trunk + 50
    bh, rp = 40, 80                           # 40: the grid of the router keeps one free row between rows
    wD = max(wid(k)[0] for k in WIDE)
    wU = wid(UL['element'])[0] if UL else 0
    gc = 56
    xU = x0 + wD + gc
    for r, k in enumerate(DL):
        if k in kids:
            n[k] = box(x0, r * rp, wD + gc + wU, bh) if k in SPAN else box(x0, r * rp, wD, bh)
    if UL and UL['element'] in kids:
        n[UL['element']] = box(xU, UL.get('row', 0) * rp, wU, bh)
    xs1 = xU + wU + 70
    w1 = max([wid(k)[0] for k, _ in SIDE1 if k in kids] or [100])
    xs2 = xs1 + w1 + 56
    tiles = [k for k in kids if M.group(k) == 'RFSoC' and k.startswith(('adc_', 'dac_'))]
    w2 = max([wid(k)[0] for k, _ in SIDE2 if k in kids] + [G.tw(t, G.T_TITLE, True) + 20 for t in tiles] or [100])
    for col, xx, ww in ((SIDE1, xs1, w1), (SIDE2, xs2, w2)):
        for k, r in col:
            if k in kids:
                n[k] = box(xx, r * rp, ww, 40 if k.startswith('gty_') else bh)
    # the RF tiles in the outer column under clk_intf: DAC first (the DL leaves first), then ADC
    yt = 4 * rp
    for k in [t for t in tiles if t.startswith('dac_')] + [t for t in tiles if t.startswith('adc_')]:
        n[k] = box(xs2, yt, w2, 30)   # WI-062: room for the tile name (check: text outside its block)
        yt += 34
        if k == LAY.get('rf_tile_gap_after'):
            yt += 8
    rest = [k for k in kids if k not in n and k != 'pl']
    y_dp = max(r[1] + r[3] for r in n.values() if r[0] >= x0)
    for i, k in enumerate(rest):
        n[k] = box(xs1, y_dp + 40 + i * 60, w1, bh)
    y_dp = max(r[1] + r[3] for r in n.values() if r[0] >= x0)
    y_pl = max(y_dp + 44, y_ps)
    n['pl'] = box(x0, y_pl, xs2 + w2 - x0, 36)
    groups = {}
    for gid, ids in (('ps', [k for k in n if M.group(k) == 'PS']), ('pl', [k for k in n if M.group(k) == 'PL'])):
        rs = [n[k] for k in ids]
        gx0, gy0 = min(r[0] for r in rs) - 14, min(r[1] for r in rs) - 42
        gx1, gy1 = max(r[0] + r[2] for r in rs) + 14, max(r[1] + r[3] for r in rs) + 12
        groups[gid] = [gx0, gy0, gx1 - gx0, gy1 - gy0]
    return n, groups, {'trunk': trunk, 'call': call, 'drivers': drivers, 'dh': dh, 'pitch': pitch}


def place_focus(M, x, ifs, drawn):
    """Level 3: one element as a black box; the element at the other end of each interface on the side the
    interface comes from (left: x is the second end; right: x is the first end, the order of the file)."""
    left, right = [], []
    me = drawn(x)
    for i in ifs:
        a, b = [drawn(e) for e in i['ends']]
        other = b if a == me else a
        (right if a == me else left).append(other)
    left = list(OrderedDict.fromkeys(left))
    right = [r for r in OrderedDict.fromkeys(right) if r not in left]
    if not left and len(right) > 3:
        left, right = right[:len(right) // 2], right[len(right) // 2:]
    if not right and len(left) > 3:
        left, right = left[:(len(left) + 1) // 2], left[(len(left) + 1) // 2:]
    nmax = max(len(left), len(right), 1)
    gh, bh = 22, 50
    col = nmax * bh + (nmax - 1) * gh
    xh = max(200, col)
    # the gap between the boxes holds the longest interface label, with the line showing on each side of it
    gap = max(150, round((max([len(i['id']) for i in ifs] or [0]) * G.T_FULL * 0.56 + 22 + 60) / 10) * 10)
    nodes = {me: box(190 + gap, 0, 260, xh)}
    for lst, xx in ((left, 0), (right, 190 + gap + 260 + gap)):
        tot = len(lst) * bh + (len(lst) - 1) * gh
        for i, k in enumerate(lst):
            nodes[k] = box(xx, (xh - tot) / 2 + i * (bh + gh), 190, bh)
    return nodes


# ----------------------------------------------------------------------------- views

def node_text(M, k, w, level):
    """Lines and sub-line of a block: a system architecture element by its identifier (levels 2 and 3); a product-tree element
    by its short name, with its identifier below when the block has room."""
    if level >= 2 and k in M.E and k not in M.pt:
        if k in BASES:
            return [BASES[k]], ''
        return id_lines(k, w - 16), ''
    it = M.pt.get(k) or {'id': k, 'name': M.name(k)}
    lines = G.wrap(short_of(it), w - 22, G.T_TITLE, 3) or [short_of(it)]
    return lines, k


def finish_view(M, v, vid, title, level, st):
    for n in v['nodes']:
        k = n['id']
        n['lines'], n['sub'] = node_text(M, k, n['w'], level)
        if n['sub'] and n['h'] < 18 + 19 * len(n['lines']) + 18:
            n['sub'] = ''
        it = M.pt.get(k)
        n['ext'] = bool(it and it['kind'] == 'external')
        n['soi'] = k == M.soi
        n['dev'] = (M.E[k].get('origin') == 'developed') if k in M.E else bool(it and it.get('origin') == 'developed')
        n['mono'] = level >= 2 and k in M.E and k not in M.pt and k not in BASES
        n['st'] = st.get(k, {}).get('state', '')
        for key in ('zoom', 'parts', 'ghost'):
            n.pop(key, None)
    for p in v['ports']:
        p['text'] = ALIAS.get(p['far']) or (short_of(M.pt[p['far']]) if p['far'] in M.pt else p['far'])
    v['id'], v['title'], v['level'] = vid, title, level
    v['bounds'] = tight(v)
    for k in ('crumbs', 'dense', 'noLinks'):
        v.pop(k, None)
    return v


def tight(v):
    xs, ys = [], []
    for n in v['nodes']:
        xs += [n['x'], n['x'] + n['w']]; ys += [n['y'], n['y'] + n['h']]
    if v.get('frame'):
        f = v['frame']; xs += [f[0], f[0] + f[2]]; ys += [f[1], f[1] + f[3]]
    for p in v['ports']:
        bx = G.port_label_box(p, v['frame']); xs += [bx[0], bx[0] + bx[2]]; ys += [bx[1], bx[1] + bx[3]]
    for e in v['edges']:
        for x, y in e['pts']:
            xs.append(x); ys.append(y)
    m = 20
    return [min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m]


def straighten(v, avoid=()):
    """A port alone on the top or bottom side whose block lies straight below or above it: the line drawn straight."""
    if not v.get('frame'):
        return
    fx, fy, fw, fh = v['frame']
    rect = {n['id']: (n['x'], n['y'], n['w'], n['h']) for n in v['nodes']}
    lab = lambda p, x: (x - G.tw(p['text'], G.T_PORT) / 2 - 12, x + G.tw(p['text'], G.T_PORT) / 2 + 12)
    for p in v['ports']:
        if p['side'] not in ('top', 'bottom') or len(p['ids']) != 1:
            continue
        e = next(x for x in v['edges'] if x['id'] == p['ids'][0])
        r = rect.get(e['a'])
        if not r:
            continue
        cx = round((r[0] + r[2] / 2) / G.G) * G.G
        if any(a - 16 <= cx <= b + 16 for a, b in avoid):
            continue
        y_in = r[1] if p['side'] == 'top' else r[1] + r[3]
        y_fr = fy if p['side'] == 'top' else fy + fh
        lo, hi = sorted((y_in, y_fr))
        if any(k != e['a'] and q[0] - 6 <= cx <= q[0] + q[2] + 6 and q[1] < hi and q[1] + q[3] > lo for k, q in rect.items()):
            continue
        a0, a1 = lab(p, cx)                    # its label must not meet the label of another port on that side
        if any(q is not p and q['side'] == p['side'] and lab(q, q['x'])[0] < a1 and lab(q, q['x'])[1] > a0
               for q in v['ports']):
            continue
        if any(abs(q['x'] - cx) < 12 for q in v['ports'] if q is not p and q['side'] == p['side']):
            continue
        out = -14 if p['side'] == 'top' else 14
        e['pts'] = [[cx, y_in], [cx, y_fr + out]]
        for c in v['connectors']:
            if c['id'] == e['id']:
                c['x'], c['y'] = cx, y_fr
        p['x'] = p['lx'] = cx
        p['span'] = [[cx, y_fr], [cx, y_fr]]
        if p['side'] == 'bottom':
            p['ly'], p['row'] = fy + fh + 36, 0
        else:
            p['ly'], p['row'] = fy - 24, 0


def hits(rects, seg, skip=()):
    """Whether a horizontal or vertical segment crosses a block other than those in skip."""
    (x1, y1), (x2, y2) = seg
    lo_x, hi_x, lo_y, hi_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    for k, r in rects.items():
        if k in skip:
            continue
        if r[0] - 4 < hi_x and r[0] + r[2] + 4 > lo_x and r[1] - 4 < hi_y and r[1] + r[3] + 4 > lo_y:
            return True
    return False


def manual_edges(M, rects, trunk, call, calls, bus, heads=()):
    """Lines drawn by rule, not by the router: each call of the application element on a driver straight across (they sit side by
    side); each PS-to-PL control interface as one bus: from the driver to the trunk, along the trunk, then straight
    into the block's left side, or along the gap above its row and down into its top. Each interface keeps its own
    line; they overlap on the trunk."""
    snap = lambda v: round(v / G.G) * G.G
    out = []
    for i in calls:
        a, b = i['ends']
        app, drv = (a, b) if a == APP else (b, a)
        ra, rd = rects[app], rects[drv]
        y = rd[1] + rd[3] / 2
        out.append({'id': i['id'], 'cat': 'tcall', 'pts': [[call, ra[1] + ra[3]], [call, y], [rd[0], y]],
                    'kind': 'internal', 'a': a, 'b': b, 'far': None, 'rule': 'call'})
    per = defaultdict(list)
    for i in bus:
        a, b = i['ends']
        d, t = (a, M.drawn(b)) if M.group(a) == 'PS' else (b, M.drawn(a))
        per[t].append((i, d))
    for t, lst in per.items():
        rt = rects[t]
        for k, (i, d) in enumerate(lst):
            rd = rects[d]
            yd = rd[1] + rd[3] / 2
            off = (k - (len(lst) - 1) / 2) * 12
            yt = snap(rt[1] + rt[3] / 2 + off) if len(lst) == 1 else rt[1] + rt[3] / 2 + off
            if not hits(rects, ((trunk, yt), (rt[0], yt)), skip=(t,)):
                pts = [[rd[0] + rd[2], yd], [trunk, yd], [trunk, yt], [rt[0], yt]]
            else:
                lane = rt[1] - 18 + (k * 8)
                tx = snap(rt[0] + rt[2] / 2 + off * 1.5)
                for h in heads:                 # a heading is never crossed: the lane runs above it
                    if h[2] - 4 <= lane <= h[3] + 4 and h[0] - 8 < max(trunk, tx) and h[1] + 8 > min(trunk, tx):
                        lane = h[2] - 12 + k * 8
                pts = [[rd[0] + rd[2], yd], [trunk, yd], [trunk, lane], [tx, lane], [tx, rt[1]]]
            ends = i['ends']
            out.append({'id': i['id'], 'cat': 'tctl', 'pts': pts, 'kind': 'internal', 'a': ends[0], 'b': ends[1],
                        'far': None, 'rule': 'bus'})
    for e in out:                               # ends as drawn
        e['a'], e['b'] = M.drawn(e['a']), M.drawn(e['b'])
    return out


def levels01(M):
    """Levels 0 and 1, laid out and routed: the product tree; interfaces of the system of interest drawn to their first
    delegate. Shared by the system explorer and the overview of the requirements page (the card view as background)."""
    items = copy.deepcopy(M.tree['items'])
    for it in items:
        if it['kind'] == 'interface' and it.get('delegated_to') and M.soi in it['ends']:
            it['ends'] = [it['delegated_to'][0] if e == M.soi else e for e in it['ends']]
    m = G.Model({'items': items}, {})
    lay = {'views': {CTX: place_context(m), **({} if AUTO_CARD else {M.soi: place_card(m)})},
           'aliases': {k: short_of(v) for k, v in M.pt.items() if v['kind'] in ('element', 'external')}}
    b = Builder(m, lay, bundle=True, sides=SIDES)
    v0, v1 = b.build(CTX), b.build(M.soi)
    return m, lay, b, v0, v1


def card_view(P):
    """The card view (system architecture) as the system explorer draws it, without life-cycle states: (Level1, view)."""
    M = Level1(P)
    v1 = levels01(M)[4]
    return M, finish_view(M, v1, M.soi, alias(M.pt[M.soi]['name']), 1, {})


def build_views(M, st):
    views, members = OrderedDict(), {}
    warnings = []
    # ---- levels 0 and 1
    m, lay, b, v0, v1 = levels01(M)
    members.update(b.members)
    cats = dict(m.cat)
    warnings += b.warnings
    views[CTX] = finish_view(M, v0, CTX, 'System context', 0, st)
    views[M.soi] = finish_view(M, v1, M.soi, alias(M.pt[M.soi]['name']), 1, st)

    # ---- level 2: the RFSoC, PS and PL inside it
    kids = M.rfsoc_blocks()
    rects, groups, lanes = place_rfsoc(M, kids)
    sp = spec_from(rects, pad=(200, 170), frame_pad=(44, 0))
    dx, dy = sp['shift']
    drv = lanes['drivers']                     # one gap between all driver rows: the grid would snap 25 to 20/30 alternately
    for i, d in enumerate(drv):
        x_, y_, w_, h_ = sp['nodes'][d]
        sp['nodes'][d] = [x_, sp['nodes'][drv[0]][1] + i * lanes['pitch'], w_, lanes['dh']]
    sp['frame'][1] -= 80                       # room on top for the name of the RFSoC and the group labels
    sp['frame'][3] += 80 + 40
    sp['frame'][2] += 60                       # the channel on the right, where the RF lines leave for the AFEs
    snap = lambda v: round(v / G.G) * G.G
    groups = {g: [r[0] + dx, r[1] + dy, r[2], r[3]] for g, r in groups.items()}
    trunk = snap(lanes['trunk'] + dx)
    call = snap(lanes['call'] + dx)
    items2 = [copy.deepcopy(x) for x in M.tree['items'] if x['kind'] in ('external', 'element')]
    for k in kids:
        items2.append({'id': k, 'kind': 'element', 'name': k, 'parent': M.rfsoc, 'origin': M.E[k].get('origin')})
    bus, calls = [], []
    for i in M.ifs.values():
        ends = [M.drawn(e) for e in i['ends']]
        if ends[0] == ends[1] or M.soi in ends:
            continue
        if M.is_bus(i):
            bus.append(i)
            continue
        if APP in ends and M.tcat(ends) == 'tcall':
            calls.append(i)
            continue
        items2.append({'id': i['id'], 'kind': 'interface', 'name': i['id'], 'ends': ends})
    m2 = G.Model({'items': items2}, {'aliases': lay['aliases']})     # the port labels are placed by their short names, as drawn
    for i in M.ifs.values():
        m2.cat[i['id']] = M.tcat([M.drawn(e) for e in i['ends']])
        cats[i['id']] = m2.cat[i['id']]
    nps = sum(1 for k in kids if M.group(k) == 'PS' and k != 'ps')
    npl = sum(1 for k in kids if M.group(k) == 'PL' and k != 'pl')
    heads = []                                  # what no line crosses: the PS and PL headings and the frame tab
    for gid, lab_, name_ in (('ps', 'PS', f'{PROJ} software · {nps}'), ('pl', 'PL', f'{PROJ} firmware · {npl}')):
        gx, gy = groups[gid][0], groups[gid][1]
        heads.append((gx + 8, gx + 12 + len(lab_) * 18 + 10 + len(name_) * 9.8, gy, gy + 42))
    flab = alias(M.name(M.rfsoc))
    fx_, fy_ = sp['frame'][0], sp['frame'][1]
    heads.append((fx_ + 14, fx_ + 14 + len(flab) * 11.2 + 26, fy_ + 10, fy_ + 38))
    zones = {'frame': list(sp['frame']), 'heads': heads}
    man = manual_edges(M, sp['nodes'], trunk, call, calls, bus, heads)
    lane_list = []
    for e in man:
        for (x1, y1), (x2, y2) in zip(e['pts'], e['pts'][1:]):
            if x1 == x2 or y1 == y2:
                lane_list.append((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
    lay2 = {'views': {CTX: lay['views'][CTX], M.soi: lay['views'].get(M.soi) or b.geometry(M.soi), M.rfsoc: sp}}
    b2 = Builder(m2, lay2, sides=L2SIDES)
    v2 = build_with_lanes(b2, M.rfsoc, lane_list, down=[list(sp['nodes']['ps'])], zones=zones)
    warnings += b2.warnings
    v2['edges'] += man
    straighten(v2, [(h[0], h[1]) for h in heads])
    v2 = finish_view(M, v2, M.rfsoc, 'RFSoC', 2, st)
    v2['tabSfx'] = ''                          # the frame tab reads the name only: it must fit between the top ports
    v2['groups'] = [{'id': 'ps', 'label': 'PS', 'name': f'{PROJ} software · {nps}', 'rect': groups['ps']},
                    {'id': 'pl', 'label': 'PL', 'name': f'{PROJ} firmware · {npl}', 'rect': groups['pl']}]
    v2['frameLabel'] = alias(M.name(M.rfsoc))
    views[M.rfsoc] = v2

    # ---- level 3: each element of the RFSoC and each device of the card as a black box
    l3 = list(kids) + [k for k in M.card_parts() if k in M.E and k != M.rfsoc]
    for x in l3:
        me = M.drawn(x)
        inside = {y for y in M.E if M.drawn(y) == me}
        ifs = [i for i in M.ifs.values() if inside & set(i['ends']) and M.drawn(i['ends'][0]) != M.drawn(i['ends'][1])
               and M.soi not in i['ends']]
        nodes = place_focus(M, x, ifs, M.drawn)
        its = []
        for k in nodes:
            if k in M.pt:
                it = copy.deepcopy(M.pt[k]); it.pop('parent', None); it.pop('soi', None); its.append(it)
            else:
                its.append({'id': k, 'kind': 'element', 'name': k, 'origin': M.E.get(k, {}).get('origin')})
        for i in ifs:
            its.append({'id': i['id'], 'kind': 'interface', 'name': i['id'], 'ends': [M.drawn(e) for e in i['ends']]})
        m3 = G.Model({'items': its}, {})
        for i in ifs:
            m3.cat[i['id']] = cats[i['id']]
        sp3 = spec_from(nodes, pad=(70, 70))
        sp3['frame'] = None
        b3 = Builder(m3, {'views': {CTX: sp3}})
        v3 = b3.build(CTX)
        warnings += b3.warnings
        v3 = finish_view(M, v3, f'L3:{x}', x, 3, st)
        v3['focus'], v3['element'] = me, x
        fb = next(n for n in v3['nodes'] if n['id'] == me)
        if x in BASES:
            fb['lines'] = [BASES[x]]
        elif x in M.E and x not in M.pt:
            fb['lines'] = id_lines(x, fb['w'] - 20, 22)
        stubs = []
        for kind, d in (('clock', M.clocks), ('reset', M.resets), ('sync', M.syncs)):
            for c in d.values():
                cons = [str(y).split('.')[0] for y in c.get('consumers') or []]
                if c['source'] in inside or inside & set(cons):
                    stubs.append({'id': c['id'], 'k': kind, 'src': c['source'], 'out': c['source'] in inside})
        v3['stubs'] = stubs
        v3['stubBox'] = [fb['x'], fb['y'], fb['w'], fb['h']]
        if stubs:
            v3['bounds'][3] += 40 + 26 * ((len(stubs) + 2) // 3)
            cx = fb['x'] + fb['w'] / 2
            x0 = min(v3['bounds'][0], cx - 3 * 260 / 2 - 20)
            x1 = max(v3['bounds'][0] + v3['bounds'][2], cx + 3 * 260 / 2 + 20)
            v3['bounds'][0], v3['bounds'][2] = x0, x1 - x0
        views[v3['id']] = v3

    # ---- zoom links: which block opens which view, and the rectangle it becomes there
    def node(v, k):
        return next((n for n in v['nodes'] if n['id'] == k), None)
    nf = node(views[CTX], M.soi)
    nf['to'], nf['anchor'] = M.soi, views[M.soi]['frame']
    nf['thumb'] = {'view': M.soi, 'rect': views[M.soi]['frame']}
    for n in views[M.soi]['nodes']:
        if n['id'] == M.rfsoc:
            n['to'], n['anchor'] = M.rfsoc, views[M.rfsoc]['frame']
            n['thumb'] = {'view': M.rfsoc, 'rect': views[M.rfsoc]['frame']}
        elif f"L3:{n['id']}" in views:
            f = node(views[f"L3:{n['id']}"], n['id'])
            n['to'], n['anchor'] = f"L3:{n['id']}", [f['x'], f['y'], f['w'], f['h']]
    for n in views[M.rfsoc]['nodes']:
        if f"L3:{n['id']}" in views:
            f = node(views[f"L3:{n['id']}"], n['id'])
            n['to'], n['anchor'] = f"L3:{n['id']}", [f['x'], f['y'], f['w'], f['h']]
    for vid, v in views.items():
        if vid.startswith('L3:'):
            for n in v['nodes']:
                if n['id'] != v['focus'] and f"L3:{n['id']}" in views:
                    n['to'] = f"L3:{n['id']}"
    views[CTX]['parent'] = None
    views[M.soi]['parent'] = CTX
    views[M.soi]['back'] = {'here': views[M.soi]['frame'], 'there': [nf['x'], nf['y'], nf['w'], nf['h']]}
    rn = node(views[M.soi], M.rfsoc)
    views[M.rfsoc]['parent'] = M.soi
    views[M.rfsoc]['back'] = {'here': views[M.rfsoc]['frame'], 'there': [rn['x'], rn['y'], rn['w'], rn['h']]}
    for vid, v in views.items():
        if vid.startswith('L3:'):
            x = v['element']
            pv = M.rfsoc if M.group(x) else M.soi
            v['parent'] = pv
            f = node(v, v['focus'])
            p = node(views[pv], x)
            v['back'] = {'here': [f['x'], f['y'], f['w'], f['h']], 'there': [p['x'], p['y'], p['w'], p['h']]}
    return views, members, cats, warnings, bus


# ----------------------------------------------------------------------------- items for the panel

def states_of(M):
    """The life-cycle state of each element file of system architecture (states.py rules: released if a tag sya-level1-v* holds
    it as it is, else approved by its header, else candidate)."""
    out = {}
    for x in M.E:
        c = wp(M.P, [f'{M.l1_dir}/{x}.yaml'], 'sya-level1-v*', 'element')
        out[x] = {'state': c['state'], 'basis': c['basis'], 'tag': c.get('tag', '')}
    return out


def uses(d, x):
    return [c for c, v in d.items() if v['source'] == x or x in [str(y).split('.')[0] for y in v.get('consumers') or []]]


def items(M, members, cats, st, today, rel):
    P = M.P
    I = OrderedDict()
    ifs_of = defaultdict(list)
    for it in M.tree['items']:
        if it['kind'] == 'interface':
            for e in it['ends']:
                ifs_of[e].append(it['id'])
    l1_ifs_of = defaultdict(list)
    for i in M.ifs.values():
        for e in i['ends']:
            l1_ifs_of[e].append(i['id'])
            if M.drawn(e) != e:
                l1_ifs_of[M.drawn(e)].append(i['id'])
    flows_of = defaultdict(list)
    for fid, f in M.flows.items():
        for x in f['flow'].get('lifelines') or []:
            flows_of[x].append(fid)

    def l1part(x):
        e = M.E[x]
        return {'tk': e['kind'], 'function': e.get('function', ''), 'st': st[x]['state'], 'stb': st[x]['basis'], 'sttag': st[x]['tag'],
                'reqs': M.alloc.get(x, []), 'flows': flows_of.get(x, []),
                'methods': [mm for mm, v in M.methods.items() if v['owner'] == x],
                'values': [{'profile': v.get('profile'), 'unit': v.get('unit', ''),
                            'value': plain(json.dumps(v.get('value')) if isinstance(v.get('value'), (dict, list)) else str(v.get('value')))}
                           for v in e.get('values') or []],
                'clocks': uses(M.clocks, x), 'resets': uses(M.resets, x), 'syncs': uses(M.syncs, x),
                'basis': [str(b) for b in e.get('basis') or []], 'file': f'{M.l1_dir}/{x}.yaml',
                'thr': x in today, 'v1': x in rel}
    for it in M.tree['items']:
        k = it['kind']
        x = it['id']
        o = {'k': 'pt-' + ('if' if k == 'interface' else 'ext' if k == 'external' else 'el'), 'id': x,
             'name': it['name'], 'short': short_of(it)}
        for f in ('origin', 'owner', 'note', 'soi', 'parent'):
            if it.get(f):
                o[f] = it[f]
        o['sources'] = [{kk: s.get(kk) for kk in ('doc', 'section', 'page', 'issue', 'quote') if s.get(kk) is not None}
                        for s in it.get('sources') or []]
        if k == 'interface':
            o['ends'] = it['ends']
            o['flow'] = it.get('flow_items') or []
            o['deleg'] = it.get('delegated_to') or []
            o['cat'] = (o['flow'] or [{}])[0].get('kind') or 'material'
        else:
            o['ifs'] = ifs_of.get(x, [])
            o['thr'], o['v1'] = x in today, x in rel
            o['children'] = [c['id'] for c in M.tree['items'] if c.get('parent') == x]
            if x in M.E:                         # a card part with a system architecture element file
                o.update(l1part(x))
                o['l1'] = True
                o['l1ifs'] = l1_ifs_of.get(x, [])
                if x == M.rfsoc:
                    o['children'] = M.rfsoc_blocks()
        I[x] = o
    for x, e in M.E.items():
        if x in I:
            continue
        I[x] = {'k': 'el', 'id': x, 'name': e['name'], 'parent': e.get('parent'), 'origin': e.get('origin'),
                'alloc': e.get('allocated_to'), 'ifs': l1_ifs_of.get(x, []), 'group': M.group(x), 'drawn': M.drawn(x),
                'inside': [y for y in M.E if M.drawn(y) == x and y != x], 'module': x in P.specs,
                'children': [y for y in M.E if M.E[y].get('parent') == x], **l1part(x)}
        if x.endswith('_drv') and x[:-4] in P.specs:
            I[x]['drives'] = x[:-4]
    for i in M.ifs.values():
        I[i['id']] = {'k': 'if', 'id': i['id'], 'ends': i['ends'], 'items': [str(t) for t in i.get('items') or []],
                      'cat': cats.get(i['id'], 'tside'), 'reqs': M.alloc.get(i['id'], []),
                      'basis': [str(b) for b in i.get('basis') or []], 'methods': i.get('methods') or [],
                      'owner': i['owner'], 'bus': M.is_bus(i), 'file': f"{M.l1_dir}/{i['owner']}.yaml"}
    for kind, d in (('clock', M.clocks), ('reset', M.resets), ('sync', M.syncs)):
        for c in d.values():
            fr = c.get('frequency')
            I[c['id']] = {'k': kind, 'id': c['id'], 'source': c['source'], 'note': c.get('note', ''),
                          'consumers': [str(y) for y in c.get('consumers') or []], 'owner': c['owner'],
                          'freq': plain(json.dumps(fr)) if isinstance(fr, (dict, list)) else ('' if fr is None else str(fr)),
                          'unit': c.get('unit', ''), 'file': f"{M.l1_dir}/{c['owner']}.yaml"}
    for mm in M.methods.values():
        I[mm['id']] = {'k': 'method', 'id': mm['id'], 'element': mm.get('element') or mm['owner'], 'purpose': mm.get('purpose', ''),
                       'params': [{'name': p.get('name'), 'range': str(p.get('range', ''))} for p in mm.get('parameters') or []],
                       'pre': str(mm.get('precondition', '')), 'done': str(mm.get('completion', '')),
                       'via': M.mif.get(mm['id']), 'file': f"{M.l1_dir}/{mm['owner']}.yaml"}
    for d in M.decisions.values():
        I[d['id']] = {'k': 'sd', 'id': d['id'], 'q': d.get('question', ''), 'choice': str(d.get('choice', '')),
                      'status': d.get('status', ''), 'file': M.l1_file}
    for bid, mem in members.items():
        I[bid] = {'k': 'bundle', 'id': bid, 'members': mem, 'cat': cats.get(bid, 'bundle')}
    # the released thread: identifiers that level 1 no longer holds (links from other pages resolve here)
    for x, e in M.rel_el.items():
        if x not in I:
            I[x] = {'k': 'v1', 'id': x, 'what': 'element', 'name': e.get('name', ''), 'now': M.rel_to_l1.get(x)}
    for x, i in M.rel_if.items():
        if x not in I:
            I[x] = {'k': 'v1', 'id': x, 'what': 'interface', 'name': ' — '.join(i.get('ends') or []),
                    'items': [str(t) for t in i.get('items') or []][:2]}
    for x, c in M.rel_clk.items():
        if x not in I:
            I[x] = {'k': 'v1', 'id': x, 'what': 'clock or reset', 'name': 'source ' + str(c.get('source', ''))}
    for x, mm in M.rel_meth.items():
        if x not in I:
            I[x] = {'k': 'v1', 'id': x, 'what': 'driver method', 'name': mm.get('purpose', '')}
    for x, s in M.rel_os.items():
        I[x] = {'k': 'v1', 'id': x, 'what': 'operational scenario', 'name': s.get('name', ''), 'now': M.thread_map.get(x),
                'steps': len(s.get('steps') or [])}
    return I


def collect_ids(I, scen):
    reqs, iss = set(), set()

    def add(x):
        x = str(x)
        if re.match(r'^ISS-\d+$', x):
            iss.add(x)
        elif re.match(r'^[0-9A-Z]{6}$', x):
            reqs.add(x)
    for it in I.values():
        for r in (it.get('reqs') or []) + (it.get('basis') or []):
            add(r)
        for t in ('note', 'function', 'q', 'choice'):
            for x in re.findall(r'\bISS-\d+\b', str(it.get(t) or '')):
                iss.add(x)
        for c in it.get('items') or []:
            for x in re.findall(r'\bISS-\d+\b', c):
                iss.add(x)
    for s in scen:
        for r in s['satisfies']:
            add(r)

        def walk(sts):
            for st in sts:
                for t in st['traces']:
                    add(t)
                if st.get('issue'):
                    iss.add(st['issue'])
                for a in st.get('alt') or []:
                    walk(a['steps'])
        walk(s['steps'])
    return reqs, iss


# ----------------------------------------------------------------------------- page

def page(P, M, views, I, scen, reqs, iss, counts, checks):
    built = built_time()
    words = {'stated': 'stated requirement', 'sub': 'subrequirement', 'reworded': 'reworded subrequirement', 'parameter': 'parameter'}
    R = {}
    for r in sorted(reqs):
        q = P.req.get(r)
        if q:
            R[r] = {'kind': words.get(q['kind'], q['kind']), 'text': clip(q['text'], 220),
                    'sid': q['sid'] if q['kind'] == 'stated' else (P.req[q['row']]['sid'] if q['row'] in P.req else ''),
                    'status': q['status']}
    ISS = {i: {'status': P.issues[i]['status'], 'q': clip(P.issues[i]['question'], 360), 'file': P.issues[i]['file']}
           for i in sorted(iss) if i in P.issues}
    l1c = wp(P, [M.l1_file], 'sya-level1-v*', 'system architecture')
    l1tag = (git(P.sfu, 'tag', '-l', 'sya-level1-v*', '--sort=-v:refname').split() or [''])[0]
    l1since = commits_since(P, l1tag) if l1tag else 0
    meta = {'rev': P.rev, 'date': P.rev_date, 'built': built, 'thread': THREAD, 'soi': M.soi, 'l2': M.rfsoc,
            'files': {'tree': M.tree_file, 'l1': M.l1_file, 'el': M.l1_dir, 'thread': M.thread_file,
                      'rel': M.rel_file, 'relScen': M.rel_scen_file, 'opscon': P.opscon_file},
            'docs': M.tree.get('documents', {}), 'modules': sorted(P.specs),
            'l1state': l1c['state'], 'l1basis': l1c['basis'], 'l1Tag': l1tag, 'l1Since': l1since, 'threadState': M.thread_state,
            'relTag': M.rel_tag, 'relSince': M.rel_since, 'relLatest': (P.latest_release(THREAD) or {}).get('tag'), 'basePath': BASE_PATH,
            'threadSel': M.thread_sel, 'opsName': {x: M.ops[x]['name'] for x in M.thread_sel if x in M.ops},
            'relMissing': [x for x in M.rel_el if x not in M.rel_to_l1],
            'relIfMissing': [x for x in M.rel_if if x not in M.ifs], 'checks': checks}
    data = {'meta': meta, 'items': I, 'views': views, 'scen': scen, 'req': R, 'iss': ISS}
    js = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    c = counts
    o = [page_head(f'{PROJ} projections · system explorer'),
         f'<body class="syspage overview" data-rev="{esc(P.rev)}" data-built="{esc(built)}">',
         topbar('system', sorted(P.specs))]
    o.append('<div class="sheet sx">')
    o.append(stale_banner())
    cbasis = (f'{M.tree_file}: external elements and card parts; {M.l1_dir}/*.yaml: PS components (kind ps-component), '
              f'PL blocks (pl-module, ip and the PL under sfu_firmware), interfaces; {M.l1_file}: flows and subfunctions')
    rels = P.latest_releases()
    rel_tip = (f'system architecture release: tag {l1tag}' + (f'; {l1since} commits changed {BASE_PATH}/ since: older baseline'
               if l1since else '; the model has not changed since')) if l1tag else 'no system architecture release tag'
    o.append(f'''<header class="sxhead">
  <div class="sxtitle">
    <div class="eyebrow">{esc(PROJ)} · {esc(alias(M.pt[M.soi]['name']))} · system architecture</div>
    <h1 id="sxh1">Operational concept</h1>
    <p class="sxdesc" id="sxdesc"></p>
  </div>
  <div class="sxstate">
    {release_line(P, rels)}
  </div>
  <p class="sxcount" data-basis="{esc(cbasis)}"><span><span class="num">{c['ext']}</span> external</span><span><span class="num">{c['parts']}</span> card parts</span><span><span class="num">{c['ps']}</span> PS components · <span class="num">{c['psdev']}</span> developed</span><span><span class="num">{c['pl']}</span> PL blocks · <span class="num">{c['plmod']}</span> modules</span><span><span class="num">{c['ifs']}</span> interfaces</span><span><span class="num">{c['flows']}</span> flows</span></p>
</header>''')
    o.append('''<main class="sxmain">
  <section class="stage frame" aria-label="Block diagram">
    <div class="sxbar">
      <ol class="crumbs" id="crumbs" aria-label="Where you are"></ol>
      <span class="lvl mono" id="lvl"></span>
      <span class="sxbar-fill"></span>
      <span class="lens2" id="lens" role="group" aria-label="Thread shown"></span>
      <button type="button" class="zb" id="zout" title="One level out (scroll down, Esc)" aria-label="Zoom out">−</button>
      <button type="button" class="zb" id="zin" title="One level in (scroll up)" aria-label="Zoom in">+</button>
    </div>
    <div class="canvas" id="canvas"><svg id="svg" role="img" aria-label="Block diagram"></svg></div>
    <div class="sxlegend" id="legend" aria-label="Legend"></div>
  </section>
  <aside class="rail frame" id="rail" aria-live="polite">
    <div class="rtabs" role="tablist"><button type="button" role="tab" id="t-scen" class="on">Flows</button><button type="button" role="tab" id="t-det" disabled>Details</button></div>
    <div class="rbody" id="r-scen"></div>
    <div class="rbody" id="r-det" hidden></div>
  </aside>
</main>''')
    o.append(f'<footer class="sxfoot muted">build.py · {esc(P.sfu.name)} @ <span class="mono">{esc(P.rev[:7])}</span> {esc(P.rev_date[:10])} · '
             f'{esc(M.tree_file)} · {esc(M.l1_file)} · {esc(M.l1_dir)}/ · {esc(M.thread_file)} · {release_foot(rels, M)}'
             f'{" · working tree changed" if P.dirty else ""} · built {esc(built)}</footer>')
    o.append('</div>')
    o.append('<div class="tip sxtip" id="tip" role="tooltip" hidden></div>')
    o.append(f'<script>window.SYS = {js};</script>')
    o.append('<script src="assets/latest-rev.js"></script><script src="assets/system.js"></script>')
    o.append('</body></html>')
    return '\n'.join(o)


def build_system(P, auto_card=False):
    """The page and a report (lines for the build log)."""
    global AUTO_CARD
    AUTO_CARD = auto_card
    M = Level1(P)
    st = states_of(M)
    scen, unrouted = scenarios(M)
    today, rel = thread_sets(M, scen)
    views, members, cats, warnings, bus = build_views(M, st)
    for v in views.values():                 # thread marks on every block
        for n in v['nodes']:
            k = n['id']
            inside = {y for y in M.E if M.drawn(y) == k} | {k}
            n['thr'] = bool(inside & today)
            n['v1'] = bool(inside & rel)
    I = items(M, members, cats, st, today, rel)
    for s in scen:
        I[s['id']] = {'k': 'os', 'id': s['id'], 'name': s['name']}
    for x in M.thread_sel:
        if x not in I:
            I[x] = {'k': 'nos', 'id': x, 'name': (M.ops.get(x) or {}).get('name', '')}
    reqs, iss = collect_ids(I, scen)
    for i in sorted(iss):
        if i in P.issues:
            I[i] = {'k': 'iss', 'id': i}
    kids = M.rfsoc_blocks()
    counts = {'ext': sum(1 for i in M.tree['items'] if i['kind'] == 'external'),
              'parts': len(M.card_parts()),
              'ps': sum(1 for k in M.E if M.E[k]['kind'] == 'ps-component'),
              'pl': sum(1 for k in kids if M.group(k) == 'PL' and k != 'pl'),
              'plmod': sum(1 for e in M.E.values() if e['kind'] == 'pl-module' and e.get('origin') == 'developed'),
              'psdev': sum(1 for e in M.E.values() if e['kind'] == 'ps-component' and e.get('origin') == 'developed'),
              'ifs': len(M.ifs), 'flows': len(scen)}
    thread_scen = [s for s in scen if s['thread']]
    short_s = min(thread_scen or scen, key=lambda s: len(s['steps']))
    C = pres('checks', default={})
    cm, proc = C.get('module'), C.get('procedure')
    checks = {'chain': [[M.soi, M.soi, '1-card'], [M.rfsoc, M.rfsoc, '2-rfsoc'], [cm, f'L3:{cm}', f'3-{cm}']],
              'shot': proc if proc in M.flows else scen[0]['id'], 'auto': short_s['id'],
              'neighbour': [cm, C.get('neighbour')], 'hover': C.get('hover'), 'edge': C.get('edge')}
    html_ = page(P, M, views, I, scen, reqs, iss, counts, checks)
    log = [f'views {len(views)}; items {len(I)}; requirements named {len(reqs)} (in graph {sum(1 for r in reqs if r in P.req)}); '
           f'issues {len(iss)} (rows found {sum(1 for i in iss if i in P.issues)})',
           f'level 2: {len(kids)} blocks, {len(bus)} PS-to-PL interfaces on the bus; flows {len(scen)} '
           f'({len(thread_scen)} of the thread; selected but no flow in system architecture: {", ".join(x for x in M.thread_sel if x not in M.flows) or "none"})',
           'released elements not in system architecture: ' + (' '.join(x for x in M.rel_el if x not in M.rel_to_l1) or 'none')]
    for v in list(views.values())[:3]:
        log.append(f"  view {v['id']}: {len(v['nodes'])} blocks, {len(v['edges'])} lines, {len(v['ports'])} ports, "
                   f"bounds {v['bounds'][2]:.0f}x{v['bounds'][3]:.0f}")
    if unrouted:
        log.append(f'steps without an interface path: {unrouted}')
    hows = defaultdict(int)

    def count(sts):
        for x in sts:
            hows[x['how']] += 1
            for a in x.get('alt') or []:
                count(a['steps'])
    for x in scen:
        count(x['steps'])
    log.append('step paths: ' + ', '.join(f'{k} {v}' for k, v in sorted(hows.items()))
               + ' (stated: the interface between the two lifelines lists the method; partial: the interface that lists it ends at the receiver, the rest not stated; unstated: "path not stated")')
    for name, r in P.latest_releases().items():
        log.append(f"latest release {name}: " + (f"{r['tag']} ({r['rev']}), state {r['state'] or 'not stated'}, README {r['readme'] or 'none'}" if r else 'no tag'))
    log += [f'WARN {w}' for w in warnings]
    import opscon                                # WI-050 A1.1: level 0, the operational concept, first view of the page
    html_, l0_log = opscon.add_level0(html_, P, SIDES)
    log += l0_log
    return html_, log


# ----------------------------------------------------------------------------- latest releases (WI-050 A1.2)

def release_line(P, rels):
    """The header release line: for system architecture and each thread its latest release tag and the state word of the tag
    message (read, never typed; "state not stated" when the message names none)."""
    out = []
    for name, r in rels.items():
        what = 'system architecture' if name == 'level1' else 'thread ' + name
        if not r:
            out.append(f'<span class="sxs" data-basis="no tag sya-{esc(name)}-v*"><span class="glyph st-none"></span>{esc(what)} <b>no release</b></span>')
            continue
        since = commits_since(P, r['tag'])
        basis = (f"tag {r['tag']} on {r['rev']}: {r['message']}"
                 + (f"; release README {r['readme']}: {r['title']}" if r['readme'] else '; no release README')
                 + (f'; {since} commits changed {BASE_PATH}/ since: older baseline' if since else f'; {BASE_PATH}/ has not changed since'))
        st = r['state'] or 'not stated'
        glyph = r['state'] if r['state'] in ('approved', 'released', 'candidate', 'rejected') else 'none'
        out.append(f'<span class="sxs sxrel" data-basis="{esc(basis)}"><span class="glyph st-{esc(glyph)}"></span>'
                   f'{esc(what)} <b>{esc(r["v"])}</b> {esc(st)}' + ('<span class="obk"></span>' if since else '') + '</span>')
    return '\n    '.join(out)


def release_foot(rels, M):
    parts = [f"{'system architecture' if n == 'level1' else n}: {r['tag'] if r else 'no release'}" for n, r in rels.items()]
    return esc('release ' + ', '.join(parts))
