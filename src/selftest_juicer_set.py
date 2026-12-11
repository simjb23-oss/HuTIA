# 원액기 세트 + 회전부 넣기 시험(김일 2026-12-11, 곽두팔 ③ · 강명식 채점 버그 C)
#   python selftest_juicer_set.py [--src <hu-cad 의 src>]   (또는 환경 변수 HUTIA_SRC)
import os, sys, time
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
src = os.environ.get("HUTIA_SRC") or os.path.join(HERE, "hu-cad", "src")
if "--src" in args:
    src = args[args.index("--src") + 1]
sys.path.insert(0, HERE); sys.path.insert(1, os.path.abspath(src))
import hutia_model as M, hutia_library as L, hutia_assembly as A
import hutia_juicer_rotor as R
R.register()

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if str(info) else ""), flush=True)
    ok += bool(cond); bad += (not cond)


def build(doc):
    env, perr = M.eval_params(doc)
    built = []
    errs = {}
    for p in doc["parts"]:
        s, e, _ = M.rebuild(p, env=env)
        built.append((s, None)); p.pop("_ctx", None)
        if e:
            errs[p["name"]] = e
    return env, built, errs, perr


doc = L.make("원액기 세트")
t0 = time.time()
res = L.insert(doc, "원액기 회전부", into_set=True)
names = {r["name"] for r in doc["params"]}
check("넣기: 부품 3개(스크류 · 스트레이너 · 회전솔)", res["parts"] == ["스크류", "스트레이너", "회전솔"], res["parts"])
check("같은 뜻 값 넷은 세트 값 하나(screw_d · screw_h · gap · cpl_sq 의 _b 없음)", not {"screw_d_b", "screw_h_b", "gap_b", "cpl_sq_b"} & names,
      sorted(n for n in names if n.endswith("_b")))
check("뜻이 다른 값은 따로(wall_b · rib_h_b · rib_t_b)", {"wall_b", "rib_h_b", "rib_t_b"} <= names)
env, built, errs, perr = build(doc)
check("모든 부품 다시 만들기 오류 없음 · 파라미터 오류 없음", not errs and not perr, (errs, perr))
check("세트 strainer_d = 실제 스트레이너 지름(회전부 식)", abs(env["strainer_d"] - 2 * (env["rin_max"] + env["wall_b"])) < 1e-9, env["strainer_d"])
check("착즙통 지름이 실제 스트레이너를 따라감(= strainer_d + 24 + 2·벽)", abs(env["bowl_d"] - (env["strainer_d"] + 24 + 2 * env["wall"])) < 1e-9, env["bowl_d"])
check("스트레이너 바닥 구멍 > 가운데 둑 바깥 지름", env["axle_hole"] > env["cpl_d"] + 2 + 2 * env["wall"], (env["axle_hole"], env["cpl_d"] + 2 + 2 * env["wall"]))
check("둑 높이 < 스크류 바닥 높이(벽 + 바닥 + 바닥 틈)", env["dam_h"] < env["wall"] + env["floor_t"] + env["bot_gap"], env["dam_h"])
bowl = next(p for p in doc["parts"] if p["name"] == "착즙통")
rot = [p for p in doc["parts"] if p["name"] in res["parts"]]
check("자리: 회전부가 착즙통 축(x · y)에 섬 — 하우징 옆 +200 아님", all(p["placement"]["x"] == bowl["placement"]["x"] and p["placement"]["y"] == bowl["placement"]["y"] for p in rot))
er = A.solve(doc, built, env)
check("높이 구속 풀기 오류 없음", not er, er)
idx = {p["name"]: i for i, p in enumerate(doc["parts"])}
zmin = lambda n: M.placed(doc["parts"][idx[n]], built[idx[n]][0]).val().BoundingBox().zmin
check("스트레이너 바닥 = 착즙통 안 바닥(z = 벽 2.5)", abs(zmin("스트레이너") - env["wall"]) < 1e-6, round(zmin("스트레이너"), 4))
check("스크류 바닥 = 스트레이너 바닥 윗면 + 바닥 틈", abs(zmin("스크류") - (env["wall"] + env["floor_t"] + env["bot_gap"])) < 1e-6, round(zmin("스크류"), 4))
check("스크류 바닥이 둑 위(0.5 띄움)", zmin("스크류") - env["dam_h"] > 0.49, round(zmin("스크류") - env["dam_h"], 3))
import hutia_asm_perf as PF
pairs = []
for a in ("스크류", "스트레이너", "회전솔"):
    dep, _ = PF.penetration(built[idx[a]][0], doc["parts"][idx[a]]["placement"], built[idx["착즙통"]][0], bowl["placement"], 0.1)
    pairs.append((a, round(dep, 3)))
check("착즙통과 회전부 세 부품 파고듦 없음(0.1mm 안)", all(d <= 0.1 for _, d in pairs), pairs)
br = M.placed(doc["parts"][idx["회전솔"]], built[idx["회전솔"]][0]).val().BoundingBox()
check("회전솔이 착즙통 안 지름 안(옆 틈 > 0)", br.xlen < env["bowl_d"] - 2 * env["wall"], (round(br.xlen, 2), env["bowl_d"] - 2 * env["wall"]))
# 스크류를 바꾸면 같이 따라옴
for r in doc["params"]:
    if r["name"] == "screw_d":
        r["expr"] = "90"
env2, built2, errs2, perr2 = build(doc)
check("스크류 지름 82 → 90: 착즙통 · 스트레이너 · 회전솔이 따라 커짐 · 오류 없음",
      not errs2 and env2["bowl_d"] - env["bowl_d"] > 7.9 and env2["strainer_d"] - env["strainer_d"] > 7.9, (env["bowl_d"], env2["bowl_d"]))
sc = built2[idx["스크류"]][0].val().BoundingBox()
check("… 스크류 날 지름도 90", abs(sc.xlen - 90) < 0.05, round(sc.xlen, 3))
# 세트가 없으면 전과 같음
d2 = L.make("원액기 하우징")
r2 = L.insert(d2, "원액기 회전부")
check("원액기 세트가 없는 문서는 전과 같음(fit 없음)", not r2.get("fit") or r2["fit"] in (None,), r2.get("fit"))
d3 = L.make("원액기 회전부")
check("회전부 혼자 만들기는 그대로", [p["name"] for p in d3["parts"]] == ["스크류", "스트레이너", "회전솔"])
# 단품 스크류만 넣어도 세트 축에 섬
d4 = L.make("원액기 세트"); r4 = L.insert(d4, "원액기 스크류", into_set=True)
env4, built4, errs4, _ = build(d4)
A.solve(d4, built4, env4)
i4 = {p["name"]: i for i, p in enumerate(d4["parts"])}
z4 = M.placed(d4["parts"][i4["스크류"]], built4[i4["스크류"]][0]).val().BoundingBox().zmin
check("단품 스크류도 착즙통 축 · 높이(기본 바닥 3 + 틈)", not errs4 and abs(z4 - (env4["wall"] + 3.0 + env4["bot_gap"])) < 1e-6, round(z4, 3))
print(f"{time.time() - t0:.1f}초")
print(f"{ok}/{ok + bad}")
sys.exit(0 if bad == 0 else 1)
