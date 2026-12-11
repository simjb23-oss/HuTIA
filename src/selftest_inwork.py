# 작업 개체 정의 · 순서 바꾸기 시험(주철민) — python selftest_inwork.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), r"C:\hutia_run\hu-cad\src", os.getcwd()]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand)
        break
import hutia_model as M  # noqa: E402
import hutia_inwork as IW  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, "" if c else m, flush=True)


def vol(p):
    s, e, _ = M.rebuild(p)
    return (s.val().Volume() if s is not None else 0.0), e


def part():
    p = M.new_part("판")
    M.new_feature(p, "pad", profile="rect", w=60.0, h=40.0, depth=10.0)      # f1
    M.new_feature(p, "hole", d=10.0, x=0.0, y=0.0)                            # f2
    M.new_feature(p, "fillet", r=1.0, sel="|Z")                               # f3
    return p


V0 = 60 * 40 * 10
p = part()
v_all, e = vol(p)
ok("처음: 세 작업 오류 0", not e, e)
ok("작업 개체 = 맨 끝(f3)", IW.in_work(p) == "f3")

# ① 작업 개체를 돌출(f1)로 → 구멍 · 필렛 건너뜀, 모양 = 판 그대로
IW.define_in_work(p, "f1")
v1, e = vol(p)
ok("작업 개체 f1: 부피 = 판(구멍 · 필렛 없음)", abs(v1 - V0) < 1e-6 and not e, (v1, e))
ok("뒤 작업 f2 · f3 은 건너뜀 표식", IW.skipped(p) == ["f2", "f3"], IW.skipped(p))

# ② 그 상태에서 새 작업 → f1 바로 뒤에 끼워지고 새 작업이 작업 개체
f = M.new_feature(p, "chamfer", d=1.0, sel=">Z")
ok("새 모따기가 f1 바로 뒤(2번째)", [g["id"] for g in p["features"]] == ["f1", f["id"], "f2", "f3"], [g["id"] for g in p["features"]])
ok("새 작업이 작업 개체", IW.in_work(p) == f["id"])
vc, e = vol(p)
ok("모따기까지만 만듦(판보다 조금 작음, 구멍 없음)", V0 - 200 < vc < V0 and not e, (vc, e))

# ③ 풀면 모두 다시 만듦
IW.define_in_work(p, None)
vz, e = vol(p)
ok("풀면 구멍 · 필렛 · 모따기 모두", vz < v_all and not e and not IW.skipped(p), (vz, v_all, e))
ok("맨 끝을 작업 개체로 정하면 정하지 않은 것과 같음", IW.define_in_work(p, p["features"][-1]["id"]).get("in_work") is None)

# ④ 순서 바꾸기: 필렛(f3)을 구멍(f2) 앞으로 — 결과 모양이 바뀜(구멍 모서리엔 필렛 없음은 같음, sel |Z 는 세로 모서리)
p = part()
IW.move_before(p, "f3", "f2")
ok("move_before: f1 f3 f2", [g["id"] for g in p["features"]] == ["f1", "f3", "f2"], [g["id"] for g in p["features"]])
v, e = vol(p)
ok("순서 바꾼 뒤 오류 0", not e, e)
IW.move_down(p, "f3")
ok("move_down: f1 f2 f3", [g["id"] for g in p["features"]] == ["f1", "f2", "f3"])
IW.move_up(p, "f3"); IW.move_after(p, "f3", "f2")
ok("move_up 뒤 move_after: f1 f2 f3", [g["id"] for g in p["features"]] == ["f1", "f2", "f3"])

# ⑤ 기대는 순서: 스케치 → 그 스케치를 쓰는 돌출. 돌출을 스케치 앞으로는 못 감
q = M.new_part("스케치 판")
sk = M.new_feature(q, "sketch", plane="XY")
from hutia_sketch import Sketch  # noqa: E402
s = Sketch()
a, b, c, d = s.point(0, 0), s.point(20, 0), s.point(20, 10), s.point(0, 10)
for u, w in ((a, b), (b, c), (c, d), (d, a)):
    s.line_pts(u, w)
sk["params"]["sk"] = s.to_dict()
pad = M.new_feature(q, "pad", sketch=sk["id"], depth=5.0)
ok("deps: 돌출이 스케치를 씀", IW.deps(q)[pad["id"]] == {sk["id"]} and IW.users(q, sk["id"]) == [pad["id"]])
try:
    IW.move(q, pad["id"], 0); moved = True; why = ""
except ValueError as ex:
    moved = False; why = str(ex)
ok("돌출을 스케치 앞으로 → 막힘(까닭 글)", not moved and "앞으로 갈 수 없습니다" in why, why)
ok("막혀도 순서 그대로", [g["id"] for g in q["features"]] == [sk["id"], pad["id"]])
vq, e = vol(q)
ok("스케치 돌출 20×10×5", abs(vq - 1000) < 1e-6 and not e, (vq, e))

# ⑥ 패턴 대상도 기댐: 원형 패턴은 대상 구멍 앞으로 못 감
r = part()
cp = M.new_feature(r, "cpattern", feature="f2", n=4.0, angle=360.0)
bad = None
try:
    IW.move_before(r, cp["id"], "f2")
except ValueError as ex:
    bad = str(ex)
ok("원형 패턴을 대상 구멍 앞으로 → 막힘", bad and "구멍" in bad, bad)

# ⑦ try_move: 순서는 맞아도 다시 만들어 오류가 늘면 되돌림 — 구멍을 돌출 앞(입체 없음)으로
t = part()
okm, msg = IW.try_move(t, "f2", 0)
ok("try_move: 구멍을 맨 앞으로 → 오류라 되돌림", not okm and [g["id"] for g in t["features"]] == ["f1", "f2", "f3"], (okm, msg))
okm, msg = IW.try_move(t, "f3", 1)
ok("try_move: 필렛을 구멍 앞으로 → 됨", okm and [g["id"] for g in t["features"]] == ["f1", "f3", "f2"], (okm, msg))

# ⑧ 작업 개체 + 순서 바꾸기: 작업 개체 뒤 작업을 앞으로 옮기면 만들어짐
u = part()
IW.define_in_work(u, "f1")
IW.move_after(u, "f1", "f2")   # f2 f1 f3 → 작업 개체 f1 뒤는 f3 만
ok("옮긴 뒤 건너뜀 표식은 작업 개체 뒤만", IW.skipped(u) == ["f3"], IW.skipped(u))

# ⑨ 저장 · 불러오기: 작업 개체 유지
w = part(); IW.define_in_work(w, "f2")
doc = M.new_doc(); doc["parts"] = [w]
fn = os.path.join(tempfile.gettempdir(), "inwork_test.hutia")
M.save(doc, fn); d2 = M.load(fn); os.remove(fn)
w2 = d2["parts"][0]
v2, e = vol(w2)
ok("불러온 뒤에도 작업 개체 f2 · 필렛 건너뜀", w2.get("in_work") == "f2" and IW.skipped(w2) == ["f3"]
   and abs(v2 - (V0 - 3.14159265 * 25 * 10)) < 0.5, (w2.get("in_work"), IW.skipped(w2), v2))

# ⑩ 문서 전체 다시 만들기도 작업 개체를 따름
built, env, pe, me = M.rebuild_doc(d2)
ok("rebuild_doc 도 작업 개체까지", abs(built[0][0].val().Volume() - v2) < 1e-6)

# ⑪ 캐시(hutia_rebuild_cache)를 끼워도 작업 개체를 바꾸면 모양이 바뀜
try:
    import hutia_rebuild_cache as RC
    RC.install()
    x = part(); va = M.rebuild(x)[0].val().Volume()
    IW.define_in_work(x, "f1"); vb = M.rebuild(x)[0].val().Volume()
    IW.define_in_work(x, None); vc2 = M.rebuild(x)[0].val().Volume()
    ok("캐시 켜도 작업 개체 바꾸면 다시 만듦", abs(vb - V0) < 1e-6 and abs(vc2 - va) < 1e-6, (va, vb, vc2))
except ImportError:
    print("  (hutia_rebuild_cache 없음 — 건너뜀)")

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
