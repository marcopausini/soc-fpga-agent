"""Page kind: the life-cycle overview (index.html): 13 processes, one state and one fact each, one square per element
or work product, and one strip of counts: the forward-traceability funnel and the open issues."""
import re

from common import PROJ, pres, esc, plain, page_head, topbar, stale_banner, freshness
from links import Links
from traceability import Trace, strip_html
from states import STATE_LABEL, STATE_WORD, DONE, HAVE, BASE_PATH, DEC, lifecycle

LANES = [('System', 'system'), ('PL track', 'PL'), ('PS track', 'PS'), ('Golden model', 'system')]
# column of each process in the drawing: the order of methodology.md §2, the PL and PS tracks side by side after SYA
LANE_COL = {'ELI': (0, 0), 'SYR': (0, 1), 'SYA': (0, 2), 'GMA': (3, 2),
            'PLR': (1, 3), 'PLA': (1, 4), 'PLM': (1, 5), 'RTL': (1, 6), 'RUV': (1, 7),
            'SWR': (2, 3), 'SWA': (2, 4), 'SWD': (2, 5), 'SWV': (2, 6)}
INFERRED = 'State inferred from files and Git tags: no work product records it.'


def wrap(s, n, lines, hyphen=True):
    """Split a text into at most `lines` lines of about n characters (break at spaces and hyphens)."""
    words = re.findall(r'[^\s-]+-?', s) if hyphen else s.split()
    out, cur = [], ''
    for w in words:
        sep = '' if cur.endswith('-') or not cur else ' '
        if cur and len(cur + sep + w) > n:
            out.append(cur)
            cur = w
        else:
            cur = cur + sep + w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1].rstrip('-') + '…'
    return out


def process_states(D, cols, rows):
    """One state, at most one short fact and the squares of each process, rolled up from the cells of lifecycle()."""
    sysrow = rows[0]
    out = {}
    for c in cols:
        code = c['code']
        ce = sysrow['cells'][code]
        lvl = c['level']
        p = {'base': None, 'code': code, 'name': c['name'], 'level': lvl, 'outputs': plain(c.get('outputs', '')), 'state': ce['state'],
             'basis': ce['basis'], 'note': ce['note'], 'href': ce['href'], 'fact': ce['label'], 'sq': [], 'groups': []}
        if lvl in ('PL', 'PS'):
            els = [r for r in rows[1:] if r['cells'][code]['state'] not in ('na', 'ots')]
            done = [r for r in els if r['cells'][code]['state'] in HAVE]
            noun = 'test plans' if code == 'RUV' else ('modules' if lvl == 'PL' else 'components')
            p['fact'] = f'{len(done)} of {len(els)} {noun}' if done else ''
            by_dec = [r for r in els if r['cells'][code]['state'] == 'decision']
            if by_dec and not done:
                decs = sorted({d for r in by_dec for d in re.findall(r'AD-\d+', r['cells'][code]['basis'])})
                p['fact'] = f'{len(by_dec)} by decision' + (f' {decs[0]}' if len(decs) == 1 else '')
            p['counted'] = [r['id'] for r in done]
            p['part'] = bool(done) and len(done) < len(els)
            based = [r['cells'][code]['base'] for r in els if r['cells'][code].get('base')]
            p['base'] = (based[0][0], based[0][1], len(based)) if based else None
            p['sq'] = [(r['id'], r['cells'][code], r['cells'][code]['href'] or r['href']) for r in els]
            notes = sorted({r['cells'][code]['note'] for r in done if r['cells'][code]['note']}
                           | {r['cells'][code]['basis'] for r in els if DEC and DEC in r['cells'][code]['basis']})
            p['note'] = '; '.join(notes)
            p['basis'] = ce['basis'] + (f'; e.g. {done[0]["cells"][code]["basis"]}' if done else '')
            if code == 'RUV' and done:
                p['basis'] = f'{len(done)} of {len(els)} modules have arch/modules/<module>/testplan.yaml; no testbench, no result'
        elif code == 'GMA':
            pl = [r for r in rows[1:] if r['group'] == 'PL modules']
            n = sum(1 for r in pl if r['cells']['GMA']['state'] in DONE)
            p['fact'] = f'{n} of {len(pl)} modules' if n else ''
            p['part'] = 0 < n < len(pl)
            p['sq'] = [(r['id'], r['cells']['GMA'], r['cells']['GMA']['href'] if r['cells']['GMA']['state'] in DONE else '')
                       for r in pl]
        elif code == 'SYR':
            p['sq'] = [(x['name'], x, x['href']) for x in ce['parts']]
            p['fact'] = 'graph in draft' if ce['parts'][-1]['state'] == 'candidate' else ''
        elif code == 'SYA':
            p['groups'] = ce['groups']
            low = [g for g, xs in ce['groups'] if any(x['state'] == ce['state'] for x in xs)]
            p['fact'] = ', '.join(low) if len(low) < len(ce['groups']) else ''
        out[code] = p
    return out


def tip_of(name, c):
    return (f'<b>{esc(name)}</b> · {esc(STATE_LABEL.get(c["state"], c["state"]))}'
            + (f' · {esc(c["label"])}' if c.get('label') and c['label'] not in name else '')
            + (f'<br>{esc(c["note"])}' if c.get('note') else '')
            + (f'<br>older baseline: tag {esc(c["base"][0])}, {c["base"][1]} commits since it changed {BASE_PATH}/' if c.get('base') else '')
            + f'<br><span class="mono">basis: {esc(c["basis"])}</span><br><i>{INFERRED}</i>')


def square(x, y, name, c, href, sq=9):
    t = tip_of(name, c)
    body = f'<rect x="{x:.1f}" y="{y:.1f}" width="{sq}" height="{sq}"/>'
    if href:
        return f'<a href="{esc(href)}" class="mm st-{c["state"]}" data-tip="{esc(t)}">{body}</a>'
    return f'<g class="mm st-{c["state"]}" data-tip="{esc(t)}" tabindex="0">{body}</g>'


def lifecycle_svg(D, L, cols, rows):
    P = process_states(D, cols, rows)
    W, LBL, END = 1400, 100, 108
    colw = (W - LBL - END) / 8
    nw, nh, lane_h, top = colw - 20, 136, 146, 4
    H = top + lane_h * len(LANES) + 4

    def nx(col):
        return LBL + col * colw + (colw - nw) / 2

    def ny(lane):
        return top + lane * lane_h + (lane_h - nh) / 2

    def cy(lane):
        return top + lane * lane_h + lane_h / 2

    o = [f'<svg class="lc" viewBox="0 0 {W} {H}" role="img" aria-label="Life cycle of the SoC-FPGA methodology: '
         f'13 processes in life-cycle order, each with its state" preserveAspectRatio="xMidYMin meet">',
         '<defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
         '<path d="M0,0 L8,4 L0,8 z" class="ahd"/></marker></defs>']
    for k, (lname, lvl) in enumerate(LANES):
        y = top + k * lane_h
        o.append(f'<g class="lane{" alt" if k % 2 else ""}"><rect x="0" y="{y}" width="{W}" height="{lane_h}"/>'
                 f'<text class="lname" x="12" y="{y + lane_h / 2 + 5}">{esc(lname)}</text></g>')
    fl = []

    def line(pts, cls='flow'):
        d = 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        fl.append(f'<path class="{cls}" d="{d}" marker-end="url(#arr)"/>')

    def right(code):
        lane, col = LANE_COL[code]
        return nx(col) + nw, cy(lane)

    def left(code):
        lane, col = LANE_COL[code]
        return nx(col), cy(lane)

    for a, b in (('ELI', 'SYR'), ('SYR', 'SYA'), ('PLR', 'PLA'), ('PLA', 'PLM'), ('PLM', 'RTL'), ('RTL', 'RUV'),
                 ('SWR', 'SWA'), ('SWA', 'SWD'), ('SWD', 'SWV')):
        (x1, y1), (x2, y2) = right(a), left(b)
        line([(x1 + 1, y1), (x2 - 2, y2)])
    sx = nx(1) + nw / 2
    line([(sx, ny(0) + nh + 1), (sx, cy(3)), (nx(2) - 2, cy(3))])
    fx = nx(3) - 11
    ax, ay = right('SYA')
    fl.append(f'<path class="flow" d="M{ax + 1:.1f},{ay:.1f} L{fx:.1f},{ay:.1f} L{fx:.1f},{cy(2):.1f}"/>')
    for code in ('PLR', 'SWR'):
        x2, y2 = left(code)
        line([(fx, y2), (x2 - 2, y2)])
    jx = W - END + 14
    for code in ('RUV', 'SWV'):
        x1, y1 = right(code)
        line([(x1 + 1, y1), (jx - 4, y1)])
    fl.append(f'<path class="flow" d="M{jx:.1f},{cy(1):.1f} L{jx:.1f},{cy(2):.1f}"/>')
    my = (cy(1) + cy(2)) / 2
    line([(jx, my), (jx + 16, my)])
    # F1 (home review r1): three short lines, inside the 1400 frame
    for k, t in enumerate(wrap('unit-verified code', 9, 3)):
        fl.append(f'<text class="endl" x="{jx + 20:.1f}" y="{my - 18 + k * 16:.1f}">{esc(t)}</text>')
    gx, gy = right('GMA')
    rx = nx(7) + nw / 2
    fl.append(f'<path class="flow oracle" d="M{gx + 1:.1f},{gy:.1f} L{rx:.1f},{gy:.1f} L{rx:.1f},{ny(1) + nh + 2:.1f}" marker-end="url(#arr)"/>')
    fl.append(f'<text class="barl" x="{gx + 14:.1f}" y="{gy - 7:.1f}">oracle for RUV</text>')
    o.extend(fl)

    for code, (lane, col) in LANE_COL.items():
        p = P[code]
        x, y = nx(col), ny(lane)
        st = p['state']
        tip = (f'<b>{esc(code)} · {esc(p["name"])}</b><br>level {esc(p["level"])} · {esc(STATE_WORD[st])}'
               + (f' · {esc(p["fact"])}' if p['fact'] else '')
               + (f'<br>{esc(p["note"])}' if p['note'] else '')
               + (f'<br>older baseline: tag {esc(p["base"][0])}, {p["base"][1]} commits since it changed {BASE_PATH}/'
                  f' ({p["base"][2]} modules)' if p.get('base') else '')
               + (f'<br>counted: {esc(", ".join(p["counted"]))}' if p.get('counted') else '')
               + f'<br>main outputs: {esc(p["outputs"])}'
               + f'<br><span class="mono">basis: {esc(p["basis"])}</span><br><i>{INFERRED}</i>')
        cls = f'node st-{st}' + (' part' if p.get('part') else '')
        tag_open = f'<a href="{esc(p["href"])}" class="{cls}"' if p['href'] else f'<g class="{cls}"'
        o.append(f'{tag_open} id="p-{code}" data-tip="{esc(tip)}" tabindex="0">'
                 f'<rect class="nb" x="{x:.1f}" y="{y:.1f}" width="{nw:.1f}" height="{nh}" rx="2"/>'
                 f'<rect class="ns" x="{x:.1f}" y="{y:.1f}" width="4" height="{nh}"/>'
                 f'<text class="code mono" x="{x + 12:.1f}" y="{y + 22:.1f}">{code}</text>'
                 f'<rect class="sg st-{st}" x="{x + nw - 19:.1f}" y="{y + 10:.1f}" width="11" height="11"/>')
        if p.get('base'):                      # older baseline: a hollow diamond beside the state square
            o.append(f'<rect class="ob" x="{x + nw - 38:.1f}" y="{y + 10.5:.1f}" width="9" height="9" '
                     f'transform="rotate(45 {x + nw - 33.5:.1f} {y + 15:.1f})"/>')
        for k, t in enumerate(wrap(p['name'], 18, 3)):
            o.append(f'<text class="pname" x="{x + 12:.1f}" y="{y + 40 + k * 14:.1f}">{esc(t)}</text>')
        o.append(f'<text class="pst" x="{x + 12:.1f}" y="{y + 86:.1f}">{esc(STATE_WORD[st])}</text>')
        one = p['sq'] and 18 < len(p['fact']) <= 21      # e.g. "17 by decision <id>": one line, fitted to the box
        for k, t in enumerate(([p['fact']] if one else wrap(p['fact'], 18, 1 if p['sq'] else 2, hyphen=False)) if p['fact'] else []):
            fit = f' textLength="{nw - 18:.1f}" lengthAdjust="spacingAndGlyphs"' if one else ''
            o.append(f'<text class="pfact" x="{x + 12:.1f}" y="{y + 102 + k * 14:.1f}"{fit}>{esc(t)}</text>')
        o.append('</a>' if p['href'] else '</g>')
        # one square per element or work product, no text; two rows when they do not fit one
        if p['sq']:
            sq, gap = 9, 3
            per = int((nw - 20) // (sq + gap))
            nrow = 1 if len(p['sq']) <= per else 2
            per = -(-len(p['sq']) // nrow)
            for k, (name, c, href) in enumerate(p['sq']):
                r, i = divmod(k, per)
                y0 = y + nh - 14 - (nrow - 1 - r) * (sq + 4)
                o.append(square(x + 12 + i * (sq + gap), y0, name, c, href, sq))
    # the work products of SYA in a frame attached under its box: level 1, the device models, the thread
    sya = P['SYA']
    if sya['groups']:
        fx0, fy0, fw = nx(2), ny(0) + nh, nw
        sq, pitch, pad = 11, 14, 9
        per = int((fw - 2 * pad) // pitch)
        body, yy = [], fy0 + pad
        for label, cells in sya['groups']:
            single = len(cells) == 1
            body.append(f'<text class="wpt" x="{fx0 + pad:.1f}" y="{yy + 11:.1f}">{esc(label)}</text>')
            if single:
                body.append(square(fx0 + fw - pad - sq, yy + 1, cells[0]['name'], cells[0], cells[0]['href'], sq))
                yy += sq + 8
                continue
            yy += 16
            for k, c in enumerate(cells):
                r, i = divmod(k, per)
                body.append(square(fx0 + pad + i * pitch, yy + r * pitch, c['name'], c, c['href'], sq))
            yy += -(-len(cells) // per) * pitch + 5
        fh = yy - fy0 + 2
        o.append(f'<g class="wpf st-{sya["state"]}"><path class="wpb" d="M{fx0:.1f},{fy0:.1f} V{fy0 + fh:.1f} H{fx0 + fw:.1f} V{fy0:.1f}"/>'
                 + ''.join(body) + '</g>')
    o.append('</svg>')
    return '\n'.join(o), P


# ----------------------------------------------------------------------------- the strip: forward traceability
# The counts and their rules are those of trace.py, shared with the requirements page; each count links to the
# anchor of the requirements page that opens the list it counts (requirements.html#stage-<key>).

def build_index(D):
    open_iss = [i for i in D.issues.values() if i['status'].startswith('open')]
    L = Links(D, 'home', home_issues=[i['id'] for i in open_iss])
    cols, rows = lifecycle(D, L)
    built, dirty = freshness(D)
    svg, P = lifecycle_svg(D, L, cols, rows)
    mods = list(D.specs)
    o = [page_head(f'{PROJ} projections · life cycle', 'assets/site.css', 'dark', '') + '\n']
    o.append(f'<body class="home overview" data-rev="{D.rev}" data-built="{esc(built)}">')
    o.append(topbar('index', mods, module_href=L.module_href))
    o.append('<div class="sheet">')
    o.append(stale_banner())
    o.append(f'''<header class="ovhead">
  <div>
    <div class="eyebrow">{esc(PROJ)} · {esc(D.name(D.soi) if D.soi in D.ptree else PROJ)} · life cycle</div>
    <h1>Where the {esc(PROJ)} stands in its life cycle</h1>
    <p class="revscope">State of {esc(D.sfu.name)} main only: work on run branches is not shown.</p>
  </div>
  <dl class="rev" >
    <div><dt>Built from</dt><dd class="mono">{esc(D.sfu.name)} @ {esc(D.rev_short)}</dd></div>
    <div><dt>Commit date</dt><dd class="mono num">{esc(D.rev_date[:16].replace("T", " "))}</dd></div>
    <div><dt>Newest tag</dt><dd class="mono">{esc(D.newest_tag or "none")}{(" · " + esc(D.newest_tag_date)) if D.newest_tag_date else ""}</dd></div>
    <div><dt>Page built</dt><dd class="mono num">{esc(built)} {dirty}</dd></div>
  </dl>
</header>''')
    o.append(strip_html(Trace(D), lambda key: f'{L.req_page}#stage-{key}'))
    o.append(f'<section class="lcwrap" id="lifecycle" aria-label="Life cycle">{svg}</section>')
    legend = [('released', 'released'), ('approved', 'approved'), ('candidate', 'candidate'), ('planned', 'planned'),
              ('decision', 'by decision'), ('legacy', 'earlier specification'), ('none', 'no work product')]
    o.append('<div class="ovfoot"><div class="legend" aria-label="Legend">'
             + ''.join(f'<span class="lg"><span class="glyph st-{s}"></span>{t}</span>' for s, t in legend)
             + '<span class="lg"><span class="obk"></span>older baseline</span>'
             '<span class="lg"><span class="mmk"></span>element or product</span></div></div>')
    o.append('</div>')
    o.append('<div class="tip" id="tip" role="tooltip" hidden></div>')
    o.append('<script src="assets/latest-rev.js"></script><script src="assets/site.js"></script>')
    o.append('</body></html>')
    return '\n'.join(o)
