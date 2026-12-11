# 서브디비전 곡면 자가시험 (김춘배 2026-12-11) — 실행: python src/selftest_subd.py
import sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_subd as S

bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


c = S.Cage.box(40, 40, 40)
ok("상자 케이지 닫힘", c.check()["closed"])
V, F, _ = S.catmull_clark(c.V, c.F, (), 2)
ok("2번 나누면 사각 96개", len(F) == 96 and all(len(f) == 4 for f in F), str(len(F)))
r = np.linalg.norm(V, axis=1)
ok("상자가 둥글어짐(반지름 고르게)", r.max() / r.min() < 1.35, f"{r.min():.2f}~{r.max():.2f}")
t = time.time(); s, info = S.to_shape(c, level=3)
ok("입체로: 면 24 · 닫힘", isinstance(s, cq.Solid) and info["closed"] and info["patches"] == 24, f"{info} {time.time()-t:.1f}s")
ok("올바른 입체 · 부피 상자보다 작음", s.isValid() and 0.3 * 64000 < s.Volume() < 64000, f"{s.Volume():.0f}")
bb = s.BoundingBox()
ok("대칭(가운데 0)", max(abs(bb.center.x), abs(bb.center.y), abs(bb.center.z)) < 0.05)
# 이웃 면 이음 — 모서리 가운데에서 두 면 법선이 거의 같다(매끈함)
from OCP.BRepTools import BRepTools
import hutia_gsd as G
def _kinks(sh, nsamp=7):
    fs = sh.Faces(); out = []
    for e in sh.Edges():
        for tt in [0.05 + 0.9 * k / (nsamp - 1) for k in range(nsamp)]:
            p = e.positionAt(tt)
            ns = [f.normalAt(p) for f in fs if f.distance(cq.Vertex.makeVertex(*p.toTuple())) < 1e-3][:2]
            if len(ns) == 2:
                out.append(math.degrees(ns[0].getAngle(ns[1])))
    return out
k = _kinks(s); worst = max(k)
ok("이웃 면 꺾임 — 모든 이음매 7곳씩 최대 < 0.3°(극한면)", worst < 0.3, f"최대 {worst:.3f}° · 평균 {sum(k)/len(k):.4f}° · {len(k)}곳")
s_fit, _ = S.to_shape(c, level=3, method="fit")
kf = _kinks(s_fit)
ok("예전 방식(fit)보다 10배 넘게 매끈", max(kf) > 10 * worst, f"예전 최대 {max(kf):.2f}° → {worst:.3f}°")
cy, _ = S.to_shape(S.Cage.cylinder(20, 40, 8), level=3)
kc = _kinks(cy)
ok("원통(8갈래 꼭짓점) 꺾임 평균 < 0.2° · 최대 < 2°", sum(kc) / len(kc) < 0.2 and max(kc) < 2, f"최대 {max(kc):.2f}° · 평균 {sum(kc)/len(kc):.3f}°")
# 꼭짓점 끌기 → 모양이 따라감
c2 = S.Cage.box(40, 40, 40); [c2.move(i, 0, 0, 30) for i in (4, 5, 6, 7)]
s2, _ = S.to_shape(c2, level=2)
ok("윗면 꼭짓점 올리면 키가 커짐", s2.BoundingBox().zlen > s.BoundingBox().zlen + 15, f"{s2.BoundingBox().zlen:.1f}")
# 면 밀어내기(주둥이)
c3 = S.Cage.box(40, 40, 40); f = c3.extrude_face(1, 30)
ok("밀어내기 뒤 닫힘 · 면 10", c3.check()["closed"] and len(c3.F) == 10)
s3, i3 = S.to_shape(c3, level=2)
ok("밀어낸 쪽으로 늘어남", s3.BoundingBox().zmax > s.BoundingBox().zmax + 15 and i3["closed"], f"{s3.BoundingBox().zmax:.1f}")
# 주름: 윗면 네 모서리를 날카롭게 → 윗면이 더 평평(윗 가장자리 높이 ↑)
c4 = S.Cage.box(40, 40, 40)
for a, b in ((4, 5), (5, 7), (7, 6), (6, 4)):
    c4.crease(a, b)
V4, F4, _ = S.catmull_clark(c4.V, c4.F, c4.creases, 3)
V0, F0, _ = S.catmull_clark(c.V, c.F, (), 3)
ok("주름 모서리는 꺾인 채(꼭짓점 높이 20)", abs(V4[4][2] - 20) < 1e-9 and V0[4][2] < 19, f"{V4[4][2]:.2f} vs {V0[4][2]:.2f}")
s4, i4 = S.to_shape(c4, level=3)
ok("주름 케이지도 입체", i4["closed"] and s4.isValid())
# 원통 케이지
c5 = S.Cage.cylinder(20, 40, 8)
s5, i5 = S.to_shape(c5, level=2)
ok("원통 케이지(팔각 · 위아래 8각 면) → 입체", i5["closed"] and s5.isValid(), str(i5))
# 주름이 한 꼭짓점에서 끝남(다트) · 고리 주름 — 극한면 판이 열리지 않게(2026-12-11 고침)
c8 = S.Cage.box(); c8.move(7, 5, 3, 2); c8.crease(0, 1)
s8, i8 = S.to_shape(c8, level=3)
ok("다트 주름(모서리 하나) → 입체", s8.isValid() and s8.Volume() > 0, i8.get("method"))
c9 = S.Cage.box(); c9.extrude_face(1, 12)
for e in ((0, 1), (1, 3), (3, 2), (2, 0)):
    c9.crease(*e)
s9, i9 = S.to_shape(c9, level=3)
ok("고리 주름 + 밀어낸 면 → 극한면 입체", s9.isValid() and s9.Volume() > 0 and i9.get("method") == "limit", i9.get("method"))
# 저장 모양
d = c4.to_dict(); c6 = S.Cage.from_dict(d)
ok("저장 · 읽기", c6.V == c4.V and c6.creases == c4.creases)
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import hutia_gsd_ui as GU
    S.install()
    s7, t7 = GU.run_op(None, {"op": "subd", "inputs": [], "params": {"cage": S.Cage.box(20, 20, 20).to_dict(), "level": 2}})
    ok("run_op 서브디비전", "입체" in t7 and GU.OPS.get("subd") == "서브디비전 곡면", t7)
except ImportError as ex:
    print("SKIP run_op", ex)
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
