# 회전체(나선 날) 자가시험 — 주철민
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_rotary.py [그림 폴더]
import sys, os, math
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_rotary as R
import cadquery as cq

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "rotary")
os.makedirs(out, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


# 1. 바퀴 수 · 각도 공식
ok("같은 피치 바퀴 수", abs(R.turns(70, 14, 14) - 5) < 1e-9)
t = R.turns(70, 14, 28)
ok("피치 바뀜 바퀴 수 = h/(p1-p0)·ln(p1/p0)", abs(t - 70 / 14 * math.log(2)) < 1e-9, f"{t:.3f}")
ok("끝 각도 = 바퀴×2π", abs(R.theta(70, 70, 14, 28) - 2 * math.pi * t) < 1e-9)
ok("시작 각도 0", R.theta(0, 70, 14, 28) == 0)

# 2. 피처 트리 — 파라미터 식 · 두 줄 날 · 원뿔 심
doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "스크류"
doc["params"] = [{"name": "pitch", "expr": "14"}, {"name": "blade_r", "expr": "24"}]
M.new_feature(part, "revolve", pts=[[0, 0], [14, 0], [11, 80], [0, 80]], angle=360.0)
f = M.new_feature(part, "helix_blade", z=5.0, height=70.0, core_r0=13.6, core_r1=11.2, outer_r0="=blade_r", outer_r1=18,
                  pitch0="=pitch", pitch1="=pitch*2", starts=2, t_root=4, t_tip=2)
ok("작업 종류 등록", "helix_blade" in M.FEATURES and f["name"].startswith("나선 날"))
env = M.eval_params(doc)[0]
s, err, tools = M.rebuild(part, env=env)
ok("오류 없음", not err, str(err))
v1 = s.val().Volume()
bb = s.val().BoundingBox()
ok("올바른 입체", s.val().isValid())
ok("날 바깥 지름 ≤ 2×blade_r", 46 < max(bb.xlen, bb.ylen) < 48.05, f"{bb.xlen:.2f}×{bb.ylen:.2f}")
ok("높이 80", abs(bb.zlen - 80) < 0.01)

# 3. 치수를 고치면 다시 만들어진다
doc["params"][1]["expr"] = "26"
s2, err2, _ = M.rebuild(part, env=M.eval_params(doc)[0])
ok("파라미터 바꾸면 다시 만듦", not err2 and abs(s2.val().BoundingBox().xlen - 52) < 0.6 and s2.val().Volume() > v1)
f["params"]["starts"] = 1
s3, _, _ = M.rebuild(part, env=M.eval_params(doc)[0])
ok("날 수 2→1 이면 부피 줄어듦", s3.val().Volume() < s2.val().Volume())
f["params"]["hand"] = -1
s4, _, _ = M.rebuild(part, env=M.eval_params(doc)[0])
ok("왼나사도 같은 부피", abs(s4.val().Volume() - s3.val().Volume()) / s3.val().Volume() < 0.002)
f["params"].update(starts=2, hand=1)

# 4. 말이 안 되는 값은 그 작업만 빨갛게(사람 말 오류)
f["params"]["t_root"] = 9
_, e5, _ = M.rebuild(part, env=M.eval_params(doc)[0])
ok("날 겹침 거름", f["id"] in e5 and "겹칩니다" in e5[f["id"]], e5.get(f["id"], ""))
f["params"]["t_root"] = 4; f["params"]["outer_r1"] = 5
_, e6, _ = M.rebuild(part, env=M.eval_params(doc)[0])
ok("바깥<심 거름", f["id"] in e6 and "심 반지름" in e6[f["id"]])
f["params"]["outer_r1"] = 18

# 5. 저장 · 다시 열기(JSON) 후에도 같은 모양
fn = os.path.join(out, "screw.hutia"); M.save(doc, fn)
d2 = M.load(fn)
s7, e7, _ = M.rebuild(d2["parts"][0], env=M.eval_params(d2)[0])
ok("저장 · 열기 뒤 같은 부피", not e7 and abs(s7.val().Volume() - s2.val().Volume()) < 1e-3 * s2.val().Volume())

# 6. 태그(말로 고치기)
import hutia_tags as T
ok("태그 이름 있음", "helix_blade" in T.DEFAULT and T.DEFAULT["helix_blade"][2]["pitch0"] == "아래 피치")

# 7. 견주기 — 자기 자신과는 0
c = R.compare(s2.val(), s2.val())
ok("자기 자신 견주기 0", abs(c["vol_diff_pct"]) < 1e-9 and c["max_dev"] < 1e-6)

# 8. 자동 도면이 깨지지 않는지
try:
    import hutia_drawing_auto as DA
    sh = DA.export_auto(doc, "스크류", os.path.join(out, "screw_sheet.png"))
    ok("자동 도면", os.path.getsize(os.path.join(out, "screw_sheet.png")) > 20000)
except Exception as e:
    ok("자동 도면", False, repr(e))

# 9. 스플라인(잔 이 · 홈) — 축 바깥 홈 24개를 빼면 부피가 정확히 홈 부피만큼 준다
d3 = M.new_doc(); p3 = d3["parts"][0]
d3["params"] = [{"name": "n", "expr": "24"}]
M.new_feature(p3, "pad", profile="circle", d=20.0, depth=30.0)
sp = M.new_feature(p3, "spline", n="=n", r_in=9.5, r_out=11, w_in=4, w_out=4, z=5, h=20); sp["op"] = "cut"
ok("스플라인 등록", "spline" in M.FEATURES and sp["name"].startswith("스플라인"))
s9, e9, _ = M.rebuild(p3, env=M.eval_params(d3)[0])
v9 = s9.val().Volume(); full = math.pi * 100 * 30
one = R.spline_tool({"n": 1, "r_in": 9.5, "r_out": 11, "w_in": 4, "w_out": 4, "z": 5, "h": 20}).val()
cut1 = one.intersect(cq.Solid.makeCylinder(10, 30)).Volume()
ok("홈 24개 부피", not e9 and abs((full - v9) - 24 * cut1) < 0.01 * 24 * cut1, f"{full - v9:.1f} vs {24 * cut1:.1f}")
d3["params"][0]["expr"] = "12"
s10, _, _ = M.rebuild(p3, env=M.eval_params(d3)[0])
ok("이 수 파라미터 24→12", abs((full - s10.val().Volume()) - 12 * cut1) < 0.01 * 12 * cut1)
sp["params"]["w_in"] = 40
_, e11, _ = M.rebuild(p3, env=M.eval_params(d3)[0])
ok("이 겹침 거름", sp["id"] in e11 and "겹칩니다" in e11[sp["id"]], e11.get(sp["id"], ""))
ok("스플라인 태그", T.DEFAULT["spline"][2]["n"] == "이 수")

# 9. 스플라인(잔 이) — 축 바깥 홈 24개를 빼기로, 이 수를 바꾸면 다시 만듦
d3 = M.new_doc(); p3 = d3["parts"][0]
M.new_feature(p3, "revolve", pts=[[0, 0], [8.45, 0], [8.45, 30], [0, 30]], angle=360.0)
sp = M.new_feature(p3, "spline", n=24, r_in=8.25, r_out=8.8, w_in=4, w_out=4, z=5, h=20); sp["op"] = "cut"
ok("스플라인 작업 등록", "spline" in M.FEATURES and sp["name"].startswith("스플라인"))
a3, e3, _ = M.rebuild(p3, env={})
v0 = math.pi * 8.45 ** 2 * 30
ok("스플라인 홈 빼짐", not e3 and a3.val().isValid() and a3.val().Volume() < v0 - 1, f"{v0 - a3.val().Volume():.1f} mm³")
sp["params"]["n"] = 12
b3, _, _ = M.rebuild(p3, env={})
ok("이 수 24→12 다시 만듦(덜 빠짐)", b3.val().Volume() > a3.val().Volume())
sp["params"]["n"] = 200
_, e4, _ = M.rebuild(p3, env={})
ok("이끼리 겹침 거름", sp["id"] in e4 and "겹칩니다" in e4[sp["id"]], e4.get(sp["id"], ""))
ok("스플라인 태그", T.DEFAULT.get("spline", ("",))[0] == "스플라인")

# 10. 회전체 도면: 단 지름 · 단 높이 치수(안쪽 모따기 원뿔은 빼고)
try:
    d4 = M.new_doc(); p4 = d4["parts"][0]; p4["name"] = "단 축"
    M.new_feature(p4, "revolve", pts=[[0, 0], [10, 0], [10, 20], [7, 20], [7, 45], [5, 45], [5, 60], [0, 60]], angle=360.0)
    sh4 = DA.auto_part_sheet(d4, 0)
    ds = sh4.meta["dims"]
    ok("단 지름 Ø14 · Ø10", any("단 Ø14" in x for x in ds) and any("단 Ø10" in x for x in ds), str(ds))
    ok("단 높이 20 · 45", any(x.startswith("단 높이 20") for x in ds) and any(x.startswith("단 높이 45") for x in ds))
except Exception as e:
    ok("회전체 도면 단 치수", False, repr(e))

print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
