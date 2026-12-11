# 휴티아 배선 2차 시험(주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_harness_bundle.py [결과 폴더]
# 합격 기준: 모터 · 기판 · 스위치 사이 전선 3가닥 길이가 손 계산 값과 1% 안 · 굽힘 반경이 모자라면 경고 · 묶음 · 길이표
import sys, os, math, json, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import hutia_model as M
import hutia_harness as H
import hutia_harness_bundle as B

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_bundle_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


def rig():
    """모터(Ø40×50, 원점) · 기판(60×40×2, x=150) · 스위치(10×10×10, x=60 y=80)."""
    d = M.new_doc(); d["parts"] = []
    mo = M.new_part("모터"); d["parts"].append(mo); M.new_feature(mo, "pad", profile="circle", d=40.0, depth=50.0)
    pc = M.new_part("기판"); d["parts"].append(pc); M.new_feature(pc, "pad", profile="rect", w=60.0, h=40.0, depth=2.0)
    pc["placement"].update(x=150.0, z=10.0)
    sw = M.new_part("스위치"); d["parts"].append(sw); M.new_feature(sw, "pad", profile="rect", w=10.0, h=10.0, depth=10.0)
    sw["placement"].update(x=60.0, y=80.0)
    return d


MOT = {"part": "모터", "at": [0, 0, 50], "dir": [0, 0, 1]}       # 세계 (0,0,50)
PCB = {"part": "기판", "at": [-20, 0, 2], "dir": [0, 0, 1]}       # 세계 (130,0,12)
SW = {"part": "스위치", "at": [0, 0, 10], "dir": [0, 0, 1]}       # 세계 (60,80,10)
R, LEAD = 20.0, 25.0
TRUNK = [[0, 0, 110], [40, 0, 110]]

# 손으로 잡은 꺾은선(단자 → 곧게 뺀 점 → 지나갈 점 → … → 단자) — 이 점들로 길이를 따로 계산해 맞춘다
HAND = {
    "모터-기판": [[0, 0, 50], [0, 0, 75], [0, 0, 110], [40, 0, 110], [130, 0, 110], [130, 0, 37], [130, 0, 12]],
    "기판-스위치": [[130, 0, 12], [130, 0, 37], [130, 0, 60], [60, 80, 60], [60, 80, 35], [60, 80, 10]],
    "모터-스위치": [[0, 0, 50], [0, 0, 75], [0, 0, 110], [40, 0, 110], [60, 80, 110], [60, 80, 35], [60, 80, 10]],
}


def by_hand(pts, r):
    """손 계산 — 직선 길이 합에서 모서리마다 2·r·tan(θ/2) 를 빼고 r·θ 를 더한다(계산 코드를 쓰지 않고 따로)."""
    L = 0.0
    for a, b in zip(pts, pts[1:]):
        L += math.dist(a, b)
    for k in range(1, len(pts) - 1):
        u = [pts[k][i] - pts[k - 1][i] for i in range(3)]; v = [pts[k + 1][i] - pts[k][i] for i in range(3)]
        c = sum(x * y for x, y in zip(u, v)) / math.hypot(*u) / math.hypot(*v)
        th = math.acos(max(-1, min(1, c)))
        L += -2 * r * math.tan(th / 2) + r * th
    return L


S = {}


def three():
    d = rig(); built = M.rebuild_doc(d)[0]; S["d"], S["built"] = d, built
    H.add(d, "모터-기판", MOT, PCB, wire="AWG20", cores=2, bend=R, lead=LEAD, via_out=[[130, 0, 110]], current=2.0, volt=12.0)
    H.add(d, "기판-스위치", PCB, SW, wire="AWG22", cores=2, bend=R, lead=LEAD, via=[[130, 0, 60], [60, 80, 60]])
    H.add(d, "모터-스위치", MOT, SW, wire="AWG22", cores=2, bend=R, lead=LEAD, via_out=[[60, 80, 110]])
    B.add_bundle(d, "모터 묶음", TRUNK, ["모터-기판", "모터-스위치"])
    hres, bres = B.route_all(d, built)
    S["hres"], S["bres"] = hres, bres
    for h in d["harness"]:
        r = h["result"]; exact = by_hand(HAND[h["name"]], R)
        err = abs(r["length"] - exact) / exact * 100
        ok(f"{h['name']} 길이 = 손 계산 ±1%", err < 1.0, f"{r['length']:.2f} / 손 {exact:.2f} mm (오차 {err:.4f}%)")
        ok(f"{h['name']} 경로 점 = 손으로 잡은 점", np.allclose(r["points"], HAND[h["name"]], atol=1e-6))
        w = H._wire(H.fillet_path(r["points"], r["bend"])[0])
        ok(f"{h['name']} 3D 곡선(cq) 길이 = 계산 길이", abs(w.Length() - r["length"]) < 1e-3, f"{w.Length():.3f}")
        ok(f"{h['name']} 점검 통과(굽힘 · 간섭)", r["ok"], r["warnings"])
    ok("묶음 줄기를 두 하네스가 지남", all(d["harness"][i].get("bundle") == "모터 묶음" for i in (0, 2)) and "bundle" not in d["harness"][1])
    b = bres[0]
    exp_od = math.sqrt((3.2 ** 2 + 2.8 ** 2) / B.FILL)
    ok("묶음 지름 = √(Σd²/0.75)", abs(b["od"] - round(exp_od, 3)) < 1e-9, b["od"])
    ok("같은 굵기 3가닥 묶음 = 표(2.155배)", abs(B.bundle_od([1.6] * 3) - 1.6 * 2.155) < 1e-9)
    ok("묶음 줄기 길이 40 · 통과", b["length"] == 40.0 and b["ok"], b)


def sweep():
    d = S["d"]
    vol_ok = []
    for h in d["harness"]:
        r = h["result"]; tb = H.tube(r)
        v = tb.val().Volume(); ex = math.pi * (r["od"] / 2) ** 2 * r["length"]
        vol_ok.append(tb.val().isValid() and abs(v - ex) / ex < 0.01)
    ok("굵기 스윕 입체 3개 부피 = πr²L ±1%", all(vol_ok), vol_ok)
    tb = B.tubes(d)
    ok("3D 에 그릴 입체 = 하네스 3 + 묶음 1", len(tb) == 4 and all(x[2] for x in tb), [x[0] for x in tb])
    import cadquery as cq
    asm = cq.Assembly()
    for n, s, _ in tb:
        asm.add(s, name=n)
    p = os.path.join(OUT, "harness3.step"); asm.save(p)
    ok("전선 STEP 저장", os.path.getsize(p) > 5000, p)


def table():
    d = S["d"]; rows = B.length_table(d)
    ok("길이표 줄 = 전선 3 + 묶음 1", len(rows) == 4 and [r["no"] for r in rows] == ["W1", "W2", "W3", "B1"], [r["no"] for r in rows])
    ok("자를 길이 = 길이 × 1.05", all(abs(r["cut_length"] - round(r["length"] * 1.05, 1)) < 1e-9 for r in rows[:3]))
    ok("묶음 줄 가닥 수 = 4", rows[3]["cores"] == 4, rows[3])
    p = B.export_csv(rows, os.path.join(OUT, "length_table.csv"))
    txt = open(p, encoding="utf-8-sig").read()
    ok("CSV(엑셀용 BOM) 저장", "모터-기판" in txt and "자를 길이" in txt, p)
    lines = B.table_lines(rows)
    open(os.path.join(OUT, "length_table.txt"), "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines))
    pth = os.path.join(OUT, "harness3.hutia"); M.save(d, pth)
    raw = open(pth, encoding="utf-8").read(); d2 = M.load(pth)
    ok("저장 → 열기 뒤에도 묶음 · 결과 남음", d2["bundles"][0]["result"]["length"] == 40.0 and "_pieces" not in raw)


def tight():
    d = rig(); built = S["built"]
    # 전선: 기판 → 스위치를 10 mm 간격으로 두 번 꺾음 → 반경이 줄어 경고
    H.add(d, "좁은 전선", PCB, SW, wire="AWG20", cores=2, lead=25.0, via=[[130, 0, 60], [120, 0, 60], [120, 0, 70], [60, 80, 70]])
    # 묶음: 줄기를 R10 으로 꺾음 — 묶음 지름 4.9 라 최소 29.5 → 경고
    H.add(d, "A", MOT, PCB, wire="AWG20", cores=2, bend=R, lead=LEAD, via_out=[[130, 40, 90], [130, 0, 90]])
    H.add(d, "B", MOT, SW, wire="AWG22", cores=2, bend=R, lead=LEAD, via_out=[[60, 80, 90]])
    B.add_bundle(d, "좁은 묶음", [[0, 0, 90], [40, 0, 90], [40, 40, 90]], ["A", "B"], bend=10.0)
    hres, bres = B.route_all(d, built)
    r = d["harness"][0]["result"]
    ok("전선 굽힘 반경 부족 → 경고", not r["checks"]["굽힘 반경"] and not r["ok"] and "굽힘 반경 부족" in r["warnings"][0], r["warnings"][:1])
    b = bres[0]
    ok("묶음 굽힘 반경 부족 → 경고", not b["ok"] and "굽힘 반경 부족" in b["warnings"][0], b["warnings"])
    W = B.warnings(d)
    ok("경고 모음에 둘 다", any("좁은 전선" in w for w in W) and any("좁은 묶음" in w for w in W), W)
    rows = B.length_table(d)
    ok("길이표 판정 칸 = 경고", rows[0]["ok"] is False and rows[-1]["ok"] is False)
    S["tight_lines"] = B.table_lines(rows)


def rule4():
    """곽두팔 기준 — 굽힘 반경 < 전선 지름 × 4 면 경고. AWG20×2 묶음 지름 3.2 → 기준 12.8."""
    d = rig(); built = S["built"]
    H.add(d, "R3배", PCB, SW, wire="AWG20", cores=2, bend=3 * 3.2, lead=LEAD, via=[[130, 0, 60], [60, 80, 60]])
    H.add(d, "R5배", PCB, SW, wire="AWG20", cores=2, bend=5 * 3.2, lead=LEAD, via=[[130, 0, 60], [60, 80, 60]])
    H.add(d, "R4배", PCB, SW, wire="AWG20", cores=2, bend=4 * 3.2, lead=LEAD, via=[[130, 0, 60], [60, 80, 60]])
    ch = B.set_bend_rule(d, 4.0)
    ok("규칙 ×4 적용 — 최소 굽힘 12.8", ch == ["R3배", "R5배", "R4배"] and all(abs(h["min_bend"] - 12.8) < 1e-9 for h in d["harness"]), ch)
    B.route_all(d, built)
    r3, r5, r4 = (h["result"] for h in d["harness"])
    ok("반경 3×지름(9.6) → 경고", not r3["checks"]["굽힘 반경"] and "최소 12.8" in r3["warnings"][0], r3["warnings"][:1])
    ok("반경 5×지름(16) → 통과(×6 기본이면 경고였던 자리)", r5["checks"]["굽힘 반경"], r5["warnings"])
    ok("반경 딱 4×지름 → 통과(경계)", r4["checks"]["굽힘 반경"], r4["warnings"])
    H.add(d, "직접", PCB, SW, wire="AWG20", cores=2, min_bend=30.0, bend=20.0, lead=LEAD, via=[[130, 0, 60], [60, 80, 60]])
    B.set_bend_rule(d, 4.0)
    ok("사람이 적은 min_bend 는 그대로", d["harness"][-1]["min_bend"] == 30.0)


def picture():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    d, built = S["d"], S["built"]
    fig = plt.figure(figsize=(11, 6.2), dpi=110)
    ax = fig.add_axes([0.0, 0.0, 0.54, 1.0], projection="3d")
    for name, s in H._placed_solids(d, built):
        v, tr = s.val().tessellate(1.0, 0.5)
        P = np.array([[q.x, q.y, q.z] for q in v])
        ax.add_collection3d(Poly3DCollection(P[np.array(tr)], facecolor=(0.6, 0.65, 0.7, 0.3), edgecolor=(0.3, 0.3, 0.3, 0.1)))
        c = P.mean(0); ax.text(c[0], c[1], P[:, 2].min() - 8, name, fontsize=8)
    col = {"모터-기판": (0.85, 0.15, 0.1, 1), "기판-스위치": (0.1, 0.35, 0.85, 1), "모터-스위치": (0.1, 0.6, 0.2, 1), "모터 묶음": (0.2, 0.2, 0.2, 0.35)}
    for n, s, _ in B.tubes(d):
        v, tr = s.val().tessellate(0.3, 0.3)
        P = np.array([[q.x, q.y, q.z] for q in v])
        ax.add_collection3d(Poly3DCollection(P[np.array(tr)], facecolor=col.get(n, (0.9, 0.5, 0, 1)), edgecolor="none"))
    ax.set_xlim(-30, 190); ax.set_ylim(-60, 120); ax.set_zlim(0, 125); ax.set_box_aspect((220, 180, 125)); ax.view_init(28, -58)
    fig.text(0.02, 0.96, "휴티아 배선 — 모터 · 기판 · 스위치 3가닥 + 모터 묶음", fontsize=10)
    tx = fig.add_axes([0.61, 0.0, 0.39, 1.0]); tx.axis("off")
    lines = ["길이표 (mm)", ""]
    for r in B.length_table(d):
        lines.append(f"{r['no']} {r['name']}  {r['wire']}×{r['cores']}  Ø{r['od']}")
        hand = by_hand(HAND[r["name"]], R) if r["name"] in HAND else None
        lines.append(f"    경로 {r['length']:.1f}" + (f" · 손 {hand:.1f} · 자를 {r['cut_length']:.0f}" if hand else "") +
                     f" · 굽힘 {r['bends']} · 최소 r {r['min_r'] if r['min_r'] is not None else '-'} / 허용 {r['min_bend']} · {'통과' if r['ok'] else '경고'}")
    import textwrap
    lines += ["", "굽힘이 좁은 경우(다른 시험)"]
    for w in S.get("tight_lines", []):
        if "⚠" in w:
            lines += textwrap.wrap(w.replace("⚠", "!").strip(), 40, initial_indent="  ", subsequent_indent="     ")
    tx.text(0.0, 0.97, "\n".join(lines), va="top", fontsize=8.2, family="Malgun Gothic")
    p = os.path.join(OUT, "harness.png"); fig.savefig(p); plt.close(fig)
    ok("그림 PNG", os.path.getsize(p) > 20000, p)


for n, f in [("3가닥 길이", three), ("굵기 스윕", sweep), ("길이표", table), ("굽힘 경고", tight), ("지름×4 규칙", rule4), ("그림", picture)]:
    t(n, f)
print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
