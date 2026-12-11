# 휴티아 도면 작업대(Drafting) — 카티아 V5 Drafting 과 같은 순서로 한 단계씩 (주철민)
#   새 도면(New Drawing: 규격 · 용지)  →  정면도(Front View: 기준 평면)  →  투상도(Projection View: 위 · 아래 · 왼 · 오른쪽)
#   →  단면도(Section View: 자를 선 두 점)  →  상세도(Detail View: 원)  →  보조 투상도(Auxiliary View)
#   →  치수 생성(Generate Dimensions: 공차 · 기하공차)  →  표제란(Frame and Title Block)
# 도면 기록은 dict(JSON 으로 저장 가능) — dw = new_drawing(doc, "드럼"); add_front_view(dw, doc) …; sh = render_sheet(dw, doc)
# 트리: tree(dw) → Drawing.1 / Sheet.1 / Front view · Top view · Section view A-A · Detail view B …
# 그리기 · 투영은 김호철 hutia_drawing, 공차 · 기하공차 · 표제란은 hutia_drawing_auto(내 파일)를 빌려 쓴다.
import math
import copy
import json
import hashlib

import cadquery as cq

import hutia_drawing as D
import hutia_drawing_auto as DA
import hutia_model as M

MARGIN = D.MARGIN
RED = DA.RED

# 기준 평면 → (보는 방향(보는 사람 쪽), 종이 오른쪽). 종이 위쪽 = 보는 방향 × 오른쪽
PLANES = {"XZ": ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0)), "XY": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)), "YZ": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))}
PLANE_NAMES = {"XZ": "zx 평면(앞에서)", "XY": "xy 평면(위에서)", "YZ": "yz 평면(오른쪽에서)"}
SIDES = {"top": ("Top view", "평면도"), "bottom": ("Bottom view", "저면도"), "left": ("Left view", "좌측면도"), "right": ("Right view", "우측면도")}
KIND_KO = {"front": "정면도", "section": "단면도", "detail": "상세도", "auxiliary": "보조 투상도"}
STEPS = ["New Drawing(새 도면)", "Front View(정면도)", "Projection View(투상도)", "Section View(단면도)", "Detail View(상세도)",
         "Auxiliary View(보조 투상도)", "Generate Dimensions(치수 생성)", "Frame and Title Block(표제란)"]
GAP_X, GAP_Y = 30.0, 36.0   # 뷰 사이 띄움(mm) — 치수 · 기하공차 틀 자리
LABEL_H = 9.0     # 뷰 아래 이름 자리


class DraftError(Exception):
    """카티아처럼 순서가 틀리면 막는다(예: 정면도 없이 투상도)."""


# ───────── 벡터 ─────────
def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _neg(a):
    return (-a[0], -a[1], -a[2])


def _unit(a):
    L = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / L, a[1] / L, a[2] / L)


def _add(*vs):
    return tuple(sum(v[i] for v in vs) for i in range(3))


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _up(v):
    return _cross(v["dir"], v["xdir"])


def to3d(v, a, b):
    """뷰 2D(종이 오른쪽 a, 위 b) → 3D 점(보는 방향 성분 0)."""
    return _add(_mul(v["xdir"], a), _mul(_up(v), b))


def to2d(v, p):
    return (_dot(p, v["xdir"]), _dot(p, _up(v)))


# ───────── 도면 기록 ─────────
def new_drawing(doc, part, fmt="A3", standard="ISO", name="Drawing.1"):
    """New Drawing — 규격(ISO, 3각법) · 용지(A3/A4) · 빈 Sheet.1."""
    pname = _part(doc, part)["name"]
    if fmt not in D.SHEETS:
        raise DraftError(f"용지는 {', '.join(D.SHEETS)} 중 하나입니다")
    return {"name": name, "part": pname, "standard": standard, "projection": "third",
            "sheets": [_new_sheet("Sheet.1", fmt)], "active_sheet": 0, "active_view": None, "steps": ["New Drawing"]}


def _new_sheet(name, fmt):
    return {"name": name, "format": fmt, "scale": None, "views": [], "dims": False, "title_block": False, "info": {}}


def new_sheet(dw, fmt=None):
    """New Sheet — Sheet.2 … 를 더하고 활성으로."""
    sh = _new_sheet(f"Sheet.{len(dw['sheets']) + 1}", fmt or dw["sheets"][0]["format"])
    dw["sheets"].append(sh); dw["active_sheet"] = len(dw["sheets"]) - 1; dw["active_view"] = None
    return sh


def sheet(dw):
    return dw["sheets"][dw["active_sheet"]]


def view(dw, vid):
    for v in sheet(dw)["views"]:
        if v["id"] == vid:
            return v
    raise DraftError(f"뷰 「{vid}」가 없습니다")


def activate(dw, vid):
    """뷰 틀을 두 번 누르기 = 활성 뷰(Activate View). 투상 · 단면 · 상세도는 활성 뷰에서 만든다."""
    view(dw, vid); dw["active_view"] = vid


def _uniq(dw, base):
    ids = {v["id"] for s in dw["sheets"] for v in s["views"]}
    if base not in ids:
        return base
    k = 2
    while f"{base}.{k}" in ids:
        k += 1
    return f"{base}.{k}"


def _next_label(dw):
    used = {v.get("label") for s in dw["sheets"] for v in s["views"]}
    for ch in "ABCDEFGHJKLMNPRSTUVWXYZ":   # I · O 는 숫자와 헷갈려 뺀다(KS)
        if ch not in used:
            return ch
    raise DraftError("뷰 글자가 모자랍니다")


def _parent(dw, parent):
    vid = parent or dw.get("active_view")
    if not vid:
        raise DraftError("먼저 정면도(Front View)를 만들거나 뷰를 활성으로 하세요")
    return view(dw, vid)


def _part(doc, part):
    if isinstance(part, dict):
        return part
    if isinstance(part, int):
        return doc["parts"][part]
    for p in doc["parts"]:
        if p["name"] == part:
            return p
    raise DraftError(f"부품 「{part}」이 없습니다")


# ───────── 입체 · 뷰 모양(값이 같으면 다시 셈하지 않음) ─────────
_CACHE = {}


def _key(*xs):
    return hashlib.sha1(json.dumps(xs, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def solid_of(doc, dw):
    part = _part(doc, dw["part"])
    env, _ = M.eval_params(doc)
    k = _key("solid", {kk: vv for kk, vv in part.items() if not kk.startswith("_")}, env)
    if k not in _CACHE:
        solid, errs, _ = M.rebuild(part, env=env)
        part.pop("_ctx", None)
        if solid is None:
            raise DraftError(f"{part['name']} 을 만들지 못했습니다: {next(iter(errs.values()), '')}")
        if len(_CACHE) > 64:
            _CACHE.clear()
        _CACHE[k] = solid
    return _CACHE[k], k


def _loops_on(shape, p0, n, v):
    """잘린 면(평면 p0 · 바깥 법선 n)의 고리 → 뷰 2D 점들. 모서리를 이은 선(wire)을 고르게 나눠 차례대로."""
    from OCP.BRepAdaptor import BRepAdaptor_CompCurve
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    loops = []
    for f in shape.Faces():
        if f.geomType() != "PLANE":
            continue
        c = f.Center(); fn = f.normalAt(c)
        if abs(_dot((c.x - p0[0], c.y - p0[1], c.z - p0[2]), n)) > 1e-4 or _dot((fn.x, fn.y, fn.z), n) < 0.999:
            continue
        for w in [f.outerWire()] + list(f.innerWires()):
            cc = BRepAdaptor_CompCurve(w.wrapped)
            pts = []
            try:
                dv = GCPnts_QuasiUniformDeflection(cc, 0.01)
                for i in range(1, dv.NbPoints() + 1):
                    q = dv.Value(i); pts.append(to2d(v, (q.X(), q.Y(), q.Z())))
            except Exception:
                t0, t1 = cc.FirstParameter(), cc.LastParameter()
                for i in range(201):
                    q = cc.Value(t0 + (t1 - t0) * i / 200); pts.append(to2d(v, (q.X(), q.Y(), q.Z())))
            if len(pts) >= 3:
                loops.append(pts)
    return loops


def _half(solid, p0, d_s, x_s):
    """보는 쪽(+d_s) 반을 덜어 낸 입체."""
    bb = solid.val().BoundingBox()
    L = 2 * max(bb.xlen, bb.ylen, bb.zlen) + 40
    pl = cq.Plane(origin=cq.Vector(*p0), xDir=cq.Vector(*x_s), normal=cq.Vector(*d_s))
    box = cq.Workplane(pl).rect(2 * L, 2 * L).extrude(-L)
    half = solid.intersect(box)
    if not half.vals() or half.val().Volume() < 1e-6:
        raise DraftError("자른 선이 부품을 지나지 않습니다")
    return half


def geometry(dw, doc, v):
    """뷰 하나의 모양: {"vis", "hid", "loops", "bounds", "shape"} (뷰 2D 실물 mm)."""
    solid, sk = solid_of(doc, dw)
    g_key = _key(sk, {k: v[k] for k in v if k not in ("pos", "name")}, [_geo_key(dw, v)])
    if g_key in _CACHE:
        return _CACHE[g_key]
    s3 = solid.val().wrapped
    poly = D.needs_poly(s3)
    out = {"vis": [], "hid": [], "loops": [], "shape": solid}
    if v["type"] in ("front", "projection", "auxiliary"):
        out["vis"], out["hid"] = D.project_both(s3, v["dir"], v["xdir"], poly)
    elif v["type"] == "section":
        half = _half(solid, v["p0"], v["dir"], v["xdir"])
        out["vis"] = D.project_both(half.val().wrapped, v["dir"], v["xdir"], poly)[0]
        out["loops"] = _loops_on(half.val(), v["p0"], v["dir"], v)
        out["shape"] = half
    elif v["type"] == "detail":
        par = view(dw, v["parent"])
        pg = geometry(dw, doc, par)
        base = pg["shape"]
        bb = solid.val().BoundingBox()
        L = 2 * max(bb.xlen, bb.ylen, bb.zlen) + 40
        c3 = to3d(par, *v["center"])
        cyl = cq.Workplane("XY").add(cq.Solid.makeCylinder(v["radius"], 2 * L, cq.Vector(*_add(c3, _mul(par["dir"], -L))), cq.Vector(*par["dir"])))
        det = base.intersect(cyl)
        if not det.vals() or det.val().Volume() < 1e-9:
            raise DraftError("상세도 원 안에 부품이 없습니다")
        out["vis"] = D.project_both(det.val().wrapped, v["dir"], v["xdir"], poly)[0]
        if par["type"] == "section":
            out["loops"] = _loops_on(det.val(), par["p0"], par["dir"], v)
        out["shape"] = det
    b = D._bounds(out["vis"] + out["hid"]) if (out["vis"] or out["hid"]) else (0, 0, 1, 1)
    if v["type"] == "detail":   # 상세도는 원 크기가 틀
        cx, cy = v["center"]; r = v["radius"]
        b = (cx - r, cy - r, cx + r, cy + r)
    out["bounds"] = b
    _CACHE[g_key] = out
    return out


def _geo_key(dw, v):
    return [] if v["type"] != "detail" else [{k: vv for k, vv in view(dw, v["parent"]).items() if k not in ("pos", "name")}]


def vscale(dw, v):
    return v.get("scale") or sheet(dw)["scale"] or 1.0


def frame(dw, doc, v):
    """뷰가 종이에서 차지하는 틀(x0, y0, x1, y1) — 이름 자리 포함."""
    g = geometry(dw, doc, v); s = vscale(dw, v)
    x0, y0, x1, y1 = g["bounds"]; w, h = (x1 - x0) * s, (y1 - y0) * s
    cx, cy = v["pos"]
    return (cx - w / 2 - 3, cy - h / 2 - 3 - LABEL_H, cx + w / 2 + 3, cy + h / 2 + 3)


def P(dw, doc, v):
    """뷰 2D(실물) → 종이 좌표 함수."""
    g = geometry(dw, doc, v); s = vscale(dw, v)
    x0, y0, x1, y1 = g["bounds"]; mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    cx, cy = v["pos"]
    return lambda a, b: (cx + (a - mx) * s, cy + (b - my) * s)


def paper_to_view(dw, doc, v, x, y):
    """종이 좌표 → 뷰 2D(실물). 단면 선 · 상세도 원을 종이에서 찍을 때."""
    g = geometry(dw, doc, v); s = vscale(dw, v)
    x0, y0, x1, y1 = g["bounds"]; mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    cx, cy = v["pos"]
    return (mx + (x - cx) / s, my + (y - cy) / s)


def _reserved(dw):
    """표제란 · 개정 표 · 주기 자리(뷰를 놓지 않음)."""
    W, H = D.SHEETS[sheet(dw)["format"]]
    return [(W - MARGIN - DA.TB_W - 4, MARGIN, W - MARGIN, MARGIN + DA.TB_H + 3 * DA.REV_H + 4),
            (W - MARGIN - DA.TB_W - 4, H - MARGIN - 44, W - MARGIN, H - MARGIN)]


def _overlap(a, b, pad=2.0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _free_pos(dw, doc, v, near):
    """빈자리 찾기: near 에서 가까운 순으로, 다른 뷰 · 표제란 · 테두리와 겹치지 않는 곳."""
    W, H = D.SHEETS[sheet(dw)["format"]]
    g = geometry(dw, doc, v); s = vscale(dw, v)
    x0, y0, x1, y1 = g["bounds"]; w, h = (x1 - x0) * s + 6, (y1 - y0) * s + 6 + LABEL_H
    taken = [frame(dw, doc, o) for o in sheet(dw)["views"] if o is not v] + _reserved(dw)
    r = (near[0] - w / 2, near[1] - h / 2 - LABEL_H / 2, near[0] + w / 2, near[1] + h / 2 - LABEL_H / 2)
    if r[0] >= MARGIN + 4 and r[1] >= MARGIN + 4 and r[2] <= W - MARGIN - 4 and r[3] <= H - MARGIN - 4 and not any(_overlap(r, t) for t in taken):
        return near   # 바라던 자리가 비었으면 그대로(정면도와 줄이 맞게)
    best = None
    y = MARGIN + 6 + h / 2
    while y <= H - MARGIN - 6 - h / 2:
        x = MARGIN + 6 + w / 2
        while x <= W - MARGIN - 6 - w / 2:
            r = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
            if not any(_overlap(r, t) for t in taken):
                d = math.hypot(x - near[0], y - near[1])
                if best is None or d < best[0]:
                    best = (d, (x, y + LABEL_H / 2))
            x += 4
        y += 4
    if best is None:
        raise DraftError("종이에 빈자리가 없습니다 — 척도를 줄이거나 새 시트(New Sheet)를 쓰세요")
    return best[1]


# ───────── 뷰 만들기(카티아 순서) ─────────
def add_front_view(dw, doc, plane="XZ", pos=None):
    """Front View — 기준 평면을 고르면 그 평면을 정면으로 본다. 시트 척도가 없으면 부품 크기로 정한다."""
    if plane not in PLANES:
        raise DraftError(f"기준 평면은 {', '.join(PLANES)} 중 하나입니다")
    sh = sheet(dw)
    W, H = D.SHEETS[sh["format"]]
    solid, _ = solid_of(doc, dw)
    d, x = PLANES[plane]
    v = {"id": _uniq(dw, "Front view"), "type": "front", "plane": plane, "dir": d, "xdir": x, "pos": [0.0, 0.0], "parent": None}
    sh["views"].append(v)
    try:
        g = geometry(dw, doc, v)
    except Exception:
        sh["views"].remove(v); raise
    w0, h0 = g["bounds"][2] - g["bounds"][0], g["bounds"][3] - g["bounds"][1]
    if sh["scale"] is None:   # 정면도 + 옆(단면) + 위(평면도)가 표제란 왼쪽에 들어가는 가장 큰 척도
        bb = solid.val().BoundingBox()
        depth = abs(d[0]) * bb.xlen + abs(d[1]) * bb.ylen + abs(d[2]) * bb.zlen
        # 띄움 · 글 자리(mm)는 종이 위 크기라 척도와 상관없다 — 실물 크기만 척도를 곱해 맞춘다(작은 부품도 3:1 · 5:1 로 크게)
        aw = W - 2 * MARGIN - DA.TB_W - 14 - GAP_X - 30
        ah = H - 2 * MARGIN - 10 - GAP_Y - 60
        sh["scale"] = DA.pick_scale(w0 + max(w0, depth), h0 + depth, aw, ah)
    if pos is None:
        s = vscale(dw, v)
        pos = (MARGIN + 22 + w0 * s / 2, MARGIN + 34 + LABEL_H + h0 * s / 2)
    v["pos"] = [float(pos[0]), float(pos[1])]
    dw["active_view"] = v["id"]; dw["steps"].append("Front View")
    return v


def side_of(dw, doc, parent, x, y):
    """종이에서 누른 곳이 활성 뷰의 어느 쪽인가 → top · bottom · left · right (투상도 미리 보기)."""
    cx, cy = parent["pos"]
    dx, dy = x - cx, y - cy
    if abs(dx) >= abs(dy):
        return "right" if dx > 0 else "left"
    return "top" if dy > 0 else "bottom"


def add_projection_view(dw, doc, side=None, pos=None, parent=None):
    """Projection View — 활성 뷰(정면도)의 위 · 아래 · 왼 · 오른쪽에 3각법으로. 부모와 줄을 맞춘다."""
    par = _parent(dw, parent)
    if par["type"] not in ("front", "projection"):
        raise DraftError("투상도는 정면도나 다른 투상도에서 만듭니다 — 그 뷰를 활성으로 하세요")
    if side is None:
        if pos is None:
            raise DraftError("어느 쪽에 놓을지(위 · 아래 · 왼 · 오른쪽) 정하세요")
        side = side_of(dw, doc, par, *pos)
    if side not in SIDES:
        raise DraftError("투상 방향은 top · bottom · left · right 입니다")
    d, x = par["dir"], par["xdir"]; u = _up(par)
    nd, nx = {"top": (u, x), "bottom": (_neg(u), x), "right": (x, _neg(d)), "left": (_neg(x), d)}[side]
    v = {"id": _uniq(dw, SIDES[side][0]), "type": "projection", "side": side, "dir": nd, "xdir": nx, "pos": [0.0, 0.0], "parent": par["id"]}
    sheet(dw)["views"].append(v)
    if pos is None:
        pf = frame(dw, doc, par); g = geometry(dw, doc, v); s = vscale(dw, v)
        w, h = (g["bounds"][2] - g["bounds"][0]) * s, (g["bounds"][3] - g["bounds"][1]) * s
        pos = {"top": (0, pf[3] + GAP_Y + LABEL_H + h / 2), "bottom": (0, pf[1] - GAP_Y - h / 2),
               "right": (pf[2] + GAP_X + w / 2, 0), "left": (pf[0] - GAP_X - w / 2, 0)}[side]
    v["pos"] = [float(pos[0]), float(pos[1])]
    align(dw)
    dw["active_view"] = par["id"]; dw["steps"].append("Projection View")
    return v


def align(dw):
    """투상도는 부모와 줄을 맞춘다(위 · 아래는 가로 자리, 왼 · 오른쪽은 세로 자리) — 부모를 옮기면 같이 따라온다."""
    for v in sheet(dw)["views"]:
        if v["type"] == "projection":
            par = view(dw, v["parent"])
            if v["side"] in ("top", "bottom"):
                v["pos"][0] = par["pos"][0]
            else:
                v["pos"][1] = par["pos"][1]


def _auto_cut_angle(dw, doc, par):
    """돌림 부품을 위에서 본 뷰면 리브 · 구멍을 피해 벽이 제 두께로 보이는 각도(자동 도면과 같은 셈)."""
    if abs(abs(par["dir"][2]) - 1) > 1e-6:
        return 0.0
    solid, _ = solid_of(doc, dw)
    bb = solid.val().BoundingBox()
    ft = D.features(solid)
    if not ft["outer"] or abs(bb.xlen - bb.ylen) > 1e-3 * max(bb.xlen, 1):
        return 0.0
    d_out = max(ft["outer"], key=lambda o: o[0])[0]
    bore = None
    for g in D._group_holes(ft["holes"]):
        if len(g[1]) == 1 and abs(g[1][0][0] - bb.center.x) < 1e-3 and abs(g[1][0][1] - bb.center.y) < 1e-3 and g[0] >= 0.5 * d_out:
            bore = g[0]
    try:
        th = DA._best_section(solid, (d_out - bore) / 2 if bore else None)[0]
    except Exception:
        return 0.0
    return th if par["dir"][2] > 0 else -th


def add_section_view(dw, doc, p1=None, p2=None, pos=None, parent=None, label=None):
    """Section View — 활성 뷰에서 자를 선 두 점(뷰 2D 실물 좌표)을 찍고, 놓을 자리를 누른다.
    선을 안 주면 뷰 가운데를 지나는 가로선(돌림 부품을 위에서 본 뷰면 리브를 피한 각도)."""
    par = _parent(dw, parent)
    if par["type"] in ("section", "detail"):
        raise DraftError("단면도는 정면도 · 투상도 · 보조 투상도에서 자릅니다")
    g = geometry(dw, doc, par)
    x0, y0, x1, y1 = g["bounds"]
    if p1 is None or p2 is None:
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        th = math.radians(_auto_cut_angle(dw, doc, par))
        p1 = (c[0] - math.cos(th), c[1] - math.sin(th)); p2 = (c[0] + math.cos(th), c[1] + math.sin(th))
    if math.dist(p1, p2) < 1e-6:
        raise DraftError("자를 선의 두 점이 같습니다")
    t = _unit(_add(to3d(par, *p2), _neg(to3d(par, *p1))))
    d_s = _cross(t, par["dir"])        # 보는 사람 쪽(화살표는 그 반대로 본다)
    lab = label or _next_label(dw)
    solid, _ = solid_of(doc, dw)
    bb = solid.val().BoundingBox()
    p0 = _add(to3d(par, *p1), _mul(par["dir"], _dot((bb.center.x, bb.center.y, bb.center.z), par["dir"])))
    v = {"id": _uniq(dw, f"Section view {lab}-{lab}"), "type": "section", "label": lab, "dir": d_s, "xdir": t, "p0": p0,
         "cut": [list(p1), list(p2)], "pos": [0.0, 0.0], "parent": par["id"]}
    sheet(dw)["views"].append(v)
    try:
        geometry(dw, doc, v)
    except Exception:
        sheet(dw)["views"].remove(v); raise
    v["pos"] = [float(c) for c in (pos or _free_pos(dw, doc, v, _beside_front(dw, doc, v)))]
    dw["steps"].append("Section View")
    return v


def _beside_front(dw, doc, v):
    """단면도 처음 자리: 정면도 오른쪽에 같은 높이로(자동 도면과 같은 배치)."""
    fr = next((o for o in sheet(dw)["views"] if o["type"] == "front"), None)
    if fr is None:
        return _away(view(dw, v["parent"]), _neg(v["dir"]), dw, doc)
    f = frame(dw, doc, fr); g = geometry(dw, doc, v); s = vscale(dw, v)
    return (f[2] + GAP_X + (g["bounds"][2] - g["bounds"][0]) * s / 2 + 3, fr["pos"][1])


def _away(par, direction, dw, doc):
    """부모 뷰에서 그 방향(3D)으로 한 칸 떨어진 종이 자리 — 빈자리 찾기의 출발점."""
    a, b = to2d(par, direction)
    L = math.hypot(a, b) or 1.0
    f = frame(dw, doc, par); r = max(f[2] - f[0], f[3] - f[1])
    return (par["pos"][0] + a / L * r, par["pos"][1] + b / L * r)


def _inner_corner(dw, doc, par):
    """단면(컵 모양)에서 벽과 바닥이 만나는 안쪽 모서리 → (중심 a, b, 반지름)."""
    g = geometry(dw, doc, par)
    x0, y0, x1, y1 = g["bounds"]

    class _BB:   # D.thickness 가 쓰는 모양(뷰 2D 를 x · z 로)
        xmin, xmax, zmin, zmax = x0, x1, y0, y1
        xlen, zlen = x1 - x0, y1 - y0

        class center:
            x = (x0 + x1) / 2
            z = (y0 + y1) / 2
    thk = D.thickness(g["loops"], _BB) if g["loops"] else {}
    if "wall" in thk and "bottom" in thk:
        wx0, wx1, _ = thk["wall"]; _, bz0, bz1 = thk["bottom"]
        left = (wx0 + wx1) / 2 < (x0 + x1) / 2
        rr = max(2.6 * max(wx1 - wx0, bz1 - bz0), 5.0)
        return ((wx1 if left else wx0), bz1, rr)
    return ((x0 + x1) / 2, y0, 0.15 * max(x1 - x0, y1 - y0))


def add_detail_view(dw, doc, center=None, radius=None, scale=None, pos=None, parent=None, label=None):
    """Detail View — 활성 뷰에서 원(가운데 · 반지름, 뷰 2D 실물)을 그리고 놓을 자리를 누른다. 척도는 시트보다 크게(2 · 5 · 10:1)."""
    par = _parent(dw, parent)
    if par["type"] == "detail":
        raise DraftError("상세도 안에서 또 상세도는 만들지 않습니다")
    if center is None or radius is None:
        c = _inner_corner(dw, doc, par)
        center = center or c[:2]; radius = radius or c[2]
    s0 = vscale(dw, par)
    if scale is None:
        scale = next((k for k in (10.0, 5.0, 2.0) if 2 * radius * k <= 80.0 and k > s0), max(2 * s0, 1.0))
    lab = label or _next_label(dw)
    v = {"id": _uniq(dw, f"Detail view {lab}"), "type": "detail", "label": lab, "dir": par["dir"], "xdir": par["xdir"],
         "center": [float(center[0]), float(center[1])], "radius": float(radius), "scale": float(scale), "pos": [0.0, 0.0], "parent": par["id"]}
    sheet(dw)["views"].append(v)
    try:
        geometry(dw, doc, v)
    except Exception:
        sheet(dw)["views"].remove(v); raise
    W, H = D.SHEETS[sheet(dw)["format"]]
    v["pos"] = [float(c) for c in (pos or _free_pos(dw, doc, v, (W - MARGIN - DA.TB_W / 2, H / 2)))]
    dw["steps"].append("Detail View")
    return v


def add_auxiliary_view(dw, doc, direction=None, pos=None, parent=None, label=None):
    """Auxiliary View — 기운 면을 정면으로 본다. 방향을 안 주면 가장 큰 기운 평면(배열 조각은 뺌)."""
    par = _parent(dw, parent)
    solid, _ = solid_of(doc, dw)
    at = None
    if direction is None:
        af = DA.aux_face(solid)
        if af is None:
            raise DraftError("기운 면이 없어 보조 투상도가 필요 없습니다 — 방향을 직접 주세요")
        at, direction = af
    n = _unit(direction)
    xd = _unit((n[1], -n[0], 0.0)) if math.hypot(n[0], n[1]) > 1e-6 else (1.0, 0.0, 0.0)
    lab = label or _next_label(dw)
    v = {"id": _uniq(dw, f"Auxiliary view {lab}"), "type": "auxiliary", "label": lab, "dir": n, "xdir": xd,
         "at": list(at) if at else None, "pos": [0.0, 0.0], "parent": par["id"]}
    sheet(dw)["views"].append(v)
    v["pos"] = [float(c) for c in (pos or _free_pos(dw, doc, v, _away(par, n, dw, doc)))]
    dw["steps"].append("Auxiliary View")
    return v


def _busy_heights(dw, doc, n=14, most=3):
    """가로로 잘라 볼 높이(실물 z): 자른 면의 고리(구멍 · 리브)가 많은 높이부터. 서로 바닥~꼭대기의 15% 안쪽은 하나만."""
    import cadquery as cq
    solid, _ = solid_of(doc, dw); v = solid.val(); bb = v.BoundingBox()
    cand = []
    for k in range(1, n):
        z = bb.zmin + bb.zlen * k / n
        try:
            sec = v.intersect(cq.Solid.makeBox(bb.xlen + 20, bb.ylen + 20, 0.01, cq.Vector(bb.xmin - 10, bb.ymin - 10, z)))
            score = sum(1 + len(f.innerWires()) for f in sec.Faces() if abs(f.normalAt().z) > 0.99 and f.Center().z < z + 0.005)
        except Exception:
            continue
        if score:
            cand.append((score, z))
    out = []
    for sc, z in sorted(cand, key=lambda c: (-c[0], abs(c[1] - (bb.zmin + bb.zmax) / 2))):
        if all(abs(z - q) > 0.15 * bb.zlen for q in out):
            out.append(z)
        if len(out) >= most:
            break
    return out


def add_views_auto(dw, doc, sections=2, details=2):
    """단면 여러 개 · 상세도 여러 개를 한 번에. 정면도가 있어야 한다.
    단면 1 = 평면도(없으면 정면도) 가운데를 세로로(리브 피한 각도), 단면 2… = 정면도를 구멍 · 리브가 많은 높이에서 가로로.
    상세도 = 단면도마다 벽과 바닥이 만나는 안쪽 모서리. 자리가 없거나 못 자르는 것은 건너뛴다.
    돌려줌 {"sections": [뷰…], "details": [뷰…], "skipped": [까닭…]}."""
    views = sheet(dw)["views"]
    fr = next((v for v in views if v["type"] == "front"), None)
    if fr is None:
        raise DraftError("정면도(Front View)를 먼저 놓으세요")
    made = {"sections": [], "details": [], "skipped": []}
    top = next((v for v in views if v["type"] == "projection" and v.get("side") == "top"), None)
    if sections >= 1:
        try:
            made["sections"].append(add_section_view(dw, doc, parent=(top or fr)["id"]))
        except DraftError as e:
            made["skipped"].append(f"세로 단면: {e}")
    if sections >= 2:
        g = geometry(dw, doc, fr); x0, _, x1, _ = g["bounds"]
        for z in _busy_heights(dw, doc, most=sections - 1):
            b = to2d(fr, (0.0, 0.0, z))[1] if abs(fr["dir"][2]) < 0.5 else None
            if b is None:
                made["skipped"].append("정면도가 위/아래에서 본 뷰라 가로 단면을 못 정함"); break
            try:
                sv = add_section_view(dw, doc, (x0 - 1.0, b), (x1 + 1.0, b), parent=fr["id"])
                # 정면도 바로 옆은 치수 자리 — 지금 뷰들 오른쪽 끝에서 한 칸(치수 · 글 자리 25 mm) 띄워 빈 곳에
                fs = [frame(dw, doc, o) for o in sheet(dw)["views"] if o is not sv]
                ff = frame(dw, doc, sv)
                near = (max(f[2] for f in fs) + 25 + (ff[2] - ff[0]) / 2, fr["pos"][1])
                move_view(dw, sv["id"], *_free_pos(dw, doc, sv, near))
                made["sections"].append(sv)
            except DraftError as e:
                made["skipped"].append(f"가로 단면 z{z:.1f}: {e}")
    for sv in made["sections"][:details]:
        try:
            made["details"].append(add_detail_view(dw, doc, parent=sv["id"]))
        except DraftError as e:
            made["skipped"].append(f"상세도({sv['label']}): {e}")
    if len(made["details"]) < details:   # 단면이 모자라면 정면도 위쪽 모서리
        g = geometry(dw, doc, fr); x0, y0, x1, y1 = g["bounds"]
        r = 0.15 * max(x1 - x0, y1 - y0)
        try:
            made["details"].append(add_detail_view(dw, doc, center=(x1 - r * 0.5, y1 - r * 0.5), radius=r, parent=fr["id"]))
        except DraftError as e:
            made["skipped"].append(f"상세도(정면도): {e}")
    dw["steps"].append("Views (auto)")
    return made


def layout_check(dw, doc):
    """배치 점검: 뷰 틀끼리 · 표제란과 겹침, 종이 밖으로 나감. 돌려줌 [(뷰 id, 무엇)…] — 빈 목록이면 깨끗."""
    W, H = D.SHEETS[sheet(dw)["format"]]
    vs = sheet(dw)["views"]; fs = [(v["id"], frame(dw, doc, v)) for v in vs]
    bad = []
    for i, (a, fa) in enumerate(fs):
        if fa[0] < MARGIN or fa[1] < MARGIN or fa[2] > W - MARGIN or fa[3] > H - MARGIN:
            bad.append((a, "종이 밖"))
        for b, fb in fs[i + 1:]:
            if _overlap(fa, fb, pad=0.0):
                bad.append((a, f"{b} 와 겹침"))
        if any(_overlap(fa, r, pad=0.0) for r in _reserved(dw)):
            bad.append((a, "표제란 · 주기와 겹침"))
    return bad


def move_view(dw, vid, x, y):
    """뷰 틀을 끌어 옮기기 — 투상도는 부모와 줄이 맞게 한쪽만 움직이고, 부모를 옮기면 자식 투상도가 따라온다."""
    v = view(dw, vid)
    if v["type"] == "projection":
        if v["side"] in ("top", "bottom"):
            v["pos"][1] = float(y)
        else:
            v["pos"][0] = float(x)
    else:
        v["pos"] = [float(x), float(y)]
    align(dw)


def delete_view(dw, vid):
    """뷰 지우기 — 그 뷰에서 만든 뷰(자식)도 같이."""
    gone = {vid}
    changed = True
    while changed:
        changed = False
        for v in sheet(dw)["views"]:
            if v.get("parent") in gone and v["id"] not in gone:
                gone.add(v["id"]); changed = True
    sheet(dw)["views"] = [v for v in sheet(dw)["views"] if v["id"] not in gone]
    if dw.get("active_view") in gone:
        dw["active_view"] = next((v["id"] for v in sheet(dw)["views"] if v["type"] == "front"), None)
    return sorted(gone)


def generate_dimensions(dw, on=True):
    """Generate Dimensions — 치수(일반 공차 2768-m · 끼워맞춤 H7) · 기하공차 · 데이텀을 뷰에 넣는다(모양이 바뀌면 같이 바뀜)."""
    if not any(v["type"] == "front" for v in sheet(dw)["views"]):
        raise DraftError("먼저 정면도(Front View)를 만드세요")
    sheet(dw)["dims"] = bool(on); dw["steps"].append("Generate Dimensions")


def frame_title_block(dw, info=None, on=True):
    """Frame and Title Block — 휴롬 표제란 · 개정 표 · 주기(Background view)."""
    sheet(dw)["title_block"] = bool(on); sheet(dw)["info"] = dict(info or {}); dw["steps"].append("Frame and Title Block")


# ───────── 트리 ─────────
def view_title(v):
    if v["type"] == "projection":
        en, ko = SIDES[v["side"]]
        return f"{v['id']}({ko})"
    return f"{v['id']}({KIND_KO[v['type']]})"


def tree(dw):
    """스펙 트리 줄: [(깊이, 글, 뷰 id 또는 None)] — 카티아처럼 Drawing → Sheet → 만든 차례의 뷰."""
    out = [(0, dw["name"], None)]
    for i, s in enumerate(dw["sheets"]):
        sc = D.scale_label(s["scale"]) if s["scale"] else "-"
        out.append((1, f"{s['name']}  ({s['format']} · {sc} · {dw['standard']} 3각법)" + ("  ◀ 활성" if i == dw["active_sheet"] else ""), None))
        for v in s["views"]:
            act = "  ◀ 활성 뷰" if (i == dw["active_sheet"] and v["id"] == dw.get("active_view")) else ""
            sc = f"  [{D.scale_label(v['scale'])}]" if v.get("scale") else ""
            out.append((2, view_title(v) + sc + act, v["id"]))
        if s.get("title_block"):
            out.append((2, "Background view(표제란 · 개정 표 · 주기)", None))
    return out


# ───────── 그리기 ─────────
def render_sheet(dw, doc, index=None):
    """시트 한 장 → D.Sheet(종이 mm). sh.meta = {"views", "dims", "gdt", "datums", "scale", "tree"} · sh.frames = {뷰 id: 틀}."""
    if index is not None:
        keep = dw["active_sheet"]; dw["active_sheet"] = index
    try:
        return _render(dw, doc)
    finally:
        if index is not None:
            dw["active_sheet"] = keep


def _render(dw, doc):
    S = sheet(dw)
    sh = D.Sheet(S["format"]); W, H = sh.w, sh.h
    sh.rect(MARGIN, MARGIN, W - MARGIN, H - MARGIN, 0.7)
    align(dw)
    names, frames, maps = [], {}, {}; LBL = {}
    for v in S["views"]:
        g = geometry(dw, doc, v); Pv = P(dw, doc, v); maps[v["id"]] = Pv
        frames[v["id"]] = frame(dw, doc, v)
        for l in g["vis"]:
            sh.line([Pv(a, b) for a, b in l], 0.5)
        for l in g["hid"]:
            sh.line([Pv(a, b) for a, b in l], 0.25, "--", "#555555", "HIDDEN")
        if g["loops"]:
            sh.hatch([[Pv(a, b) for a, b in l] for l in g["loops"]])
        f = frames[v["id"]]
        if v["type"] == "projection":
            title = SIDES[v["side"]][1]
        elif v["type"] == "front":
            title = "정면도"
        elif v["type"] == "section":
            title = f"단면 {v['label']}-{v['label']}"
        elif v["type"] == "detail":
            title = f"상세도 {v['label']} ({D.scale_label(v['scale'])})"
        else:
            title = f"보조 투상도 {v['label']}" + (f" ({D.scale_label(v['scale'])})" if v.get("scale") else "")
        low = f[1] + 2
        top = abs(abs(v["dir"][2]) - 1) < 1e-6 and g["vis"]
        if top:   # 위에서 본 뷰: 제 모양 바로 아래부터(아래 뷰의 공차 틀과 헷갈리지 않게)
            low = min(Pv(a, b)[1] for l in g["vis"] for a, b in l) - 3 - D.TXT
        elif S["dims"] and v["type"] in ("front", "projection", "section"):   # 데이텀 · 기하공차 틀 아래로(겹치지 않게)
            low = min(low, f[1] + LABEL_H + 3 - 27)
        LBL[len(sh.items)] = -1   # 이름은 치수 · 공차 틀이 다 놓인 뒤 빈 곳으로(DA.settle_labels)
        sh.text((f[0] + f[2]) / 2, low, title, D.TXT, "center")
        names.append(title)
        if v["type"] == "detail":   # 상세도 테두리 원
            c = Pv(*v["center"]); r = v["radius"] * v["scale"]
            sh.line(DA._circ(c[0], c[1], r, 72), 0.25, "-", "#555555", "DIM")
    # 부모 뷰에 표시: 자른 선 A-A · 상세 원 B · 보조 방향 C
    for v in S["views"]:
        par = next((o for o in S["views"] if o["id"] == v.get("parent")), None)
        if par is None:
            continue
        Pp = maps[par["id"]]; sp = vscale(dw, par)
        if v["type"] == "section":
            (a1, b1), (a2, b2) = v["cut"]
            g = geometry(dw, doc, par); x0, y0, x1, y1 = g["bounds"]
            ta, tb = a2 - a1, b2 - b1; L = math.hypot(ta, tb); ta, tb = ta / L, tb / L
            ext = max(x1 - x0, y1 - y0) / 2 + 7 / sp
            mid = ((x0 + x1) / 2, (y0 + y1) / 2)
            k = (mid[0] - a1) * ta + (mid[1] - b1) * tb
            e0 = Pp(a1 + ta * (k - ext), b1 + tb * (k - ext)); e1 = Pp(a1 + ta * (k + ext), b1 + tb * (k + ext))
            sh.line([e0, e1], 0.25, "-.", RED, "CENTER")
            look = to2d(par, _neg(v["dir"])); Ll = math.hypot(*look) or 1.0; look = (look[0] / Ll, look[1] / Ll)
            u = ((e1[0] - e0[0]), (e1[1] - e0[1])); Lu = math.hypot(*u) or 1.0; u = (u[0] / Lu, u[1] / Lu)
            for e, sg in ((e0, -1), (e1, 1)):
                sh.line([(e[0] - u[0] * 3 * sg, e[1] - u[1] * 3 * sg), e], 0.6, layer="CENTER")
                q = (e[0] + look[0] * 6, e[1] + look[1] * 6)
                sh.line([e, q], 0.35, layer="CENTER"); sh.arrow(q, e, 2.4, "black")
                sh.text(q[0] + u[0] * 2 * sg, q[1] + u[1] * 2 * sg, v["label"], 4.0, "left" if sg > 0 else "right", "center")
        elif v["type"] == "detail":
            c = Pp(*v["center"]); r = v["radius"] * sp
            sh.line(DA._circ(c[0], c[1], r, 48), 0.25, "-", "#555555", "DIM")
            sh.text(c[0] + r * 0.75 + 1, c[1] + r * 0.75 + 1, v["label"], 4.0)
        elif v["type"] == "auxiliary":
            at = v.get("at")
            tip = Pp(*to2d(par, tuple(at))) if at else Pp(*((lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))(geometry(dw, doc, par)["bounds"])))
            n2 = to2d(par, v["dir"]); Ln = math.hypot(*n2) or 1.0
            frm = (tip[0] + n2[0] / Ln * 14, tip[1] + n2[1] / Ln * 14)
            sh.line([frm, tip], 0.35, layer="DIM"); sh.arrow(tip, frm, 3.0, "black")
            sh.text(frm[0] + 1, frm[1] + 1, v["label"], 4.0)
    dims, gdts, datums = [], [], []
    if S["dims"]:
        dims, gdts, datums = _dimension(dw, doc, sh, maps)
    inf = None
    if S["title_block"]:
        solid, _ = solid_of(doc, dw)
        part = _part(doc, dw["part"])
        try:
            mass = (part.get("plm") or {}).get("mass_g") or DA.mass_g(solid, part.get("material") or "미정")
        except ValueError:
            mass = None   # 재질 미정 — 무게를 짐작하지 않는다
        inf = DA._info(doc, part, S["scale"] or 1.0, mass, S.get("info"))
        top = DA.hurom_title_block(sh, inf)
        DA.revision_table(sh, inf["revs"], top)
        notes = ["지시 없는 치수 공차: KS B ISO 2768-m", "지시 없는 기하 공차: KS B ISO 2768-K",
                 "지시 없는 모서리: C0.3 ~ C0.5 모따기", f"재질: {inf['material']} · 표면처리: {inf['finish']}"]
        if datums:
            notes.append("데이텀 " + " · 데이텀 ".join(datums))
        DA.notes_block(sh, notes, W - MARGIN - DA.TB_W, H - MARGIN - 8)
    sh.label_moves = DA.settle_labels(sh, LBL)
    sh.text_moves, left = DA.declutter(sh, x_max=W - MARGIN - DA.TB_W - 4)   # 글자 겹침 0
    sh.frames = frames
    sh.meta = {"overlaps": left, "views": names, "ids": [v["id"] for v in S["views"]], "dims": dims, "gdt": gdts, "datums": datums,
               "scale": S["scale"], "tree": [t for _, t, _ in tree(dw)],
               "info": {k: v for k, v in (inf or {}).items() if k != "revs"}}
    return sh


def _dimension(dw, doc, sh, maps):
    """Generate Dimensions: 뷰마다 한 번씩(같은 치수를 두 뷰에 겹쳐 넣지 않음)."""
    S = sheet(dw)
    solid, _ = solid_of(doc, dw)
    bb = solid.val().BoundingBox()
    ft = D.features(solid)
    axisym = bool(ft["outer"]) and abs(bb.xlen - bb.ylen) < 1e-3 * max(bb.xlen, 1)
    d_out = max(ft["outer"], key=lambda o: o[0])[0] if axisym else None
    groups = D._group_holes(ft["holes"])
    bore = None
    if axisym:
        for g in groups:
            if len(g[1]) == 1 and abs(g[1][0][0] - bb.center.x) < 1e-3 and abs(g[1][0][1] - bb.center.y) < 1e-3 and g[0] >= 0.5 * d_out:
                bore = g[0]; groups.remove(g); break
    want_t = (d_out - bore) / 2 if bore else None
    tol = DA.tol_text
    dims, gdts, datums = [], [], []
    done = set()
    views = S["views"]
    side_views = [v for v in views if v["type"] in ("front", "projection") and abs(v["dir"][2]) < 1e-6 and abs(_up(v)[2] - 1) < 1e-6]
    top_views = [v for v in views if v["type"] in ("front", "projection") and abs(abs(v["dir"][2]) - 1) < 1e-6]
    # 옆에서 본 뷰(첫 것): 높이 · 바깥 지름(또는 가로) + 데이텀 · 기하공차
    if side_views:
        v = side_views[0]; Pv = maps[v["id"]]; X0, Y0, X1, Y1 = geometry(dw, doc, v)["bounds"]
        sh.dim(Pv(X1, Y0), Pv(X1, Y1), (10, 0), tol(bb.zlen)); dims.append("높이 " + tol(bb.zlen))
        c2 = to2d(v, (bb.center.x, bb.center.y, bb.center.z))[0]
        if axisym:
            sh.dim(Pv(c2 - d_out / 2, Y1), Pv(c2 + d_out / 2, Y1), (0, 8), "Ø" + tol(d_out)); dims.append("바깥 Ø" + tol(d_out))
        else:
            sh.dim(Pv(X0, Y1), Pv(X1, Y1), (0, 8), tol(X1 - X0)); dims.append(("가로 " if abs(v["xdir"][0]) > 0.5 else "세로 ") + tol(X1 - X0))
        done.add("height")
        fb0 = Pv(X0, Y0); fb1 = Pv(X1, Y1); fw = fb1[0] - fb0[0]
        L = max(bb.xlen, bb.ylen)
        DA.datum_symbol(sh, (fb0[0] + fw * 0.45, fb0[1]), "A", (0, -1)); datums.append("A: 바닥면")
        gdts.append(DA.gdt_leader(sh, (fb0[0] + fw * 0.85, fb0[1]), (fb0[0] + fw * 0.6 + 3, fb0[1] - 19), "flatness", DA.flat_tol(L)))
        gdts.append(DA.gdt_leader(sh, (fb0[0] + fw * 0.85, fb1[1]), (fb1[0] + 6, fb1[1] + 14), "parallelism", 2 * DA.flat_tol(L), ("A",)))
        if axisym:
            dl = Pv(c2 + d_out / 2, Y1)
            DA.datum_symbol(sh, (dl[0] + 1.5, dl[1] + 8), "B", (1, 0), 4.0); datums.append("B: 바깥 지름 축")
            # 원주 흔들림은 바닥 끝면(축 B 에 대한 면 흔들림) — 바깥 원통을 가리키면 데이텀 B(그 원통의 축) 자기 기준이 됨
            rx, ry = fb0[0] - 9, fb0[1] - 19; tip = (fb0[0] + fw * 0.6, fb0[1])
            rr, lab = DA.gdt_frame(sh, rx, ry, "runout", DA.RUNOUT_K, ("B",))
            st = (rr - 3.5, ry + DA.GDT_H)   # 지시선은 틀 위 오른쪽 칸에서 — 옆에서 빼면 틀 모서리 · 데이텀 A 를 가로지름
            sh.line([st, (st[0], st[1] + 3), tip], 0.18, color="black", layer="DIM"); sh.arrow(tip, (st[0], st[1] + 3), 2.2, "black")
            gdts.append(lab)
            # 축의 직각도 틀: 윗면 가운데(데이텀 · 중심선 자리)를 비우고 왼쪽으로, 지시선은 Ø 치수선(fb1+8)에 닿게
            fw_ = 8.0 + max(9.0, 2.1 * len("Ø" + DA._n(DA.perp_tol(bb.zlen))) + 3.0) + 7.0
            cx_ = fb0[0] + fw * 0.5; gy = fb1[1] + 15
            gx = cx_ - 6 - fw_
            lx = max(gx + 3.0, min(gx + fw_ - 3.0, fb0[0] + fw * 0.2))   # 지시선 x: 틀 안 · 치수선 위
            DA.gdt_frame(sh, gx, gy, "perpendicularity", DA.perp_tol(bb.zlen), ("A",), dia=True)
            sh.line([(lx, gy), (lx, fb1[1] + 8)], 0.18, layer="DIM")
            sh.arrow((lx, fb1[1] + 8), (lx, gy), 2.2, "black")   # ISO 1101: 치수선 위 끝에 화살표
            gdts.append(f"{DA.SYM_NAMES['perpendicularity']} Ø{DA._n(DA.perp_tol(bb.zlen))} | A")
    # 위에서 본 뷰(첫 것): (각진 부품) 세로 + 구멍 · PCD · R + 위치도 · 동심도
    if top_views:
        v = top_views[0]; Pv = maps[v["id"]]; T0, U0, T1, U1 = geometry(dw, doc, v)["bounds"]
        if not axisym:
            sh.dim(Pv(T0, U1), Pv(T0, U0), (-16, 0), tol(U1 - U0)); dims.append("세로 " + tol(U1 - U0))
        c = Pv(*to2d(v, (bb.center.x, bb.center.y, bb.center.z)))
        if axisym or ft["holes"]:
            q0, q1 = Pv(T0, U0), Pv(T1, U1)   # 종이 외형(깨진 뷰는 줄인 길이)에서 4 mm 더
            sh.line([(q0[0] - 4, c[1]), (q1[0] + 4, c[1])], 0.18, "-.", RED, "CENTER")
            sh.line([(c[0], q0[1] - 4), (c[0], q1[1] + 4)], 0.18, "-.", RED, "CENTER")
        s = vscale(dw, v)
        for i, (dia, pts, z0, z1) in enumerate(groups[:5]):
            x, y = pts[0]
            tip = Pv(*to2d(v, (x + dia / 2 * 0.7071, y + dia / 2 * 0.7071, 0)))
            at = (Pv(T1, U1)[0] + 12, Pv(T1, U1)[1] - 2 - i * 21)
            vv = solid.val()
            thru = not vv.isInside(cq.Vector(x, y, z0 - 0.05)) and not vv.isInside(cq.Vector(x, y, z1 + 0.05))
            center = len(pts) == 1 and abs(x - bb.center.x) < 1e-3 and abs(y - bb.center.y) < 1e-3
            body = DA.fit_text(dia, "H7") if center else "Ø" + tol(dia)
            label = (f"{len(pts)}-" if len(pts) > 1 else "") + body + (" 관통" if thru else f" 깊이 {DA._n(z1 - z0)}")
            pc = DA._pcd(pts)
            if pc:
                cc = Pv(*to2d(v, (pc[0], pc[1], 0)))
                sh.line(DA._circ(cc[0], cc[1], pc[2] / 2 * s, 72), 0.13, "-.", RED, "CENTER")
                label += f" · PCD Ø{DA._n(pc[2])}"; dims.append(f"PCD Ø{DA._n(pc[2])}")
            sh.leader(tip, at, label); dims.append(label.split(" · PCD")[0])
            fx, fy = at[0] + 1, at[1] - 9.5
            if center and axisym:
                gdts.append(DA.gdt_frame(sh, fx, fy, "concentricity", 0.05, ("B",), dia=True)[1])
            elif len(pts) > 1:
                gdts.append(DA.gdt_frame(sh, fx, fy, "position", 0.2, ("A", "B") if axisym else ("A",), dia=True)[1])
        for (x, y, r) in ft["radii"][:3]:
            tip = Pv(*to2d(v, (x + r * 0.7071, y - r * 0.7071, 0)))
            sh.leader(tip, (tip[0] + 6, tip[1] - 6), "R" + DA._n(r)); dims.append("R" + DA._n(r))
    # 단면도(첫 것): 안지름 · 속 깊이 · 벽 · 바닥 두께
    secs = [v for v in views if v["type"] == "section"]
    if secs:
        v = secs[0]; Pv = maps[v["id"]]; g = geometry(dw, doc, v); SX0, SY0, SX1, SY1 = g["bounds"]
        if "height" not in done:
            sh.dim(Pv(SX1, SY0), Pv(SX1, SY1), (10, 0), tol(SY1 - SY0)); dims.append("높이 " + tol(SY1 - SY0))
        cx2 = (SX0 + SX1) / 2
        if bore and abs(_up(v)[2] - 1) < 1e-6:
            sh.dim(Pv(cx2 - bore / 2, SY1), Pv(cx2 + bore / 2, SY1), (0, 8), "Ø" + tol(bore)); dims.append("안지름 Ø" + tol(bore))
        thk = _thk(g, SX0, SY0, SX1, SY1)
        if "bottom" in thk:
            bx, bz0, bz1 = thk["bottom"]
            sh.dim(Pv(SX1, bz1), Pv(SX1, SY1), (10 if "height" in done else 20, 0), tol(SY1 - bz1)); dims.append("속 깊이 " + tol(SY1 - bz1))
            tip = Pv(bx, (bz0 + bz1) / 2)
            sh.leader(tip, (tip[0] + 14, tip[1] - 15), "바닥 t" + tol(bz1 - bz0)); dims.append("바닥 t" + tol(bz1 - bz0))
        if "wall" in thk:
            wx0, wx1, wz = thk["wall"]
            t = want_t or (wx1 - wx0)
            left = (wx0 + wx1) / 2 < cx2
            tip = Pv((wx0 + wx1) / 2, wz)
            at_y = Pv(cx2, SY1 - 0.07 * (SY1 - SY0))[1] if bore else tip[1] + 10
            sh.leader(tip, (tip[0] + (12 if left else -12), at_y), "벽 t" + tol(t)); dims.append("벽 t" + tol(t))
    # 상세도: 벽 · 바닥 두께를 치수선으로
    for v in views:
        if v["type"] != "detail":
            continue
        par = view(dw, v["parent"])
        if par["type"] != "section":
            continue
        pg = geometry(dw, doc, par)
        thk = _thk(pg, *pg["bounds"])
        if "wall" in thk and "bottom" in thk:
            Pv = maps[v["id"]]
            wx0, wx1, _ = thk["wall"]; _, bz0, bz1 = thk["bottom"]
            ccx, ccz = v["center"]; rr = v["radius"]
            left = (wx0 + wx1) / 2 < (pg["bounds"][0] + pg["bounds"][2]) / 2
            wt, bt = wx1 - wx0, bz1 - bz0
            sgn = 1 if left else -1
            zz = ccz + rr * 0.55
            sh.dim(Pv(ccx - sgn * wt, zz), Pv(ccx, zz), (0, 0), tol(wt))
            xx = ccx + sgn * rr * 0.5
            sh.dim(Pv(xx, ccz - bt), Pv(xx, ccz), (0, 0), tol(bt))
    return dims, gdts, datums


def _thk(g, x0, y0, x1, y1):
    if not g["loops"]:
        return {}

    class _BB:
        xmin, xmax, zmin, zmax = x0, x1, y0, y1
        xlen, zlen = x1 - x0, y1 - y0

        class center:
            x = (x0 + x1) / 2
            z = (y0 + y1) / 2
    try:
        return D.thickness(g["loops"], _BB)
    except Exception:
        return {}


# ───────── 한 번에(View Creation Wizard) · 내보내기 ─────────
def wizard(doc, part, fmt="A3", info=None):
    """카티아 순서 그대로 한 번에: 정면도 → 평면도 → 단면 A-A(평면도에서) → 상세도 B(단면에서) → (기운 면이 있으면) 보조 투상도 → 치수 → 표제란."""
    dw = new_drawing(doc, part, fmt)
    fr = add_front_view(dw, doc, "XZ")
    top = add_projection_view(dw, doc, "top")
    activate(dw, top["id"])
    sec = add_section_view(dw, doc)
    activate(dw, sec["id"])
    try:
        add_detail_view(dw, doc)
    except DraftError:
        pass
    activate(dw, fr["id"])
    try:
        add_auxiliary_view(dw, doc)
    except DraftError:
        pass
    generate_dimensions(dw)
    frame_title_block(dw, info)
    return dw


def export(dw, doc, path, index=None):
    """.pdf · .png · .svg · .dxf"""
    sh = render_sheet(dw, doc, index)
    D.render(sh, path)
    return sh


def save(dw):
    """doc["drawings"] 에 넣을 때 쓰는 사본(JSON)."""
    return json.loads(json.dumps(dw))


# 깨진 뷰 · 부분 단면 · 도면 위 2D 그리기(주철민 2026-12-11)
import hutia_drafting_more  # noqa: E402,F401

# 3D 바뀌어도 손댄 것 유지 · 중심선 자동 · 데이텀 편집(주철민 2026-12-11)
import hutia_drafting_assoc  # noqa: E402,F401
# 계단 단면 · 지름/반지름/각도 치수 · 공차 표기(김호철 2026-12-11)
import hutia_drafting_plus  # noqa: E402,F401
# 용접 기호 · 구멍 표 · 부분 단면 완성(김호철 · 김일 2026-12-11)
import hutia_drafting_annot  # noqa: E402,F401
