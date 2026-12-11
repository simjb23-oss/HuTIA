# 휴티아 0.9 전기 하네스 시험(김호철) — engine/venv/Scripts/python.exe src/selftest_harness.py [결과 폴더]
# 정답(손 계산)과 비교: L자 경로 길이 = 두 다리 - 2R + πR/2 · 전선 입체 부피 = πr²L · 전압 강하 = I·2ρL/A
import sys, os, math, time, json, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import hutia_model as M
import hutia_harness as H

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_harness_")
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
    """모터(Ø40×50, 원점) · 칸막이(4×80×60, x=75) · 기판(60×40×2, x=150 z=10) — 원액기 바닥 속 같은 배치."""
    d = M.new_doc(); d["parts"] = []
    mo = M.new_part("모터"); d["parts"].append(mo); M.new_feature(mo, "pad", profile="circle", d=40.0, depth=50.0)
    wl = M.new_part("칸막이"); d["parts"].append(wl); M.new_feature(wl, "pad", profile="rect", w=4.0, h=80.0, depth=60.0)
    wl["placement"].update(x=75.0)
    pc = M.new_part("기판"); d["parts"].append(pc); M.new_feature(pc, "pad", profile="rect", w=60.0, h=40.0, depth=2.0)
    pc["placement"].update(x=150.0, z=10.0)
    return d


S = {}


def spec():
    w, n, od, mb = H.wire_spec({"wire": "AWG20", "cores": 2})
    ok("AWG20 2가닥 묶음 지름 3.2 · 최소 굽힘 19.2(6×)", abs(od - 3.2) < 1e-9 and abs(mb - 19.2) < 1e-9, (od, mb))
    _, _, od1, mb1 = H.wire_spec({"wire": "AWG22", "cores": 1, "min_bend": 5})
    ok("최소 굽힘 직접 지정", mb1 == 5 and od1 == 1.4)


def l_shape():
    d = rig(); built = M.rebuild_doc(d)[0]
    R = 10.0
    h = H.add(d, "L자", {"at": [0, 0, 200], "dir": [0, 0, 1]}, {"at": [100, 0, 300], "dir": [-1, 0, 0]},
              wire="AWG22", cores=1, bend=R, min_bend=R, lead=10.0, via=[[0, 0, 300]])
    r = H.route(d, h, built)
    exact = 100 + 100 - 2 * R + math.pi * R / 2
    ok("L자 길이 = 100 + 100 - 2R + πR/2", abs(r["length"] - exact) < 1e-3, f"{r['length']:.4f} / {exact:.4f}")
    w = H._wire(r["_pieces"])
    ok("전선 중심선(cq) 길이 = 계산 길이", abs(w.Length() - r["length"]) < 1e-3, f"{w.Length():.4f}")
    ok("굽힘 1곳 90° · r=10", len(r["bends"]) == 1 and abs(r["bends"][0]["angle"] - 90) < 1e-6 and abs(r["bends"][0]["r"] - R) < 1e-9, r["bends"])
    tb = H.tube(r)
    vol = tb.val().Volume(); ex = math.pi * (r["od"] / 2) ** 2 * r["length"]
    ok("전선 입체 부피 = πr²L ±1%", tb.val().isValid() and abs(vol - ex) / ex < 0.01, f"{vol:.2f} / {ex:.2f} mm³")
    ok("자를 길이 = 길이 × 1.05", abs(r["cut_length"] - round(r["length"] * 1.05, 1)) < 1e-9, r["cut_length"])


def collinear():
    # 한 직선 위에 점이 더 있어도(0 → 5 → 100) 굽힘은 R20 그대로 — 예전엔 짧은 토막 5 때문에 R15 로 줄었음(철민 님 발견)
    pts = [[0, 0, 0], [0, 0, 5], [0, 0, 100], [100, 0, 100]]
    _, b, L = H.fillet_path(pts, 20.0)
    _, b0, L0 = H.fillet_path([[0, 0, 0], [0, 0, 100], [100, 0, 100]], 20.0)
    ok("한 직선 위 점은 합침 → 굽힘 1곳 R20", len(b) == 1 and abs(b[0]["r"] - 20.0) < 1e-9, [x["r"] for x in b])
    ok("점 뺀 경로와 길이 같음", abs(L - L0) < 1e-9, f"{L:.4f} / {L0:.4f}")
    ok("되돌아가는 점은 합치지 않음(180° 꺾임은 그대로 잡음)", _raises(lambda: H.fillet_path([[0, 0, 0], [0, 0, 50], [0, 0, 20], [50, 0, 20]], 5.0)))


def _raises(f):
    try:
        f(); return False
    except ValueError:
        return True


def tight():
    d = rig(); built = M.rebuild_doc(d)[0]
    h = H.add(d, "좁은 S", {"at": [0, -100, 200], "dir": [0, 0, 1]}, {"at": [50, -100, 240], "dir": [0, 0, 1]},
              wire="AWG20", cores=2, lead=25.0, via=[[0, -100, 250], [5, -100, 250], [5, -100, 280], [50, -100, 280]])
    r = H.route(d, h, built)
    ok("굽힘 반경이 모자라면 잡음(5 mm 간격에 90° 둘)", not r["checks"]["굽힘 반경"] and r["warnings"], r["warnings"][:1])
    ok("모자란 곳의 실제 반경이 결과에", min(b["r"] for b in r["bends"]) < r["min_bend"], [b["r"] for b in r["bends"]])


def auto():
    d = rig(); built = M.rebuild_doc(d)[0]
    h = H.add(d, "모터 전원", {"part": "모터", "at": [0, 0, 50], "dir": [0, 0, 1]},
              {"part": "기판", "at": [-20, 0, 2], "dir": [0, 0, 1]}, wire="AWG20", cores=2, current=2.0, volt=12.0, max_len=400)
    t0 = time.time(); r = H.route(d, h, built); dt = time.time() - t0
    ok("자동 경로 — 칸막이를 피해 감(간섭 없음)", r["checks"]["간섭"] and not r["clash"], f"{dt:.2f}초 · 굽힘 {len(r['bends'])} · 길이 {r['length']:.1f}")
    ok("자동 경로 — 굽힘 반경 지킴", r["checks"]["굽힘 반경"], r["bends"])
    ok("자동 경로 — 길이 ≥ 직선 거리", r["length"] > r["straight"], (r["length"], r["straight"]))
    ok("자동 경로 10초 안", dt < 10, f"{dt:.2f}초")
    pts = np.array(r["points"])
    ok("양 끝이 단자 자리", np.allclose(pts[0], [0, 0, 50]) and np.allclose(pts[-1], [130, 0, 12]), (pts[0], pts[-1]))
    exp = 2.0 * 2 * H.RHO_CU * (r["length"] / 1000) / H.WIRES["AWG20"]["mm2"]
    ok("전압 강하 = I·2ρL/A", abs(r["drop_V"] - round(exp, 4)) < 1e-9 and r["checks"]["전압 강하"], f"{r['drop_V']} V · {r['drop_pct']}%")
    ok("길이 상한 점검", r["checks"]["길이"])
    S.update(d=d, r=r)
    # 일부러 칸막이를 뚫는 경로 → 간섭 잡음
    h2 = H.add(d, "뚫는 길", {"part": "모터", "at": [20, 0, 30], "dir": [1, 0, 0]}, {"part": "기판", "at": [-30, 0, 1], "dir": [-1, 0, 0]},
               wire="AWG20", cores=2, via=[[60, 0, 30]])
    r2 = H.route(d, h2, built)
    ok("칸막이를 뚫으면 간섭으로 잡음", "칸막이" in r2["clash"] and not r2["ok"], r2["clash"])
    h3 = H.add(d, "큰 전류", {"part": "모터", "at": [0, 0, 50], "dir": [0, 0, 1]}, {"part": "기판", "at": [-20, 0, 2], "dir": [0, 0, 1]},
               wire="AWG24", cores=2, current=4.0, volt=5.0, max_len=100)
    r3 = H.route(d, h3, built)
    ok("허용 전류 · 전압 강하 · 길이 넘침 잡음", not r3["checks"]["허용 전류"] and not r3["checks"]["길이"], r3["warnings"])
    d["harness"] = d["harness"][:1]


def parametric():
    d = S["d"]
    d["parts"][2]["placement"]["x"] = 190.0  # 기판을 40 mm 더 멀리
    built = M.rebuild_doc(d)[0]
    r = H.check_all(d, built)[0]
    ok("기판을 옮기면 다시 깔아 길이가 늘어남", r["length"] > S["r"]["length"] + 15 and r["length"] > r["straight"] and r["ok"], f"{S['r']['length']:.1f} → {r['length']:.1f} {r['warnings']}")
    d["parts"][0]["placement"]["rz"] = 90.0
    built = M.rebuild_doc(d)[0]
    h = H.add(d, "옆 단자", {"part": "모터", "at": [20, 0, 25], "dir": [1, 0, 0]}, {"at": [0, 60, 25], "dir": [0, -1, 0]},
              wire="AWG22", cores=1, via=[])
    r2 = H.route(d, h, built)
    ok("부품을 돌리면 단자 자리 · 방향도 같이 돎(rz 90)", np.allclose(r2["points"][0], [0, 20, 25], atol=1e-6), r2["points"][0])
    pth = os.path.join(OUT, "harness.hutia"); M.save(d, pth)
    raw = json.load(open(pth, encoding="utf-8"))
    d2 = M.load(pth)
    ok("저장 → 열기 후 하네스 기록 · 결과 남음", len(d2["harness"]) == 2 and d2["harness"][0]["result"]["length"] == r["length"]
       and "_pieces" not in json.dumps(raw, ensure_ascii=False))
    rows = H.bom_rows(d2)
    ok("BOM 줄(이름 · 전선 · 가닥 · 자를 길이)", rows[0]["cut_length"] == r["cut_length"] and rows[0]["wire"] == "AWG20" and rows[0]["cores"] == 2, rows)
    tb = H.tube(r)
    tb.val().exportStep(os.path.join(OUT, "harness.step"))
    ok("전선 입체 STEP", os.path.getsize(os.path.join(OUT, "harness.step")) > 1000)
    picture(d2, built, [r], os.path.join(OUT, "harness.png"))


def picture(d, built, results, path):
    """부품 겉(회색 반투명) + 전선(주황) + 굽힘 점 — 결과를 눈으로 보는 그림."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    fig = plt.figure(figsize=(8, 6), dpi=110); ax = fig.add_subplot(111, projection="3d")
    for name, s in H._placed_solids(d, built):
        v, tr = s.val().tessellate(1.0, 0.5)
        P = np.array([[q.x, q.y, q.z] for q in v])
        ax.add_collection3d(Poly3DCollection(P[np.array(tr)], facecolor=(0.6, 0.65, 0.7, 0.25), edgecolor=(0.3, 0.3, 0.3, 0.08)))
    allp = []
    for r in results:
        tb = H.tube(r)
        v, tr = tb.val().tessellate(0.3, 0.3)
        P = np.array([[q.x, q.y, q.z] for q in v]); allp.append(P)
        ax.add_collection3d(Poly3DCollection(P[np.array(tr)], facecolor=(0.95, 0.45, 0.05, 1.0), edgecolor="none"))
        for b in r["bends"]:
            ax.text(*b["at"], f"R{b['r']:.0f}", fontsize=7)
    ax.set_xlim(-30, 230); ax.set_ylim(-130, 130); ax.set_zlim(-20, 120); ax.set_box_aspect((260, 260, 140))
    ax.view_init(25, -60)
    r = results[0]
    ax.set_title(f"휴티아 하네스 — {r['name']} · {r['wire']}×{r['cores']} · 길이 {r['length']:.0f} mm(자를 길이 {r['cut_length']:.0f})\n"
                 f"최소 굽힘 R{r['min_bend']:.1f} · 점검 " + " · ".join(f"{k} {'통과' if v else '실패'}" for k, v in r["checks"].items()), fontsize=9)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    ok("그림 PNG", os.path.getsize(path) > 20000, path)


for n, f in [("전선 표", spec), ("L자 정답", l_shape), ("한 직선 위 점", collinear), ("좁은 굽힘", tight), ("자동 경로", auto), ("다시 깔기 · 저장", parametric)]:
    t(n, f)
print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
