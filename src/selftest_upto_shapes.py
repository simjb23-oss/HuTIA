# 패드 · 포켓 「면까지」 + 스케치 슬롯 · 다각형 · 코너 · 모따기 자체 시험(주철민 2026-12-10)
import math
import cadquery as cq
import hutia_model as M, hutia_partdesign as P
from hutia_sketch import Sketch, rect_sketch
ok = 0; bad = []


def check(name, cond, info=""):
    global ok
    if cond:
        ok += 1; print("통과", name, info, flush=True)
    else:
        bad.append(name); print("실패", name, info, flush=True)


def vol(s):
    return s.val().Volume() if s is not None else 0.0


def block():
    d = M.new_doc(); pt = d["parts"][0]
    M.new_feature(pt, "pad", profile="rect", w=40.0, h=20.0, z=0.0, depth=10.0)
    return pt


B = 40 * 20 * 10; C25 = math.pi * 25
# ── 패드 면까지 ──
pt = block(); dt = M.new_feature(pt, "datum", base="XY", offset=30.0)
f = M.new_feature(pt, "pad", profile="circle", d=10.0, z=10.0, depth=5.0, until=dt["id"])
s, e, t = P.build(pt)
check("패드 평면까지(z30)", not e and abs(vol(s) - (B + C25 * 20)) < 0.5, f"{vol(s):.1f} {e}")
f["params"]["until_offset"] = -5.0
s, e, t = P.build(pt)
check("평면까지 − 5", not e and abs(vol(s) - (B + C25 * 15)) < 0.5, f"{vol(s):.1f}")
f["params"]["until_offset"] = 0.0; f["params"]["until"] = "XY"
s, e, t = P.build(pt)
check("반대쪽 평면은 오류", f["id"] in e and abs(vol(s) - B) < 0.5, e.get(f["id"], ""))
# 기운 평면: XY 를 x 축으로 20° 기울여 z 30 에
f["params"]["until"] = dt["id"]; dt["params"]["angle"] = 20.0
s, e, t = P.build(pt)
bb = t[f["id"]].val().BoundingBox()
check("기운 평면까지(윗면이 기움)", not e and bb.zmax - bb.zmin > 20 + 1 and abs(vol(s) - (B + C25 * 20)) < 1.0, f"{bb.zmin:.2f}~{bb.zmax:.2f} {vol(s):.1f}")

# 다음 · 마지막 면까지: 아래 상자(0~10) 위에 떠 있는 판(30~35)
def two():
    pt = block()
    M.new_feature(pt, "pad", profile="rect", w=40.0, h=20.0, z=30.0, depth=5.0)
    return pt


pt = two(); f = M.new_feature(pt, "pad", profile="circle", d=10.0, z=10.0, depth=5.0, until="next")
s, e, t = P.build(pt)
check("패드 다음 면까지(판 밑 30)", not e and abs(t[f["id"]].val().BoundingBox().zmax - 30) < 1e-6 and abs(vol(s) - (2 * B / 2 + B + C25 * 20 - B / 2 + 0)) < 1e9,
      f"{t[f['id']].val().BoundingBox().zmax if f['id'] in t else e}")
f["params"]["until"] = "last"
s, e, t = P.build(pt)
check("패드 마지막 면까지(판 위 35)", not e and abs(t[f["id"]].val().BoundingBox().zmax - 35) < 1e-6)
f["params"]["z"] = 35.0
f["params"]["until"] = "next"
s, e, t = P.build(pt)
check("뻗는 쪽에 아무것도 없으면 오류", f["id"] in e, e.get(f["id"], ""))
# 포켓: 판 위(35)에서 아래로
pt = two(); V2 = B + 40 * 20 * 5
f = P.insert_feature(pt, "pocket", profile="circle", d=10.0, z=35.0, depth=-1.0, until="next")
s, e, t = P.build(pt)
check("포켓 다음 면까지(판만 뚫림)", not e and abs(vol(s) - (V2 - C25 * 5)) < 0.5, f"{vol(s):.1f} {e}")
f["params"]["until"] = "last"
s, e, t = P.build(pt)
check("포켓 마지막 면까지(판 + 상자)", not e and abs(vol(s) - (V2 - C25 * 15)) < 0.5, f"{vol(s):.1f}")
# 포켓 평면까지(z 4) — 상자 윗면에서
pt = block(); dt = M.new_feature(pt, "datum", base="XY", offset=4.0)
f = P.insert_feature(pt, "pocket", profile="rect", w=10.0, h=6.0, z=10.0, depth=-1.0, until=dt["id"])
s, e, t = P.build(pt)
check("포켓 평면까지(깊이 6)", not e and abs(vol(s) - (B - 60 * 6)) < 1e-3, f"{vol(s):.1f}")
# 포켓 면까지(입체의 면 참조) — 먼저 상자 안에 계단(포켓 깊이 3)을 만들고 그 바닥까지
pt = block(); P.insert_feature(pt, "pocket", profile="rect", w=30.0, h=16.0, z=7.0, depth=3.0)
s, _, _ = P.build(pt)
fl = next(i for i, fc in enumerate(s.val().Faces()) if fc.geomType() == "PLANE" and abs(fc.Center().z - 7) < 1e-6)
f = P.insert_feature(pt, "pocket", profile="circle", d=4.0, x=17.0, z=10.0, depth=-1.0, until={"face": M.face_ref(s, fl)})
s, e, t = P.build(pt)
check("포켓 면까지(계단 바닥 z7, 바깥 테두리를)", not e and abs(vol(s) - (B - 30 * 16 * 3 - math.pi * 4 * 3)) < 0.5, f"{vol(s):.1f} {e}")
# 곡면까지: 링(안 반지름 30 · 바깥 40 · 높이 20)의 안쪽 원통면까지, YZ 평면 스케치에서 +X 로
d = M.new_doc(); pt = d["parts"][0]
M.new_feature(pt, "revolve", pts=[[30, 0], [40, 0], [40, 20], [30, 20]], angle=360.0)
s, _, _ = P.build(pt)
cy = next(i for i, fc in enumerate(s.val().Faces()) if fc.geomType() == "CYLINDER" and abs(fc.Center().x ** 2 + fc.Center().y ** 2) < 1 and
          fc.Area() < 2 * math.pi * 35 * 20)
sk = Sketch(); sk.circle(0, 10, 3)
skf = M.new_feature(pt, "sketch", plane="YZ", sk=sk.to_dict())
f = M.new_feature(pt, "pad", sketch=skf["id"], depth=5.0, until={"face": M.face_ref(s, cy)})
s, e, t = P.build(pt)
tb = t[f["id"]].val().BoundingBox() if f["id"] in t else None
check("패드 곡면까지(안 원통 r30)", not e and tb is not None and 29.8 < tb.xmax < 30.01, f"{tb.xmax if tb else e}")
# 저장 · 열기
import tempfile, os
fp = os.path.join(tempfile.gettempdir(), "upto.hutia"); M.save(d, fp); d2 = M.load(fp)
s2, e2, _ = P.build(d2["parts"][0])
check("저장 · 열기", not e2 and abs(vol(s2) - vol(s)) < 1e-6)

# ── 스케치 도형 ──
PL = cq.Plane((0, 0, 0), (1, 0, 0), (0, 0, 1))


def area(sk):
    good, err = sk.solve()
    cl, _ = M.sketch_wires(sk, PL)
    return good, sum(cq.Face.makeFromWires(w).Area() for w in cl), len(cl)


sk = Sketch(); r = sk.slot(0, 0, 30, 0, 5)
g, a, n = area(sk)
check("슬롯 30 · R5", g and n == 1 and abs(a - (300 + C25)) < 1e-3, f"{a:.3f}")
k = next(i for i, c in enumerate(sk.cons) if c[0] == "radius")
sk.cons[k] = ("radius", sk.cons[k][1], 6.0)
g, a, n = area(sk)
check("슬롯 반지름 6 으로 고침 → 따라옴", g and abs(a - (30 * 12 + math.pi * 36)) < 1e-3, f"{a:.3f}")
sk = Sketch(); sk.slot(0, 0, 20, 20, 4)
g, a, n = area(sk)
check("기운 슬롯", g and abs(a - (math.hypot(20, 20) * 8 + math.pi * 16)) < 1e-3, f"{a:.3f}")
sk = Sketch(); sk.polygon(5, 5, 10, 6)
g, a, n = area(sk)
check("육각형 R10", g and n == 1 and abs(a - 1.5 * math.sqrt(3) * 100) < 1e-3, f"{a:.3f}")
sk = Sketch(); sk.polygon(0, 0, 8, 5, angle=90)
g, a, n = area(sk)
check("오각형 R8", g and abs(a - 2.5 * 64 * math.sin(2 * math.pi / 5)) < 1e-3, f"{a:.3f}")
k = [i for i, c in enumerate(sk.cons) if c[0] == "distance"]
for i in k:
    sk.cons[i] = sk.cons[i][:3] + (10.0,)
g, a, n = area(sk)
check("오각형 R10 으로 고침", g and abs(a - 2.5 * 100 * math.sin(2 * math.pi / 5)) < 1e-3, f"{a:.3f}")
try:
    Sketch().polygon(0, 0, 5, 2); okp = False
except ValueError:
    okp = True
check("꼭짓점 2개는 거절", okp)
sk, L = rect_sketch(40, 20); sk.solve()
c = sk.corner(L[0], L[1], 3.0)
g, a, n = area(sk)
check("코너 R3", g and n == 1 and abs(a - (800 - 9 * (1 - math.pi / 4))) < 1e-3, f"{a:.3f}")
k = next(i for i, q in enumerate(sk.cons) if q[0] == "radius")
sk.cons[k] = ("radius", sk.cons[k][1], 5.0)
g, a, n = area(sk)
check("코너 R5 로 고침", g and abs(a - (800 - 25 * (1 - math.pi / 4))) < 1e-3, f"{a:.3f}")
k = next(i for i, q in enumerate(sk.cons) if q[0] == "distance" and q[3] == 40)   # 가로 치수는 꼭짓점 사이 거리로 남음
sk.cons[k] = sk.cons[k][:3] + (50.0,)
g, a, n = area(sk)
check("코너 뒤 가로 50 으로 → 원래 꼭짓점 치수 그대로", g and abs(a - (1000 - 25 * (1 - math.pi / 4))) < 1e-3, f"{a:.3f}")
c2 = sk.chamfer(L[2], L[3], 4.0)
g, a, n = area(sk)
check("모따기 4", g and n == 1 and abs(a - (1000 - 25 * (1 - math.pi / 4) - 8)) < 1e-3, f"{a:.3f}")
sk2, L2 = rect_sketch(40, 20); sk2.solve(); sk2.chamfer(L2[1], L2[2], 3.0, 6.0)
g, a, n = area(sk2)
check("모따기 3 × 6", g and abs(a - (800 - 9)) < 1e-3, f"{a:.3f}")
try:
    s3, L3 = rect_sketch(40, 20); s3.solve(); s3.corner(L3[0], L3[2], 2.0); okc = False
except ValueError:
    okc = True
check("맞닿지 않은 선은 거절", okc)
try:
    s3, L3 = rect_sketch(40, 20); s3.solve(); s3.chamfer(L3[0], L3[1], 30.0); okc = False
except ValueError:
    okc = True
check("선보다 긴 모따기는 거절", okc)
# 스케치로 돌출(저장한 dict 에서 다시 풀어도 같은 모양)
d = M.new_doc(); pt = d["parts"][0]
sk = Sketch(); sk.slot(-10, 0, 10, 0, 5)
skf = M.new_feature(pt, "sketch", plane="XY", sk=sk.to_dict())
M.new_feature(pt, "pad", sketch=skf["id"], depth=4.0)
s, e, _ = P.build(pt)
check("슬롯 스케치 돌출", not e and abs(vol(s) - (20 * 10 + C25) * 4) < 1e-2, f"{vol(s):.2f}")

print(f"\n{ok}/{ok + len(bad)} 통과" + (f" — 실패: {bad}" if bad else ""))
