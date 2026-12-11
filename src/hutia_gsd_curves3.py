# 휴티아 곡면 설계 › 선 — 카티아 GSD 와 견줘 빠진 곡선 3개(조태산 2026-12-11, 곽두팔 배분 ②)
#   ① 3D 원(Circle)      circle(center, radius, normal, start, end) · circle_3pt(a, b, c, full) — 중심+반지름(호 각도) · 세 점(호/온 원)
#   ② 꺾은선(Polyline)    polyline(points, radii, closed) — 점을 곧은 선으로 잇고 꼭짓점마다 반지름으로 둥글림(스윕 길 · 배관 · 리브 길)
#   ③ 등매개 곡선(Isoparametric) isoparam(face, ratio | near, direction) — 곡면 위 U 또는 V 가 일정한 선(곡면 흐름 보기 · 나누기 칼)
# 원본은 고치지 않는다 — install(app) 이 hutia_gsd_ui.run_op 를 감싸고 「선 · 점 · 평면」 펼침 메뉴에 단추 3개를 더한다.
# 붙이는 줄(hutia_app, hutia_gsd_extra_ui.install(self) 다음): import hutia_gsd_curves3; hutia_gsd_curves3.install(self)
import math

import numpy as np
import cadquery as cq
from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2, gp_Circ
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf

NAMES = {"circle3d": "3D 원", "polyline": "꺾은선", "isoparam": "등매개 곡선"}


def _a(p):
    if hasattr(p, "toTuple"):
        p = p.toTuple()
    elif hasattr(p, "X") and not callable(getattr(p, "X")):
        p = (p.X, p.Y, p.Z)
    elif hasattr(p, "X"):
        p = (p.X(), p.Y(), p.Z())
    return np.asarray([float(t) for t in p], float)


def _unit(v, what="방향"):
    n = np.linalg.norm(v)
    if n < 1e-12:
        raise RuntimeError(f"{what}이(가) 0 입니다")
    return v / n


def _xdir(n):
    """법선 n 에 수직인 기본 X 방향 — 전역 X 를 평면에 내린 것(X 와 나란하면 Y)."""
    for g in ((1.0, 0, 0), (0, 1.0, 0)):
        x = np.asarray(g) - np.dot(g, n) * n
        if np.linalg.norm(x) > 1e-6:
            return _unit(x)


# ───────── ① 3D 원 ─────────
def circle(center=(0, 0, 0), radius=10.0, normal=(0, 0, 1), start=0.0, end=360.0, xdir=None):
    """중심 · 반지름 · 법선(원이 놓인 평면)으로 원 또는 호(start→end 도, X 방향 기준 반시계)."""
    r = float(radius)
    if r <= 0:
        raise RuntimeError(f"반지름은 0보다 커야 합니다: {r:g}")
    c, n = _a(center), _unit(_a(normal), "법선")
    x = _unit(_a(xdir) - np.dot(_a(xdir), n) * n) if xdir is not None else _xdir(n)
    ax = gp_Ax2(gp_Pnt(*c), gp_Dir(*n), gp_Dir(*x))
    a0, a1 = float(start), float(end)
    if a1 <= a0:
        a1 += 360.0
    if a1 - a0 >= 360.0 - 1e-9:
        return cq.Edge(BRepBuilderAPI_MakeEdge(gp_Circ(ax, r)).Edge())
    return cq.Edge(BRepBuilderAPI_MakeEdge(gp_Circ(ax, r), math.radians(a0), math.radians(a1)).Edge())


def circle_of_3pt(a, b, c):
    """세 점을 지나는 원의 (중심, 반지름, 법선)."""
    A, B, C = _a(a), _a(b), _a(c)
    u, v = B - A, C - A
    w = np.cross(u, v); ww = np.dot(w, w)
    if ww < 1e-18 * max(np.dot(u, u), np.dot(v, v), 1.0) ** 2:
        raise RuntimeError("세 점이 한 줄 위에 있어 원을 만들 수 없습니다")
    cen = A + (np.dot(v, v) * np.cross(w, u) + np.dot(u, u) * np.cross(v, w)) / (2 * ww)
    return cen, float(np.linalg.norm(A - cen)), w / math.sqrt(ww)


def circle_3pt(a, b, c, full=False):
    """세 점을 지나는 호(a → b → c) 또는 온 원(full)."""
    cen, r, n = circle_of_3pt(a, b, c)
    if full:
        return circle(cen, r, n, xdir=_a(a) - cen)
    return cq.Edge.makeThreePointArc(cq.Vector(*_a(a)), cq.Vector(*_a(b)), cq.Vector(*_a(c)))


# ───────── ② 꺾은선 ─────────
def polyline(points, radii=0.0, closed=False):
    """점들을 곧은 선으로 잇고, 안쪽 꼭짓점마다 반지름 radii(숫자 하나 또는 점마다 목록)로 둥글린 선(Wire).
    한 토막 양 끝의 둥글림이 그 토막 길이를 넘으면 오류(어느 토막인지 알려 줌). 닫으면 처음 · 끝 꼭짓점도 둥글린다."""
    P = [_a(p) for p in points]
    if closed and len(P) > 2 and np.linalg.norm(P[0] - P[-1]) < 1e-9:
        P = P[:-1]
    if len(P) < 2 or (closed and len(P) < 3):
        raise RuntimeError("꺾은선: 점이 모자랍니다(열린 선 2개 · 닫힌 선 3개 이상)")
    k = len(P)
    nseg = k if closed else k - 1
    for i in range(nseg):
        if np.linalg.norm(P[(i + 1) % k] - P[i]) < 1e-9:
            raise RuntimeError(f"꺾은선: {i + 1}번째와 {(i + 1) % k + 1}번째 점이 같은 자리입니다")
    R = [float(radii)] * k if np.isscalar(radii) else [float(x) for x in radii] + [0.0] * (k - len(radii))
    corners, tlen = {}, [0.0] * k   # 꼭짓점 i → (들어오는 접점, 가운데 점, 나가는 접점), 접점까지 거리
    for i in (range(k) if closed else range(1, k - 1)):
        r = R[i]
        if r <= 0:
            continue
        p0, p1, p2 = P[i - 1], P[i], P[(i + 1) % k]
        d1, d2 = _unit(p0 - p1), _unit(p2 - p1)
        th = math.acos(max(-1.0, min(1.0, float(np.dot(d1, d2)))))   # 두 토막 사이 각
        if th > math.pi - 1e-6:
            continue   # 곧게 이어지는 점 — 둥글릴 것 없음
        if th < 1e-6:
            raise RuntimeError(f"꺾은선: {i + 1}번째 점에서 선이 되돌아갑니다")
        t = r / math.tan(th / 2)
        bis = _unit(d1 + d2)
        cen = p1 + bis * (r / math.sin(th / 2))
        corners[i] = (p1 + d1 * t, cen - bis * r, p1 + d2 * t); tlen[i] = t
    for i in range(nseg):
        j = (i + 1) % k; L_ = float(np.linalg.norm(P[j] - P[i]))
        if tlen[i] + tlen[j] > L_ + 1e-9:
            raise RuntimeError(f"꺾은선: {i + 1}→{j + 1}번째 토막({L_:.2f}mm)에 둥글림이 {tlen[i] + tlen[j]:.2f}mm 필요합니다 — 반지름을 줄이세요")
    Vc = lambda p: cq.Vector(*p)
    edges = []
    cur = corners[0][2] if closed and 0 in corners else P[0]
    for j in list(range(1, k)) + ([0] if closed else []):
        tgt = corners[j][0] if j in corners else P[j]
        if np.linalg.norm(tgt - cur) > 1e-9:
            edges.append(cq.Edge.makeLine(Vc(cur), Vc(tgt)))
        if j in corners:
            a, m, b = corners[j]
            edges.append(cq.Edge.makeThreePointArc(Vc(a), Vc(m), Vc(b))); cur = b
        else:
            cur = tgt
    return cq.Wire.assembleEdges(edges)


# ───────── ③ 등매개 곡선 ─────────
def uv_bounds(face):
    return BRepTools.UVBounds_s(face.wrapped)


def uv_of(face, p):
    """면 위(가까운) 점 p 의 (u, v)."""
    s = BRep_Tool.Surface_s(face.wrapped)
    pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(*_a(p)), s)
    if pr.NbPoints() < 1:
        raise RuntimeError("고른 자리를 면에 내리지 못했습니다")
    return pr.LowerDistanceParameters()


def _clip(face, crv, d, val, a, b, n=400):
    """등매개 곡선 [a, b] 중 다듬은 면 안(경계 포함)에 드는 토막만 — 면 UV 에서 점마다 안팎을 가르고 경계는 반씩 좁혀 찾는다."""
    from OCP.BRepTopAdaptor import BRepTopAdaptor_FClass2d
    from OCP.gp import gp_Pnt2d
    from OCP.TopAbs import TopAbs_OUT
    fc = BRepTopAdaptor_FClass2d(face.wrapped, 1e-7)
    inside = lambda t: fc.Perform(gp_Pnt2d(val, t) if d == "u" else gp_Pnt2d(t, val)) != TopAbs_OUT
    ts = np.linspace(a, b, n + 1); ins = [inside(t) for t in ts]

    def edge_at(t_in, t_out):
        for _ in range(40):
            m = (t_in + t_out) / 2
            t_in, t_out = (m, t_out) if inside(m) else (t_in, m)
        return t_in
    runs, i = [], 0
    while i <= n:
        if not ins[i]:
            i += 1; continue
        j = i
        while j + 1 <= n and ins[j + 1]:
            j += 1
        t0 = a if i == 0 else edge_at(ts[i], ts[i - 1])
        t1 = b if j == n else edge_at(ts[j], ts[j + 1])
        if t1 - t0 > 1e-9:
            runs.append((t0, t1))
        i = j + 1
    return [cq.Edge(BRepBuilderAPI_MakeEdge(crv, t0, t1).Edge()) for t0, t1 in runs]


def isoparam(face, ratio=0.5, direction="u", near=None, clip=True):
    """곡면 위 등매개 곡선. direction "u" = U 가 일정(V 를 따라 가는 선), "v" = V 가 일정.
    ratio 는 면 매개변수 범위 안 비율(0~1), near(점)를 주면 그 점을 지나는 선. clip 이면 다듬은 면(구멍 · 잘린 끝) 밖은 버린다."""
    face = face if isinstance(face, cq.Face) else cq.Face(face.wrapped)
    u0, u1, v0, v1 = uv_bounds(face)
    s = BRep_Tool.Surface_s(face.wrapped)
    d = str(direction).lower()
    if d not in ("u", "v"):
        raise RuntimeError(f"방향은 u 또는 v 입니다: {direction}")
    if near is not None:
        u, v = uv_of(face, near)
        val = u if d == "u" else v
    else:
        rt = float(ratio)
        if not 0.0 <= rt <= 1.0:
            raise RuntimeError(f"비율은 0~1 입니다: {rt:g}")
        val = (u0 + rt * (u1 - u0)) if d == "u" else (v0 + rt * (v1 - v0))
    crv, a, b = (s.UIso(val), v0, v1) if d == "u" else (s.VIso(val), u0, u1)
    if clip:
        es = _clip(face, crv, d, val, a, b)
        if not es:
            raise RuntimeError("그 자리의 등매개 곡선이 다듬은 면 밖에만 있습니다")
        return es[0] if len(es) == 1 else cq.Compound.makeCompound(es)
    return cq.Edge(BRepBuilderAPI_MakeEdge(crv, a, b).Edge())


# ───────── 앱에 붙이기 ─────────
def _run(orig_run):
    def run_op(app_, o):
        op = o["op"]
        if op not in NAMES:
            return orig_run(app_, o)
        import hutia_gsd_ui as GU
        p = dict(o.get("params", {})); ins = o.get("inputs", [])
        got = [(r, GU.resolve(app_, r)[0]) for r in ins]
        V = [(r, x) for r, x in got if r["kind"] == "vertex"]
        F = [(r, x) for r, x in got if r["kind"] == "face"]
        E = [(r, x) for r, x in got if r["kind"] == "edge"]
        if op == "circle3d":
            if len(V) >= 3:
                s = circle_3pt(V[0][1], V[1][1], V[2][1], full=bool(p.get("full", False)))
            else:
                cen, nrm = p.get("center", (0, 0, 0)), p.get("normal", (0, 0, 1))
                if V:
                    cen = _a(V[0][1])
                if F:   # 평면(면) → 그 면의 법선, 누른 자리가 있으면 그 자리가 중심(점을 안 골랐을 때)
                    nn = F[0][1].normalAt(); nrm = (nn.x, nn.y, nn.z)
                    if not V and F[0][0].get("pos"):
                        cen = F[0][0]["pos"]
                elif E:  # 곧은 선 → 그 선이 축(법선)
                    a, b = E[0][1].startPoint(), E[0][1].endPoint(); nrm = (b - a).toTuple()
                s = circle(cen, float(p.get("radius", 10.0)), nrm, float(p.get("start", 0.0)), float(p.get("end", 360.0)))
            cen, r, _ = circle_of_3pt(*(s.positionAt(t) for t in (0.0, 0.31, 0.67)))
            return s, f"R{r:.2f} · 중심 ({cen[0]:.1f}, {cen[1]:.1f}, {cen[2]:.1f}) · 길이 {s.Length():.1f} mm"
        if op == "polyline":
            if len(V) < 2:
                raise RuntimeError("꺾은선: 점을 두 개 이상 차례로 고르세요(Ctrl)")
            pts = [x for _, x in V]
            s = polyline(pts, p.get("radii", p.get("radius", 0.0)), bool(p.get("closed", False)))
            arcs = sum(1 for e in s.Edges() if e.geomType() == "CIRCLE")
            return s, f"점 {len(pts)}개 · 둥근 꼭짓점 {arcs}개 · 길이 {s.Length():.1f} mm" + (" · 닫힘" if p.get("closed") else "")
        if op == "isoparam":
            if len(F) != 1:
                raise RuntimeError("등매개 곡선: 곡면(면) 하나를 고르세요 — 누른 자리를 지나는 선이 됩니다")
            near = F[0][0].get("pos") if p.get("at_pick", True) else None
            s = isoparam(F[0][1], float(p.get("ratio", 0.5)), p.get("direction", "u"), near=near)
            return s, f"{str(p.get('direction', 'u')).upper()} 일정 · 길이 {sum(e.Length() for e in s.Edges()):.1f} mm"
    return run_op


def _ask(app, title, fields):
    try:
        import hutia_gsd_extra_ui as X   # 곽두팔 값 창(시험 땐 app._extra_answer 로 대신 답)
        return X.ask(app, title, fields)
    except ImportError:
        a = dict(getattr(app, "_extra_answer", None) or {})
        return {k: a.get(k, d) for k, _, d, _ in fields}


def install(app=None):
    import hutia_gsd_ui as GU
    if not getattr(GU, "_curves3_installed", False):
        for k, v in NAMES.items():
            GU.OPS.setdefault(k, v)
        GU.run_op = _run(GU.run_op)
        try:
            GU.TIPS.update({"circle3d": "점 세 개 → 세 점 원(호) · 점 하나(+평면이나 곧은 선) → 중심 원 · 아무것도 없으면 원점 XY",
                            "polyline": "지나갈 점을 차례로 고르세요(Ctrl) → 곧은 선으로 잇고 꼭짓점을 「반지름」으로 둥글림",
                            "isoparam": "곡면의 한 자리를 누르세요 → 그 자리를 지나는 U(또는 V) 일정 선"})
            GU.GLYPH.update({"circle3d": "◯", "polyline": "⌇", "isoparam": "⋮"})
        except Exception:
            pass
        GU._curves3_installed = True
    if app is None or getattr(app, "_curves3_app", False):
        return
    app._curves3_app = True

    def go(op, inputs, params):
        GU.show_panel(app); o = GU.add_op(app, op, inputs, params); app.refresh_view()
        b = app.gsd_built.get(o["id"], (None, ""))
        msg = f"{NAMES[op]} {o['name']}: {b[1]}" if b[0] is not None else f"⚠ {NAMES[op]}: {b[1]}"
        app.statusBar().showMessage(msg)
        return o

    def sel():
        s = GU.selection(app)
        return [r for r in s if r["kind"] == "edge"], [r for r in s if r["kind"] == "face"], [r for r in s if r["kind"] == "vertex"]

    def circle3d():
        E, F, V = sel()
        if len(V) >= 3:
            v = _ask(app, "3D 원 — 세 점", [("full", "온 원(끄면 세 점을 지나는 호)", False, None)])
            return None if v is None else go("circle3d", V[:3], dict(v))
        v = _ask(app, "3D 원 — 중심 · 반지름", [("radius", "반지름", 10.0, (1e-4, 1e5)), ("start", "시작각(°)", 0.0, (-360, 360)),
                                            ("end", "끝각(°)", 360.0, (-360, 720))])
        return None if v is None else go("circle3d", V[:1] + (F[:1] or E[:1]), dict(v))

    def polyline_():
        E, F, V = sel()
        if len(V) < 2:
            app.statusBar().showMessage("꺾은선: 지나갈 점을 두 개 이상 차례로 고르세요(고르기 [점], Ctrl)"); return None
        v = _ask(app, "꺾은선", [("radius", "꼭짓점 반지름(0 = 뾰족)", 0.0, (0, 1e5)), ("closed", "닫기", False, None)])
        return None if v is None else go("polyline", V, dict(v))

    def isoparam_():
        E, F, V = sel()
        if len(F) != 1:
            app.statusBar().showMessage("등매개 곡선: 곡면의 한 자리를 누르세요(면 하나)"); return None
        v = _ask(app, "등매개 곡선", [("direction", "방향", "u", [("U 일정", "u"), ("V 일정", "v")]), ("at_pick", "누른 자리를 지나게", True, None),
                                   ("ratio", "비율(누른 자리 안 쓸 때)", 0.5, (0, 1))])
        return None if v is None else go("isoparam", F[:1], dict(v))

    app.gsd_curves3 = {"circle3d": circle3d, "polyline": polyline_, "isoparam": isoparam_}
    menu = getattr(app, "gsd_wire_menu", None)
    if menu is not None:
        menu.addSeparator()
        acts = getattr(app, "gsd_tb_actions", None)
        for k in ("circle3d", "polyline", "isoparam"):
            a = menu.addAction(NAMES[k]); a.setToolTip(GU.TIPS.get(k, "")); a.triggered.connect(lambda *_, f=app.gsd_curves3[k]: f())
            if isinstance(acts, dict):
                acts[NAMES[k]] = a
