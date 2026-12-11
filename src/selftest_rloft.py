"""다중 단면 제거 자체 시험(김춘배 2026-12-11) — 순수 계산(hutia_model.rebuild)."""
import math, sys
import hutia_model as M
import hutia_rloft as R

bad = []
def ok(name, cond, info=""):
    print(("OK   " if cond else "FAIL ") + name, info)
    if not cond:
        bad.append(name)

def circle_sk(r):
    return {"pts": [[0.0, 0.0]], "lines": [], "circles": [[0, float(r)]], "arcs": [], "splines": [], "cons": [], "fixed": [0]}

def rect_sk(a, b):
    P = [[-a / 2, -b / 2], [a / 2, -b / 2], [a / 2, b / 2], [-a / 2, b / 2]]
    return {"pts": P, "lines": [[0, 1], [1, 2], [2, 3], [3, 0]], "circles": [], "arcs": [], "splines": [], "cons": [], "fixed": [0, 1, 2, 3]}

def part(top_r=30.0, bot_r=12.0, z0=10.0, z1=80.0, ruled=0.0, third=None):
    p = M.new_part("용기")
    M.new_feature(p, "pad", profile="rect", w=80.0, h=80.0, depth=80.0)
    d0 = M.new_feature(p, "datum", base="XY", offset=z0); d1 = M.new_feature(p, "datum", base="XY", offset=z1)
    s0 = M.new_feature(p, "sketch", plane=d0["id"], sk=circle_sk(bot_r)); s1 = M.new_feature(p, "sketch", plane=d1["id"], sk=circle_sk(top_r))
    secs = [s0["id"], s1["id"]]
    if third is not None:
        d2 = M.new_feature(p, "datum", base="XY", offset=third[0]); s2 = M.new_feature(p, "sketch", plane=d2["id"], sk=third[1])
        secs = [s0["id"], s2["id"], s1["id"]]
    f = M.new_feature(p, R.FT, sections=secs, ruled=ruled); f["op"] = "cut"
    return p, f

# ① 원뿔대 깔때기(아래 R12 → 위 R30, 높이 70) 곧은 이음 → 부피 = 원뿔대 공식
p, f = part(ruled=1.0)
s, err, tools = M.rebuild(p)
V0 = 80 * 80 * 80; Vf = math.pi * 70 / 3 * (12 ** 2 + 12 * 30 + 30 ** 2)
ok("오류 없음", not err, err)
ok("파낸 부피 = 원뿔대(±0.5%)", abs((V0 - s.val().Volume()) - Vf) / Vf < 5e-3, (round(V0 - s.val().Volume()), round(Vf)))
ok("도구 입체 남김(트리 미리보기용)", f["id"] in tools)
ok("작업 이름 「다중 단면 제거.1」", f["name"] == "다중 단면 제거.1", f["name"])
# ② 단면 셋(원 → 사각 → 원) 매끈 이음 — 호퍼처럼 모양이 바뀜
p2, f2 = part(third=(45.0, rect_sk(30, 20)))
s2, err2, _ = M.rebuild(p2)
ok("단면 셋(원 · 사각 · 원) 매끈 이음", not err2 and s2.val().isValid() and s2.val().Volume() < V0 - 1000, err2 or round(V0 - s2.val().Volume()))
# ③ 위가 몸체 밖으로 뚫림(z1 = 95 > 80) → 위가 열린 용기 속
p3, f3 = part(z1=95.0, ruled=1.0)
s3, err3, _ = M.rebuild(p3)
top = max(s3.val().Faces(), key=lambda q: q.Center().z)
ok("위로 뚫리면 윗면에 구멍(윗면 넓이 < 6400)", not err3 and top.Area() < 6400 - 100, round(top.Area()))
# ④ 단면이 몸체 밖 → 오류 글
p4, f4 = part(z0=120.0, z1=150.0)
_, err4, _ = M.rebuild(p4)
ok("몸체 밖 단면 → 「파낸 곳이 없습니다」", "파낸 곳" in err4.get(f4["id"], ""), err4)
# ⑤ 단면 하나 → 오류
p5, f5 = part(); f5["params"]["sections"] = f5["params"]["sections"][:1]
_, err5, _ = M.rebuild(p5)
ok("단면 하나 → 오류", "2개 이상" in err5.get(f5["id"], ""), err5)
# ⑥ 값 고치기(아래 단면 반지름 12 → 20)로 다시 계산
p6, f6 = part(ruled=1.0); sk = next(x for x in p6["features"] if x["id"] == f6["params"]["sections"][0]); sk["params"]["sk"]["circles"][0][1] = 20.0
s6, err6, _ = M.rebuild(p6); Vf6 = math.pi * 70 / 3 * (20 ** 2 + 20 * 30 + 30 ** 2)
ok("단면 스케치를 고치면 따라 바뀜", not err6 and abs((V0 - s6.val().Volume()) - Vf6) / Vf6 < 5e-3, (round(V0 - s6.val().Volume()), round(Vf6)))
# ⑦ 로프트(더하기)는 그대로
p7 = M.new_part("x"); M.new_feature(p7, "pad", profile="rect", w=20.0, h=20.0, depth=5.0)
d = M.new_feature(p7, "datum", base="XY", offset=10.0); a = M.new_feature(p7, "sketch", plane="XY", sk=circle_sk(5)); b = M.new_feature(p7, "sketch", plane=d["id"], sk=circle_sk(5))
M.new_feature(p7, "loft", sections=[a["id"], b["id"]], ruled=1.0)
s7, err7, _ = M.rebuild(p7)
ok("보통 로프트는 그대로 더하기", not err7 and s7.val().Volume() > 20 * 20 * 5, err7)
print("FAIL", bad) if bad else print("ALL OK")
sys.exit(1 if bad else 0)
