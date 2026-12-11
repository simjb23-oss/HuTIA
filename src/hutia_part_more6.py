# 휴티아 마지막 빈 기능 4개 — 가변 구배 · 3D 코너 · 조립 피처(같이 뚫기) · 용접 기호 (김춘배 2026-12-11, 심준보 msg_21468fc7 「없는 거 다 넣어」)
# 순수 계산(파일 쓰기는 weld_dxf 만, 사람이 준 경로에). 원본 파일은 고치지 않는다.
#   variable_draft(solid, face_near, neutral_near, a0, a1, law="linear")  옆면 하나를 중립선을 따라 각도가 a0 → a1 로 바뀌게 기울인다(카티아 Variable Angle Draft)
#   corner3d(c1, c2, r, trim=True)       만나는 두 곡선 사이를 반지름 r 호로 둥글린다(카티아 GSD Corner 3D) → (호, 자른 c1, 자른 c2)
#   hole_tool(p, d, dia, depth) · assembly_cut(solids, tool)   조립 상태 그대로 여러 부품을 같이 뚫는다(카티아 Assembly Hole · Pocket)
#   weld_symbol(x, y, …) → 도면 요소 · weld_dxf(ents, path)       ISO 2553 용접 기호(카티아 Drafting Weld Symbol)
import math

import numpy as np
import cadquery as cq

import hutia_gsd_more5 as G5   # Law


def _v(p):
    return np.array(p.toTuple() if hasattr(p, "toTuple") else p, dtype=float)


def _nearest(items, p):
    p = cq.Vector(*p)
    return min(items, key=lambda s: s.distance(cq.Vertex.makeVertex(p.x, p.y, p.z)))


# ───────── 가변 구배 ─────────
def variable_draft(solid, face_near, neutral_near, a0, a1, law="linear", n=24):
    """평면 옆면(face_near 에 가까운 면)을 그 면의 직선 모서리(neutral_near 에 가까운 것 = 중립선)를 축으로,
    중립선 처음 → 끝을 따라 a0° → a1° 로 안쪽으로 기울인다(살을 덜어 냄). law = "linear" · "s" · Law."""
    face = _nearest(solid.Faces(), face_near)
    if face.geomType() != "PLANE":
        raise RuntimeError("가변 구배는 평면 옆면에만 됩니다")
    edge = _nearest(face.Edges(), neutral_near)
    if edge.geomType() != "LINE":
        raise RuntimeError("중립선은 곧은 모서리여야 합니다")
    L = law if isinstance(law, G5.Law) else G5.Law("s" if law == "s" else "linear", a0, a1)
    nrm = _v(face.normalAt(face.Center()))   # 바깥 법선
    A, B = _v(edge.startPoint()), _v(edge.endPoint())
    u = (B - A) / np.linalg.norm(B - A)
    up = np.cross(nrm, u)                    # 면 안에서 중립선에 수직
    if (_v(face.Center()) - A) @ up < 0:
        up = -up
    # 면이 중립선에서 위로 얼마나 올라가나
    P = np.array([e.positionAt(t).toTuple() for e in face.Edges() for t in np.linspace(0, 1, 9)])
    h = float(((P - A) @ up).max()) * 1.02 + 1e-6
    wires = []
    for k in range(n + 1):
        t = k / n
        ang = max(math.radians(L(t)), math.radians(0.01))
        p = A + (B - A) * t
        q = p + up * h
        r = q - nrm * h * math.tan(ang)
        o = p + nrm * max(h * 0.05, 0.5)     # 바깥쪽 여유(면을 확실히 덮게)
        wires.append(cq.Wire.makePolygon([cq.Vector(*o), cq.Vector(*(q + nrm * max(h * 0.05, 0.5))), cq.Vector(*r), cq.Vector(*p)], close=True))
    # 끝 단면은 중립선 밖으로 조금 늘여 모서리까지 확실히 자른다
    cutter = cq.Solid.makeLoft(wires, True)
    out = solid.cut(cutter)
    sol = out.Solids()
    if len(sol) != 1:
        raise RuntimeError("구배 뒤 입체가 갈라졌습니다 — 각도를 줄여 보세요")
    return sol[0]


# ───────── 3D 코너 ─────────
def _corner_lines(p1, t1, p2, t2, r):
    """점 p1 · 방향 t1(꼭짓점에서 멀어지는 쪽) 직선과 p2 · t2 직선 사이 반지름 r 호. → (호 시작, 끝, 중간, 꼭짓점)."""
    # 두 직선의 가장 가까운 점 = 꼭짓점
    w = p1 - p2; a, b, c = t1 @ t1, t1 @ t2, t2 @ t2; d, e = t1 @ w, t2 @ w
    den = a * c - b * b
    if abs(den) < 1e-12:
        raise RuntimeError("두 곡선이 나란합니다")
    s = (b * e - c * d) / den; u = (a * e - b * d) / den
    X1, X2 = p1 + s * t1, p2 + u * t2
    if np.linalg.norm(X1 - X2) > 1e-3 * max(1, np.linalg.norm(p1 - p2)):
        raise RuntimeError("두 곡선이 만나지 않습니다(꼬인 위치)")
    X = (X1 + X2) / 2
    th = math.acos(max(-1, min(1, t1 @ t2)))   # 두 갈래 사이 각
    if th < 1e-6 or th > math.pi - 1e-6:
        raise RuntimeError("두 곡선이 한 줄로 이어져 둥글릴 수 없습니다")
    dist = r / math.tan(th / 2)
    S, E = X + t1 * dist, X + t2 * dist
    bis = (t1 + t2) / np.linalg.norm(t1 + t2)
    C = X + bis * (r / math.sin(th / 2))
    M = C + (X - C) / np.linalg.norm(X - C) * r
    return S, E, M, X, dist


def _param(edge, p):
    from OCP.GeomAPI import GeomAPI_ProjectPointOnCurve
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.gp import gp_Pnt
    ad = BRepAdaptor_Curve(edge.wrapped)
    c, f, l = ad.Curve().Curve(), ad.FirstParameter(), ad.LastParameter()
    pr = GeomAPI_ProjectPointOnCurve(gp_Pnt(*map(float, p)), c)
    return min(max(pr.LowerDistanceParameter(), f), l), c, f, l


def corner3d(c1, c2, r, trim=True, it=40):
    """만나는(또는 끝이 닿는) 두 곡선을 반지름 r 호로 잇는다. 곡선이면 접점 접선으로 되풀이해 맞춘다."""
    if r <= 0:
        raise RuntimeError("반지름은 0보다 커야 합니다")
    # 만나는 점 근처 끝을 고른다
    ends = [(np.linalg.norm(_v(a) - _v(b)), a, b) for a in (c1.startPoint(), c1.endPoint()) for b in (c2.startPoint(), c2.endPoint())]
    _, a, b = min(ends, key=lambda x: x[0])
    X = (_v(a) + _v(b)) / 2

    def far(e, x):
        s, t = _v(e.startPoint()), _v(e.endPoint())
        return t if np.linalg.norm(s - x) < np.linalg.norm(t - x) else s

    def tan_at(e, p, away):
        u, c, f, l = _param(e, p)
        from OCP.gp import gp_Pnt, gp_Vec
        P = gp_Pnt(); V = gp_Vec(); c.D1(u, P, V)
        t = np.array([V.X(), V.Y(), V.Z()]); t /= np.linalg.norm(t)
        P = np.array([P.X(), P.Y(), P.Z()])
        return P, (t if (away - P) @ t > 0 else -t)

    f1, f2 = far(c1, X), far(c2, X)
    q1, q2 = X, X
    for _ in range(it):
        P1, T1 = tan_at(c1, q1, f1); P2, T2 = tan_at(c2, q2, f2)
        S, E, M, Xn, dist = _corner_lines(P1, T1, P2, T2, r)
        nq1, nq2 = S, E
        # 접점을 곡선 위로
        u1, cc1, *_ = _param(c1, nq1); u2, cc2, *_ = _param(c2, nq2)
        from OCP.gp import gp_Pnt
        g1, g2 = cc1.Value(u1), cc2.Value(u2)
        nq1 = np.array([g1.X(), g1.Y(), g1.Z()]); nq2 = np.array([g2.X(), g2.Y(), g2.Z()])
        moved = max(np.linalg.norm(nq1 - q1), np.linalg.norm(nq2 - q2))
        q1, q2 = nq1, nq2
        if moved < 1e-9:
            break
    P1, T1 = tan_at(c1, q1, f1); P2, T2 = tan_at(c2, q2, f2)
    S, E, M, Xn, dist = _corner_lines(P1, T1, P2, T2, r)
    if dist > min(c1.Length(), c2.Length()):
        raise RuntimeError("반지름이 너무 커서 곡선 밖으로 나갑니다")
    arc = cq.Edge.makeThreePointArc(cq.Vector(*S), cq.Vector(*M), cq.Vector(*E))
    if not trim:
        return arc, c1, c2
    return arc, _trim(c1, S, f1), _trim(c2, E, f2)


def _trim(e, p, keep_end):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    u, c, f, l = _param(e, p); uk, *_ = _param(e, keep_end)
    a, b = (u, l) if uk > u else (f, u)
    return cq.Edge(BRepBuilderAPI_MakeEdge(c, a, b).Edge())


# ───────── 조립 피처 ─────────
def hole_tool(p, d, dia, depth):
    d = cq.Vector(*d).normalized()
    return cq.Solid.makeCylinder(dia / 2, depth, cq.Vector(*p), d)


def assembly_cut(solids, tool):
    """조립(세계 좌표) 부품들을 tool 로 같이 뚫는다 → (새 부품 목록, 뚫린 부품 번호). 안 닿는 부품은 그대로."""
    out, hit = [], []
    for i, s in enumerate(solids):
        if s.intersect(tool).Volume() > 1e-9:
            r = s.cut(tool); out.append(r.Solids()[0] if len(r.Solids()) == 1 else r); hit.append(i)
        else:
            out.append(s)
    if not hit:
        raise RuntimeError("뚫을 도구가 어느 부품에도 닿지 않습니다")
    return out, hit


def assembly_hole(placed, p, d, dia, depth):
    """placed = [(부품 입체(자기 좌표), cq.Location)] → 같은 구멍을 각 부품 자기 좌표로 뚫은 입체 목록 · 뚫린 번호.
    조립 위치를 바꾸면 다시 부르면 된다(작업 기록에 p · d · dia · depth 만 적는다)."""
    tool = hole_tool(p, d, dia, depth)
    world = [s.moved(loc) for s, loc in placed]
    cut, hit = assembly_cut(world, tool)
    local = [c.moved(loc.inverse) if i in hit else s for i, (c, (s, loc)) in enumerate(zip(cut, placed))]
    return local, hit


# ───────── 용접 기호(ISO 2553) ─────────
WELD_TYPES = ("fillet", "v", "bevel", "square", "u", "j", "plug", "spot", "seam", "backing", "flare_v")


def _glyph(kind, x, y, s, down):
    """기준선 위(down=False) · 아래 기호 모양 선 목록."""
    k = -1 if down else 1
    L = []
    if kind == "fillet":
        L = [((x, y), (x, y + k * s)), ((x, y + k * s), (x + s, y))]
    elif kind == "v":
        L = [((x - s / 2, y + k * s), (x, y)), ((x, y), (x + s / 2, y + k * s))]
    elif kind == "bevel":
        L = [((x, y), (x, y + k * s)), ((x, y), (x + s * 0.7, y + k * s))]
    elif kind == "square":
        L = [((x - s / 4, y), (x - s / 4, y + k * s)), ((x + s / 4, y), (x + s / 4, y + k * s))]
    elif kind in ("u", "j"):
        L = [((x, y), (x, y + k * s * 0.4))] if kind == "u" else [((x, y), (x, y + k * s))]
        return L, [("arc", (x, y + k * s), s * 0.45, 180 if not down else 0, 360 if not down else 180)] if kind == "u" else [("arc", (x + s * 0.45, y + k * s), s * 0.45, 180 if not down else 90, 270 if not down else 180)]
    elif kind == "plug":
        L = [((x - s / 2, y), (x - s / 2, y + k * s * 0.6)), ((x - s / 2, y + k * s * 0.6), (x + s / 2, y + k * s * 0.6)), ((x + s / 2, y + k * s * 0.6), (x + s / 2, y))]
    elif kind == "spot":
        return [], [("circle", (x, y), s * 0.4)]
    elif kind == "seam":
        return [((x - s * 0.7, y - s * 0.15), (x + s * 0.7, y - s * 0.15)), ((x - s * 0.7, y + s * 0.15), (x + s * 0.7, y + s * 0.15))], [("circle", (x, y), s * 0.4)]
    elif kind == "backing":
        return [], [("arc", (x, y), s * 0.45, 180 if down else 0, 360 if down else 180)]
    elif kind == "flare_v":
        return [], [("arc", (x - s * 0.55, y + k * s), s * 0.55, 270 if not down else 0, 360 if not down else 90),
                    ("arc", (x + s * 0.55, y + k * s), s * 0.55, 180 if not down else 90, 270 if not down else 180)]
    return L, []


def weld_symbol(x, y, kind="fillet", side="arrow", size=None, length=None, pitch=None, count=None,
                all_around=False, field=False, tail=None, arrow_to=None, h=3.5, dashed_other=True):
    """(x, y) = 기준선 왼끝(화살 꺾이는 곳). arrow_to = 화살 끝(없으면 왼아래 45°). side = "arrow" · "other" · "both".
    글자: 왼쪽 size(예 a5 · z7) · 오른쪽 length(× count (pitch)). 돌려줌: 도면 요소 목록(hutia_dxf 요소 모양 + "text")."""
    if kind not in WELD_TYPES:
        raise RuntimeError(f"모르는 용접 종류: {kind}")
    if side not in ("arrow", "other", "both"):
        raise RuntimeError("side 는 arrow · other · both")
    s = h * 1.6; W = s * 6
    ents = []
    line = lambda p0, p1, layer="WELD": ents.append({"type": "line", "layer": layer, "p0": tuple(map(float, p0)), "p1": tuple(map(float, p1))})
    ax, ay = arrow_to if arrow_to else (x - s * 2, y - s * 2)
    line((ax, ay), (x, y))
    d = np.array([x - ax, y - ay]); d = d / (np.linalg.norm(d) or 1); n_ = np.array([-d[1], d[0]])
    tip = np.array([ax, ay]); bl = tip + d * s * 0.8
    line(tip, bl + n_ * s * 0.25); line(tip, bl - n_ * s * 0.25); line(bl + n_ * s * 0.25, bl - n_ * s * 0.25)
    line((x, y), (x + W, y))   # 실선 기준선
    if dashed_other:           # ISO 2553-A: 점선 기준선(반대쪽 표시)
        yy = y - s * 0.35
        k = 0.0
        while k < W:
            line((x + k, yy), (x + min(k + s * 0.5, W), yy), "WELD_DASH"); k += s * 0.8
    gx = x + W * 0.4
    sides = {"arrow": [False], "other": [True], "both": [False, True]}[side]
    # 실선 아래 = 화살 쪽(ISO A), 점선 쪽 = 반대 → 화살 쪽 기호는 기준선 아래, 반대쪽은 위
    for other in sides:
        down = not other
        base_y = (y - s * 0.35) if down and dashed_other else y
        Ls, Cs = _glyph(kind, gx, base_y, s, down)
        for p0, p1 in Ls:
            line(p0, p1)
        for c in Cs:
            if c[0] == "circle":
                ents.append({"type": "circle", "layer": "WELD", "c": c[1], "r": c[2]})
            else:
                ents.append({"type": "arc", "layer": "WELD", "c": c[1], "r": c[2], "a0": c[3], "a1": c[4]})
        ty = base_y + (-s * 0.6 - h if down else s * 0.4)
        if size:
            ents.append({"type": "text", "layer": "WELD", "p": (gx - s * 0.4 - h * 0.7 * len(str(size)), ty), "text": str(size), "h": h})
        if length or count:
            t = (f"{count}×{length}" if count else str(length)) + (f"({pitch})" if pitch else "")
            ents.append({"type": "text", "layer": "WELD", "p": (gx + s * 1.3, ty), "text": t, "h": h})
    if all_around:
        ents.append({"type": "circle", "layer": "WELD", "c": (x, y), "r": s * 0.35})
    if field:
        line((x, y), (x, y + s * 1.6))
        ents.append({"type": "line", "layer": "WELD", "p0": (x, y + s * 1.6), "p1": (x + s * 0.8, y + s * 1.3)})
        ents.append({"type": "line", "layer": "WELD", "p0": (x + s * 0.8, y + s * 1.3), "p1": (x, y + s * 1.0)})
    if tail:
        line((x + W, y), (x + W + s * 0.7, y + s * 0.7)); line((x + W, y), (x + W + s * 0.7, y - s * 0.7))
        ents.append({"type": "text", "layer": "WELD", "p": (x + W + s * 0.9, y - h / 2), "text": str(tail), "h": h})
    return ents


def weld_dxf(ents, path):
    """용접 기호 요소 → DXF(선 · 호 · 원은 hutia_dxf 와 같은 모양, 글자는 TEXT)."""
    import ezdxf
    from ezdxf import units
    doc = ezdxf.new("R2010"); doc.units = units.MM
    if "WELD_DASH" not in doc.layers:
        doc.layers.add("WELD_DASH", linetype="DASHED") if "DASHED" in doc.linetypes else doc.layers.add("WELD_DASH")
    msp = doc.modelspace()
    for e in ents:
        a = {"layer": e.get("layer", "0")}
        t = e["type"]
        if t == "line":
            msp.add_line(e["p0"], e["p1"], dxfattribs=a)
        elif t == "arc":
            msp.add_arc(e["c"], e["r"], e["a0"], e["a1"], dxfattribs=a)
        elif t == "circle":
            msp.add_circle(e["c"], e["r"], dxfattribs=a)
        elif t == "text":
            msp.add_text(e["text"], height=e.get("h", 3.5), dxfattribs=a).set_placement(e["p"])
    doc.saveas(path)
    return path
