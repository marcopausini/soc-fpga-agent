"""Page kind: the requirements page (requirements.html), an overview first, details on demand.

Overview (the first and default view, #view-ovw): each functional area as a tile over the card view of the system
explorer, drawn faded, placed by its basis (overview.py); one nested bar per area: its leaf subrequirements and how many
are allocated, specified, implemented, verified (traceability.py by_area). A tile opens the forward tree at the area.
Forward view: the forward-traceability strip (traceability.py, the same counts and rules as the life-cycle page) over
the requirement tree (functional areas > stated requirements > subrequirements, one mark per item). Each stage of the
strip is a lens on the tree and opens the list it counts (#stage-<key>); open and closed issues are an overlay.
Backward view (#view-back): backward traceability per kind of item (traced to a requirement, to a rationale only,
orphan) and the verification cross-reference matrix (requirement x method x level x status).
No requirement text on the views: text on hover and in the panel opened on click. The page lays itself out in the
browser (assets/req.js)."""
import json
import re
from collections import OrderedDict, defaultdict

from common import THREAD, MODULE, PROJ, pres, esc, short, page_head, topbar, stale_banner, built_time
from traceability import Trace, GROUPS, METHODS, strip_html
import overview

SRC = '../'          # the page set lives in the project repository/.projections/: a work product is ../<path>
REQ_KINDS = ('stated', 'sub', 'reworded')
GROUP_LABEL = dict(GROUPS)


class Items:
    """Every item the page can open in place, by identifier: area, requirement, element or interface (system architecture),
    module requirement, test point, issue."""

    def __init__(self, P):
        self.P = P
        self.T = Trace(P)
        self.sfu, self.cfg, self.repo = P.sfu, P.cfg, P.repo
        self.rev, self.rev_date, self.dirty = P.rev, P.rev_date, P.dirty
        self.modules = P.modules
        self.items = OrderedDict()
        self.areas = []                  # area ids in the order of syr/config.yaml graph.areas
        self._graph()
        self._parameters()
        self._issues()
        self._allocation()
        self._module_requirements()
        self._verification()
        self._finish()

    def add(self, item):
        iid = item['id']
        if iid in self.items:
            raise SystemExit(f'identifier {iid} twice: {self.items[iid]["k"]} and {item["k"]}')
        self.items[iid] = item
        return item

    # the requirement graph: one file per functional area (syr/config.yaml graph.areas)
    def _graph(self):
        P = self.P
        self.levels = set()
        self.statuses = {}
        for area in P.graph.values():
            h = area.header
            self.levels.add(h.get('level'))
            self.statuses[area.path] = h.get('status')
            a = P.area_defs.get(area.id, {})
            A = self.add({'k': 'area', 'id': area.id, 'name': a.get('name') or (h.get('area') or {}).get('name') or area.id,
                          'subject': a.get('subject', ''), 'file': area.path, 'level': h.get('level'),
                          'status': area.status, 'rows': []})
            self.areas.append(area.id)
            for kind, r, row, parent, depth in area.walk():
                if kind == 'stated':
                    srcs = [{'section': x.get('section'), 'exact': x.get('exact'), 'role': x.get('role')}
                            for x in r.get('source') or []]
                    self.add({'k': 'stated', 'id': r['id'], 'sid': r.get('sid') or '', 'area': area.id,
                              'status': area.row_status(r),
                              'text': r.get('text') or '', 'value': r.get('value') or '', 'apply': r.get('apply') or '',
                              'cell': r.get('source_cell') or '', 'src': srcs, 'note': r.get('note') or '',
                              'tbx': (r.get('tbx') or {}).get('markers') or [], 'file': area.path,
                              'notreq': [{'exact': x.get('exact'), 'why': x.get('why')} for x in r.get('not_requirement') or []]})
                    A['rows'].append(r['id'])
                elif kind == 'sub':
                    self.add({'k': 'sub', 'id': r['id'], 'area': area.id, 'row': row['id'], 'parent': parent,
                              'depth': depth, 'text': r.get('text') or '', 'when': r.get('when') or '',
                              'note': r.get('note') or '', 'file': area.path})
                else:
                    self.add({'k': 'reworded', 'id': r['id'], 'area': area.id, 'row': row['id'], 'parent': row['id'],
                              'depth': 1, 'text': r.get('text') or '', 'issue': r.get('issue') or '', 'file': area.path,
                              'src': [{'section': x.get('section'), 'exact': x.get('exact')} for x in r.get('source') or []]})
            for it in [i for i in self.items.values() if i.get('area') == area.id and i['k'] in REQ_KINDS]:
                if it['k'] == 'stated':
                    it['subs'] = [i['id'] for i in self.items.values() if i['k'] == 'sub' and i['parent'] == it['id']]
                    it['rw'] = [i['id'] for i in self.items.values() if i['k'] == 'reworded' and i['row'] == it['id']]
                elif it['k'] == 'sub':
                    it['subs'] = [i['id'] for i in self.items.values() if i['k'] == 'sub' and i['parent'] == it['id']]
        for it in self.items.values():
            if it['k'] in ('sub', 'reworded'):
                it['status'] = self.items[it['row']]['status']
        self.sid2id = P.sid2id

    # the SYR parameters (syr/graph/parameters.yaml): one item per identifier, so every link to it lands here
    def _parameters(self):
        self.param_ids = []
        for p in self.P.parameters:
            srcs = [{'section': x.get('section'), 'exact': x.get('exact'), 'role': x.get('role')} for x in p.get('source') or []]
            self.add({'k': 'param', 'id': p['id'], 'name': p.get('name') or '', 'value': str(p.get('value') or ''),
                      'unit': str(p.get('unit') or ''), 'resolution': str(p.get('resolution') or ''), 'apply': str(p.get('apply') or ''),
                      'note': p.get('notes') or '', 'cell': p.get('source_cell') or '', 'src': srcs,
                      'alloc': list(self.T.alloc_to.get(p['id'], [])), 'file': self.P.parameters_file})
            self.param_ids.append(p['id'])

    def reqs(self):
        return [i for i in self.items.values() if i['k'] in REQ_KINDS]

    # issues: the issue field of reworded subrequirements and of held allocations, and the rows of syr/issues.md
    # (config issues.new) that name the identifier or the source identifier (<source id>) of a requirement
    def _issues(self):
        self.issue_rows = self.P.issues
        self.req_issues = defaultdict(OrderedDict)    # requirement -> issue -> how it is linked
        new = self.cfg['issues']['new']
        for rec in self.issue_rows.values():
            if rec['file'] != new:
                continue
            for w in set(re.findall(r'\b[0-9A-Z]{6}\b', rec['line'])):
                if w in self.items and self.items[w]['k'] in REQ_KINDS:
                    self.req_issues[w].setdefault(rec['id'], f'named in {new}')
            for s in (set(re.findall(pres('project', 'id_pattern'), rec['line'])) if pres('project', 'id_pattern') else ()):
                if s in self.sid2id:
                    self.req_issues[self.sid2id[s]].setdefault(rec['id'], f'{s} named in {new}')
        for it in self.reqs():
            if it.get('issue'):
                self.req_issues[it['id']][it['issue']] = 'issue of the reworded subrequirement'
        for r, i in self.T.held:
            if i and r in self.items:
                self.req_issues[r][i] = f'allocation held, {self.T.l1_file}'

    # allocation: level 1 (arch/model/system.yaml allocations; elements and interfaces of arch/model/elements/)
    def _allocation(self):
        T = self.T
        kinds = {'pl-module': 'PL module', 'ps-component': 'PS component', 'device': 'device', 'block': 'block',
                 'ip': 'IP', 'pl-firmware': 'PL firmware', 'ps-software': 'PS software'}
        self.element_order = []
        for e in T.elements.values():
            self.add({'k': 'element', 'id': e['id'], 'name': e.get('name', ''), 'kind': kinds.get(e.get('kind'), e.get('kind')),
                      'g': T.group_of[e['id']], 'module': e['id'] in self.P.specs, 'reqs': [],
                      'file': f'{self.P.l1_dir}/{e["id"]}.yaml'})
            self.element_order.append(e['id'])
        for i in T.ifaces.values():
            self.add({'k': 'element', 'id': i['id'], 'name': '; '.join(map(str, i.get('items') or []))[:200], 'kind': 'interface',
                      'ends': i.get('ends') or [], 'module': False, 'reqs': [],
                      'file': f'{self.P.l1_dir}/{i["owner"]}.yaml'})
        self.params_allocated = 0
        for r, targets in T.alloc_to.items():
            if r not in self.items or self.items[r]['k'] not in REQ_KINDS:
                self.params_allocated += 1
                continue
            for e in targets:
                if e in self.items and r not in self.items[e]['reqs']:
                    self.items[e]['reqs'].append(r)

    # module requirements (spec.md, Requirements): kind, verification method, the system requirements of their basis
    def _module_requirements(self):
        for key, m in self.T.mreq.items():
            self.add({'k': 'mreq', 'id': key, 'module': m['module'], 'text': m['text'], 'kind': m['kind'] or 'not recorded',
                      'method': m['method'] or 'not recorded', 'sys': [s for s in m['sys'] if s in self.items],
                      'basis': [b for b in m['basis'] if b not in m['sys']], 'tps': m['tps'],
                      'status': 'test point' if m['tps'] else 'no test point', 'file': m['file']})

    # verification: the test points of arch/modules/*/testplan.yaml; a statement key it shows traces it to a module
    # requirement and, through the key's basis, to the system requirements
    def _verification(self):
        P = self.P
        self.ver = defaultdict(OrderedDict)    # requirement -> test point -> [keys]
        for mod, plan in P.tests.items():
            if not plan:
                continue
            rel = f'arch/modules/{mod}/testplan.yaml'
            for t in plan.get('testpoints') or []:
                T = self.add({'k': 'tp', 'id': t['id'], 'name': t.get('name', ''), 'module': mod,
                              'test': t.get('test', '') or t.get('check', ''),
                              'stimulus': t.get('stimulus', ''), 'shows': t.get('shows') or [], 'reqs': [], 'file': rel})
                for key in T['shows']:
                    for b in (P.key_basis.get(key) or (None, []))[1]:
                        if b in self.items and self.items[b]['k'] in REQ_KINDS:
                            self.ver[b].setdefault(t['id'], []).append(key)
                            if b not in T['reqs']:
                                T['reqs'].append(b)

    def _finish(self):
        T = self.T
        leaves, groups = set(T.leaves), set(T.groups_)
        sets = {'a': set(T.allocated), 's': set(T.specified), 'i': set(T.implemented), 'v': set(T.verified),
                'w': set(T.validated), 'stated': set(T.stated)}
        for it in self.reqs():
            r = it['id']
            it['alloc'] = T.alloc_to.get(r, [])
            it['spec'] = T.spec_keys.get(r, [])
            it['ver'] = [[t, k] for t, k in self.ver.get(r, {}).items()]
            it['iss'] = list(self.req_issues.get(r, {}).keys())
        used = OrderedDict()
        for it in self.reqs():
            for i in it['iss']:
                used.setdefault(i, []).append(it['id'])
        for i in T.open_issues:
            used.setdefault(i, [])
        for i, reqs in used.items():
            rec = self.issue_rows.get(i)
            self.add({'k': 'issue', 'id': i, 'status': rec['status'] if rec else 'not found',
                      'owner': rec['owner'] if rec else '', 'q': short(rec['question'], 700) if rec else '',
                      'answer': short(rec['answer'], 400) if rec else '', 'file': rec['file'] if rec else '', 'reqs': reqs})
        for it in self.reqs():
            it['open'] = sum(1 for i in it['iss'] if self.items[i]['status'].startswith('open'))
            it['closed'] = sum(1 for i in it['iss'] if not self.items[i]['status'].startswith('open'))
            r = it['id']
            f = []
            if r in leaves:
                f += ['leaf', 'split' if it['k'] == 'sub' else 'prose']
            if r in groups:
                f.append('grp')
            for k in ('stated', 'a', 's', 'i', 'v', 'w'):
                if r in sets[k]:
                    f.append(k)
            if r in leaves:
                f += ['g-' + g for g in T.groups_of(r)]
            if it['open']:
                f.append('o')
            if it['closed']:
                f.append('c')
            it['f'] = ' '.join(f)


def payload(D, ovw=None):
    """The data the page embeds: items keyed by identifier, the lists each count opens, the backward rows, the overview."""
    T = D.T
    keep = {}
    for iid, it in D.items.items():
        keep[iid] = {k: v for k, v in it.items() if v not in ('', [], None, False) or k in ('k',)}
    stages = {k: list(v) for k, v in T.stage_lists().items()}
    stages['mreq'] = list(T.mreq)
    back = OrderedDict()
    for k, b in T.backward.items():
        back[k] = {'label': b['label'], 'basis': b['basis'], 'req': b['req'], 'reason': b['reason'], 'orphan': b['orphan'],
                   'names': {x: short(n, 160) for x, n in b['names'].items() if x not in D.items}}
    return {'short': {'none': 'No area', **(pres('area_short') or {})}, 'sid_prefix': pres('project', 'id_prefix') or '', 'areas': D.areas, 'params': D.param_ids, 'items': keep, 'thread': THREAD, 'src': SRC, 'model': T.l1_file, 'module': MODULE,
            'elements': D.element_order, 'groups': [[g, GROUP_LABEL[g]] for g, _ in GROUPS],
            'stages': stages, 'back': back, 'methods': list(METHODS), 'modules': list(D.P.specs),
            'leaves': len(T.leaves), 'issuesFile': D.cfg['issues']['new'], 'ovw': ovw}


def build_requirements(P):
    D = Items(P)
    T = D.T
    built = built_time()
    ovw, ovw_warn = overview.payload(P, T)
    data = json.dumps(payload(D, ovw), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    level = ', '.join(sorted(l for l in D.levels if l))
    status = sorted(set(D.statuses.values()))
    n_open = sum(1 for i in D.reqs() if i['open'])
    n_closed = sum(1 for i in D.reqs() if i['closed'])
    overlay = [('o', 'open', n_open, 'overlay on the tree: requirements with an open issue'),
               ('c', 'closed', n_closed, 'overlay on the tree: requirements with a closed issue')]
    o = [page_head(f'{PROJ} projections · requirements')]
    o.append(f'<body class="reqpage overview view-ovw" data-rev="{esc(D.rev)}" data-built="{esc(built)}">')
    o.append(topbar('requirements', D.modules))
    o.append('<div class="sheet rq">')
    o.append(stale_banner())
    graph_status = ', '.join('candidate' if s == 'draft' else (s or 'none') for s in status)
    o.append(f'''<header class="rqhead">
  <div>
    <div class="eyebrow">{esc(PROJ)} · system requirements · level {esc(level)} · {esc(graph_status)}</div>
    <h1>Requirements and traceability</h1>
  </div>
  <nav class="vtabs" aria-label="Views">
    <a class="vtab on" href="#view-ovw" id="view-ovw" data-view="ovw">Overview</a>
    <a class="vtab" href="#view-fwd" id="view-fwd" data-view="fwd">Forward · tree</a>
    <a class="vtab" href="#view-back" id="view-back" data-view="back">Backward · VCRM</a>
  </nav>
</header>''')
    o.append(strip_html(T, lambda key: f'#stage-{key}', page='req', overlay=overlay))
    o.append(f'<section class="rqpar" aria-label="SYR parameters, one mark each"><span class="rqparh">SYR parameters <span class="num">{len(D.param_ids)}</span></span>'
             '<span class="rqparm" id="parm"></span></section>')
    o.append('<main class="rqmain">'
             '<div class="rqovw" id="ovw" aria-label="Overview: the functional areas over the card, one bar each"></div>'
             '<div class="rqfig" id="fig" aria-label="Requirement tree: functional areas, stated requirements, subrequirements"></div>'
             '<div class="rqback" id="back" hidden aria-label="Backward traceability and verification cross-reference matrix"></div>'
             '<aside class="rqpanel" id="panel" hidden aria-live="polite"></aside></main>')
    o.append(f'''<footer class="rqfoot">
  <div class="legend lg-fwd" aria-label="Legend">
    <span class="lg"><span class="lgk k-area"></span>functional area</span>
    <span class="lg"><span class="lgk k-stated"><i>SIG-03</i></span>stated requirement</span>
    <span class="lg"><span class="m"></span>subrequirement</span>
    <span class="lg"><span class="g lgg"><span class="m"></span><span class="m d2"></span><span class="m d2"></span></span>group and its parts</span>
    <span class="lg"><span class="m rw"></span>from prose</span>
    <span class="lg"><span class="pm"></span>parameter</span><span class="lg"><span class="pm pa"></span>parameter, allocated</span>
    <span class="lg"><span class="lgk k-rej"></span>rejected</span>
    <span class="lg"><span class="ovk ov-o"></span>open issue</span>
    <span class="lg"><span class="ovk ov-c"></span>closed issue</span>
  </div>
  <div class="legend lg-ovw" aria-label="Legend">
    <span class="lg"><span class="olk"><i class="ob-t"></i></span>subrequirements of the area</span>
    <span class="lg"><span class="olk"><i class="ob-a"></i></span>allocated</span>
    <span class="lg"><span class="olk"><i class="ob-s"></i></span>specified</span>
    <span class="lg"><span class="olk"><i class="ob-i"></i></span>implemented</span>
    <span class="lg"><span class="olk"><i class="ob-v"></i></span>verified</span>
    <span class="lg"><span class="olk zero"></span>none yet</span>
    <span class="lg"><span class="lgk k-ovbg"></span>card view of the system explorer</span>
  </div>
  <div class="legend lg-back" aria-label="Legend">
    <span class="lg"><span class="bk b-req"></span>traced to a requirement</span>
    <span class="lg"><span class="bk b-reason"></span>traced to a rationale only (decision, issue or source passage)</span>
    <span class="lg"><span class="bk b-orphan"></span>orphan, traced to nothing</span>
    <span class="lg">VCRM: a count opens its module requirements</span>
  </div>
  <div class="gen muted">build.py · {esc(D.repo)} @ <span class="mono">{esc(D.rev[:7])}</span> {esc(D.rev_date[:10])}{" · working tree changed" if D.dirty else ""}</div>
</footer>''')
    o.append('</div>')
    o.append('<div class="tip rqtip" id="tip" role="tooltip" hidden></div>')
    o.append(f'<script>window.REQ = {data};</script>')
    o.append('<script src="assets/latest-rev.js"></script><script src="assets/req.js"></script>')
    o.append('</body></html>')
    c = {k: v for k, v, *_ in T.stages()}
    c.update({g: len(T.by_group[g]) for g, _ in GROUPS})
    c.update({'derived': len(T.derived), 'mreq': len(T.mreq), 'open issues': len(T.open_issues),
              'req with open issue': n_open, 'req with closed issue': n_closed})
    c['backward'] = {k: (len(b['req']), len(b['reason']), len(b['orphan'])) for k, b in T.backward.items()}
    ov = '; '.join(f"{t['id']} {len(t['total'])}/{len(t['allocated'])}/{len(t['specified'])}/{len(t['implemented'])}/{len(t['verified'])} "
                   f"({t['rule']})" for t in ovw['tiles'])
    note = f'{c}; {D.params_allocated} allocations to parameters left out; items {len(D.items)}'
    note += f'\noverview (total/allocated/specified/implemented/verified): {ov}'
    note += ''.join(f'\nWARN {w}' for w in ovw_warn)
    return '\n'.join(o), note
