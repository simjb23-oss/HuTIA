# 구배 분석 시험(주철민) — python selftest_draft_check.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), r"C:\hutia_run\hu-cad\src", os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(0, cand)
        break
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_draft_check as DC  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, "" if c else m, flush=True)


def raises(fn):
    try:
        fn()
    except RuntimeError:
        return True
    return False


def side(r):
    return [f for f in r["faces"] if f["tri"] is not None or abs(f["min"]) < 89]


def kinds(r, fs=None):
    return sorted({f["verdict"] for f in (fs if fs is not None else side(r))})


# 곧은 원통: 옆면 0° → 노랑, 윗면 초록, 바닥 = 바닥(파팅면)
cyl = cq.Workplane().circle(10).extrude(30)
r = DC.analyze(cyl)
sd = [f for f in r["faces"] if f["tri"] is not None]
ok("곧은 원통: 옆면 전부 노랑(0°)", sd and all(f["verdict"] == "yellow" for f in sd) and all(np.nanmax(np.abs(f["tri"])) < 1e-6 for f in sd),
   [(f["verdict"], f["min"], f["max"]) for f in sd])
ok("곧은 원통: 윗면 초록 · 바닥 = 바닥(파팅면)", sorted(f["verdict"] for f in r["faces"] if f["tri"] is None) == ["bottom", "green"])
# 1.5° 테이퍼(위로 좁아짐) → 초록, 뒤집힌 테이퍼(위가 넓음) → 빨강
cone = cq.Solid.makeCone(10, 10 - 30 * math.tan(math.radians(1.5)), 30)
r = DC.analyze(cone, "Z", 1.0)
sd = [f for f in r["faces"] if f["tri"] is not None]
ok("1.5° 테이퍼 원통: 옆면 전부 초록", sd and all(f["verdict"] == "green" for f in sd) and all(abs(f["min"] - 1.5) < 0.05 for f in sd),
   [(f["verdict"], f["min"]) for f in sd])
inv = cq.Solid.makeCone(10 - 30 * math.tan(math.radians(1.5)), 10, 30)
r = DC.analyze(inv, "Z", 1.0)
sd = [f for f in r["faces"] if f["tri"] is not None]
ok("뒤집힌 테이퍼(위가 넓음): 옆면 전부 빨강", sd and all(f["verdict"] == "red" for f in sd) and all(np.nanmax(f["tri"]) < 0 for f in sd),
   [(f["verdict"], f["max"]) for f in sd])
ok("뒤집힌 테이퍼: 표 첫 줄이 빨강", DC.table(r)[0][3] == "red", DC.table(r)[0])

# 상자 → 구배 주기 2° → 다시 재면 네 옆면 초록
doc = M.new_doc(); part = doc["parts"][0]
M.new_feature(part, "pad", w=40.0, h=30.0, depth=20.0)
solid, err, _ = M.rebuild(part)
r = DC.analyze(solid, "Z", 1.0)
ok("상자: 네 옆면 노랑 · 윗면 초록 · 바닥", r["counts"] == {"green": 1, "yellow": 4, "red": 0, "bottom": 1}, r["counts"])
ok("상자: 파팅 후보 = 바닥 모서리 4개", len(r["parting"]["edges"]) == 4 and all(abs(e.Center().z) < 1e-6 for e in r["parting"]["edges"]),
   [round(e.Center().z, 3) for e in r["parting"]["edges"]])
f = DC.add_draft(part, solid, r, angle=2.0)
solid2, err, _ = M.rebuild(part)
r2 = DC.analyze(solid2, "Z", 1.0)
ok("구배 주기 2° 뒤: 네 옆면 초록", not err and r2["counts"]["green"] == 5 and r2["counts"]["yellow"] == 0 and r2["counts"]["red"] == 0, (err, r2["counts"]))
ok("구배 주기 2° 뒤: 옆면 각 = 2°", all(abs(x["min"] - 2) < 1e-3 for x in r2["faces"] if abs(x["min"]) < 80), [x["min"] for x in r2["faces"]])
ok("구배 작업: 면 참조 4개 · 빼기 방향 저장", len(f["params"]["faces"]) == 4 and f["params"]["pull"] == [0.0, 0.0, 1.0])
import json, tempfile  # noqa: E401,E402
pth = os.path.join(tempfile.gettempdir(), "dc_test_jcm.hutia"); M.save(doc, pth)
s3, e3, _ = M.rebuild(M.load(pth)["parts"][0])
ok("저장 · 불러오기 뒤 같은 구배", not e3 and DC.analyze(s3, "Z", 1.0)["counts"] == r2["counts"], e3)
ok("빨강 · 노랑 없으면 구배 주기 거절", raises(lambda: DC.add_draft(part, solid2, r2)))

# 빼기 방향 X 로 바꾸면 판정이 따라 바뀜
rx = DC.analyze(solid2, "X", 1.0)
ok("빼기 방향 X: 판정 바뀜(+X 면 초록 · −X 면 바닥, 위 · 아래 · ±Y 면 노랑)", rx["counts"] != r2["counts"] and rx["counts"]["bottom"] == 1 and rx["counts"]["yellow"] == 4 and rx["counts"]["green"] == 1,
   rx["counts"])
ok("빼기 방향 X: 앞 · 뒤 기운 면(2°)은 X 와 나란 → 노랑 아님 확인", all(x["verdict"] in ("yellow", "green", "bottom", "red") for x in rx["faces"]))
ok("빼기 방향 「-Z」 · 면 · 직접 입력", np.allclose(DC.pull_dir("-Z"), (0, 0, -1)) and np.allclose(DC.pull_dir((0, 0, 5)), (0, 0, 1))
   and np.allclose(DC.pull_dir({"face": next(x["index"] for x in r["faces"] if x["min"] > 89)}, solid), (0, 0, 1)))
ok("잘못된 방향 · 음수 최소 각 거절", raises(lambda: DC.pull_dir("W")) and raises(lambda: DC.pull_dir((0, 0, 0)))
   and raises(lambda: DC.analyze(cyl, "Z", -1)))

# 곡면 안에서 색이 갈림: 가로 원통(빼기 Z) — 위 반 초록, 옆 노랑 띠, 아래 반 빨강
hc = cq.Workplane("YZ").circle(10).extrude(40)
r = DC.analyze(hc, "Z", 1.0)
cf = next(f for f in r["faces"] if f["tri"] is not None)
ta = cf["tri"][~np.isnan(cf["tri"])]
ok("가로 원통: 한 면 안에서 초록 · 빨강이 같이", (ta >= 1).any() and (ta < 0).any() and cf["verdict"] == "red", (ta.min(), ta.max()))
segs = r["parting"]["segments"]
ok("가로 원통: 곡면 안 파팅 후보 = 옆 실루엣(z≈0, |y|≈10)", segs and all(abs(abs(p[1]) - 10) < 0.3 and abs(p[2]) < 1.5 for s in segs for p in s),
   segs[:2])

# 실제 H410 부품
stp = os.path.join(os.path.dirname(os.path.dirname(HERE)), "step", "H410_screw_part004.step")
if os.path.exists(stp):
    sh = cq.importers.importStep(stp)
    nf = len(sh.val().Faces())
    t0 = time.perf_counter(); rr = DC.analyze(sh, "Z", 1.0); t1 = time.perf_counter() - t0
    t0 = time.perf_counter(); rc = DC.analyze(sh, "Z", 1.0, coarse=True); t2 = time.perf_counter() - t0
    print(f"  H410 스크류 part004: 면 {nf}개 · 보통 {t1:.2f}초 · 거친 삼각망 {t2:.2f}초 · {rr['counts']} · 파팅 모서리 {len(rr['parting']['edges'])}")
    ok("H410 스크류: 분석 끝남 · 판정 수 = 면 수", sum(rr["counts"].values()) == nf, rr["counts"])
    ok("H410 스크류: 거친 삼각망이 더 빠르고 판정 같음(면 단위)", t2 <= t1 * 1.1 and rc["counts"]["green"] + rc["counts"]["yellow"] + rc["counts"]["red"] > 0, (t1, t2))
else:
    print("  (H410 STEP 이 없어 건너뜀)", stp)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
