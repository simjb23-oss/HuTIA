# 휴티아 곡면(GSD) 명령 4개 더 — 곡면 회전 · 면/모서리 추출 · 경계선 추출 · 평행 곡선 (김춘배 2026-12-11, 곽두팔 msg_b4d40794)
# 카티아 「없음」 대조에서 곡면 쪽 빈 곳을 메운다. 모두 순수 계산(파일 · 네트워크 없음) — 앱은 작업 기록으로 다시 부른다.
#   revolve(profile, axis, angle1, angle2)          선을 축 둘레로 돌린 면(카티아 Revolve — 두 각, 축은 선 · (점, 방향))
#   extract(shape, near, kind, propagation, ang)    면 · 모서리 뽑기(카티아 Extract — 점 이어짐 / 접선 이어짐)
#   boundary(shape, near, propagation, ang)         면 · 껍질의 열린 경계선(카티아 Boundary — 전체 / 접선 / 점)
#   parallel_curve(curve, support, d, side, mode)   곡면 위 곡선을 곡면을 따라 d 만큼 띄운 곡선(카티아 Parallel Curve — 측지 / 직선 거리)
import math

import numpy as np
import cadquery as cq
from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Pnt, gp_Dir, gp_Ax1, gp_Trsf

import hutia_gsd as G

_w = G._w


def _faces(shape):
    return shape.Faces() if hasattr(shape, "Faces") else [cq.Face(shape)]


def _edges(shape):
    return shape.Edges() if hasattr(shape, "Edges") else [cq.Edge(shape)]


def _pts(c, k=200):
    return np.array([c.positionAt(t).toTuple() for t in np.linspace(0, 1, k)])


def _nearest(items, p, k=60):
    """점 p 에 가장 가까운 면 · 모서리(표본점 거리)."""
    p = np.asarray(p, float)
    best, bd = None, np.inf
    for it in items:
        if isinstance(it, cq.Face):
            d = it.distance(cq.Vertex.makeVertex(*map(float, p)))
        else:
            d = float(np.min(np.linalg.norm(_pts(it, k) - p, axis=1)))
        if d < bd:
            best, bd = it, d
    return best, bd


def _end_tan(e, p):
    """모서리 e 의 끝점 p 쪽 접선(방향 부호 없음). 뒤집힌 모서리도 맞게 — tangentAt 은 모서리 방향을 따르지 않는다."""
    t0, t1 = np.array(e.positionAt(0).toTuple()), np.array(e.positionAt(1).toTuple())
    t = 0.0 if np.linalg.norm(t0 - p) <= np.linalg.norm(t1 - p) else 1.0
    v = np.array(e.tangentAt(t).toTuple())
    return v / (np.linalg.norm(v) + 1e-15)


def _tangent_chain(edge, edges, ang=0.5, tol=1e-3):
    """edge 에서 끝끼리 붙고 접선이 ang° 안으로 이어지는 모서리를 모두 모아 Wire 로.
    (hutia_gsd.tangent_chain 은 뒤집힌 모서리의 접선을 반대로 읽어 둥근 사각에서 끊긴다 — 그래서 따로 둔다)"""
    c = math.cos(math.radians(ang))
    chain = [edge]
    ends = [np.array(edge.startPoint().toTuple()), np.array(edge.endPoint().toTuple())]
    tips = [(ends[0], edge), (ends[1], edge)]
    while tips:
        p, cur = tips.pop()
        tc = _end_tan(cur, p)
        for e in edges:
            if any(e.isSame(x) for x in chain):
                continue
            a, b = np.array(e.startPoint().toTuple()), np.array(e.endPoint().toTuple())
            for q, other in ((a, b), (b, a)):
                if np.linalg.norm(q - p) < tol and abs(float(tc @ _end_tan(e, q))) >= c:
                    chain.append(e); tips.append((other, e))
                    break
            else:
                continue
            break
    if len(chain) == 1:
        return edge
    ws = cq.Wire.combine(chain, tol=tol)
    return ws[0] if len(ws) == 1 else cq.Compound.makeCompound(ws)


# ───────── 곡면 회전(Revolve) ─────────
def _axis(axis):
    """축 = 직선 모서리(Edge) 또는 (점, 방향)."""
    if isinstance(axis, cq.Edge):
        a, b = np.array(axis.startPoint().toTuple()), np.array(axis.endPoint().toTuple())
        if axis.geomType() != "LINE":
            raise RuntimeError("축은 곧은 선이어야 합니다")
        return a, (b - a) / np.linalg.norm(b - a)
    o, d = np.asarray(axis[0], float), np.asarray(axis[1], float)
    return o, d / np.linalg.norm(d)


def revolve(profile, axis=((0, 0, 0), (0, 0, 1)), angle1=360.0, angle2=0.0):
    """단면 선(Edge · Wire)을 축 둘레로 angle2 만큼 뒤로, angle1 만큼 앞으로 돌린 면(합 360 넘으면 안 됨).
    단면이 축을 가로지르면 면이 스스로 겹치므로 거절한다(카티아도 거절). 돌려줌: (면 또는 껍질, 보고)."""
    o, d = _axis(axis)
    tot = float(angle1) + float(angle2)
    if not (0 < tot <= 360.0 + 1e-9):
        raise RuntimeError(f"두 각의 합이 0~360 이어야 합니다(지금 {tot:g})")
    P = _pts(profile, 300)
    v = P - o
    rad = v - np.outer(v @ d, d)
    r = np.linalg.norm(rad, axis=1)
    if r.max() < 1e-9:
        raise RuntimeError("단면이 축 위에 있습니다")
    ref = rad[int(np.argmax(r))] / r.max()   # 단면 평면 안에서 축에 수직인 방향
    side = rad @ ref
    if side.min() < -1e-6 and side.max() > 1e-6:
        raise RuntimeError("단면이 축을 가로지릅니다 — 축 한쪽에 있어야 합니다")
    ax = gp_Ax1(gp_Pnt(*o), gp_Dir(*d))
    src = _w(profile)
    if angle2:
        tr = gp_Trsf(); tr.SetRotation(ax, -math.radians(angle2))
        src = BRepBuilderAPI_Transform(src, tr, True).Shape()
    sh = BRepPrimAPI_MakeRevol(src, ax, math.radians(tot)).Shape()
    fs = cq.Shape.cast(sh).Faces()
    if not fs:
        raise RuntimeError("회전 곡면을 만들지 못했습니다")
    out = fs[0] if len(fs) == 1 else cq.Shell.makeShell(fs)
    return out, {"faces": len(fs), "angle": tot, "area": round(sum(f.Area() for f in fs), 6), "touches_axis": bool(r.min() < 1e-6)}


# ───────── 면 · 모서리 추출(Extract) ─────────
def _shared(e1_list, e2_list):
    for a in e1_list:
        for b in e2_list:
            if a.isSame(b):
                return a
    return None


def _face_graph(faces, ang):
    """이웃 면(모서리 공유)과 그 모서리에서 접선으로 이어지는지(법선 꺾임 ≤ ang°)."""
    E = [f.Edges() for f in faces]
    nb = {i: [] for i in range(len(faces))}
    for i in range(len(faces)):
        for j in range(i + 1, len(faces)):
            e = _shared(E[i], E[j])
            if e is None:
                continue
            tangent = True
            for t in (0.25, 0.5, 0.75):
                p = np.array(e.positionAt(t).toTuple())
                na, _ = G._normal_at(faces[i], p); nb_, _ = G._normal_at(faces[j], p)
                c = abs(float(na @ nb_)) / (np.linalg.norm(na) * np.linalg.norm(nb_) + 1e-15)
                if math.degrees(math.acos(min(1.0, c))) > ang:
                    tangent = False
                    break
            nb[i].append((j, tangent)); nb[j].append((i, tangent))
    return nb


def extract(shape, near, kind="face", propagation="point", ang=0.5):
    """near 점에 가장 가까운 면(kind="face") · 모서리(kind="edge")를 뽑는다.
    propagation: "point"(그것 하나) · "tangent"(접선으로 ang° 안에서 이어지는 것까지).
    돌려줌: (면 · 껍질 · 모서리 · Wire, 보고 {"count", "area" 또는 "length", "dist"})."""
    if kind == "edge":
        es = _edges(shape)
        e, dist = _nearest(es, near)
        if propagation == "tangent":
            w = _tangent_chain(e, es, ang=max(ang, 1e-6))
            n = len(w.Edges()) if isinstance(w, cq.Wire) else 1
            return w, {"count": n, "length": round(w.Length(), 6), "dist": round(dist, 6)}
        return e, {"count": 1, "length": round(e.Length(), 6), "dist": round(dist, 6)}
    fs = _faces(shape)
    f0, dist = _nearest(fs, near)
    if propagation != "tangent":
        return f0, {"count": 1, "area": round(f0.Area(), 6), "dist": round(dist, 6)}
    i0 = next(i for i, f in enumerate(fs) if f.isSame(f0))
    g = _face_graph(fs, ang)
    seen, todo = {i0}, [i0]
    while todo:
        i = todo.pop()
        for j, tangent in g[i]:
            if tangent and j not in seen:
                seen.add(j); todo.append(j)
    pick = [fs[i] for i in sorted(seen)]
    out = pick[0] if len(pick) == 1 else G.join(pick, tol=1e-3)[0]
    return out, {"count": len(pick), "area": round(sum(f.Area() for f in pick), 6), "dist": round(dist, 6)}


# ───────── 경계선 추출(Boundary) ─────────
def _free_edges(shape, tol=1e-3):
    """어느 한 면에만 붙은 모서리(이음매 seam 은 뺀다) — 열린 경계."""
    from OCP.TopAbs import TopAbs_SHELL, TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp, TopExp_Explorer
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.BRep import BRep_Tool
    from OCP.TopoDS import TopoDS
    fs = _faces(shape)
    if len(fs) == 1:
        sh = _w(fs[0])
    else:
        ex = TopExp_Explorer(_w(shape), TopAbs_SHELL)
        sh = _w(shape) if ex.More() else G.join(fs, tol)[0].wrapped
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(sh, TopAbs_EDGE, TopAbs_FACE, m)
    out = []
    for i in range(1, m.Extent() + 1):
        e = TopoDS.Edge_s(m.FindKey(i)); anc = m.FindFromIndex(i)
        if anc.Size() != 1:
            continue
        if BRep_Tool.IsClosed_s(e, TopoDS.Face_s(anc.First())) or BRep_Tool.Degenerated_s(e):
            continue   # 원통 · 회전면의 이음매, 꼭짓점으로 줄어든 모서리
        out.append(cq.Edge(e))
    return out


def _free_wires(shape, tol=1e-3):
    es = _free_edges(shape, tol)
    return cq.Wire.combine(es, tol=tol) if es else []


def _tangent_chain(edge, edges, ang=0.5, tol=1e-3):
    """edge 에서 끝끼리 붙고 접선이 ang° 안으로 이어지는 모서리를 모은 Wire.
    모서리 방향(앞뒤)이 섞여 있어도 되게 접선은 방향 없이(|cos|) 비교한다."""
    def ends(e):
        # positionAt · tangentAt 은 같은 곡선 매개변수를 쓴다(startPoint 는 뒤집힌 모서리에서 반대 끝이라 섞지 않는다)
        return [(np.array(e.positionAt(t).toTuple()), np.array(e.tangentAt(t).toTuple())) for t in (0.0, 1.0)]
    cos_t = math.cos(math.radians(max(ang, 1e-6)))
    chain = [edge]; todo = [edge]
    while todo:
        cur = todo.pop()
        for p, t in ends(cur):
            for e in edges:
                if any(e.isSame(c) for c in chain):
                    continue
                for q, u in ends(e):
                    if np.linalg.norm(q - p) < tol and abs(t @ u) / (np.linalg.norm(t) * np.linalg.norm(u) + 1e-15) >= cos_t:
                        chain.append(e); todo.append(e)
                        break
    if len(chain) == 1:
        return edge
    ws = cq.Wire.combine(chain, tol=tol)
    return ws[0] if len(ws) == 1 else cq.Compound.makeCompound(ws)


def boundary(shape, near=None, propagation="complete", ang=0.5, tol=1e-3):
    """면 · 껍질의 열린 경계(다른 면과 붙지 않은 모서리).
    propagation: "complete"(전체 — near 가 있으면 그 점에 가까운 고리 하나) · "tangent"(near 모서리에서 접선으로 이어지는 데까지) · "point"(near 모서리 하나).
    돌려줌: (Wire 또는 여러 Wire 의 Compound, 보고 {"loops", "edges", "length", "closed"})."""
    ws = _free_wires(shape, tol)
    if not ws:
        raise RuntimeError("열린 경계가 없습니다 — 닫힌 입체 · 껍질입니다")
    if near is None:
        if propagation != "complete":
            raise RuntimeError("접선 · 점 이어짐은 경계 위 점(near)이 있어야 합니다")
        out = ws[0] if len(ws) == 1 else cq.Compound.makeCompound(ws)
        return out, {"loops": len(ws), "edges": sum(len(w.Edges()) for w in ws),
                     "length": round(sum(w.Length() for w in ws), 6), "closed": all(w.IsClosed() for w in ws)}
    w, _ = _nearest(ws, near)
    if propagation == "complete":
        return w, {"loops": 1, "edges": len(w.Edges()), "length": round(w.Length(), 6), "closed": w.IsClosed()}
    es = [e for x in ws for e in x.Edges()]
    e, _ = _nearest(es, near)
    if propagation == "point":
        return e, {"loops": 0, "edges": 1, "length": round(e.Length(), 6), "closed": False}
    c = _tangent_chain(e, es, ang=max(ang, 1e-6), tol=tol)
    n = len(c.Edges()) if isinstance(c, cq.Wire) else 1
    return c, {"loops": 0, "edges": n, "length": round(c.Length(), 6), "closed": bool(isinstance(c, cq.Wire) and c.IsClosed())}


# ───────── 평행 곡선(Parallel Curve) ─────────
def _support_face(support, p):
    return _nearest(_faces(support), p)[0]


def parallel_curve(curve, support, d, side=None, mode="geodesic", n=61, steps=40):
    """곡면(support) 위 곡선(curve)을 곡면을 따라 옆으로 d mm 띄운 곡선.
    side: 그쪽으로 띄울 점(없으면 법선×접선 쪽). mode: "geodesic"(곡면 위 길이 d) · "euclidean"(곧은 거리 d).
    곡면에서 한 점씩 옆으로 걸어 간 뒤 그 점들을 지나는 스플라인을 곡면에 다시 내려 앉힌다.
    돌려줌: (모서리 · Wire, 보고 {"points", "dist_min", "dist_max", "on_surface"})."""
    d = float(d)
    if d <= 0:
        raise RuntimeError("거리는 0 보다 커야 합니다")
    closed = bool(getattr(curve, "IsClosed", lambda: False)())
    ts = np.linspace(0, 1, n, endpoint=not closed)
    P = np.array([curve.positionAt(t).toTuple() for t in ts])
    T = np.array([curve.tangentAt(t).toTuple() for t in ts])
    f0 = _support_face(support, P[len(P) // 2])
    sgn = 1.0
    if side is not None:
        nm, _ = G._normal_at(f0, P[len(P) // 2])
        dirm = np.cross(nm, T[len(P) // 2])
        sgn = 1.0 if dirm @ (np.asarray(side, float) - P[len(P) // 2]) >= 0 else -1.0
    out = []
    h = d / steps
    for p, t in zip(P, T):
        x = p.copy()
        f = _support_face(support, x)
        nm, _ = G._normal_at(f, x)
        dv = sgn * np.cross(nm, t)
        dv /= np.linalg.norm(dv)
        walked = 0.0
        for _ in range(steps * 4):
            if mode == "euclidean":
                if np.linalg.norm(x - p) >= d:
                    break
                step = h
            else:
                if walked >= d - 1e-12:
                    break
                step = min(h, d - walked)
            prev = x
            y = G._proj(f, x + step * dv)
            if y is None:
                raise RuntimeError("곡면 밖으로 나갔습니다 — 거리를 줄이세요")
            walked += np.linalg.norm(y - x)
            x = y
            f = _support_face(support, x)
            nm, _ = G._normal_at(f, x)
            dv = (x - prev) - ((x - prev) @ nm) * nm   # 곡면에 붙은 채 같은 쪽으로
            dv /= np.linalg.norm(dv) + 1e-15
        if mode == "euclidean":   # 마지막 걸음 안에서 곧은 거리가 꼭 d 인 자리(이분법)
            lo, hi = 0.0, 1.0
            for _ in range(50):
                m = 0.5 * (lo + hi)
                q = G._proj(f, prev + m * (x - prev))
                lo, hi = (m, hi) if np.linalg.norm(q - p) < d else (lo, m)
            x = G._proj(f, prev + 0.5 * (lo + hi) * (x - prev))
        out.append(x)
    Q = np.array(out)
    e = G.curve([tuple(q) for q in Q], closed=closed)
    S = _pts(e, 200)
    on = max(_nearest(_faces(support), s)[1] for s in S[::10])   # 만든 곡선이 곡면에서 뜬 정도
    D = np.linalg.norm(Q - P, axis=1)
    return e, {"points": len(Q), "dist_min": round(float(D.min()), 6), "dist_max": round(float(D.max()), 6), "on_surface": round(float(on), 6)}
