# 휴티아 도면 작업대 보강(주철민 2026-12-11) — 카티아 Drafting 의 Broken View · Breakout View · 2D Geometry Creation · Dimensioning.
# hutia_drafting 끝에서 import 한 줄로 붙는다(geometry · P · paper_to_view · _render · delete_view · tree 를 감쌈).
#
#   깨진 뷰(Broken View)   add_break(dw, doc, vid, axis, a, b)   — 뷰 2D(실물 mm) x 또는 y 의 a~b 를 빼고 양쪽을 GAP(종이 mm)만 남기고 붙인다.
#       v["breaks"] = [{"axis": "x"|"y", "a", "b"}]. 3D 에서 그 판을 덜어 낸 입체를 투영하므로 숨은선 · 단면 빗금도 맞다.
#       치수는 실물 좌표로 재고 종이에는 줄인 자리에 그린다(카티아처럼 「깨져도 실제 길이」).
#   부분 단면(Breakout View)   add_breakout(dw, doc, vid, pts, depth=None)   — 뷰 2D 다각형 안을 보는 쪽에서 깊이 depth(mm)까지 파낸다.
#       v["breakouts"] = [{"pts": [[x, y]…], "depth"}]. 파낸 바닥(잘린 면)에 빗금, 테두리는 가는 프리핸드 선.
#   도면 위 2D 그리기   sheet["sketch"] = [{"id": "g1", "kind": "line"|"circle"|"arc"|"dim"|"ext", …, "view": 뷰 id 또는 None}]
#       좌표는 종이 mm. view 가 있으면 그 뷰 자리(pos)에서 잰 상대 좌표 — 뷰를 옮기면 같이 간다(카티아 「활성 뷰에 그리기」).
#       add_line · add_circle · add_arc · add_arc3 · add_dim(자동으로 실물 길이 — 뷰 척도 · 깨진 뷰 반영) · add_ext(치수 보조선)
#       edit_item · move_item · delete_item · pick_item(누른 자리에서 가장 가까운 것) · items(그릴 절대 좌표)
import math
import copy

import cadquery as cq

import hutia_drafting as DR
import hutia_drawing as D

GAP = 8.0          # 깨진 뷰 틈(종이 mm)
THIN = 0.18
STYLES = ("-", "--", "-.")


class DraftError(DR.DraftError):
    pass


# ───────── 깨진 뷰 · 부분 단면 기록 ─────────
def _bvid(dw, vid):
    v = DR.view(dw, vid)
    if v["type"] == "detail":
        raise DraftError("상세도는 깨거나 부분 단면을 넣을 수 없습니다 — 부모 뷰에 넣으세요")
    return v


def add_break(dw, doc, vid, axis, a, b):
    """깨진 뷰: 뷰 2D(실물) axis(x 가로 · y 세로) 좌표 a~b 를 뺀다. 여러 번 넣으면 여러 군데."""
    v = _bvid(dw, vid)
    axis = str(axis).lower()
    if axis not in ("x", "y"):
        raise DraftError("깨는 방향은 x(가로) 또는 y(세로)입니다")
    a, b = sorted((float(a), float(b)))
    if b - a < 1e-6:
        raise DraftError("깰 구간이 0 입니다")
    rb = _real_bounds(dw, doc, v)
    lo, hi = (rb[0], rb[2]) if axis == "x" else (rb[1], rb[3])
    if a <= lo + 1e-6 or b >= hi - 1e-6:
        raise DraftError(f"깰 구간은 뷰 안쪽이어야 합니다({lo:.1f} ~ {hi:.1f} 사이)")
    if any(br["axis"] != axis for br in v.get("breaks", [])):
        raise DraftError("한 뷰는 한 방향으로만 깹니다(카티아도 같음)")
    for br in v.get("breaks", []):
        if not (b <= br["a"] or a >= br["b"]):
            raise DraftError("이미 깬 구간과 겹칩니다")
    v.setdefault("breaks", []).append({"axis": axis, "a": a, "b": b})
    v["breaks"].sort(key=lambda q: q["a"])
    dw["steps"].append("Broken View")
    return v


def clear_breaks(dw, vid):
    v = DR.view(dw, vid); n = len(v.pop("breaks", []) or [])
    return n


def add_breakout(dw, doc, vid, pts, depth=None):
    """부분 단면: 뷰 2D(실물) 다각형 pts 안쪽을 보는 쪽 겉에서 depth mm 까지 파낸다(없으면 부품 두께 가운데까지)."""
    v = _bvid(dw, vid)
    pts = [[float(x), float(y)] for x, y in pts]
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-9:
        pts = pts[:-1]
    if len(pts) < 3:
        raise DraftError("부분 단면 테두리는 점이 셋 이상이어야 합니다")
    if abs(_area(pts)) < 1e-6:
        raise DraftError("부분 단면 테두리 넓이가 0 입니다")
    front, back = _depth_range(dw, doc, v)
    if depth is not None and not (0 < float(depth) < front - back):
        raise DraftError(f"깊이는 0 ~ {front - back:.1f} mm 사이로 주세요")
    v.setdefault("breakouts", []).append({"pts": pts, "depth": None if depth is None else float(depth)})
    dw["steps"].append("Breakout View")
    return v


def clear_breakouts(dw, vid):
    v = DR.view(dw, vid); n = len(v.pop("breakouts", []) or [])
    return n


def _area(pts):
    return sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts))) / 2


def _depth_range(dw, doc, v):
    """보는 쪽(dir) 으로 부품의 맨 앞 · 맨 뒤(dir 성분)."""
    solid, _ = DR.solid_of(doc, dw)
    bb = solid.val().BoundingBox()
    ds = [DR._dot((x, y, z), v["dir"]) for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)]
    return max(ds), min(ds)


def _L(solid):
    bb = solid.val().BoundingBox()
    return 2 * max(bb.xlen, bb.ylen, bb.zlen) + 40


def _slab(v, axis, a, b, L):
    n = v["xdir"] if axis == "x" else DR._up(v)
    other = DR._up(v) if axis == "x" else v["xdir"]
    pl = cq.Plane(origin=cq.Vector(*DR._mul(n, a)), xDir=cq.Vector(*other), normal=cq.Vector(*n))
    return cq.Workplane(pl).rect(2 * L, 2 * L).extrude(b - a)


def _prism(v, pts, t, L, smooth=False):
    """다각형(뷰 2D) → 보는 쪽 평면 t(dir 성분)에서 보는 쪽으로 L 만큼 민 기둥. smooth = 점들을 지나는 닫힌 스플라인(물결 테두리)."""
    p3 = [cq.Vector(*DR._add(DR.to3d(v, x, y), DR._mul(v["dir"], t))) for x, y in pts]
    if smooth:
        w = cq.Wire.assembleEdges([cq.Edge.makeSpline(p3, periodic=True)])
    else:
        w = cq.Wire.makePolygon(p3 + [p3[0]])
    f = cq.Face.makeFromWires(w)
    return cq.Workplane(obj=cq.Solid.extrudeLinear(f, cq.Vector(*DR._mul(v["dir"], L))))


def wavy(pts, scale=1.0, amp=0.55, wave=6.0):
    """부분 단면 테두리 → 손으로 그린 듯한 물결 점들(뷰 2D 실물 mm). amp · wave 는 종이 mm(척도로 나눠 실물로).
    변마다 물결 수를 정수로 맞추고 꼭짓점에서 0 으로 줄여 모서리가 제자리에 남는다. 같은 테두리면 늘 같은 물결."""
    a_r, w_r = amp / scale, wave / scale
    out = []; n = len(pts)
    seed = sum((i + 1) * (x * 0.37 + y * 0.61) for i, (x, y) in enumerate(pts))
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        L = math.dist(a, b)
        if L < 1e-9:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        k = max(1, round(L / w_r))                    # 이 변의 물결 수
        m = max(4, k * 6)                             # 물결 하나에 점 6개
        ph = (seed + i * 1.7) % (2 * math.pi)
        for j in range(m):
            t = j / m
            env = math.sin(math.pi * t) ** 0.6        # 꼭짓점 쪽은 잦아듦
            h = a_r * env * (0.8 * math.sin(2 * math.pi * k * t) + 0.2 * math.sin(2 * math.pi * (2 * k + 1) * t + ph))
            out.append((a[0] + (b[0] - a[0]) * t - uy * h, a[1] + (b[1] - a[1]) * t + ux * h))
    return out


def _cut_solid(dw, doc, v, wave=False):
    """깨진 판 · 부분 단면 기둥을 덜어 낸 입체와 부분 단면 바닥 평면들(dir 성분 t). wave = 부분 단면 테두리를 물결로."""
    solid, _ = DR.solid_of(doc, dw)
    L = _L(solid); s = solid; planes = []
    front, back = _depth_range(dw, doc, v)
    for bo in v.get("breakouts", []) or []:
        d = bo["depth"] if bo.get("depth") is not None else (front - back) / 2
        t = front - d
        cut = None
        if wave:
            try:
                cut = s.cut(_prism(v, wavy(bo["pts"], DR.vscale(dw, v)), t, L, smooth=True))
                if not cut.vals() or not cut.val().isValid():
                    cut = None
            except Exception:
                cut = None
        s = cut if cut is not None else s.cut(_prism(v, bo["pts"], t, L))
        planes.append(t)
    for br in v.get("breaks", []) or []:
        s = s.cut(_slab(v, br["axis"], br["a"], br["b"], L))
    if not s.vals():
        raise DraftError("덜어 내고 나니 남은 모양이 없습니다")
    return s, planes


def loops_on(shape, p0, n, v):
    """잘린 면(평면 p0 · 법선 n)의 고리 → 뷰 2D 점들. 모서리를 고리 차례대로(BRepTools_WireExplorer) 읽는다 —
    곧은 모서리만 있는 고리도 꼭짓점을 빠뜨리지 않는다(QuasiUniformDeflection 은 사각 고리를 세모로 줄이기도 함)."""
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.TopAbs import TopAbs_REVERSED
    loops = []
    for f in shape.Faces():
        if f.geomType() != "PLANE":
            continue
        c = f.Center(); fn = f.normalAt(c)
        if abs(DR._dot((c.x - p0[0], c.y - p0[1], c.z - p0[2]), n)) > 1e-4 or DR._dot((fn.x, fn.y, fn.z), n) < 0.999:
            continue
        for w in [f.outerWire()] + list(f.innerWires()):
            pts = []
            ex = BRepTools_WireExplorer(w.wrapped)
            while ex.More():
                e = cq.Edge(ex.Current())
                k = 1 if e.geomType() == "LINE" else (36 if e.geomType() in ("CIRCLE", "ELLIPSE") else max(36, int(e.Length() * 4)))
                ts = [i / k for i in range(k + 1)]
                if ex.Current().Orientation() == TopAbs_REVERSED:
                    ts = ts[::-1]
                seg = [e.positionAt(t) for t in ts]
                for q in (seg if not pts else seg[1:]):
                    pts.append(DR.to2d(v, (q.x, q.y, q.z)))
                ex.Next()
            if len(pts) >= 3:
                loops.append(pts)
    return loops


# ───────── 기하 · 좌표(감싸기) ─────────
_orig_geometry, _orig_P, _orig_p2v, _orig_render = DR.geometry, DR.P, DR.paper_to_view, DR._render
_orig_delete, _orig_tree, _orig_frame = DR.delete_view, DR.tree, DR.frame


def _special(v):
    return bool(v.get("breaks") or v.get("breakouts")) and v["type"] != "detail"


def geometry(dw, doc, v):
    if not _special(v):
        return _orig_geometry(dw, doc, v)
    solid, sk = DR.solid_of(doc, dw)
    g_key = DR._key("more2", sk, {k: v[k] for k in v if k not in ("pos", "name")}, DR.vscale(dw, v))
    if g_key in DR._CACHE:
        return DR._CACHE[g_key]
    s, planes = _cut_solid(dw, doc, v)
    poly = D.needs_poly(s.val().wrapped)
    out = {"vis": [], "hid": [], "loops": [], "shape": s}
    if v["type"] == "section":
        half = DR._half(s, v["p0"], v["dir"], v["xdir"])
        out["vis"] = D.project_both(half.val().wrapped, v["dir"], v["xdir"], poly)[0]
        out["loops"] = loops_on(half.val(), v["p0"], v["dir"], v)
        out["shape"] = half
    else:
        out["vis"], out["hid"] = D.project_both(s.val().wrapped, v["dir"], v["xdir"], poly)
    if planes:   # 부분 단면 바닥 빗금 — 물결 기둥으로 판 입체의 바닥(테두리가 물결 선과 딱 맞음)
        try:
            sw, _ = _cut_solid(dw, doc, v, wave=True)
            if v["type"] == "section":
                sw = DR._half(sw, v["p0"], v["dir"], v["xdir"])
        except Exception:
            sw = out["shape"]
        for t in planes:
            out["loops"] += loops_on(sw.val(), DR._mul(v["dir"], t), v["dir"], v)
    out["vis"] = _drop_break_edges(out["vis"], v); out["hid"] = _drop_break_edges(out["hid"], v)
    out["wavy"] = [wavy(bo["pts"], DR.vscale(dw, v)) for bo in v.get("breakouts") or []]
    if out["wavy"]:   # 파낸 벽(곧은 테두리)이 투영된 굵은 선은 빼고 가는 물결 선(_render)으로. 테두리에서 끝나는 선은 물결까지 늘이거나 줄임
        polys = [list(map(tuple, bo["pts"])) for bo in v["breakouts"]]
        for k in ("vis", "hid"):
            out[k] = [_snap_to_wave(l, polys, out["wavy"]) for l in _drop_on_wave(out[k], polys, 1e-3)]
    rb = D._bounds(out["vis"] + out["hid"]) if (out["vis"] or out["hid"]) else (0, 0, 1, 1)
    out["bounds"] = rb            # 실물 좌표 — 자동 치수가 실제 길이를 잰다(종이 자리는 P · frame 이 줄여 놓음)
    out["broken"] = bool(v.get("breaks"))
    DR._CACHE[g_key] = out
    return out


def _wave_d(p, wl):
    return min(_seg_d(p, wl[i - 1], wl[i]) for i in range(len(wl)))


def _drop_on_wave(lines, waves, tol):
    """테두리(닫힌 점 목록) 위에 거의 다 놓인 선(파낸 벽의 투영)은 뺀다."""
    waves = [list(w) + [w[0]] for w in waves]
    out = []
    for l in lines:
        pts = list(l) + [((l[i][0] + l[i + 1][0]) / 2, (l[i][1] + l[i + 1][1]) / 2) for i in range(len(l) - 1)]
        on = any(sum(_wave_d(p, wl) <= tol for p in pts) >= 0.9 * len(pts) for wl in waves)
        if not on:
            out.append(l)
    return out


def _hit(p, d, a, b):
    """반직선 p + t·d 와 선분 a-b 의 t(없으면 None)."""
    ex, ey = b[0] - a[0], b[1] - a[1]
    den = d[0] * ey - d[1] * ex
    if abs(den) < 1e-12:
        return None
    t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
    u = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
    return t if -1e-9 <= u <= 1 + 1e-9 else None


def _snap_to_wave(l, polys, waves, tol=1e-3):
    """곧은 테두리 위에서 끝나는 선의 끝을 같은 방향으로 물결 선까지 옮긴다(가장 가까운 만남)."""
    l = [tuple(p) for p in l]
    if len(l) < 2:
        return l
    for end in (0, -1):
        e = l[end]; q = l[1] if end == 0 else l[-2]
        for poly, wl in zip(polys, waves):
            if _wave_d(e, poly + [poly[0]]) > tol:
                continue
            L = math.dist(q, e)
            if L < 1e-9:
                break
            d = ((e[0] - q[0]) / L, (e[1] - q[1]) / L)
            ts = [t for i in range(len(wl)) for t in [_hit(e, d, wl[i - 1], wl[i])] if t is not None and t > -L + 1e-6]
            if ts:
                t = min(ts, key=abs)
                l[end] = (e[0] + d[0] * t, e[1] + d[1] * t)
            break
    return l


def _drop_break_edges(lines, v, tol=1e-3):
    """깬 자리의 곧은 자른 모서리(종이에선 깨진 선으로 대신 그림)는 뺀다."""
    brs = v.get("breaks") or []
    if not brs:
        return lines
    k = 0 if brs[0]["axis"] == "x" else 1
    cuts = [br["a"] for br in brs] + [br["b"] for br in brs]
    return [l for l in lines if not any(all(abs(p[k] - c) < tol for p in l) for c in cuts)]


def _gap(dw, v):
    return GAP / DR.vscale(dw, v)


def compress(dw, v, a, b):
    """실물 뷰 2D → 깨진 뷰 2D(빠진 구간을 틈 GAP 으로 줄임)."""
    brs = v.get("breaks") or []
    if not brs or v["type"] == "detail":
        return a, b
    k = 0 if brs[0]["axis"] == "x" else 1
    q = [a, b]; x = q[k]; g = _gap(dw, v); shift = 0.0
    for br in brs:   # 작은 것부터
        lo, hi = br["a"], br["b"]
        if x <= lo:
            break
        if x < hi:
            shift += (x - lo) * (1 - g / (hi - lo)); break
        shift += (hi - lo) - g
    q[k] = x - shift
    return q[0], q[1]


def expand(dw, v, a, b):
    """compress 의 반대(종이 → 실물)."""
    brs = v.get("breaks") or []
    if not brs or v["type"] == "detail":
        return a, b
    k = 0 if brs[0]["axis"] == "x" else 1
    q = [a, b]; xc = q[k]; g = _gap(dw, v); shift = 0.0
    for br in brs:
        lo, hi = br["a"], br["b"]
        clo = lo - shift
        if xc <= clo:
            break
        if xc < clo + g:
            q[k] = lo + (xc - clo) / g * (hi - lo); return q[0], q[1]
        shift += (hi - lo) - g
    q[k] = xc + shift
    return q[0], q[1]


def _cbounds(dw, v, rb):
    x0, y0 = compress(dw, v, rb[0], rb[1]); x1, y1 = compress(dw, v, rb[2], rb[3])
    return (x0, y0, x1, y1)


def _real_bounds(dw, doc, v):
    return geometry(dw, doc, v)["bounds"]


def _broken(v):
    return bool(v.get("breaks")) and v["type"] != "detail"


def P(dw, doc, v):
    """실물 뷰 2D → 종이. 깨진 뷰는 줄인 좌표의 가운데를 뷰 자리에."""
    if not _broken(v):
        return _orig_P(dw, doc, v)
    s = DR.vscale(dw, v); x0, y0, x1, y1 = _cbounds(dw, v, _real_bounds(dw, doc, v))
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2; cx, cy = v["pos"]

    def f(a, b):
        qa, qb = compress(dw, v, a, b)
        return (cx + (qa - mx) * s, cy + (qb - my) * s)
    return f


def paper_to_view(dw, doc, v, x, y):
    if not _broken(v):
        return _orig_p2v(dw, doc, v, x, y)
    s = DR.vscale(dw, v); x0, y0, x1, y1 = _cbounds(dw, v, _real_bounds(dw, doc, v))
    cx, cy = v["pos"]
    return expand(dw, v, (x0 + x1) / 2 + (x - cx) / s, (y0 + y1) / 2 + (y - cy) / s)


def frame(dw, doc, v):
    if not _broken(v):
        return _orig_frame(dw, doc, v)
    s = DR.vscale(dw, v); x0, y0, x1, y1 = _cbounds(dw, v, _real_bounds(dw, doc, v))
    w, h = (x1 - x0) * s, (y1 - y0) * s; cx, cy = v["pos"]
    return (cx - w / 2 - 3, cy - h / 2 - 3 - DR.LABEL_H, cx + w / 2 + 3, cy + h / 2 + 3)


def delete_view(dw, vid):
    gone = _orig_delete(dw, vid)
    S = DR.sheet(dw)
    S["sketch"] = [it for it in S.get("sketch", []) if it.get("view") not in gone]
    return gone


def tree(dw):
    out = []
    for depth, text, vid in _orig_tree(dw):
        if vid:
            v = next((o for s in dw["sheets"] for o in s["views"] if o["id"] == vid), None)
            if v is not None and v.get("breaks"):
                text += f"  ⟋ 깨짐 {len(v['breaks'])}"
            if v is not None and v.get("breakouts"):
                text += f"  ◔ 부분 단면 {len(v['breakouts'])}"
        out.append((depth, text, vid))
    if any(s.get("sketch") for s in dw["sheets"]):   # 시트마다 2D 그림 줄 수
        res = []
        for depth, text, vid in out:
            res.append((depth, text, vid))
        k = 0
        for i, s in enumerate(dw["sheets"]):
            if s.get("sketch"):
                at = next((j for j, (d, t, _) in enumerate(res) if d == 1 and t.startswith(s["name"])), None)
                if at is not None:
                    end = at + 1
                    while end < len(res) and res[end][0] >= 2:
                        end += 1
                    res.insert(end, (2, f"2D 그림(Geometry) {len(s['sketch'])}개", None)); k += 1
        out = res
    return out


# ───────── 도면 위 2D 그리기 ─────────
def _items(dw):
    return DR.sheet(dw).setdefault("sketch", [])


def _new_id(dw):
    used = {it["id"] for s in dw["sheets"] for it in s.get("sketch", [])}
    i = 1
    while f"g{i}" in used:
        i += 1
    return f"g{i}"


def _origin(dw, it):
    if it.get("view"):
        try:
            return tuple(DR.view(dw, it["view"])["pos"])
        except DR.DraftError:
            return (0.0, 0.0)
    return (0.0, 0.0)


def _rel(dw, view, p):
    o = (0.0, 0.0) if not view else tuple(DR.view(dw, view)["pos"])
    return [float(p[0]) - o[0], float(p[1]) - o[1]]


def _add(dw, it):
    it["id"] = _new_id(dw); _items(dw).append(it); dw["steps"].append("2D Geometry")
    return it


def add_line(dw, p, q, view=None, style="-", lw=0.35):
    if math.dist(p, q) < 1e-6:
        raise DraftError("선 두 점이 같습니다")
    if style not in STYLES:
        raise DraftError(f"선 모양은 {', '.join(STYLES)} 가운데 하나")
    return _add(dw, {"kind": "line", "view": view, "p": _rel(dw, view, p), "q": _rel(dw, view, q), "style": style, "lw": float(lw)})


def add_circle(dw, c, r, view=None, style="-", lw=0.35):
    if float(r) <= 0:
        raise DraftError("반지름은 0 보다 커야 합니다")
    return _add(dw, {"kind": "circle", "view": view, "c": _rel(dw, view, c), "r": float(r), "style": style, "lw": float(lw)})


def add_arc(dw, c, r, a0, a1, view=None, style="-", lw=0.35):
    """호: 가운데 c · 반지름 r · 시작각 a0 → 끝각 a1(도, 반시계)."""
    if float(r) <= 0:
        raise DraftError("반지름은 0 보다 커야 합니다")
    return _add(dw, {"kind": "arc", "view": view, "c": _rel(dw, view, c), "r": float(r), "a0": float(a0), "a1": float(a1),
                     "style": style, "lw": float(lw)})


def arc3(p1, p2, p3):
    """세 점을 지나는 호 → (가운데, 반지름, 시작각, 끝각) — p1 에서 p2 를 지나 p3 로."""
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-9:
        raise DraftError("세 점이 한 줄 위에 있어 호를 만들 수 없습니다")
    ux = ((x1 ** 2 + y1 ** 2) * (y2 - y3) + (x2 ** 2 + y2 ** 2) * (y3 - y1) + (x3 ** 2 + y3 ** 2) * (y1 - y2)) / d
    uy = ((x1 ** 2 + y1 ** 2) * (x3 - x2) + (x2 ** 2 + y2 ** 2) * (x1 - x3) + (x3 ** 2 + y3 ** 2) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    ang = lambda x, y: math.degrees(math.atan2(y - uy, x - ux)) % 360
    a1, a2, a3 = ang(x1, y1), ang(x2, y2), ang(x3, y3)
    ccw = (a2 - a1) % 360 < (a3 - a1) % 360
    return (ux, uy), r, (a1, a3) if ccw else (a3, a1)


def add_arc3(dw, p1, p2, p3, view=None, style="-", lw=0.35):
    c, r, (a0, a1) = arc3(p1, p2, p3)
    return add_arc(dw, c, r, a0, a1, view, style, lw)


def add_dim(dw, doc, p, q, off=8.0, kind="aligned", view=None, text=None, tol=None):
    """치수: p · q(종이) 사이. kind aligned(두 점 방향) · h(가로) · v(세로). off = 치수선 띄움(종이 mm, 부호로 쪽).
    글자는 text 가 없으면 실물 길이(뷰에 붙였으면 그 뷰 척도 · 깨진 뷰 반영, 아니면 시트 척도)."""
    if kind not in ("aligned", "h", "v"):
        raise DraftError("치수 종류는 aligned · h · v")
    if math.dist(p, q) < 1e-6:
        raise DraftError("치수 두 점이 같습니다")
    it = {"kind": "dim", "view": view, "p": _rel(dw, view, p), "q": _rel(dw, view, q), "off": float(off), "dkind": kind,
          "text": text, "tol": tol}
    _add(dw, it)
    it["value"] = dim_value(dw, doc, it)
    return it


def add_ext(dw, p, q, view=None):
    """치수 보조선(Extension Line): 모양 p 에서 1 mm 띄워 q 를 2 mm 지나도록 가는 선."""
    if math.dist(p, q) < 1e-6:
        raise DraftError("보조선 두 점이 같습니다")
    return _add(dw, {"kind": "ext", "view": view, "p": _rel(dw, view, p), "q": _rel(dw, view, q)})


def item(dw, gid):
    for it in _items(dw):
        if it["id"] == gid:
            return it
    raise DraftError(f"2D 그림 「{gid}」 가 없습니다")


def abs_pt(dw, it, key):
    o = _origin(dw, it)
    return (it[key][0] + o[0], it[key][1] + o[1])


def edit_item(dw, doc, gid, **kw):
    """고치기 — 점(p · q · c)은 종이 절대 좌표로 준다."""
    it = item(dw, gid)
    for k, v in kw.items():
        if k in ("p", "q", "c"):
            it[k] = _rel(dw, it.get("view"), v)
        elif k in ("r", "a0", "a1", "off", "lw"):
            if k == "r" and float(v) <= 0:
                raise DraftError("반지름은 0 보다 커야 합니다")
            it[k] = float(v)
        elif k in ("style", "text", "tol", "dkind"):
            it[k] = v
        else:
            raise DraftError(f"고칠 수 없는 칸: {k}")
    if it["kind"] == "dim":
        it["value"] = dim_value(dw, doc, it)
    return it


def move_item(dw, gid, dx, dy):
    it = item(dw, gid)
    for k in ("p", "q", "c"):
        if k in it:
            it[k] = [it[k][0] + dx, it[k][1] + dy]
    return it


def delete_item(dw, gid):
    item(dw, gid)
    S = DR.sheet(dw); S["sketch"] = [it for it in S["sketch"] if it["id"] != gid]
    return gid


def dim_value(dw, doc, it):
    """치수 실물 값(mm)."""
    p, q = abs_pt(dw, it, "p"), abs_pt(dw, it, "q")
    if it.get("view") and doc is not None:
        v = DR.view(dw, it["view"])
        a, b = DR.paper_to_view(dw, doc, v, *p), DR.paper_to_view(dw, doc, v, *q)
    else:
        s = DR.sheet(dw)["scale"] or 1.0
        a, b = (p[0] / s, p[1] / s), (q[0] / s, q[1] / s)
    k = it.get("dkind", "aligned")
    if k == "h":
        return abs(b[0] - a[0])
    if k == "v":
        return abs(b[1] - a[1])
    return math.dist(a, b)


def dim_label(it):
    if it.get("text"):
        return str(it["text"])
    s = D._n(it.get("value", 0.0))
    return s + (f" {it['tol']}" if it.get("tol") else "")


def _arc_pts(c, r, a0, a1, n=None):
    sweep = (a1 - a0) % 360 or 360
    n = n or max(8, int(sweep / 5))
    return [(c[0] + r * math.cos(math.radians(a0 + sweep * i / n)), c[1] + r * math.sin(math.radians(a0 + sweep * i / n))) for i in range(n + 1)]


def _dim_geo(p, q, off, kind):
    """치수선 두 끝(a, b)과 보조선 바깥 방향 단위 벡터."""
    if kind == "h":
        base = max(p[1], q[1]) if off >= 0 else min(p[1], q[1])
        a, b = (p[0], base + off), (q[0], base + off)
    elif kind == "v":
        base = max(p[0], q[0]) if off >= 0 else min(p[0], q[0])
        a, b = (base + off, p[1]), (base + off, q[1])
    else:
        dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy)
        nx, ny = -dy / L, dx / L
        a, b = (p[0] + nx * off, p[1] + ny * off), (q[0] + nx * off, q[1] + ny * off)
    return a, b


def draw_item(sh, dw, it):
    """종이(D.Sheet)에 그리기. 돌려주는 것: 그 그림이 차지한 점들(고르기용)."""
    k = it["kind"]
    if k == "line":
        p, q = abs_pt(dw, it, "p"), abs_pt(dw, it, "q")
        sh.line([p, q], it.get("lw", 0.35), it.get("style", "-"), "black", "SKETCH"); return [p, q]
    if k == "circle":
        c = abs_pt(dw, it, "c"); pts = _arc_pts(c, it["r"], 0, 360, 72)
        sh.line(pts, it.get("lw", 0.35), it.get("style", "-"), "black", "SKETCH"); return pts
    if k == "arc":
        c = abs_pt(dw, it, "c"); pts = _arc_pts(c, it["r"], it["a0"], it["a1"])
        sh.line(pts, it.get("lw", 0.35), it.get("style", "-"), "black", "SKETCH"); return pts
    if k == "ext":
        p, q = abs_pt(dw, it, "p"), abs_pt(dw, it, "q")
        L = math.dist(p, q); ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        a = (p[0] + ux * min(1.0, L / 3), p[1] + uy * min(1.0, L / 3)); b = (q[0] + ux * 2, q[1] + uy * 2)
        sh.line([a, b], THIN, "-", D.GREEN, "DIM"); return [p, q]
    if k == "dim":
        p, q = abs_pt(dw, it, "p"), abs_pt(dw, it, "q")
        a, b = _dim_geo(p, q, it.get("off", 8.0), it.get("dkind", "aligned"))
        for s0, e0 in ((p, a), (q, b)):   # 보조선: 모양에서 1 mm 띄우고 치수선 2 mm 지나
            L = math.dist(s0, e0)
            if L > 1e-6:
                ux, uy = (e0[0] - s0[0]) / L, (e0[1] - s0[1]) / L
                sh.line([(s0[0] + ux * min(1.0, L / 3), s0[1] + uy * min(1.0, L / 3)), (e0[0] + ux * 2, e0[1] + uy * 2)], THIN, color=D.GREEN, layer="DIM")
        sh.line([a, b], THIN, color=D.GREEN, layer="DIM"); sh.arrow(a, b); sh.arrow(b, a)
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if ang > 90 or ang <= -90:
            ang += 180
        nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
        sh.text((a[0] + b[0]) / 2 + nx, (a[1] + b[1]) / 2 + ny, dim_label(it), 3.0, "center", "bottom", ang, D.GREEN, "DIM")
        return [p, q, a, b, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)]
    return []


def _seg_d(pt, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]; L2 = ax * ax + ay * ay
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((pt[0] - a[0]) * ax + (pt[1] - a[1]) * ay) / L2))
    return math.hypot(pt[0] - a[0] - ax * t, pt[1] - a[1] - ay * t)


def pick_item(dw, x, y, tol=1.5):
    """종이 (x, y) 에서 tol mm 안 가장 가까운 2D 그림 id."""
    best = None
    for it in _items(dw):
        sh = D.Sheet(DR.sheet(dw)["format"])
        pts = draw_item(sh, dw, it)
        segs = []
        if it["kind"] in ("circle", "arc"):
            segs = list(zip(pts, pts[1:]))
        elif it["kind"] == "dim":
            segs = [(pts[2], pts[3]), (pts[0], pts[2]), (pts[1], pts[3])]
        else:
            segs = [(pts[0], pts[1])]
        d = min(_seg_d((x, y), a, b) for a, b in segs)
        if d <= tol and (best is None or d < best[0]):
            best = (d, it["id"])
    return best and best[1]


# ───────── 그리기(감싸기) ─────────
def _zigzag(p, q, n=None, amp=1.6):
    """깨진 선(가는 지그재그) p → q."""
    L = math.dist(p, q)
    if L < 1e-6:
        return [p, q]
    ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L; nx, ny = -uy, ux
    pts = [p]; mid = L / 2
    for s, h in ((mid - 2.5, 0), (mid - 1.2, amp), (mid + 1.2, -amp), (mid + 2.5, 0)):
        pts.append((p[0] + ux * s + nx * h, p[1] + uy * s + ny * h))
    pts.append(q)
    return pts


def _freehand(pts, amp=0.5):
    """(옛것 — 점 간격이 물결 주기와 맞아 곧은 선이 되던 것. 지금은 wavy 를 쓴다.)"""
    out = []
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        L = math.dist(a, b); m = max(2, int(L / 3))
        ux, uy = ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1e-9 else (0, 0)
        for k in range(m):
            t = k / m; w = amp * math.sin(t * math.pi * 2 * max(1, m // 2))
            out.append((a[0] + (b[0] - a[0]) * t - uy * w, a[1] + (b[1] - a[1]) * t + ux * w))
    out.append(out[0])
    return out


def _render(dw, doc):
    sh = _orig_render(dw, doc)
    S = DR.sheet(dw)
    marks = {"breaks": 0, "breakouts": 0, "sketch": 0}
    for v in S["views"]:
        if v["type"] == "detail":
            continue
        Pv = P(dw, doc, v)
        if v.get("breaks"):
            rb = _real_bounds(dw, doc, v)
            for br in v["breaks"]:
                for c in (br["a"], br["b"]):
                    if br["axis"] == "x":
                        p0, p1 = Pv(c, rb[1]), Pv(c, rb[3])
                        p0, p1 = (p0[0], p0[1] - 3), (p1[0], p1[1] + 3)
                    else:
                        p0, p1 = Pv(rb[0], c), Pv(rb[2], c)
                        p0, p1 = (p0[0] - 3, p0[1]), (p1[0] + 3, p1[1])
                    sh.line(_zigzag(p0, p1), THIN, "-", "black", "BREAK")
                marks["breaks"] += 1
        if v.get("breakouts"):
            for wl in geometry(dw, doc, v).get("wavy") or []:
                pp = [Pv(a, b) for a, b in wl]
                sh.line(pp + [pp[0]], THIN, "-", "black", "BREAK")
                marks["breakouts"] += 1
    for it in S.get("sketch", []):
        if it["kind"] == "dim":   # 뷰를 옮기거나 척도 · 깨기가 바뀌어도 실물 값을 다시 잰다
            try:
                it["value"] = dim_value(dw, doc, it)
            except DR.DraftError:
                pass
        draw_item(sh, dw, it); marks["sketch"] += 1
    sh.meta.update(marks)
    sh.meta["tree"] = [t for _, t, _ in tree(dw)]
    return sh


DR.geometry = geometry
DR.P = P
DR.frame = frame
DR.paper_to_view = paper_to_view
DR._render = _render
DR.delete_view = delete_view
DR.tree = tree
