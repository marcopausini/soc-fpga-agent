"""Page kind: the software page (software.html), the system documentation of the software engineer (WI-050 S2).

Reads only the data file of step S1 (../software-data/software.json, written by software_reader.py); nothing else.
  Tab 1  Procedures   the goal tree as software.json holds it: summary goal -> user goals -> subfunctions; one tile each
  Tab 2  Call matrix  procedures x driver methods (spec.yaml) and interface methods (element files), grouped by module
A fact the data file does not hold is written "not stated"; the page's own findings go to software-data/findings-software-page.md.
"""
import json
from pathlib import Path

from common import THREAD, PROJ, esc, page_head, topbar, stale_banner, built_time
import sw_procedure
import sw_drivers

HERE = Path(__file__).resolve().parent
DATA = None                     # <out>/data/software.json, written by software_reader.py (build.py sets it)
FINDINGS = None                 # <out>/data/findings-software-page.md
NS = 'not stated'


def v(x):
    """The value of a {v, src} item; None when not stated."""
    if isinstance(x, dict):
        return x.get('v')
    return x


def t(x):
    s = v(x)
    return NS if s is None or s == '' else str(s)


def proc_state(p):
    """approved or candidate as the data file says; not stated otherwise (S1 holds no state key today)."""
    s = v(p.get('state')) if isinstance(p.get('state'), dict) else p.get('state')
    return s if s in ('approved', 'candidate', 'released') else NS


def release(d, R=None):
    """The release the driver-index tab (S5) reads from the release README: its Git tag; not stated otherwise."""
    return (R or {}).get('tag') or NS


# ----------------------------------------------------------------------------- tab 1: procedures by goal

def node_info(n, procs, actor):
    pid = v(n['id'])
    p = procs.get(pid) if n['procedure'] else None
    i = {'name': t(n['name']), 'level': t(n['level']), 'proc': bool(p),
         'children': [v(c['id']) for c in n['children']]}
    if p:
        i.update({'actor': t(p['actor']['name']), 'trigger': t(p['trigger']), 'outcome': t(p['outcome']),
                  'state': proc_state(p)})
    else:
        i.update({'actor': t(actor['name'])})
    return i


def tile(n, procs, nodes, actor, cls='swt', chips_on=True):
    pid = v(n['id'])
    nodes.setdefault(pid, node_info(n, procs, actor))
    info = nodes[pid]
    lv = 'sub' if info['level'] == 'subfunction' else ('ug' if info['level'] == 'user-goal' else 'sg')
    st = info.get('state', NS)
    stc = {'approved': 'appr', 'candidate': 'cand', 'released': 'rel'}.get(st, 'ns')
    dot = '' if stc == 'ns' else f'<span class="swst st-{stc}"></span>'   # no mark when the state is not stated (a finding)
    relm = (f'<span class="swrel" title="lab test of the release">{esc(LAB["tag"])}</span>'
            if pid in LAB['ids'] and LAB['tag'] else '')
    head = (f'{dot}<span class="swn">{esc(info["name"])}</span>{relm}'
            + ('' if info['proc'] else '<span class="swnp">no procedure yet</span>'))
    chips = ''
    if n['children'] and chips_on:
        # a procedure that invokes others: its children in the order of the flow steps that invoke them, numbered
        p = procs.get(pid) if n['procedure'] else None
        step = {}
        for iv in (p or {}).get('invokes') or []:
            step.setdefault(iv['procedure'], iv['step'])
        num = lambda x: tuple(int(y) if y.isdigit() else 0 for y in str(x).split('.'))
        kids = sorted(n['children'], key=lambda c: (v(c['id']) not in step, num(step.get(v(c['id']), 0))))
        seq = bool(step)
        cs, k = [], 0
        for c in kids:
            cid = v(c['id'])
            nodes.setdefault(cid, node_info(c, procs, actor))
            ci = nodes[cid]
            more = f'<span class="swmore">+{len(c["children"])}</span>' if c['children'] else ''
            no = ''
            if cid in step:
                k += 1
                no = f'<span class="swno" title="flow step {esc(step[cid])}">{k}</span>'
            cs.append(f'<span class="swch{"" if ci["proc"] else " np"}" data-pid="{esc(cid)}" tabindex="0">'
                      f'{no}{esc(ci["name"])}{more}</span>')
        chips = f'<span class="swcs{" seq" if seq else ""}">' + ''.join(cs) + '</span>'
    attrs = f'class="{cls} lv-{lv}{"" if info["proc"] else " np"}" data-pid="{esc(pid)}"'
    if info['proc']:
        return f'<a {attrs} href="#{esc(pid)}">{head}{chips}</a>'
    return f'<div {attrs} tabindex="0">{head}{chips}</div>'


LAB = {'ids': set(), 'tag': None}


def tab_procedures(d, nodes):
    procs = d['procedures']
    o = ['<section class="swpane" id="pane-proc" role="tabpanel" aria-labelledby="tab-procedures"><div class="swgoals swrows">']
    panels, panel_actor = [], []
    for a in d['goal_tree']:
        for sg in a['summary_goals']:
            nk = len(sg['children'])
            lab = any(v(c['id']) in LAB['ids'] for c in sg['children'])
            h = [f'<section class="swg{"" if lab else " fold"}{" lab" if lab else ""}">' + tile(sg, procs, nodes, a['actor'], 'swgh', chips_on=False)
                 + f'<span class="swact">{esc(t(a["actor"]["name"]))}</span>'
                 + (f'<button type="button" class="swtog" aria-expanded="{"true" if lab else "false"}"><span class="swtog-i">▸</span> {nk} '
                    f'{"goal" if nk == 1 else "goals"} under it</button>' if nk else '')]
            h.extend(tile(c, procs, nodes, a['actor']) for c in sg['children'])
            h.append('</section>')
            # height estimate in tile lines (layout only): header 2, a tile 1 plus a line per two chips
            # (a procedure that invokes others shows one line per invoked procedure, in flow order)
            seqd = lambda c: bool(c['procedure'] and (procs.get(v(c['id'])) or {}).get('invokes'))
            est = 2.5 + sum(1.2 + (len(c['children']) if seqd(c) else (len(c['children']) + 1) // 2) for c in sg['children'])
            est = 3.2                                # folded by default: header, actor, the toggle
            panels.append((est, '\n'.join(h)))
            panel_actor.append(t(a['actor']['name']))
    # one row per actor, its summary goals side by side (folded panels)
    rows_by = {}
    for (est, h), act in zip(panels, panel_actor):
        rows_by.setdefault(act, []).append(h)
    for act, hs in rows_by.items():
        o.append(f'<div class="swrow"><div class="swrow-a eyebrow">{esc(act)}</div><div class="swrow-g">' + ''.join(hs) + '</div></div>')
    o.append('</div>')
    # subfunctions once each: the white box under the goals (every procedure of software.json has a tile)
    shown = {k for k in nodes if nodes[k]['proc']}
    subs = [k for k, p in procs.items() if v(p['goal_level']) == 'subfunction' or k not in shown]
    o.append('<div class="swsub"><span class="eyebrow">subfunctions</span><div class="swsubs">')
    first = {}

    def walk(n):
        first.setdefault(v(n['id']), n)
        for c in n['children']:
            walk(c)
    for a in d['goal_tree']:
        for sg in a['summary_goals']:
            walk(sg)
    for k in subs:
        p = procs[k]
        n = first.get(k) or {'id': p['id'], 'name': p['name'], 'level': p['goal_level'], 'procedure': True, 'children': []}
        o.append(tile(n, procs, nodes, p['actor']))
    o.append('</div></div></section>')
    return '\n'.join(o)


# ----------------------------------------------------------------------------- tab 2: call matrix

def columns(d, modname=None):
    """[(group label, group kind, [method id])]: driver methods by module (spec.yaml order), then interface methods by element.
    The label is the element's name from the product tree (`modname`: module -> name); the identifier is `gids[label]`."""
    modname = modname or {}
    groups, gids = {}, {}
    for mid, m in d['methods'].items():
        mod = t(m['module'])
        lab = modname.get(mod) or mod
        gids[lab] = mod
        groups.setdefault(('m', lab), []).append(mid)
    for mid, m in d['interface_methods'].items():
        lab = t(m['element']['name'])
        gids[lab] = t(m['element']['id'])
        groups.setdefault(('i', lab), []).append(mid)
    return [(label, kind, ids) for (kind, label), ids in groups.items()], gids


def method_label(mid):
    """The method without its element prefix (the prefix is an identifier, kept on hover)."""
    return mid.split('.', 1)[1] if '.' in mid else mid


def owner_of(m):
    """(kind, text): 'id' with the procedure identifier, 'free' with the text as written, or 'ns'."""
    form = m.get('owner_form')
    o = v(m.get('owner'))
    if o is None:
        return 'ns', NS
    if form == 'procedure identifier':
        return 'id', o
    return 'free', o


def label_lanes(cols, col_px=18.4, char_px=8.0, pad_px=14.0):
    """Lane of each group label (layout only): a label runs right from its group's first column on the first lane
    where it does not overlap an earlier label, so no group name is cut."""
    total = sum(len(ids) for _, _, ids in cols) * col_px
    ends, lanes, x = [], [], 0.0
    for label, kind, ids in cols:
        w = len(label) * char_px + pad_px
        a = x if x + w <= total else x + len(ids) * col_px - w      # a label that would pass the table's end: right-aligned
        right = a != x
        for i, e in enumerate(ends):
            if e <= a:
                ends[i] = a + w
                lanes.append((i, right))
                break
        else:
            ends.append(a + w)
            lanes.append((len(ends) - 1, right))
        x += len(ids) * col_px
    return lanes, max(1, len(ends))


BLOCKS = {'m': ('PL drivers', 'driver methods of the module specifications'),
          'i': ('Devices and vendor IP', 'interface methods of the element files; no module specification')}


def tab_matrix(d, cols, names, gids):
    cm = d['call_matrix']
    allm = {**d['methods'], **d['interface_methods']}
    rows = list(cm)
    lanes, nl = label_lanes(cols)
    blocks = []                                   # [(kind, n columns)] in column order
    for label, kind, ids in cols:
        if blocks and blocks[-1][0] == kind:
            blocks[-1][1] += len(ids)
        else:
            blocks.append([kind, len(ids)])
    # a block whose access and owner are not stated for every method: one cell per row, not a '?' per column
    ns_block = {k: all(t(allm[mid].get('access')) == NS and owner_of(allm[mid])[0] == 'ns'
                       for label, kind, ids in cols if kind == k for mid in ids) for k, _ in blocks}
    o = ['<section class="swpane" id="pane-matrix" role="tabpanel" aria-labelledby="tab-matrix" hidden><div class="swmx">',
         '<table class="swcm"><thead><tr class="blk"><th class="cor" rowspan="3"></th>']
    for k, n in blocks:
        name, what = BLOCKS[k]
        o.append(f'<th class="blk b-{k}" colspan="{n}"><b>{esc(name)}</b> <span>{esc(what)}</span></th>')
    o.append(f'</tr><tr class="grow" style="--lanes:{nl}">')
    for (label, kind, ids), ln in zip(cols, lanes):
        o.append(f'<th class="grp g-{kind}" colspan="{len(ids)}" title="{esc(gids.get(label, label))}">'
                 f'<span class="{"ra" if ln[1] else ""}" style="--lane:{ln[0]}">{esc(label)}</span></th>')
    o.append('</tr><tr>')
    for label, kind, ids in cols:
        for i, mid in enumerate(ids):
            o.append(f'<th class="mh{" g0" if i == 0 else ""}" data-mid="{esc(mid)}" title="{esc(mid)}"><span>{esc(method_label(mid))}</span></th>')

    def meta_row(key, head, cell):
        o.append(f'</tr><tr class="meta"><th class="rl">{head}</th>')
        for k, n in blocks:
            if ns_block[k]:
                o.append(f'<td class="nsb g0" colspan="{n}">not stated: no module specification</td>')
                continue
            for label, kind, ids in cols:
                if kind != k:
                    continue
                for i, mid in enumerate(ids):
                    o.append(cell(mid, i))

    def acc_cell(mid, i):
        g = {'write': 'W', 'read': 'R'}.get(t(allm[mid].get('access')), '?')
        return f'<td class="ac a-{g}{" g0" if i == 0 else ""}" data-mid="{esc(mid)}">{g}</td>'

    def own_cell(mid, i):
        k, txt = owner_of(allm[mid])
        if k == 'ns' and t(allm[mid].get('access')) == 'read':     # only a write method has an owning procedure
            return f'<td class="ow o-na{" g0" if i == 0 else ""}" data-mid="{esc(mid)}"></td>'
        g = {'id': '•' if txt in cm else '×', 'free': '~', 'ns': '?'}[k]
        return f'<td class="ow o-{k}{" g0" if i == 0 else ""}" data-mid="{esc(mid)}">{g}</td>'
    meta_row('access', 'access', acc_cell)
    meta_row('owner', 'owner', own_cell)
    o.append('</tr></thead><tbody>')
    for pid in rows:
        o.append(f'<tr data-pid="{esc(pid)}"><th class="rl"><a href="#{esc(pid)}" data-pid="{esc(pid)}">{esc(names[pid])}</a></th>')
        for label, kind, ids in cols:
            for i, mid in enumerate(ids):
                c = cm[pid].get(mid)
                k, txt = owner_of(allm[mid])
                cls = ['c'] + (['g0'] if i == 0 else [])
                if k == 'id' and txt == pid:
                    cls.append('own')
                mark = ''
                if c:
                    acc = c['access']
                    mark = '<i class="mk ' + {'write': 'w', 'read': 'r'}.get(acc, 'u') + '"></i>'
                    cls.append('call')
                    if c['write_by_non_owner'] is True:
                        cls.append('nonown')
                    elif isinstance(c['write_by_non_owner'], str):
                        cls.append('nd')
                o.append(f'<td class="{" ".join(cls)}" data-mid="{esc(mid)}">{mark}</td>')
        o.append('</tr>')
    o.append('</tbody></table></div></section>')
    return '\n'.join(o)


def matrix_findings(d, cols, gids=None):
    """The '?' of the matrix as findings: interface methods whose access and owner no work product states, by element."""
    allm = {**d['methods'], **d['interface_methods']}
    out = []
    for label, kind, ids in cols:
        miss = [mid for mid in ids if t(allm[mid].get('access')) == NS
                or (t(allm[mid].get('access')) == 'write' and owner_of(allm[mid])[0] == 'ns')]
        if miss:
            eid = (allm[miss[0]].get('element') or {}).get('id') or {}
            src = (f'arch/model/elements/{v(eid)}.yaml' if kind == 'i' else f'arch/modules/{(gids or {}).get(label, label)}/spec.yaml')
            out.append((f'`{src}`', '`' + ', '.join(m.split('.', 1)[-1] for m in miss) + '`',
                        f'access (read or write) and owner of {len(miss)} method(s) of {label} not stated: '
                        'the call matrix cannot mark writes or the owning procedure', 'the architect skill (element files, device models)'))
    return out


# ----------------------------------------------------------------------------- page

def payload(d, nodes, cols):
    allm = {**d['methods'], **d['interface_methods']}
    meth = {}
    for label, kind, ids in cols:
        for mid in ids:
            m = allm[mid]
            k, txt = owner_of(m)
            meth[mid] = {'group': label, 'kind': m.get('kind', NS), 'access': t(m.get('access')),
                         'owner': txt, 'ownerKind': k, 'purpose': t(m.get('purpose'))}
    calls = {pid: {mid: {'steps': c['steps'], 'access': c['access'], 'owner': c['owner'],
                         'nonOwner': c['write_by_non_owner']} for mid, c in r.items()} for pid, r in d['call_matrix'].items()}
    return {'nodes': nodes, 'methods': meth, 'calls': calls}


def write_findings(d, extra=(), names_missing=()):
    rows = []
    if not any(isinstance(p.get('state'), (dict, str)) for p in d['procedures'].values()):
        rows.append(('`software.json` (from `arch/model/system.yaml#flows[*]`, `eli/opscon.yaml#scenarios[*]`)', '`procedures[*].state`',
                     'the state of each procedure (approved or candidate): neither the flows nor the scenarios hold a state key; '
                     'shown as "not stated"', 'software_reader.py (S1); the work products: architect skill (system.yaml), ELI (opscon.yaml)'))
    for f in extra:
        rows.append(f)
    for m in names_missing:
        rows.append(('`arch/model/elements/*.yaml`, `arch/model/parts/*.yaml` (product tree)', f'`{m}`',
                     f'no name of the module {m} in the product tree or the element files: its column group shows the identifier',
                     'the architect skill (product tree, elements)'))
    o = ['# Findings of the software page (' + d['about']['project'] + ' ' + d['about']['revision'] + ')', '',
         'A fact the software page needs and its data file does not hold (no inferred fact). Generated by `software.py` (WI-050 S2).',
         '', f'{len(rows)} findings.', '', '| # | File | Key | What is missing | Owner of the work product |', '|---|---|---|---|---|']
    o += [f'| {i} | {a} | {b} | {c} | {e} |' for i, (a, b, c, e) in enumerate(rows, 1)]
    FINDINGS.write_text('\n'.join(o) + '\n', encoding='utf-8')
    return len(rows)


def build_software(modules, data=None, P=None):
    d = json.loads(Path(data or DATA).read_text(encoding='utf-8'))
    a = d['about']
    built = built_time()
    nodes = {}
    project = P.sfu
    R = sw_drivers.release_facts(project)
    import yaml
    thf_ = Path(project) / 'arch' / 'threads' / f'{THREAD}.yaml'
    TX = (yaml.safe_load(thf_.read_text(encoding='utf-8')) or {}) if thf_.exists() else {}
    # the lab test: a scenario of the thread whose actor is the bring-up console; marked with the release, its goal open
    LAB['tag'] = R.get('tag')
    LAB['ids'] = {k for k in TX.get('scenarios') or [] if k in d['procedures']
                  and t(d['procedures'][k]['actor']['name']) == 'Bring-up console'}
    t1 = tab_procedures(d, nodes)
    names = {pid: t(p['name']) for pid, p in d['procedures'].items()}
    mods = sorted({t(m['module']) for m in d['methods'].values()})
    modname = {m: P.name(m) for m in mods if P is not None and P.name(m) != m}
    cols, gids = columns(d, modname)
    t2 = tab_matrix(d, cols, names, gids)
    refs = sw_procedure.build_refs(P) if P is not None else None
    sw_procedure.EXCLUDED['elements'] = {x['element'] for x in TX.get('excludes') or [] if x.get('element')}
    sw_procedure.EXCLUDED['invokes'] = {(x.get('from'), x.get('invoke')) for x in TX.get('excludes') or [] if x.get('invoke')}
    L = sw_drivers.sw_issues(project)
    for k in ('answer', 'wait'):
        sw_procedure.SW_ISSUES[k] = {i for _, ids in L[k] for i in ids}
    t3 = '<section class="swpane" id="pane-drivers" role="tabpanel" aria-labelledby="tab-drivers" hidden>' \
         + sw_drivers.render_drivers(d, project, refs=refs) + '</section>'
    pf = []
    pvs = ['<section class="swpane" id="pane-pv" role="region" aria-label="Procedure view" hidden>'
           '<a class="swback" id="pv-back" href="#tab-procedures">&larr; All procedures</a>']
    for pid, p in d['procedures'].items():
        if p.get('steps'):
            pvs.append(sw_procedure.render_procedure(d, pid, refs, pf).replace('<section class="swp"', '<section hidden class="swp"', 1))
    pvs.append('</section>')
    t4 = '\n'.join(pvs)
    extra = [(f['file'], f['key'], f['what'], 'the work product named in File; software.page') for f in pf]
    extra += [(f'`{a_}`', f'`{b}`', c, e) for a_, b, c, e in sw_drivers.findings(d, project)]
    extra += matrix_findings(d, cols, gids)
    ncalls = sum(len(r) for r in d['call_matrix'].values())
    nmeth = sum(len(ids) for _, _, ids in cols)
    data_js = json.dumps(payload(d, nodes, cols), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    o = [page_head(f'{PROJ} projections · software').replace('</head>', '<link rel="stylesheet" href="assets/sw_procedure.css"><link rel="stylesheet" href="assets/sw_drivers.css">\n</head>'),
         f'<body class="swpage overview" data-rev="{esc(a["revision_full"])}" data-built="{esc(built)}">',
         topbar('software', modules), '<div class="sheet sw">', stale_banner()]
    o.append(f'''<header class="swhead">
  <div>
    <div class="eyebrow">{esc(PROJ)} · software · system documentation</div>
    <h1>Software procedures</h1>
  </div>
  <dl class="swrev">
    <div><dt>release</dt><dd class="{"ns" if release(d, R) == NS else "mono"}">{esc(release(d, R))}</dd></div>
    <div><dt>{esc(PROJ)} revision</dt><dd class="mono">{esc(a["revision"])}{" · working tree changed" if a.get("dirty") else ""}</dd></div>
    <div><dt>procedures</dt><dd class="mono">{len(d["procedures"])}</dd></div>
    <div><dt>methods</dt><dd class="mono">{nmeth}</dd></div>
    <div><dt>calls</dt><dd class="mono">{ncalls}</dd></div>
    <div title="Procedures with C code and with a test procedure; the work products hold neither yet"><dt>C code · tests</dt><dd class="mono">0/{len(d["procedures"])} · 0/{len(d["procedures"])}</dd></div>
  </dl>
  <nav class="vtabs" aria-label="Views" role="tablist">
    <a class="vtab on" href="#tab-procedures" id="tab-procedures" data-view="proc" role="tab">Procedures</a>
    <a class="vtab" href="#tab-matrix" id="tab-matrix" data-view="matrix" role="tab">Call matrix</a>
    <a class="vtab" href="#tab-drivers" id="tab-drivers" data-view="drivers" role="tab">Driver index</a>
  </nav>
</header>''')
    o.append('<main class="swmain">' + t1 + t2 + t3 + t4 + '</main>')
    o.append('''<footer class="swfoot">
  <div class="legend lg-proc" aria-label="Legend">
    <span class="lg"><span class="swk k-ug"></span>user goal</span>
    <span class="lg"><span class="swk k-sub"></span>subfunction</span>
    <span class="lg"><span class="swk k-np"></span>no procedure yet</span>
    <span class="lg"><span class="swno">1</span>order in the flow</span>
    <span class="lg"><span class="swmore">+n</span>more levels on hover</span>
  </div>
  <div class="legend lg-matrix" aria-label="Legend">
    <span class="lg"><i class="mk w"></i>calls a write</span>
    <span class="lg"><i class="mk r"></i>calls a read</span>
    <span class="lg"><i class="mk u"></i>access not stated</span>
    <span class="lg"><span class="swk k-own"></span>owner of the write</span>
    <span class="lg"><span class="swk k-nonown"></span>write by a non-owner</span>
    <span class="lg"><span class="swk k-nd"></span>owner not decidable</span>
    <span class="lg"><b class="og">?</b>owner not stated</span>
    <span class="lg"><b class="og">~</b>owner as free text</span>
  </div>
  <div class="gen muted">build.py · software.json · ''' + esc(a['project']) + ''' @ <span class="mono">''' + esc(a['revision']) + '''</span></div>
</footer>''')
    o.append('</div>')
    o.append('<div class="tip swtip" id="tip" role="tooltip" hidden></div>')
    o.append(f'<script>window.SW = {data_js};</script>')
    o.append('<script src="assets/latest-rev.js"></script><script src="assets/sw_procedure.js"></script><script src="assets/sw_drivers.js"></script><script src="assets/software.js"></script>')
    o.append('</body></html>')
    nf = write_findings(d, extra, [m for m in mods if m not in modname])
    return '\n'.join(o), f'software.html: {len(nodes)} goal nodes, {len(d["call_matrix"])} matrix rows, {nmeth} method columns, {ncalls} calls; {nf} findings -> {FINDINGS}'
