# 휴티아 3D 공차 · 주석(FTA) + 공차 쌓임 시험(주철민) — engine/venv/Scripts/python.exe -I -X utf8 src/selftest_fta.py [결과 폴더]
# 합격 기준: 드럼 · 스트레이너 3D 면에 치수 · 기하공차 · 데이텀 → .hutia 저장 · 열기 → 2D 도면 글이 똑같이 · 공차 쌓임 최악값/RSS · 0 이하면 경고
import sys, os, math, tempfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import hutia_model as M
import hutia_library as L
import hutia_drawing as D
import hutia_drawing_auto as DA
import hutia_fta as F

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_fta_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def t(n, f):
    try: f()
    except Exception as e:
        import traceback; traceback.print_exc(); ok(n, False, repr(e))


S = {}


def part(d, n):
    return next(p for p in d["parts"] if p["name"] == n)


def annotate():
    d = L.make("착즙기 4종 세트"); S["d"] = d
    for n in ("드럼", "스트레이너"):
        an = F.auto_annotate(d, n)
        kinds = {a["kind"] for a in an}
        ok(f"{n} 3D 주석 — 치수 · 기하공차 · 데이텀 다 있음", kinds == {"dim", "gdt", "datum"}, f"{len(an)}개")
        ok(f"{n} 주석마다 면 · 앵커 · 글", all(a.get("face") and len(a.get("anchor", [])) == 3 and a["text"] for a in an))
    dr, st = part(d, "드럼"), part(d, "스트레이너")
    b = F._find(dr, "bore_d")
    ok("드럼 안지름 = Ø73 (안쪽 원통 면)", abs(b["value"] - 73) < 1e-6 and b["face"] == {"type": "cyl", "outer": False, "d": 73.0}, b["text"])
    o = F._find(st, "outer_d")
    ok("스트레이너 바깥 지름 = Ø48 (바깥 원통 면)", abs(o["value"] - 48) < 1e-6 and o["face"]["outer"], o["text"])
    ok("데이텀 A 바닥면 · B 바깥 지름 축", [a["text"] for a in dr["fta"] if a["kind"] == "datum"] == ["A 바닥면", "B 바깥 지름 축"])
    ok("드럼 동심도(축 구멍) · 위치도(배수 구멍 12개)", {"concentricity", "position"} <= {a["key"] for a in dr["fta"] if a["kind"] == "gdt"})


def same_as_drawing():
    d = S["d"]
    for n in ("드럼", "스트레이너"):
        p = part(d, n)
        dt, gt, dat = F.texts(p)
        sh = DA.auto_part_sheet(d, n)
        miss_d = [x for x in dt if x not in sh.meta["dims"]]
        miss_g = [x for x in gt if x not in sh.meta["gdt"]]
        ok(f"{n} 3D 치수 {len(dt)}개 = 2D 도면 치수", not miss_d, miss_d or dt)
        ok(f"{n} 3D 기하공차 {len(gt)}개 = 2D 도면 기하공차(빠짐 · 남음 없음)", not miss_g and sorted(gt) == sorted(sh.meta["gdt"]), miss_g or gt)
        ok(f"{n} 데이텀 같음", dat == sh.meta["datums"], (dat, sh.meta["datums"]))
    # 3D 에서 바꾸면 2D 도 바뀜
    F.set_tol(d, "드럼", "bore_d", (0.2, 0.0))
    F.set_gdt(d, "드럼", "runout", 0.05)
    F.set_tol(d, "스트레이너", "outer_d", (0.0, -0.1))
    sh = DA.auto_part_sheet(d, "드럼"); S["sheet_drum"] = sh
    ok("3D 공차 Ø73 +0.2/0 → 도면 글 같음", "안지름 Ø73 +0.2/0" in sh.meta["dims"] and F._find(part(d, "드럼"), "bore_d")["text"] == "안지름 Ø73 +0.2/0", sh.meta["dims"][:3])
    ok("3D 흔들림 0.05 → 도면 기하공차 틀 같음", "원주 흔들림 0.05 | B" in sh.meta["gdt"], sh.meta["gdt"])
    sh2 = DA.auto_part_sheet(d, "스트레이너")
    ok("스트레이너 Ø48 0/-0.1 → 도면", "바깥 Ø48 0/-0.1" in sh2.meta["dims"], sh2.meta["dims"][:3])
    D.render(sh, os.path.join(OUT, "drum_sheet_fta.png"))
    D.render(sh2, os.path.join(OUT, "strainer_sheet_fta.png"))
    ok("FTA 공차로 도면 PNG 2장", os.path.getsize(os.path.join(OUT, "drum_sheet_fta.png")) > 20000)
    DA.use_fta(None)
    plain = L.make("착즙기 4종 세트")
    ok("주석 없는 부품은 예전대로(일반 공차)", "안지름 Ø73 ±0.3" in DA.auto_part_sheet(plain, "드럼").meta["dims"])


def save_load():
    d = S["d"]
    pth = os.path.join(OUT, "juicer_fta.hutia"); M.save(d, pth)
    d2 = M.load(pth); S["d2"] = d2
    a = F._find(part(d2, "드럼"), "bore_d")
    ok(".hutia 저장 → 열기 뒤 3D 주석 남음", len(part(d2, "드럼")["fta"]) == len(part(d, "드럼")["fta"]) and a["tol"] == [0.2, 0.0] and a.get("user"), a)
    sh = DA.auto_part_sheet(d2, "드럼")
    ok("열어서 그린 도면도 같은 공차", "안지름 Ø73 +0.2/0" in sh.meta["dims"] and "원주 흔들림 0.05 | B" in sh.meta["gdt"])


def refresh():
    d = S["d2"]
    p = next(q for q in d["params"] if q["name"] == "strainer_d")
    old = p["expr"]; p["expr"] = "50"
    F.refresh(d, "드럼"); F.refresh(d, "스트레이너")
    st = part(d, "스트레이너"); dr = part(d, "드럼")
    ok("모양이 바뀌면 다시 찾아 값 고침(스트레이너 Ø50 · 드럼 안 Ø75)", F._find(st, "outer_d")["value"] == 50 and F._find(dr, "bore_d")["value"] == 75,
       (F._find(st, "outer_d")["text"], F._find(dr, "bore_d")["text"]))
    ok("사람이 정한 공차는 그대로", F._find(dr, "bore_d")["tol"] == [0.2, 0.0] and F._find(dr, "runout", "gdt")["value"] == 0.05)
    p["expr"] = old
    F.refresh(d, "드럼"); F.refresh(d, "스트레이너")


def stack():
    d = L.make("착즙기 4종 세트")
    F.auto_annotate(d, "드럼"); F.auto_annotate(d, "스트레이너")
    st = F.stackup(d)
    # 손 계산: 반경 틈 평균 (73-48)/2 = 12.5, 반쪽 = 0.3/2 + 0.3/2 + 0.1/2 + 0.1/2 + 0.05 = 0.45, RSS = √(.15²+.15²+.05²+.05²+.05²)
    rss = math.sqrt(0.15 ** 2 * 2 + 0.05 ** 2 * 3)
    ok("기본 — 최악값 12.5 ± 0.45 (손 계산)", abs(st["worst_min"] - 12.05) < 1e-9 and abs(st["worst_max"] - 12.95) < 1e-9, (st["worst_min"], st["worst_max"]))
    ok("기본 — RSS 12.5 ± √Σ (손 계산)", abs(st["rss_min"] - (12.5 - rss)) < 1e-6, (st["rss_min"], 12.5 - rss))
    ok("기본 — 경고 없음", st["ok"] and not st["warnings"])
    S["st_default"] = st
    # 빠듯하게: 스트레이너 Ø72.5(드럼 78 고정) → 명목 틈 0.25
    d2 = L.make("착즙기 4종 세트")
    for q in d2["params"]:
        if q["name"] == "strainer_d": q["expr"] = "72.5"
        if q["name"] == "drum_d": q["expr"] = "78"
    F.auto_annotate(d2, "드럼"); F.auto_annotate(d2, "스트레이너")
    st2 = F.stackup(d2)
    ok("빠듯 — 명목 틈 0.25", abs(st2["nominal_gap"] - 0.25) < 1e-6, st2["nominal_gap"])
    ok("빠듯 — 최악값 0.25 - 0.45 = -0.20 → 경고", abs(st2["worst_min"] + 0.2) < 1e-9 and not st2["ok"] and "최악값" in st2["warnings"][0], st2["warnings"])
    ok("빠듯 — RSS 는 0 위(0.021)", st2["rss_min"] > 0 and abs(st2["rss_min"] - (0.25 - rss)) < 1e-6, st2["rss_min"])
    S["st_tight"] = st2
    # 3D 에서 공차를 좁히면 쌓임도 바로 바뀜: 드럼 +0.1/0 · 스트레이너 0/-0.1 · 흔들림 0.05 둘 · 조립 0.02
    F.set_tol(d2, "드럼", "bore_d", (0.1, 0.0)); F.set_tol(d2, "스트레이너", "outer_d", (0.0, -0.1))
    F.set_gdt(d2, "드럼", "runout", 0.05); F.set_gdt(d2, "스트레이너", "runout", 0.05)
    st3 = F.stackup(d2, asm_ecc=0.02)
    # 평균 = (73.05 - 72.45)/2 = 0.30, 반쪽 = .025+.025+.025+.025+.02 = 0.12 → 최악 최소 0.18
    ok("공차 좁히면 최악값 0.18 → 통과", abs(st3["worst_min"] - 0.18) < 1e-9 and st3["ok"], (st3["mean_gap"], st3["worst_min"]))
    S["st_fixed"] = st3
    lines = []
    for title, s in (("기본(Ø73 · Ø48)", st), ("빠듯(Ø73 · Ø72.5, 일반 공차)", st2), ("빠듯 + 3D 공차 좁힘", st3)):
        lines += [f"■ {title}"] + F.stack_lines(s) + [""]
    open(os.path.join(OUT, "stackup.txt"), "w", encoding="utf-8").write("\n".join(lines))
    F.export_csv(st2, os.path.join(OUT, "stackup_tight.csv"))
    F.export_csv(st, os.path.join(OUT, "stackup_default.csv"))
    ok("쌓임 표 CSV · TXT", os.path.getsize(os.path.join(OUT, "stackup_tight.csv")) > 200)
    print("\n".join(lines))


SYM = {"flatness": "⏥", "parallelism": "∥", "runout": "↗", "perpendicularity": "⊥", "concentricity": "◎", "position": "⌖"}


def picture():
    """3D 주석 화면 — 드럼(반 잘라 속이 보이게) · 스트레이너, 면에 붙은 치수 · 공차 틀 · 데이텀."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    import cadquery as cq
    plt.rcParams["font.family"] = ["Malgun Gothic", "Segoe UI Symbol", "DejaVu Sans"]
    d = S["d2"]
    fig = plt.figure(figsize=(15, 8.4), dpi=110)
    fig.patch.set_facecolor("#e9edf5")
    for k, (n, col) in enumerate((("드럼", (0.62, 0.70, 0.82)), ("스트레이너", (0.80, 0.80, 0.70)))):
        ax = fig.add_axes([0.0 + 0.5 * k, 0.12, 0.5, 0.84], projection="3d"); ax.set_facecolor("#e9edf5")
        p = part(d, n); s = F._solid(d, p)
        bb = s.val().BoundingBox(); R = max(bb.xlen, bb.ylen) / 2 + 2
        half = s.cut(cq.Workplane("XY").box(R * 2.2, R * 2.2, bb.zlen * 3).translate((0, -R * 1.1, bb.center.z)))   # 앞쪽 반 덜어 냄
        v, tr = half.val().tessellate(0.4, 0.4)
        P = np.array([[q.x, q.y, q.z] for q in v]); T = np.array(tr)
        nrm = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        nrm /= (np.linalg.norm(nrm, axis=1)[:, None] + 1e-12)
        shade = 0.55 + 0.45 * np.clip(nrm @ np.array([0.3, -0.6, 0.75]), 0, 1)
        fc = [(col[0] * s_, col[1] * s_, col[2] * s_, 1.0) for s_ in shade]
        ax.add_collection3d(Poly3DCollection(P[T], facecolors=fc, edgecolor="none"))
        for a in p["fta"]:
            if a.get("status") != "ok":
                continue
            x, y, z = a["anchor"]
            y = min(y, 0.0) if a["kind"] != "datum" or a["key"] != "B" else y   # 잘라 낸 쪽(앞)은 단면 가장자리로
            if a["kind"] == "dim":
                off = {"height": (R * 0.9, 0, 0), "outer_d": (R * 0.7, 0, bb.zlen * 0.35), "bore_d": (-R * 0.9, 0, bb.zlen * 0.55),
                       "depth": (-R * 0.55, 0, bb.zlen * 0.75), "wall": (R * 0.6, 0, bb.zlen * 0.55), "floor": (R * 0.5, 0, -bb.zlen * 0.3)}[a["key"]]
                fcol, ec, txt = "white", "#1d6b2e", a["text"]
            elif a["kind"] == "gdt":
                off = {"flatness": (-R * 0.9, 0, -bb.zlen * 0.35), "parallelism": (R * 0.4, 0, bb.zlen * 0.35), "runout": (-R * 1.1, 0, -bb.zlen * 0.05),
                       "perpendicularity": (0, 0, bb.zlen * 0.45), "concentricity": (R * 0.3, 0, -bb.zlen * 0.55), "position": (-R * 0.3, 0, -bb.zlen * 0.6)}[a["key"]]
                parts_ = a["text"].split(" ", 1)[1].split(" | ")
                fcol, ec, txt = "#fff8e0", "#8a5a00", SYM[a["key"]] + " │ " + " │ ".join(parts_)
            else:
                off = (-R * 0.5, 0, -bb.zlen * 0.25) if a["key"] == "A" else (R * 0.95, 0, -bb.zlen * 0.2)
                fcol, ec, txt = "#dde8ff", "#1f3f9c", f"[{a['letter']}]"
            q = (x + off[0], y + off[1], z + off[2])
            ax.plot([x, q[0]], [y, q[1]], [z, q[2]], color=ec, lw=0.9)
            ax.scatter([x], [y], [z], color=ec, s=10, depthshade=False)
            ax.text(*q, txt, fontsize=8.2, color="black", ha="center", va="center", zorder=10,
                    bbox=dict(boxstyle="square,pad=0.25", fc=fcol, ec=ec, lw=0.9))
        ax.set_xlim(-R * 1.4, R * 1.4); ax.set_ylim(-R * 1.4, R * 1.4); ax.set_zlim(bb.zmin - bb.zlen * 0.7, bb.zmax + bb.zlen * 0.6)
        ax.set_box_aspect((1, 1, (bb.zlen * 2.3) / (R * 2.8))); ax.view_init(14, -78); ax.set_axis_off()
        ax.set_title(f"{n} — 3D 공차 · 주석 {len(p['fta'])}개 (초록 치수 · 노랑 기하공차 · 파랑 데이텀)", fontsize=10)
    st = S["st_tight"]; st0 = S["st_default"]; st3 = S["st_fixed"]
    tx = fig.add_axes([0.02, 0.0, 0.96, 0.13]); tx.axis("off")
    tx.text(0, 0.95, "공차 쌓임(반경 틈, mm)   "
            f"기본 Ø73↔Ø48: 최악 {st0['worst_min']:+.3f}~{st0['worst_max']:+.3f} · RSS {st0['rss_min']:+.3f}~{st0['rss_max']:+.3f} 통과   |   "
            f"빠듯 Ø73↔Ø72.5: 최악 {st['worst_min']:+.3f} 경고 · RSS {st['rss_min']:+.3f}   |   "
            f"3D 공차 좁힘: 최악 {st3['worst_min']:+.3f} 통과", fontsize=9.5, va="top", family="Malgun Gothic")
    tx.text(0, 0.45, "3D 주석은 part[\"fta\"] 로 .hutia 에 저장되고, 2D 도면(auto_part_sheet)은 같은 공차 글을 씁니다. "
            "이 그림은 저장 → 다시 연 파일에서 그렸습니다(드럼 Ø73 +0.2/0 · 흔들림 0.05 는 3D 에서 바꾼 값).", fontsize=8.5, va="top", color="#333333")
    pth = os.path.join(OUT, "fta_3d.png"); fig.savefig(pth, facecolor=fig.get_facecolor()); plt.close(fig)
    ok("3D 주석 화면 PNG", os.path.getsize(pth) > 50000, pth)


for n, f in [("3D 주석", annotate), ("도면과 같음", same_as_drawing), ("저장 · 열기", save_load), ("다시 찾기", refresh),
             ("공차 쌓임", stack), ("그림", picture)]:
    t(n, f)
print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
