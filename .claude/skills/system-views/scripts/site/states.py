"""Life-cycle states: one cell per process and element, each inferred from files and Git tags of the project repository.
Used by the life-cycle page (rolled up per process) and by the module page (the row of the module).

No work product records its own state (WI-050 D9); the state of a work product is inferred by these rules, in order:
  released   a Git tag of the work product's kind holds its files as they are read (methodology §5 release approval,
             architecture-definition §8: each release has a Git tag)
  approved   no such tag; every file's header comment records its approval at a gate
  candidate  the files exist; neither of the above (also: a requirement-graph header says status draft)
  none       no file of this process for this element
  na         the process is not of this element's level (methodology §1)
Tag kinds: ELI eli-opscon-v*; level 1 sya-level1-v*; device model sya-part-<type>-v*; thread and its module
specifications sya-<thread>-v*. planned (RUV): the unit test plan exists, no testbench and no result: a plan is not verification.
decision (SWR): no driver requirements, by a project decision (presentation file decisions.driver_requirements: the module specification is the driver interface).
A process rolls up to the lowest state among its work products that exist.
"""
import re
import subprocess

from common import THREAD, APP, pres, git

DEC = pres('decisions', 'driver_requirements')   # the decision that covers the SWR of a PS driver, if any

STATE_LABEL = {'none': 'no work product', 'candidate': 'work product exists, candidate',
               'approved': 'approved', 'released': 'released', 'ots': 'off-the-shelf: not developed',
               'planned': 'test plan only, no results', 'decision': f'covered by decision {DEC}',
               'na': 'not a process of this element', 'legacy': 'earlier specification: the model implements an earlier one'}
STATE_WORD = {'na': 'not this element', 'ots': 'off the shelf', 'none': 'no work product', 'candidate': 'candidate', 'approved': 'approved', 'released': 'released',
              'planned': 'planned', 'decision': 'by decision',
              'legacy': 'earlier specification'}
ORDER = ['candidate', 'approved', 'released']          # lowest first
DONE = tuple(ORDER)
HAVE = ('planned',) + DONE                              # a plan is a work product, but not a done one (RUV only)
BASE_PATH = 'arch/model'                                # the architecture: commits here after a release tag age it
APPROVAL = re.compile(r'approved at the [\w -]+ gate|approved by the architect', re.I)


def legacy_issue(D, m):
    """WI-050 iteration 2: the open issue of syr/issues.md that names model/<m>/ as implementing an earlier
    specification, or None. The golden model then has the state `legacy` (earlier specification): the files exist, they
    are not a model of the specification as it stands. A closed issue does not hold it."""
    rx = re.compile(rf'model/{re.escape(m)}/`?[^|]{{0,60}}?implements (?:the |an? )?earlier', re.I)
    for i in D.issues.values():
        if i['file'] == 'syr/issues.md' and i['status'].lower().startswith('open') and rx.search(i['question']):
            return i
    return None


def cell(state, label='', basis='', href='', note=''):
    return {'state': state, 'label': label, 'basis': basis, 'href': href, 'note': note}


def lowest(states):
    done = [s for s in states if s in HAVE]
    return min(done, key=HAVE.index) if done else 'none'


# ----------------------------------------------------------------------------- the rules

_tag_cache = {}


def _ok(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True).returncode == 0


def tag_holding(D, paths, pattern):
    """The newest tag matching `pattern` at which every path exists and equals the working tree; '' if none."""
    key = (tuple(paths), pattern)
    if key not in _tag_cache:
        hit = ''
        for t in git(D.sfu, 'tag', '-l', pattern, '--sort=-v:refname').split():
            if all(_ok(D.sfu, 'cat-file', '-e', f'{t}:{p}') for p in paths) and _ok(D.sfu, 'diff', '--quiet', t, '--', *paths):
                hit = t
                break
        _tag_cache[key] = hit
    return _tag_cache[key]


_base_cache = {}


def commits_since(D, tag):
    """Commits since `tag` that changed the architecture model (BASE_PATH) in the project repository."""
    if tag not in _base_cache:
        _base_cache[tag] = int(git(D.sfu, 'rev-list', '--count', f'{tag}..HEAD', '--', BASE_PATH) or 0)
    return _base_cache[tag]


def with_baseline(D, c):
    """Mark a cell that rests on a release tag after which the architecture changed."""
    if c.get('tag'):
        n = commits_since(D, c['tag'])
        if n:
            c['base'] = (c['tag'], n)
    return c


def header_approval(D, path):
    """The approval line of a file's leading comment block, or ''. 'not approved' counts as no approval."""
    p = D.sfu / path
    if not p.is_file():
        return ''
    head = []
    for line in p.read_text(encoding='utf-8').splitlines():
        if not line.startswith('#'):
            break
        head.append(line.lstrip('# ').strip())
    if any('not approved' in h.lower() for h in head):
        return ''
    hits = [h[APPROVAL.search(h).start():] for h in head if APPROVAL.search(h)]
    return hits[-1] if hits else ''


def changed(D, paths):
    return git(D.sfu, 'log', '-1', '--format=%cs', '--', *paths)


def wp(D, paths, pattern=None, label='', href='', note='', what=None):
    """The state of one work product made of `paths`, by the rules of this module."""
    what = what or ', '.join(paths)
    if not all((D.sfu / p).exists() for p in paths):
        return cell('none', '', f'no {what} in {D.sfu.name}', href, note)
    day = changed(D, paths)
    t = tag_holding(D, paths, pattern) if pattern else ''
    if t:
        c = cell('released', label, f'{what}: as at tag {t} (last change {day})', href, note)
        c['tag'] = t
        return c
    appr = [header_approval(D, p) for p in paths]
    if all(appr):
        return cell('approved', label, f'{what}: header: {appr[-1][:80]}; no release tag (last change {day})', href, note)
    why = f'no tag {pattern} holds it as it is' if pattern else 'no release tag of this kind'
    earlier = git(D.sfu, 'tag', '-l', pattern, '--sort=-v:refname').split()[:1] if pattern else []
    why += f' (earlier release: tag {earlier[0]})' if earlier else ''
    return cell('candidate', label, f'{what}: {why}; no approval in its header (last change {day})', href, note)


# ----------------------------------------------------------------------------- rows x processes

def lifecycle(D, L):
    """Rows (the system, the developed PL modules and PS components of system architecture) x processes in life-cycle order."""
    cols = [{'code': c, 'group': g, **D.processes.get(c, {'name': c, 'level': ''})} for c, g in D.order]
    level = {c['code']: c['level'] for c in cols}
    src = L.src
    rows = []
    thread_pat = f'sya-{THREAD}-v*'
    released_mods = set(re.findall(r'modules/([a-z_]+)/spec\.yaml', D.release_readme))

    def blank(lvl_ok):
        return {c['code']: (cell('none', '', f'no file of this process in {D.sfu.name}') if level[c['code']] in lvl_ok
                            else cell('na', '', f'{c["code"]} is a {level[c["code"]]}-level process (methodology.md §1)'))
                for c in cols}

    # --- level 1 of the whole system: one work product (the system file and the element files)
    l1 = wp(D, [D.l1_file, D.l1_dir], 'sya-level1-v*', 'system architecture', src + D.l1_file, what=f'{D.l1_file} and {D.l1_dir}/')
    l1['name'] = f'system architecture · {len(D.l1_elements)} elements'

    # --- the system
    sysc = blank(('system',))
    n_ops = len((D.opscon or {}).get('scenarios') or [])
    sysc['ELI'] = wp(D, [D.opscon_file], 'eli-opscon-v*', f'{n_ops} scenarios', src + D.opscon_file)
    ctx = wp(D, [D.tree_file], None, 'context', src + D.tree_file)
    ctx['name'] = 'system context and product tree'
    areas = wp(D, [D.cfg['areas']], None, 'areas', src + D.cfg['areas'])
    areas['name'] = 'functional areas'
    gst = sorted({v or '?' for v in D.graph_status.values()})
    gfiles = list(D.graph_status)
    gstate = 'approved' if gst == ['approved'] else ('candidate' if gfiles else 'none')
    graph = cell(gstate, 'graph', f'syr/graph/*.yaml ({len(gfiles)} files): header status {", ".join(gst)} '
                 f'(last change {changed(D, gfiles)})', L.req_page + '#top')
    graph['name'] = 'requirement graph'
    sysc['SYR'] = cell(lowest([ctx['state'], areas['state'], graph['state']]),
                       'graph in draft' if gstate == 'candidate' else '',
                       '; '.join(p['basis'] for p in (ctx, areas, graph)), L.req_page + '#top')
    sysc['SYR']['parts'] = [ctx, areas, graph]
    thread = wp(D, [D.thread_file], thread_pat, 'thread', src + D.thread_file)
    thread['name'] = f'thread {THREAD}'
    devices = []
    for p, path in D.parts.items():
        c = wp(D, [path], f'sya-part-{p}-v*', p, src + path)
        c['name'] = f'device model {p}'
        devices.append(c)
    sysc['SYA'] = cell(lowest([l1['state'], thread['state']] + [d['state'] for d in devices]), '',
                       f'{l1["basis"]}; {thread["basis"]}; {len(devices)} device models in arch/model/parts/',
                       L.sys_page + '#top')
    sysc['SYA']['groups'] = [('system architecture', [l1]), ('device models', devices), (f'thread', [thread])]
    rows.append({'id': 'system', 'name': D.name(D.soi) if D.soi in D.ptree else 'The system',
                 'group': 'System', 'cells': sysc, 'href': L.sys_page})

    def href_of(e):
        if e in D.specs:
            return L.module_href(e)
        if e in D.elements:                         # the system explorer shows the released thread only
            return L.sys_page + '#' + e
        return ''

    def el_cell(eid):
        return wp(D, [f'{D.l1_dir}/{eid}.yaml'], 'sya-level1-v*', 'element', href_of(eid) or l1['href'])

    def pl_row(e):
        m = e['id']
        c = blank(('PL',))
        c['SYA'] = el_cell(m)
        c['GMA'] = wp(D, [f'model/{m}'], None, 'refmodel', src + f'model/{m}/', what=f'model/{m}/ (Python reference model)')
        lg = legacy_issue(D, m)                     # WI-050 iteration 2: an earlier specification is not a done model
        if lg and c['GMA']['state'] != 'none':
            c['GMA'] = cell('legacy', '', f'model/{m}/ implements an earlier specification, named by {lg["id"]} '
                            f'({lg["status"]}) in {lg["file"]}', src + f'model/{m}/', f'{lg["id"]}: earlier specification')
        d = f'arch/modules/{m}'
        pat = thread_pat if m in released_mods else None
        if (D.sfu / d / 'spec.yaml').exists():
            nreq = sum(1 for s in D.specmd.get(m, []) for r in s['rows']
                       if re.match(rf"{D.specs[m].get('key_prefix', '')}-R\d+$", r.get('Key', '')))
            c['PLR'] = with_baseline(D, wp(D, [d], pat, f'{nreq} reqs', L.module_href(m, 'requirements'), what=f'{d}/ (spec.md §Requirements)'))
            c['PLA'] = with_baseline(D, wp(D, [d], pat, 'spec · regs', L.module_href(m, 'spec'), what=f'{d}/ (spec.md, spec.yaml, regs/)'))
        else:
            c['PLR'] = cell('none', '', f'no {d}/spec.md')
            c['PLA'] = cell('none', '', f'no {d}/spec.yaml')
        c['PLM'] = cell('none', '', f'no micro-architecture file in {d}/', L.module_href(m, 'uarch') if m in D.specs else '')
        c['RTL'] = (wp(D, [f'rtl/{m}'], None, 'RTL') if (D.sfu / 'rtl' / m).exists() else
                    cell('none', '', f'no rtl/{m}/ in {D.sfu.name} (the legacy RTL under reference/ is not a work product)'))
        tp = f'{d}/testplan.yaml'
        if (D.sfu / tp).exists():
            ntp = len((D.tests.get(m) or {}).get('testpoints') or [])
            c['RUV'] = wp(D, [tp], pat, f'plan · {ntp} tp', L.module_href(m, 'verification'),
                          'unit test plan only: no testbench, no results', what=f'{tp} ({ntp} testpoints)')
            c['RUV']['state'] = 'planned'            # a test plan is not verification: no testbench, no result
            with_baseline(D, c['RUV'])
        else:
            c['RUV'] = cell('none', '', f'no {tp}')
        return c

    def ps_row(e):
        eid = e['id']
        c = blank(('PS',))
        c['SYA'] = el_cell(eid)
        mod = eid[:-4] if eid.endswith('_drv') else None
        if mod:
            c['SWR'] = (cell('decision', '', f'no driver requirements: the module specification is the driver interface ({DEC})')
                        if DEC else cell('none', '', 'no driver requirements'))
        meths = ((D.l1_elements.get(mod) or {}).get('methods') or []) if mod else []
        if meths:
            c['SWA'] = wp(D, [f'{D.l1_dir}/{mod}.yaml'], 'sya-level1-v*', f'{len(meths)} methods',
                          L.module_href(mod, 'methods') if mod in D.specs else src + f'{D.l1_dir}/{mod}.yaml',
                          what=f'{D.l1_dir}/{mod}.yaml methods ({len(meths)})')
        elif eid == APP and D.l1:
            nf, ns = len(D.l1.get('flows') or []), len(D.l1.get('subfunctions') or [])
            c['SWA'] = wp(D, [D.l1_file], 'sya-level1-v*', f'{nf} flows', src + D.l1_file,
                          what=f'{D.l1_file} flows ({nf}) and subfunctions ({ns})')
        elif mod:
            c['SWA'] = cell('none', '', f'no driver methods in {D.l1_dir}/{mod}.yaml')
        return c

    for gname, kind, fn in (('PL modules', 'pl-module', pl_row), ('PS software', 'ps-component', ps_row)):
        els = [e for e in D.l1_elements.values() if e.get('kind') == kind and e.get('origin') == 'developed']
        els.sort(key=lambda e: (0 if (e['id'] in D.specs or e['id'][:-4] in D.specs or e['id'] == APP) else 1, e['id']))
        for e in els:
            rows.append({'id': e['id'], 'name': e.get('name', e['id']), 'group': gname, 'origin': e.get('origin'),
                         'cells': fn(e), 'href': href_of(e['id'])})

    # GMA on the system row: the reference models of the developed PL modules
    g = [r['cells']['GMA'] for r in rows if r['group'] == 'PL modules']
    have = [x for x in g if x['state'] != 'none']
    sysc['GMA'] = cell(lowest(x['state'] for x in g), '',
                       f'model/<module>/ for {len(have)} of {len(g)} developed PL modules of system architecture'
                       + (f'; {have[0]["basis"].split(": ", 1)[1]}' if have else ''), src + 'model/README.md')

    # system row: roll-up of the element rows for the PL and PS processes
    for col in cols:
        code = col['code']
        if level[code] not in ('PL', 'PS'):
            continue
        el = [r for r in rows[1:] if r['cells'][code]['state'] not in ('na', 'ots')]
        if not el:
            continue
        done = [r for r in el if r['cells'][code]['state'] in HAVE]
        sysc[code] = cell(lowest(r['cells'][code]['state'] for r in done), f'{len(done)}/{len(el)}',
                          f'{len(done)} of {len(el)} developed {"PL modules" if level[code] == "PL" else "PS components"} '
                          'of system architecture have a work product of this process')
        sysc[code]['frac'] = (len(done), len(el))
    return cols, rows
