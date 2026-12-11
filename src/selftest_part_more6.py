# 가변 구배 · 3D 코너 · 조립 피처 · 용접 기호 자가시험 (김춘배 2026-12-11) — 실행: python src/selftest_part_more6.py
import sys, os, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_part_more6 as P6

bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


V = cq.Vector
# 1. 가변 구배: 상자 40×20×30 의 x=40 옆면, 아래 모서리(y 0→20) 중립, 0° → 10°
box = cq.Solid.makeBox(40, 20, 30)
s = P6.variable_draft(box, (40, 10, 15), (40, 10, 0), 0, 10)
th = math.radians(10)
expect = 0.5 * 900 * 20 / th * (-math.log(math.cos(th)))
dv = box.Volume() - s.Volume()
ok("덜어 낸 부피 = ∫½h²tanθ", abs(dv - expect) < 0.01 * expect, f"{dv:.2f} vs {expect:.2f}")
ok("올바른 입체", s.isValid())
bb = s.BoundingBox(); ok("아래 모서리(중립)는 그대로 x=40", abs(bb.xmax - 40) < 1e-6)
top_x = max(v.X for v in s.Vertices() if abs(v.Z - 30) < 1e-6 and abs(v.Y - 20) < 1e-6)
ok("y=20 윗변은 30·tan10° 들어감", abs(top_x - (40 - 30 * math.tan(th))) < 0.02, f"{top_x:.3f}")
s2 = P6.variable_draft(box, (40, 10, 15), (40, 10, 0), 5, 5)
ok("같은 각이면 보통 구배 부피", abs(box.Volume() - s2.Volume() - 0.5 * 900 * 20 * math.tan(math.radians(5))) < 1.0)
# 2. 3D 코너: 직각으로 만나는 두 직선 → 반지름 5
l1 = cq.Edge.makeLine(V(0, 0, 0), V(30, 0, 0)); l2 = cq.Edge.makeLine(V(0, 0, 0), V(0, 0, 30))
arc, t1, t2 = P6.corner3d(l1, l2, 5)
ok("직각 코너 호 = 원의 1/4", abs(arc.Length() - math.pi * 5 / 2) < 1e-6, f"{arc.Length():.4f}")
ok("자른 직선 길이 25", abs(t1.Length() - 25) < 1e-6 and abs(t2.Length() - 25) < 1e-6)
ok("이어짐(틈 0)", (arc.startPoint() - t1.startPoint()).Length < 1e-6 or (arc.startPoint() - t1.endPoint()).Length < 1e-6)
# 곡선: 반지름 50 호와 직선
c = cq.Edge.makeThreePointArc(V(0, 0, 0), V(25, 0, 6.7), V(50, 0, 0) * 1)  # 대충 곡선
l3 = cq.Edge.makeLine(V(0, 0, 0), V(0, 0, -30))
arc2, a2, b2 = P6.corner3d(c, l3, 3)
def tang(e, p):
    best = min(np.linspace(0, 1, 4001), key=lambda u: (e.positionAt(u) - p).Length)
    return e.tangentAt(best)
p = arc2.startPoint(); q = arc2.endPoint()
ang1 = min(tang(arc2, p).getAngle(tang(a2, p)), math.pi - tang(arc2, p).getAngle(tang(a2, p)))
ang2 = min(tang(arc2, q).getAngle(tang(b2, q)), math.pi - tang(arc2, q).getAngle(tang(b2, q)))
ok("곡선 코너도 양 끝 접함(< 0.5°)", math.degrees(max(ang1, ang2)) < 0.5, f"{math.degrees(ang1):.3f}° {math.degrees(ang2):.3f}°")
try:
    P6.corner3d(l1, l2, 100); ok("너무 큰 반지름 거절", False)
except RuntimeError:
    ok("너무 큰 반지름 거절", True)
# 3. 조립 피처: 두 판(위치가 다른 부품)을 같이 뚫기
plate = cq.Solid.makeBox(50, 50, 5)
placed = [(plate, cq.Location(V(0, 0, 0))), (plate, cq.Location(V(0, 0, 10))), (plate, cq.Location(V(200, 0, 0)))]
local, hit = P6.assembly_hole(placed, (25, 25, -5), (0, 0, 1), 8, 30)
hv = math.pi * 16 * 5
ok("닿은 두 판만 뚫림", hit == [0, 1], str(hit))
ok("판마다 구멍 부피", all(abs(plate.Volume() - local[i].Volume() - hv) < 1e-3 for i in hit))
ok("구멍은 자기 좌표에서 같은 자리", all(abs(local[i].Center().x - 25) < 1e-6 for i in hit) and local[2] is plate)
# 4. 용접 기호
e = P6.weld_symbol(100, 50, "fillet", "both", size="a5", length=50, count=3, pitch=100, all_around=True, field=True, tail="ISO 4063-111")
kinds = {x["type"] for x in e}
ok("필릿 양쪽: 선 · 원 · 글자", {"line", "circle", "text"} <= kinds)
texts = [x["text"] for x in e if x["type"] == "text"]
ok("글자 a5 · 3×50(100) · 꼬리", texts.count("a5") == 2 and "3×50(100)" in texts and "ISO 4063-111" in texts, str(texts))
for k in P6.WELD_TYPES:
    try:
        P6.weld_symbol(0, 0, k, "arrow")
    except Exception as ex:
        ok(f"종류 {k}", False, str(ex)); break
else:
    ok(f"종류 {len(P6.WELD_TYPES)}개 모두 그림", True)
try:
    import ezdxf
    path = os.path.join(tempfile.mkdtemp(), "weld.dxf"); P6.weld_dxf(e, path)
    d = ezdxf.readfile(path); n = len(list(d.modelspace()))
    ok("DXF 로 저장", n == len(e), f"{n}")
except ImportError:
    print("SKIP DXF(ezdxf 없음)")
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
