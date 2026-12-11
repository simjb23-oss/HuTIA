# hutia_juicer_rotor 자체 시험 — python selftest_juicer_rotor.py [--src <hu-cad 의 src>]   (또는 환경 변수 HUTIA_SRC)
# 화면 없음(틀 · 식 · 만들기 · 한 바퀴 운동). 3~4분.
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
sys.path.insert(0, os.path.abspath(src)); sys.path.insert(0, HERE)
import hutia_model as M, hutia_library as L, hutia_juicer_rotor as R

ok = []
def check(n, c, d=""):
    ok.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f" - {d}" if d else ""), flush=True)

names = [t["name"] for t in L.list()]
check("틀 3개 등록(회전부 · 스크류 · 스트레이너)", all(n in names for n in ("원액기 회전부", "원액기 스크류", "원액기 스트레이너")))
check("별칭 「스크류 몸통」 → 원액기 스크류", L.get("스크류 몸통")["name"] == "원액기 스크류")
bad = [r[0] for r in R.rules() if not r[3]]
check("기본값 설계 규칙 모두 통과", not bad, "; ".join(bad))
bad2 = [r[0] for r in R.rules(t_root=11.0) if not r[3]]
check("날 두께×날 수 ≥ 피치 를 잡아냄(t_root 11)", any("날끼리" in b for b in bad2), "; ".join(bad2))
g = R.gaps()
check("높이마다 틈 = gap 2.0(날이 줄면 리브도 같이 줄어듦)", all(abs(r[3] - 2.0) < 1e-6 for r in g) and g[0][1] - g[-1][1] > 1.9,
      f"날 {g[0][1]}→{g[-1][1]}")
try:
    L.values("원액기 회전부", bot_gap=0.0)
    check("바닥 틈 0 은 범위 밖(스크류 끝 틈 0 막음)", False)
except ValueError as e:
    check("바닥 틈 0 은 범위 밖(스크류 끝 틈 0 막음)", True, str(e)[:40])

t = time.time()
doc = L.make("원액기 회전부")
built, env, pe, me = M.rebuild_doc(doc)
errs = {p["name"]: b[1] for p, b in zip(doc["parts"], built) if b[1]}
check("회전부 만들기 오류 없음(부품 3개)", not errs and len(built) == 3 and not pe, f"{errs or pe} · {time.time() - t:.1f}초")
S = {p["name"]: b[0].val() for p, b in zip(doc["parts"], built)}
check("세 부품 모두 OCC 검사 통과", all(s.isValid() for s in S.values()))
bb = S["스크류"].BoundingBox()
check("스크류 지름 82 · 바닥 1.5 · 높이 119", abs(bb.xlen - 82) < 0.1 and abs(bb.zmin - 1.5) < 1e-3 and abs(bb.zlen - 119) < 0.05,
      f"{bb.xlen:.2f} · {bb.zmin:.2f} · {bb.zlen:.2f}")
sb = S["스트레이너"].BoundingBox()
check("스트레이너 바깥 = strainer_d(식)", abs(sb.xlen - env["strainer_d"]) < 0.1, f"{sb.xlen:.2f} vs {env['strainer_d']:.2f}")
d1 = L.make("원액기 회전부", mesh_rows=1)
v1 = M.rebuild_doc(d1)[0][1][0].val().Volume()
hole_v = 3.14159 * 0.75 ** 2 * (env["wall"] + env["rib_h"] * 0) * 2 * env["mesh_n"]   # 한 단 구멍 부피(벽만, 대략)
check("거름 구멍 단 1 → 5 면 구멍 4단만큼 부피가 줄어듦", 3 * hole_v < v1 - S["스트레이너"].Volume() < 5 * hole_v,
      f"{v1 - S['스트레이너'].Volume():.1f} mm3 (한 단 ≈ {hole_v:.1f})")

doc2 = L.make("원액기 회전부", screw_d=70)
b2, env2, _, _ = M.rebuild_doc(doc2)
sb2 = b2[1][0].val().BoundingBox()
check("스크류 날 지름 82→70 이면 스트레이너가 12 따라 줄어듦", abs((sb.xlen - sb2.xlen) - 12) < 0.1, f"{sb.xlen:.2f}→{sb2.xlen:.2f}")

res, lines, good = R.spin_check(doc, steps=12)
pm = R.pair_min(res)
w = pm.get(("스크류", "스트레이너"))
check("한 바퀴(12칸) 간섭 0 · 기준 통과", good and res["max_interf"] <= 0, " / ".join(lines[-2:]))
check("스크류↔스트레이너 가장 좁은 틈 = 바닥 틈 1.5(±0.05)", w and abs(w["gap"] - 1.5) < 0.05, str(w))
wb = pm.get(("스트레이너", "회전솔"))
check("스트레이너↔회전솔 틈 ≈ brush_gap 0.5(±0.15)", wb and abs(wb["gap"] - 0.5) < 0.15, str(wb))
check("각도 표 13줄(머리 2 + 12칸)", len(R.spin_table(res).splitlines()) == 14)

doc3 = L.make("원액기 회전부")
P = {r["name"]: r for r in doc3["params"]}
P["gap"]["expr"] = "-0.6"; P["gap"].pop("min", None)   # 일부러 날이 리브를 파고들게
res3, lines3, good3 = R.spin_check(doc3, steps=4)
check("틈을 -0.6 으로 망가뜨리면 간섭을 잡아냄", (not good3) and res3["max_interf"] > 0, lines3[1])

print(f"{sum(ok)}/{len(ok)}"); sys.exit(0 if all(ok) else 1)
