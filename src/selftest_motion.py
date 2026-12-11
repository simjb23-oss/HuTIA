# 기구 운동 자가시험(박철중) — 착즙기 4부품 + 회전솔, 모터 한 바퀴: 간섭 0 · 가장 좁은 틈 · 일부러 부딪히게 하면 잡는지
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_motion as MO
import hutia_library as L

bad = 0
def ok(name, cond, note=""):
    global bad
    bad += 0 if cond else 1
    print(("OK  " if cond else "FAIL"), name, note, flush=True)

# 회전솔 틀: 솔 · 솔대가 고리 안쪽 제자리(뒤집히지 않음)
d = L.make("회전솔"); b, env, _, _ = M.rebuild_doc(d); t = b[0][2]; p = d["parts"][0]
bx = lambda n: t[next(f["id"] for f in p["features"] if f["name"] == n)].val().BoundingBox()
r_out = env["brush_d"] / 2
ok("회전솔 틀: 솔대는 고리 폭 안(바깥 r - 고리 폭 ~ 바깥 r)", abs(bx("솔대").xmin - (r_out - env["ring_w"])) < 1e-6 and abs(bx("솔대").xmax - r_out) < 1e-6,
   f"{bx('솔대').xmin:.2f}~{bx('솔대').xmax:.2f}")
ok("회전솔 틀: 솔 끝 = 바깥 r - 고리 폭 - 솔 길이", abs(bx("솔").xmin - (r_out - env["ring_w"] - env["wiper_l"])) < 1e-6, f"{bx('솔').xmin:.2f}")

doc = MO.juicer_with_brush(); built, env, pe, me = M.rebuild_doc(doc)
ok("착즙기 + 회전솔 만들기 오류 없음", not any(x[1] for x in built) and not pe and not me)
t0 = time.time()
res = MO.study(doc, built, MO.JUICER_DRIVERS, steps=24)
for line in MO.summary(res):
    print("   ", line)
ok("한 바퀴(24칸) 간섭 0", res["max_interf"] == 0 and not res["hits"])
g = res["min_gap"]
ok("가장 좁은 틈 = 솔 끝 ~ 스트레이너 0.5mm(±0.02)", abs(g["gap"] - 0.5) <= 0.02 and {g["a"], g["b"]} == {"스트레이너", "회전솔"}, str(g))
ok("스크류는 스트레이너 바닥에 앉음(맞닿음, 파고듦 없음)", ("스트레이너", "스크류") in res["contacts"])
rows0 = {(r["a"], r["b"]): r for r in res["frames"][0]["pairs"]}
ok("회전솔 고리 ~ 드럼 바닥 0.5 · 스크류 ~ 회전솔 4.5", abs(rows0[("드럼", "회전솔")]["gap"] - 0.5) <= 0.02 and abs(rows0[("스크류", "회전솔")]["gap"] - 4.5) <= 0.02,
   f"{rows0[('드럼', '회전솔')]['gap']} · {rows0[('스크류', '회전솔')]['gap']}")
ok("2분 안", res["time_s"] < 120, f"{res['time_s']}초")

# 일부러 부딪히게: 회전솔 지름 56(솔 끝이 스트레이너를 0.5 파고듦)
P = {r["name"]: r for r in doc["params"]}; P["brush_d"]["expr"] = "56"
built, _, _, _ = M.rebuild_doc(doc)
r2 = MO.study(doc, built, MO.JUICER_DRIVERS, steps=6)
ok("솔이 스트레이너를 파고들면 간섭으로 잡음", r2["max_interf"] > 1 and ("스트레이너", "회전솔") in r2["hits"], f"{r2['max_interf']} mm³ · {r2['hits']}")
ok("부딪힌 짝은 가장 좁은 틈에서 뺌", r2["min_gap"]["a"] is None or {r2["min_gap"]["a"], r2["min_gap"]["b"]} != {"스트레이너", "회전솔"}, str(r2["min_gap"]))

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
