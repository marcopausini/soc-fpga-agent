"""Traceability of the system requirements (ISO/IEC/IEEE 29148 bidirectional traceability), computed once from the work
products and shared by the life-cycle page (the funnel strip) and the requirements page (the funnel, the lenses on the
tree, the backward view and the verification cross-reference matrix). One counting rule for every page.

Forward: stated (rejected excluded) > subrequirements (leaves only: a subrequirement with its own subrequirements is a
group, not counted; split = subrequirements of a stated requirement, from prose = reworded subrequirements) > allocated
(level 1, arch/model/system.yaml allocations with a target) > specified (named in the basis of a statement of
arch/modules/*/spec.md) > implemented (code in rtl/ or sw/ of the project repository) > verified (results) > validated.
Element groups of an allocation: PL, PS, other blocks of the RFSoC, outside the RFSoC (by the parent chain of the level-1
element files); a requirement allocated to several groups counts in each (overlapping, not summed).
Derived requirements: the module requirements of spec.md marked `derived` in their Kind column.
Backward: every element, interface, register, driver method, test point and decision traces to a requirement, or only to
a recorded reason (a decision, a recovery candidate, an issue or a source passage), or to neither (orphan).
"""
import re
from collections import OrderedDict, defaultdict

from common import pres

CODE_DIRS = ('rtl', 'sw')          # where code would be in the project repository ("implemented")
GROUPS = [('pl', 'PL'), ('ps', 'PS'), ('rfsoc', 'RFSoC, other blocks'), ('outside', 'outside the RFSoC')]
GROUP_ROOTS = {**{str(k): 'pl' for k in pres('group_roots', 'pl', default=[])}, 'pl': 'pl',
               **{str(k): 'ps' for k in pres('group_roots', 'ps', default=[])}, 'ps': 'ps'}
RFSOC = str(pres('programmable_device', default=''))   # the device of the product tree that holds the PS and the PL
METHODS = ('inspection', 'analysis', 'demonstration', 'test')
REASON = re.compile(r'^(SD-\d+|RC-\d+|ISS-\d+|[A-Z]{2,4}-D\d+)$')


class Trace:
    def __init__(self, P):
        self.repo = P.sfu.name
        self.P = P
        self._forward()
        self._groups()
        self._module_requirements()
        self._issues()
        self._backward()

    # ------------------------------------------------------------------ forward
    def _forward(self):
        P = self.P
        req = P.req
        self.req = req
        self.stated = [k for k, r in req.items() if r['kind'] == 'stated' and r['status'] != 'rejected']
        self.rejected = [k for k, r in req.items() if r['kind'] == 'stated' and r['status'] == 'rejected']
        subs = [k for k, r in req.items() if r['kind'] in ('sub', 'reworded')]
        parents = {parent for a in P.graph.values() for kind, raw, row, parent, depth in a.walk() if kind == 'sub'}
        self.groups_ = [k for k in subs if k in parents and req[k]['kind'] == 'sub']
        g = set(self.groups_)
        self.leaves = [k for k in subs if k not in g]                       # file order
        self.split = [k for k in self.leaves if req[k]['kind'] == 'sub']
        self.prose = [k for k in self.leaves if req[k]['kind'] == 'reworded']
        L = set(self.leaves)
        self.l1_file = P.l1_file
        self.alloc_to = defaultdict(list)       # requirement (any kind) -> targets, level 1
        self.held = []                          # allocations without a target, held by an issue
        for a in (P.l1 or {}).get('allocations') or []:
            if a.get('to'):
                for t in a['to']:
                    if t not in self.alloc_to[a['requirement']]:
                        self.alloc_to[a['requirement']].append(t)
            else:
                self.held.append((a['requirement'], a.get('issue', '')))
        self.allocated = [k for k in self.leaves if self.alloc_to.get(k)]
        self.unallocated = [k for k in self.leaves if not self.alloc_to.get(k)]
        self.spec_keys = defaultdict(list)       # requirement -> statement keys of spec.md whose basis names it
        for key, (m, toks) in P.key_basis.items():
            for t in toks:
                if t in req and key not in self.spec_keys[t]:
                    self.spec_keys[t].append(key)
        self.specified = [k for k in self.leaves if self.spec_keys.get(k)]
        self.code = [d for d in CODE_DIRS if (P.sfu / d).is_dir()]
        self.implemented, self.verified, self.validated = [], [], []
        self.ntp = sum(len((t or {}).get('testpoints') or []) for t in P.tests.values())
        self.results = sorted(str(p.relative_to(P.sfu)) for p in (P.sfu / 'arch/modules').glob('*/results*'))

    # ------------------------------------------------------------------ element groups (level 1 element files)
    def _groups(self):
        P = self.P
        self.elements = P.l1_elements
        self.ifaces = OrderedDict()
        for e in self.elements.values():
            for i in e.get('interfaces') or []:
                self.ifaces.setdefault(i['id'], dict(i, owner=e['id']))
        self.group_of = {e: self._group(e) for e in self.elements}
        self.by_group = OrderedDict((g, []) for g, _ in GROUPS)
        for k in self.allocated:
            gs = []
            for t in self.alloc_to[k]:
                g = self.group_of.get(t)
                if g and g not in gs:
                    gs.append(g)
            for g in gs:
                self.by_group[g].append(k)
        self.iface_only = [k for k in self.allocated if not any(t in self.elements for t in self.alloc_to[k])]

    def _group(self, eid):
        seen, x = set(), eid
        while x and x not in seen:
            seen.add(x)
            if x in GROUP_ROOTS:
                return GROUP_ROOTS[x]
            if x == RFSOC:
                return 'rfsoc'
            x = (self.elements.get(x) or {}).get('parent')
        return 'outside'

    def groups_of(self, rid):
        out = []
        for t in self.alloc_to.get(rid, []):
            g = self.group_of.get(t)
            if g and g not in out:
                out.append(g)
        return out

    # ------------------------------------------------------------------ module requirements (spec.md, Requirements)
    def _module_requirements(self):
        P = self.P
        self.mreq = OrderedDict()
        shown = defaultdict(list)
        for m, plan in P.tests.items():
            for t in (plan or {}).get('testpoints') or []:
                for k in t.get('shows') or []:
                    shown[k].append(t['id'])
        for m, secs in P.specmd.items():
            for sec in secs:
                if sec['title'] != 'Requirements':
                    continue
                for r in sec['rows']:
                    key = r.get('Key')
                    if not key:
                        continue
                    toks = [t for t in re.split(r'[,\s]+', (r.get('Basis') or '').replace('`', '')) if t]
                    self.mreq[key] = {'module': m, 'text': r.get('Statement', ''), 'kind': (r.get('Kind') or '').strip(),
                                      'method': (r.get('Verification') or '').strip().lower(), 'basis': toks,
                                      'sys': [t for t in toks if t in P.req], 'tps': shown.get(key, []),
                                      'file': f'arch/modules/{m}/spec.md'}
        self.derived = [k for k, r in self.mreq.items() if r['kind'] == 'derived']
        self.mreq_alloc = [k for k, r in self.mreq.items() if r['kind'] == 'allocated']

    # ------------------------------------------------------------------ issues
    def _issues(self):
        new = self.P.cfg['issues']['new']
        self.open_issues = [i for i, r in self.P.issues.items() if r['file'] == new and r['status'].startswith('open')]
        self.pre_open = [i for i, r in self.P.issues.items() if r['file'] != new and r['status'].startswith('open')]

    # ------------------------------------------------------------------ backward
    def _kind_of(self, tok):
        if tok in self.P.req:
            return 'req'
        if tok in self.mreq:
            return 'req'
        if REASON.match(tok) or tok in self.P.passages:
            return 'reason'
        return ''

    def _verdict(self, toks, allocated=False):
        kinds = {self._kind_of(t) for t in toks}
        if allocated or 'req' in kinds:
            return 'req'
        return 'reason' if 'reason' in kinds else 'orphan'

    def _backward(self):
        P = self.P
        alloc_targets = {t for ts in self.alloc_to.values() for t in ts}
        B = OrderedDict()

        def row(key, label, basis):
            B[key] = {'label': label, 'basis': basis, 'req': [], 'reason': [], 'orphan': [], 'names': {}}
            return B[key]

        r = row('element', 'elements', f'{P.l1_dir}/*.yaml: allocated in {P.l1_file}, or basis')
        for e in self.elements.values():
            r[self._verdict(e.get('basis') or [], e['id'] in alloc_targets)].append(e['id'])
            r['names'][e['id']] = e.get('name', '')
        r = row('interface', 'interfaces', f'interfaces of {P.l1_dir}/*.yaml: allocated in {P.l1_file}, or basis')
        for i in self.ifaces.values():
            r[self._verdict(i.get('basis') or [], i['id'] in alloc_targets)].append(i['id'])
            r['names'][i['id']] = '; '.join(map(str, i.get('items') or []))[:160]
        # driver methods: the methods of the level-1 element files and of the module specifications, by identifier
        meths = OrderedDict()
        for e in self.elements.values():
            for m in e.get('methods') or []:
                meths.setdefault(m['id'], {'basis': [], 'purpose': m.get('purpose', '')})['basis'] += m.get('basis') or []
        spec_meth = {}
        for mod, spec in P.specs.items():
            for m in spec.get('methods') or []:
                meths.setdefault(m['id'], {'basis': [], 'purpose': m.get('purpose', '')})['basis'] += m.get('basis') or []
                spec_meth[m['id']] = (mod, m)
        r = row('method', 'driver methods', f'methods of {P.l1_dir}/*.yaml and arch/modules/*/spec.yaml: basis')
        for mid, m in meths.items():
            r[self._verdict(m['basis'])].append(mid)
            r['names'][mid] = m['purpose']
        # registers: named by a method of the module specification (spec.yaml methods[].registers)
        r = row('register', 'registers', 'arch/modules/*/regs/<module>.yaml; a method of spec.yaml that names it, and its basis')
        for mod, regs in P.regs.items():
            if not regs:
                continue
            for g in (regs.get('block') or {}).get('registers') or []:
                rid = f'{mod}.{g["name"]}'
                by = [m for mid, (mm, m) in spec_meth.items() if mm == mod and any(
                    str(x).split('.')[0] == g['name'] for x in m.get('registers') or [])]
                toks = [t for m in by for t in (m.get('basis') or [])]
                v = self._verdict(toks)
                if v == 'orphan' and re.search(r'\b(SD-\d+|[A-Z]{2,4}-D\d+)\b', g.get('description') or ''):
                    v = 'reason'
                r[v].append(rid)
                r['names'][rid] = (g.get('description') or '')[:160]
        r = row('tp', 'test points', 'arch/modules/*/testplan.yaml: the spec.md keys it shows and their basis')
        for mod, plan in P.tests.items():
            for t in (plan or {}).get('testpoints') or []:
                toks = list(t.get('shows') or [])
                for k in t.get('shows') or []:
                    toks += (P.key_basis.get(k) or (None, []))[1]
                r[self._verdict(toks)].append(t['id'])
                r['names'][t['id']] = t.get('name', '')
        r = row('decision', 'decisions', f'decisions of {P.l1_file} and arch/modules/*/spec.yaml: anchors')
        for d in (P.l1 or {}).get('decisions') or []:
            r[self._verdict(d.get('anchors') or [])].append(d['id'])
            r['names'][d['id']] = d.get('question', '')
        for mod, spec in P.specs.items():
            for d in spec.get('decisions') or []:
                r[self._verdict(d.get('anchors') or [])].append(d['id'])
                r['names'][d['id']] = d.get('question', '')
        self.backward = B

    # ------------------------------------------------------------------ the stages, as every page shows them
    def stages(self):
        """[(key, value, label, basis, share of the leaves or None or 'base', [(key, label, value)] inside)]."""
        P = self.P
        ns = len(self.leaves) or 1
        rule = (f'counted on the {len(self.leaves)} leaf subrequirements: a subrequirement with its own subrequirements '
                f'is a group, not counted ({len(self.groups_)} groups)')
        rej = ', '.join(self.req[k]['sid'] or k for k in self.rejected)
        return [
            ('stated', len(self.stated), 'stated',
             f'stated requirements of syr/graph/<area>.yaml ({len(P.graph)} areas, syr/config.yaml graph.areas); '
             + (f'excludes {len(self.rejected)} rejected: {rej}' if self.rejected else 'none rejected'), None, []),
            ('sub', len(self.leaves), 'subrequirements',
             f'leaf subrequirements of syr/graph/<area>.yaml: split {len(self.split)}, from prose (reworded) {len(self.prose)}; '
             f'a subrequirement with its own subrequirements is a group, not counted ({len(self.groups_)} groups)', 'base',
             [('split', 'split', len(self.split)), ('prose', 'from prose', len(self.prose))]),
            ('allocated', len(self.allocated), 'allocated',
             f'{rule}; allocation in {self.l1_file} as read; {len(self.unallocated)} without one; {len(self.held)} held by an issue',
             len(self.allocated) / ns, []),
            ('specified', len(self.specified), 'specified',
             f'{rule}; named in the basis of a statement of arch/modules/*/spec.md ({len(P.specs)} modules)',
             len(self.specified) / ns, []),
            ('implemented', len(self.implemented), 'implemented',
             (f'no RTL or PS code in {self.repo} (no ' + ', no '.join(d + '/' for d in CODE_DIRS) + ')')
             if not self.code else f'code in {", ".join(self.code)}: not traced by this mock-up', 0, []),
            ('verified', len(self.verified), 'verified',
             (f'no verification result in {self.repo}; arch/modules/*/testplan.yaml plan {self.ntp} verification scenarios'
              if not self.results else f'results {", ".join(self.results)}: not read by this mock-up'), 0, []),
            ('validated', len(self.validated), 'validated', f'no validation work product in {self.repo}', 0, []),
        ]

    def issues_basis(self):
        new = self.P.cfg['issues']['new']
        return (f'status open in {new} (syr/config.yaml issues.new); '
                f'{len(self.pre_open)} more open in the earlier list reference/pre-respin/issues.md')

    def stage_lists(self):
        """Stage key -> the identifiers it counts (the list a count opens on the requirements page)."""
        d = {'stated': self.stated, 'sub': self.leaves, 'split': self.split, 'prose': self.prose,
             'allocated': self.allocated, 'specified': self.specified, 'implemented': self.implemented,
             'verified': self.verified, 'validated': self.validated, 'issues': self.open_issues,
             'derived': self.derived}
        for g, _ in GROUPS:
            d[g] = self.by_group[g]
        return d

    AREA_STAGES = ('sub', 'allocated', 'specified', 'implemented', 'verified')

    def by_area(self):
        """Functional area (syr/config.yaml graph.areas order) -> stage -> the leaf subrequirements of that area it
        counts: the same lists as the strip, split by area; the totals ('sub') sum to the strip's subrequirements."""
        lists = self.stage_lists()
        out = OrderedDict((a, OrderedDict((s, []) for s in self.AREA_STAGES)) for a in self.P.graph)
        for s in self.AREA_STAGES:
            for k in lists[s]:
                out[self.req[k]['area']][s].append(k)
        return out


# ----------------------------------------------------------------------------- the strip, as both pages draw it

def strip_html(T, href, page='home', overlay=None):
    """The forward-traceability strip. `href(key)` gives the link of a count (home: requirements.html#stage-<key>;
    requirements page: #stage-<key>). On the requirements page the allocated stage adds its element groups, the specified
    stage adds the derived and module requirements as secondary counts, and the issue cell holds the overlay switches (requirements with an issue)."""
    from common import esc
    req = page == 'req'
    cells = []

    def fin(key, label, n, title='', basis=''):
        ident = f' id="stage-{key}"' if req else ''
        t = f' title="{esc(title)}"' if title else ''
        t += f' data-basis="{esc(basis)}"' if basis else ''
        return (f'<a class="fin{" zero" if n == 0 else ""}"{ident} href="{esc(href(key))}" data-stage="{key}"{t}>'
                f'<span class="num">{n}</span> {esc(label)}</a>')

    for key, v, noun, basis, share, inner in T.stages():
        bar = '' if share is None else ('<span class="fbar base"><i style="width:100%"></i></span>' if share == 'base' else
                                        f'<span class="fbar"><i style="width:{100 * share:.1f}%"></i></span>')
        ins = [fin(k, lab, n) for k, lab, n in inner]
        if req and key == 'allocated':
            ins = [fin(g, lab, len(T.by_group[g]), lab) for g, lab in
                   [('pl', 'PL'), ('ps', 'PS'), ('rfsoc', 'RFSoC other'), ('outside', 'outside')]]
            pl_r = ', '.join([str(k) for k in pres('group_roots', 'pl', default=[])] + ['pl'])
            ps_r = ', '.join([str(k) for k in pres('group_roots', 'ps', default=[])] + ['ps'])
            basis += ('; element groups by the parent chain of arch/model/elements/*.yaml: '
                      f'PL ({pl_r}), PS ({ps_r}), RFSoC other ({RFSOC} and its other blocks), outside (not in {RFSOC}); '
                      'overlapping, not summed')
        if req and key == 'specified':
            nd, nm = len(T.derived), len(T.mreq)
            b = (f'module requirements of arch/modules/*/spec.md (Requirements, column Kind): {nd} derived, '
                 f'{len(T.mreq_alloc)} traced to SYR, of {nm}; derived requirements enter at allocation, not from the source; '
                 'no lens on the tree: they are not requirements of the system level')
            ins = [fin('derived', 'derived', nd, basis=b), fin('mreq', 'module requirements', nm, basis=b)]
        ident = f' id="stage-{key}"' if req else ''
        cells.append(f'<div class="count fs{" zero" if v == 0 else ""}"{ident} data-basis="{esc(basis)}" data-k="f-{noun}" '
                     f'data-v="{v}" data-stage="{key}"><a class="fl" href="{esc(href(key))}" data-stage="{key}">'
                     f'<span class="cv num">{v}</span><span class="cn">{esc(noun)}</span>{bar}</a>'
                     + (f'<span class="fins">{"".join(ins)}</span>' if ins else '') + '</div>')
    n = len(T.open_issues)
    ident = ' id="stage-issues"' if req else ''
    ov = ''
    if req and overlay:
        ov = ('<span class="fins fiv"><span class="fil">requirements with an issue:</span><span class="fib">' + ''.join(
            f'<button type="button" class="fin ovb" data-ov="{k}" aria-pressed="false" title="{esc(t)}">'
            f'<span class="ovk ov-{k}"></span>{esc(lab)} <span class="num">{c}</span></button>'
            for k, lab, c, t in overlay) + '</span></span>')
    owners = ''
    if not req:
        import re as _re
        from collections import Counter
        own = Counter()
        for i in T.open_issues:
            o = T.P.issues[i].get('owner', '') or ''
            parts = {_re.sub(r'\s*\(.*', '', x).strip() for x in o.split(';') if x.strip()}
            own[parts.pop() if len(parts) == 1 else ('several owners' if parts else 'no owner')] += 1
        top = own.most_common(3)
        rest = sum(own.values()) - sum(c for _, c in top)
        short = {'source authority': 'source', 'project authority': 'project', 'software team': 'SW team'}
        items = [f'{esc(short.get(k, k))} <span class="num">{c}</span>' for k, c in top] + ([f'other <span class="num">{rest}</span>'] if rest else [])
        owners = ('<span class="fins iown" title="open issues by owner: source authority, project authority, software team, other (owner column of the issue tables, AD-22)">'
                  + ''.join(f'<span>{x}</span>' for x in items) + '</span>')
    cells.append(f'<div class="count fs iss"{ident} data-basis="{esc(T.issues_basis())}" data-k="f-issues" data-v="{n}" '
                 f'data-stage="issues"><a class="fl" href="{esc(href("issues"))}" data-stage="issues"><span class="cv num">{n}</span>'
                 f'<span class="cn">open issues</span></a>{ov}{owners}</div>')
    return ('<section class="funnel" aria-label="Forward traceability of the requirements, and the open issues">'
            '<span class="fh">Forward<br>traceability</span>' + ''.join(cells) + '</section>')
