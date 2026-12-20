"""Geometry of the block-diagram views of the skeleton layer: automatic layout, orthogonal routing of the
interfaces around the blocks, labels and ports.

Provenance: `build.py` of the system explorer of an earlier project (work item WI-020, aeo-workdesk
`WI-020-sfu-system-explorer/explorer/`), its model, layout, router and builder, carried unchanged except: the
drawing category of an interface is the kind of its first flow item (system-views specification §3 rule 3), not a
category of the layout file; the presentation file replaces `layout.yaml` and holds no category; an interface of the
system of interest is drawn to the first element it is delegated to (the drawing only: the layer keeps its ends).
"""
import heapq
from collections import defaultdict
from pathlib import Path

KINDS = ("data", "signal", "clock", "control", "energy", "material")   # flow-item kinds, drawing order
G = 10                       # routing grid
STUB = 20                    # straight stub out of a box side
DENSE = 14                   # a view with more lines than this gets short tags, not full names
CTX = "CONTEXT"
T_TITLE, T_SUB, T_TAG, T_FULL, T_PORT = 16, 12, 11.5, 12.5, 13.5   # font sizes in user units (CSS keeps them in step)


def tw(text, size, mono=False):
    return len(text) * size * (0.61 if mono else 0.56)


def wrap(text, width, size, max_lines=3):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if tw(t, size) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines if len(lines) <= max_lines else None


# ---------------------------------------------------------------- model

class Model:
    def __init__(self, tree, layout):
        self.tree = tree
        self.items = {i["id"]: i for i in tree["items"]}
        self.nodes = [i["id"] for i in tree["items"] if i["kind"] in ("element", "external")]
        self.ifaces = [i for i in tree["items"] if i["kind"] == "interface"]
        self.parent = {n: self.items[n].get("parent") or CTX for n in self.nodes}
        self.children = defaultdict(list)
        soi = [n for n in self.nodes if self.items[n].get("soi")]
        for n in soi + [n for n in self.nodes if n not in soi]:
            self.children[self.parent[n]].append(n)
        self.soi = soi[0] if soi else None
        self.alias = layout.get("aliases", {})
        self.cat = {f["id"]: ((f.get("flow_items") or [{}])[0].get("kind") or "material") for f in self.ifaces}

    def chain(self, x):
        out = [x]
        while out[-1] != CTX:
            out.append(self.parent[out[-1]])
        return out

    def vis(self, c, x):
        """The child of container c on the path to x; 'SELF' when x is c; None when x is outside c."""
        if x == c:
            return "SELF"
        for a in self.chain(x):
            if a != CTX and self.parent[a] == c:
                return a
        return None

    def short(self, n):
        return self.alias.get(n, self.items[n]["name"])

    def containers(self):
        return [CTX] + [n for n in self.nodes if self.children.get(n)]

    def descendants(self, n):
        out = []
        for c in self.children.get(n, []):
            out += [c] + self.descendants(c)
        return out


def check_model(m, layout):
    """Errors of the presentation file against the model: a placed view, block, ghost, alias or tag that the layer lacks."""
    errors = []
    ids = set(m.items)
    for i in m.ifaces:
        for e in i.get("ends", []):
            if e not in ids:
                errors.append(f"interface {i['id']}: end {e} not in the layer")
    for v, spec in (layout.get("views") or {}).items():
        if v != CTX and v not in ids:
            errors.append(f"presentation view {v}: not in the layer")
            continue
        placed = set(spec["nodes"])
        want = set(m.children[v])
        for n in want - placed:
            errors.append(f"presentation view {v}: child {n} ({m.items[n]['name']}) not placed")
        for n in placed - want:
            errors.append(f"presentation view {v}: {n} is not a child of {v}")
        for n in spec.get("ghosts", {}):
            if n not in ids:
                errors.append(f"presentation view {v}: ghost {n} not in the layer")
    for n in layout.get("aliases", {}):
        if n not in ids:
            errors.append(f"alias {n}: not in the layer")
    for n in layout.get("tags", {}):
        if n not in ids:
            errors.append(f"tag {n}: not in the layer")
    return errors


# ---------------------------------------------------------------- automatic layout

def auto_layout(m, c, edges):
    kids = m.children[c]
    size = {}
    for k in kids:
        name = m.items[k]["name"]
        w, lines = 200, None
        for maxl in (2, 3, 4):
            w = 200
            while wrap(name, w - 28, T_TITLE, maxl) is None and w < 300:
                w += 10
            lines = wrap(name, w - 28, T_TITLE, maxl)
            if lines:
                break
        lines = lines or [m.short(k)]
        size[k] = (w, 50 + 20 * (len(lines) - 1) + (14 if sub_line(m, k) else 0))
    adj = defaultdict(set)
    succ = defaultdict(set)
    for _, a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
        succ[a].add(b)
    hub = max(kids, key=lambda k: len(adj[k]), default=None)
    if hub and len(kids) > 4 and len(adj[hub]) >= max(4, (len(kids) - 1) / 2):
        return hub_layout(kids, hub, size, adj)
    comps, seen = [], set()
    for k in kids:
        if k in seen or not adj[k]:
            continue
        stack, comp = [k], []
        seen.add(k)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        comps.append([x for x in kids if x in comp])
    isolated = [k for k in kids if not adj[k]]
    comps.sort(key=len, reverse=True)
    pos = {}
    y = 0
    width = 0
    gx, gy = 64, 44
    for comp in comps:
        layer = {}
        order = list(comp)
        for _ in range(len(comp)):           # longest path from sources, ends order as a hint only
            for a in order:
                for b in succ[a]:
                    if b in comp and layer.get(b, 0) < layer.get(a, 0) + 1 and layer.get(a, 0) < len(comp):
                        layer[b] = layer.get(a, 0) + 1
        cols = defaultdict(list)
        for k in comp:
            cols[layer.get(k, 0)].append(k)
        x = 0
        col_h = max(sum(size[k][1] for k in col) + gy * (len(col) - 1) for col in cols.values())
        for li in sorted(cols):
            col = cols[li]
            cw = max(size[k][0] for k in col)
            h = sum(size[k][1] for k in col) + gy * (len(col) - 1)
            yy = y + (col_h - h) / 2
            for k in col:
                pos[k] = [x + (cw - size[k][0]) / 2, yy, *size[k]]
                yy += size[k][1] + gy
            x += cw + gx
        width = max(width, x - gx)
        y += col_h + 90
    if isolated:
        ncol = 3 if len(isolated) > 4 else len(isolated)
        cw = max(size[k][0] for k in isolated)
        rh = max(size[k][1] for k in isolated)
        for i, k in enumerate(isolated):
            r, q = divmod(i, ncol)
            pos[k] = [q * (cw + 60), y + r * (rh + 50), cw, rh]
        width = max(width, ncol * (cw + 60) - 60)
        y += ((len(isolated) - 1) // ncol + 1) * (rh + 50) - 50
    else:
        y -= 90
    mx, my = 190, 130
    snap = lambda v: round(v / G) * G
    nodes = {k: [snap(p[0] + mx), snap(p[1] + my), snap(p[2]), snap(p[3])] for k, p in pos.items()}
    frame = [mx - 60, my - 60, snap(width + 120), snap(y + 120)]
    canvas = [snap(width + 2 * mx), snap(y + 2 * my)]
    return {"canvas": canvas, "frame": frame, "nodes": nodes, "ghosts": {}}


def frame_out(pos, width, y):
    """Nodes, frame and canvas of a layout whose block boxes are `pos`, `width` wide and `y` high."""
    mx, my = 190, 130
    snap = lambda v: round(v / G) * G
    nodes = {k: [snap(p[0] + mx), snap(p[1] + my), snap(p[2]), snap(p[3])] for k, p in pos.items()}
    frame = [mx - 60, my - 60, snap(width + 120), snap(y + 120)]
    canvas = [snap(width + 2 * mx), snap(y + 2 * my)]
    return {"canvas": canvas, "frame": frame, "nodes": nodes, "ghosts": {}}


def hub_layout(kids, hub, size, adj):
    """Layout of a container with one part connected to most others: that part in the middle, the others in
    columns on its left and right (two per side above 8 a side), in product-tree order; isolated parts below."""
    others = [k for k in kids if k != hub and adj[k]]
    isolated = [k for k in kids if k != hub and not adj[k]]
    half = (len(others) + 1) // 2
    sides = [others[:half], others[half:]]
    per_col = 8
    cols = []                                   # left columns, outermost first; then right columns
    left = [sides[0][i:i + per_col] for i in range(0, len(sides[0]), per_col)]
    right = [sides[1][i:i + per_col] for i in range(0, len(sides[1]), per_col)]
    gx, gy = 180, 60
    col_h = lambda col: sum(size[k][1] for k in col) + gy * (len(col) - 1)
    height = max([col_h(c) for c in left + right] + [size[hub][1]])
    pos, x = {}, 0
    for col in list(reversed(left)):
        cw = max(size[k][0] for k in col)
        yy = (height - col_h(col)) / 2
        for k in col:
            pos[k] = [x + (cw - size[k][0]) / 2, yy, *size[k]]
            yy += size[k][1] + gy
        x += cw + gx
    hw = size[hub][0] + 40
    hh = max(size[hub][1], height * 0.7)
    pos[hub] = [x, (height - hh) / 2, hw, hh]
    x += hw + gx
    for col in right:
        cw = max(size[k][0] for k in col)
        yy = (height - col_h(col)) / 2
        for k in col:
            pos[k] = [x + (cw - size[k][0]) / 2, yy, *size[k]]
            yy += size[k][1] + gy
        x += cw + gx
    width = x - gx
    y = height
    if isolated:
        y += 90
        ncol = min(len(isolated), 4)
        cw = max(size[k][0] for k in isolated)
        rh = max(size[k][1] for k in isolated)
        x0 = (width - (ncol * (cw + 60) - 60)) / 2
        for i, k in enumerate(isolated):
            r, q = divmod(i, ncol)
            pos[k] = [x0 + q * (cw + 60), y + r * (rh + 50), cw, rh]
        y += ((len(isolated) - 1) // ncol + 1) * (rh + 50) - 50
    return frame_out(pos, width, y)


def sub_line(m, n):
    it = m.items[n]
    if it.get("soi"):
        return "system of interest"
    if it["kind"] == "external":
        return "external system"
    if it.get("origin") == "developed":
        return "developed" + (f" · {it['owner']}" if it.get("owner") else "")
    return it.get("constraint", "")[:34] if it.get("constraint") else ""


# ---------------------------------------------------------------- router

class Router:
    def __init__(self, W, H):
        self.cols, self.rows = W // G + 1, H // G + 1
        self.blocked = set()
        self.use = defaultdict(int)          # (cell, orientation) -> count

    def block(self, rect, margin):
        x, y, w, h = rect
        for i in range(max(0, int((x - margin) // G)), min(self.cols, int((x + w + margin) // G) + 1)):
            for j in range(max(0, int((y - margin) // G)), min(self.rows, int((y + h + margin) // G) + 1)):
                px, py = i * G, j * G
                if x - margin <= px <= x + w + margin and y - margin <= py <= y + h + margin:
                    self.blocked.add((i, j))

    def route(self, s, sd, t, td, region=None):
        """A* from cell s (leaving in direction sd) to cell t (arriving in direction td)."""
        def ok(c):
            i, j = c
            if not (0 <= i < self.cols and 0 <= j < self.rows):
                return False
            if c in self.blocked and c not in (s, t):
                return False
            if region and not (region[0] <= i <= region[2] and region[1] <= j <= region[3]) and c not in (s, t):
                return False
            return True
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        h = lambda c: abs(c[0] - t[0]) + abs(c[1] - t[1])
        start = (s, sd)
        best = {start: 0}
        prev = {}
        pq = [(h(s), 0, start)]
        while pq:
            f, g, st = heapq.heappop(pq)
            if g > best.get(st, 1e18):
                continue
            c, d = st
            if c == t:
                path = [c]
                while st in prev:
                    st = prev[st]
                    path.append(st[0])
                return path[::-1], (g + (0 if d == td else 6))
            for nd in dirs:
                if nd == (-d[0], -d[1]):
                    continue
                n = (c[0] + nd[0], c[1] + nd[1])
                if not ok(n):
                    continue
                o = 0 if nd[1] == 0 else 1
                cost = 1 + 4 * self.use[(n, o)] + 0.6 * self.use[(n, 1 - o)] + (6 if nd != d else 0)
                if n == t and nd != td:
                    cost += 6
                ns = (n, nd)
                ng = g + cost
                if ng < best.get(ns, 1e18):
                    best[ns] = ng
                    prev[ns] = st
                    heapq.heappush(pq, (ng + h(n), ng, ns))
        return None, None

    def mark(self, cells):
        for a, b in zip(cells, cells[1:]):
            o = 0 if a[1] == b[1] else 1
            self.use[(a, o)] += 1
            self.use[(b, o)] += 1


def simplify(pts):
    out = []
    for p in pts:
        p = (round(p[0], 1), round(p[1], 1))
        if out and out[-1] == p:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if (a[0] == b[0] == p[0]) or (a[1] == b[1] == p[1]):
                out[-1] = p
                continue
        out.append(p)
    return [list(p) for p in out]


SIDES = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


def center(r):
    return (r[0] + r[2] / 2, r[1] + r[3] / 2)


def facing(ra, rb):
    (ax, ay), (bx, by) = center(ra), center(rb)
    dx, dy = bx - ax, by - ay
    if abs(dx) / (ra[2] + rb[2]) >= abs(dy) / (ra[3] + rb[3]):
        return "right" if dx > 0 else "left"
    return "bottom" if dy > 0 else "top"


def side_point(r, side, t):
    x, y, w, h = r
    if side == "left":
        return (x, y + t)
    if side == "right":
        return (x + w, y + t)
    if side == "top":
        return (x + t, y)
    return (x + t, y + h)


# ---------------------------------------------------------------- views

class Builder:
    def __init__(self, m, layout):
        self.m = m
        self.layout = layout
        self.geo = {}
        self.views = {}
        self.warnings = []

    def edges_of(self, c):
        m = self.m
        kids = set(m.children[c])
        internal, boundary, selfp = [], [], []
        for f in m.ifaces:
            a, b = f["ends"]
            va, vb = m.vis(c, a), m.vis(c, b)
            if va in kids and vb in kids and va != vb:
                internal.append((f, va, vb))
            elif va in kids and vb is None:
                boundary.append((f, va, b))
            elif vb in kids and va is None:
                boundary.append((f, vb, a))
            elif va == "SELF" and vb is None:
                selfp.append((f, b))
            elif vb == "SELF" and va is None:
                selfp.append((f, a))
            elif "SELF" in (va, vb) and (va in kids or vb in kids):
                self.warnings.append(f"view {c}: interface {f['id']} joins the container to its own part; not drawn")
        return internal, boundary, selfp

    def geometry(self, c):
        if c in self.geo:
            return self.geo[c]
        spec = (self.layout.get("views") or {}).get(c)
        if spec:
            g = {"canvas": spec["canvas"], "frame": spec.get("frame"),
                 "nodes": {k: list(v) for k, v in spec["nodes"].items()},
                 "ghosts": {k: list(v) for k, v in (spec.get("ghosts") or {}).items()}}
        else:
            internal, _, _ = self.edges_of(c)
            g = auto_layout(self.m, c, [(f, a, b) for f, a, b in internal])
            if c == CTX:
                g["frame"] = None            # the context has no enclosing block
        self.geo[c] = g
        return g

    def far_side(self, c, far):
        """Side of container c's frame where an interface to `far` leaves, from the parent view's geometry."""
        m = self.m
        p = m.parent.get(c, CTX)
        if c == CTX:
            return "left"
        pg = self.geometry(p)
        fl = m.vis(p, far)
        rect_c = pg["nodes"].get(c)
        rect_f = pg["nodes"].get(fl) or pg["ghosts"].get(fl)
        if rect_c and rect_f:
            return facing(rect_c, rect_f)
        return self.far_side(p, far)

    def far_rank(self, c, far):
        m = self.m
        p = m.parent.get(c, CTX)
        if c == CTX:
            return 0
        pg = self.geometry(p)
        fl = m.vis(p, far)
        r = pg["nodes"].get(fl) or pg["ghosts"].get(fl)
        return center(r) if r else (0, 0)

    def lifted(self, c, far):
        m = self.m
        p = m.parent.get(c, CTX)
        fl = m.vis(p, far) if c != CTX else None
        if fl in (None, "SELF"):
            return far
        return fl

    def build(self, c):
        m = self.m
        g = self.geometry(c)
        W, H = g["canvas"]
        frame = g["frame"]
        rects = dict(g["nodes"])
        ghosts = {}
        internal, boundary, selfp = self.edges_of(c)

        # ends: list of dicts {edge, rect key or port, side, ...}
        edges = []
        for f, a, b in internal:
            edges.append({"f": f, "a": a, "b": b, "kind": "internal"})
        ports_by_side = defaultdict(lambda: defaultdict(list))
        for f, inner, far in boundary:
            fl = self.lifted(c, far)
            if fl in g["ghosts"]:
                ghosts[fl] = g["ghosts"][fl]
                edges.append({"f": f, "a": inner, "b": fl, "kind": "ghost", "far": far})
            else:
                side = self.far_side(c, far)
                ports_by_side[side][fl].append(("edge", f, inner, far))
        for f, far in selfp:
            fl = self.lifted(c, far)
            if fl in g["ghosts"]:
                ghosts[fl] = g["ghosts"][fl]
                ports_by_side[facing(frame, g["ghosts"][fl])][fl].append(("self", f, None, far))
            else:
                ports_by_side[self.far_side(c, far)][fl].append(("self", f, None, far))
        for k, r in ghosts.items():
            rects[k] = r

        # frame ports
        ports = []
        port_end = {}
        if frame:
            fx, fy, fw, fh = frame
            for side, groups in ports_by_side.items():
                horiz = side in ("top", "bottom")
                keys = sorted(groups, key=lambda k: self.far_rank(c, k)[0 if horiz else 1])
                n_ifs = sum(len(groups[k]) for k in keys)
                length = fw if horiz else fh
                gap_in, gap_out = 20, 0
                total = n_ifs * gap_in
                slot = (length - 80) / max(1, len(keys))
                t0 = 40
                for gi, k in enumerate(keys):
                    lst = groups[k]
                    mid = t0 + slot * (gi + 0.5)
                    start = mid - (len(lst) - 1) * gap_in / 2
                    pts = []
                    for j, (typ, f, inner, far) in enumerate(lst):
                        t = round((start + j * gap_in) / G) * G
                        p = side_point(frame, side, t)
                        pts.append(p)
                        if typ == "edge":
                            port_end[f["id"]] = (p, side)
                            edges.append({"f": f, "a": inner, "b": None, "kind": "port", "far": far,
                                          "port": p, "pside": side})
                        else:
                            edges.append({"f": f, "a": None, "b": None, "kind": "self", "far": far,
                                          "port": p, "pside": side})
                    if k in ghosts:
                        continue
                    label = m.short(k)
                    ports.append({"side": side, "x": sum(p[0] for p in pts) / len(pts),
                                  "y": sum(p[1] for p in pts) / len(pts), "far": k, "text": label,
                                  "ids": [f["id"] for _, f, _, _ in lst], "span": [pts[0], pts[-1]]})

        # port label positions; labels that would overlap on one side are staggered outward
        if frame:
            fx, fy, fw, fh = frame
            for side in ("left", "right", "top", "bottom"):
                placed = []
                for pt in sorted([q for q in ports if q["side"] == side], key=lambda q: q["x"] if side in ("top", "bottom") else q["y"]):
                    w = tw(pt["text"], T_PORT) + 8
                    for row in range(4):
                        if side == "left":
                            box = (fx - 24 - w, pt["y"] - 10 - 0, w, 20)
                            box = (box[0], box[1] + 0, w, 20)
                            lx, ly, anchor = fx - 24, pt["y"] + 5, "end"
                        elif side == "right":
                            box = (fx + fw + 24, pt["y"] - 10, w, 20)
                            lx, ly, anchor = fx + fw + 24, pt["y"] + 5, "start"
                        elif side == "top":
                            ly = fy - 24 - row * 22
                            box = (pt["x"] - w / 2, ly - 15, w, 20)
                            lx, anchor = pt["x"], "middle"
                        else:
                            ly = fy + fh + 36 + row * 22
                            box = (pt["x"] - w / 2, ly - 15, w, 20)
                            lx, anchor = pt["x"], "middle"
                        if not any(overlaps(box, b) for b in placed) or side in ("left", "right"):
                            break
                    placed.append(box)
                    pt.update({"lx": lx, "ly": ly, "anchor": anchor, "row": row})

        # side assignment for box ends
        def other_rect(e, end):
            if end == "a":
                if e["b"] is not None:
                    return rects[e["b"]]
                px, py = e["port"]
                return (px - 1, py - 1, 2, 2)
            return rects[e["a"]]
        slots = defaultdict(list)       # (box, side) -> list of (sortkey, edge, end)
        for e in edges:
            for end in ("a", "b"):
                box = e[end]
                if box is None:
                    continue
                r = rects[box]
                o = other_rect(e, end)
                side = facing(r, o)
                oc = center(o)
                slots[(box, side)].append(((oc[0] if side in ("top", "bottom") else oc[1]), e, end))
        # a lone line between two facing sides whose spans overlap is drawn straight
        straight = {}
        for (box, side), lst in slots.items():
            if len(lst) != 1:
                continue
            _, e, end = lst[0]
            other = "b" if end == "a" else "a"
            ob = e[other]
            if ob is None:
                continue
            oside = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}[side]
            if len(slots.get((ob, oside), [])) != 1:
                continue
            r, o = rects[box], rects[ob]
            if side in ("left", "right"):
                lo, hi = max(r[1], o[1]) + G, min(r[1] + r[3], o[1] + o[3]) - G
                if hi - lo >= 0:
                    v = round((lo + hi) / 2 / G) * G
                    straight[(box, side)] = v - r[1]
                    straight[(ob, oside)] = v - o[1]
            else:
                lo, hi = max(r[0], o[0]) + G, min(r[0] + r[2], o[0] + o[2]) - G
                if hi - lo >= 0:
                    v = round((lo + hi) / 2 / G) * G
                    straight[(box, side)] = v - r[0]
                    straight[(ob, oside)] = v - o[0]
        for (box, side), lst in slots.items():
            if (box, side) in straight:
                _, e, end = lst[0]
                e[end + "pt"] = side_point(rects[box], side, straight[(box, side)])
                e[end + "side"] = side
                continue
            lst.sort(key=lambda t: t[0])
            r = rects[box]
            length = r[2] if side in ("top", "bottom") else r[3]
            n = len(lst)
            used = set()
            for i, (_, e, end) in enumerate(lst):
                t = round(length * (i + 1) / (n + 1) / G) * G
                t = min(max(t, G), length - G)
                while t in used and t + G < length:
                    t += G
                used.add(t)
                e[end + "pt"] = side_point(r, side, t)
                e[end + "side"] = side

        # routing
        R = Router(W, H)
        for k, r in rects.items():
            R.block(r, G)
        inside = None
        if frame:
            inside = (int(frame[0] // G) + 1, int(frame[1] // G) + 1,
                      int((frame[0] + frame[2]) // G) - 1, int((frame[1] + frame[3]) // G) - 1)
        order = {k: n for n, k in enumerate(KINDS)}

        def est(e):
            pa = e.get("apt") or e.get("port")
            pb = e.get("bpt") or e.get("port")
            return abs(pa[0] - pb[0]) + abs(pa[1] - pb[1])
        out_edges = []
        connectors = []
        for e in sorted(edges, key=lambda e: (order[m.cat[e["f"]["id"]]], est(e))):
            fid = e["f"]["id"]
            if e["kind"] == "self":
                p, side = e["port"], e["pside"]
                dx, dy = SIDES[side]
                pts = [[p[0] - dx * 34, p[1] - dy * 34], [p[0] + dx * 14, p[1] + dy * 14]]
                connectors.append({"x": p[0], "y": p[1], "id": fid})
                out_edges.append(self.edge_out(e, pts, "self"))
                continue
            pa, sa = e["apt"], e["aside"]
            da = SIDES[sa]
            sa_pt = (pa[0] + da[0] * STUB, pa[1] + da[1] * STUB)
            if e["kind"] == "port":
                pb, sb = e["port"], e["pside"]
                inward = tuple(-v for v in SIDES[sb])
                db = inward
            else:
                pb, sb = e["bpt"], e["bside"]
                db = SIDES[sb]
            sb_pt = (pb[0] + db[0] * STUB, pb[1] + db[1] * STUB)
            s = (round(sa_pt[0] / G), round(sa_pt[1] / G))
            t = (round(sb_pt[0] / G), round(sb_pt[1] / G))
            region = inside if e["kind"] in ("internal", "port") else None
            cells, _ = R.route(s, da, t, (-db[0], -db[1]), region)
            if cells is None:
                cells, _ = R.route(s, da, t, (-db[0], -db[1]), None)
            if cells is None:
                self.warnings.append(f"view {c}: no route for {fid}; drawn straight")
                cells = [s, t]
            R.mark(cells)
            pts = [pa, sa_pt] + [(i * G, j * G) for i, j in cells] + [sb_pt, pb]
            if e["kind"] == "port":
                dx, dy = SIDES[sb]
                pts.append((pb[0] + dx * 14, pb[1] + dy * 14))
                connectors.append({"x": pb[0], "y": pb[1], "id": fid})
            pts = simplify(pts)
            if e["kind"] == "ghost" and frame:
                hit = cross_frame(pts, frame)
                if hit:
                    connectors.append({"x": hit[0], "y": hit[1], "id": fid})
            out_edges.append(self.edge_out(e, pts, e["kind"]))

        # node boxes
        nodes = []
        for k, r in rects.items():
            it = m.items[k]
            ghost = k in ghosts
            name = it["name"]
            nparts = len(m.children.get(k, []))
            room = r[3] - 14 - (16 if nparts else 0)
            sub = sub_line(m, k)
            maxl = max(1, int(room // 20))
            lines = wrap(name, r[2] - 22, T_TITLE, maxl)
            if lines is None:
                lines = wrap(m.short(k), r[2] - 22, T_TITLE, maxl) or [m.short(k)]
            if sub and room - 20 * len(lines) < 16:
                sub = ""
            maxc = int((r[2] - 18) / (T_SUB * 0.61))
            if sub and len(sub) > maxc:
                sub = sub[:maxc - 1] + "…"
            nodes.append({"id": k, "x": r[0], "y": r[1], "w": r[2], "h": r[3], "ghost": ghost,
                          "lines": lines, "sub": sub,
                          "zoom": bool(nparts) and not ghost, "parts": nparts,
                          "dev": it.get("origin") == "developed", "ext": it["kind"] == "external"})

        # labels
        dense = len(out_edges) > DENSE
        taken = [(n["x"] - 4, n["y"] - 4, n["w"] + 8, n["h"] + 8) for n in nodes]
        for p in ports:
            taken.append(port_label_box(p, frame))
        for e in sorted(out_edges, key=lambda e: -seg_len_max(e["pts"])):
            text = (self.layout.get("tags", {}).get(e["id"]) if dense else None) or \
                (m.items[e["id"]]["name"] if not dense else None)
            if not text or e["kind"] == "self":
                continue
            lab = place_label(e["pts"], text, taken, T_FULL if not dense else T_TAG, mono=dense)
            if lab:
                e["label"] = lab
                taken.append(lab["box"])

        boxes = [(n["x"], n["y"], n["w"], n["h"]) for n in nodes] + [port_label_box(p, frame) for p in ports]
        if frame:
            boxes.append(tuple(frame))
        x0 = min([0] + [b_[0] - 16 for b_ in boxes]); y0 = min([0] + [b_[1] - 16 for b_ in boxes])
        x1 = max([W] + [b_[0] + b_[2] + 16 for b_ in boxes]); y1 = max([H] + [b_[1] + b_[3] + 16 for b_ in boxes])
        title = "System context" if c == CTX else m.items[c]["name"]
        crumbs = [] if c == CTX else [x for x in m.chain(c)[1:]][::-1]
        return {"id": c, "title": title, "canvas": [W, H], "bounds": [x0, y0, x1 - x0, y1 - y0], "frame": frame,
                "frameLabel": (m.items[c]["name"] if c != CTX else None),
                "nodes": nodes, "edges": out_edges, "ports": ports, "connectors": connectors,
                "crumbs": crumbs, "dense": dense,
                "noLinks": len(nodes) > 1 and not any(e["kind"] == "internal" for e in out_edges)}

    def edge_out(self, e, pts, kind):
        f = e["f"]
        return {"id": f["id"], "cat": self.m.cat[f["id"]], "pts": [list(p) for p in pts], "kind": kind,
                "a": e.get("a"), "b": e.get("b"), "far": e.get("far")}


def cross_frame(pts, frame):
    fx, fy, fw, fh = frame
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        for X in (fx, fx + fw):
            if y1 == y2 and min(x1, x2) < X < max(x1, x2) and fy <= y1 <= fy + fh:
                return (X, y1)
        for Y in (fy, fy + fh):
            if x1 == x2 and min(y1, y2) < Y < max(y1, y2) and fx <= x1 <= fx + fw:
                return (x1, Y)
    return None


def seg_len_max(pts):
    return max((abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(pts, pts[1:])), default=0)


def port_label_box(p, frame):
    w = tw(p["text"], T_PORT) + 6
    if "lx" in p:
        x = p["lx"] - (w if p["anchor"] == "end" else w / 2 if p["anchor"] == "middle" else 0)
        return (x, p["ly"] - 15, w, 20)
    if p["side"] == "left":
        return (frame[0] - 22 - w, p["y"] - 9, w, 18)
    if p["side"] == "right":
        return (frame[0] + frame[2] + 22, p["y"] - 9, w, 18)
    if p["side"] == "top":
        return (p["x"] - w / 2, frame[1] - 38, w, 18)
    return (p["x"] - w / 2, frame[1] + frame[3] + 20, w, 18)


def overlaps(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


def place_label(pts, text, taken, size, mono=False):
    w = tw(text, size, mono) + 10
    h = size + 6
    segs = sorted(zip(pts, pts[1:]), key=lambda s: -(abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1])))
    for a, b in segs:
        L = abs(a[0] - b[0]) + abs(a[1] - b[1])
        horiz = a[1] == b[1]
        need = w + 16 if horiz else h + 16
        if L < need:
            continue
        for frac in (0.5, 0.3, 0.7, 0.18, 0.82):
            mx = a[0] + (b[0] - a[0]) * frac
            my = a[1] + (b[1] - a[1]) * frac
            cands = []
            if horiz:
                cands = [(mx - w / 2, my - h / 2, "on")]
            else:
                cands = [(mx - w / 2, my - h / 2, "on")]
            for x, y, mode in cands:
                box = (x, y, w, h)
                if any(overlaps(box, t) for t in taken):
                    continue
                return {"text": text, "x": mx, "y": my, "w": w, "h": h, "box": box, "size": size}
    return None


# ---------------------------------------------------------------- page

def item_out(m, i):
    it = m.items[i]
    o = {k: it[k] for k in ("id", "kind", "name", "origin", "owner", "constraint", "note", "soi") if k in it}
    o["alias"] = m.alias.get(i)
    o["sources"] = it.get("sources", [])
    if it["kind"] == "interface":
        o["ends"] = it.get("ends_true", it["ends"])
        o["cat"] = m.cat.get(i)
        o["flow_items"] = it.get("flow_items", [])
        o["delegated_to"] = it.get("delegated_to", [])
    else:
        o["parent"] = m.parent[i]
        o["children"] = m.children.get(i, [])
        o["ifaces"] = [f["id"] for f in m.ifaces if i in f["ends"]]
        o["deep_ifaces"] = len([f for f in m.ifaces if set(f["ends"]) & set([i] + m.descendants(i))])
    return o


