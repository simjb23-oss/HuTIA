# 파트 디자인 보강 2(hutia_pd_more) 자체 시험 — 곽두팔 2026-12-11
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_partdesign  # noqa: F401  (철민 작업 종류 · cpattern skip 등 먼저)
import hutia_pd_more  # noqa: F401

ok = fail = 0


def chk(name, cond, info=""):
    global ok, fail
    ok += bool(cond); fail += not cond
    print("PASS" if cond else "FAIL", name, "" if cond else info)


def part_with(*feats):
    d = M.new_doc(); p = d["parts"][0]
    M.new_feature(p, "pad", w=40.0, h=20.0, depth=10.0)
    out = [M.new_feature(p, t, **kw) for t, kw in feats]
    return d, p, out


def build(d):
    built, env, perr, _ = M.rebuild_doc(d)
    return built[0]


def bb(s):
    return s.val().BoundingBox()


# 분할
d, p, _ = part_with(("split", {"plane": "YZ", "offset": 5.0, "keep": "+"}))
s, err, _ = build(d)
chk("분할 YZ x>5 남김", not err and abs(bb(s).xmin - 5) < 1e-6 and abs(bb(s).xmax - 20) < 1e-6, (err, bb(s).xmin if s else None))
chk("분할 부피 15×20×10", abs(s.val().Volume() - 15 * 20 * 10) < 1e-3, s.val().Volume())
d, p, _ = part_with(("split", {"plane": "XY", "offset": 4.0, "keep": "-"}))
s, err, _ = build(d)
chk("분할 XY 아래쪽", not err and abs(bb(s).zmax - 4) < 1e-6 and abs(bb(s).zmin) < 1e-6, err)
d, p, _ = part_with(("datum", {"base": "XY", "offset": 6.0}), ("split", {"plane": "f2", "offset": 0.0, "keep": "+"}))
s, err, _ = build(d)
chk("분할 기준면으로", not err and abs(bb(s).zmin - 6) < 1e-6, err)
d, p, _ = part_with(("split", {"plane": "=1", "offset": 0.0}))
s, err, _ = build(d)
chk("분할 없는 평면은 그 작업만 빨강", "f2" in err and s is not None, err)

# 사용자 패턴
d, p, (h, u) = part_with(("hole", {"d": 3.0, "x": -15.0, "y": 0.0}), ("upattern", {"feature": "f2", "pts": [[10, 0, 0], [20, 5, 0], [30, -5, 0]]}))
s, err, _ = build(d)
v_hole = math.pi * 1.5 ** 2 * 10
chk("사용자 패턴 구멍 4개", not err and abs(s.val().Volume() - (8000 - 4 * v_hole)) < 0.5, (err, s.val().Volume() if s else None))
d, p, _ = part_with(("upattern", {"feature": "f1", "pts": [[0, 0, 15]]}))
s, err, _ = build(d)
chk("사용자 패턴 돌출 복사(위로 쌓기)", not err and abs(bb(s).zmax - 25) < 1e-6, err)
d, p, _ = part_with(("hole", {"d": 3.0}), ("upattern", {"feature": "f2", "pts": []}))
chk("사용자 패턴 점 없음은 오류", "f3" in build(d)[1])

# 바디 옮기기 · 돌리기 · 크기
d, p, _ = part_with(("move_body", {"dx": 100.0, "dy": -5.0, "dz": 2.0}))
s, err, _ = build(d)
chk("옮기기", abs(bb(s).xmin - 80) < 1e-6 and abs(bb(s).ymin + 15) < 1e-6 and abs(bb(s).zmin - 2) < 1e-6)
d, p, _ = part_with(("move_body", {"angle": 90.0, "axis": "Z"}))
s, err, _ = build(d)
chk("Z 90° 돌리기 → 20×40", abs(bb(s).xlen - 20) < 1e-6 and abs(bb(s).ylen - 40) < 1e-6)
d, p, _ = part_with(("move_body", {"scale": 2.0}))
s, err, _ = build(d)
chk("크기 2배 → 부피 8배", abs(s.val().Volume() - 8000 * 8) < 1e-3, s.val().Volume())
d, p, _ = part_with(("move_body", {"scale": 0.0}))
chk("크기 0 은 오류", "f2" in build(d)[1])

# 덩어리 지우기
d, p, _ = part_with(("pad", {"w": 4.0, "h": 4.0, "depth": 4.0, "x": 60.0}), ("remove_lump", {"keep": 1.0}))
s, err, _ = build(d)
chk("떨어진 작은 덩어리 지움", not err and len(s.val().Solids()) == 1 and abs(s.val().Volume() - 8000) < 1e-3, (err, s.val().Volume()))
d, p, _ = part_with(("pad", {"w": 4.0, "h": 4.0, "depth": 4.0, "x": 60.0}), ("remove_lump", {"keep": 2.0}))
s, err, _ = build(d)
chk("2개 남김", len(s.val().Solids()) == 2)

# 기준점 · 기준 축 + 원형 패턴 축
d, p, _ = part_with(("hole", {"d": 2.0, "x": 15.0, "y": 0.0}),  # 축 x=8 둘레 반지름 7 → 4개 모두 몸 안
                    ("datum_axis", {"x": 8.0, "y": 0.0, "z": 0.0, "dx": 0, "dy": 0, "dz": 1}),
                    ("cpattern", {"feature": "f2", "n": 4.0, "angle": 360.0, "axis": "f3"}))
s, err, ctx_tools = build(d)
chk("기준 축으로 원형 패턴(구멍 4개)", not err and abs(s.val().Volume() - (8000 - 4 * math.pi * 10)) < 0.5, (err, s.val().Volume() if s else None))
chk("기준 축이 ctx 에", "f3" in p["_ctx"].get("axes", {}))
d, p, _ = part_with(("datum_point", {"x": 1.0, "y": 2.0, "z": 3.0}))
s, err, _ = build(d)
chk("기준점 저장 · 모양 그대로", not err and tuple(p["_ctx"]["points"]["f2"].toTuple()) == (1.0, 2.0, 3.0) and abs(s.val().Volume() - 8000) < 1e-6)
d, p, _ = part_with(("datum_axis", {"dx": 0.0, "dy": 0.0, "dz": 0.0}))
chk("방향 0 축은 오류", "f2" in build(d)[1])
d, p, _ = part_with(("move_body", {"angle": 180.0, "axis": "f3"}), ("datum_axis", {}))
chk("없는(뒤에 있는) 축은 오류", "f2" in build(d)[1])

# 파라미터 식
d, p, _ = part_with(("move_body", {"dx": "=L*2"}))
d["params"] = [{"name": "L", "expr": "7"}]
s, err, _ = build(d)
chk("식 값(=L*2)", abs(bb(s).xmin - (-20 + 14)) < 1e-6, err)

print(f"\n{ok}/{ok + fail} {'ALL PASS' if not fail else 'FAIL'}")
sys.exit(1 if fail else 0)
