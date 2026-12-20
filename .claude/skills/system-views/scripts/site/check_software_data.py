#!/usr/bin/env python3
"""WI-050 S1: check of the data file of the software page (software.json) against the project's work products.

usage: python3 check_software_data.py --project <the project repository> [--data ../software-data/software.json]
Exit 0 when every rule holds, 1 otherwise (each failure printed).

Rules: (1) every procedure of system.yaml flows and subfunctions present; (2) every method of every spec.yaml present;
(3) every call of a step of system.yaml resolves to a method of the data file; (4) every value equals its source
({v, src}: the value at the key path; how=quote: a part of the source text; how=key: a key of the source mapping);
(5) no field filled where the source has none ({v: null, state: not stated}: the key path holds nothing);
(6) owners and the call matrix agree with the spec.yaml owners and the steps.
"""
import argparse
import glob
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SEG = re.compile(r'\[(\d+)\]|\.?([^.\[\]]+)')
_cache = {}
MISSING = object()


def doc(project, rel):
    if rel not in _cache:
        p = Path(project) / rel
        _cache[rel] = yaml.safe_load(p.read_text(encoding='utf-8')) if p.is_file() else MISSING
    return _cache[rel]


def resolve(project, src):
    rel, _, key = src.partition('#')
    x = doc(project, rel)
    if x is MISSING:
        return MISSING
    for idx, name in SEG.findall(key):
        if idx:
            i = int(idx)
            if not isinstance(x, list) or i >= len(x):
                return MISSING
            x = x[i]
        else:
            if not isinstance(x, dict) or name not in x:
                return MISSING
            x = x[name]
    return x


def values(node, path='$'):
    if isinstance(node, dict):
        if 'src' in node and 'v' in node:
            yield path, node
        for k, v in node.items():
            yield from values(v, f'{path}.{k}')
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from values(v, f'{path}[{i}]')


def walk_calls(steps, out):
    for s in steps or []:
        if 'call' in s:
            out.append(s['call'])
        for a in s.get('alt') or []:
            walk_calls(a.get('steps'), out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True)
    ap.add_argument('--data', required=True, help='<site>/data/software.json')
    a = ap.parse_args()
    P = a.project
    d = json.loads(Path(a.data).read_text(encoding='utf-8'))
    fails = []
    sysm = doc(P, 'arch/model/system.yaml')

    # (1) procedures
    want = [f['scenario'] for f in sysm['flows']] + [s['id'] for s in sysm['subfunctions']]
    have = list(d.get('procedures') or {})
    for pid in want:
        if pid not in have:
            fails.append(f'(1) procedure {pid} of system.yaml missing')
    for pid in have:
        if pid not in want:
            fails.append(f'(1) procedure {pid} not in system.yaml flows or subfunctions')

    # (2) methods of every spec.yaml
    spec = {}
    for f in sorted(glob.glob(str(Path(P) / 'arch/modules/*/spec.yaml'))):
        for mt in yaml.safe_load(Path(f).read_text(encoding='utf-8')).get('methods') or []:
            spec[mt['id']] = mt
    methods = d.get('methods') or {}
    for mid in spec:
        if mid not in methods:
            fails.append(f'(2) method {mid} of a spec.yaml missing')
    for mid in methods:
        if mid not in spec:
            fails.append(f'(2) method {mid} in no spec.yaml')

    # (3) every call resolves to a method of the data file
    known = set(methods) | set(d.get('interface_methods') or {})
    calls = []
    for f in sysm['flows'] + sysm['subfunctions']:
        walk_calls(f.get('steps'), calls)
    for c in sorted(set(calls)):
        if c not in known:
            fails.append(f'(3) call {c} resolves to no method')
    for pid, p in (d.get('procedures') or {}).items():
        for c in p.get('called_methods') or []:
            if c not in known:
                fails.append(f'(3) {pid}: called method {c} resolves to no method')

    # (4) and (5) every value against its source
    n = 0
    for path, node in values(d):
        n += 1
        src = node['src']
        got = resolve(P, src)
        if node.get('state') == 'not stated':
            if node['v'] is not None:
                fails.append(f'(5) {path}: marked not stated but filled ({node["v"]!r})')
            if got is not MISSING and got not in (None, '', [], {}):
                fails.append(f'(5) {path}: marked not stated, but {src} holds {str(got)[:80]!r}')
            continue
        if node['v'] is None:
            fails.append(f'(5) {path}: empty value not marked not stated ({src})')
            continue
        if got is MISSING:
            fails.append(f'(4) {path}: source {src} not found (a filled value with no source)')
            continue
        how = node.get('how')
        ok = (str(node['v']) in str(got)) if how == 'quote' else \
            (isinstance(got, dict) and node['v'] in got) if how == 'key' else (node['v'] == got)
        if not ok:
            fails.append(f'(4) {path}: {node["v"]!r} differs from {src} = {str(got)[:80]!r}')

    # (6) owners and call matrix
    for mid, mt in methods.items():
        own = spec.get(mid, {}).get('owner')
        if (mt.get('owner') or {}).get('v') != own:
            fails.append(f'(6) {mid}: owner {mt.get("owner", {}).get("v")!r} differs from spec.yaml {own!r}')
    for pid, p in (d.get('procedures') or {}).items():
        owned = sorted(m for m, s in spec.items() if s.get('owner') == pid)
        if sorted(p.get('owned_write_methods') or []) != owned:
            fails.append(f'(6) {pid}: owned write methods {p.get("owned_write_methods")} differ from spec.yaml {owned}')
        row = (d.get('call_matrix') or {}).get(pid)
        if row is None:
            fails.append(f'(6) {pid}: no row in the call matrix')
            continue
        for c in p.get('called_methods') or []:
            if c not in row:
                fails.append(f'(6) {pid}: call of {c} not in the call matrix')
        for c, cell in row.items():
            if c in spec:
                own = spec[c].get('owner')
                if cell.get('owner') != (own == pid):
                    fails.append(f'(6) {pid} x {c}: owner mark {cell.get("owner")} wrong (spec owner {own!r})')
                procs = set(d['procedures'])
                if spec[c].get('access') == 'write' and own in procs and own != pid and cell.get('write_by_non_owner') is not True:
                    fails.append(f'(6) {pid} x {c}: write by a non-owner not marked')

    print(f'software.json: {len(have)} procedures, {len(methods)} spec methods, {len(known) - len(methods)} interface '
          f'methods, {len(set(calls))} distinct calls, {n} sourced values checked')
    for f in fails:
        print('FAIL', f)
    print('PASS' if not fails else f'{len(fails)} failures')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
