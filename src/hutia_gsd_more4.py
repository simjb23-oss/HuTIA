# 휴티아 곡면(GSD) 명령 4개 더 — 연결 곡선 · 축별 크기 · 구 곡면 · 원통 곡면 (김춘배 2026-12-11, 심준보 msg_741abaeb 「추가기능 조사해서 투입」)
# 카티아 대조 「없음」 중 아무도 안 맡은 것(연결 곡선 빈도 3 · Affinity) + 미뤄 둔 것 중 가장 작은 것(구 · 원통 곡면). 순수 계산 — 앱은 작업 기록으로 다시 부른다.
#   connect(e1, e2, near1, near2, cont, t1, t2)   두 곡선 끝을 잇는 곡선(카티아 Connect Curve — 점 G0 · 접선 G1 · 곡률 G2, 장력)
#   affinity(shape, sx, sy, sz, origin, xdir, zdir) 좌표계 축마다 다른 배율(카티아 Affinity)
#   sphere(center, r, lat1, lat2, lon1, lon2)     구 곡면(위도 · 경도 범위)
#   cylinder(point, direction, r, l1, l2)         원통 곡면(축 방향 양쪽 길이)
# 곡면 설계 화면에는 install() 한 번 — run_op 를 감싸 "connect" · "affinity" · "sphere" · "cylinder" 작업을 더한다(곡면 설계 파일은 그대로).
import math

import numpy as np
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform, BRepBuilderAPI_MakeEdge
from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeCylinder
from OCP.Geom import Geom_BezierCurve
from OCP.TColgp import TColgp_Array1OfPnt
from OCP.gp import gp_Pnt, gp_Vec, gp_Dir, gp_Ax2, gp_GTrsf, gp_Mat, gp_XYZ

CONT = {"point": 0, "G0": 0, "tangency": 1, "G1": 1, "curvature": 2, "G2": 2}


def _v(p):
    return np.array(p.toTuple() if hasattr(p, "toTuple") else p, dtype=float)


# ───────── 연결 곡선 ─────────
def _end(edge, near=None, which=None):
    """곡선의 한 끝: (점, 바깥쪽 단위 접선, 곡률 벡터). which = "start" · "end" 또는 near 에 가까운 끝."""
    c = BRepAdaptor_Curve(edge.wrapped)
    u0, u1 = c.FirstParameter(), c.LastParameter()
    if which is None:
        a, b = _v(edge.startPoint()), _v(edge.endPoint())
        which = "start" if near is None or np.linalg.norm(a - _v(near)) <= np.linalg.norm(b - _v(near)) else "end"
    u = u0 if which == "start" else u1
    p, d1, d2 = gp_Pnt(), gp_Vec(), gp_Vec()
    c.D2(u, p, d1, d2)
    P = np.array([p.X(), p.Y(), p.Z()]); D1 = np.array([d1.X(), d1.Y(), d1.Z()]); D2 = np.array([d2.X(), d2.Y(), d2.Z()])
    s = np.linalg.norm(D1)
    if s < 1e-12:
        raise RuntimeError("곡선 끝에서 접선을 구하지 못했습니다")
    T = D1 / s
    K = (D2 - (D2 @ T) * T) / (s * s)   # 곡률 벡터(방향을 뒤집어도 같다)
    out = -T if which == "start" else T   # 곡선 밖으로 나가는 쪽
    return P, out, K


def _bezier(P):
    arr = TColgp_Array1OfPnt(1, len(P))
    for i, q in enumerate(P):
        arr.SetValue(i + 1, gp_Pnt(*map(float, q)))
    return cq.Edge(BRepBuilderAPI_MakeEdge(Geom_BezierCurve(arr)).Edge())


def connect(e1, e2, near1=None, near2=None, cont="G1", t1=1.0, t2=1.0, cont2=None):
    """e1 끝 → e2 끝을 잇는 곡선. cont · cont2 = 양 끝 이어짐(점 · 접선 · 곡률), t1 · t2 = 장력(음수면 접선 방향 뒤집기)."""
    c1 = CONT[cont]; c2 = CONT[cont2 or cont]
    P0, T0, K0 = _end(e1, near1); P1, T1, K1 = _end(e2, near2)
    L = float(np.linalg.norm(P1 - P0))
    if L < 1e-9:
        raise RuntimeError("두 끝이 이미 붙어 있습니다")
    if max(c1, c2) == 0:
        return cq.Edge.makeLine(cq.Vector(*P0), cq.Vector(*P1))
    # 5차 베지어: 끝마다 점 · 접선(P1 · P4) · 곡률(P2 · P3)을 맞춘다. 맞추지 않는 끝은 곧게 둔다.
    a, b = L / 5 * t1, L / 5 * t2   # 끝 속도 = 5a · 5b
    Q0, Q5 = P0, P1
    Q1 = P0 + a * T0 if c1 >= 1 else P0 + (P1 - P0) / 5
    Q4 = P1 + b * T1 if c2 >= 1 else P1 + (P0 - P1) / 5
    Q2 = 2 * Q1 - Q0 + ((5 * a) ** 2 * K0 / 20 if c1 >= 2 else 0) if c1 >= 1 else P0 + 2 * (P1 - P0) / 5
    Q3 = 2 * Q4 - Q5 + ((5 * b) ** 2 * K1 / 20 if c2 >= 2 else 0) if c2 >= 1 else P1 + 2 * (P0 - P1) / 5
    if c1 == 1:   # 접선만 — 곡률을 0으로(가운데 점을 접선 위에)
        Q2 = Q1 + a * T0
    if c2 == 1:
        Q3 = Q4 + b * T1
    return _bezier([Q0, Q1, Q2, Q3, Q4, Q5])


def end_report(e1, e2, conn, near1=None, near2=None):
    """이음 품질: 양 끝의 틈 · 접선 꺾임(°) · 곡률 차."""
    out = []
    for e, near in ((e1, near1), (e2, near2)):
        P, T, K = _end(e, near)
        Pc, Tc, Kc = _end(conn, P)
        out.append({"gap": float(np.linalg.norm(P - Pc)),
                    "angle": float(math.degrees(math.acos(max(-1.0, min(1.0, -(T @ Tc)))))),
                    "dk": float(np.linalg.norm(K - Kc))})
    return out


# ───────── 축별 크기 ─────────
def affinity(shape, sx=1.0, sy=1.0, sz=1.0, origin=(0, 0, 0), xdir=(1, 0, 0), zdir=(0, 0, 1)):
    """좌표계(origin · xdir · zdir) 축마다 sx · sy · sz 배. 모든 배율이 0보다 커야 한다."""
    if min(sx, sy, sz) <= 0:
        raise RuntimeError("배율은 0보다 커야 합니다")
    z = _v(zdir); z = z / np.linalg.norm(z)
    x = _v(xdir); x = x - (x @ z) * z
    if np.linalg.norm(x) < 1e-9:
        raise RuntimeError("X 방향이 Z 방향과 나란합니다")
    x = x / np.linalg.norm(x); y = np.cross(z, x)
    R = np.column_stack([x, y, z]); A = R @ np.diag([sx, sy, sz]) @ R.T
    o = _v(origin); t = o - A @ o
    g = gp_GTrsf()
    g.SetVectorialPart(gp_Mat(*map(float, A.flatten())))
    g.SetTranslationPart(gp_XYZ(*map(float, t)))
    return cq.Shape.cast(BRepBuilderAPI_GTransform(shape.wrapped, g, True).Shape())


# ───────── 구 · 원통 곡면 ─────────
def sphere(center=(0, 0, 0), r=10.0, lat1=-90.0, lat2=90.0, lon1=0.0, lon2=360.0, zdir=(0, 0, 1)):
    if r <= 0:
        raise RuntimeError("반지름은 0보다 커야 합니다")
    if not -90 <= lat1 < lat2 <= 90 or not 0 < lon2 - lon1 <= 360:
        raise RuntimeError("위도는 -90~90(아래 < 위), 경도 폭은 0~360° 여야 합니다")
    ax = gp_Ax2(gp_Pnt(*map(float, center)), gp_Dir(*map(float, zdir)))
    if lon1:
        ax.Rotate(ax.Axis(), math.radians(lon1))
    so = BRepPrimAPI_MakeSphere(ax, float(r), math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)).Shape()
    fs = [f for f in cq.Shape.cast(so).Faces() if f.geomType() == "SPHERE"]
    return fs[0] if len(fs) == 1 else cq.Shell.makeShell(fs)


def cylinder(point=(0, 0, 0), direction=(0, 0, 1), r=10.0, l1=20.0, l2=0.0, angle=360.0):
    """point 에서 direction 쪽으로 l1, 반대쪽으로 l2 만큼 뻗은 원통 곡면(옆면만)."""
    if r <= 0 or l1 + l2 <= 0:
        raise RuntimeError("반지름 · 길이는 0보다 커야 합니다")
    d = _v(direction); d = d / np.linalg.norm(d)
    base = _v(point) - l2 * d
    ax = gp_Ax2(gp_Pnt(*map(float, base)), gp_Dir(*map(float, d)))
    so = BRepPrimAPI_MakeCylinder(ax, float(r), float(l1 + l2), math.radians(angle)).Shape()
    return next(f for f in cq.Shape.cast(so).Faces() if f.geomType() == "CYLINDER")


# ───────── 곡면 설계 화면에 끼우기 ─────────
NAMES = {"connect": "연결 곡선", "affinity": "축별 크기", "sphere": "구 곡면", "cylinder": "원통 곡면"}


def install(app=None):
    """connect: inputs = 모서리 둘, params {near1, near2, cont, cont2, t1, t2}
    affinity: inputs = 모양 하나(그 전체), params {sx, sy, sz, origin, xdir, zdir}
    sphere · cylinder: inputs 없음, params = 위 함수 인자."""
    import hutia_gsd_ui as GU
    if getattr(GU, "_more4_installed", False):
        return
    for k, v in NAMES.items():
        GU.OPS.setdefault(k, v)
    if hasattr(GU, "WIRE_OPS") and "connect" not in GU.WIRE_OPS:
        GU.WIRE_OPS = tuple(GU.WIRE_OPS) + ("connect",)
    orig_run = GU.run_op

    def run_op(app_, o):
        p = dict(o.get("params", {})); ins = o.get("inputs", [])
        op = o["op"]
        if op == "connect":
            if len(ins) != 2 or any(r["kind"] != "edge" for r in ins):
                raise RuntimeError("이을 곡선(모서리) 두 개를 고르세요")
            e1, e2 = GU.resolve(app_, ins[0])[0], GU.resolve(app_, ins[1])[0]
            c = connect(e1, e2, p.get("near1"), p.get("near2"), p.get("cont", "G1"), float(p.get("t1", 1)), float(p.get("t2", 1)), p.get("cont2"))
            rp = end_report(e1, e2, c, p.get("near1"), p.get("near2"))
            return c, f"길이 {c.Length():.2f} mm · 꺾임 {max(r['angle'] for r in rp):.2g}°"
        if op == "affinity":
            s = GU.resolve(app_, ins[0])[1]
            out = affinity(s, *(float(p.get(k, 1)) for k in ("sx", "sy", "sz")), p.get("origin", (0, 0, 0)), p.get("xdir", (1, 0, 0)), p.get("zdir", (0, 0, 1)))
            return out, f"축별 크기 {p.get('sx', 1):g} × {p.get('sy', 1):g} × {p.get('sz', 1):g}"
        if op == "sphere":
            f = sphere(**p)
            return f, f"구 곡면 R{float(p.get('r', 10)):g} · 넓이 {f.Area():.1f} mm²"
        if op == "cylinder":
            f = cylinder(**p)
            return f, f"원통 곡면 R{float(p.get('r', 10)):g} · 넓이 {f.Area():.1f} mm²"
        return orig_run(app_, o)
    GU.run_op = run_op
    GU._more4_installed = True
