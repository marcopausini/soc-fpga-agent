"""The overview tab of the requirements page: each functional area as a tile over the card view of the system explorer
(level 1, system.py card_view, drawn faded as a background), one nested bar per area (traceability.py by_area).

Placement rule (approximate, the general idea only), from the basis of the area in syr/areas/areas.yaml (product-tree
items), in drawing units of the card view:
  1. blocks: the basis items drawn as card parts on the card view, the RFSoC excepted;
  2. an area that names the card itself (the system of interest) is about the whole card: it is placed by its external
     items, in the margin column left of the frame, level with their ports (rule 5);
  3. an area with blocks: the tile covers their bounding box (padded), grown about its centre to the least tile size;
  4. an area that names the RFSoC and no other card part: inside the RFSoC box, side by side, in the order of
     syr/config.yaml graph.areas;
  5. otherwise, by its external items: the margin column, level with their ports;
  6. the area without basis (none: rows of no functional area): the margin column, at the top.
Interfaces of the basis are lines between those items: they place nothing."""
from collections import OrderedDict

PAD = 12                    # around the blocks an area covers
MIN_W, MIN_H = 230, 128     # the least tile, in drawing units (about 150 x 85 px at 1440 x 900)
MARGIN_W, GAP = 236, 18     # the margin column left of the frame
STAGES = ('allocated', 'specified', 'implemented', 'verified')


def _bbox(rects):
    x0 = min(r[0] for r in rects); y0 = min(r[1] for r in rects)
    x1 = max(r[0] + r[2] for r in rects); y1 = max(r[1] + r[3] for r in rects)
    return [x0, y0, x1 - x0, y1 - y0]


def _grow(r, w, h, inside):
    x, y, rw, rh = r
    if rw < w:
        x -= (w - rw) / 2; rw = w
    if rh < h:
        y -= (h - rh) / 2; rh = h
    fx, fy, fw, fh = inside                      # kept inside the frame of the card
    x = min(max(x, fx + 6), fx + fw - 6 - rw)
    y = min(max(y, fy + 6), fy + fh - 6 - rh)
    return [x, y, rw, rh]


def _overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def place(M, view, area_defs, areas):
    """Area id -> {'box': [x, y, w, h], 'rule': ..., 'at': [the items that placed it]}; warnings."""
    nodes = {n['id']: n for n in view['nodes']}
    ports = {p['far']: p for p in view['ports']}
    parts = set(M.card_parts())
    frame = view['frame']
    bx0 = min(view['bounds'][0], frame[0])
    mx = bx0 - GAP - MARGIN_W                    # the margin column
    out, rfsoc_areas, margin, warn = OrderedDict(), [], [], []
    for a in areas:
        basis = (area_defs.get(a) or {}).get('basis') or []
        blocks = [b for b in basis if b in parts and b != M.rfsoc and b in nodes]
        ext = [b for b in basis if b in ports]
        if not basis:
            margin.append((a, None, 'none: no basis, margin', []))
        elif M.soi in basis:
            margin.append((a, ext, 'names the card: margin, by its external items', [M.soi] + ext))
        elif blocks:
            r = _bbox([[nodes[b]['x'], nodes[b]['y'], nodes[b]['w'], nodes[b]['h']] for b in blocks])
            r = [r[0] - PAD, r[1] - PAD, r[2] + 2 * PAD, r[3] + 2 * PAD]
            out[a] = {'box': _grow(r, MIN_W, MIN_H, frame), 'rule': 'card parts', 'at': blocks}
        elif M.rfsoc in basis and M.rfsoc in nodes:
            rfsoc_areas.append(a)
        elif ext:
            margin.append((a, ext, 'external items: margin', ext))
        else:
            margin.append((a, None, 'nothing drawn: margin', []))
            warn.append(f'overview: area {a} names nothing drawn on the card view')
    if rfsoc_areas:                              # inside the RFSoC, under its name, side by side
        n = nodes[M.rfsoc]
        x0, y0, w, h = n['x'] + 10, n['y'] + 52, n['w'] - 20, n['h'] - 62
        g = 10
        cw = (w - g * (len(rfsoc_areas) - 1)) / len(rfsoc_areas)
        for i, a in enumerate(rfsoc_areas):
            out[a] = {'box': [x0 + i * (cw + g), y0, cw, h], 'rule': 'the RFSoC, no other card part', 'at': [M.rfsoc]}
    # the margin column: an area with ports on the left side level with them; the others from the top down
    taken = []
    for a, ext, rule, at in sorted(margin, key=lambda m: m[1] is not None):
        left = [ports[e]['ly'] for e in (ext or []) if ports[e]['side'] == 'left']
        y = (sum(left) / len(left) - MIN_H / 2) if left else frame[1]
        r = [mx, y, MARGIN_W, MIN_H]
        while any(_overlap(r, t) for t in taken):
            r[1] += 12
        taken.append(r)
        out[a] = {'box': r, 'rule': rule, 'at': at}
    boxes = list(out.items())
    for i, (a, x) in enumerate(boxes):
        for b, y in boxes[i + 1:]:
            if _overlap(x['box'], y['box']):
                warn.append(f'overview: tiles {a} and {b} overlap')
    return OrderedDict((a, out[a]) for a in areas if a in out), warn


def payload(P, T):
    """The overview data the page embeds: the card view (drawing only), the tiles and their stage lists, the canvas."""
    import system                                 # needs the skill folder on sys.path (build.py puts it there)
    M, v = system.card_view(P)
    areas = list(P.graph)
    tiles, warn = place(M, v, P.area_defs, areas)
    by = T.by_area()
    keep = ('id', 'x', 'y', 'w', 'h', 'lines', 'sub', 'ext', 'soi', 'dev')
    view = {'frame': v['frame'], 'frameLabel': v.get('frameLabel') or '', 'bounds': v['bounds'],
            'nodes': [{k: n.get(k) for k in keep} for n in v['nodes']],
            'edges': [{'cat': e['cat'], 'pts': e['pts']} for e in v['edges']],
            'ports': [{'far': p['far'], 'lx': p['lx'], 'ly': p['ly'], 'anchor': p['anchor'], 'text': p['text']} for p in v['ports']],
            'connectors': [{'x': c['x'], 'y': c['y']} for c in v['connectors']]}
    xs = [v['bounds'][0], v['bounds'][0] + v['bounds'][2]] + [t['box'][0] for t in tiles.values()] + [t['box'][0] + t['box'][2] for t in tiles.values()]
    ys = [v['bounds'][1], v['bounds'][1] + v['bounds'][3]] + [t['box'][1] for t in tiles.values()] + [t['box'][1] + t['box'][3] for t in tiles.values()]
    canvas = [min(xs) - 8, min(ys) - 8, max(xs) - min(xs) + 16, max(ys) - min(ys) + 16]
    out = []
    for a, t in tiles.items():
        d = by[a]
        basis = (P.area_defs.get(a) or {}).get('basis') or []
        out.append({'id': a, 'box': [round(x, 1) for x in t['box']], 'rule': t['rule'], 'at': t['at'], 'basis': basis,
                    'total': d['sub'], **{s: d[s] for s in STAGES}})
    names = {k: system.short_of(it) for k, it in M.pt.items() if it['kind'] in ('element', 'external')}
    return {'view': view, 'tiles': out, 'canvas': canvas, 'names': names, 'soi': M.soi, 'rfsoc': M.rfsoc,
            'basis': f'{P.cfg["areas"]} (basis); {M.tree_file} (card view, system explorer card view); '
                     'leaf subrequirements and stages as the strip (traceability.py)'}, warn
