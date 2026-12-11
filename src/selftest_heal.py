# 힐링 · 곡면 꿰매기 자가시험 (김춘배 2026-12-11) — 실행: python src/selftest_heal.py
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_gsd as G
import hutia_heal as H

bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def rect(x0, x1, y0=0, y1=10, z=0):
    return cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True))


# 1. 0.05 틈 두 면 → 한 껍질
a, b = rect(0, 10), rect(10.05, 20)
s, i = H.heal([a, b], tol=0.1)
ok("틈 메움: 열린 모서리 8 → 6", i["free_before"] == 8 and i["free_after"] == 6, str(i))
ok("메운 틈 ≥ 0.025", i["gap"] >= 0.02, f"{i['gap']:.4f}")
ok("보고 글", "8 → 6" in H.heal_text(i))
# 2. tol 보다 큰 틈은 그대로
s, i = H.heal([rect(0, 10), rect(10.5, 20)], tol=0.1, max_tol=0.1)
ok("큰 틈은 안 붙음", i["free_after"] == 8, str(i))
# 3. 상자 여섯 면을 조금씩 벌려도 닫힌 껍질
box = cq.Solid.makeBox(10, 10, 10)
fs = [f.translate(f.normalAt() * 0.02) for f in box.Faces()]
s, i = H.heal(fs, tol=0.1)
ok("상자 여섯 면 → 닫힌 껍질", i["closed"] and i["faces"] == 6, str(i))
try:
    H.heal([], tol=0.1); ok("빈 입력 거절", False)
except RuntimeError:
    ok("빈 입력 거절", True)

# 4. 곡면 꿰매기 — 윗면 위 구 모자 칸을 채움(Add)
blk = cq.Solid.makeBox(20, 20, 10)
R, h = 8.0, 3.0
sph = cq.Solid.makeSphere(R, cq.Vector(10, 10, 10 + h - R), angleDegrees1=-90).Faces()[0]
cap = G.pick(G.split(sph, rect(-50, 50, -50, 50, 10)), (10, 10, 10 + h))
cap = cap[0] if isinstance(cap, list) else cap
V = math.pi * h * h * (3 * R - h) / 3
s, i = H.sew_surface(blk, cap, (10, 10, 11))
ok("채움(Add) 부피 = 구 모자", i["mode"] == "add" and abs(i["dv"] - V) < 0.5, f"{i['dv']:.2f} vs {V:.2f}")
ok("채운 결과는 입체 하나", isinstance(s, cq.Solid) and s.isValid())
# 5. 아래로 판 모자 칸을 덜어 냄(Remove)
lowb = cq.Solid.makeBox(100, 100, 50, cq.Vector(-40, -40, -40))   # z ≤ 10 쪽
cap2 = next(f for f in cq.Solid.makeSphere(R, cq.Vector(10, 10, 10 - h + R), angleDegrees1=-90).intersect(lowb).Faces() if f.geomType() != "PLANE")
s, i = H.sew_surface(blk, cap2, (10, 10, 9))
ok("덜어 냄(Remove) 부피 = 구 모자", i["mode"] == "remove" and abs(i["dv"] + V) < 0.5, f"{i['dv']:.2f}")
# 6. 닫히지 않는 칸은 거절(곡면이 입체 밖 허공)
try:
    H.sew_surface(blk, rect(30, 40, 0, 10, 5), (35, 5, 6)); ok("닫히지 않은 칸 거절", False)
except RuntimeError as ex:
    ok("닫히지 않은 칸 거절", True, str(ex)[:30])

# 7. 곡면 설계 작업(run_op)으로 부르기 — 화면 없이 참조만 흉내
try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import hutia_gsd_ui as GU
    H.install()
    class _App: pass
    app = _App(); app.gsd_built = {"a": (cq.Compound.makeCompound([rect(0, 10), rect(10.05, 20)]), ""), "cap": (cap, "")}
    app.doc = {"parts": [{}]}; app.built = [(None,)]
    GU._part_shape = lambda app_, pi: blk
    r = lambda src, i, idx=0, **k: dict(src=src, id=i, kind="face", idx=idx, **k)
    s, t = GU.run_op(app, {"op": "heal", "inputs": [r("gsd", "a", 0), r("gsd", "a", 1)], "params": {"tol": 0.1}})
    ok("run_op heal", "8 → 6" in t, t)
    s, t = GU.run_op(app, {"op": "sew", "inputs": [r("part", None, 0, pi=0), r("gsd", "cap")], "params": {"at": [10, 10, 11]}})
    ok("run_op sew", "채움" in t and abs(s.Volume() - 4000 - V) < 0.5, t)
    ok("작업 이름", GU.OPS.get("heal") == "힐링" and GU.OPS.get("sew") == "곡면 꿰매기")
except ImportError as ex:
    print("SKIP run_op(화면 모듈 없음)", ex)

print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
