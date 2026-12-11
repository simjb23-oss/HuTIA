# hutia_continuity_map 자체 시험 (서버_일출 2026-12-11) — 이 폴더에서: python selftest_continuity_map.py
# PYTHONPATH 에 hu-cad/src(휴티아 원본)와 surf_quality 폴더가 있으면 원본 판정과 대조 시험도 한다.
import math, os, sys, json, time, tempfile
import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace
from OCP.BRepFill import BRepFill
from OCP.gp import gp_Pnt, gp_Pln
from OCP.STEPControl import STEPControl_Reader
import hutia_continuity_map as CM

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out"); os.makedirs(OUT, exist_ok=True)
results = []


def check(name, cond, info=""):
    results.append((name, bool(cond), info))
    print(("통과" if cond else "실패"), "·", name, "·", info)


def sew(faces, tol=1e-3):
    s = BRepBuilderAPI_Sewing(tol)
    for f in faces:
        s.Add(f)
    s.Perform()
    return cq.Shape.cast(s.SewedShape())


def rect_face(x0, x1, y0, y1, z=0.0):
    return BRepBuilderAPI_MakeFace(gp_Pln(), x0, x1, y0, y1).Face() if z == 0 else \
        cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True)).wrapped


# 1) 상자 — 모서리 12개 모두 「날카로움」, 매끈해야 할 이음 없음
box = cq.Workplane().box(20, 20, 20).val()
r = CM.analyze(box)
check("상자: 날카로운 모서리 12", r["count"]["SHARP"] == 12 and sum(r["count"][g] for g in CM.ORDER) == 0, CM.summary(r))

# 2) 모두 필렛한 상자 — 필렛-평면 · 필렛-구 이음은 G1(곡률이 0 → 1/r 로 뛴다), 꺾임 · 틈 0
fb = cq.Workplane().box(20, 20, 20).edges().fillet(2).val()
r = CM.analyze(fb)
c = r["count"]
check("필렛 상자: 모두 G1, 꺾임·틈·날카로움 0", c["G1"] > 0 and c["G0"] == 0 and c["GAP"] == 0 and c["SHARP"] == 0, CM.summary(r))
check("필렛 상자: ok(G1)=참 · ok(G2)=거짓", CM.ok(r, "G1") and not CM.ok(r, "G2"))
check("필렛 상자: 면 등급 모두 G1", set(r["faces"]) == {"G1"}, str(set(r["faces"])))

# 3) 원기둥 — 옆면 이음매는 G2, 위·아래 둘레는 날카로움
cyl = cq.Workplane().circle(10).extrude(30).val()
r = CM.analyze(cyl)
seam = [e for e in r["edges"] if e["kind"] == "seam"]
check("원기둥: 이음매 1개 G2", len(seam) == 1 and seam[0]["grade"] == "G2", f"seam={[(e['grade'], round(e['angle'], 4)) for e in seam]}")
check("원기둥: 둘레 2개 날카로움", r["count"]["SHARP"] == 2, CM.summary(r))

# 4) 한 원을 두 호로 나눈 옆면(G2) — 같은 반지름 호가 이어지면 곡률도 같다
p = (cq.Workplane("XY").moveTo(10, 0).threePointArc((7.0710678, 7.0710678), (0, 10))
     .threePointArc((-7.0710678, 7.0710678), (-10, 0)).close().extrude(15).val())
r = CM.analyze(p)
c = r["count"]
check("두 호 이음: G2 2곳(호-호), 날카로움 나머지", c["G2"] == 1 and c["G0"] == 0 and c["G1"] == 0, CM.summary(r))

# 5) 같은 반지름이 아닌 접하는 두 호(G1) — 반지름 10 → 5 접선 이음
q = (cq.Workplane("XY").moveTo(0, 0).lineTo(10, 0).radiusArc((0, 10), -10).radiusArc((-5, 5), -5).close())
try:
    s5 = q.extrude(10).val()
    r = CM.analyze(s5)
    g1 = [e for e in r["edges"] if e["grade"] == "G1"]
    check("반지름 10→5 접선 이음: G1 있음", len(g1) >= 1, CM.summary(r))
except Exception as ex:
    check("반지름 10→5 접선 이음: G1 있음", False, f"모양 못 만듦 {ex}")

# 6) 3° 꺾인 판 → 꺾임(G0) · 30° 꺾인 판 → 날카로움
def bent(deg):
    a = math.radians(deg)
    pts = [(0, 0), (20, 0), (20 + 20 * math.cos(a), 20 * math.sin(a)), (20 + 20 * math.cos(a) - 2 * math.sin(a), 20 * math.sin(a) + 2 * math.cos(a)),
           (20 - 2 * math.tan(a / 2), 2), (0, 2)]
    return cq.Workplane("XY").polyline(pts).close().extrude(10).val()
r3 = CM.analyze(bent(3)); r30 = CM.analyze(bent(30))
check("3° 꺾인 판: 꺾임(G0) 2곳", r3["count"]["G0"] == 2, CM.summary(r3))
k = [e for e in r3["edges"] if e["grade"] == "G0"]
check("3° 꺾인 판: 꺾임 각 = 3.000°", k and all(abs(e["angle"] - 3) < 1e-3 for e in k), str([round(e["angle"], 5) for e in k]))
check("30° 꺾인 판: 꺾임 0 · 날카로움만", r30["count"]["G0"] == 0 and r30["count"]["SHARP"] == 18 and sum(r30["count"][g] for g in CM.ORDER) == 0, CM.summary(r30))
check("sharp_ang=2 로 바꾸면 3° 도 날카로움", CM.analyze(bent(3), sharp_ang=2)["count"]["G0"] == 0)

# 7) 틈 0.05mm — 높이가 다른 두 판을 허용 0.1 로 꿰맨 것
gp = sew([rect_face(0, 10, 0, 10), rect_face(10, 20, 0, 10, z=0.05)], tol=0.1)
r = CM.analyze(gp)
check("0.05mm 틈: 「틈」 1곳 · 열린 가장자리 6", r["count"]["GAP"] == 1 and r["count"]["OPEN"] == 6, CM.summary(r))
gg = [e for e in r["edges"] if e["grade"] == "GAP"]
check("0.05mm 틈: 잰 틈 0.05", gg and abs(gg[0]["gap"] - 0.05) < 1e-3, str([round(e["gap"], 5) for e in gg]))

# 8) 섞인 모서리 — 평면 + 꼬인 직선 곡면(z = 0.03·x·y). x 에서 꺾임 = atan(0.03x)
#    → 0.5° 문턱은 x = 0.2909, 5° 문턱은 x = 2.9163 (해석값). 이분법으로 찾은 자리와 대조.
e1 = BRepBuilderAPI_MakeEdge(gp_Pnt(0, 0, 0), gp_Pnt(10, 0, 0)).Edge()
e2 = BRepBuilderAPI_MakeEdge(gp_Pnt(0, 10, 0), gp_Pnt(10, 10, 3)).Edge()
ruled = BRepFill.Face_s(e1, e2)
mx = sew([rect_face(0, 10, -10, 0), ruled])
r = CM.analyze(mx)
inner = [e for e in r["edges"] if e["kind"] == "pair"]
check("섞인 모서리: 안쪽 이음 1개 · 섞임 표시", len(inner) == 1 and inner[0]["mixed"], CM.summary(r))
if inner:
    E = inner[0]
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    xs = []
    W = mx.wrapped
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    em = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(W, TopAbs_EDGE, em)
    cv = BRepAdaptor_Curve(TopoDS.Edge_s(em(E["edge"] + 1)))
    segs = E["segments"]
    order = [s[2] for s in segs]
    # 모서리 방향이 반대일 수 있으니 x 값으로 본다
    bx = sorted(cv.Value(s[1]).X() for s in segs[:-1])
    want = [math.degrees(0) or 0, 0][0]
    exp = [math.tan(math.radians(0.5)) / 0.03, math.tan(math.radians(5)) / 0.03]
    check("섞인 모서리: 구간 G2 → G0 → 날카로움 3개", sorted(order) == sorted(["G2", "G0", "SHARP"]), str(order))
    check("섞인 모서리: 바뀌는 자리 해석값과 0.01mm 안", len(bx) == 2 and all(abs(a - b) < 0.01 for a, b in zip(bx, exp)),
          f"찾음 {[round(x, 4) for x in bx]} · 해석 {[round(x, 4) for x in exp]}")
    check("섞인 모서리: 기본(sharp_frac=0.5) 등급 = 날카로움 + 섞임 표시", E["grade"] == "SHARP" and E["mixed"], E["grade"])
    E2 = [e for e in CM.analyze(mx, sharp_frac=0.999)["edges"] if e["kind"] == "pair"][0]
    check("섞인 모서리: sharp_frac=0.999 면 등급 = 꺾임(G0)", E2["grade"] == "G0", E2["grade"])
    fr = E["frac"]
    check("섞인 모서리: 길이 비율(날카로움 ≈ 70.8%)", abs(fr.get("SHARP", 0) - (10 - exp[1]) / 10) < 0.002, str({k: round(v, 4) for k, v in fr.items()}))

# 9) 열린 면 하나 — 가장자리 4개 「열림」
r = CM.analyze(cq.Face.makePlane(10, 10))
check("판 하나: 열린 가장자리 4", r["count"]["OPEN"] == 4, CM.summary(r))

# 10) 비다양체 — 면 3개가 한 모서리에
t3 = cq.Shape.cast(rect_face(0, 10, 0, 10)).fuse(cq.Shape.cast(rect_face(-10, 0, 0, 10)),
          cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(0, 10, 0), cq.Vector(0, 10, 10), cq.Vector(0, 0, 10)], close=True)))
r = CM.analyze(t3)
check("면 3개 모서리: 「여러 면」 1", r["count"]["MULTI"] == 1, CM.summary(r))

# 11) 내보내기 · cont_map 호환
r = CM.analyze(fb)
cp, jp = CM.to_csv(r, os.path.join(OUT, "fillet_box.csv")), CM.to_json(r, os.path.join(OUT, "fillet_box.json"))
d = json.load(open(jp, encoding="utf-8"))
check("csv · json 저장", os.path.getsize(cp) > 100 and len(d["edges"]) == len(r["edges"]))
cm = CM.to_cont_map(r, fb)
check("cont_map 모양 호환(키 · 한글 등급)", set(cm) == {"edges", "faces", "count", "n_faces"} and cm["edges"][0]["grade"] in ("G2", "G1", "꺾임(G0)", "틈", "날카로움", "열림"))

# 12) 원본 판정과 대조 — hutia_surface.continuity · surf_quality.cont_map (있을 때만)
try:
    import hutia_surface as SF
    import hutia_surf_quality as SQ
    def agree(shape, name):
        a = CM.analyze(shape); b = SQ.cont_map(shape)
        ka = {e["edge"]: CM.KO[e["grade"]] for e in a["edges"]}
        kb = {e["edge"]: e["grade"] for e in b["edges"]}
        diff = [(k, ka.get(k), kb.get(k)) for k in set(ka) | set(kb) if ka.get(k) != kb.get(k)]
        check(f"surf_quality.cont_map 과 모서리 등급 같음 · {name}", not diff, f"{len(ka)}개 중 다름 {diff[:5]}")
        return a, b
    for nm, s in [("필렛 상자", fb), ("원기둥", cyl), ("3° 판", bent(3)), ("30° 판", bent(30)), ("두 호", p)]:
        agree(s, nm)
    for nm in ["part029", "part043", "part053"]:
        fp = os.path.join(HERE, "src", nm + ".step")
        if os.path.exists(fp):
            rd = STEPControl_Reader(); rd.ReadFile(fp); rd.TransferRoots(); agree(cq.Shape.cast(rd.OneShape()), nm)
    try:
        pd, ed = SQ.map_polydata(fb, cm)
        check("surf_quality.map_polydata 에 to_cont_map 넣어 그리기", pd.GetNumberOfCells() > 0 and ed.GetNumberOfCells() > 0)
    except Exception as ex:
        check("surf_quality.map_polydata 에 to_cont_map 넣어 그리기", False, repr(ex))
except ImportError as ex:
    print("원본 대조 건너뜀:", ex)

# 13) 시험용 STEP — 시간 · 그림
for nm in ["part029", "part043", "part053"]:
    fp = os.path.join(HERE, "src", nm + ".step")
    if not os.path.exists(fp):
        continue
    rd = STEPControl_Reader(); rd.ReadFile(fp); rd.TransferRoots(); s = cq.Shape.cast(rd.OneShape())
    t = time.time(); r = CM.analyze(s); dt = time.time() - t
    CM.to_csv(r, os.path.join(OUT, nm + ".csv"))
    try:
        CM.png(s, os.path.join(OUT, nm + ".png"), r)
    except Exception as ex:
        print("그림 못 그림", ex)
    check(f"STEP {nm}: 끝까지 판정", not r["partial"] and len(r["edges"]) > 0, f"면 {r['n_faces']} · {CM.summary(r)} · {dt:.1f}초")

try:
    CM.png(fb, os.path.join(OUT, "fillet_box.png"), CM.analyze(fb)); CM.png(mx, os.path.join(OUT, "mixed_edge.png"), CM.analyze(mx, sharp_frac=0.999), view=(-20, 50))
    check("그림 저장(png)", os.path.getsize(os.path.join(OUT, "mixed_edge.png")) > 5000)
except Exception as ex:
    check("그림 저장(png)", False, repr(ex))

# 14) 꼭짓점 연속성
r = CM.analyze(box)
check("꼭짓점 · 상자: 8개 모두 날카로운 구석", r["vcount"]["VSHARP"] == 8 and len(r["vertices"]) == 8, CM.vertex_summary(r))
r = CM.analyze(fb)
vc = r["vcount"]
check("꼭짓점 · 필렛 상자: 모두 G1(법선 같음 · 곡률 다름), 꺾임 · 틈 0", vc["VG1"] == len(r["vertices"]) and vc["VG0"] == 0 and vc["VGAP"] == 0, CM.vertex_summary(r))
r = CM.analyze(p)
check("꼭짓점 · 두 호: 호-호 이음 끝 2곳 G2", r["vcount"]["VG2"] == 2 and r["vcount"]["VG0"] == 0, CM.vertex_summary(r))
r = CM.analyze(bent(3))
v0 = [v for v in r["vertices"] if v["grade"] == "VG0"]
check("꼭짓점 · 3° 판: 꺾임 4곳 · 각 3°", len(v0) == 4 and all(abs(v["angle"] - 3) < 1e-3 for v in v0), CM.vertex_summary(r))
r = CM.analyze(gp)
check("꼭짓점 · 0.05mm 틈: 이음 끝 2곳 「틈」", r["vcount"]["VGAP"] == 2, CM.vertex_summary(r))
r = CM.analyze(mx, sharp_frac=0.999)
vv = sorted([v for v in r["vertices"] if v["grade"] in ("VG2", "VG0")], key=lambda v: v["xyz"][0])
exp_a = math.degrees(math.atan(0.3))
vv = sorted([v for v in r["vertices"] if v["grade"] in ("VG2", "VG1", "VG0")], key=lambda v: v["xyz"][0])
# x=0: 법선은 같지만 꼬인 곡면은 대각 방향 법곡률이 ±0.03(꼬임) — 평면(0)과 달라 꼭짓점은 G1(모서리 가로 방향만 보는 이음 검사로는 G2)
check("꼭짓점 · 섞인 모서리: x=0 은 G1(꼬임 곡률), x=10 은 꺾임 16.70°", len(vv) == 2 and vv[0]["grade"] == "VG1" and abs(vv[0]["angle"]) < 1e-6 and vv[1]["grade"] == "VG0" and abs(vv[1]["angle"] - exp_a) < 1e-3,
      str([(round(float(v["xyz"][0]), 3), v["grade"], round(v["angle"], 4)) for v in vv]))
# 「모서리는 다 매끈한데 꼭짓점에서만 꺾인」 경우 — 원뿔(뿔 끝 = 특이점)
cone = cq.Solid.makeCone(10, 0, 20)
r = CM.analyze(cone)
check("꼭짓점 · 원뿔: 뿔 끝도 오류 없이 판정(면 하나뿐이라 날카로운 구석)", len(r["vertices"]) == 2 and r["vcount"]["VSHARP"] == 2, CM.vertex_summary(r))
vp = CM.vertices_to_csv(CM.analyze(fb), os.path.join(OUT, "fillet_box_vertices.csv"))
check("꼭짓점 csv 저장", os.path.getsize(vp) > 100)
r = CM.analyze(fb, vertices=False)
check("vertices=False 면 꼭짓점 안 봄", "vertices" not in r)

n_ok = sum(1 for _, o, _ in results if o)
print(f"\n결과 {n_ok}/{len(results)}")
sys.exit(0 if n_ok == len(results) else 1)
