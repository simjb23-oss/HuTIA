# 휴티아 판금 보강 시험 — engine/venv/Scripts/python.exe src/selftest_sheetmetal_more.py [결과 폴더]
import sys, os, math, copy
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import hutia_sheetmetal as S
import hutia_sheetmetal_more as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "sheetmetal_more")
os.makedirs(OUT, exist_ok=True)
bad = 0; n = 0
TOL = 0.01


def ok(name, c, m=""):
    global bad, n
    n += 1
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + name, m)


def run(name, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(name, False, repr(e))


def vol(w): return w.val().Volume()


def inside(w, p): return w.val().isInside(cq.Vector(*p), 1e-4)


def tray(k=0.5, holes=True):
    sm = S.new_sheet(100, 60, t=1.0, r=1.0); sm["k"] = k
    for e in range(4):
        S.add_flange(sm, e, 20.0)
    if holes:
        sm["holes"].append({"d": 6.0, "x": 0.0, "y": 0.0})
    return sm


BA = S.bend_allowance(90, 1, 1, 0.5)


def t_compat():
    sm = tray()
    ok("새 키 없음: 접은 부피 같음", abs(vol(M.folded_more(sm)) - vol(S.folded(sm))) < 1e-6)
    W, H = M.flat_size_more(sm); W0, H0 = S.flat_size(sm)
    ok("새 키 없음: 펼친 크기 같음", abs(W - W0) < 1e-9 and abs(H - H0) < 1e-9, f"{W:.3f} x {H:.3f}")


def t_cutouts():
    sm = tray(); base3, base2 = vol(S.folded(sm)), vol(S.flat_pattern(sm)[0])
    sm["cutouts"] = [
        {"on": "base", "type": "rect", "x": -25, "y": 5, "w": 10, "h": 20},
        {"on": "base", "type": "slot", "x": 25, "y": -5, "w": 6, "L": 20, "angle": 30},
        {"on": 0, "type": "circle", "a": 30, "v": 8, "d": 5},
        {"on": 1, "type": "rect", "a": 20, "v": 10, "w": 8, "h": 4},
    ]
    dv = 10 * 20 + (14 * 6 + math.pi * 9) + math.pi * 6.25 + 32  # t = 1
    f3, (f2, bends, _) = M.folded_more(sm), M.flat_more(sm)
    ok("컷아웃: 접은 부피 감소 = Σ넓이·t", abs(base3 - vol(f3) - dv) < 1e-3, f"{base3 - vol(f3):.4f} / {dv:.4f}")
    ok("컷아웃: 펼친 부피 감소 = Σ넓이·t", abs(base2 - vol(f2) - dv) < 1e-3, f"{base2 - vol(f2):.4f}")
    hs = M.flat_holes(f2)
    ok("펼친 구멍 개수 = 1 + 4", len(hs) == 5, str(len(hs)))
    # 변 0 = 아래 변 (-50,-30)→(50,-30), 바깥 법선 (0,-1): 중심 = (-50 + 30, -30 - (BA + 8))
    ex = (-20.0, -30 - (BA + 8))
    ok("벽 구멍(변0) 펼친 좌표 = 손계산 BA", any(abs(h[0] - ex[0]) < TOL and abs(h[1] - ex[1]) < TOL and abs(h[2] - 5) < TOL for h in hs), f"기대 {ex[0]:.3f},{ex[1]:.3f}")
    # 변 1 = 오른 변 (50,-30)→(50,30), 법선 (1,0): 중심 = (50 + BA + 10, -30 + 20), 변 방향 8 · 벽 방향 4
    ex = (50 + BA + 10, -10.0)
    ok("벽 사각 구멍(변1) 펼친 좌표 · 크기", any(abs(h[0] - ex[0]) < TOL and abs(h[1] - ex[1]) < TOL and abs(h[2] - 4) < TOL and abs(h[3] - 8) < TOL for h in hs), f"기대 {ex[0]:.3f},{ex[1]:.3f}")
    ok("바닥 사각 구멍 펼친 좌표", any(abs(h[0] + 25) < TOL and abs(h[1] - 5) < TOL and abs(h[2] - 10) < TOL and abs(h[3] - 20) < TOL for h in hs))
    # 접은 모양: 벽 구멍 자리(z = r + t + v, 벽 두께 가운데 y = -30 - r - t/2)는 비고, 3mm 옆은 찼다
    c = M.cutout_center(sm, sm["cutouts"][2])
    ok("벽 구멍 접은 중심(바깥 기준면) = (−20, −32, 10)", abs(c.x + 20) < TOL and abs(c.y + 32) < TOL and abs(c.z - 10) < TOL, str(c.toTuple()))
    ok("접은 벽 구멍 뚫림 · 옆은 참", (not inside(f3, (-20, -31.5, 10))) and inside(f3, (-20, -31.5, 13.5)))
    ok("접은 바닥 긴 구멍 뚫림", not inside(f3, (25, -5, 0.5)) and inside(f3, (25, 10, 0.5)))
    ok("입체 하나", len(f3.solids().vals()) == 1)


def t_stamps():
    sm = S.new_sheet(120, 80, t=1.0, r=1.0); sm["k"] = 0.5
    v0 = vol(S.folded(sm))
    sm["stamps"] = [{"type": "emboss", "shape": "rect", "x": -30, "y": 15, "w": 20, "h": 10, "height": 3}]
    f3 = M.folded_more(sm)
    ok("엠보스: 부피 증가 = (A_t − A_0)·높이", abs(vol(f3) - v0 - ((22 * 12 - 200) * 3)) < 1e-3, f"{vol(f3) - v0:.4f}")
    ok("엠보스: 높이 = t + 3", abs(f3.val().BoundingBox().zlen - 4) < 1e-6)
    sm["stamps"] = [{"type": "emboss", "shape": "circle", "x": 0, "y": 0, "d": 10, "height": 2, "dir": "down"}]
    f3 = M.folded_more(sm)
    ok("원 엠보스(아래): 부피 증가 = π(6² − 5²)·2", abs(vol(f3) - v0 - math.pi * 11 * 2) < 1e-3, f"{vol(f3) - v0:.4f}")
    sm["stamps"] = [{"type": "bead", "x": 20, "y": -20, "L": 40, "w": 6, "height": 2, "angle": 0},
                    {"type": "louver", "x": -30, "y": -20, "L": 30, "w": 6, "height": 3},
                    {"type": "emboss", "shape": "rect", "x": -30, "y": 15, "w": 20, "h": 10, "height": 3, "angle": 15}]
    f3 = M.folded_more(sm)
    ok("비드 · 루버 · 엠보스: 입체 하나, 위 끝 = t + 3", len(f3.solids().vals()) == 1 and abs(f3.val().BoundingBox().zmax - 4) < 1e-6)
    ok("루버 틈 뚫림(혀 아래)", not inside(f3, (-30, 2.0 - 20, 0.5)))
    f2, _, ex = M.flat_more(sm)
    ok("펼친 모양: 스탬핑은 부피 안 바꿈 · 윤곽 3개", abs(vol(f2) - v0) < 1e-6 and len(ex["forms"]) == 3)
    bead = [f for f in ex["forms"] if f["type"] == "bead"][0]["pts"]
    xs = [p[0] for p in bead]
    ok("비드 윤곽 길이 40 · 중심 x 20", abs(max(xs) - min(xs) - 40) < TOL and abs((max(xs) + min(xs)) / 2 - 20) < TOL)


def t_jog():
    sm = S.new_sheet(100, 60, t=1.0, r=1.0); sm["k"] = 0.5
    sm["jogs"] = [{"x": 10, "h": 8}]
    segs, hw, dx, dz, Lj = M.jog_geom(sm, sm["jogs"][0])
    ok("조그 벽 = h − (r+t) − r = 5", abs(hw - 5) < 1e-9 and abs(dz - 8) < 1e-9 and abs(dx - 3) < 1e-9, f"hw {hw} dx {dx} dz {dz}")
    W, H = M.flat_size_more(sm)
    ok("조그 펼친 길이 = 100 + 2·BA + 5", abs(W - (100 + 2 * BA + 5)) < 1e-6, f"{W:.4f} / {100 + 2 * BA + 5:.4f}")
    f3 = M.folded_more(sm); bb = f3.val().BoundingBox()
    ok("조그 접은: 높이 = 8 + t, 길이 = 100 + dx", abs(bb.zlen - 9) < 1e-6 and abs(bb.xlen - 103) < 1e-6, f"{bb.zlen:.3f} {bb.xlen:.3f}")
    f2, bends, _ = M.flat_more(sm)
    ok("조그 K=0.5 부피 접은 = 펼친", abs(vol(f3) - vol(f2)) < 1e-4 * vol(f2), f"{vol(f3):.3f} / {vol(f2):.3f}")
    jb = sorted(b["p0"][0] for b in bends if b["edge"] == "조그")
    ok("조그 굽힘선 4줄 자리", len(jb) == 4 and all(abs(a - b) < 1e-9 for a, b in zip(jb, [10, 10 + BA, 10 + BA + 5, 10 + 2 * BA + 5])))
    ok("조그 입체 하나", len(f3.solids().vals()) == 1)
    # 조그 + 오른쪽 변 플랜지 + 바닥 구멍(오른쪽): 구멍은 BA 두 번 + 벽 만큼 밀림
    sm2 = copy.deepcopy(sm); S.add_flange(sm2, 1, 15); sm2["holes"].append({"d": 4, "x": 30, "y": 0})
    f2, bends, _ = M.flat_more(sm2)
    hs = M.flat_holes(f2)
    ok("조그 뒤 구멍 x = 30 + 2BA + 5", len(hs) == 1 and abs(hs[0][0] - (30 + 2 * BA + 5)) < TOL)
    W, _ = M.flat_size_more(sm2)
    ok("조그 + 플랜지 펼친 길이 = 100 + 2BA + 5 + BA + 15", abs(W - (100 + 3 * BA + 20)) < 1e-6)
    ok("조그 + 플랜지 접은 입체 하나", len(M.folded_more(sm2).solids().vals()) == 1)


def t_corner():
    sm = tray(holes=False)
    v3, v2 = vol(S.folded(sm)), vol(S.flat_pattern(sm)[0])
    sm["corners"] = [{"a": 0, "b": 1, "gap": 0.3}]
    ok("닫힌 모서리 틈 0.3: 겹침 없음", M.corner_check(sm) == [], str(M.corner_check(sm)))
    wa, wb, ta, tb = M.corner_parts(sm, sm["corners"][0])
    ba, bb = wa.val().BoundingBox(), wb.val().BoundingBox()
    # a(아래 변) 벽 안쪽면 y = -30 - r = -31, b(오른 변) 늘림 끝 y = -30 - (r - g)
    ok("b 벽 끝 ~ a 벽 안쪽 틈 = 0.3", abs((bb.ymin) - (-31) - 0.3) < TOL, f"{bb.ymin:.4f}")
    ok("a 벽 늘림 = r + t (b 바깥면까지)", abs(ba.xmax - 52) < TOL)
    f3 = M.folded_more(sm)
    ok("닫힌 모서리 접은 부피 = 원래 + 늘림 두 개", abs(vol(f3) - v3 - (2 * 20 + 0.7 * 20)) < 1e-3, f"{vol(f3) - v3:.4f}")
    f2 = M.flat_more(sm)[0]
    ok("닫힌 모서리 펼친 부피 = 원래 + 혀 두 개", abs(vol(f2) - v2 - (2 * 20 + 0.7 * 20)) < 1e-3)
    sm["corners"] = [{"a": 0, "b": 1, "gap": -0.3}]
    w = M.corner_check(sm)
    ok("틈 −0.3: 겹침 경고", any("겹칩" in x for x in w), str(w))


def t_recognize():
    sm = tray()
    g = M.recognize(S.folded(sm))
    ok("인식: t · r · 플랜지 4 · 벽 20", abs(g["t"] - 1) < 1e-6 and abs(g["r"] - 1) < 1e-6 and len(g["flanges"]) == 4
       and all(abs(f["h"] - 20) < 1e-6 and f["dir"] == "up" for f in g["flanges"]), str(g["flanges"]))
    xs = [p[0] for p in g["base"]]; ys = [p[1] for p in g["base"]]
    ok("인식: 바닥 100 × 60 · 구멍 Ø6 (0,0)", abs(max(xs) - min(xs) - 100) < 1e-6 and abs(max(ys) - min(ys) - 60) < 1e-6
       and len(g["holes"]) == 1 and abs(g["holes"][0]["d"] - 6) < TOL and abs(g["holes"][0]["x"]) < TOL)
    ok("인식: 경고 없음(다시 접은 부피 같음)", g["warnings"] == [], str(g["warnings"]))
    L = S.new_sheet(80, 40, t=2.0, r=3.0); S.add_flange(L, 2, 25, direction="down")
    g = M.recognize(S.folded(L))
    ok("인식 L형(아래 굽힘): 변 2 · 벽 25 · r3 · t2", len(g["flanges"]) == 1 and g["flanges"][0]["edge"] == 2
       and abs(g["flanges"][0]["h"] - 25) < 1e-6 and g["flanges"][0]["dir"] == "down" and abs(g["r"] - 3) < 1e-6 and abs(g["t"] - 2) < 1e-6,
       str(g["flanges"]) + str(g["warnings"]))


def t_png():
    sm = tray(holes=True)
    sm["flanges"] = sm["flanges"][:3]  # 변 3(왼쪽) 비움, 아래 · 위 벽은 왼쪽 20 들임 → 조그 자리
    sm["flanges"][0]["inset0"] = 20.0; sm["flanges"][2]["inset1"] = 20.0
    S.set_relief(sm, 0); S.set_relief(sm, 2)
    sm["cutouts"] = [{"on": "base", "type": "rect", "x": -10, "y": 10, "w": 12, "h": 8},
                     {"on": 0, "type": "circle", "a": 20, "v": 8, "d": 5}, {"on": 2, "type": "slot", "a": 40, "v": 9, "w": 4, "L": 16}]
    sm["stamps"] = [{"type": "bead", "x": 20, "y": -15, "L": 30, "w": 5, "height": 1.5},
                    {"type": "louver", "x": 25, "y": 15, "L": 20, "w": 5, "height": 2},
                    {"type": "emboss", "shape": "circle", "x": -15, "y": -12, "d": 10, "height": 1.5}]
    sm["corners"] = [{"a": 0, "b": 1, "gap": 0.3}, {"a": 1, "b": 2, "gap": 0.3}]
    sm["jogs"] = [{"x": -40, "h": 6}]
    p = os.path.join(OUT, "판금보강_전개도.png")
    sh = M.flat_sheet_more(sm, part_name="판금보강")
    import hutia_drawing as D
    D.render(sh, p)
    ok("전개도 PNG(조그 · 컷아웃 · 스탬핑 · 닫힌 모서리)", os.path.getsize(p) > 10000 and len(sh.meta["forms"]) == 3, p)
    ok("모든 기능 함께 접은 입체 하나", len(M.folded_more(sm).solids().vals()) == 1)


for nm, fn in [("호환", t_compat), ("컷아웃", t_cutouts), ("스탬핑", t_stamps), ("조그", t_jog),
               ("모서리", t_corner), ("인식", t_recognize), ("PNG", t_png)]:
    run(nm, fn)
print(f"\n{n - bad}/{n} 통과")
sys.exit(1 if bad else 0)
