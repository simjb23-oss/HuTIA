# 가공(CAM) 1차 자체 시험 — 곽두팔. 쓰는 법: engine\venv\Scripts\python.exe -I -X utf8 src\selftest_cam.py [결과 폴더]
import sys, os, re, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_cam as C

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "hutia_cam")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(name, cond, note=""):
    global bad
    bad += not cond
    print(("OK   " if cond else "FAIL ") + name + ("  " + str(note) if note != "" else ""), flush=True)


t0 = time.time()
# 시험 부품: 100×60×20 상자 · 위에서 40×20 깊이 8 포켓(모서리 R5) · 지름 6 관통 구멍 4개
blk = (cq.Workplane().box(100, 60, 20, centered=(True, True, False))
       .faces(">Z").workplane().rect(40, 20).cutBlind(-8)
       .faces(">Z").workplane().rect(80, 40, forConstruction=True).vertices().hole(6))
blk = blk.edges("|Z").edges(cq.selectors.BoxSelector((-21, -11, 0), (21, 11, 21))).fillet(5)
V = blk.val()

# 1 윤곽: 공구 6 → 바깥선이 정확히 3 만큼 떨어짐
con = C.contour(blk, tool_d=6, step_down=5)
ok("윤곽 · 깊이 20 을 5 씩 4 단", len(con["passes"]) == 4, len(con["passes"]))
P = np.asarray(con["passes"][-1])
dx = P[:, 0].max() - P[:, 0].min(); dy = P[:, 1].max() - P[:, 1].min()
ok("윤곽 · 공구 반지름만큼 밖(폭 100+6 · 106, 60+6)", abs(dx - 106) < 0.05 and abs(dy - 66) < 0.05, f"{dx:.3f} × {dy:.3f}")
ok("윤곽 · 마지막 단 = 바닥 z 0", abs(P[:, 2].min()) < 1e-9, P[:, 2].min())

# 2 포켓: 바닥 z 12, 공구 6 — 벽을 파먹지 않고 바닥을 다 깎음
poc = C.pocket(blk, tool_d=6, z_bottom=12, step_down=4)
zs = sorted({round(p[2], 6) for ps in poc["passes"] for p in ps})
ok("포켓 · 깊이 8 을 4 씩 2 단(16, 12)", zs == [12.0, 16.0], zs)
Q = np.asarray([p for ps in poc["passes"] for p in ps])
ok("포켓 · 공구 중심이 벽에서 3 안쪽(|x| ≤ 17, |y| ≤ 7)", np.abs(Q[:, 0]).max() <= 17.01 and np.abs(Q[:, 1]).max() <= 7.01,
   f"|x| {np.abs(Q[:, 0]).max():.3f} · |y| {np.abs(Q[:, 1]).max():.3f}")
ok("포켓 · 지름 6 구멍은 공구(6)보다 크지 않아 건너뜀", all(abs(p[0]) < 21 and abs(p[1]) < 11 for p in Q))

# 3 드릴: 구멍 4개 · 자리 · 지름 · 깊이
dr = C.drill(blk)
hs = dr["holes"]
ok("드릴 · 구멍 4개 찾음", len(hs) == 4, len(hs))
ok("드릴 · 자리 (±40, ±20) · 지름 6", sorted((h["x"], h["y"]) for h in hs) == [(-40, -20), (-40, 20), (40, -20), (40, 20)] and all(h["d"] == 6 for h in hs),
   [(h["x"], h["y"], h["d"]) for h in hs])
ok("드릴 · 관통 깊이 0~20", all(abs(h["z_bottom"]) < 1e-6 and abs(h["z_top"] - 20) < 1e-6 for h in hs))
ok("드릴 · 포켓 모서리 R5(바깥 볼록 아닌 오목) 는 구멍으로 안 봄", all(h["d"] == 6 for h in hs))

# 4 점검: 파먹음 0 · 안 깎인 곳 0
ops = [con, poc, dr]
rep = C.verify(blk, ops)
ok("점검 · 공구가 부품을 파먹지 않음", rep["gouge"] < 0.01, rep)
ok("점검 · 포켓 바닥을 다 깎음", rep["uncut"] < 0.005, rep)
# 일부러 틀린 경로: 윤곽을 1 안쪽으로 → 파먹음이 잡혀야 함
badp = {"type": "contour", "tool_d": 6, "passes": [[(x * 52 / 53, y * 32 / 33, z) for x, y, z in con["passes"][-1]]], "z_bottom": 0}
rb = C.verify(blk, [badp])
ok("점검 · 1 안쪽으로 민 윤곽은 파먹음으로 잡힘", rb["gouge"] > 0.5, rb)
# stepover 를 공구보다 크게(1.2) → 안 깎인 곳이 잡혀야 함
loose = C.pocket(blk, tool_d=6, z_bottom=12, step_down=8, stepover=1.2)
rl = C.verify(blk, [loose])
ok("점검 · 너무 넓은 stepover 는 안 깎인 곳으로 잡힘", rl["uncut"] > 0.01, rl)

# 5 G코드
g = C.gcode(ops, rpm=8000, feed=800)
path = os.path.join(OUT, "block.nc"); open(path, "w", encoding="ascii").write(g)
ok("G코드 · 머리 · 끝(G21 G90 · M30 · %)", g.startswith("%\nO0001") and "G21 G90" in g and g.rstrip().endswith("%") and "M30" in g)
ok("G코드 · 공구 3번(윤곽 · 포켓 · 드릴 6)", re.findall(r"T(\d+) M06", g) == ["1", "2", "3"], re.findall(r"T(\d+) M06", g))
ok("G코드 · 드릴 G81 하나 + 이어진 구멍 3", g.count("G81") == 1 and g.splitlines().count("G80") == 1)
zcut = [float(m) for m in re.findall(r"G01 Z(-?[\d.]+)", g)]
ok("G코드 · 자르는 높이가 모두 0 이상(바닥 아래로 안 내려감)", min(zcut) >= -1e-9, min(zcut))
ok("G코드 · ASCII 만(기계에 그대로 넣음)", all(ord(c) < 128 for c in g))
st = C.stats(ops)
ok("자르는 길이 · 시간 어림", st["cut_mm"] > 4 * 2 * (106 + 66) * 0.95 and st["time_min"] > 0, st)

# 6 실제 부품: 착즙기 드럼(바닥 배수 구멍 6개)
try:
    import hutia_model as M
    p = M.new_part("드럼")
    M.new_feature(p, "pad", profile="circle", d=110.0, depth=120.0)
    M.new_feature(p, "shell", t=3.0, open=">Z")
    M.new_feature(p, "pattern", d=4.0, r=40.0, n=6.0)
    s, errs, _ = M.rebuild(p)
    dh = C.drill(s)["holes"]
    small = [h for h in dh if abs(h["d"] - 4) < 1e-6]
    ok("드럼 · 배수 구멍 Ø4 6개를 드릴로 찾음", len(small) == 6 and all(abs(math.hypot(h["x"], h["y"]) - 40) < 0.01 for h in small) if (math := __import__("math")) else False,
       [(round(h["x"], 1), round(h["y"], 1), h["d"]) for h in dh])
    dc = C.contour(s, tool_d=10, step_down=30)
    Pd = np.asarray(dc["passes"][0])
    rr = np.hypot(Pd[:, 0], Pd[:, 1])
    ok("드럼 · 윤곽 반지름 = 55 + 5", abs(rr.min() - 60) < 0.05 and abs(rr.max() - 60) < 0.05, f"{rr.min():.3f}~{rr.max():.3f}")
    open(os.path.join(OUT, "drum.nc"), "w", encoding="ascii").write(C.gcode([dc, C.drill(s)]))
except Exception as e:
    ok("드럼 시험", False, f"{type(e).__name__}: {e}")

print(f"\n결과: {'모두 통과' if not bad else f'실패 {bad}개'} · {time.time() - t0:.0f}초 · {OUT}")
sys.exit(1 if bad else 0)
