# 가공(CAM) 보강 자체 시험 — hutia_cam_more. 쓰는 법: engine\venv\Scripts\python.exe -X utf8 src\selftest_cam_more.py [결과 폴더]
#   마지막에 예제(원액기 바닥판: 포켓 + 섬 + 구멍 4) G코드 · 경로 PNG 를 결과 폴더(기본 out\cam_more)에.
import sys, os, re, time, math, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_cam_more as M

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "out", "cam_more")
os.makedirs(OUT, exist_ok=True)
bad = 0; n_ok = 0


def ok(name, cond, note=""):
    global bad, n_ok
    bad += not cond; n_ok += bool(cond)
    print(("OK   " if cond else "FAIL ") + name + ("  " + str(note) if note != "" else ""), flush=True)


def sdf_rrect(P, w, h, R, cx=0.0, cy=0.0):
    """모서리 R 직사각형 부호 거리(안 < 0)."""
    q = np.abs(np.asarray(P)[:, :2] - [cx, cy]) - [w / 2 - R, h / 2 - R]
    return np.hypot(np.maximum(q[:, 0], 0), np.maximum(q[:, 1], 0)) + np.minimum(np.maximum(q[:, 0], q[:, 1]), 0) - R


def cuts(op, below=None):
    A = np.asarray([(x, y, z) for g, x, y, z, f in op["moves"] if g == 1])
    return A if below is None else A[A[:, 2] < below - 1e-9]


t0 = time.time()
# ── 1) 공구 · 절삭 조건 ──
c = M.cutting("EM6", "AL6061")
rpm = 1000 * 300 / (math.pi * 6); feed = rpm * 3 * 0.06
ok("절삭 조건 · EM6 알루미늄 n=1000vc/πD · F=n·z·fz", abs(c["rpm"] - rpm) < 1 and abs(c["feed"] - feed) < 1, c)
cs = M.cutting("EM6", "SUS304"); cp = M.cutting("EM6", "POM"); ca = M.cutting("EM6", "ABS")
ok("절삭 조건 · SUS304 는 알루미늄보다 느리고 · 수지는 냉각 없음", cs["rpm"] < c["rpm"] and cs["feed"] < c["feed"] and cs["ap"] < c["ap"]
   and not cp["coolant"] and not ca["coolant"] and c["coolant"], (cs, cp["coolant"]))
cd = M.cutting("DR6.6", "AL6061"); cb = M.cutting("BM6", "AL6061"); cc_ = M.cutting("CH10", "AL6061")
ok("절삭 조건 · 드릴 F=n·f_rev · 볼 · 챔퍼(유효 D/2) · 회전수 상한", abs(cd["feed"] - cd["rpm"] * 0.02 * 6.6) < 1 and cb["rpm"] > 0
   and cc_["rpm"] == min(24000, round(1000 * 300 / (math.pi * 5))) and M.cutting("EM3", "AL6061")["rpm"] <= 24000, (cd, cc_["rpm"]))
t7 = M.tool(7.0, "drill")
ok("공구 표 · 이름 · 지름으로 찾기 · 없는 지름은 새로", M.tool("EM10")["d"] == 10 and M.tool(6.6, "drill")["key"] == "DR6.6"
   and t7["kind"] == "drill" and t7["d"] == 7.0 and len(M.TOOLS) >= 12 and {t["kind"] for t in M.TOOLS.values()} == {"flat", "ball", "drill", "chamfer"})
tbl = M.cutting_table(); open(os.path.join(OUT, "cutting_table.txt"), "w", encoding="utf-8").write(tbl)

# ── 2) 포켓 ── 시험 부품: 100×60×20 상자, 위에 40×30 R5 깊이 8 포켓(z 12~20)
W, H, R, ZT, ZB = 40.0, 30.0, 5.0, 20.0, 12.0
outer = M.rounded_rect(W, H, R)
pz = M.pocket(outer, ZT, ZB, "EM6", step_down=3, strategy="zigzag", entry="helix", mat="AL6061")
A = cuts(pz, ZT)
d_in = -sdf_rrect(A, W, H, R)
ok("포켓 지그재그 · 모든 절삭점이 경계 안(벽에서 ≥ r−0.06)", d_in.min() >= 3 - 0.06, f"최소 {d_in.min():.3f}")
eb = np.abs(-sdf_rrect(np.vstack(pz["bounds"]), W, H, R) - 3)
ok("포켓 지그재그 · 벽 마무리 경로가 정확히 공구 반경 3 만큼 떨어짐(±0.06)", abs(d_in.min() - 3) < 0.06 and eb.max() < 0.06, f"최대 오차 {eb.max():.3f}")
zs = sorted({round(z, 3) for z in A[:, 2]})
ok("포켓 · 깊이 8 을 3 이하로 3 단(17.333 · 14.667 · 12)", pz["levels"] and len(pz["levels"]) == 3 and
   [round(z, 3) for z in pz["levels"]] == [17.333, 14.667, 12.0] and zs[0] == 12.0 and min(A[:, 2]) >= ZB - 1e-9, pz["levels"])
po = M.pocket(outer, ZT, ZB, "EM6", step_down=4, strategy="offset", entry="ramp")
B = cuts(po, ZT); d_o = -sdf_rrect(B, W, H, R)
ok("포켓 오프셋 · 경계 안 · 2 단 · 고리 여러 겹", d_o.min() >= 3 - 0.06 and len(po["levels"]) == 2 and po["chains"] >= 1, f"{d_o.min():.3f} · 사슬 {po['chains']}")


def max_ramp_deg(op, zt):
    """소재 윗면(zt) 아래에서 XY 가 움직이며 내려가는 G1 의 가장 큰 기울기(나선 · 경사 진입)."""
    worst = 0.0; prev = None
    for g, x, y, z, f in op["moves"]:
        if prev is not None and g == 1 and z < prev[2] - 1e-6 and prev[2] <= zt + 1e-9:
            L = math.hypot(x - prev[0], y - prev[1])
            if L > 1e-9:
                worst = max(worst, math.degrees(math.atan((prev[2] - z) / L)))
        prev = (x, y, z)
    return worst


part = (cq.Workplane().box(100, 60, 20, centered=(True, True, False))
        .cut(cq.Workplane().polyline([tuple(p) for p in outer]).close().extrude(8).translate((0, 0, 12))))
sz = M.Stock.around(part).run([pz], safe=30); so_ = M.Stock.around(part).run([po], safe=30)
pp = M.pocket(outer, ZT, ZB, "EM6", step_down=3, entry="plunge")
sp = M.Stock.around(part).run([pp], safe=30)
ok("진입 · 나선: 기울기 ≤ 3° · 시뮬에서 수직으로 소재를 먹는 곳 0", max_ramp_deg(pz, ZT) <= 3.05 and sz.plunge_hits == 0 and sz.rapid_hits == 0,
   f"{max_ramp_deg(pz, ZT):.2f}° · {sz.plunge_hits}")
ok("진입 · 경사: 기울기 ≤ 3° · 수직 먹음 0 (비교: 수직 진입은 잡힘)", max_ramp_deg(po, ZT) <= 3.05 and so_.plunge_hits == 0 and sp.plunge_hits > 0,
   f"{max_ramp_deg(po, ZT):.2f}° · {so_.plunge_hits} · 수직 {sp.plunge_hits}")
pi_ = M.pocket(M.rounded_rect(60, 40, 6), ZT, ZB, "EM6", islands=[M.circle(12)], step_down=8)
Ci = cuts(pi_, ZT)
di_isl = np.hypot(Ci[:, 0], Ci[:, 1]) - 6
ok("포켓 · 섬(Ø12) 둘레에서도 공구 반경 3 떨어짐", di_isl.min() >= 3 - 0.06 and -sdf_rrect(Ci, 60, 40, 6).min() >= 3 - 0.06, f"{di_isl.min():.3f}")

# ── 3) 윤곽 ──
po_out = M.profile(M.rounded_rect(100, 60, 0), 20, 0, "EM6", side="outside", step_down=5)
P = po_out["path"]
ok("윤곽 바깥 · 공구 반경 보정 → 경로 106 × 66 · 시계(하향)", abs(np.ptp(P[:, 0]) - 106) < 0.05 and abs(np.ptp(P[:, 1]) - 66) < 0.05
   and M._signed_area(P) < 0 and len(po_out["levels"]) == 4, f"{np.ptp(P[:, 0]):.3f}×{np.ptp(P[:, 1]):.3f} · {len(po_out['levels'])}단")
pin = M.profile(M.rounded_rect(40, 30, 5), 20, 12, "EM6", side="inside", step_down=4)
Q = pin["path"]
ok("윤곽 안쪽 · 경로 34 × 24 · 반시계 · 벽에서 3", abs(np.ptp(Q[:, 0]) - 34) < 0.05 and abs(np.ptp(Q[:, 1]) - 24) < 0.05 and M._signed_area(Q) > 0
   and abs(-sdf_rrect(Q, 40, 30, 5).min() - 3) < 0.02, f"{np.ptp(Q[:, 0]):.3f}×{np.ptp(Q[:, 1]):.3f}")
pt = M.profile(M.rounded_rect(100, 60, 0), 12, 0, "EM6", side="outside", step_down=4, tabs=4, tab_w=5, tab_h=1.5)
last = [m for m in pt["moves"] if m[0] == 1 and abs(m[3] - 0) < 1e-9 or (m[0] == 1 and abs(m[3] - 1.5) < 1e-9)]
zz = [round(m[3], 3) for m in pt["moves"] if m[0] == 1]
# 마지막 단(z 0)에서 1.5 로 올라가는 횟수 = 탭 수
ups = sum(1 for a, b in zip(zz, zz[1:]) if a == 0.0 and b == 1.5)
ok("윤곽 · 탭 4개(맨 아래 단에서 1.5 로 4번 올라감 · 위 단은 그대로)", ups == 4 and pt["levels"][-2] > 1.5, ups)
pc = M.profile(M.rounded_rect(100, 60, 0), 20, 0, "EM6", side="outside", step_down=10, comp="control")
gc = M.post([pc], safe=30)
ok("윤곽 · 기계 보정(control): 도면 윤곽 + G41 D · G40", "G41" in gc and "G40" in gc and re.search(r"G41.*D\d\d", gc) is not None
   and "X50.000" in gc, gc.count("G41"))

# ── 4) 면 가공 ──
fc = M.facing(0, 100, 0, 60, 22, 20, "FM50", step_down=2)
ys = sorted({round(m[2], 3) for m in fc["moves"] if m[0] == 1})
xs = [m[1] for m in fc["moves"] if m[0] == 1]
ok("면 가공 · 줄 간격 ≤ 0.7D · 소재 밖(r+2) 에서 시작 · 끝", max(np.diff(ys)) <= 35 + 1e-9 and min(xs) <= -27 and max(xs) >= 127 and ys[0] == 0 and ys[-1] == 60,
   f"줄 {len(ys)} · 간격 {max(np.diff(ys)):.1f}")
sf = M.Stock(0, 100, 0, 60, 0, 22).run([fc], safe=30)
ok("면 가공 · 시뮬: 윗면 전체가 z 20 으로(소재 2mm 제거)", abs(sf.h.max() - 20) < 1e-9 and abs(sf.h.min() - 20) < 1e-9 and
   abs(sf.removed() - 100 * 60 * 2) < 1, f"{sf.removed():.1f} mm³")

# ── 5) 구멍 인식 · 드릴 ──
blk = (cq.Workplane().box(100, 60, 20, centered=(True, True, False))
       .faces(">Z").workplane().rect(80, 40, forConstruction=True).vertices().hole(6.6)
       .faces(">Z").workplane().center(0, 0).hole(5, 8))
hs = M.find_holes(blk)
thr = [h for h in hs if h["through"]]; bl = [h for h in hs if not h["through"]]
ok("구멍 인식 · Ø6.6 관통 4 + Ø5 막힌 1 = 5", len(hs) == 5 and len(thr) == 4 and len(bl) == 1, [(h["x"], h["y"], h["d"]) for h in hs])
ok("구멍 인식 · 좌표 (±40, ±20) · 지름 · 깊이 = 입체와 일치", sorted((h["x"], h["y"]) for h in thr) == [(-40, -20), (-40, 20), (40, -20), (40, 20)]
   and all(abs(h["d"] - 6.6) < 1e-6 and abs(h["depth"] - 20) < 1e-6 for h in thr) and abs(bl[0]["depth"] - 8) < 1e-6 and bl[0]["d"] == 5)
d1 = M.drilling(thr, mat="AL6061")
db = M.drilling(bl, t="DR5")
ok("드릴 · 얕으면 G81(Ø5 깊이 8) · 깊이 > 3D 면 G83 펙(Ø6.6 관통 20)", db["cycle"] == "G81" and d1["cycle"] == "G83" and d1["peck"] > 0
   and all(abs(c_["z"] - (0 - (0.3 * 6.6 + 0.5))) < 1e-9 for c_ in d1["cyc"]), (db["cycle"], d1["cycle"], d1["peck"]))
db = M.drilling(bl, t="DR5")
ok("드릴 · 막힌 구멍은 바닥 깊이까지만(관통 여유 없음)", abs(db["cyc"][0]["z"] - 12) < 1e-9, db["cyc"][0]["z"])

# ── 6) 시뮬레이션 ──
area = W * H - (4 - math.pi) * R * R; vol = area * 8
st = M.Stock.around(part).run([pz], safe=30)
rv = st.removed()
ok("시뮬 · 높이맵(0.5mm) 제거 부피 ≈ 포켓 부피(5% 안)", abs(rv - vol) / vol < 0.05, f"{rv:.0f} vs {vol:.0f} mm³ ({(rv - vol) / vol * 100:+.2f}%)")
T = st.design(part)
ck = st.check(T)
ok("시뮬 · 설계와 비교: 과삭 없음 · 급속 충돌 없음 · 남은 소재 적음", ck["gouge_max"] < 0.05 and ck["rapid_hits"] == 0 and ck["remain_vol"] < 0.03 * vol, ck)
bad_op = dict(pz, moves=[(g, x + 1.0, y, z, f) for g, x, y, z, f in pz["moves"]])
ckb = M.Stock.around(part).run([bad_op], safe=30).check(T)
ok("시뮬 · 1mm 밀린 경로는 과삭으로 잡힘", ckb["gouge_max"] > 0.5, ckb)
rap = dict(pz, moves=[(0, -45, 0, 30, 0), (0, -45, 0, 10, 0), (0, 45, 0, 10, 0)])
ckr = M.Stock.around(part).run([rap], safe=30).check(T)
ok("시뮬 · 소재 속 급속(G0)은 충돌로 잡힘", ckr["rapid_hits"] > 0, ckr["rapid_hits"])

# ── 가공 시간 손계산 ──
hand = dict(pz, moves=[(0, 0, 0, 10, 0), (1, 0, 0, 0, 100), (1, 100, 0, 0, 500), (0, 100, 0, 10, 0)])
tm = M.cycle_time([hand], safe=10)
# 10/100 + 100/500 + 10/5000 + 공구 교환 6초(0.1분) = 0.402
ok("가공 시간 · 손계산 0.402 분(절삭 10/100+100/500 · 급속 10/5000 · 교환 0.1)", abs(tm["min"] - 0.402) < 1e-6, tm)
dh = M.drilling([{"x": 0, "y": 0, "d": 6, "z_top": 0, "z_bottom": -10, "through": False}], t="DR6", cycle="G83", peck=4)
dh["feed"] = 100
tm2 = M.cycle_time([dh], safe=10)
# 펙 1→−3, (급속 −2.5) −2.5→−7, (급속 −6.5) −6.5→−10 : 절삭 4+4.5+3.5=12 → 0.12 / 급속 9+4+3.5+8+7.5+11+9=52 → 0.0104 / +0.1
ok("가공 시간 · G83 펙 손계산 0.2304 분", abs(tm2["min"] - 0.2304) < 1e-6 and tm2["cut_mm"] == 12.0 and tm2["rapid_mm"] == 52.0, tm2)

# ── 7) G코드 ──
g = M.post([pz, db], safe=30, name="BLOCK")
rep = M.check_gcode(g, box=(-60, 60, -40, 40, -3, 30))
ok("G코드 · 문법(%, O번호, N 증가, 단어, 소수점, ASCII) · 좌표 범위", rep["ok"], rep["errors"][:3] or (rep["x"], rep["y"], rep["z"]))
ok("G코드 · 공구 교환 T M06 · G43 H · S M03 · M08 · G98 G81 · M30", re.findall(r"T(\d+) M06", g) == ["02", "09"] and "G43 H02 Z30.000" in g
   and re.search(r"S\d+ M03", g) and "M08" in g and "G98 G81" in g and "M30\n%" in g, re.findall(r"T(\d+) M06", g))
zl = [float(z) for z in re.findall(r"G01[^\n]*Z(-?[\d.]+)", g)]
ok("G코드 · 포켓 절삭 Z 는 바닥 12 아래로 안 감", min(zl) >= 12 - 1e-9, min(zl))
ok("G코드 · G83 에 Q", "G83" in M.post([d1], safe=30) and " Q" in M.post([d1], safe=30))

# ── 회귀: 기존 hutia_cam 시험 ──
try:
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "selftest_cam.py"), os.path.join(OUT, "_reg")], capture_output=True,
                       text=True, encoding="utf-8", timeout=240)
    ok("회귀 · selftest_cam.py(1차) 그대로 통과", r.returncode == 0, (r.stdout.strip().splitlines() or ["?"])[-1])
except Exception as e:
    ok("회귀 · selftest_cam.py", False, e)

# ── 예제: 원액기 바닥판 ── 120×90×12 알루미늄, 위 포켓 70×50 R8 깊이 5 + 가운데 축 보스 Ø20(섬) + 모서리 M6 통과 구멍 4
try:
    PW, PH, PT = 120.0, 90.0, 12.0
    pkt = M.rounded_rect(70, 50, 8); boss = M.circle(20, n=96)
    base = (cq.Workplane().box(PW, PH, PT, centered=(True, True, False))
            .cut(cq.Workplane().polyline([tuple(p) for p in pkt]).close().extrude(5).translate((0, 0, PT - 5)))
            .union(cq.Workplane().circle(10).extrude(5).translate((0, 0, PT - 5)))
            .faces(">Z").workplane().pushPoints([(50, 35), (-50, 35), (50, -35), (-50, -35)]).hole(6.6))
    holes = M.find_holes(base)
    SAFE = PT + 2 + 20
    ops = [M.facing(-PW / 2 - 2, PW / 2 + 2, -PH / 2 - 2, PH / 2 + 2, PT + 2, PT, "FM50", step_down=2),
           M.pocket(pkt, PT, PT - 5, "EM6", islands=[boss], strategy="offset", entry="helix", step_down=2.5),
           M.drilling(holes, t="CH10", order="nearest"),
           M.drilling(holes, t="DR6.6"),
           M.profile(M.rounded_rect(PW, PH, 0), PT, 0, "EM10", side="outside", step_down=4, tabs=4, tab_w=6, tab_h=1.0)]
    stock = M.Stock(-PW / 2 - 2, PW / 2 + 2, -PH / 2 - 2, PH / 2 + 2, 0, PT + 2).run(ops, SAFE)
    ckx = stock.check(stock.design(base))
    gx = M.post(ops, SAFE, name="HUROM BASE PLATE")
    rx = M.check_gcode(gx, box=(-PW / 2 - 40, PW / 2 + 40, -PH / 2 - 40, PH / 2 + 40, -3, SAFE))
    tmx = M.cycle_time(ops, SAFE)
    open(os.path.join(OUT, "base_plate.nc"), "w", encoding="ascii").write(gx)
    png = M.plot(ops, SAFE, os.path.join(OUT, "base_plate_path.png"), stock=stock,
                 outline=[M.rounded_rect(PW, PH, 0), pkt, boss] + [M.circle(6.6, h["x"], h["y"]) for h in holes], title="HUROM base plate")
    pock_vol = (70 * 50 - (4 - math.pi) * 64 - math.pi * 100) * 5
    ok("예제 · 구멍 4개 인식 · G코드 문법 OK · 과삭 0 · 급속 충돌 0 · 수직 먹음 0", len(holes) == 4 and rx["ok"] and ckx["gouge_max"] < 0.05
       and ckx["rapid_hits"] == 0 and ckx["plunge_hits"] == 0,
       (len(holes), rx["errors"][:2], ckx))
    info = (f"예제: 줄 {rx['n_lines']} · 공구 {rx['tools']} · 시간 {tmx['min']:.1f}분(절삭 {tmx['cut_mm']:.0f}mm, 급속 {tmx['rapid_mm']:.0f}mm) · "
            f"제거 {stock.removed() / 1000:.1f}cm³ · 포켓 설계 부피 {pock_vol / 1000:.2f}cm³ · 남은 소재 {ckx['remain_vol'] / 1000:.2f}cm³(탭 · 모서리) · {ckx}")
    print(info)
    open(os.path.join(OUT, "base_plate_report.txt"), "w", encoding="utf-8").write(info + "\n\n" + tbl + "\n")
except Exception as e:
    import traceback; traceback.print_exc()
    ok("예제", False, f"{type(e).__name__}: {e}")

print(f"\n결과: {n_ok}/{n_ok + bad} 통과 · {time.time() - t0:.0f}초 · {OUT}")
sys.exit(1 if bad else 0)
