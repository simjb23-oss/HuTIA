# 조립 4차 시험(김호철 2026-12-10) — 하위 조립(묶기 · 풀기 · 통째 구속 · 통째 옮기기 · BOM 층) · 자유도 · 부품 바꾸기
import sys, os, tempfile, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_model as M, hutia_assembly as A, hutia_asm_sub as S, hutia_plm as P

ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("OK  " if cond else "FAIL"), name, m, flush=True)


def part(name, w, h, d, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d); p["placement"].update(pl); return p


def zmin(doc, built, n):
    i = S._ix(doc, n); return M.placed(doc["parts"][i], built[i][0]).val().BoundingBox().zmin


def top_face(raw):
    return next(k for k, f in enumerate(raw.val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99)


def bot_face(raw):
    return next(k for k, f in enumerate(raw.val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z < -0.99)


# 1 하위 조립 통째 구속: 나사1 을 바닥판 위에 붙이면 나사2 · 나사3 도 같은 만큼
doc = {"parts": [part("바닥판", 100, 100, 10), part("나사1", 6, 6, 20, x=0.0, z=50.0), part("나사2", 6, 6, 20, x=20.0, z=55.0, rz=30.0),
                 part("나사3", 6, 6, 20, x=40.0, y=5.0, z=60.0, rx=10.0)], "mates": [], "params": []}
A.add(doc, "fix", None, "바닥판"); A.add(doc, "stack", "바닥판", "나사1")
S.make_group(doc, ["나사1", "나사2", "나사3"], "스크류 묶음")
built = [M.rebuild(p) for p in doc["parts"]]
rel0 = {n: copy.deepcopy(doc["parts"][S._ix(doc, n)]["placement"]) for n in ("나사1", "나사2", "나사3")}
er = A.solve(doc, built, {})
dz = doc["parts"][1]["placement"]["z"] - 50.0
check("밖 구속(맞붙이기)이 나사1 을 바닥판 위로", not er and abs(zmin(doc, built, "나사1") - 10.0) < 1e-6, f"{er} z {zmin(doc, built, '나사1')}")
check("나사2 · 나사3 도 같은 만큼(통째) · 돌림 그대로", abs(doc["parts"][2]["placement"]["z"] - (55 + dz)) < 1e-6 and abs(doc["parts"][3]["placement"]["z"] - (60 + dz)) < 1e-6
      and doc["parts"][2]["placement"]["rz"] == 30.0 and doc["parts"][3]["placement"].get("rx") == 10.0, str([p["placement"] for p in doc["parts"][1:]]))
# 2 통째 옮기기(돌림 + 옮김)
R = M.axis_matrix((0, 0, 1), 90)
S.move_group(doc, "스크류 묶음", R, about=(0, 0, 0), shift=(0, 0, 0))
p2 = doc["parts"][2]["placement"]
check("하위 조립 통째 옮기기: Z 둘레 90° — 나사2 (20,0) → (0,20), rz 120", abs(p2["x"]) < 1e-9 and abs(p2["y"] - 20) < 1e-9 and abs(p2["rz"] - 120) < 1e-6, str(p2))
er = A.solve(doc, built, {})
check("옮긴 뒤 다시 풀어도 바닥에 붙은 채", not er and abs(zmin(doc, built, "나사1") - 10.0) < 1e-6)
# 3 안끼리 구속은 따로 풀림 · 층 · 풀기
A.add(doc, "stack", "나사1", "나사2")
er = A.solve(doc, built, {})
check("안끼리 구속(나사1 ← 나사2) 도 풀림", not er and abs(zmin(doc, built, "나사2") - (zmin(doc, built, "나사1") + 20)) < 1e-6, str(er))
S.make_group(doc, ["나사2", "나사3"], "작은 묶음")
check("안에 또 묶기 → 「작은 묶음」 은 「스크류 묶음」 아래", S.group(doc, "작은 묶음")["parent"] == "스크류 묶음" and S.members(doc, "스크류 묶음") == ["나사1", "나사2", "나사3"]
      and S.top_group(doc, "나사3")["name"] == "스크류 묶음")
rows = P.bom(doc, built)
lv = [(r["level"], r["name"]) for r in rows]
check("BOM 층: 조립 0 · 스크류 묶음 1 · 작은 묶음 2 · 나사2/3 3 · 나사1 2 · 바닥판 1", lv[:1] == [(0, lv[0][1])] and (1, "스크류 묶음") in lv and (2, "작은 묶음") in lv
      and (3, "나사2") in lv and (3, "나사3") in lv and (2, "나사1") in lv and (1, "바닥판") in lv, str(lv))
check("하위 조립에도 품번", all(g.get("pn") for g in doc["groups"]), str([g.get("pn") for g in doc["groups"]]))
S.ungroup(doc, "작은 묶음")
check("풀기 → 나사2 · 나사3 은 스크류 묶음으로 올라감", S.group(doc, "작은 묶음") is None and sorted(S.group(doc, "스크류 묶음")["parts"]) == ["나사1", "나사2", "나사3"])
# 4 고정된 하위 조립을 밖에서 끌면 오류 · 제자리
d2 = copy.deepcopy(doc); A.add(d2, "fix", None, "나사3"); d2["parts"][1]["placement"]["z"] += 30
z_before = [p["placement"]["z"] for p in d2["parts"]]
er = A.solve(d2, built, {})
check("고정된 하위 조립을 밖 구속이 끌면 오류(빨강) · 자리 그대로", any("고정" in v for v in er.values()) and [p["placement"]["z"] for p in d2["parts"]][1:] == z_before[1:], str(er))
# 5 자유도
blk = part("블록", 20, 10, 5, x=0.0, y=0.0, z=30.0); base = part("판", 60, 60, 10)
d3 = {"parts": [base, blk], "mates": [], "params": []}; b3 = [M.rebuild(p) for p in d3["parts"]]
A.add(d3, "fix", None, "판")
st = S.dof(d3, b3)
check("고정 부품 = 완전 구속 · 안 묶인 부품 = 자유도 6", st["판"]["state"] == "full" and st["블록"]["n"] == 6 and st["블록"]["state"] == "under", str(st["블록"]["why"]))
A.add(d3, "contact", "판", "블록", base_ref=M.face_ref(b3[0][0], top_face(b3[0][0])), move_ref=M.face_ref(b3[1][0], bot_face(b3[1][0])))
er = A.solve(d3, b3, {}); st = S.dof(d3, b3, er)
check("면 맞닿음 하나 → 남은 이동 2(X · Y) · 돌림 1(Z)", st["블록"]["state"] == "under" and len(st["블록"]["t"]) == 2 and len(st["블록"]["r"]) == 1
      and abs(abs(st["블록"]["r"][0][2]) - 1) < 1e-9, st["블록"]["why"])
A.add(d3, "center", "판", "블록", axes=[[1, 0, 0], [0, 1, 0]]); A.add(d3, "angle", "판", "블록", angle=0.0)
er = A.solve(d3, b3, {}); st = S.dof(d3, b3, er)
check("+ 가운데(X · Y) + 각도 → 완전 구속", not er and st["블록"]["state"] == "full" and st["블록"]["n"] == 0, st["블록"]["why"] + str(er))
d4 = copy.deepcopy(d3); A.add(d4, "offset", "판", "블록", gap=7.0)
er = A.solve(d4, b3, {}); st = S.dof(d4, b3, er)
check("서로 어긋난 구속 → 넘침(빨강)", er and st["블록"]["state"] == "over", st["블록"]["why"])
d5 = copy.deepcopy(d3); d5["groups"] = []; d5["parts"].append(part("덮개", 10, 10, 2, z=40.0)); b5 = b3 + [M.rebuild(d5["parts"][2])]
S.make_group(d5, ["블록", "덮개"], "윗 묶음"); A.add(d5, "stack", "블록", "덮개"); er = A.solve(d5, b5, {}); st = S.dof(d5, b5, er)
check("하위 조립 안 부품은 하위 조립 통째 자유도(밖 구속만) — 덮개도 완전 구속", st["덮개"]["state"] == "full", st["덮개"]["why"])
# 6 부품 바꾸기: 같은 윗면 높이 · 더 긴 블록(STEP) → 이어짐 / 낮은 블록 → 그 구속만 빨강
tmp = tempfile.mkdtemp()
longer = part("x", 30, 10, 5); s_long = M.rebuild(longer)[0]; p_long = os.path.join(tmp, "블록_rev_B.step"); cq.exporters.export(s_long, p_long)
lower = part("x", 20, 10, 3); s_low = M.rebuild(lower)[0]; p_low = os.path.join(tmp, "블록_낮음.step"); cq.exporters.export(s_low, p_low)
hd = M.new_doc(); hd["parts"] = [part("블록 개정", 20, 10, 5)]; hd["parts"][0]["material"] = "알루미늄"; p_h = os.path.join(tmp, "블록_개정.hutia"); M.save(hd, p_h)
d6 = copy.deepcopy(d3); b6 = [M.rebuild(p) for p in d6["parts"]]
A.add(d6, "contact", "판", "블록", base_ref=M.face_ref(b6[0][0], top_face(b6[0][0])), move_ref=M.face_ref(b6[1][0], top_face(b6[1][0])), gap=-5.0) if False else None
rep = S.replace_part(d6, b6, 1, p_long)
b6 = [M.rebuild(p) for p in d6["parts"]]; er = A.solve(d6, b6, {})
check("STEP 개정판(더 긺)으로 바꾸기 → 구속 모두 이어짐 · 이름 그대로", not rep["broken"] and d6["parts"][1]["name"] == "블록" and not er
      and abs(zmin(d6, b6, "블록") - 10.0) < 1e-6, f"{rep} {er}")
d7 = copy.deepcopy(d3); b7 = [M.rebuild(p) for p in d7["parts"]]
A.add(d7, "flush", "판", "블록", base_ref=M.face_ref(b7[0][0], top_face(b7[0][0])), move_ref=M.face_ref(b7[1][0], top_face(b7[1][0])), gap=5.0)
d7["mates"] = [m for m in d7["mates"] if m["type"] != "contact"]
er0 = A.solve(d7, b7, {})
rep = S.replace_part(d7, b7, 1, p_low)
b7 = [M.rebuild(p) for p in d7["parts"]]; er = A.solve(d7, b7, {}); st = S.dof(d7, b7, er)
kb = list(rep["broken"])
check("낮은 블록으로 바꾸기 → 윗면 구속만 이어지지 않음(빨강) · 나머지(가운데 · 각도) 그대로", len(kb) == 1 and d7["mates"][kb[0]]["type"] == "flush" and kb[0] in er
      and all(k not in er for k, m in enumerate(d7["mates"]) if m["type"] in ("center", "angle", "fix")) and st["블록"]["state"] == "over", f"{rep} {er0} {er}")
d8 = copy.deepcopy(d3); b8 = [M.rebuild(p) for p in d8["parts"]]
rep = S.replace_part(d8, b8, 1, p_h); b8 = [M.rebuild(p) for p in d8["parts"]]; er = A.solve(d8, b8, {})
check(".hutia 로 바꾸기 → 재질 따라옴 · 구속 이어짐", not rep["broken"] and d8["parts"][1]["material"] == "알루미늄" and not er, f"{rep} {er}")
print(f"\n{sum(ok)}/{len(ok)}", "ALL PASS" if all(ok) else "FAIL")
