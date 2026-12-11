# 구배 색 지도(hutia_draft_map) · 파워카피/UDF(hutia_powercopy) 시험(주철민 2026-12-11)
# 쓰기: python -X utf8 selftest_powercopy_draft.py [그림 폴더]
import sys, os, math, tempfile, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_model as M, hutia_partdesign as P
import hutia_powercopy as PC
import hutia_draft_map as D
from hutia_sketch import Sketch

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "draft_map")
os.makedirs(OUT, exist_ok=True)
ok = bad = 0


def check(name, cond, info=""):
    global ok, bad
    if cond:
        ok += 1; print("통과", name)
    else:
        bad += 1; print("실패", name, info)


# ───────── 구배 색 지도 ─────────
box = cq.Workplane("XY").rect(40, 30).extrude(20, taper=3).faces(">Z").workplane().hole(10, 10)
r = D.analyze(box, (0, 0, 1), 1.0)
side = [q for q in r["faces"] if abs(q["min"] - 3.0) < 0.05 and abs(q["max"] - 3.0) < 0.05]
check("구배: 옆면 4개 +3°", len(side) == 4, [(round(q["min"], 2), round(q["max"], 2)) for q in r["faces"]])
check("구배: 윗면 +90 · 바닥 −90", any(q["min"] > 89.9 for q in r["faces"]) and any(q["max"] < -89.9 for q in r["faces"]))
check("구배: 띠 넓이 합 100%", abs(sum(s["pct"] for s in r["stats"]) - 100) < 1e-6, r["stats"])
sf = D.short_faces(r)
check("구배: 곧은 구멍 벽 = 구배 부족 면 1개", len(sf) == 1 and r["faces"][sf[0]["i"]]["min"] < 1e-6, sf)
check("구배: 삼각형 수 = 각도 수 = 색 수", len(r["angles"]) == len(r["rgb"]) == len(r["mesh"][1]))
r2 = D.analyze(box, (0, 0, -1), 1.0)
check("구배: 빼는 방향 뒤집으면 부호 반대", all(abs(a + b) < 1e-9 for a, b in zip(r["angles"], r2["angles"])))
r5 = D.analyze(box, (0, 0, 1), 5.0)
k = D.band_of(3.0, r5["bands"])
check("구배: 최소 5° 면 3° 옆면은 「부족」 띠", k == 2 and "부족" in r5["bands"][k]["label"], r5["bands"])
check("구배: 띠 경계", D.band_of(-90, r["bands"]) == 0 and D.band_of(90, r["bands"]) == 3 and D.band_of(1.0, r["bands"]) == 3 and D.band_of(0.0, r["bands"]) == 2)
rg = D.analyze(box, (0, 0, 1), 1.0, mode="gradient")
check("구배: 연속 색 모드", rg["band"][0] is None and len(set(rg["rgb"])) >= 3)
check("구배: 연속 색 — 부족 자리 붉은 기", D.gradient_rgb(0.3) == (0.92, 0.30, 0.20) and D.gradient_rgb(90)[1] > D.gradient_rgb(90)[0])
# 옆으로 판 홈(언더컷) — 위로 빼면 홈 윗벽이 막힌다
uc = (cq.Workplane("XY").box(40, 40, 30).faces(">X").workplane().center(0, 0).rect(10, 6).cutBlind(-8))
ru = D.analyze(uc, (0, 0, 1), 1.0, undercut=True)
check("구배: 옆 홈 언더컷 찾음 · 빨강 덮음", len(ru["undercuts"]) >= 1 and D.UNDERCUT_RGB in ru["rgb"], ru["undercuts"])
check("구배: 요약 글에 언더컷 줄", any("언더컷" in x for x in ru["lines"]), ru["lines"])
top = max(box.val().Faces(), key=lambda f: f.Center().z if f.geomType() == "PLANE" else -1e9)
pv = D.pull_of_face(top)
check("구배: 고른 평면 법선 = 빼는 방향", abs(pv[2] - 1) < 1e-9, pv)
cyl = next(f for f in box.val().Faces() if f.geomType() == "CYLINDER")
try:
    D.pull_of_face(cyl); check("구배: 곡면 방향은 거절", False)
except ValueError:
    check("구배: 곡면 방향은 거절", True)
q = D.angle_at(r, 0)
check("구배: 셀 자리 각도", q is not None and "angle" in q and D.angle_at(r, 10 ** 9) is None)
# 기울인 빼는 방향 — 30° 기울이면 윗면 구배 60°
rt = D.analyze(cq.Workplane("XY").box(10, 10, 10), (0, math.sin(math.radians(30)), math.cos(math.radians(30))), 1.0)
check("구배: 기울인 방향(윗면 60°)", any(abs(q["min"] - 60) < 1e-6 for q in rt["faces"]), [round(q["min"], 3) for q in rt["faces"]])
png = D.render_png(r, os.path.join(OUT, "01_bands.png"))
D.render_png(rg, os.path.join(OUT, "02_gradient.png")); D.render_png(ru, os.path.join(OUT, "03_undercut.png"))
check("구배: PNG 저장", os.path.getsize(png) > 5000)
import vtk
pd = D.polydata(r)
check("구배: polydata 배열", pd.GetCellData().GetArray("draft_rgb") is not None and pd.GetNumberOfCells() == len(r["angles"]))
m = vtk.vtkPolyDataMapper(); m.SetInputData(D.polydata(r2)); a = vtk.vtkActor(); a.SetMapper(m)
check("구배: actor 칠하기 · 되돌리기", D.color_actor(a, r) is True and m.GetScalarVisibility() == 1 and D.color_actor(a, None) is False and m.GetScalarVisibility() == 0)
try:
    D.color_actor(a, rt); check("구배: 삼각형 수 다르면 거절", False)
except ValueError:
    check("구배: 삼각형 수 다르면 거절", True)


# ───────── 파워카피 · UDF ─────────
def base_part(name, w=60, h=40, d=10):
    part = M.new_part(name)
    M.new_feature(part, "pad", profile="rect", w=w, h=h, depth=d)
    M.new_feature(part, "datum", base="XY", offset=d)
    return part


def boss_sketch(cx=10.0, cy=5.0, r=5.0, rexpr="R"):
    sk = Sketch(); c = sk.circle(cx, cy, r); sk.fix(sk.circles[c][0]); sk.add("radius", c, rexpr)
    return sk.to_dict()


def vol(part, env):
    s, errs, _ = P.build(part, env)
    return (s.val().Volume() if s is not None else 0.0), errs


doc = M.new_doc(); doc["params"] = [{"name": "R", "expr": "5"}, {"name": "H", "expr": "8"}, {"name": "H2", "expr": "H*2"}]
p1 = base_part("판.1"); doc["parts"] = [p1]
sk = M.new_feature(p1, "sketch", plane="f2", sk=boss_sketch())
boss = M.new_feature(p1, "pad", profile="sketch", sketch=sk["id"], depth="=H")
env, _ = M.eval_params(doc)
v0 = 60 * 40 * 10
v1, e1 = vol(p1, env)
check("PC: 원본 보스 부피", not e1 and abs(v1 - (v0 + math.pi * 25 * 8)) < 1, (v1, e1))
tpl = PC.make(p1, [boss["id"]], "보스", doc)
check("PC: 스케치 저절로 같이", [f["type"] for f in tpl["features"]] == ["sketch", "pad"], tpl["features"])
check("PC: 넣을 자리 = 기준면 하나", len(tpl["inputs"]) == 1 and tpl["inputs"][0]["kind"] == "plane" and tpl["inputs"][0]["default"] == "f2", tpl["inputs"])
check("PC: 값 = R · H(쓰는 것만)", set(tpl["params"]) == {"R", "H"}, tpl["params"])
check("PC: 틀 안 참조는 그대로(스케치 id)", tpl["features"][1]["params"]["sketch"] == tpl["features"][0]["id"])
check("PC: 설명 글", any("넣을 자리 in1" in x for x in PC.describe(tpl)), PC.describe(tpl))

p2 = base_part("판.2", 80, 50, 12); doc["parts"].append(p2)
M.new_feature(p2, "datum", base="XY", offset=0)  # 쓰지 않는 기준면 하나 더(번호 어긋나게)
new = PC.instantiate(p2, tpl, inputs={"in1": "f2"}, values={"R": 3, "H": 6}, doc=doc, prefix="b1")
env, perr = M.eval_params(doc)
v2, e2 = vol(p2, env)
check("PC: 다른 부품에 넣기 · 새 값", not e2 and abs(v2 - (80 * 50 * 12 + math.pi * 9 * 6)) < 1, (v2, e2))
check("PC: 새 id · 안 참조 새로", new[1]["params"]["sketch"] == new[0]["id"] and new[0]["id"] not in ("f1", "f2", "f3") and new[0]["params"]["plane"] == "f2", [g["id"] for g in new])
names = [r_["name"] for r_ in doc["params"]]
check("PC: 파라미터 표에 b1_R · b1_H", "b1_R" in names and "b1_H" in names and env["b1_R"] == 3 and env["b1_H"] == 6, names)
check("PC: 식이 새 이름을 씀", new[1]["params"]["depth"] == "=b1_H" and new[0]["params"]["sk"]["cons"][0][-1] == "b1_R", (new[1]["params"]["depth"], new[0]["params"]["sk"]["cons"]))
next(r_ for r_ in doc["params"] if r_["name"] == "b1_R")["expr"] = "4"
env, _ = M.eval_params(doc)
v3, _ = vol(p2, env)
check("PC: 표에서 고치면 따라감", abs(v3 - (80 * 50 * 12 + math.pi * 16 * 6)) < 1, v3)
# 이름 겹치면 다음 접두어
new2 = PC.instantiate(p2, tpl, inputs={"in1": "f2"}, values={"R": 2}, doc=doc, prefix="b1")
check("PC: 접두어 겹치면 새 이름", new2[1]["params"]["depth"].startswith("=보스") and new2[1]["params"]["depth"] != "=b1_H", new2[1]["params"]["depth"])
env, _ = M.eval_params(doc)
check("PC: 안 바꾼 값은 원래 식", env[new2[1]["params"]["depth"][1:]] == 8)
# 값 없이 넣기 = 문서 파라미터 그대로
p3 = base_part("판.3"); doc["parts"].append(p3)
PC.instantiate(p3, tpl, inputs={"in1": "f2"})
env, _ = M.eval_params(doc)
v4, e4 = vol(p3, env)
check("PC: 값 없이 넣기", not e4 and abs(v4 - v1) < 1, (v4, e4))
try:
    PC.instantiate(p3, tpl, values={"없는값": 1}, doc=doc); check("PC: 없는 값 이름 거절", False)
except ValueError:
    check("PC: 없는 값 이름 거절", True)
# 되돌림 자리 뒤에 넣기
p4 = base_part("판.4"); doc["parts"].append(p4); M.new_feature(p4, "fillet", r=1.0)
P.rollback_to(p4, "f2")
n4 = PC.instantiate(p4, tpl, inputs={"in1": "f2"})
check("PC: 되돌림 자리 바로 뒤에", [f["id"] for f in p4["features"]][2:4] == [g["id"] for g in n4] and p4["rollback"] == n4[-1]["id"])
P.rollback_clear(p4)
# 식 사슬(H2 = H*2) — 쓰면 H 도 같이
boss2 = M.new_feature(p1, "pad", profile="sketch", sketch=sk["id"], depth="=H2")
t2 = PC.make(p1, [boss2["id"]], "긴보스", doc)
check("PC: 식 사슬 값도 같이", set(t2["params"]) == {"R", "H", "H2"}, t2["params"])
p1["features"].remove(boss2)

# UDF
p5 = base_part("판.5"); doc["parts"].append(p5)
u = PC.insert_udf(p5, tpl, inputs={"in1": "f2"}, values={"R": 2, "H": 5})
env, _ = M.eval_params(doc)
v5, e5 = vol(p5, env)
check("UDF: 작업 하나 · 부피", u["type"] == "udf" and len(p5["features"]) == 3 and not e5 and abs(v5 - (v0 + math.pi * 4 * 5)) < 1, (v5, e5))
check("UDF: 이름", u["name"] == "보스.1", u["name"])
u["params"]["values"]["R"] = "=H/2"   # 문서 파라미터 식
env, _ = M.eval_params(doc)
v6, e6 = vol(p5, env)
check("UDF: 값 칸에 식(문서 H=8 → R 4)", not e6 and abs(v6 - (v0 + math.pi * 16 * 5)) < 1, (v6, e6))
u["params"]["values"].pop("H")
env, _ = M.eval_params(doc)
v7, _ = vol(p5, env)
check("UDF: 안 준 값은 문서 값(H=8)", abs(v7 - (v0 + math.pi * 16 * 8)) < 1, v7)
check("UDF: 바깥 기준면을 쓰는 작업으로 셈", "f2" in P.refs_of(u))
try:
    P.move_feature(p5, u["id"], 0); check("UDF: 기준면 앞으로 못 옮김", False)
except RuntimeError:
    check("UDF: 기준면 앞으로 못 옮김", True)
u2 = PC.insert_udf(p5, tpl, inputs={"in1": "없는면"})
env, _ = M.eval_params(doc)
_, e8 = vol(p5, env)
check("UDF: 안 오류는 그 UDF 만 빨강", u2["id"] in e8 and "UDF 안" in e8[u2["id"]] and u["id"] not in e8, e8)
p5["features"].remove(u2)
nf = len(p5["features"])
ex = PC.explode_udf(p5, u["id"], env)
env, _ = M.eval_params(doc)
v9, e9 = vol(p5, env)
check("UDF: 풀기 → 보통 작업 2개 · 부피 같음", len(p5["features"]) == nf + 1 and [g["type"] for g in ex] == ["sketch", "pad"] and abs(v9 - v7) < 1 and not e9, (v9, e9))
check("UDF: 푼 작업 참조 이어짐", ex[1]["params"]["sketch"] == ex[0]["id"])

# 목록 · 파일
PC.add_to_catalog(doc, tpl); PC.add_to_catalog(doc, copy.deepcopy(tpl))
check("목록: 같은 이름은 하나", len(PC.catalog(doc)) == 1 and PC.get(doc, "보스")["name"] == "보스")
fn = os.path.join(tempfile.gettempdir(), "hutia_pc_test.hpc.json")
PC.save_catalog(fn, PC.catalog(doc))
back = PC.load_catalog(fn)
p6 = base_part("판.6")
PC.instantiate(p6, back[0], inputs={"in1": "f2"})
v10, e10 = vol(p6, M.eval_params(doc)[0])
check("목록: 파일로 저장 · 읽어 넣기", not e10 and abs(v10 - v1) < 1, (v10, e10))

print(f"{ok}/{ok + bad} 통과")
sys.exit(0 if bad == 0 else 1)
