# 곡면 설계 도구 자체 시험 — 잇기 상태 글 · 맞춤점 · 등뼈 선 · 꼬임 검사 · 경계 나누기 (박철중 2026-12-10)
import sys, os, time
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_gsd as G
t0 = time.time(); ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)

# 1 상태 글: 기준 넘으면 「접선 아님」(노랑), 많이 넘거나 꼬이면 빨강
t, l = G.g1_text({"G0": 0.0, "G1": 3.687}); check("꺾임 3.69° → 「접선 아님」 노랑", "접선 아님" in t and "0.5" in t and l == "warn", t)
t, l = G.g1_text({"G0": 0.0, "G1": 0.2}); check("꺾임 0.2° → 「접선 이어짐」 초록", "접선 이어짐" in t and l == "ok", t)
t, l = G.g1_text({"G0": 0.0, "G1": 7.0}); check("꺾임 7° → 빨강", l == "bad", t)
t, l = G.g1_text({"G0": 0.0, "G1": 0.1, "twist": 3}); check("꼬임 3곳 → 빨강 · 글에 꼬임", l == "bad" and "꼬임 3곳" in t, t)

# 2 시험 면: A = 바닥 띠(z0, y -10~0, x 0~100) · B = 위 띠(z 20, y 20~30, x 0~30) — 길이가 100 대 30
rect = lambda x0, x1, y0, y1, z: cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(x0, y0, z), cq.Vector(x1, y0, z), cq.Vector(x1, y1, z), cq.Vector(x0, y1, z)], close=True))
fa = rect(0, 100, -10, 0, 0); fb = rect(0, 30, 20, 30, 20)
ea = next(e for e in fa.Edges() if abs(e.Center().y) < 1e-6)
eb = next(e for e in fb.Edges() if abs(e.Center().y - 20) < 1e-6)
PA, TA, PB, TB = G.blend_sections(ea, eb, 21)
check("기본 짝: 같은 비율(가운데 A x50 ↔ B x15)", abs(PA[10][0] - 50) < 0.5 and abs(PB[10][0] - 15) < 0.5, f"{PA[10].round(1)} {PB[10].round(1)}")
# 맞춤점: A 의 x80 ↔ B 의 x15
PA, TA, PB, TB = G.blend_sections(ea, eb, 21, matches=[((80, 0, 0), (15, 20, 20))])
i = int(np.argmin(np.abs(PA[:, 0] - 80)))
check("맞춤점: A x80 ↔ B x15 짝", abs(PB[i][0] - 15) < 1.0, f"{PA[i].round(1)} ↔ {PB[i].round(1)}")
try:
    G.blend_sections(ea, eb, 21, matches=[((80, 0, 0), (5, 20, 20)), ((20, 0, 0), (25, 20, 20))]); bad_order = False
except RuntimeError as e:
    bad_order = "엇갈" in str(e)
check("맞춤점 순서가 엇갈리면 알림", bad_order)
# 등뼈 선: x 축을 따라 — 단면이 모두 x = 같은 값(등뼈에 수직)
spine = cq.Edge.makeLine(cq.Vector(-5, 10, 10), cq.Vector(105, 10, 10))
PA, TA, PB, TB = G.blend_sections(ea, eb, 15, spine=spine)
check("등뼈 선: 단면이 등뼈에 수직(A x = B x)", np.max(np.abs(PA[:, 0] - PB[:, 0])) < 0.3 and PA[:, 0].max() <= 30.5, f"최대 x 차 {np.max(np.abs(PA[:, 0] - PB[:, 0])):.3f}")
f, rep = G.blend(fa, ea, fb, eb, tension=1.0, spine=spine)
check("등뼈 선으로 잇기 → 면 · 꼬임 0", f is not None and rep["twist"] == 0 and f.Area() > 0, str(rep))

# 3 꼬임 검사: B 를 뒤집어 짝지으면(진행 거꾸로) 꼬임
PA = np.array([[x, 0, 0] for x in np.linspace(0, 100, 11)]); PB = np.array([[x, 20, 20] for x in np.linspace(30, 0, 11)])
check("진행이 거꾸로인 단면 → 꼬임", len(G.twist_check(PA, PB)) >= 9)
PB2 = np.array([[x, 20, 20] for x in np.linspace(0, 30, 11)])
check("같은 방향 단면 → 꼬임 없음", G.twist_check(PA, PB2) == [])
# 소용돌이: 앞쪽 B 점이 한곳에 몰리며 거꾸로 감
PB3 = PB2.copy(); PB3[1], PB3[2] = PB2[2], PB2[1]
check("앞쪽 단면 순서가 뒤집힌 곳만 꼬임", G.twist_check(PA, PB3) != [] and max(G.twist_check(PA, PB3)) <= 2, str(G.twist_check(PA, PB3)))

# 4 경계 나누기
e1, e2 = G.split_edge(ea, (40, 0.3, 0))
check("모서리 나누기 40 + 60", abs(e1.Length() + e2.Length() - 100) < 1e-6 and sorted([round(e1.Length()), round(e2.Length())]) == [40, 60])
arc = cq.Edge.makeThreePointArc(cq.Vector(0, 0, 0), cq.Vector(10, 10, 0), cq.Vector(20, 0, 0))
a1, a2 = G.split_edge(arc, (10, 10, 0))
check("호 나누기 → 원래 곡선 그대로(반으로)", abs(a1.Length() - a2.Length()) < 1e-6 and a1.geomType() == "CIRCLE")
try:
    G.split_edge(ea, (0, 0, 0)); endp = False
except RuntimeError as e:
    endp = "끝점" in str(e)
check("끝점을 누르면 알림", endp)

# 5 스스로 접힘 · 등뼈 촘촘히 · 면 이음 필렛 · 곡면 띄우기 (2026-12-10 2차)
import math, json
EX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "gsd")
Sw = cq.importers.importStep(os.path.join(EX, "wing_swirl_part.step")).val(); Ew = Sw.Edges()
PKw = json.load(open(os.path.join(EX, "wing_swirl_pick.json"), encoding="utf-8"))["pick"][0]
nw = lambda c: min(range(len(Ew)), key=lambda i: (Ew[i].Center() - cq.Vector(*c)).Length)
ewa, ewb = Ew[nw(PKw["wall_bottom"])], Ew[nw(PKw["floor_edge"])]
own = lambda e: next(f for f in Sw.Faces() if any(e.isSame(x) for x in f.Edges()))
PA, _, PB, _ = G.blend_sections(ewa, ewb, 41)
f, rp = G.blend(own(ewa), ewa, own(ewb), ewb, tension=0.5)
check("날개 앞 소용돌이: 단면선 엇갈림은 0 인데 접힘을 잡음", G.twist_check(PA, PB) == [] and rp["fold"] > 0, str(rp.get("fold_at")))
check("접힘 → 글에 「접힘」 · 빨강", "접힘" in G.g1_text(rp)[0] and G.g1_text(rp)[1] == "bad")
hook = cq.Edge.makeSpline([cq.Vector(*q) for q in [(12, 22, 20), (2, 26, 20), (8, 31, 20), (30, 32, 20), (65, 32, 20), (100, 32, 20)]])
B1 = cq.Face.makeRuledSurface(hook, hook.translate(cq.Vector(0, 0, 12)))
eh = next(e for e in B1.Edges() if e.geomType() == "BSPLINE" and abs(e.Center().z - 20) < 1e-3)
sp2 = cq.Edge.makeLine(cq.Vector(-5, 16, 10), cq.Vector(105, 16, 10))
PA2, _, _, _ = G.blend_sections(ea, eh, 41, spine=sp2)
f, rp = G.blend(fa, ea, B1, eh, spine=sp2)
check("등뼈 선 급한 굽이: 단면이 늘고(41→) 꺾임 0.5° 안", len(PA2) > 41 and rp["G1"] <= 0.5 and rp["fold"] == 0, f"단면 {len(PA2)} · {rp['G1']:.2f}°")
wall = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(0, 0, 0), cq.Vector(100, 0, 0), cq.Vector(100, 0, 40), cq.Vector(0, 0, 40)], close=True))
floor = rect(0, 100, 0, 60, 0)
sh, rp = G.shape_fillet(floor, wall, 5.0)
check("면 이음 필렛 R5: 둥근 면 785.4 · 두 면 잘림 5500/3500 · 접선", sorted(round(x.Area(), 1) for x in sh.Faces()) == [785.4, 3500.0, 5500.0] and rp["G1"] < 0.5, str(rp))
sh, rp = G.shape_fillet(floor, wall, 5.0, trim=False)
check("면 이음 필렛 자르기 끔 → 둥근 면만", len(sh.Faces()) == 1)
try:
    G.shape_fillet(rect(0, 10, 0, 10, 0), rect(0, 10, 0, 10, 50), 5.0); far = False
except RuntimeError as e:
    far = "닿지 않" in str(e)
check("멀리 떨어진 두 면 → 「공이 닿지 않습니다」", far)
cyl = next(x for x in cq.Solid.makeCylinder(10, 30).Faces() if x.geomType() == "CYLINDER")
r, rp = G.offset_surface(cyl, 3.0)
check("곡면 띄우기 +3 → 반지름 13", r is not None and abs(r.Area() - 2 * math.pi * 13 * 30) < 1.0 and rp["bad"] == 0)
r, rp = G.offset_surface(cyl, -5.0)
check("곡면 띄우기 −5 → 반지름 5", r is not None and abs(r.Area() - 2 * math.pi * 5 * 30) < 1.0)
r, rp = G.offset_surface(cyl, -12.0)
check("곡면 띄우기 −12(반지름 10 보다 큼) → 못 띄움 · 자리 점", r is None and rp["bad"] > 50 and rp["worst"] < 0, str({k: rp[k] for k in ("bad", "worst")}))
print(f"\n자체 시험 {sum(ok)}/{len(ok)} 통과 ({time.time() - t0:.1f}초)")
sys.exit(0 if all(ok) else 1)
