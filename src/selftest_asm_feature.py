# 조립 피처(조립 구멍 · 조립 포켓) 시험(주철민) — python selftest_asm_feature.py  (HUTIA_SRC 에서 hutia_model.py 를 찾는다)
import math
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
import hutia_asm_feature as A  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, "" if c else m, flush=True)


def plate(name, depth=10.0, x=0.0, z=0.0):
    p = M.new_part(name)
    M.new_feature(p, "pad", profile="rect", w=60.0, h=40.0, depth=depth)
    p["placement"].update(x=x, z=z)
    return p


def make_doc():
    doc = M.new_doc()
    doc["params"] = [{"name": "ha", "expr": "10"}]
    doc["parts"] = [plate("아래 판", "=ha"), plate("위 판", z=10.0), plate("먼 판", x=200.0)]
    M.add_mate(doc, "stack", 0, 1)
    return doc


def vols(doc):
    built, env, pe, me = M.rebuild_doc(doc)
    return {p["name"]: (b[0].val().Volume() if b[0] is not None else None) for p, b in zip(doc["parts"], built)}, built, pe, me


def hole_x(doc, built, name):
    """그 부품 원통 면(구멍)의 조립 좌표 가운데 x."""
    i = [p["name"] for p in doc["parts"]].index(name)
    s = M.placed(doc["parts"][i], built[i][0]).val()
    cyl = [f for f in s.Faces() if f.geomType() == "CYLINDER"]
    return [round(f.Center().x, 4) for f in cyl]


V0 = 60 * 40 * 10
HOLE = math.pi * 3 ** 2 * 10

ok("작업 표에 「조립 피처」", M.FEATURES.get("asmcut", ("",))[0] == "조립 피처")

# ① 관통 구멍 Ø6 — 닿는 부품(아래 · 위 판)만, 먼 판은 그대로
doc = make_doc()
af = A.add_hole(doc, (0, 0, 50), (0, 0, -1), d=6.0)
v, built, pe, me = vols(doc)
ok("오류 0", not pe and not me, (pe, me))
ok("아래 판에 구멍(부피 −π·9·10)", abs(v["아래 판"] - (V0 - HOLE)) < 0.5, v["아래 판"])
ok("위 판에 구멍", abs(v["위 판"] - (V0 - HOLE)) < 0.5, v["위 판"])
ok("먼 판은 그대로", abs(v["먼 판"] - V0) < 1e-6, v["먼 판"])
ok("트리에 「조립 구멍.1 (조립)」 작업(빼기)", all(any(f["type"] == "asmcut" and f["name"] == "조립 구멍.1 (조립)" and f["op"] == "cut"
                                                for f in doc["parts"][i]["features"]) for i in (0, 1)))
ok("report: 조립 구멍.1 → 아래 · 위 판", A.report(doc) == [("조립 구멍.1", ["아래 판", "위 판"])], A.report(doc))
ok("다시 만들어도 작업이 늘지 않음", (vols(doc), sum(f["type"] == "asmcut" for p in doc["parts"] for f in p["features"]))[1] == 2)

# ② 부품만 따로 다시 만들어도 구멍이 있다
s, errs, _ = M.rebuild(doc["parts"][1])
ok("위 판 단독 다시 만들기에도 구멍", not errs and abs(s.val().Volume() - (V0 - HOLE)) < 0.5, (errs, s.val().Volume()))

# ③ 부품이 옮겨져도 구멍은 조립 자리(x=0)에 — 위 판을 x+10 으로 옮김(맞붙이기는 z 만 정함)
doc["parts"][1]["placement"]["x"] = 10.0
v, built, pe, me = vols(doc)
ok("옮긴 뒤에도 위 판 구멍 조립 x=0", hole_x(doc, built, "위 판") == [0.0], hole_x(doc, built, "위 판"))
loc = next(f for f in doc["parts"][1]["features"] if f["type"] == "asmcut")["params"]["o"]
ok("위 판 자기 좌표 구멍 x=−10", abs(loc[0] + 10) < 1e-6, loc)

# ④ 아래 판 높이 식(ha 10→14)을 바꾸면 위 판이 올라가고 구멍도 그대로 뚫림
doc["params"][0]["expr"] = "14"
v, built, pe, me = vols(doc)
zb = doc["parts"][1]["placement"]["z"]
ok("위 판이 z14 로 올라감(맞붙이기)", abs(zb - 14) < 1e-6, zb)
ok("두 판 모두 구멍(아래 판 높이 14)", abs(v["아래 판"] - (60 * 40 * 14 - math.pi * 9 * 14)) < 0.5 and abs(v["위 판"] - (V0 - HOLE)) < 0.5, v)

# ⑤ 깊이 있는 포켓 10×10, 깊이 15 — 위 판(z14~24)은 끝까지, 아래 판은 5 만
doc = make_doc()
A.add_pocket(doc, (20, 0, 20), [(-5, -5), (5, -5), (5, 5), (-5, 5)], (0, 0, -1), depth=15.0)
v, built, pe, me = vols(doc)
ok("포켓: 위 판 −10·10·10", abs(v["위 판"] - (V0 - 1000)) < 0.5, v["위 판"])
ok("포켓: 아래 판 −10·10·5", abs(v["아래 판"] - (V0 - 500)) < 0.5, v["아래 판"])

# ⑥ 부품 이름을 정하면 그 부품만
doc = make_doc()
A.add_hole(doc, (0, 0, 50), (0, 0, -1), d=6.0, parts=["위 판"])
v, built, pe, me = vols(doc)
ok("parts=[위 판] → 위 판만 뚫림", abs(v["위 판"] - (V0 - HOLE)) < 0.5 and abs(v["아래 판"] - V0) < 1e-6, v)

# ⑦ 끄기 · 지우기 → 부품 작업도 사라짐
doc["asm_features"][0]["suppressed"] = True
v, built, pe, me = vols(doc)
ok("끄면 구멍 사라짐 · 작업도 빠짐", abs(v["위 판"] - V0) < 1e-6 and not any(f["type"] == "asmcut" for p in doc["parts"] for f in p["features"]), v)
doc["asm_features"][0]["suppressed"] = False; vols(doc)
A.remove(doc, doc["asm_features"][0]["id"])
v, built, pe, me = vols(doc)
ok("지우면 구멍 사라짐", abs(v["위 판"] - V0) < 1e-6, v)

# ⑧ 기운 부품(rx 90)에도 조립 좌표로 — 세운 판(조립 y −10~0, z −20~20)을 옆(+Y→−Y)으로 뚫음
doc = M.new_doc()
p = plate("세운 판"); p["placement"].update(rx=90.0, y=0.0)
doc["parts"] = [p]
A.add_hole(doc, (0, 50, 0), (0, -1, 0), d=6.0)
v, built, pe, me = vols(doc)
ok("기운 판에도 구멍", abs(v["세운 판"] - (V0 - HOLE)) < 0.5, (v, pe))

# ⑨ 잘못된 값은 오류 글
doc = make_doc()
A.add_hole(doc, (0, 0, 50), (0, 0, -1), d=6.0, parts=["아래 판"])
doc["asm_features"][0]["d"] = -1
try:
    v, built, pe, me = vols(doc)
    bad = any("지름" in str(e) for b in built for e in b[1].values())
except Exception as e:
    bad = "지름" in str(e)
ok("지름 −1 은 오류 글", bad)

# ⑩ 저장 · 불러오기
doc = make_doc(); A.add_hole(doc, (0, 0, 50), (0, 0, -1), d=6.0)
vols(doc)
fn = os.path.join(tempfile.gettempdir(), "asm_feature_test.hutia")
M.save(doc, fn); d2 = M.load(fn); os.remove(fn)
v2, *_ = vols(d2)
ok("저장 · 불러오기 뒤에도 두 판 구멍", abs(v2["위 판"] - (V0 - HOLE)) < 0.5 and abs(v2["아래 판"] - (V0 - HOLE)) < 0.5, v2)

print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
