# 칼날 회전 기구학 자체 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_model 을, PYTHONPATH 에서 hutia_blender_jar(김춘배)를 찾는다
import math, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand); break
import numpy as np  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_library as L  # noqa: E402
import hutia_kin as K  # noqa: E402
import hutia_blender_parts as B  # noqa: E402
import hutia_blender_motion as BM  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


t0 = time.time()
BM.install(); BM.install()
d = L.make("믹서기 칼날 세트")
js = K.kin(d)["joints"]
ok("틀로 만들면 조인트 「칼날 회전」 하나 + 법칙 360·t", len(js) == 1 and js[0]["name"] == "칼날 회전" and js[0]["type"] == "revolute"
   and K.kin(d)["laws"].get(js[0]["id"]) == "360*1*t", (js, K.kin(d).get("laws")))
ok("같이 도는 부품 = 칼날 · 칼날 축 · 아래 커플링(하우징 · 베어링 · O-링은 섬)", set(K.moving_parts(d)) == {"칼날", "칼날 축", "아래 커플링"}, K.moving_parts(d))
BM.add_blade_motion(d)
ok("두 번 넣어도 조인트 하나", len(K.kin(d)["joints"]) == 1)

r = BM.spin(d, steps=12)
F = r["frames"]
ok("한 바퀴 12칸 · 마지막 각 360°", len(F) == 13 and abs(F[-1]["angle"] - 360) < 1e-9 and abs(F[3]["angle"] - 90) < 1e-9, [round(f["angle"]) for f in F])
T = F[3]["T"]["칼날"]
p = T @ np.array([40.0, 0, 0, 1])
ok("90° 칸에서 칼날 끝 (40,0) → (0,40)", np.allclose(p[:3], (0, 40, 0), atol=1e-9), p[:3])
ok("하우징은 안 움직임", "베어링 하우징" not in F[3]["T"])
ok("칼날 세트만 돌릴 때 새 간섭 0칸", r["hit_frames"] == 0 and r["stop"] is None, [f["hits"] for f in F if f["hits"]][:2])

fd = os.path.join(tempfile.gettempdir(), "hutia_blade_motion.hutia")
M.save(d, fd); d2 = M.load(fd)
ok("저장 · 읽기 뒤에도 조인트 · 법칙 그대로", BM.blade_joint(d2) is not None and K.kin(d2)["laws"] == K.kin(d)["laws"])

try:
    import hutia_blender_jar as J
    J.install()
    j15 = L.make("믹서기 용기", 용량=1.5)
    dj = BM.with_jar(d, j15)
    ok("용기 합치기: 부품 7 + 용기 1 · 용기를 하우징 솟음 6mm 자리(z 20)로", len(dj["parts"]) == 8 and dj["parts"][-1]["name"] == "용기"
       and abs(dj["parts"][-1]["placement"]["z"] - 20) < 1e-9, [p["name"] for p in dj["parts"]])
    r = BM.spin(dj, steps=12)
    ok("1.5L 용기 안에서 한 바퀴: 새 간섭 0칸 · 틈 통과(옆 ≥ 3 · 바닥 ≥ 1.5)", r["hit_frames"] == 0 and r["gap"]["ok"],
       (r["hit_frames"], r["gap"]["msg"], round(r["gap"]["side"], 2), round(r["gap"]["bottom"], 2)))
    j06 = L.make("믹서기 용기", 용량=0.6)
    r = BM.spin(BM.with_jar(d, j06), steps=12)
    who = {tuple(sorted(h[:2])) for f in r["frames"] for h in f["hits"]} | set(r["home_hits"])
    ok("0.6L 용기 + 날 r40: 칼날 ↔ 용기 겹침이 잡힘(처음 자리부터) · 틈 불통과 · ok=False", ("용기", "칼날") in who and not r["gap"]["ok"] and not r["ok"],
       (r["hit_frames"], r["home_hits"], r["gap"]["msg"][:40]))
    for rr in (28, 27, 26):
        g = BM.spin(BM.with_jar(L.make("믹서기 칼날 세트", blade_r=rr), j06), steps=12)
        print(f"   0.6L · 날 r{rr}: 간섭 {g['hit_frames']}칸 · 처음 겹침 {g['home_hits']} · {g['gap']['msg']} (옆 {g['gap']['side']:.2f} · 바닥 {g['gap']['bottom']:.2f})")
    ok("0.6L 용기 + 날 r26(= 바닥 반폭 − 벽 − 4, 새 규정 옆 3mm): 간섭 0 · 틈 통과 · ok", g["ok"], g["gap"]["msg"])
except ImportError:
    print("[건너뜀] hutia_blender_jar 없음 — PYTHONPATH 에 김춘배 blender_jar 폴더")

try:
    BM.add_blade_motion(L.make("믹서기 베이스")); bad = False
except ValueError:
    bad = True
ok("칼날이 없는 문서는 알림", bad)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
