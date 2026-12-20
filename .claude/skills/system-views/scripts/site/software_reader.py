#!/usr/bin/env python3
"""WI-050 S1: reader of the software page. The procedures of the PS software into one data file.

usage: python3 software_reader.py --project <the project repository> [--out ../software-data]

Reads (through loader.Project where it already reads a file): arch/model/system.yaml (flows, subfunctions, decisions),
eli/opscon.yaml (actors, scenarios), arch/model/elements/*.yaml (names; interface method lists), syr/context product
tree (names), arch/modules/<m>/spec.yaml (methods) and arch/modules/<m>/regs/<m>.yaml (registers, as module.py reads them).

Every value is {"v": value, "src": "<file>#<key path>"}; a value taken from part of a source text also has
"how": "quote" (v is a verbatim part of the source text); a fact the source does not hold is
{"v": null, "state": "not stated", "src": "<file>#<key path where it would be>"} and has a finding in findings.md.
Writes software.json and findings.md; nothing is typed in by hand.
"""
import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from common import load           # noqa: E402
from loader import Project       # noqa: E402

SYS, OPS = 'arch/model/system.yaml', 'eli/opscon.yaml'
NS = 'not stated'


def V(v, src, how=None):
    d = {'v': v, 'src': src}
    if how:
        d['how'] = how
    return d


class Reader:
    def __init__(self, D):
        self.D = D
        self.findings = []
        self.sys = D.l1
        self.ops = D.opscon
        self.el_file = {eid: f'{D.l1_dir}/{f.name}' for f in sorted((D.sfu / D.l1_dir).glob('*.yaml'))
                        for eid in [f.stem] if eid in D.l1_elements}
        for eid, e in D.l1_elements.items():
            if eid not in self.el_file:
                self.el_file[eid] = next((f'{D.l1_dir}/{f.name}' for f in (D.sfu / D.l1_dir).glob('*.yaml')
                                          if f.stem == eid), f'{D.l1_dir}/?')
        self.tree_idx = {it['id']: i for i, it in enumerate(D.tree['items'])}
        # interface method lists of the element files: method -> (element, file, key)
        self.iface = OrderedDict()
        for eid, e in D.l1_elements.items():
            for i, it in enumerate(e.get('interfaces') or []):
                for j, mname in enumerate(it.get('methods') or []):
                    self.iface.setdefault(mname, []).append((eid, f'{self.el_file[eid]}#interfaces[{i}].methods[{j}]'))
        self.scen = OrderedDict((s['id'], (i, s)) for i, s in enumerate(self.ops['scenarios']))
        self.spec_methods = OrderedDict()           # id -> (module, index, method)
        for m in D.modules:
            for i, mt in enumerate(D.specs[m].get('methods') or []):
                self.spec_methods[mt['id']] = (m, i, mt)
        self.decisions = {d['id'] for d in self.sys.get('decisions') or []}
        self._regs = {}

    def finding(self, file, key, what, owner=None):
        self.findings.append({'file': file, 'key': key, 'what': what, 'owner': owner or self.owner_of(file)})

    def owner_of(self, file):
        """The producer the work product names in its first header comment line (quoted), else not stated."""
        p = self.D.sfu / file.split('#')[0]
        if p.exists():
            for line in p.read_text(encoding='utf-8').splitlines():
                if not line.startswith('#'):
                    break
                t = line.lstrip('# ').strip()
                if t and not t.startswith('yaml-language-server'):
                    return 'header of the file: "' + t + '"'
        return NS

    def ns(self, file, key, what):
        self.finding(file, key, what)
        return {'v': None, 'state': NS, 'src': f'{file}#{key}'}

    # ------------------------------------------------------------------ names
    def name(self, eid):
        D = self.D
        if eid in D.l1_elements and D.l1_elements[eid].get('name'):
            return V(D.l1_elements[eid]['name'], f'{self.el_file[eid]}#name')
        if eid in D.ptree and D.ptree[eid].get('name'):
            return V(D.ptree[eid]['name'], f'{D.tree_file}#items[{self.tree_idx[eid]}].name')
        return self.ns(D.l1_dir, f'{eid}.name', f'no name for "{eid}" in the element files or the product tree')

    def party(self, eid, src):
        return {'id': V(eid, src), 'name': self.name(eid)}

    # ------------------------------------------------------------------ anchors
    def anchor(self, a, src):
        D = self.D
        if a in D.req:
            kind = 'requirement'
        elif a in D.issues:
            kind = 'issue'
        elif a in D.rc:
            kind = 'recovery case'
        elif a in self.decisions:
            kind = 'decision'
        elif a in D.keys:
            kind = 'module key (' + D.keys[a][1] + ')'
        elif a in self.spec_methods:
            kind = 'method'
        elif '/' in str(a):
            kind = 'file reference'
        else:
            kind = 'not resolved'
            self.finding(src.split('#')[0], src.split('#')[1], f'anchor "{a}" is no requirement, issue, recovery case '
                         'or decision of the work products read')
        return {'target': V(a, src), 'kind': kind}

    # ------------------------------------------------------------------ steps
    def steps(self, steps, base, calls, invokes, path=''):
        out = []
        for i, st in enumerate(steps or []):
            k = f'{base}[{i}]'
            no = f'{path}{i + 1}'
            s = OrderedDict(number=no, src=f'{SYS}#{k}')
            s['from'] = self.party(st['from'], f'{SYS}#{k}.from') if 'from' in st else None
            s['to'] = self.party(st['to'], f'{SYS}#{k}.to') if 'to' in st else None
            for kind in ('call', 'invoke', 'message', 'reply', 'wait', 'note'):
                if kind in st:
                    s['kind'] = kind
                    s[kind] = V(st[kind], f'{SYS}#{k}.{kind}')
                    break
            else:
                s['kind'] = NS
                self.finding(SYS, k, 'step with no call, invoke, message, reply, wait or note')
            if 'note' in st and s['kind'] != 'note':
                s['note'] = V(st['note'], f'{SYS}#{k}.note')
            if 'call' in st:
                calls.append((st['call'], no))
            if 'invoke' in st:
                invokes.append((st['invoke'], no))
            s['arguments'] = [{'name': V(a, f'{SYS}#{k}.args', 'key'), 'value': V(v, f'{SYS}#{k}.args.{a}')}
                              for a, v in (st.get('args') or {}).items()]
            s['traces'] = [self.anchor(t, f'{SYS}#{k}.traces[{j}]') for j, t in enumerate(st.get('traces') or [])]
            s['alternatives'] = [{'condition': V(a['when'], f'{SYS}#{k}.alt[{j}].when') if 'when' in a
                                  else self.ns(SYS, f'{k}.alt[{j}].when', 'alternative without condition'),
                                  'outcome': self.steps(a.get('steps'), f'{k}.alt[{j}].steps', calls, invokes,
                                                        f'{no}.{chr(97 + j)}.')}
                                 for j, a in enumerate(st.get('alt') or [])]
            out.append(s)
        return out

    # ------------------------------------------------------------------ procedures
    def telemetry(self, raw, key):
        if raw is None:
            return {'code': self.ns(SYS, key, 'no on_call_failure'), 'text': self.ns(SYS, key, 'no on_call_failure')}
        m = re.match(r'^([A-Z][A-Z0-9_]+) in telemetry', raw)
        code = V(m.group(1), f'{SYS}#{key}', 'quote') if m else self.ns(SYS, key, 'no telemetry code in on_call_failure')
        return {'code': code, 'text': V(raw, f'{SYS}#{key}')}

    def procedure(self, kind, idx, f):
        pid = f['scenario'] if kind == 'flows' else f['id']
        k = f'{kind}[{idx}]'
        p = OrderedDict(id=V(pid, f'{SYS}#{k}.' + ('scenario' if kind == 'flows' else 'id')), source_key=f'{SYS}#{k}')
        if kind == 'flows' and pid in self.scen:
            si, sc = self.scen[pid]
            sk = f'scenarios[{si}]'
            bb = lambda key: V(sc[key], f'{OPS}#{sk}.{key}') if sc.get(key) is not None else \
                self.ns(OPS, f'{sk}.{key}', f'{pid}: no {key}')
            p['name'], p['goal_level'], p['trigger'], p['outcome'] = bb('name'), bb('level'), bb('trigger'), bb('outcome')
            p['actor'] = self.party(sc['actor'], f'{OPS}#{sk}.actor') if sc.get('actor') else \
                self.ns(OPS, f'{sk}.actor', f'{pid}: no actor')
            p['preconditions'] = [V(x, f'{OPS}#{sk}.preconditions[{j}]') for j, x in enumerate(sc.get('preconditions') or [])]
        elif kind == 'flows':
            for key in ('name', 'goal_level', 'trigger', 'outcome', 'actor'):
                p[key] = self.ns(OPS, 'scenarios', f'flow {pid} has no scenario in the OpsCon')
            p['preconditions'] = []
        else:
            bb = lambda key: V(f[key], f'{SYS}#{k}.{key}') if f.get(key) is not None else \
                self.ns(SYS, f'{k}.{key}', f'{pid}: no {key}')
            p['name'], p['goal_level'], p['trigger'], p['outcome'] = bb('name'), bb('level'), bb('trigger'), bb('outcome')
            p['goal'] = bb('goal')
            p['actor'] = self.party(f['actor'], f'{SYS}#{k}.actor') if f.get('actor') else \
                self.ns(SYS, f'{k}.actor', f'{pid}: no actor')
            p['preconditions'] = [V(x, f'{SYS}#{k}.preconditions[{j}]') for j, x in enumerate(f.get('preconditions') or [])]
        # parent goal: the OpsCon scenarios that invoke it; for a subfunction of system.yaml, the flows that invoke it
        par = [{'id': V(sid, f'{OPS}#scenarios[{si}].id'), 'name': V(sc['name'], f'{OPS}#scenarios[{si}].name'),
                'level': V(sc['level'], f'{OPS}#scenarios[{si}].level'),
                'invokes': V(pid, f'{OPS}#scenarios[{si}].invokes[{(sc.get("invokes") or []).index(pid)}]')}
               for sid, (si, sc) in self.scen.items() if pid in (sc.get('invokes') or [])]
        p['parent_goals'] = par
        if not par:
            p['parent_goals_state'] = NS
            self.finding(OPS, 'scenarios[*].invokes', f'{pid}: no OpsCon scenario invokes it (parent goal)')
        p['lifelines'] = [self.party(x, f'{SYS}#{k}.lifelines[{j}]') for j, x in enumerate(f.get('lifelines') or [])]
        p['on_call_failure'] = self.telemetry(f.get('on_call_failure'), f'{k}.on_call_failure')
        calls, invokes = [], []
        p['steps'] = self.steps(f.get('steps'), f'{k}.steps', calls, invokes)
        p['invokes'] = [{'procedure': x, 'step': n} for x, n in invokes]
        p['called_methods'] = list(OrderedDict.fromkeys(c for c, _ in calls))
        p['calls'] = [{'method': c, 'step': n} for c, n in calls]
        p['owned_write_methods'] = [mid for mid, (m, i, mt) in self.spec_methods.items()
                                    if mt.get('owner') == pid]
        p['anchors'] = [self.anchor(a, f'{SYS}#{k}.anchors[{j}]') for j, a in enumerate(f.get('anchors') or [])]
        p['satisfies'] = [self.anchor(a, f'{SYS}#{k}.satisfies[{j}]') for j, a in enumerate(f.get('satisfies') or [])]
        p['note'] = V(f['note'], f'{SYS}#{k}.note') if f.get('note') else None
        return pid, p

    # ------------------------------------------------------------------ methods
    def method(self, mid, m, i, mt):
        sp = f'arch/modules/{m}/spec.yaml'
        k = f'methods[{i}]'
        f = lambda key, what: V(mt[key], f'{sp}#{k}.{key}') if mt.get(key) is not None else \
            self.ns(sp, f'{k}.{key}', f'{mid}: no {what}')
        r = OrderedDict(id=V(mid, f'{sp}#{k}.id'), module=V(m, f'{sp}#module'), kind='driver method (spec.yaml)')
        r['purpose'] = f('purpose', 'purpose')
        params, formulas = [], []
        for j, pa in enumerate(mt.get('parameters') or []):
            pk = f'{k}.parameters[{j}]'
            params.append({'name': V(pa['name'], f'{sp}#{pk}.name') if pa.get('name') else self.ns(sp, f'{pk}.name', f'{mid}: parameter without name'),
                           'range': V(pa['range'], f'{sp}#{pk}.range') if pa.get('range') is not None else self.ns(sp, f'{pk}.range', f'{mid}: no range of parameter {pa.get("name")}')})
            for fm in re.finditer(r'writes ([A-Z_]+(?:\.[A-Z_]+)? = [^;]+)', str(pa.get('range') or '')):
                formulas.append(V(fm.group(1).strip(), f'{sp}#{pk}.range', 'quote'))
        r['parameters'] = params
        r['precondition'] = f('precondition', 'precondition')
        r['completion'] = f('completion', 'completion')
        r['idempotent'] = f('idempotent', 'idempotent')
        r['access'] = f('access', 'access (read or write)')
        own = mt.get('owner')
        if own is None:
            if mt.get('access') == 'read':
                r['owner'] = {'v': None, 'state': NS, 'src': f'{sp}#{k}.owner'}     # a read method has no owner
            else:
                r['owner'] = self.ns(sp, f'{k}.owner', f'{mid}: no owner procedure, access ' + str(mt.get('access') or NS))
            r['owner_form'] = NS
        elif own in self.all_procs:
            r['owner'] = V(own, f'{sp}#{k}.owner')
            r['owner_form'] = 'procedure identifier'
        else:
            r['owner'] = V(own, f'{sp}#{k}.owner')
            r['owner_form'] = 'free text'
            self.finding(sp, f'{k}.owner', f'{mid}: owner is free text, not one procedure identifier: "{own}"')
        r['callers'] = [V(c, f'{sp}#{k}.callers[{j}]') for j, c in enumerate(mt.get('callers') or [])]
        r['registers'] = [self.register(m, x, f'{sp}#{k}.registers[{j}]') for j, x in enumerate(mt.get('registers') or [])]
        r['value_formula'] = formulas or [{'v': None, 'state': NS, 'src': f'{sp}#{k}.value_formula'}]
        r['basis'] = [self.anchor(a, f'{sp}#{k}.basis[{j}]') for j, a in enumerate(mt.get('basis') or [])]
        if mt.get('issue'):
            r['issue'] = self.anchor(mt['issue'], f'{sp}#{k}.issue')
        return r

    def reg_files(self, m):
        """The register files of a module: regs/<m>.yaml as loader.py reads it, then the other regs/*.yaml in name
        order (module.py reads only the first; the words of some modules are in regs/<m>_cfg.yaml)."""
        if m not in self._regs:
            d = self.D.sfu / f'arch/modules/{m}/regs'
            out = []
            if self.D.regs.get(m):
                out.append((f'arch/modules/{m}/regs/{m}.yaml', self.D.regs[m]))
            for f in sorted(d.glob('*.yaml')) if d.is_dir() else []:
                if f.name != f'{m}.yaml':
                    out.append((f'arch/modules/{m}/regs/{f.name}', load(f)))
            self._regs[m] = out
        return self._regs[m]

    def register(self, m, ref, src):
        rname, _, fname = ref.partition('.')
        out = {'ref': V(ref, src)}
        for rf, regs in self.reg_files(m):
            blk = (regs or {}).get('block') or {}
            for ri, rg in enumerate(blk.get('registers') or []):
                if rg.get('name') != rname:
                    continue
                rk = f'block.registers[{ri}]'
                out['block'] = V(blk.get('name'), f'{rf}#block.name')
                out['register'] = V(rg['name'], f'{rf}#{rk}.name')
                out['offset'] = V(rg['options']['addressOffset'], f'{rf}#{rk}.options.addressOffset')
                out['register_access'] = V(rg['options'].get('access'), f'{rf}#{rk}.options.access')
                if fname:
                    for fi, fd in enumerate(rg.get('fields') or []):
                        if fd['name'] == fname:
                            fk = f'{rk}.fields[{fi}]'
                            out['field'] = V(fd['name'], f'{rf}#{fk}.name')
                            out['bit_offset'] = V(fd['options']['bitOffset'], f'{rf}#{fk}.options.bitOffset')
                            out['bit_width'] = V(fd['options']['bitWidth'], f'{rf}#{fk}.options.bitWidth')
                            out['field_access'] = V(fd['options'].get('access'), f'{rf}#{fk}.options.access')
                            return out
                    out['field'] = self.ns(rf, f'{rk}.fields', f'field {ref} of {m} not in the register file')
                return out
        out['register'] = self.ns(f'arch/modules/{m}/regs', 'block.registers', f'register {rname} of {m} in no register file of the module')
        return out

    def iface_method(self, mid):
        eid, src = self.iface[mid][0]
        r = OrderedDict(id=V(mid, src), element=self.party(eid, f'{self.el_file[eid]}#id'),
                        kind='interface method (element file; no spec.yaml)')
        for key in ('purpose', 'parameters', 'precondition', 'completion', 'access', 'owner', 'registers', 'value_formula'):
            r[key] = {'v': None, 'state': NS, 'src': f'arch/modules/{mid.split(".")[0]}/spec.yaml#methods[id={mid}].{key}'}
        return r

    # ------------------------------------------------------------------ goal tree
    def goal_tree(self, procs):
        def node(sid, seen):
            si, sc = self.scen[sid]
            n = {'id': V(sid, f'{OPS}#scenarios[{si}].id'), 'name': V(sc['name'], f'{OPS}#scenarios[{si}].name'),
                 'level': V(sc['level'], f'{OPS}#scenarios[{si}].level'), 'procedure': sid in procs, 'children': []}
            for j, c in enumerate(sc.get('invokes') or []):
                if c in self.scen and c not in seen:
                    ch = node(c, seen | {c})
                    ch['edge'] = f'{OPS}#scenarios[{si}].invokes[{j}]'
                    n['children'].append(ch)
                elif c not in self.scen:
                    self.finding(OPS, f'scenarios[{si}].invokes[{j}]', f'{sid} invokes {c}, not a scenario of the OpsCon')
            # subfunctions of system.yaml the flow of this scenario invokes (system.yaml, not the OpsCon)
            for x, step in [(i['procedure'], i['step']) for i in (procs.get(sid) or {}).get('invokes') or []]:
                if x not in self.scen and x in procs:
                    sk = procs[x]['source_key'].split('#')[1]
                    n['children'].append({'id': procs[x]['id'], 'name': procs[x]['name'], 'level': procs[x]['goal_level'],
                                          'procedure': True, 'children': [],
                                          'edge': f'{procs[sid]["source_key"]} step {step} (invoke; system.yaml, not the OpsCon)'})
            return n
        roots = []
        for ai, a in enumerate(self.ops.get('actors') or []):
            roots.append({'actor': self.party(a['id'], f'{OPS}#actors[{ai}].id'),
                          'summary_goals': [dict(node(g, {g}), edge=f'{OPS}#actors[{ai}].summary_goals[{j}]')
                                            for j, g in enumerate(a.get('summary_goals') or []) if g in self.scen]})
        return roots

    # ------------------------------------------------------------------ all
    def read(self):
        D = self.D
        self.all_procs = [f['scenario'] for f in self.sys['flows']] + [s['id'] for s in self.sys['subfunctions']]
        procs = OrderedDict()
        for kind in ('flows', 'subfunctions'):
            for i, f in enumerate(self.sys[kind]):
                pid, p = self.procedure(kind, i, f)
                procs[pid] = p
        methods = OrderedDict((mid, self.method(mid, m, i, mt)) for mid, (m, i, mt) in self.spec_methods.items())
        called = OrderedDict.fromkeys(c for p in procs.values() for c in p['called_methods'])
        iface = OrderedDict()
        unresolved = []
        for c in called:
            if c in methods:
                continue
            if c in self.iface:
                iface[c] = self.iface_method(c)
            else:
                unresolved.append(c)
                self.finding(SYS, 'flows/subfunctions steps', f'call {c} resolves to no method of a spec.yaml or element file')
        noted = set()
        for c in iface:
            mod = c.split('.')[0]
            if mod not in noted:
                noted.add(mod)
                f0, k0 = self.iface[c][0][1].split('#')
                self.finding(f0, k0.rsplit('[', 1)[0],
                             f'no spec.yaml for the methods of {mod} called by the procedures '
                             f'({", ".join(x for x in iface if x.split(".")[0] == mod)}): purpose, parameters, range, owner, '
                             'access, precondition, completion, registers not stated; only listed in this element interface')
        # call matrix: procedures x methods
        owner_of = {mid: (mt['owner']['v'] if mt['owner_form'] == 'procedure identifier' else None, mt['owner_form'])
                    for mid, mt in methods.items()}
        matrix = OrderedDict()
        for pid, p in procs.items():
            row = OrderedDict()
            for c in p['called_methods']:
                steps = [x['step'] for x in p['calls'] if x['method'] == c]
                cell = {'steps': steps}
                if c in methods:
                    acc = methods[c]['access'].get('v')
                    own, form = owner_of[c]
                    cell['access'] = acc if acc else NS
                    cell['owner'] = own == pid
                    if acc == 'write' and form == 'procedure identifier' and own != pid:
                        cell['write_by_non_owner'] = True
                    elif acc == 'write' and form != 'procedure identifier':
                        cell['write_by_non_owner'] = f'not decidable: owner {form}'
                    else:
                        cell['write_by_non_owner'] = False
                else:
                    cell['access'] = NS
                    cell['owner'] = NS
                    cell['write_by_non_owner'] = 'not decidable: method not specified'
                row[c] = cell
            for mid in p['owned_write_methods']:
                row.setdefault(mid, {'steps': [], 'access': methods[mid]['access'].get('v') or NS, 'owner': True,
                                     'write_by_non_owner': False})
            matrix[pid] = row
        for pid, row in matrix.items():
            for c, cell in row.items():
                if cell.get('write_by_non_owner') is True:
                    self.finding(SYS, procs[pid]['source_key'].split('#')[1],
                                 f'{pid} calls write method {c}, owned by {owner_of[c][0]} (one owning procedure per write method)')
        for mid in methods:
            methods[mid]['owner_procedure_calls'] = [pid for pid in procs if mid in matrix[pid] and matrix[pid][mid]['steps']]
        return OrderedDict(
            about=OrderedDict(project=D.sfu.name, revision=D.rev_short, revision_full=D.rev, dirty=bool(D.dirty),
                              reader='WI-050 software_reader.py', value_form='{v, src[, how]} or {v: null, state: not stated, src}'),
            procedures=procs, methods=methods, interface_methods=iface, unresolved_calls=unresolved,
            goal_tree=self.goal_tree(procs), call_matrix=matrix)


def write_findings(path, findings, rev):
    lines = [f'# Findings of the software reader ({rev})', '',
             'A fact the software page needs and the work product does not hold (no inferred fact). Generated by '
             '`software_reader.py`.', '', f'{len(findings)} findings.', '',
             '| # | File | Key | What is missing | Owner of the work product |', '|---|---|---|---|---|']
    for i, f in enumerate(findings, 1):
        cell = lambda s: str(s).replace('|', '\\|')
        lines.append(f'| {i} | `{cell(f["file"])}` | `{cell(f["key"])}` | {cell(f["what"])} | {cell(f["owner"])} |')
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--out', required=True, help='<site>/data')
    a = ap.parse_args()
    run(a.project, a.out)


def run(project, out):
    """Write <out>/software.json and <out>/findings.md from the work products of the project."""
    D = Project(project)
    R = Reader(D)
    data = R.read()
    # de-duplicate findings (a lookup made twice)
    seen, fs = set(), []
    for f in R.findings:
        k = (f['file'], f['key'], f['what'])
        if k not in seen:
            seen.add(k)
            fs.append(f)
    data['about']['findings'] = len(fs)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'software.json').write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    write_findings(out / 'findings.md', fs, f'{D.sfu.name} {D.rev_short}')
    print(f'{len(data["procedures"])} procedures, {len(data["methods"])} spec methods, '
          f'{len(data["interface_methods"])} interface methods, {len(data["unresolved_calls"])} unresolved calls, '
          f'{len(fs)} findings -> {out}')


if __name__ == '__main__':
    main()
