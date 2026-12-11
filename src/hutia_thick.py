# 휴티아 두껍게(Thick Surface) · 면-면 필렛 · 3접선 필렛 — 박철중 2026-12-11(곽두팔 msg_e560dc60)
# 카티아 Part Design 의 Thick Surface · Face-Face Fillet · Tritangent Fillet 꼴. hutia_model 을 고치지 않고 import 하면 등록된다.
#   thick(shape, d1, d2)                곡면(면 · 껍질) → 입체. d1 = 법선 쪽 두께, d2 = 반대쪽 두께(양쪽이면 둘 다).
#                                       실패하면 ThickError(어느 면 · 왜 · 자리) — 굽은 반지름보다 두꺼운 면, 띄운 면이 서로 부딪히는 면.
#   face_face(solid, f1, f2, R)         이웃하지 않은(모서리를 같이 쓰지 않는) 두 면 사이를 반지름 R 공으로 굴려 메운다(오목 = 살 더하기)
#                                       또는 깎는다(볼록 = 살 빼기). 사이에 낀 작은 면(모따기 · 계단)은 덮이거나 깎인다.
#   tritangent(solid, fa, fb, fc)       fa · fb 에 닿고 fc 를 없애며 fc 에 닿는 둥근 면(리브 끝 둥글리기) — 반지름은 저절로(두 벽 사이 반).
# 부품 작업: "thick"(곡면 묶음 작업 · 두께) · "ffillet"(면 둘 · R) · "tfillet"(면 셋)
import math

import numpy as np
import cadquery as cq
from OCP.BRepOffset import BRepOffset_MakeOffset, BRepOffset_Skin
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
from OCP.GeomAbs import GeomAbs_Intersection, GeomAbs_Arc
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.TopAbs import TopAbs_IN, TopAbs_ON
from OCP.BRep import BRep_Tool
from OCP.gp import gp_Pnt

import hutia_gsd as G


class ThickError(RuntimeError):
    """두껍게 실패 — faces = [{"i": 면 번호, "at": 자리, "why": 까닭}]"""
    def __init__(self, msg, faces=()):
        super().__init__(msg); self.faces = list(faces)


# ───────── 두껍게 ─────────
def _offset_shape(sh, d):
    mk = BRepOffsetAPI_MakeOffsetShape(); mk.PerformBySimple(sh.wrapped, float(d))
    if not mk.IsDone():
        return None
    return cq.Shape.cast(mk.Shape())


def _thicken(sh, d):
    """껍질/면 sh 를 법선 쪽으로 d(음수면 반대쪽) 두껍게 → 입체 또는 None."""
    b = BRepOffset_MakeOffset()
    b.Initialize(sh.wrapped, float(d), 1e-5, BRepOffset_Skin, False, False, GeomAbs_Intersection, True)
    try:
        b.MakeOffsetShape()
    except Exception:
        return None
    if not b.IsDone():
        return None
    s = cq.Shape.cast(b.Shape())
    sols = s.Solids() if hasattr(s, "Solids") else []
    if not sols:
        return None
    s = sols[0] if len(sols) == 1 else cq.Compound.makeCompound(sols)
    return s if BRepCheck_Analyzer(s.wrapped).IsValid() else None


def _face_reasons(faces, d1, d2):
    """면마다 못 띄우는 까닭(굽은 반지름 < 두께) — G.offset_check 로 양쪽을 본다."""
    out = []
    for i, f in enumerate(faces):
        for d in ([d1] if d1 > 0 else []) + ([-d2] if d2 > 0 else []):
            bad, worst = G.offset_check(f, d)
            if bad:
                p = bad[0] if not hasattr(bad[0], "toTuple") else bad[0].toTuple()
                out.append({"i": i, "at": [round(float(x), 2) for x in p], "why": f"{'법선' if d > 0 else '반대'} 쪽 {abs(d):g} mm — 굽은 반지름이 더 작음(여유 {worst:.2f})"})
                break
    return out


def thick(shape, d1=2.0, d2=0.0):
    """곡면 → 입체(카티아 Thick Surface). 돌려줌: (입체, 보고 dict)."""
    d1, d2 = float(d1), float(d2)
    if d1 < 0 or d2 < 0 or d1 + d2 <= 1e-9:
        raise ThickError("두께는 0 보다 커야 합니다(법선 쪽 + 반대쪽)")
    faces = shape.Faces()
    if not faces:
        raise ThickError("두껍게 할 곡면이 없습니다")
    pre = _face_reasons(faces, d1, d2)   # 굽은 반지름보다 두꺼우면 OCC 가 뒤집힌 입체를 내기도 해서 먼저 막는다
    if pre:
        b = pre[0]
        raise ThickError(f"두껍게 실패 — 면 {b['i'] + 1} @ {tuple(b['at'])}: {b['why']}", pre)
    if len(faces) > 1:
        src, info = G.join(faces, 1e-3)
    else:
        src = faces[0]
    base = src
    if d2 > 0:   # 반대쪽 두께 — 먼저 반대쪽으로 d2 띄운 면에서 d1 + d2 두껍게
        base = _offset_shape(src, -d2)
        if base is None or not base.Faces():
            bad = _face_reasons(faces, d1, d2)
            raise ThickError("반대쪽 띄우기가 실패했습니다" + (f" — 면 {bad[0]['i'] + 1}: {bad[0]['why']}" if bad else ""), bad)
        base = base.Faces()[0] if len(base.Faces()) == 1 else base
    sol = _thicken(base, d1 + d2)
    if sol is None:
        bad = _face_reasons(faces, d1, d2)
        if not bad and len(faces) > 1:   # 면 하나씩 따로 두껍게 해 보고 안 되는 면을 짚는다(띄운 면끼리 부딪힘 · 이음 틈)
            for i, f in enumerate(faces):
                if thick_ok(f, d1, d2) is False:
                    c = f.Center(); bad.append({"i": i, "at": [round(c.x, 2), round(c.y, 2), round(c.z, 2)], "why": "이 면만 두껍게 해도 실패(면이 꼬였거나 너무 휨)"})
            if not bad:
                bad = [{"i": -1, "at": None, "why": "면 하나씩은 되지만 이어 붙인 곳에서 실패 — 이음 틈 · 꺾인 이음(G1 아님)을 보세요"}]
        msg = "두껍게 실패"
        if bad:
            b = bad[0]
            msg += f" — 면 {b['i'] + 1}{' @ ' + str(tuple(b['at'])) if b['at'] else ''}: {b['why']}" if b["i"] >= 0 else f" — {b['why']}"
        raise ThickError(msg, bad)
    area = sum(f.Area() for f in faces)
    rep = {"volume": sol.Volume(), "area": area, "d1": d1, "d2": d2, "ideal": area * (d1 + d2), "faces": len(faces)}
    return sol, rep


def thick_ok(face, d1, d2):
    try:
        thick(face, d1, d2); return True
    except ThickError:
        return False


# ───────── 필렛 공통 ─────────
def _np(v):
    return np.array(v.toTuple() if hasattr(v, "toTuple") else v, float)


def _out_normal(face, p):
    """입체 겉면의 바깥 법선(면 방향 반영)."""
    return _np(face.normalAt(cq.Vector(*map(float, p))))


def _on_face(face, p, tol=1e-3):
    uv = None
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    sas = ShapeAnalysis_Surface(BRep_Tool.Surface_s(face.wrapped))
    uv = sas.ValueOfUV(gp_Pnt(*map(float, p)), tol)
    st = BRepClass_FaceClassifier(face.wrapped, uv, tol).State()
    return st in (TopAbs_IN, TopAbs_ON)


def _offset_side(face, d):
    """면을 바깥 법선 쪽으로 d(음수면 안쪽) 띄운 면."""
    o = G._offset_face(face, d)
    if o is None:
        return None
    c = face.Center(); n = _out_normal(face, c.toTuple())
    q = G._proj(o, c.toTuple())
    if q is None:
        return None
    if np.dot(q - _np(c), n) * d < 0:   # 면 방향이 거꾸로 든 면(입체 안에서 뒤집힌 면)
        o = G._offset_face(face, -d)
    return o


def _resample(P, n):
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    st = np.linspace(0, s[-1], n)
    return np.c_[[np.interp(st, s, P[:, k]) for k in range(3)]].T


def _longest_run(ok):
    run, best = 0, (0, 0)
    for i, g in enumerate(list(ok) + [False]):
        if g:
            run += 1
            if run > best[1] - best[0]:
                best = (i - run + 1, i + 1)
        else:
            run = 0
    return best


def _line_meet(p1, u1, p2, u2):
    """두 선 p1 + a·u1, p2 + b·u2 가 가장 가까운 곳의 가운데(같은 평면이면 교점)."""
    A = np.array([[u1 @ u1, -(u1 @ u2)], [u1 @ u2, -(u2 @ u2)]]); b = np.array([(p2 - p1) @ u1, (p2 - p1) @ u2])
    try:
        a, bb = np.linalg.solve(A, b)
    except np.linalg.LinAlgError:
        return None
    return (p1 + a * u1 + p2 + bb * u2) / 2, a, bb


def _wire(pts_arc, poly):
    """원호(세 점) + 꺾은선 → 닫힌 선."""
    V = lambda p: cq.Vector(*map(float, p))
    es = [cq.Edge.makeThreePointArc(V(pts_arc[0]), V(pts_arc[1]), V(pts_arc[2]))]
    chain = [pts_arc[2]] + list(poly) + [pts_arc[0]]
    for a, b in zip(chain[:-1], chain[1:]):
        es.append(cq.Edge.makeLine(V(a), V(b)))
    return cq.Wire.assembleEdges(es)


def _loft(wires):
    s = cq.Solid.makeLoft(wires, False)
    if s.Volume() < 0:
        s = cq.Solid(s.wrapped.Reversed())
    return s


def _apply_tool(solid, tool, fill):
    sh = solid.fuse(tool) if fill else solid.cut(tool)
    try:
        sh = sh.clean()
    except Exception:
        pass
    sols = sh.Solids()
    return sols[0] if len(sols) == 1 else sh


def _ends(C, n_ext=0.15):
    """양 끝을 접선 방향으로 조금 늘인다(끝 단면이 면 끝에 걸려 실금이 남지 않게)."""
    t0 = C[1] - C[0]; t1 = C[-1] - C[-2]
    L = np.linalg.norm(C[-1] - C[0])
    return np.vstack([C[0] - t0 / np.linalg.norm(t0) * n_ext * L / len(C), C[1:-1], C[-1] + t1 / np.linalg.norm(t1) * n_ext * L / len(C)])


# ───────── 면-면 필렛 ─────────
def face_face(solid, f1, f2, R, mode="auto", n=31):
    """두 면 사이 R 공 필렛(카티아 Face-Face Fillet). mode: auto · fill(오목, 살 더하기) · cut(볼록, 살 빼기).
    돌려줌: (새 입체, 보고)."""
    R = float(R)
    if R <= 0:
        raise RuntimeError("필렛 반지름은 0 보다 커야 합니다")
    if any(e1.isSame(e2) for e1 in f1.Edges() for e2 in f2.Edges()):
        raise RuntimeError("두 면이 모서리를 같이 씁니다 — 보통 필렛(모서리 필렛)을 쓰세요")
    tries = {"fill": [1], "cut": [-1], "auto": [1, -1]}[mode]
    last = None
    for s in tries:
        o1, o2 = _offset_side(f1, s * R), _offset_side(f2, s * R)
        if o1 is None or o2 is None:
            last = "면을 띄우지 못했습니다(굽은 반지름이 R 보다 작은 면)"; continue
        sec = G._section_pts(o1, o2, 600)
        if sec is None:
            last = f"R {R:g} 공이 두 면에 함께 닿는 자리가 없습니다 — R 을 키우거나 줄여 보세요"; continue
        C = _resample(sec[0], max(n, 9))
        closed = np.linalg.norm(C[0] - C[-1]) < 1e-6
        Q1 = [G._proj(f1, c) for c in C]; Q2 = [G._proj(f2, c) for c in C]
        ok = [q1 is not None and q2 is not None and _on_face(f1, q1, 1e-2) and _on_face(f2, q2, 1e-2) for q1, q2 in zip(Q1, Q2)]
        a, b = _longest_run(ok)
        if b - a < 3:
            last = "공이 두 면 안쪽에 함께 닿는 자리가 거의 없습니다 — R 을 줄여 보세요"; continue
        if not closed or b - a < len(C):
            C = _resample(C[a:b], max(n, 9))
        try:
            tool, rep = _ff_tool(f1, f2, C, R, s, closed and b - a == len(ok))
        except RuntimeError as ex:
            last = str(ex); continue
        out = _apply_tool(solid, tool, s > 0)
        rep.update({"mode": "fill" if s > 0 else "cut", "R": R, "tool_volume": tool.Volume(), "volume": out.Volume(), "dvol": out.Volume() - solid.Volume()})
        return out, rep
    raise RuntimeError("면-면 필렛 실패 — " + (last or "?"))


def _ff_section(f1, f2, c, R, s, delta):
    q1, q2 = G._proj(f1, c), G._proj(f2, c)
    if q1 is None or q2 is None:
        return None
    a1, a2 = (c - q1) / np.linalg.norm(c - q1), (c - q2) / np.linalg.norm(c - q2)   # 닿는 점 → 공 중심
    T = np.cross(a1, a2)
    if np.linalg.norm(T) < 1e-6:
        raise RuntimeError("두 면이 평행합니다 — 3접선 필렛을 쓰세요")
    T /= np.linalg.norm(T)
    u1 = (q2 - c) - ((q2 - c) @ a1) * a1; u1 /= np.linalg.norm(u1)   # 면 1 위에서 모서리(꼭짓점 K) 쪽
    u2 = (q1 - c) - ((q1 - c) @ a2) * a2; u2 /= np.linalg.norm(u2)
    p1, p2 = q1 - delta * a1, q2 - delta * a2                          # 공 반대쪽으로 조금 겹치게(불리언 실금 막기)
    m = _line_meet(p1, u1, p2, u2)
    if m is None or m[1] <= 0 or m[2] <= 0:
        return None
    K = m[0]
    if np.linalg.norm(K - c) > 12 * R:   # 두 면이 거의 평행해 꼭짓점이 멀다 — 공 둘레 상자에서 자른다
        return None
    mid = c + R * ((q1 + q2) / 2 - c) / (np.linalg.norm((q1 + q2) / 2 - c) + 1e-15)
    return _wire((q1, mid, q2), [p2, K, p1]), q1, q2


def _ff_tool(f1, f2, C, R, s, closed):
    delta = max(0.02, 0.02 * R)
    wires, Q1, Q2 = [], [], []
    for c in _ends(C) if not closed else C:
        r = _ff_section(f1, f2, c, R, s, delta)
        if r is None:
            continue
        wires.append(r[0]); Q1.append(r[1]); Q2.append(r[2])
    if len(wires) < 3:
        raise RuntimeError("필렛 단면을 만들지 못했습니다(두 면이 이루는 꼭짓점이 공 쪽에 없음)")
    if closed:   # 한 바퀴 — 반씩 둘로 쓸어 합친다
        h = len(wires) // 2
        tool = _loft(wires[:h + 1]).fuse(_loft(wires[h:] + [wires[0]]))
    else:
        tool = _loft(wires)
    ra = _contact_report(f1, Q1, C, R); rb = _contact_report(f2, Q2, C, R)
    return tool, {"len": round(float(np.sum(np.linalg.norm(np.diff(C, axis=0), axis=1))), 2), "sections": len(wires),
                  "contact_err": max(ra, rb), "centers": C}


def _contact_report(face, Q, C, R):
    """닿는 점이 면 위에 있고 중심까지 R 인지(가장 큰 어긋남 mm)."""
    e = 0.0
    for q, c in zip(Q, C):
        e = max(e, abs(np.linalg.norm(c - q) - R))
    return round(e, 5)


# ───────── 3접선 필렛 ─────────
def _dist_grad(face, c):
    q = G._proj(face, c)
    if q is None:
        return None, None, None
    d = np.linalg.norm(c - q)
    return d, (c - q) / max(d, 1e-12), q


def _tri_center(fa, fb, fc, c0, T, r0, it=40):
    """fa · fb · fc 까지 거리가 같은 r 이고 c0 를 지나 T 에 수직인 평면 위의 공 중심 — 뉴턴법."""
    c = np.array(c0, float); r = float(r0)
    for _ in range(it):
        rows, F = [], []
        for f in (fa, fb, fc):
            d, g, _ = _dist_grad(f, c)
            if d is None:
                return None
            rows.append(list(g) + [-1.0]); F.append(d - r)
        rows.append(list(T) + [0.0]); F.append((c - c0) @ T)
        try:
            dx = np.linalg.solve(np.array(rows), -np.array(F))
        except np.linalg.LinAlgError:
            return None
        step = np.linalg.norm(dx[:3])
        if step > 0.5 * max(r, 1e-3):
            dx *= 0.5 * max(r, 1e-3) / step
        c, r = c + dx[:3], r + dx[3]
        if np.linalg.norm(dx) < 1e-9:
            break
    if r <= 0 or max(abs(F[i]) for i in range(3)) > 1e-4 * max(1, r):
        return None
    return c, r


def tritangent(solid, fa, fb, fc, n=31):
    """fa · fb 두 벽에 닿고 fc(없앨 면)에 닿는 둥근 면으로 fc 를 바꾼다(카티아 Tritangent Fillet). 돌려줌: (새 입체, 보고)."""
    P = np.array([v.toTuple() for v in fc.Vertices()] + [fc.Center().toTuple()], float)
    vs, ts = fc.tessellate(0.05, 0.2)
    P = np.array([v.toTuple() for v in vs], float)
    tc = np.array([P[list(t)].mean(0) for t in ts]) if ts else P
    c0 = tc[np.argmin(np.linalg.norm(tc - P.mean(0), axis=1))]   # 면 위의 가운데 자리(굽은 면은 평균점이 면 밖일 수 있음)
    w, V = np.linalg.eigh(np.cov((P - c0).T)); T0 = V[:, -1]          # fc 의 긴 쪽 = 공이 구르는 쪽(첫 짐작)
    nc = _out_normal(fc, G._proj(fc, c0))
    da, _, _ = _dist_grad(fa, c0); db, _, _ = _dist_grad(fb, c0)
    if da is None or db is None:
        raise RuntimeError("벽 면까지 거리를 못 잽니다")
    r0 = (da + db) / 2
    start = _tri_center(fa, fb, fc, c0 - nc * r0, T0, r0)
    if start is None:
        raise RuntimeError("세 면에 함께 닿는 공을 못 찾았습니다 — 두 벽이 없앨 면 양옆에 있는지 보세요")
    span = float(np.ptp((P - c0) @ T0))
    h = max(span / (n - 1), 1e-3)
    pts = {0: start}
    for sgn in (1, -1):   # 가운데에서 양쪽으로 굴려 나간다(굽은 리브도 따라감)
        c, r = start; T = T0 * sgn; k = 0
        while k < 4 * n:
            g = _tri_center(fa, fb, fc, c + T * h, T, r)
            if g is None:
                break
            k += 1
            c2, r2 = g
            if not all(_on_face(f, G._proj(f, c2), 1e-2) for f in (fa, fb, fc)):
                break
            T = (c2 - c) / np.linalg.norm(c2 - c); c, r = c2, r2
            pts[sgn * k] = (c, r)
    keys = sorted(pts)
    if len(keys) < 3:
        raise RuntimeError("공이 굴러갈 자리가 너무 짧습니다")
    C = np.array([pts[k][0] for k in keys]); Rr = np.array([pts[k][1] for k in keys])
    # 끝: 마지막 중심에서 면 끝까지 조금 더(면 위에 남은 실금 막기)
    Ce = _ends(C, 0.5)
    wires = []
    for i, c in enumerate(Ce):
        r = Rr[min(max(i, 0), len(Rr) - 1)]
        if i in (0, len(Ce) - 1):
            g = _tri_center(fa, fb, fc, c, (C[1] - C[0]) if i == 0 else (C[-1] - C[-2]), r)
            if g is not None:
                c, r = g
        qa, qb, qc = G._proj(fa, c), G._proj(fb, c), G._proj(fc, c)
        na, nb = (qa - c) / np.linalg.norm(qa - c), (qb - c) / np.linalg.norm(qb - c)
        nc = (qc - c) / np.linalg.norm(qc - c)
        D = 2 * r + 1.0
        wires.append(_wire((qa, qc, qb), [qb + D * nb, qb + D * nb + D * nc, qa + D * na + D * nc, qa + D * na]))
    tool = _loft(wires)
    out = _apply_tool(solid, tool, False)
    return out, {"R_min": float(Rr.min()), "R_max": float(Rr.max()), "len": round(float(np.sum(np.linalg.norm(np.diff(C, axis=0), axis=1))), 2),
                 "sections": len(wires), "centers": C, "volume": out.Volume(), "dvol": out.Volume() - solid.Volume()}


# ───────── 부품 작업 등록 ─────────
try:
    import hutia_model as M
except Exception:   # 엔진만 쓸 때
    M = None

NEW = {
    "ffillet": ("면-면 필렛", {"r": 3.0, "f1": {}, "f2": {}, "mode": "auto"}, False),
    "tfillet": ("3접선 필렛", {"fa": {}, "fb": {}, "fc": {}}, False),
}

if M is not None:
    M.FEATURES.update(NEW)
    _prev_apply = M._apply

    def _apply(solid, f, ctx):
        t = f["type"]
        if t not in NEW:
            return _prev_apply(solid, f, ctx)
        if solid is None:
            raise RuntimeError("앞에 입체가 없습니다(돌출 · 회전을 먼저)")
        p = M.resolved_params(f, ctx["env"])
        sh = solid.val()
        if t == "ffillet":
            if not p.get("f1") or not p.get("f2"):
                raise RuntimeError("면-면 필렛: 면 두 개를 고르세요")
            f1, f2 = M.find_face(solid, p["f1"]), M.find_face(solid, p["f2"])
            out, rep = face_face(sh, f1, f2, p["r"], p.get("mode", "auto"))
        else:
            if not (p.get("fa") and p.get("fb") and p.get("fc")):
                raise RuntimeError("3접선 필렛: 벽 두 면과 없앨 면(셋째)을 고르세요")
            out, rep = tritangent(sh, M.find_face(solid, p["fa"]), M.find_face(solid, p["fb"]), M.find_face(solid, p["fc"]))
        ctx.setdefault("fillet_rep", {})[f["id"]] = {k: v for k, v in rep.items() if k != "centers"}
        return cq.Workplane(obj=out), None
    M._apply = _apply
