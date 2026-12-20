"""The one reader of a project's work products (the project repository): every page kind takes what it needs from a Project.

Product tree, thread model, scenarios, module specifications (spec.yaml, spec.md, regs, test plan), the requirement
graph, the issue tables, recovery cases and the methodology table are read here once. A page kind derives its own
views from these; nothing is typed in by hand.
"""
import re
from collections import OrderedDict
from pathlib import Path

import yaml

from common import THREAD, MODULE, git, load


class Area:
    """One functional area: a file of syr/graph/ (syr/config.yaml graph.areas)."""

    def __init__(self, aid, path, doc):
        self.id, self.path, self.doc = aid, path, doc
        self.header = doc.get('header') or {}
        self.rows = doc.get('rows') or []
        # a draft area is a candidate in the vocabulary of the pages
        self.status = 'candidate' if self.header.get('status') == 'draft' else (self.header.get('status') or '')

    def row_status(self, row):
        return 'rejected' if row.get('status') == 'rejected' else self.status

    def walk(self):
        """Every requirement of the area in file order: (kind, raw, row, parent id, depth). A stated requirement
        comes first, then its subrequirements (depth first), then its reworded subrequirements."""
        for r in self.rows:
            yield 'stated', r, r, None, 0
            yield from self._subs(r.get('subrequirements'), r, r['id'], 1)
            for w in r.get('reworded_subrequirements') or []:
                yield 'reworded', w, r, r['id'], 1

    def _subs(self, subs, row, parent, depth):
        for s in subs or []:
            yield 'sub', s, row, parent, depth
            yield from self._subs(s.get('subrequirements'), row, s['id'], depth + 1)


class Project:
    def __init__(self, sfu, methodology=None, thread=None, module=None):
        import common
        if not common.PRES:
            common.configure(sfu)
        self.sfu = Path(sfu)
        # the repository's name on the pages: the presentation file, else the folder (a clone's folder name varies)
        self.repo = (common.PRES.get('project') or {}).get('repository') or self.sfu.resolve().name
        self.thread, self.module = thread or common.THREAD, module or common.MODULE
        thread, module = self.thread, self.module
        s = self.sfu
        self.cfg = load(s / 'syr/config.yaml')
        self.cfg_raw = (s / 'syr/config.yaml').read_text(encoding='utf-8')
        self.tree_file = self.cfg['tree']
        self.tree = load(s / self.tree_file)
        self.methodology_path = Path(methodology) if methodology else s.parent / 'soc-fpga-engineering/methodology.md'
        self._git()
        # the thread model and its scenarios: from the working tree if the files exist, otherwise as released (Git tag);
        # since level 1 (2026-12-19) arch/model/<thread>.yaml and arch/scenarios/<thread>.yaml are gone from HEAD
        self.model_raw, self.model_file = self._thread_text(f'arch/model/{thread}.yaml')
        self.model = yaml.safe_load(self.model_raw)
        scen_raw, self.scen_file = self._thread_text(f'arch/scenarios/{thread}.yaml')
        self.scen = yaml.safe_load(scen_raw)
        # the product tree the thread model agrees with: the released one when the model is read from its tag
        # (RUN-030 took D3PFVL and 4UZ3RM, parents of thread elements, off the first level)
        if self.model_file.endswith(f'@ {self.release_tag}'):
            self.thread_tree = yaml.safe_load(git(s, 'show', f'{self.release_tag}:{self.tree_file}'))
            self.thread_tree_file = f'{self.tree_file} @ {self.release_tag}'
        else:
            self.thread_tree, self.thread_tree_file = self.tree, self.tree_file
        self.release_dir = s / f'arch/release/{thread}-v1'
        rd = self.release_dir / 'README.md'
        self.release_readme = (rd.read_text(encoding='utf-8') if rd.exists()
                               else git(s, 'show', f'{self.release_tag}:arch/release/{thread}-v1/README.md'))
        self._methodology()
        self._modules()
        self._model()
        self._graph()
        self._requirements()
        self._issues()
        self._recovery()
        self._current()
        layer = s / '.projections/layers/01-system-context.json'
        self.layer_same = None
        if layer.exists():
            import json
            self.layer_same = json.loads(layer.read_text(encoding='utf-8')).get('items') == self.tree['items']

    # ------------------------------------------------------------------ revision of the work products
    def _git(self):
        s = self.sfu
        self.rev = git(s, 'log', '-1', '--format=%H')
        self.rev_short = self.rev[:7]
        self.rev_date = git(s, 'log', '-1', '--format=%cI')
        self.rev_subject = git(s, 'log', '-1', '--format=%s')
        self.dirty = [l for l in git(s, 'status', '--porcelain').splitlines() if l.strip()]
        self.tags = git(s, 'tag').split()
        tag = f'sya-{self.thread}-v1'
        self.release_tag = tag if tag in self.tags else None
        self.release_tag_rev = git(s, 'rev-list', '-n', '1', self.release_tag)[:7] if self.release_tag else ''
        self.since_release = {}
        if self.release_tag:
            for m in ('arch/model', 'arch/scenarios', f'arch/modules/{self.module}'):
                self.since_release[m] = git(s, 'diff', '--name-only', self.release_tag, 'HEAD', '--', m).split()

    def _thread_text(self, rel):
        """(text, label) of a thread file: the working tree, else the release tag (`git show <tag>:<path>`)."""
        p = self.sfu / rel
        if p.exists():
            return p.read_text(encoding='utf-8'), rel
        if not self.release_tag:
            raise FileNotFoundError(f'{rel}: not in the working tree and no tag sya-{self.thread}-v1')
        return git(self.sfu, 'show', f'{self.release_tag}:{rel}'), f'{rel} @ {self.release_tag}'

    # ------------------------------------------------------------------ methodology §1 table and §2 life-cycle order
    def _methodology(self):
        text = self.methodology_path.read_text(encoding='utf-8')
        self.processes = OrderedDict()
        for line in text.splitlines():
            m = re.match(r'^\| `([A-Z]{3})` \| ([^|]+)\| ([^|]+)\|', line)
            if m:
                cells = [c.strip() for c in line.strip().strip('|').split('|')]
                self.processes[m.group(1)] = {'code': m.group(1), 'name': cells[1], 'level': cells[2],
                                              'purpose': cells[4], 'outputs': cells[5]}
        block = text.split('```plantuml', 1)[1].split('```', 1)[0]
        self.order = []
        group = None
        for line in block.splitlines():
            g = re.search(r'partition "([^"]+)"', line)
            if g:
                group = g.group(1)
            c = re.search(r'\*\*([A-Z]{3})\*\*', line)
            if c and c.group(1) not in [o for o, _ in self.order]:
                self.order.append((c.group(1), group))

    # ------------------------------------------------------------------ module specifications
    def _modules(self):
        self.specs, self.tests, self.regs, self.specmd = {}, {}, {}, {}
        self.key_basis = {}          # statement key of spec.md -> (module, the identifiers its basis names)
        for d in sorted((self.sfu / 'arch/modules').iterdir()):
            if not (d / 'spec.yaml').exists():
                continue
            m = d.name
            self.specs[m] = load(d / 'spec.yaml')
            self.tests[m] = load(d / 'testplan.yaml') if (d / 'testplan.yaml').exists() else None
            rp = d / 'regs' / f'{m}.yaml'
            self.regs[m] = load(rp) if rp.exists() else None
            self.specmd[m] = parse_spec_md(d / 'spec.md') if (d / 'spec.md').exists() else []
            if (d / 'spec.md').exists():
                for line in (d / 'spec.md').read_text(encoding='utf-8').splitlines():
                    if not line.startswith('|'):
                        continue
                    c = [x.strip() for x in line.strip().strip('|').split('|')]
                    if len(c) >= 3 and c[0] != 'Key' and re.match(r'^[A-Z]+-[A-Z0-9]+$', c[0]):
                        self.key_basis[c[0]] = (m, [t for t in re.split(r'[,\s]+', c[-1].replace('`', '')) if t])
        self.modules = list(self.specs)
        # every key of every module: statement keys, decisions, testpoints
        self.keys = {}
        for m in self.specs:
            for sec in self.specmd[m]:
                for r in sec['rows']:
                    if r.get('Key'):
                        self.keys[r['Key']] = (m, sec['title'])
            for d in self.specs[m].get('decisions') or []:
                self.keys[d['id']] = (m, 'Decisions')
            for t in (self.tests[m] or {}).get('testpoints') or []:
                self.keys[t['id']] = (m, 'Verification')

    # ------------------------------------------------------------------ thread model, scenarios, product tree
    def _model(self):
        md = self.model
        self.elements = OrderedDict((e['id'], e) for e in md['elements'])
        self.ifaces = OrderedDict((i['id'], i) for i in md['interfaces'])
        self.clocks = OrderedDict((c['id'], c) for c in md['clocks'])
        self.resets = OrderedDict((r['id'], r) for r in md['resets'])
        self.methods = OrderedDict((m['id'], m) for m in md['methods'])
        self.sd = OrderedDict((d['id'], d) for d in md['decisions'])
        self.allocs = md['allocations']
        # interface groups from the section comments of the model file ("# --- Datapath, DL ---")
        self.if_group = {}
        group = ''
        in_if = False
        for line in self.model_raw.splitlines():
            if line.startswith('interfaces:'):
                in_if = True
                continue
            if in_if and re.match(r'^[a-z]+:', line):
                break
            g = re.match(r'^# --- (.*) ---', line)
            if g:
                group = g.group(1)
            i = re.match(r'^- id: (\S+)', line)
            if in_if and i:
                self.if_group[i.group(1)] = group
        self.scenarios = OrderedDict((s['id'], s) for s in self.scen['scenarios'])
        self.ptree = {i['id']: i for i in self.tree['items']}
        self.soi = next((i['id'] for i in self.tree['items'] if i.get('soi')), None)

    def if_kind(self, iid):
        g = self.if_group.get(iid, '')
        if g.startswith('Datapath') or g == 'RF':
            return 'stream'
        if 'PS-PL control' in g or 'Clock-device' in g:
            return 'ctl'
        if 'application to drivers' in g:
            return 'call'
        if 'PL control signals' in g:
            return 'sig'
        return 'ext'

    # driver element of a PL module (from the PS-PL control interfaces)
    def driver_of(self, el):
        for i in self.ifaces.values():
            if el in i['ends'] and self.if_kind(i['id']) == 'ctl':
                other = [e for e in i['ends'] if e != el][0]
                if other in self.elements and self.elements[other]['kind'] == 'ps-component':
                    return other
        return None

    def name(self, eid):
        if eid in self.elements:
            return self.elements[eid]['name']
        if eid in self.ptree:
            return self.ptree[eid]['name']
        return eid

    # ------------------------------------------------------------------ requirement graph
    def _graph(self):
        self.area_defs = {a['id']: a for a in load(self.sfu / self.cfg['areas'])['areas']}
        self.graph = OrderedDict((aid, Area(aid, path, load(self.sfu / path)))
                                 for aid, path in self.cfg['graph']['areas'].items())
        pp = self.cfg['graph'].get('parameters')
        self.parameters_file = pp
        self.parameters = []
        if pp:
            d = load(self.sfu / pp)
            items = d.get('parameters') if isinstance(d, dict) else d
            if isinstance(d, dict) and items is None:
                items = next((v for v in d.values() if isinstance(v, list)), [])
            self.parameters = [p for p in items or [] if isinstance(p, dict) and p.get('id')]
        self.passages = {p['id']: p for p in load(self.sfu / self.cfg['adopt']['passages'])['passages']}

    def _requirements(self):
        """Identifier -> one record for every item of the requirement graph and every parameter."""
        self.req = OrderedDict()
        self.sid2id = {}
        self.area_counts = OrderedDict()       # area -> (stated, subrequirements, file)
        self.graph_status = {a.path: a.header.get('status') for a in self.graph.values()}
        for a in self.graph.values():
            stated = subs = 0
            for kind, raw, row, parent, depth in a.walk():
                status = a.row_status(row) if kind == 'stated' else a.status
                when = raw.get('when')
                self.req[raw['id']] = {
                    'id': raw['id'], 'kind': kind, 'sid': row.get('sid') or '', 'row': row['id'], 'area': a.id,
                    'text': raw.get('text') or '', 'row_text': row.get('text'),
                    'text_w': raw.get('text') or (f'when {when}' if when else ''),
                    'status': status, 'file': a.path}
                if kind == 'stated':
                    stated += 1
                    if row.get('sid'):
                        self.sid2id[row['sid']] = row['id']
                else:
                    subs += 1
            self.area_counts[a.id] = (stated, subs, a.path)
        for p in self.parameters:
            val = ' '.join(str(p.get(k) or '') for k in ('value', 'unit')).strip()
            self.req[p['id']] = {'id': p['id'], 'kind': 'parameter', 'sid': '', 'row': p['id'], 'area': 'parameters',
                                 'text': f"{p.get('name', '')}: {val}".strip(': '), 'row_text': p.get('name'),
                                 'text_w': f"{p.get('name', '')}: {val}".strip(': '), 'status': 'candidate',
                                 'file': self.parameters_file}

    # ------------------------------------------------------------------ issue tables (syr/config.yaml issues.files)
    def _issues(self):
        self.issues = OrderedDict()
        for spec in self.cfg['issues']['files']:
            path = spec['path']
            p = self.sfu / path
            if not p.exists():
                continue
            ncols = len(spec['columns'])
            for line in p.read_text(encoding='utf-8').splitlines():
                if not line.startswith('| ISS-'):
                    continue
                cells = [c.strip() for c in line.replace('\\|', '¦').strip().strip('|').split('|')]
                tail = 4 if ncols == 6 else 3
                rec = {'id': cells[0], 'num': int(cells[0][4:]), 'file': path, 'line': line,
                       'answer': cells[-1].replace('¦', '|'), 'status': cells[-2], 'owner': cells[-3],
                       'raised': cells[-4] if ncols == 6 else '',
                       'question': '|'.join(cells[1:len(cells) - tail]).replace('¦', '|')}
                self.issues.setdefault(rec['id'], rec)   # syr/issues.md (listed first) wins over the earlier copy
        self.release_issues = set(re.findall(r'ISS-\d+', self.release_readme))

    def _current(self):
        """The work products of today that the life-cycle page reads: the operational concept (ELI), level 1 of the
        whole system and its element files, the device models, the thread file, the Python reference models."""
        s = self.sfu
        self.opscon_file = 'eli/opscon.yaml'
        self.opscon = load(s / self.opscon_file) if (s / self.opscon_file).exists() else None
        self.l1_file, self.l1_dir = 'arch/model/system.yaml', 'arch/model/elements'
        self.l1 = load(s / self.l1_file) if (s / self.l1_file).exists() else None
        self.l1_elements = OrderedDict()
        if (s / self.l1_dir).is_dir():
            for f in sorted((s / self.l1_dir).glob('*.yaml')):
                e = load(f)
                if isinstance(e, dict) and e.get('id'):
                    self.l1_elements[e['id']] = e
        self.parts = OrderedDict((f.stem, f'arch/model/parts/{f.name}')
                                 for f in sorted((s / 'arch/model/parts').glob('*.yaml')))
        self.thread_file = f'arch/threads/{self.thread}.yaml'
        self.thread_doc = load(s / self.thread_file) if (s / self.thread_file).exists() else None
        self.refmodels = sorted(d.name for d in (s / 'model').iterdir()
                                if d.is_dir() and (d / f'{d.name}.py').exists()) if (s / 'model').is_dir() else []
        self.newest_tag = next((t for t in git(s, 'for-each-ref', '--sort=-creatordate', '--format=%(refname:short)',
                                               'refs/tags').split() if not t.startswith(('archive/', 'wi-', 'pre-'))), '')
        self.newest_tag_date = (git(s, 'for-each-ref', '--format=%(creatordate:short)', f'refs/tags/{self.newest_tag}').strip()
                                if self.newest_tag else '')

    # ------------------------------------------------------------------ latest releases (WI-050 A1.2)
    RELEASE_WORDS = re.compile(r'\b(approved|released|candidate|provisional|rejected)\b', re.I)

    def latest_release(self, name):
        """The latest release tag `sya-<name>-v<N>` (highest N) of a thread or of `level1`, as the tags and the release
        README hold it: tag, version, commit, tag message, the state word of the tag message (None when it names
        none), the release README `arch/release/<name>-v<N>/README.md` at the tag and its title. None without a tag."""
        rx = re.compile(rf'^sya-{re.escape(name)}-v(\d+)$')
        found = [(int(m.group(1)), t) for t in self.tags for m in [rx.match(t)] if m]
        if not found:
            return None
        n, tag = max(found)
        msg = git(self.sfu, 'tag', '-l', '--format=%(contents)', tag).strip()
        w = self.RELEASE_WORDS.search(msg)
        readme = f'arch/release/{name}-v{n}/README.md'
        text = git(self.sfu, 'show', f'{tag}:{readme}')
        title = next((l[2:].strip() for l in text.splitlines() if l.startswith('# ')), '')
        return {'name': name, 'tag': tag, 'v': f'v{n}', 'rev': git(self.sfu, 'rev-list', '-n', '1', tag)[:7],
                'message': msg, 'state': w.group(1).lower() if w else None,
                'readme': readme if text else None, 'title': title}

    def latest_releases(self):
        """Level 1 and each thread of arch/threads/: its latest release (None when no tag)."""
        names = ['level1'] + sorted(p.stem for p in (self.sfu / 'arch/threads').glob('*.yaml'))
        return OrderedDict((x, self.latest_release(x)) for x in names)

    def _recovery(self):
        self.rc = {}
        for p in sorted((self.sfu / 'arch/recovery').glob('*.yaml')):
            for m in re.finditer(r'id: (RC-\d+)', p.read_text(encoding='utf-8')):
                self.rc.setdefault(m.group(1), p.name)


def parse_spec_md(path):
    sections, cur = [], None
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('## '):
            cur = {'title': line[3:].strip(), 'rows': [], 'text': [], 'header': None}
            sections.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith('|'):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if cells[0] == 'Key':
                cur['header'] = cells
            elif set(cells[0]) <= set('-: '):
                continue
            elif cur['header']:
                cur['rows'].append(dict(zip(cur['header'], cells)))
        elif line.strip():
            cur['text'].append(line.strip())
    return sections

