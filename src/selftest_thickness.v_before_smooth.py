# 살두께 분석 시험(박철중 2026-12-10)
import sys, os, time; sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_thickness as T
ok = fail = 0
def check(name, cond, extra=""):
    global ok, fail
    if cond: ok += 1; print("통과", name, extra)
    else: fail += 1; print("실패", name, extra)
# 1) 판 2 mm — 넓은 면 살두께 2
plate = cq.Workplane().box(60, 40, 2).val()
r = T.analyze(plate, tmin=1.0, tmax=4.0, tol=0.5)
cen = r["pts"][r["tris"]].mean(1); big = r["t"][np.abs(cen[:, 2]) > 0.99]
check("1 판 2 mm — 윗면 · 아랫면 살두께 2.000", np.nanmax(np.abs(big - 2)) < 1e-3, f"{np.nanmin(big):.4f}~{np.nanmax(big):.4f}")
check("2 판 — 얇은 곳 · 두꺼운 곳 없음", not r["thin"] and not r["thick"], T.report_text(r).splitlines()[1])
# 2) 상자 껍질(두께 2) 한쪽 벽만 0.6 mm로 깎고 바닥 보스 6 mm 덩어리
box = cq.Workplane().box(40, 30, 20).faces(">Z").shell(-2)
box = box.cut(cq.Workplane().box(10, 1.4, 10).translate((0, -14.3, 0)))           # -Y 벽 가운데를 1.4 깎음 → 0.6
box = box.union(cq.Workplane().box(8, 8, 6).translate((10, 0, -10 + 2 + 3)))     # 바닥 위 덩어리(바닥 2 + 6 = 8 mm)
S = box.val()
t0 = time.time(); r = T.analyze(S, tmin=1.0, tmax=4.0, tol=0.3); dt = time.time() - t0
check("3 상자 껍질 — 기본 벽 2 mm 가 가장 많음", abs(np.nanmedian(r["t"][~np.isnan(r["t"])]) - 2) < 0.05, f"가운데값 {np.nanmedian(r['t']):.3f} · 점 {len(r['t'])} · {dt:.1f}s")
thin = r["thin"]
check("4 깎은 벽 → 얇은 곳 목록 1번 0.6 mm · 자리 (0,-14.x,0) 둘레", thin and abs(thin[0]["t"] - 0.6) < 0.02 and abs(thin[0]["center"][0]) < 3 and abs(thin[0]["center"][1] + 13.3) < 1, str([(g["t"], g["center"]) for g in thin[:3]]))
thick = r["thick"]
check("5 덩어리 → 두꺼운 곳 목록(8 mm 안팎) · 자리 x≈10", thick and thick[0]["t"] > 6 and abs(thick[0]["center"][0] - 10) < 4, str([(g["t"], g["center"]) for g in thick[:3]]))
check("6 자리 넓이 — 얇은 곳 넓이 ≈ 깎은 넓이(10×10 양쪽 근처)", thin and 50 < thin[0]["area"] < 260, f"{thin[0]['area'] if thin else None}")
c = T.colors(r["t"], 1.0, 4.0)
check("7 색 — 얇은 곳 빨강 · 두꺼운 곳 파랑 · 보통 초록 둘레", (c[thin[0]["idx"]] == [215, 40, 40]).all() and (c[thick[0]["idx"]] == [40, 60, 200]).all(), "")
txt = T.report_text(r)
check("8 보고 글(얇음 1 · 두꺼움 1 줄)", "얇음 1" in txt and "두꺼움 1" in txt, txt.splitlines()[0])
# 3) 원통 관 두께 1.5
tube = cq.Workplane().circle(10).circle(8.5).extrude(30).val()
r = T.analyze(tube, tmin=1.0, tmax=4.0, tol=0.2)
cen = r["pts"][r["tris"]].mean(1); rad = np.hypot(cen[:, 0], cen[:, 1]); side = r["t"][(cen[:, 2] > 3) & (cen[:, 2] < 27) & ((np.abs(rad - 10) < 0.2) | (np.abs(rad - 8.5) < 0.2))]
check("9 관 두께 1.5 — 옆면 1.5 ± 0.05", np.nanmax(np.abs(side - 1.5)) < 0.05, f"{np.nanmin(side):.3f}~{np.nanmax(side):.3f}")
print(f"\n합계 {ok}/{ok + fail}")
