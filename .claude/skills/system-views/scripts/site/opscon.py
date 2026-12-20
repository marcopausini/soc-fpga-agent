"""Level 0 of the system explorer (system.html): the operational concept (WI-050 step A1.1).

  0 OPSCON   the system of interest as a black box with its actors around it; an actor opens its goal tree:   eli/opscon.yaml
             summary goals -> user goals -> subfunctions (Cockburn goal levels, as the OpsCon states them)
  actor names                                                                               syr/context/product-tree.yaml
  flow links: a goal with a flow in arch/model/system.yaml (flows, subfunctions) links to system.html#<id> where the
             system page plays it, else software.html#<id> (a later page)

Reader and layout only; the runtime is the level-0 block at the end of assets/system.js. Nothing is typed in by hand:
a fact the work products do not hold is written "not stated" and listed as a finding (build log and page data)."""
import json
from collections import OrderedDict

from common import esc

NOT_STATED = 'not stated'
LEVEL_WORD = {'summary': 'summary goal', 'user-goal': 'user goal', 'subfunction': 'subfunction'}
# the side of the black box an actor is drawn on: the sides of the context view (system.py SIDES), left otherwise
STICK = ('<svg class="l0fig" viewBox="0 0 16 22" aria-hidden="true"><circle cx="8" cy="4" r="3.2"/>'
         '<path d="M8 7.5V14M2 10h12M8 14l-5 7M8 14l5 7"/></svg>')


def read(P):
    """The level-0 model: actors, goals, situations and findings, from the OpsCon, the product tree and level 1."""
    ops = P.opscon or {}
    ops_file = getattr(P, 'opscon_file', 'eli/opscon.yaml')
    findings = []
    pt = {i['id']: i for i in P.tree.get('items') or []}
    soi = next((i for i in P.tree.get('items') or [] if i.get('soi')), None)
    goals = OrderedDict((s['id'], s) for s in ops.get('scenarios') or [])
    # the flows the system page plays: level 1 flows and subfunctions (system.py Level1._flows reads the same lists)
    l1 = P.l1 or {}
    flows = [f.get('scenario') or f.get('id') for f in l1.get('flows') or []]
    played = set(flows) | {f.get('scenario') or f.get('id') for f in l1.get('subfunctions') or []}
    situ = OrderedDict()
    for c in (ops.get('coverage') or {}).get('situations') or []:
        for x in c.get('scenarios') or []:
            situ.setdefault(x, []).append(c.get('situation'))
    actors = []
    for a in ops.get('actors') or []:
        aid = a.get('id')
        it = pt.get(aid)
        name = (it or {}).get('name')
        if not name:
            name = NOT_STATED
            findings.append({'file': ops_file, 'key': f'actors[{aid}]', 'missing': 'actor name: not in the OpsCon, '
                             f'no item {aid} with a name in {P.tree_file}', 'owner': f'{P.tree_file} (system context)'})
        ucs = [u for u in ops.get('use_contexts') or [] if aid in (u.get('actors') or [])]
        actors.append({'id': aid, 'name': name, 'summary': [str(x) for x in a.get('summary_goals') or []],
                       'situations': list(OrderedDict.fromkeys(u.get('situation') for u in ucs if u.get('situation'))),
                       'contexts': [{'situation': u.get('situation'), 'modes': u.get('modes') or []} for u in ucs]})
    names = {a['id']: a['name'] for a in actors}
    for gid, g in goals.items():
        if g.get('actor') and g['actor'] not in names:
            n = (pt.get(g['actor']) or {}).get('name') or NOT_STATED
            names[g['actor']] = n
    G = OrderedDict()
    for gid, g in goals.items():
        link = None
        if gid in flows or gid in played:
            link = f'system.html#{gid}' if gid in played else f'software.html#{gid}'
        G[gid] = {'id': gid, 'name': g.get('name') or NOT_STATED, 'level': g.get('level') or NOT_STATED,
                  'actor': names.get(g.get('actor'), NOT_STATED), 'trigger': g.get('trigger') or NOT_STATED,
                  'outcome': g.get('outcome') or NOT_STATED, 'invokes': [str(x) for x in g.get('invokes') or []],
                  'situations': situ.get(gid, []), 'link': link}
        for k in ('name', 'level', 'trigger', 'outcome'):
            if not g.get(k):
                findings.append({'file': ops_file, 'key': f'scenarios[{gid}].{k}', 'missing': k, 'owner': ops_file})
    # the tree of each actor: its summary goals, what they invoke, down to the subfunctions
    for a in actors:
        reach, todo = [], list(a['summary'])
        while todo:
            x = todo.pop(0)
            if x in reach:
                continue
            reach.append(x)
            if x not in G:
                findings.append({'file': ops_file, 'key': f'actors[{a["id"]}] / invokes', 'missing':
                                 f'{x} is named but has no scenario', 'owner': ops_file})
                continue
            todo += G[x]['invokes']
        for s in a['summary']:
            if s in G and G[s]['level'] != 'summary':
                findings.append({'file': ops_file, 'key': f'actors[{a["id"]}].summary_goals', 'missing':
                                 f'{s} is listed as a summary goal but its level is {G[s]["level"]}; the actor has no '
                                 'summary goal stated', 'owner': ops_file})
        a['reach'] = reach
        a['loose'] = [gid for gid, g in goals.items() if g.get('actor') == a['id'] and gid not in reach]
        for x in a['loose']:
            findings.append({'file': ops_file, 'key': f'scenarios[{x}]', 'missing': f'goal of {a["name"]} under none '
                             'of its summary goals', 'owner': ops_file})
    soi_name = (soi or {}).get('name') or NOT_STATED
    if not soi:
        findings.append({'file': P.tree_file, 'key': 'items[soi]', 'missing': 'system of interest', 'owner': P.tree_file})
    return {'soi': soi_name, 'actors': actors, 'goals': G, 'findings': findings,
            'basis': f'{ops_file}: actors, use_contexts, scenarios, coverage; {P.tree_file}: actor names; '
                     f'{getattr(P, "l1_file", "arch/model/system.yaml")}: flows and subfunctions'}


def _goal(G, gid, cls, sub_of=None):
    g = G.get(gid) or {'name': NOT_STATED, 'level': NOT_STATED, 'link': None, 'invokes': []}
    kids = [x for x in g['invokes'] if x in G]
    inv = ' '.join(kids)
    mark = ''
    if g['link']:
        mark = f'<a class="l0fl" href="{esc(g["link"])}" data-l0go="{esc(gid)}" title="play the flow">&#9654;</a>'
    n = f'<span class="l0inv" title="calls {len(kids)} other goal{"s" if len(kids) != 1 else ""}">{len(kids)}</span>' if kids and cls != 'l0sum' else ''
    return (f'<div class="l0g {cls}{" hasfl" if g["link"] else ""}" data-g="{esc(gid)}" data-inv="{esc(inv)}">'
            f'<span class="l0gn">{esc(g["name"])}</span>{n}{mark}</div>')


def layout(L, sides):
    """The markup of level 0: the black box view and one goal tree per actor (hidden until its actor is clicked)."""
    G = L['goals']
    acts = L['actors']
    side = {a['id']: sides.get(a['id'], 'left') if sides.get(a['id']) in ('left', 'right') else 'left' for a in acts}
    left = [a for a in acts if side[a['id']] == 'left']
    right = [a for a in acts if side[a['id']] == 'right']
    rows = max(len(left), len(right), 1)

    def place(lst, col_a, col_w):
        h = []
        span = rows // len(lst) if lst and rows % len(lst) == 0 else 1
        for i, a in enumerate(lst):
            r = i * span + 1
            n_user = sum(1 for x in a['reach'] if G.get(x, {}).get('level') == 'user-goal')
            n_sum = sum(1 for x in a['summary'] if G.get(x, {}).get('level') == 'summary')
            n_sub = sum(1 for x in a['reach'] if G.get(x, {}).get('level') == 'subfunction')
            tags = ''.join(f'<span class="l0tag">{esc(s)}</span>' for s in a['situations'])
            cnt = [f'<span><b>{n}</b> {w}</span>' for n, w in ((n_sum, 'summary'), (n_user, 'user goals'), (n_sub, 'subfunctions')) if n]
            h.append(f'<button type="button" class="l0act" data-actor="{esc(a["id"])}" style="grid-column:{col_a};grid-row:{r} / span {span}">'
                     f'{STICK}<span class="l0an">{esc(a["name"])}</span><span class="l0cnt">{"".join(cnt)}</span>'
                     f'<span class="l0tags">{tags}</span><span class="l0open">goals &#9656;</span></button>')
            h.append(f'<div class="l0wire" style="grid-column:{col_w};grid-row:{r} / span {span}"></div>')
        return ''.join(h)
    o = ['<div class="l0" id="l0" data-basis="' + esc(L['basis']) + '">',
         f'<div class="l0ctx" id="l0ctx" style="grid-template-rows:repeat({rows}, minmax(0, 1fr))">',
         place(left, 1, 2),
         f'<div class="l0soi" style="grid-column:3;grid-row:1 / span {rows}"><span class="l0k">system of interest</span>'
         f'<span class="l0sn">{esc(L["soi"])}</span><span class="l0k">black box</span></div>',
         place(right, 5, 4), '</div>']
    for a in acts:
        cols = []
        subs = [x for x in a['reach'] if G.get(x, {}).get('level') == 'subfunction']
        shown = set(a['summary']) | set(subs)
        for s in a['summary']:
            g = G.get(s, {})
            kids = [x for x in g.get('invokes', []) if G.get(x, {}).get('level') != 'subfunction']
            shown |= set(kids)
            if g.get('level') == 'summary':
                cols.append('<div class="l0col">' + _goal(G, s, 'l0sum') + ''.join(_goal(G, k, 'l0usr') for k in kids) + '</div>')
            else:                                # listed as a summary goal, stated at another level: shown at its level
                cols.append('<div class="l0col"><div class="l0g l0sum l0none"><span class="l0gn">summary goal: ' + NOT_STATED +
                            '</span></div>' + _goal(G, s, 'l0usr') + ''.join(_goal(G, k, 'l0usr') for k in kids) + '</div>')
        rest = [x for x in a['reach'] + a['loose'] if x not in shown]
        if rest:
            cols.append('<div class="l0col"><div class="l0g l0sum l0none"><span class="l0gn">summary goal: ' + NOT_STATED +
                        '</span></div>' + ''.join(_goal(G, k, 'l0usr') for k in rest) + '</div>')
        band = ''.join(_goal(G, x, 'l0sub') for x in subs)
        others = ''.join(f'<button type="button" class="l0tab{" on" if b is a else ""}" data-actor="{esc(b["id"])}">{esc(b["name"])}</button>'
                         for b in acts)
        o.append(f'<div class="l0tree" data-tree="{esc(a["id"])}" hidden>'
                 f'<div class="l0th"><button type="button" class="l0back" title="Back to the actors (Esc)" aria-label="Back">&#8249;</button>'
                 f'{others}<span class="l0lg"><span class="l0lgi l0sum"></span>summary goal<span class="l0lgi l0usr"></span>user goal'
                 f'<span class="l0lgi l0sub"></span>subfunction<span class="l0fl l0lgf">&#9654;</span>flow<span class="l0inv">n</span>calls n goals</span></div>'
                 f'<div class="l0cols" style="grid-template-columns:repeat({max(len(cols), 1)}, minmax(0, 20rem))">{"".join(cols)}</div>'
                 + (f'<div class="l0band"><span class="l0k">subfunctions</span>{band}</div>' if band else '') + '</div>')
    o.append('</div>')
    return ''.join(o)


def add_level0(html_, P, sides):
    """The system page with level 0 added: the markup in the canvas, the data beside window.SYS, the build log lines."""
    L = read(P)
    markup = layout(L, sides)
    anchor = '<div class="canvas" id="canvas">'
    if anchor not in html_:
        raise SystemExit('opscon.py: the canvas of system.html is not where level 0 expects it')
    html_ = html_.replace(anchor, anchor + markup, 1)
    data = {'actors': [{k: a[k] for k in ('id', 'name', 'summary', 'situations', 'contexts')} for a in L['actors']],
            'goals': L['goals'], 'findings': L['findings'], 'basis': L['basis']}
    js = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    html_ = html_.replace('<script src="assets/latest-rev.js">', f'<script>window.SYS.l0 = {js};</script><script src="assets/latest-rev.js">', 1)
    links = [g['link'] for g in L['goals'].values() if g['link']]
    log = [f'level 0: {len(L["actors"])} actors, {len(L["goals"])} goals, {len(links)} flow links '
           f'({sum(1 for x in links if x.startswith("software"))} to software.html); findings {len(L["findings"])}']
    log += [f'  FINDING {f["file"]} {f["key"]}: {f["missing"]} (owner {f["owner"]})' for f in L['findings']]
    return html_, log
