# 휴티아 0.6 곡면 자가시험 — 곡면 만들기 · 곡률 연속 필렛 · 점검 도구 + 합격 기준(착즙기 겉 커버 곡률 이어짐)
import sys, os, time, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
from OCP.gp import gp_Pnt, gp_Vec
import hutia_model as M
import hutia_surface as S
import juicer_cover as JC

bad = 0
def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

def smooth_rows(sh):
    """접선이 이어진 이음(꺾임 0.5° 아래) — 곡률까지 이어져야(G2) 할 자리. 설계상 모서리(꺾임 있는 곳)는 뺀다."""
    return [r for r in S.continuity(sh) if r["angle"] < 0.5 and r["gap"] < 0.01]

T0 = time.time()
# 1) 주기 곡면 이음매가 C2 — 양쪽 1 · 2차 미분이 같다
ws = [S.superellipse(60, 60, 2.0, 0), S.superellipse(62, 55, 2.6, 30), S.superellipse(58, 48, 3.0, 60), S.superellipse(46, 38, 2.6, 85)]
f = S.skin_surface(ws, apex=(0, 0, 100)); ad = S._Surf(f.wrapped).ad
worst = 0.0
for v in np.linspace(0.05, 0.95, 10):
    D = []
    for u in (ad.FirstUParameter(), ad.LastUParameter()):
        P = gp_Pnt(); a, b, c, d, e = gp_Vec(), gp_Vec(), gp_Vec(), gp_Vec(), gp_Vec(); ad.D2(u, v, P, a, b, c, d, e)
        D.append(np.array([a.X(), a.Y(), a.Z(), c.X(), c.Y(), c.Z()]))
    worst = max(worst, float(np.abs(D[0] - D[1]).max() / max(np.abs(D[0]).max(), 1)))
ok("곡면 로프트 이음매 C2(1 · 2차 미분 같음)", worst < 1e-6, f"상대 차 {worst:.2e}")
so = S.skin_solid(ws, apex=(0, 0, 100))
ok("곡면 로프트 → 닫힌 입체", so.isValid() and so.Volume() > 0, f"{so.Volume():,.0f} mm3")

# 2) 곡률 연속 필렛 — 곧은 · 원 · 오목 모서리, 보통 필렛은 G1 로 잡힌다
box = cq.Workplane().box(40, 30, 20)
e = box.edges("|Y").edges(">Z").edges(">X")
g = S.g2_blend(box, e.vals(), 6.0); rows = smooth_rows(g)
ok("G2 필렛 — 곧은 모서리", g.val().isValid() and rows and all(r["grade"] == "G2" for r in rows), f"{len(rows)}곳 G2")
fr = smooth_rows(e.fillet(4))
ok("보통 필렛은 G1(곡률 차 = 1/R) 로 잡힘", fr and all(r["grade"] == "G1" and abs(r["dk"] - 0.25) < 0.01 for r in fr), f"곡률 차 {fr[0]['dk']:.3f}")
cyl = cq.Workplane().circle(30).extrude(40)
g = S.g2_blend(cyl, cyl.edges(">Z").vals(), 5.0); rows = smooth_rows(g)
ok("G2 필렛 — 원 테두리(닫힌 모서리)", g.val().isValid() and rows and all(r["grade"] == "G2" for r in rows) and cyl.val().Volume() > g.val().Volume(),
   f"깎인 부피 {cyl.val().Volume() - g.val().Volume():.0f}")
u = cq.Workplane().box(80, 80, 5, centered=(True, True, False)).union(cq.Workplane().workplane(offset=3).circle(20).extrude(32))
ej = [x for x in u.edges().vals() if abs(x.Center().z - 5) < 1e-6 and x.geomType() == "CIRCLE"]
g = S.g2_blend(u, ej, 5.0); rows = smooth_rows(g)
ok("G2 필렛 — 오목 이음(채움)", g.val().isValid() and rows and all(r["grade"] == "G2" for r in rows) and g.val().Volume() > u.val().Volume(),
   f"채운 부피 {g.val().Volume() - u.val().Volume():.0f}")

# 3) 경계 곡면 · 면 메우기
pts = [(0, 0, 0), (40, 0, 5), (40, 30, 0), (0, 30, 8)]
eds = [S.spline([pts[0], (20, -3, 4), pts[1]]), S.spline([pts[1], (43, 15, 4), pts[2]]), S.spline([pts[2], (20, 33, 6), pts[3]]), S.spline([pts[3], (-3, 15, 3), pts[0]])]
bf = S.boundary_surface(eds)
ok("경계 곡면(스플라인 4개)", bf.isValid() and bf.Area() > 1000, f"넓이 {bf.Area():.0f}")
side = [x for x in so.Faces() if x.geomType() == "BSPLINE"][0]
cut = cq.Workplane(obj=so).cut(cq.Workplane().workplane(offset=70).box(200, 200, 60, centered=(True, True, False))).val()
top_edge = max([x for x in cut.Edges() if x.IsClosed()], key=lambda x: x.Center().z)
sf = [x for x in cut.Faces() if x.geomType() == "BSPLINE"][0]
ff, err = S.fill_surface([(top_edge, sf)], points=[(0, 0, 95)], cont="G1")
ok("면 메우기(G1 로 이웃 면에, 가운데 점 지남)", ff.isValid() and err["G1"] < 0.01, f"G0 오차 {err['G0']:.4f}mm · G1 오차 {err['G1']:.4f}rad")

# 4) 점검 도구
sph = cq.Workplane().sphere(20).val()
k = S.curvature_points(sph, [np.array([20.0, 0, 0]), np.array([0, 20.0, 0]), np.array([14.142, 0, 14.142])], [0, 0, 0])
ok("곡률 — 구 R20: 평균 |1/20| · 가우스 1/400", np.allclose(np.abs(k[:, 2]), 0.05, atol=1e-4) and np.allclose(k[:, 3], 0.0025, atol=1e-5),
   f"평균 {k[0, 2]:.4f} · 가우스 {k[0, 3]:.5f}")
th = np.linspace(0, math.pi, 200); N = np.stack([np.cos(th), np.zeros_like(th), np.sin(th)], 1)
z = S.zebra(N, (0, 0, -1), 12)
ok("제브라 줄무늬 값(0/1, 줄 여러 개)", set(np.unique(z)) == {0, 1} and int(np.abs(np.diff(z.astype(int))).sum()) >= 8, f"줄 바뀜 {int(np.abs(np.diff(z.astype(int))).sum())}번")

# 5) 합격: 착즙기 겉 커버 — 곡률이 이어지는가
t = time.time()
doc = JC.cover_doc(); env = M.eval_params(doc)[0]
s, err, _ = M.rebuild(doc["parts"][0], env=env)
rows = smooth_rows(s)
ok("겉 커버 만들기(곡면 로프트 · 속 비우기 · 투입구 · G2 필렛)", not err and s is not None and s.val().isValid(), f"{time.time() - t:.1f}초 · {s.val().Volume():,.0f} mm3")
ok("겉 커버 — 매끈한 이음이 모두 G2(곡률 이어짐)", rows and all(r["grade"] == "G2" for r in rows),
   f"{len(rows)}곳 · 최대 꺾임 {max(r['angle'] for r in rows):.3f}° · 최대 곡률 차 {max(r['dk'] for r in rows):.5f}/mm")
d0 = JC.cover_doc(with_fillet=False); p0 = d0["parts"][0]
s0, _, _ = M.rebuild(p0, env=env); es = s0.val().Edges()
i = max(range(len(es)), key=lambda k: (es[k].Center().z if es[k].IsClosed() else -1e9))
M.new_feature(p0, "fillet", r=3.5, edges=[M.edge_ref(s0, i)])
s1, e1, _ = M.rebuild(p0, env=env)
g1 = [r for r in smooth_rows(s1) if r["grade"] == "G1"] if s1 is not None and not e1 else []
ok("같은 자리에 OCC 보통 필렛: 못 걸거나 G1 으로 잡힘", bool(e1) or len(g1) >= 1,
   ("OCC 필렛이 이 곡면 테두리에서 실패: " + list(e1.values())[0]) if e1 else f"G1 {len(g1)}곳 · 곡률 차 {max(r['dk'] for r in g1):.3f}/mm")
for name, expr in (("cover_h", "120"), ("feed_d", "30"), ("cover_a", "66")):
    d2 = JC.cover_doc(); next(q for q in d2["params"] if q["name"] == name)["expr"] = expr
    s2, e2, _ = M.rebuild(d2["parts"][0], env=M.eval_params(d2)[0]); r2 = smooth_rows(s2) if s2 is not None else []
    ok(f"치수 바꿔도 G2 유지({name} → {expr})", not e2 and s2.val().isValid() and r2 and all(r["grade"] == "G2" for r in r2),
       f"{len(r2)}곳" + "".join(f" · {r['grade']} 꺾임{r['angle']:.3f}° 곡률차{r['dk']:.4f} 길이{r['len']:.1f}" for r in r2 if r["grade"] != "G2") + (f" 오류 {e2}" if e2 else ""))
p = os.path.join(tempfile.gettempdir(), "hutia_cover_test.hutia"); M.save(doc, p); d3 = M.load(p)
s3, e3, _ = M.rebuild(d3["parts"][0], env=M.eval_params(d3)[0])
ok("저장 · 열기 후 같은 모양", not e3 and abs(s3.val().Volume() - s.val().Volume()) < 1)
print(f"{time.time() - T0:.0f}초 —", "ALL PASS" if not bad else f"{bad} FAIL", flush=True)
sys.exit(1 if bad else 0)
