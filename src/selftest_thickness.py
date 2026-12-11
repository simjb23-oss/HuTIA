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
# 4) 회색 띠(모서리) 가장자리 — 표본 3천 곳만 재도 전부 잰 것과 같은 경계(톱니 없음, 곽두팔 msg_e560dc60 2026-12-11)
S = cq.Workplane().box(60, 40, 30).faces(">Z").shell(-2).val()
ra = T.analyze(S, 2.5, 3.0, tol=0.2, nmax=3000); rb = T.analyze(S, 2.5, 3.0, tol=0.2, nmax=10**9)
ga, gb = np.isnan(ra["t"]), np.isnan(rb["t"])
Ga, Gb = T._areas(ra["pts"], ra["tris"])[ga].sum(), T._areas(rb["pts"], rb["tris"])[gb].sum()
agree = 100 * (1 - abs(Ga - Gb) / max(Gb, 1e-9))
check("10 표본 재기 = 전부 재기(회색 띠 넓이 99% 넘게 같음)", agree > 99.0, f"{agree:.2f}% ({Ga:.1f} / {Gb:.1f} mm²)")
# 바닥 쪽 회색 띠 위 가장자리(바깥 옆면 −Y, z 아래쪽) 높이가 고른지 — 경계 삼각형 높이 들쭉날쭉이 재는 간격 h 의 1/5 아래
cen = ra["pts"][ra["tris"]].mean(1); side = (np.abs(cen[:, 1] + 20) < 1e-3) & (np.abs(cen[:, 0]) < 25) & (cen[:, 2] < -5)
xs = np.round(cen[side, 0]); top = {}
for x, z, g in zip(xs, cen[side, 2], ga[side]):
    if g: top[x] = max(top.get(x, -99), z)
zz = np.array(list(top.values()))
check("10b 바닥 회색 띠 가장자리 높이 고름(들쭉날쭉 < h/5)", len(zz) > 10 and np.ptp(zz) < ra["h"] / 5, f"폭 {np.ptp(zz):.3f} mm · h {ra['h']:.2f}")
Mi = T._incidence(ra["pts"], ra["tris"]); nb = (Mi @ (Mi.T @ ga.astype(float))) - 3 * ga   # 꼭짓점을 같이 쓰는 회색 이웃 수(제 것 빼고)
teeth = int((ga & (nb < 3)).sum())
check("11 회색 외톨이 이빨(이웃 회색 3개 미만) 0개", teeth == 0, f"{teeth}개 · 회색 {ra['edge_pct']}%")
print(f"\n합계 {ok}/{ok + fail}")
