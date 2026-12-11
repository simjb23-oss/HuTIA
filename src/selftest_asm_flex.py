# hutia_asm_flex 자체 시험 (박철중 2026-12-11) — 창 없이. python selftest_asm_flex.py
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import hutia_model as M, hutia_assembly as A, hutia_asm_sub as S
import hutia_asm_flex as F

F.install()
ok = 0; bad = []


def check(name, cond, more=""):
    global ok
    ok += bool(cond)
    if not cond:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name + (f"  {more}" if more else ""), flush=True)


def box(name, w, h, d, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w, h=h, depth=d); p["placement"].update(pl); return p


def doc4():
    d = dict(M.new_doc(), parts=[
        box("바닥", 100, 100, 10), box("기둥", 10, 10, 30, x=50.0, z=40.0), box("팔", 30, 10, 5, x=70.0, z=80.0), box("덮개", 20, 20, 4, x=-60.0, z=5.0)])
    return d


def built_of(d):
    return [M.rebuild(p) for p in d["parts"]]


def pl(d, n):
    q = d["parts"][S._ix(d, n)]["placement"]; return round(q["x"], 4), round(q["y"], 4), round(q["z"], 4)


def rel(d, a, b):
    pa, pb = pl(d, a), pl(d, b); return tuple(round(pb[k] - pa[k], 4) for k in range(3))


# 1 함께 고정: 밖 구속이 기둥을 끌면 팔도 같은 만큼
d = doc4(); r0 = rel(d, "기둥", "팔")
s = F.fix_together(d, ["기둥", "팔"])
check("묶음 이름 · 부품", s["name"] == "함께 고정.1" and s["parts"] == ["기둥", "팔"], str(s))
A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥")
e = A.solve(d, built_of(d))
check("구속 오류 없음", not e, str(e))
check("기둥이 바닥 위로 붙음(z 바뀜)", abs(pl(d, "기둥")[2] - 40.0) > 1e-6, str(pl(d, "기둥")))
check("팔이 기둥과 같은 만큼 따라옴(상대 자리 그대로)", rel(d, "기둥", "팔") == r0, f"{r0} → {rel(d, '기둥', '팔')}")
check("덮개는 그대로", pl(d, "덮개") == (-60.0, 0.0, 5.0))

# 2 안끼리 구속은 건너뜀(함께 고정이 이김) · 오류로 안 셈 · 기록은 남음
A.add(d, "center", "기둥", "팔", off=[0, 0, 0])
k_in = len(d["mates"]) - 1
e = A.solve(d, built_of(d))
check("안끼리 구속: 상대 자리 그대로", rel(d, "기둥", "팔") == r0, str(rel(d, "기둥", "팔")))
check("안끼리 구속: 오류 없음 · broken 표시 안 남음", k_in not in e and "broken" not in d["mates"][k_in], str(e))
check("inner_mates 가 그 구속", F.inner_mates(d) == [k_in])

# 3 덩어리 안 하나가 고정이면 통째 고정 — 밖 구속이 끌면 되돌리고 오류
d = doc4(); F.fix_together(d, ["기둥", "팔"]); A.add(d, "fix", None, "바닥"); A.add(d, "fix", None, "팔"); A.add(d, "stack", "바닥", "기둥")
b0 = (pl(d, "기둥"), pl(d, "팔")); e = A.solve(d, built_of(d))
check("고정 덩어리는 안 움직임", (pl(d, "기둥"), pl(d, "팔")) == b0, str((pl(d, "기둥"), pl(d, "팔"))))
check("끈 구속에 오류", 2 in e and "고정" in e[2], str(e))

# 4 풀기 → 따로
d = doc4(); F.fix_together(d, ["기둥", "팔"]); F.release(d, "팔")
check("풀면 묶음 없음", not d.get("fix_together"))
A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥"); A.solve(d, built_of(d))
check("풀린 뒤엔 팔이 안 따라옴", pl(d, "팔") == (70.0, 0.0, 80.0))

# 5 합치기: 이미 묶인 부품을 또 묶으면 두 묶음이 하나로
d = doc4(); F.fix_together(d, ["기둥", "팔"]); F.fix_together(d, ["덮개", "바닥"]); s = F.fix_together(d, ["팔", "덮개"])
check("세 번째 묶기가 두 묶음을 합침", len(d["fix_together"]) == 1 and s["parts"] == ["바닥", "기둥", "팔", "덮개"], str(d["fix_together"]))
try:
    F.fix_together(d, ["팔"]); one = False
except RuntimeError:
    one = True
check("하나만 고르면 거절", one)

# 6 이름 바꾸기 · 지우기 따라감
d = doc4(); F.fix_together(d, ["기둥", "팔", "덮개"])
A.rename_part(d, "팔", "팔2"); check("이름 바꾸면 묶음도", d["fix_together"][0]["parts"] == ["기둥", "팔2", "덮개"])
d["parts"] = [p for p in d["parts"] if p["name"] != "덮개"]; A.drop_part(d, "덮개"); A.drop_part(d, "팔2")
check("지워서 하나 남으면 묶음 없어짐", not d.get("fix_together"), str(d.get("fix_together")))

# 7 하위 조립(강체) — 전과 같이 통째
d = doc4(); S.make_group(d, ["기둥", "팔"], "팔 묶음"); A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥")
A.solve(d, built_of(d))
check("강체 하위 조립: 팔이 따라옴", rel(d, "기둥", "팔") == r0)

# 8 유연 하위 조립 — 안 부품이 따로
d = doc4(); S.make_group(d, ["기둥", "팔"], "팔 묶음"); F.set_flexible(d, "팔 묶음")
A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥"); A.solve(d, built_of(d))
check("유연: 기둥만 움직이고 팔은 그대로", pl(d, "팔") == (70.0, 0.0, 80.0) and abs(pl(d, "기둥")[2] - 40.0) > 1e-6, f"{pl(d, '기둥')} {pl(d, '팔')}")
A.add(d, "stack", "바닥", "팔"); e = A.solve(d, built_of(d))
check("유연: 팔도 자기 구속으로 바닥에(기둥과 같은 높이)", not e and abs(pl(d, "팔")[2] - pl(d, "기둥")[2]) < 1e-6, f"{pl(d, '기둥')} {pl(d, '팔')} {e}")
check("유연이어도 BOM · 트리 층(groups)은 그대로", S.group_of(d, "팔")["name"] == "팔 묶음" and S.members(d, "팔 묶음") == ["기둥", "팔"])
F.set_flexible(d, "팔 묶음", False); check("강체로 되돌림", not F.is_flexible(d, "팔 묶음"))

# 9 유연 안의 강체 하위 조립은 그 단위로 통째
d = doc4(); S.make_group(d, ["기둥", "팔", "덮개"], "위"); S.make_group(d, ["기둥", "팔"], "아래", parent="위"); F.set_flexible(d, "위")
check("rigid_group: 유연 위 안의 강체 → 「아래」", F.rigid_group(d, "기둥")["name"] == "아래" and F.rigid_group(d, "덮개") is None)
check("덩어리 = [기둥, 팔]", F.units(d) == [["기둥", "팔"]], str(F.units(d)))
A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥"); A.solve(d, built_of(d))
check("유연 위 · 강체 아래: 팔 따라옴 · 덮개 그대로", rel(d, "기둥", "팔") == r0 and pl(d, "덮개") == (-60.0, 0.0, 5.0))

# 10 하위 조립 + 함께 고정이 겹치면 합친 덩어리
d = doc4(); S.make_group(d, ["기둥", "팔"], "팔 묶음"); F.fix_together(d, ["팔", "덮개"])
check("하위 조립 + 함께 고정 합친 덩어리", F.units(d) == [["기둥", "팔", "덮개"]], str(F.units(d)))
r1 = rel(d, "기둥", "덮개"); A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥"); A.solve(d, built_of(d))
check("합친 덩어리 통째로", rel(d, "기둥", "덮개") == r1 and rel(d, "기둥", "팔") == r0)

# 11 hutia_asm_sub 쪽(나침반 끌기 · 자유도)도 덩어리를 씀
d = doc4(); F.fix_together(d, ["기둥", "팔"])
g = S.top_group(d, "기둥"); check("top_group 이 덩어리", g is not None and S.members(d, g["name"]) == ["기둥", "팔"], str(g))
old = dict(d["parts"][1]["placement"]); new = dict(old, x=old["x"] + 5)
d["parts"][1]["placement"] = new; mv = S.carry(d, "기둥", old, new)
check("끌기 carry: 팔도 +5", mv == ["팔"] and pl(d, "팔")[0] == 75.0, f"{mv} {pl(d, '팔')}")
A.add(d, "fix", None, "바닥"); A.add(d, "stack", "바닥", "기둥")
st = S.dof(d, built_of(d))
check("자유도: 덩어리 둘이 같은 값", st["기둥"]["n"] == st["팔"]["n"] and st["기둥"]["state"] == st["팔"]["state"], f"{st['기둥']['why']} / {st['팔']['why']}")
check("묶음 없는 문서는 예전 풀이 그대로", A.solve(doc4(), built_of(doc4())) == {})

# 12 저장 · 열기 뒤에도 남음
import tempfile
d = doc4(); F.fix_together(d, ["기둥", "팔"]); S.make_group(d, ["덮개", "바닥"], "아래"); F.set_flexible(d, "아래")
fn = os.path.join(tempfile.mkdtemp(), "ft.hutia"); M.save(d, fn); d2 = M.load(fn)
check("저장 · 열기 뒤 함께 고정 · 유연 남음", d2.get("fix_together") == d["fix_together"] and F.is_flexible(d2, "아래"))

print(f"결과: {ok}개 통과 · {len(bad)}개 실패")
sys.exit(1 if bad else 0)
