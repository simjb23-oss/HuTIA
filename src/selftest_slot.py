# 슬롯(길 따라 홈) 자체 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_model 을 찾는다
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand); break
import hutia_model as M  # noqa: E402
from hutia_sketch import Sketch  # noqa: E402
import hutia_slot as SL  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


def block(p, w=100.0, h=60.0, d=20.0):
    """원점 가운데 w×h, 높이 0~d 상자."""
    return M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d, z=0.0)


def build(doc):
    b = M.rebuild_doc(doc)[0][0]
    return b[0], " / ".join(str(v) for v in b[1].values()), b


def new():
    doc = M.new_doc(); doc["parts"] = []
    p = M.new_part("시험"); doc["parts"].append(p)
    return doc, p


def sketch(p, sk, plane):
    return M.new_feature(p, "sketch", plane=plane, sk=sk.to_dict())


# 1) 곧은 각진 홈: 윗면(z=20) 길 60mm, 폭 6, 깊이 3 → 빠진 부피 60·6·3 = 1080
doc, p = new(); block(p)
sk = Sketch(); sk.line(-30, 0, 30, 0)   # XY 평면은 z=0 → 윗면에 그리려면 기준면을 쓴다
dt = M.new_feature(p, "datum", base="XY", offset=20.0)
s = sketch(p, sk, dt["id"])
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
f = SL.add_slot(p, s["id"], w=6.0, depth=3.0)
sol, err, b = build(doc)
dv = sol0 - sol.val().Volume()
ok("곧은 각진 홈 60×6×3 → 1080 mm³ 빠짐", not err and abs(dv - 1080) < 0.5, (round(dv, 3), err))
bb = sol.val().BoundingBox()
ok("위 여유(above)는 입체 밖 — 상자 높이 20 그대로", abs(bb.zmax - 20) < 1e-6, bb.zmax)
ok("작업 이름 「슬롯.1」 · 파냄(cut)", f["name"] == "슬롯.1" and f["op"] == "cut", (f["name"], f["op"]))

# 2) 둥근 바닥 홈: 폭 6, 깊이 3 → 반원 단면 넓이 π·9/2, 길 60 → 848.23
f["params"].update(shape="round")
sol, err, _ = build(doc); dv = sol0 - sol.val().Volume()
ok("둥근 바닥 홈(폭 6 · 깊이 3 = 반원) → 848.23", not err and abs(dv - 60 * math.pi * 9 / 2) < 0.5, (round(dv, 3), err))
f["params"].update(shape="round", depth=5.0)
sol, err, _ = build(doc); dv = sol0 - sol.val().Volume()
ok("둥근 바닥 홈 깊이 5 → 60·(6·2 + 반원) = 1568.23", not err and abs(dv - 60 * (12 + math.pi * 9 / 2)) < 0.5, round(dv, 3))
f["params"].update(shape="round", depth=2.0)
sol, err, _ = build(doc)
ok("둥근 바닥 홈인데 깊이 < 폭/2 → 알기 쉬운 오류", err and "폭의 반" in err, err)

# 3) 원 단면(관로) 지름 6 → 반만 묻힘(길이 윗면 위) → 60·π·9/2
f["params"].update(shape="circle", depth=3.0)
sol, err, _ = build(doc); dv = sol0 - sol.val().Volume()
ok("원 단면 지름 6, 길이 윗면 → 반원만 파임 848.23", not err and abs(dv - 60 * math.pi * 9 / 2) < 0.5, round(dv, 3))

# 4) 굽은 길(호 포함) — 기울지 않고 깊이가 일정: 바닥 z = 17
doc, p = new(); block(p)
dt = M.new_feature(p, "datum", base="XY", offset=20.0)
sk = Sketch()
a, b_, c = sk.point(-40, -10), sk.point(0, -10), sk.point(20, 10)
sk.line_pts(a, b_); sk.arc(0, 10, 0, -10, 20, 10)
s = sketch(p, sk, dt["id"])
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
f = SL.add_slot(p, s["id"], w=4.0, depth=3.0)
sol, err, _ = build(doc)
L = 40 + math.pi * 20 / 2
dv = sol0 - sol.val().Volume()
ok("곧은 40 + 호 R20 90° 길, 폭 4 · 깊이 3 → 길이 × 12", not err and abs(dv - L * 12) < 1.0, (round(dv, 2), round(L * 12, 2), err))
zs = sorted({round(v.Z, 3) for v in sol.val().Vertices()})
ok("홈 바닥 높이가 한 가지(17) — 굽은 곳에서 기울지 않음", 17.0 in zs and all(z in (0.0, 17.0, 20.0) for z in zs), zs)

# 5) 닫힌 고리 길: 원 R20 둘레 오링 홈 폭 3 · 깊이 2 → 2π·20·6 = 753.98
doc, p = new(); block(p)
dt = M.new_feature(p, "datum", base="XY", offset=20.0)
sk = Sketch(); sk.circle(0, 0, 20)
s = sketch(p, sk, dt["id"])
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
SL.add_slot(p, s["id"], w=3.0, depth=2.0)
sol, err, _ = build(doc); dv = sol0 - sol.val().Volume()
ok("닫힌 원 길(오링 홈) R20 폭 3 · 깊이 2 → 753.98", not err and abs(dv - 2 * math.pi * 20 * 6) < 0.5, (round(dv, 3), err))

# 6) 반대쪽(reverse) — 바닥 면(z=0) 길에서 위로 파기
doc, p = new(); block(p)
sk = Sketch(); sk.line(-30, 0, 30, 0)
s = sketch(p, sk, "XY")
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
f = SL.add_slot(p, s["id"], w=6.0, depth=3.0)
sol, err, _ = build(doc); dv0 = sol0 - sol.val().Volume()
f["params"]["reverse"] = 1.0
sol, err, _ = build(doc); dv1 = sol0 - sol.val().Volume()
ok("바닥면 길: 기본(법선 반대 = 아래로)은 위 여유 1mm 만 파임 360, 반대쪽은 1080", abs(dv0 - 360) < 0.5 and abs(dv1 - 1080) < 0.5, (round(dv0, 3), round(dv1, 3)))

# 7) 단면 스케치를 따로 주면 그대로 쓴다(카티아 방식) — XZ 평면의 2×2 사각, 길 Y 방향
doc, p = new(); block(p)
skp = Sketch(); skp.line(0, 0, 40, 0)   # XY 평면 위 X 방향 길(z=0), 원점에서 시작
s = sketch(p, skp, "XY")
skq = Sketch()
Q = [skq.point(-1, -1), skq.point(1, -1), skq.point(1, 1), skq.point(-1, 1)]   # YZ 평면(x=0) 2×2, 반은 입체 밖
for i in range(4):
    skq.line_pts(Q[i], Q[(i + 1) % 4])
q = sketch(p, skq, "YZ")
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
f = SL.add_slot(p, s["id"], q["id"])
sol, err, _ = build(doc); dv = sol0 - sol.val().Volume()
ok("단면 스케치 주면 그 단면 그대로(2×2 중 반 묻힘 × 40 = 80)", not err and abs(dv - 80) < 0.5, (round(dv, 3), err))

# 8) union(리브) 으로 바꾸면 덧붙임
doc, p = new(); block(p)
dt = M.new_feature(p, "datum", base="XY", offset=20.0)
sk = Sketch(); sk.line(-30, 0, 30, 0)
s = sketch(p, sk, dt["id"])
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
f = SL.add_slot(p, s["id"], w=4.0, depth=3.0, above=0.0, reverse=1.0); f["op"] = "union"
sol, err, _ = build(doc); dv = sol.val().Volume() - sol0
ok("덧붙이기(리브): 위로 60×4×3 = 720 더해짐", not err and abs(dv - 720) < 0.5, (round(dv, 3), err))

# 9) 식 · 오류 · 저장
doc, p = new(); block(p)
doc["params"] = [{"name": "gw", "expr": "5"}]
dt = M.new_feature(p, "datum", base="XY", offset=20.0)
sk = Sketch(); sk.line(-30, 0, 30, 0)
s = sketch(p, sk, dt["id"])
sol0 = M.rebuild_doc(doc)[0][0][0].val().Volume()
f = SL.add_slot(p, s["id"], w="=gw", depth=2.0)
sol, err, _ = build(doc); dv = sol0 - sol.val().Volume()
ok("폭에 식(=gw, 5) → 600", not err and abs(dv - 600) < 0.5, (round(dv, 3), err))
f["params"]["path"] = "없는것"
sol, err, _ = build(doc)
ok("없는 길 스케치 → 오류 글", bool(err), err)
f["params"].update(path=s["id"], shape="hex")
sol, err, _ = build(doc)
ok("모르는 단면 꼴 → 오류 글에 쓸 수 있는 꼴", err and "rect" in err, err)
import json
d2 = M.new_doc(); d2["params"] = doc["params"]; d2["parts"] = [json.loads(json.dumps({k: v for k, v in p.items() if not k.startswith("_")}, default=str))]
d2["parts"][0]["features"][-1]["params"]["shape"] = "rect"
b2 = M.rebuild_doc(d2)[0][0]
ok("저장(JSON) 뒤 다시 읽어 만들어짐", b2[0] is not None and not b2[1], b2[1])
ok("FEATURES 에 「슬롯」 · 기본값", M.FEATURES["slot"][0] == "슬롯" and M.FEATURES["slot"][1]["w"] == 6.0)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
