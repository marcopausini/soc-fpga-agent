"""Software page, tab "Driver index" (WI-050 step S5): driver index, lab tools, release.

`render_drivers(data, project) -> html` renders the tab from `software.json` (software_reader.py) and the release
README of the project (`arch/release/<release>/README.md`). Runtime: `assets/sw_drivers.js`, `assets/sw_drivers.css`.
No inferred fact: a value software.json marks "not stated" shows as "not stated"; `findings(data, project)` lists
what the tab needs and the work products do not hold.

Preview: `python3 sw_drivers.py [--data ../software-data/software.json] [--project <the project repository>] [--findings <md>]`
writes `../site/sw-drivers-preview.html` with the page frame of `common.py`.
"""
import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from common import esc, page_head, topbar, built_time

RELEASE = None                  # default: the newest release package folder of the thread (latest_release)
NS = '<span class="swd-ns">not stated</span>'


# ----------------------------------------------------------------------------- values of software.json

def val(x):
    """The value of a {v, src} item, or None when software.json marks it not stated."""
    if isinstance(x, dict):
        return x.get('v')
    return x


def cell(x):
    v = val(x)
    return NS if v in (None, '') else esc(v)


def method_name(mid):
    return mid.split('.', 1)[1] if '.' in mid else mid


# ----------------------------------------------------------------------------- driver index

def callers_of(data):
    """{method id: [procedure id]} from the call matrix, in the order of the procedures."""
    c = {}
    for pid, row in data.get('call_matrix', {}).items():
        for mid in row:
            c.setdefault(mid, []).append(pid)
    return c


def proc_link(pid, procs):
    name = val(procs[pid].get('name')) if pid in procs else None
    return f'<a class="id swd-proc" href="#{esc(pid)}">{esc(name or "not stated")}</a>'


def owner_cell(m, procs, callers=None):
    """The owner as stated (write methods only: a note of system.yaml); a read method with no owner shows the
    procedures that call it, labelled "called by"; "not stated" stays for a write method with no owner."""
    o = m.get('owner')
    v = val(o)
    if v is None:
        if val(m.get('access')) == 'read' and callers is not None:
            ps = callers.get(val(m.get('id')), [])
            body = ' '.join(proc_link(p, procs) for p in ps) if ps else '<span class="muted">no procedure</span>'
            return f'<span class="swd-by">called by</span> {body}'
        return NS
    if m.get('owner_form') == 'procedure identifier' and v in procs:
        return proc_link(v, procs)
    return f'<span class="swd-free" data-swd-tip="{esc("<b>Owner as the specification states it</b><br>free text, not one procedure")}">{esc(v)}</span>'


def params_cell(m):
    ps = m.get('parameters')
    if isinstance(ps, dict) or ps is None:          # the whole list not stated
        return NS
    if not ps:
        return '<span class="muted">none</span>'
    out = []
    for p in ps:
        rng = val(p.get('range'))
        out.append(f'<div><span class="mono">{cell(p.get("name"))}</span>'
                   f' <span class="swd-rng">{esc(rng) if rng not in (None, "") else NS}</span></div>')
    return ''.join(out)


def reg_text(r):
    blk, reg, fld = val(r.get('block')), val(r.get('register')), val(r.get('field'))
    name = '.'.join(str(x) for x in (blk, reg, fld) if x not in (None, '')) or val(r.get('ref')) or 'not stated'
    parts = [f'<span class="mono">{esc(name)}</span>']
    off = val(r.get('offset'))
    parts.append(f'offset 0x{off:03X}' if isinstance(off, int) else 'offset not stated')
    bo, bw = val(r.get('bit_offset')), val(r.get('bit_width'))
    if isinstance(bo, int) and isinstance(bw, int):
        parts.append(f'bits [{bo + bw - 1}:{bo}]' if bw > 1 else f'bit [{bo}]')
    acc = val(r.get('field_access')) or val(r.get('register_access'))
    if acc:
        parts.append(esc(acc))
    return ' · '.join(parts)


def method_tip(m):
    acc = val(m.get('access'))
    purpose = val(m.get('purpose'))
    t = [f'<b class="mono">{esc(val(m.get("id")))}</b>',
         f'<div class="swd-tp">{esc(purpose) if purpose else "Purpose: not stated"}</div>']
    regs = m.get('registers')
    head = {'write': 'Registers written', 'read': 'Registers read'}.get(acc, 'Registers')
    if isinstance(regs, list) and regs:
        t.append(f'<div class="swd-th">{head}</div>' + ''.join(f'<div>{reg_text(r)}</div>' for r in regs))
    elif isinstance(regs, list):
        t.append(f'<div class="swd-th">{head}</div><div>none</div>')
    else:
        t.append(f'<div class="swd-th">{head}</div><div>not stated</div>')
    return ''.join(t)


def regs_cell(m):
    """The registers the method writes or reads, as its spec.yaml names them; 'not stated' when it names none."""
    regs = m.get('registers')
    if isinstance(regs, list) and regs:
        out = []
        for r in regs:
            blk, reg, fld = val(r.get('block')), val(r.get('register')), val(r.get('field'))
            name = '.'.join(str(x) for x in (reg, fld) if x not in (None, '')) or val(r.get('ref')) or NS
            off = val(r.get('offset'))
            acc = val(r.get('field_access')) or val(r.get('register_access'))
            meta = ' · '.join(x for x in (esc(blk) if blk else None, f'0x{off:03X}' if isinstance(off, int) else 'offset not stated',
                                           esc(acc) if acc else None) if x)
            out.append(f'<div class="swd-reg"><span class="mono">{esc(name)}</span><div class="swd-rm">{meta}</div></div>')
        return ''.join(out)
    if isinstance(regs, list):
        return 'none'
    return NS


def method_row(m, procs, group, callers=None):
    mid = val(m.get('id'))
    acc = val(m.get('access'))
    return (f'<tr id="m-{esc(mid)}" data-swd-group="{esc(group)}" class="swd-m">'
            f'<td class="swd-name" data-swd-tip="{esc(method_tip(m))}"><span class="mono">{esc(method_name(mid))}</span></td>'
            f'<td>{esc(acc) if acc else NS}</td>'
            f'<td class="swd-regc">{regs_cell(m)}</td>'
            f'<td>{params_cell(m)}</td><td>{cell(m.get("precondition"))}</td>'
            f'<td>{cell(m.get("completion"))}</td><td>{owner_cell(m, procs, callers)}</td></tr>')


def groups_of(data):
    """[(group key, label html, kind, [methods])]: modules in software.json order, then other elements."""
    mods, others = {}, {}
    for m in data.get('methods', {}).values():
        mods.setdefault(val(m.get('module')), []).append(m)
    for m in data.get('interface_methods', {}).values():
        el = m.get('element') or {}
        others.setdefault((val(el.get('id')), val(el.get('name'))), []).append(m)
    g = [(k, k, 'module', ms) for k, ms in mods.items()]
    g += [(f'el-{eid}', name or eid, 'element', ms) for (eid, name), ms in sorted(others.items(), key=lambda x: str(x[0][1]))]
    return g


def driver_index(data):
    procs = data.get('procedures', {})
    groups = groups_of(data)
    callers = callers_of(data)
    n_mod = sum(len(ms) for _, _, k, ms in groups if k == 'module')
    n_el = sum(len(ms) for _, _, k, ms in groups if k == 'element')
    rows = []
    for key, label, kind, ms in groups:
        if kind == 'module':
            head = (f'<span class="mono swd-mod">{esc(label)}</span>'
                    f'<a class="swd-regs" href="modules/{esc(key)}.html#registers">register map</a>')
        else:
            head = (f'<span class="swd-el">{esc(label)}</span>'
                    f'<span class="swd-note">interface method, no module specification</span>')
        rows.append(f'<tr class="swd-g" data-swd-group="{esc(key)}"><th colspan="7">{head}'
                    f'<span class="swd-cnt">{len(ms)}</span></th></tr>')
        rows += [method_row(m, procs, key, callers) for m in ms]
    btn = ['<button type="button" class="on" data-swd-f="*">All</button>']
    btn += [f'<button type="button" data-swd-f="{esc(k)}" class="mono">{esc(lbl)}</button>'
            for k, lbl, kind, _ in groups if kind == 'module']
    btn.append('<button type="button" data-swd-f="el-*">Other elements</button>')
    return (f'<section class="swd-idx frame" aria-label="Driver index">'
            f'<header class="swd-h"><h2>Driver index</h2>'
            f'<span class="swd-sum">{n_mod} driver methods of {sum(1 for g in groups if g[2] == "module")} modules'
            f' · {n_el} interface methods of other elements</span></header>'
            f'<div class="swd-filters filters" role="group" aria-label="Filter by module">{"".join(btn)}</div>'
            f'<div class="swd-scroll"><table class="bt swd-t"><thead><tr><th>Method</th><th>Access</th><th>Registers</th>'
            f'<th>Parameters and range</th><th>Precondition</th><th>Completion</th><th>Owner · called by</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="swd-foot">Hover a method for its purpose. Source: '
            f'<span class="mono">arch/modules/&lt;module&gt;/spec.yaml#methods</span>, '
            f'<span class="mono">arch/model/elements/*.yaml</span>.</p></section>')


# ----------------------------------------------------------------------------- release README

def latest_release(project):
    """The newest arch/release/<thread>-v<n>/ folder that holds a README.md."""
    from common import THREAD
    vs = [(int(m.group(1)), d.name) for d in (Path(project) / 'arch' / 'release').glob(f'{THREAD}-v*')
          for m in [re.fullmatch(re.escape(THREAD) + r'-v(\d+)', d.name)] if m and (d / 'README.md').exists()]
    return max(vs)[1] if vs else f'{THREAD}-v1'


def readme(project, release=RELEASE):
    release = release or latest_release(project)
    p = Path(project) / 'arch' / 'release' / release / 'README.md'
    return p, (p.read_text(encoding='utf-8') if p.exists() else '')


def section(text, title_start):
    m = re.search(r'^## ' + re.escape(title_start) + r'.*?$(.*?)(?=^## |\Z)', text, re.M | re.S)
    return (m.group(0).splitlines()[0][3:].strip(), m.group(1)) if m else (None, '')


def first_sentence(s):
    m = re.match(r'(.+?\.)(\s|$)', s.strip())
    return m.group(1) if m else s.strip()


def md_inline(s):
    s = esc(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', s)


def release_facts(project, release=RELEASE):
    path, text = readme(project, release)
    tag_m = re.search(r'Git tag `([^`]+)`', text)
    tag = tag_m.group(1) if tag_m else None
    tag_held = bool(tag) and bool(subprocess.run(['git', '-C', str(project), 'tag', '-l', tag],
                                                 capture_output=True, text=True).stdout.strip())
    on = re.search(r'on level 1 `([^`]+)` and catalogue `([^`]+)`', text)
    # a later release tag of the thread than the README's (a release without its own package folder)
    readme_tag = tag
    if tag:
        base = re.sub(r'\d+$', '', tag)
        tags = subprocess.run(['git', '-C', str(project), 'tag', '-l', base + '*'], capture_output=True, text=True).stdout.split()
        tags = sorted(tags, key=lambda x: int(re.search(r'(\d+)$', x).group(1)) if re.search(r'(\d+)$', x) else 0)
        if tags and tags[-1] != tag:
            tag, tag_held = tags[-1], True
    head, body = section(text, 'What changed')
    changes = []
    for line in body.splitlines():
        b = re.match(r'- \*\*(.+?)\*\*\s*(.*)', line)
        if b:
            changes.append((b.group(1).rstrip('.'), first_sentence(b.group(2))))
    lab = [ln.strip() for ln in text.splitlines() if re.search(r'\brunner\b|\bCLI\b', ln, re.I)]
    title = text.splitlines()[0].lstrip('# ').strip() if text else None
    return {'path': path, 'title': title, 'tag': tag, 'readme_tag': readme_tag, 'tag_held': tag_held,
            'level1': on.group(1) if on else None, 'catalogue': on.group(2) if on else None,
            'changes_head': head, 'changes': changes, 'lab': lab, 'candidate_text': 'Candidate until then' in text}


def iss_ids(text):
    """ISS identifiers of a README line, ranges 'ISS-<a> to ISS-<b>' expanded."""
    out = []
    for a, b in re.findall(r'ISS-(\d+)(?:\s+to\s+ISS-(\d+))?', text):
        out += [f'ISS-{n}' for n in range(int(a), int(b or a) + 1)]
    return out


def sw_issues(project, release=RELEASE):
    """{'answer': [(label, [ids])], 'wait': [(label, [ids])]} from the release README section on open issues:
    the bullets under 'issues you answer' and 'issues you wait for', as written."""
    _, text = readme(project, release)
    _, body = section(text, 'Open issues')
    out, cur = {'answer': [], 'wait': []}, None
    for line in body.splitlines():
        low = line.lower()
        if 'issues you answer' in low:
            cur = 'answer'
        elif 'issues you wait for' in low:
            cur = 'wait'
        elif line.strip() and not line.startswith('- '):
            cur = None if line.lower().startswith('for the') else cur
        elif cur and line.startswith('- '):
            label = line[2:].split(':', 1)[0].strip()
            out[cur].append((label, iss_ids(line)))
    return out


def sw_issue_panel(project, refs, release=RELEASE):
    """The issues the release README lists for the SW team, each by its question and its status from the issue table."""
    release = release or latest_release(project)
    L = sw_issues(project, release)
    refs = refs or {}

    def item(iid):
        r = refs.get(iid) or {}
        q = r.get('label') or 'question not stated'
        st = r.get('status') or 'not stated'
        q_short = q if len(q) <= 88 else q[:86].rsplit(' ', 1)[0] + ' …'
        return (f'<li class="swd-iq"><span class="swd-iqt" title="{esc(q)}">{esc(q_short)}</span>'
                f' <span class="swd-ist st-{esc(st.split()[0])}">{esc(st)}</span></li>')

    def block(key, head):
        if not L[key]:
            return f'<h3>{head}</h3><p>{NS}</p>'
        return (f'<h3>{head}</h3>' + ''.join(
            f'<div class="swd-ig"><div class="swd-il">{md_inline(lab)}</div><ul class="swd-list">{"".join(item(i) for i in ids)}</ul></div>'
            for lab, ids in L[key]))
    n = sum(len(ids) for k in L for _, ids in L[k])
    return (f'<section class="swd-iss frame" aria-label="Open issues for the software team"><header class="swd-h">'
            f'<h2>Open issues for the software team</h2><span class="swd-sum">{n} issues</span></header>'
            f'<div class="swd-iscroll">{block("answer", "The software team answers")}'
            f'{block("wait", "The software team waits for (taken as parameters)")}</div>'
            f'<p class="swd-foot">Source: <span class="mono">arch/release/{esc(release)}/README.md</span>, '
            f'questions and status from <span class="mono">syr/issues.md</span>.</p></section>')


def lab_panel(R):
    if R['lab']:
        body = '<ul class="swd-list">' + ''.join(f'<li>{md_inline(x)}</li>' for x in R['lab']) + '</ul>'
    else:
        body = (f'<dl class="swd-dl"><dt>Runner</dt><dd>{NS}</dd><dt>CLI (lab only)</dt><dd>{NS}</dd></dl>'
                f'<p class="swd-foot">The release README names neither.</p>')
    return (f'<section class="swd-lab frame" aria-label="Lab tools"><header class="swd-h"><h2>Lab tools</h2></header>'
            f'{body}</section>')


def release_panel(R, release=RELEASE):
    rel = f'arch/release/{release}/README.md'
    tag = (f'<code>{esc(R["tag"])}</code>' + ('' if R['tag_held'] else ' <span class="swd-ns">tag not in the repository</span>')
           if R['tag'] else NS)
    base = [f'<dt>Tag</dt><dd>{tag}</dd>']
    for label, key in (('System architecture', 'level1'), ('Catalogue', 'catalogue')):
        base.append(f'<dt>{label}</dt><dd>' + (f'<code>{esc(R[key])}</code>' if R[key] else NS) + '</dd>')
    ch = ('<ul class="swd-list">' + ''.join(f'<li><b>{md_inline(h)}</b> {md_inline(s)}</li>' for h, s in R['changes'])
          + '</ul>') if R['changes'] else f'<p>{NS}</p>'
    return (f'<section class="swd-rel frame" aria-label="Release"><header class="swd-h"><h2>Release</h2>'
            f'<span class="swd-sum">{esc(R["title"] or "")}</span></header>'
            f'<dl class="swd-dl">{"".join(base)}</dl>'
            f'<h3>{esc(R["changes_head"] or "What changed")}</h3>{ch}'
            f'<p class="swd-foot">Source: <span class="mono">{esc(rel)}</span></p></section>')


# ----------------------------------------------------------------------------- the tab

def render_drivers(data, project, release=RELEASE, refs=None):
    """The driver-index tab: index on the left, lab tools and release on the right. Self-contained markup;
    the page must load assets/sw_drivers.css and assets/sw_drivers.js."""
    release = release or latest_release(project)
    R = release_facts(project, release)
    return (f'<div class="swd" id="drivers">{driver_index(data)}'
            f'<div class="swd-side">{sw_issue_panel(project, refs, release)}{lab_panel(R)}{release_panel(R, release)}</div>'
            f'<div class="swd-tip" hidden role="tooltip"></div></div>')


def link_targets(data):
    """Every href the tab writes, for the link check of the lead session."""
    return sorted(set(re.findall(r'href="([^"]+)"', driver_index(data))))


def findings(data, project, release=RELEASE):
    """What the tab needs and the work products do not hold: (file, key, what is missing, owner of the work product)."""
    release = release or latest_release(project)
    R = release_facts(project, release)
    rel = f'arch/release/{release}/README.md'
    owner = 'not stated (the README names no owner)'
    f = []
    if not R['lab']:
        f.append((rel, 'whole file', 'no statement on the lab tools: the test-procedure runner and the lab CLI are not named', owner))
    if R['tag'] and R['tag_held'] and R['candidate_text']:
        f.append((rel, 'first paragraph', f'says "Candidate until then" although the tag {R["tag"]} is in the repository; '
                  'the README does not state that the release is approved', owner))
    if not R['tag']:
        f.append((rel, 'first paragraph', 'no release tag', owner))
    if R['tag'] and R.get('readme_tag') and R['tag'] != R['readme_tag']:
        f.append((rel, 'whole file', f'the latest release tag is {R["tag"]}, but no release package folder holds it: '
                  f'the README is that of {R["readme_tag"]} (issues, changes and lab tools read from it)', 'the architect skill (release)'))
    return f


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--data', required=True, help='<out>/data/software.json')
    ap.add_argument('--project', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--findings', help='write the findings table to this Markdown file')
    a = ap.parse_args()
    data = json.loads(Path(a.data).read_text(encoding='utf-8'))
    out = Path(a.out)
    (out / 'assets').mkdir(parents=True, exist_ok=True)
    for f in ('sw_drivers.css', 'sw_drivers.js'):
        shutil.copyfile(here / 'assets' / f, out / 'assets' / f)
    mods = sorted(p.stem for p in (out / 'modules').glob('*.html')) if (out / 'modules').exists() else []
    page = (page_head('software · driver index (preview)', theme='light').replace(
                '</head>', '<link rel="stylesheet" href="assets/sw_drivers.css">\n</head>')
            + '<body>' + topbar('software', mods)
            + '<main class="sheet swd-sheet"><div class="swd-title"><h1>Software <span class="muted">· driver index</span></h1>'
            + f'<span class="swd-sum">preview of the tab, built {esc(built_time())} from {esc(Path(a.project).name)} '
            + f'{esc(data.get("about", {}).get("revision", ""))}</span></div>'
            + render_drivers(data, a.project) + '</main>'
            + '<script src="assets/sw_drivers.js"></script></body></html>\n')
    (out / 'sw-drivers-preview.html').write_text(page, encoding='utf-8')
    F = findings(data, a.project)
    if a.findings:
        lines = ['# Findings of the driver-index tab (WI-050 S5)', '',
                 'A fact the tab needs and the work product does not hold (no inferred fact). Generated by `sw_drivers.py`.', '',
                 f'{len(F)} findings.', '', '| # | File | Key | What is missing | Owner of the work product |', '|---|---|---|---|---|']
        lines += [f'| {i} | `{a_}` | `{b}` | {c} | {d} |' for i, (a_, b, c, d) in enumerate(F, 1)]
        Path(a.findings).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    n = len(data.get('methods', {})) + len(data.get('interface_methods', {}))
    print(f'wrote {out / "sw-drivers-preview.html"}: {n} methods; {len(F)} findings')


if __name__ == '__main__':
    main()
