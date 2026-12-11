# 기구학 계산 시험(김호철 2026-12-10) — 조인트 6종 · 기어/랙 묶음 · 사슬 · 구동 중 간섭
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import numpy as np
import hutia_model as M
import hutia_kin as K

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if str(info) else ""), flush=True)
    ok += bool(cond); bad += (not cond)


def doc_of(items):
    doc = {"parts": [], "mates": []}; built = []
    for name, wp, (x, y, z) in items:
        p = M.new_part(name); p["placement"].update(x=x, y=y, z=z); doc["parts"].append(p); built.append((wp, None))
    return doc, built


def wpt(pl, p):
    return np.array(M.to_world(pl, p))


cyl = lambda r, h: cq.Workplane("XY").circle(r).extrude(h)
doc, built = doc_of([("바닥", cq.Workplane("XY").box(300, 300, 4).translate((0, 0, -10)), (0, 0, 0)),
                     ("기어1", cyl(20, 5), (0, 0, 0)), ("기어2", cyl(10, 5), (30, 0, 0)),
                     ("랙", cq.Workplane("XY").box(60, 6, 5).translate((0, 0, 2.5)), (0, -23, 0)),
                     ("나사", cyl(4, 30), (100, 0, 0)), ("너트", cyl(8, 4).faces(">Z").workplane().hole(8), (100, 0, 10)),
                     ("팔", cq.Workplane("XY").box(40, 4, 4).translate((20, 0, 2)), (-100, 0, 0)),
                     ("손", cq.Workplane("XY").box(4, 4, 4).translate((2, 0, 2)), (-60, 0, 0)),
                     ("벽", cq.Workplane("XY").box(4, 40, 10).translate((0, 0, 5)), (-100, 45, 0))])
J1 = K.add_joint(doc, "revolute", None, "기어1", o=(0, 0, 0), d=(0, 0, 1))
J2 = K.add_joint(doc, "revolute", None, "기어2", o=(30, 0, 0), d=(0, 0, 1))
G = K.add_joint(doc, "gear", j1=J1["id"], j2=J2["id"], ratio=-2.0)
J4 = K.add_joint(doc, "prismatic", None, "랙", o=(0, -23, 0), d=(1, 0, 0))
R = K.add_joint(doc, "rack", j1=J1["id"], j2=J4["id"], r=20.0)
S = K.add_joint(doc, "screw", None, "너트", o=(100, 0, 0), d=(0, 0, 1), pitch=2.0)
C = K.add_joint(doc, "cylindrical", None, "팔", o=(-100, 0, 0), d=(0, 0, 1))
H = K.add_joint(doc, "revolute", "팔", "손", o=(-60, 0, 0), d=(0, 0, 1))   # 사슬: 팔 위의 손

v = K.values(doc, {J1["id"]: 90})
check("기어: 기어1 90° → 기어2 −180°", abs(v[J2["id"]][0] + 180) < 1e-9, v[J2["id"]])
check("랙: 기어1 90° → 랙 r×π/2 = 31.416 mm", abs(v[J4["id"]][1] - 20 * math.pi / 2) < 1e-9, v[J4["id"]])
v2 = K.values(doc, {J2["id"]: -90})
check("기어 거꾸로: 기어2 −90° → 기어1 45° · 랙도", abs(v2[J1["id"]][0] - 45) < 1e-9 and abs(v2[J4["id"]][1] - 20 * math.pi / 4) < 1e-9, (v2[J1["id"]], v2[J4["id"]]))
P = K.pose(doc, {J1["id"]: 90}); idx = {p["name"]: i for i, p in enumerate(doc["parts"])}
pg2 = P[idx["기어2"]]
check("기어2 자리: 자기 축 둘레(30,0) 그대로 · 돎 −180°", abs(pg2["x"] - 30) < 1e-6 and abs(pg2["y"]) < 1e-6 and abs(((pg2["rz"] + 180) % 360) - 0) < 1e-6 or abs(pg2["rz"] - 180) < 1e-6, pg2)
pr = P[idx["랙"]]
check("랙 자리 x = 31.416", abs(pr["x"] - 31.41592653589793) < 1e-6 and abs(pr["y"] + 23) < 1e-9 and not pr.get("rz"), pr)
Pn = K.pose(doc, {S["id"]: 720})[idx["너트"]]
check("나사: 720° → 축 따라 4 mm(피치 2)", abs(Pn["z"] - 14) < 1e-9 and abs(Pn["x"] - 100) < 1e-9, Pn)
Pc = K.pose(doc, {C["id"]: (90, 5)})
check("원통: 90° + 5 mm(값 둘)", abs(Pc[idx["팔"]]["z"] - 5) < 1e-9 and abs(Pc[idx["팔"]]["rz"] - 90) < 1e-6, Pc[idx["팔"]])
Ph = K.pose(doc, {C["id"]: (90, 0), H["id"]: 90})
tip = wpt(Ph[idx["손"]], (2, 0, 2))
check("사슬: 팔 90° 위에 손 90° — 손 끝은 팔 끝(−100,40)을 지나 돌아 (−102, 40)", np.allclose(tip, (-102, 40, 2), atol=1e-6), tip)
check("움직이는 부품 목록", K.moving_parts(doc) == {"기어1", "기어2", "랙", "너트", "팔", "손"})
# 구동 중 간섭: 팔을 돌리면 90° 근처에서 벽(−100, 25~65)에 부딪힌다 · 처음 자리 겹침(나사 ↔ 너트 끼움 없음)은 빼고
fr = K.simulate(doc, built, C["id"], 0, 90, steps=6)
first = next((f["v"] for f in fr if any("벽" in h[:2] for h in f["hits"])), None)
check("구동 중 간섭: 팔 0→90° 에서 벽과 부딪힌 칸이 나옴(처음은 없음)", first is not None and not fr[0]["hits"], [(f["v"], f["hits"]) for f in fr])
check("부딪힌 곳 깊이 > 0.1 mm", first is not None and all(h[2] > 0.1 for f in fr for h in f["hits"]))
fr2 = K.simulate(doc, built, S["id"], 0, 360, steps=4)
check("나사 돌리기: 너트는 나사와 같은 축 구멍이라 새 간섭 없음", all(not f["hits"] for f in fr2), [f["hits"] for f in fr2])
# 따라 움직일 부품(구속 사슬)
d2 = {"parts": [M.new_part(n) for n in ("몸", "축", "판", "핀", "덮개", "통")], "mates": [
    {"type": "fix", "base": None, "move": "몸"}, {"type": "coaxial", "base": "몸", "move": "축"},
    {"type": "coaxial", "base": "축", "move": "판"}, {"type": "contact", "base": "축", "move": "판"},
    {"type": "coaxial", "base": "판", "move": "핀"}, {"type": "contact", "base": "판", "move": "덮개"},
    {"type": "center", "base": "축", "move": "통"}, {"type": "coaxial", "base": "몸", "move": "통"}]}
check("follow: 끼움으로 매달린 판 · 핀만(얹힌 덮개 · 몸에 끼운 통은 아님)", K.followers(d2, "축") == ["판", "핀"], K.followers(d2, "축"))
print(f"결과: {ok}개 통과 · {bad}개 실패", flush=True)
sys.exit(1 if bad else 0)
