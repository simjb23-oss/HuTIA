# DXF / DWG 읽기 · 쓰기 자가시험 (hutia_dxf)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_dxf.py
import sys, os, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ezdxf
from ezdxf import units
import hutia_dxf as D

bad = 0
n_ok = 0


def ok(n, c, m=""):
    global bad, n_ok
    if not c:
        bad += 1
    else:
        n_ok += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def near(a, b, t=1e-6):
    return math.dist(a, b) < t


TMP = tempfile.mkdtemp(prefix="hutia_dxf_")
F = os.path.join(TMP, "test.dxf")
FI = os.path.join(TMP, "inch.dxf")

# ── 시험 DXF 만들기 ──
doc = ezdxf.new("R2010"); doc.units = units.MM; msp = doc.modelspace()
for L in ("A", "B", "P", "S", "BLK", "E"):
    doc.layers.add(L)
msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
msp.add_arc((10, 5), 5, -90, 90, dxfattribs={"layer": "B"})             # (10,0) → (10,10), 선 끝과 맞닿음
msp.add_circle((50, 50), 8, dxfattribs={"layer": "A"})
msp.add_lwpolyline([(20, 0, 0), (30, 0, 1), (30, 10, 0)], format="xyb", dxfattribs={"layer": "P"})  # 선 + 반원(bulge 1)
msp.add_spline(fit_points=[(0, 20), (10, 25), (20, 20), (30, 25)], dxfattribs={"layer": "S"})
sp = msp.add_open_spline([(0, 40), (10, 50), (20, 40), (30, 50)], degree=3, dxfattribs={"layer": "S"})  # 제어점만
msp.add_ellipse((0, -50), major_axis=(20, 0), ratio=0.5, dxfattribs={"layer": "E"})
blk = doc.blocks.new("BOLT")
blk.add_circle((0, 0), 2); blk.add_line((0, 0), (5, 0))
msp.add_blockref("BOLT", (100, 0), dxfattribs={"layer": "BLK", "rotation": 90, "xscale": 2, "yscale": 2})
doc.saveas(F)

di = ezdxf.new("R2010"); di.units = units.IN
di.modelspace().add_line((0, 0), (1, 0)); di.modelspace().add_circle((2, 0), 0.5)
di.saveas(FI)

# ── 1. 읽기 ──
E = D.import_dxf(F)
by = lambda t, es=None: [e for e in (es or E) if e["type"] == t]
ok("선 개수 3 (LINE + 폴리선 곧은 칸 + 블록 안)", len(by("line")) == 3, len(by("line")))
ok("호 개수 2 (ARC + bulge)", len(by("arc")) == 2, len(by("arc")))
ok("원 개수 2 (CIRCLE + 블록 안)", len(by("circle")) == 2, len(by("circle")))
ok("스플라인 개수 3 (맞춤점 + 제어점 + 타원)", len(by("spline")) == 3, len(by("spline")))

arcs = by("arc")
bul = next((a for a in arcs if a["layer"] == "P"), None)
ok("bulge 1 → 중심 (30,5) 반지름 5 반원", bul is not None and near(bul["c"], (30, 5), 1e-6) and abs(bul["r"] - 5) < 1e-9
   and abs(D.ent_length(bul) - math.pi * 5) < 1e-6, bul)
ends = D.ent_ends(bul) if bul else []
ok("bulge 호 끝점 (30,0)→(30,10) 반시계", len(ends) == 2 and near(ends[0], (30, 0)) and near(ends[1], (30, 10)), ends)

bc = next((c for c in by("circle") if c["layer"] == "BLK"), None)
bl = next((l for l in by("line") if l["layer"] == "BLK"), None)
ok("INSERT 원: 위치 (100,0), 배율 2 → r 4, 레이어 BLK", bc is not None and near(bc["c"], (100, 0)) and abs(bc["r"] - 4) < 1e-9, bc)
ok("INSERT 선: 90° 돌림 · 2배 → (100,0)-(100,10)", bl is not None and near(bl["p0"], (100, 0)) and near(bl["p1"], (100, 10), 1e-6), bl)

fit = next(s for s in by("spline") if s["layer"] == "S" and s["fit"])
ok("맞춤점 스플라인 점 4개 그대로", len(fit["pts"]) == 4 and near(fit["pts"][2], (20, 20)), fit["pts"])
ctl = next(s for s in by("spline") if s["layer"] == "S" and not s["fit"])
ok("제어점 스플라인 → 끝점 (0,40)·(30,50) 지나는 근사", near(ctl["pts"][0], (0, 40)) and near(ctl["pts"][-1], (30, 50)) and len(ctl["pts"]) >= 16,
   (ctl["pts"][0], ctl["pts"][-1], len(ctl["pts"])))
el = next(s for s in by("spline") if s["layer"] == "E")
a_, b_ = 20, 10
ram = math.pi * (3 * (a_ + b_) - math.sqrt((3 * a_ + b_) * (a_ + 3 * b_)))
ok("타원 → 닫힌 곡선, 둘레 1% 안", el["closed"] and abs(D.ent_length(el) - ram) / ram < 0.01, (round(D.ent_length(el), 3), round(ram, 3)))
ok("레이어 이름 보존(A·B·P·S·E·BLK)", {e["layer"] for e in E} == {"A", "B", "P", "S", "E", "BLK"}, sorted({e["layer"] for e in E}))
ok("레이어 골라 읽기(layers=['A'])", len(D.import_dxf(F, layers=["A"])) == 2)

EI = D.import_dxf(FI)
li = by("line", EI)[0]; ci = by("circle", EI)[0]
ok("inch 단위 → mm (1in = 25.4mm)", abs(D.ent_length(li) - 25.4) < 1e-6 and near(ci["c"], (50.8, 0), 1e-6) and abs(ci["r"] - 12.7) < 1e-6,
   (D.ent_length(li), ci["c"], ci["r"]))

# ── 2. 스케치로 ──
sk = D.dxf_to_sketch(F)
ok("스케치 도형 수: 선 3 · 원 4(호 2 포함) · 호 2 · 스플라인 3", (len(sk.lines), len(sk.circles), len(sk.arcs), len(sk.splines)) == (3, 4, 2, 3),
   (len(sk.lines), len(sk.circles), len(sk.arcs), len(sk.splines)))
co = [c for c in sk.cons if c[0] == "coincident"]
ok("일치 구속 2개(선-호 · 폴리선 선-bulge 호)", len(co) == 2, co)
ok("일치 구속 점들이 정말 0.001mm 안", all(math.dist(sk.pts[a], sk.pts[b]) <= 0.001 for _, a, b in co))
good, err = sk.solve()
ok("불러온 스케치가 풀린다(구속 맞음)", good, err)
cl = [q for q in sk.splines if q[0] == q[-1]]
ok("닫힌 타원 = 닫힌 스케치 스플라인(첫 점 = 끝 점)", len(cl) == 1)

# 끝점 거리 0.0005 는 일치, 0.01 은 아님
d2 = ezdxf.new(); d2.units = units.MM; m2 = d2.modelspace()
m2.add_line((0, 0), (10, 0)); m2.add_line((10.0005, 0), (10, 10)); m2.add_line((10.01, 10), (0, 10))
F2 = os.path.join(TMP, "tol.dxf"); d2.saveas(F2)
ok("0.001mm 문턱: 0.0005 차이는 일치, 0.01 차이는 아님", len([c for c in D.dxf_to_sketch(F2).cons if c[0] == "coincident"]) == 1)

# 세 선이 한 점에서 → 구속 2개(겹치지 않게)
d3 = ezdxf.new(); d3.units = units.MM; m3 = d3.modelspace()
for x, y in ((10, 0), (0, 10), (-10, 0)):
    m3.add_line((0, 0), (x, y))
F3 = os.path.join(TMP, "star.dxf"); d3.saveas(F3)
ok("세 선 한 점 → 일치 구속 2개(겹침 없음)", len(D.dxf_to_sketch(F3).cons) == 2)

# ── 3. 왕복: 스케치 → DXF → 읽기 ──
R = os.path.join(TMP, "round.dxf")
D.sketch_to_dxf(sk, R)
E2 = D.import_dxf(R)
cnt = lambda es: {t: len(by(t, es)) for t in ("line", "arc", "circle", "spline", "point")}
ok("왕복 요소 종류 · 개수 같음", cnt(E2) == cnt(E), (cnt(E), cnt(E2)))


def sig(es):
    return sorted((e["type"], e["layer"], round(D.ent_length(e), 3)) for e in es)


s1, s2 = sig(D.sketch_elements(sk)), sig(E2)
ok("왕복 길이 0.001mm 안 · 레이어 같음", len(s1) == len(s2) and all(a[0] == b[0] and a[1] == b[1] and abs(a[2] - b[2]) <= 0.001 for a, b in zip(s1, s2)),
   [(a, b) for a, b in zip(s1, s2) if a != b][:3])
sk2 = D.dxf_to_sketch(R)
ok("왕복 스케치 점 좌표 0.001mm 안", len(sk2.pts) == len(sk.pts) and
   sorted(tuple(round(v, 3) for v in p) for p in sk2.pts) == sorted(tuple(round(v, 3) for v in p) for p in sk.pts))
ok("왕복 뒤 일치 구속 개수 같음", len([c for c in sk2.cons if c[0] == "coincident"]) == len(co))
ok("왕복 파일 단위 mm($INSUNITS=4)", ezdxf.readfile(R).header.get("$INSUNITS") == 4)

# 외톨이 점 · 사각형 왕복
from hutia_sketch import rect_sketch
rs, _ = rect_sketch(50, 30); rs.solve(); rs.point(7, 7)
R2 = os.path.join(TMP, "rect.dxf"); D.sketch_to_dxf(rs, R2)
E3 = D.import_dxf(R2)
ok("사각형 + 점 왕복: 선 4 · 점 1 · 둘레 160", len(by("line", E3)) == 4 and len(by("point", E3)) == 1 and abs(sum(D.ent_length(e) for e in E3) - 160) < 1e-6)
ok("공유 꼭짓점 사각형 → 다시 읽으면 일치 4개", len([c for c in D.dxf_to_sketch(R2).cons if c[0] == "coincident"]) == 4)

# ── 4. DWG ──
if D.find_oda() is None:
    dummy = os.path.join(TMP, "a.dwg"); open(dummy, "wb").write(b"AC1032")
    msg = None
    try:
        D.import_dxf(dummy)
    except D.DxfError as e:
        msg = str(e)
    ok("DWG 읽기: ODA 없음 → 설치 안내 문구", msg == D.DWG_MSG, msg)
    msg = None
    try:
        D.sketch_to_dxf(sk, os.path.join(TMP, "b.dwg"))
    except D.DxfError as e:
        msg = str(e)
    ok("DWG 쓰기: ODA 없음 → 같은 문구", msg == "DWG는 ODA File Converter(무료) 설치가 필요합니다", msg)
else:
    W = os.path.join(TMP, "w.dwg")
    D.sketch_to_dxf(sk, W)
    ok("DWG 쓰기 → 읽기 왕복(ODA 있음)", cnt(D.import_dxf(W)) == cnt(E))

print(f"\n{n_ok}/{n_ok + bad} 통과", "— 전부 통과" if bad == 0 else f"— 실패 {bad}")
sys.exit(1 if bad else 0)
