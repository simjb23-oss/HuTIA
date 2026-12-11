"""hutia_jar_mold 자체 시험 — 세 크기 용기가 4 쪽 금형으로 빠지고, 일부러 망친 모양은 잡아내는지."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M, hutia_library as L, hutia_blender_jar as J, hutia_jar_mold as JM
J.install()
R = []
def ok(n, c, i=""):
    R.append(bool(c)); print(("통과 " if c else "실패 ") + n + (f" — {i}" if i else ""), flush=True)

def jar(cap, doc_over=None, **over):
    d = L.make("믹서기 용기", 용량=cap)
    for r in d["params"]:   # 문서 파라미터 식 바꾸기(검사도 이 값을 읽는다)
        if doc_over and r["name"] in doc_over:
            r["expr"] = doc_over[r["name"]]
    env = M.eval_params(d)[0]
    f = d["parts"][0]["features"][0]; f["params"].update(over)
    s, e, _ = M.rebuild(d["parts"][0], env=env)
    return s, env, e

for cap in (0.6, 1.0, 1.5):
    t = time.time(); s, env, e = jar(cap)
    rep = JM.check(s, env)
    w = rep["wall"]
    ok(f"① {cap}L 금형 검사 통과(두께 · 구배 · 언더컷 · 분할선)", rep["ok"] and rep["parting"]["length"] > 0,
       f"두께 {w['min']:.2f}~{w['max']:.2f} · 구배 {rep['taper_deg']:.1f}° · 분할선 {rep['parting']['length']:.0f}mm · {time.time()-t:.0f}s {rep['issues'][:2]}")
    if cap == 1.5:
        md = JM.report_md("1.5L 용기", rep)
        open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "report_jar_mold_1.5L.md"), "w", encoding="utf-8").write(md)

s, env, e = jar(1.0, rib_draft=0.0)
rep = JM.check(s, env)
ok("② 리브 구배 0° 면 코어 구배 부족으로 잡음", any("코어 구배 부족" in x for x in rep["issues"]), str(rep["issues"][:1]))
s, env, e = jar(1.0, {"top_a": "bot_a"})   # 기울기 0 → 몸통 벽이 곧음
rep = JM.check(s, env)
ok("③ 몸통 기울기 0 이면 잡음", any("코어 구배 부족" in x for x in rep["issues"]), f"구배 {rep['taper_deg']:.2f}°")
import cadquery as cq
narrow = cq.Solid.makeCone(40, 30, 100)   # 위가 좁은 속 모양 → 코어가 위로 안 빠짐
wide = cq.Solid.makeCone(30, 40, 100)     # 위가 넓은 속 모양 → 빠짐
nn, nw = len(JM.core_undercuts(narrow)), len(JM.core_undercuts(wide))
ok("④ 코어 언더컷 — 위가 좁은 속은 잡고 넓은 속은 통과", nn > 0 and nw == 0, f"좁음 {nn} · 넓음 {nw}")
print(f"\n결과 {sum(R)}/{len(R)}"); sys.exit(0 if all(R) else 1)
