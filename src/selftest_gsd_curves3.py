# 3D 원 · 꺾은선 · 등매개 곡선 자체 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_gsd 를 찾는다(계산만 쓰면 없어도 됨)
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_gsd_curves3 as C  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


def err(fn):
    try:
        fn(); return ""
    except RuntimeError as e:
        return str(e)


def dists(e, c, n=60):
    return np.array([np.linalg.norm(np.array(e.positionAt(t).toTuple()) - c) for t in np.linspace(0, 1, n)])


# ① 3D 원
e = C.circle((1, 2, 3), 7.5, (1, 1, 0))
d = dists(e, np.array([1, 2, 3]))
nrm = np.array([1, 1, 0]) / math.sqrt(2)
P = np.array([e.positionAt(t).toTuple() for t in np.linspace(0, 1, 40)])
ok("원: 중심 (1,2,3) · R7.5 · 기운 평면 위 · 둘레 2πR", np.ptp(d) < 1e-6 and abs(d[0] - 7.5) < 1e-6 and np.abs((P - [1, 2, 3]) @ nrm).max() < 1e-6
   and abs(e.Length() - 2 * math.pi * 7.5) < 1e-6, (e.Length(),))
a = C.circle((0, 0, 0), 10, (0, 0, 1), 0, 90)
ok("호 0→90°: 길이 πR/2 · (10,0,0)에서 (0,10,0)까지", abs(a.Length() - math.pi * 5) < 1e-6 and np.allclose(a.startPoint().toTuple(), (10, 0, 0), atol=1e-6)
   and np.allclose(a.endPoint().toTuple(), (0, 10, 0), atol=1e-6))
a = C.circle((0, 0, 0), 10, (0, 0, 1), 300, 30)
ok("호 300→30°(0° 넘어감): 90°", abs(a.Length() - math.pi * 5) < 1e-6)
A3, B3, C3 = (10, 0, 5), (0, 10, 5), (-10, 0, 5)
cen, r, n = C.circle_of_3pt(A3, B3, C3)
ok("세 점 원: 중심 (0,0,5) · R10 · 법선 Z", np.allclose(cen, (0, 0, 5)) and abs(r - 10) < 1e-9 and abs(abs(n[2]) - 1) < 1e-9)
arc = C.circle_3pt(A3, B3, C3); full = C.circle_3pt(A3, B3, C3, full=True)
ok("세 점 호는 반원 · 온 원은 2πR", abs(arc.Length() - math.pi * 10) < 1e-6 and abs(full.Length() - 2 * math.pi * 10) < 1e-6)
ok("한 줄 위 세 점 · 반지름 0 은 알림", "한 줄" in err(lambda: C.circle_3pt((0, 0, 0), (1, 1, 1), (2, 2, 2))) and "반지름" in err(lambda: C.circle((0, 0, 0), 0)))

# ② 꺾은선
pts = [(0, 0, 0), (50, 0, 0), (50, 40, 0), (50, 40, 30)]
w0 = C.polyline(pts)
ok("꺾은선(뾰족): 토막 3 · 길이 120", len(w0.Edges()) == 3 and abs(w0.Length() - 120) < 1e-9)
w = C.polyline(pts, 5.0)
arcs = [x for x in w.Edges() if x.geomType() == "CIRCLE"]
exp = 120 - 2 * (2 * 5) + 2 * (math.pi / 2 * 5)   # 직각 두 곳: 접선 길이 5씩 빼고 사분원 더함
ok("꺾은선 R5: 둥근 꼭짓점 2 · 길이 = 120 − 20 + 5π", len(arcs) == 2 and abs(w.Length() - exp) < 1e-6, (w.Length(), exp))
es = w.Edges()
tang = []
for e1, e2 in zip(es[:-1], es[1:]):
    t1, t2 = e1.tangentAt(1.0), e2.tangentAt(0.0)
    tang.append(t1.normalized().dot(t2.normalized()))
ok("꺾은선: 이음마다 접선이 이어짐(G1)", min(tang) > 1 - 1e-6 and w.IsClosed() is False, tang)
sq = C.polyline([(0, 0, 0), (40, 0, 0), (40, 40, 0), (0, 40, 0)], 8.0, closed=True)
ok("닫힌 사각 R8: 닫힘 · 길이 = 160 − 8·8 + 2π·8", sq.IsClosed() and abs(sq.Length() - (160 - 64 + 2 * math.pi * 8)) < 1e-6, sq.Length())
ok("꺾은선: 점마다 다른 반지름(0 은 뾰족)", sum(1 for x in C.polyline(pts, [0, 5, 0, 0]).Edges() if x.geomType() == "CIRCLE") == 1)
m = err(lambda: C.polyline([(0, 0, 0), (10, 0, 0), (10, 10, 0)], 20.0))
ok("반지름이 토막보다 크면 어느 토막인지 알림", "토막" in m and "반지름을 줄이세요" in m, m)
ok("곧게 이어지는 점은 그냥 지남", abs(C.polyline([(0, 0, 0), (10, 0, 0), (20, 0, 0)], 3.0).Length() - 20) < 1e-9)
try:
    pv = cq.Workplane("YZ").circle(2.0).sweep(cq.Workplane("XY").add(w), transition="round").val().Volume()
except Exception as ex:   # 원 단면을 꺾은선 따라 — 둥글린 길은 스윕이 되어야 함
    print(ex); pv = -1
ok("꺾은선 R5 를 길로 Ø4 관 스윕 → 부피 ≈ π·2²·길이", pv > 0 and abs(pv - math.pi * 4 * exp) / (math.pi * 4 * exp) < 0.01, (pv, math.pi * 4 * exp))

# ③ 등매개 곡선
cyl = cq.Solid.makeCylinder(10, 30).Faces()
side = [f for f in cyl if f.geomType() == "CYLINDER"][0]
eu = C.isoparam(side, 0.5, "u"); ev = C.isoparam(side, 0.5, "v")
ok("원통 옆면: U 일정 = 높이 30 곧은 선 · V 일정 = 둘레 2π·10", abs(eu.Length() - 30) < 1e-6 and abs(ev.Length() - 2 * math.pi * 10) < 1e-6,
   (eu.Length(), ev.Length()))
en = C.isoparam(side, direction="v", near=(10, 0, 12.0))
ok("누른 자리(높이 12)를 지나는 V 일정 선 = 그 높이 원", abs(en.Length() - 2 * math.pi * 10) < 1e-6 and abs(en.positionAt(0.3).z - 12) < 1e-6)
sph = cq.Solid.makeSphere(20, angleDegrees1=-90).Faces()[0]   # cq 기본은 윗반구
m1 = C.isoparam(sph, 0.25, "u")
ok("구: U 일정 = 자오선(반원 πR)", abs(m1.Length() - math.pi * 20) < 1e-4, m1.Length())
holed = cq.Workplane("XY").box(60, 40, 2).faces(">Z").workplane().hole(10).faces(">Z").val()
ih = C.isoparam(holed, direction="u", near=(0, 0, 1))
L_ = sum(x.Length() for x in ih.Edges())
ok("구멍 뚫린 면: 구멍 자리는 잘려서 40 − 10", abs(L_ - 30) < 1e-6 and len(ih.Edges()) == 2, (L_, len(ih.Edges())))
ok("방향 · 비율이 틀리면 알림", "방향" in err(lambda: C.isoparam(side, 0.5, "w")) and "비율" in err(lambda: C.isoparam(side, 1.5)))

# 앱 run_op 감싸기(화면 없이 hutia_gsd_ui 가 있으면)
for cand in [os.environ.get("HUTIA_SRC", ""), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_gsd_ui.py")):
        sys.path.insert(1, cand); break
try:
    import hutia_gsd_ui as GU
    C.install(); C.install()
    n_wrap = GU.run_op.__qualname__
    ok("install 두 번 · 작업 이름표 3개", all(GU.OPS.get(k) == v for k, v in C.NAMES.items()) and getattr(GU, "_curves3_installed", False))
except ImportError as ex:
    print("[건너뜀] hutia_gsd_ui 없음", ex)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
