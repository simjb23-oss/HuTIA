# 역설계 더하기(카티아 DSE/QSR 쪽) 시험 — cadquery 로 만든 알려진 입체를 STL 로 내보내고, 잡음(σ 0.02mm)을 넣어 되찾는다.
#   잡음: 정규 σ 0.02mm(흔들림 길이 3σ=0.06mm 넘는 꼬리는 자름) + 시험에 따라 1% 큰 이상점(2~5mm 튐).
#   python selftest_reverse_more.py   (PYTHONIOENCODING=utf-8)
import os, sys, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cadquery as cq
import hutia_reverse_more as RM

T0 = time.time()
OUT = RM.OUT; os.makedirs(OUT, exist_ok=True)
STL = os.path.join(OUT, "stl"); os.makedirs(STL, exist_ok=True)
ok = bad = 0
SIG = 0.02


def chk(name, cond, info=""):
    global ok, bad
    print(("OK  " if cond else "FAIL"), name, "—", info, f"[{time.time() - T0:.1f}s]", flush=True)
    ok += bool(cond); bad += (not cond)


def stl_of(shape, name, tol=0.005, ang=0.05):
    p = os.path.join(STL, name + ".stl"); RM.export_stl(shape, p, tol, ang); return RM.read_stl(p)


def cloud(shape, name, n=30000, seed=1, outliers=0.0):
    V, T = stl_of(shape, name)
    P, _ = RM.sample_mesh(V, T, n, seed)
    Q, badm = RM.add_noise(P, SIG, seed + 100, outliers=outliers)
    return Q, badm


def noisy_mesh(shape, name, seed=5, tol=0.005, ang=0.05):
    V, T = stl_of(shape, name, tol, ang)
    return RM.add_noise(V, SIG, seed)[0], T


def rotz_tilt(s, deg=25.0, axis=(1, 1, 0), move=(3.0, -2.0, 5.0)):
    return s.rotate(cq.Vector(0, 0, 0), cq.Vector(*axis), deg).translate(cq.Vector(*move))


def true_axis(deg=25.0, axis=(1, 1, 0), move=(3.0, -2.0, 5.0)):
    k = np.array(axis, float); k /= np.linalg.norm(k); t = math.radians(deg); z = np.array([0, 0, 1.0])
    a = z * math.cos(t) + np.cross(k, z) * math.sin(t) + k * (k @ z) * (1 - math.cos(t))
    return np.array(move, float), a


# ── 알려진 입체 ──
box = cq.Workplane().box(40, 30, 20).val()
cyl = cq.Workplane().circle(12).extrude(30).val()
sph = cq.Workplane().sphere(15).val()
cone = cq.Solid.makeCone(15, 5, 30)
shaft = (cq.Workplane().circle(10).extrude(20).faces(">Z").workplane().circle(6).extrude(25)
         .faces(">Z").workplane().circle(4).extrude(15)).val()
plate = cq.Workplane().box(40, 30, 8).edges("|Z").fillet(5).val()
screw = (cq.Workplane("XZ").moveTo(0, 0).lineTo(20, 0).lineTo(20, 10).lineTo(8, 35)
         .threePointArc((8 * math.cos(math.pi / 4), 35 + 8 * math.sin(math.pi / 4)), (0, 43)).close()
         .revolve(360, (0, 0, 0), (0, 1, 0))).val()
drum = (cq.Workplane().circle(30).extrude(40).faces(">Z").workplane().circle(28).cutBlind(-37)).val()

# ═══ 1) 읽기 · 거르기 ═══
V, T = stl_of(box, "box")
chk("STL 읽기: 상자 꼭짓점 8 · 삼각형 12 · 크기 40×30×20", len(V) == 8 and len(T) == 12 and np.allclose(np.ptp(V, 0), [40, 30, 20], atol=1e-4),
    f"{len(V)}점 {len(T)}삼각 {np.ptp(V, 0)}")
Pc, badm = cloud(shaft, "shaft", 30000, 2, outliers=0.01)
keep = RM.remove_outliers(Pc)
dtrue, _ = RM.deviation(shaft, Pc)   # 참 겉면까지 거리 — 이상점이 우연히 겉면 가까이 떨어졌으면 해가 없다
left = keep & badm & (np.abs(dtrue) > 0.07)
chk("잡음 점 거르기: 겉면에서 뜬 이상점 다 버림 · 제 점 97%↑ 남김 · 남은 점 모두 겉면 0.07mm 안",
    left.sum() == 0 and keep[~badm].mean() >= 0.97 and np.abs(dtrue[keep]).max() <= 0.07,
    f"이상점 {badm.sum()} 중 버림 {(~keep[badm]).sum()}(남은 것은 겉면 0.07 안) · 제 점 남김 {keep[~badm].mean():.4f} · 남은 점 최대 {np.abs(dtrue[keep]).max():.4f}")
D = RM.voxel_downsample(Pc[keep], 0.5)
from scipy.spatial import cKDTree
dd, _ = cKDTree(D).query(D, 2)
chk("다운샘플(0.5mm 칸): 점 줄고 최소 간격 > 0.1mm", len(D) < 0.6 * keep.sum() and np.median(dd[:, 1]) > 0.25, f"{keep.sum()} → {len(D)} · 간격 중앙 {np.median(dd[:, 1]):.3f}")
xyz = os.path.join(STL, "shaft.xyz"); RM.write_points(xyz, D[:500])
chk("점군 XYZ 읽기 되돌림", np.allclose(RM.read_points(xyz), D[:500], atol=1e-4))

# ═══ 2) 단면 → 선 · 호 → 스케치 ═══
Vb, Tb = noisy_mesh(box, "box_n")
S = RM.section(Vb, Tb, (0, 0, 0.3), (0, 0, 1), tol=0.1)
G = S[0]["curves"]; L = sorted(g["length"] for g in G)
chk("상자 단면: 선 4 · 길이 30,30,40,40 (±0.05)", len(S) == 1 and len(G) == 4 and all(g["kind"] == "line" for g in G)
    and np.allclose(L, [30, 30, 40, 40], atol=0.05), str(np.round(L, 3)))
Vc, Tc = noisy_mesh(cyl, "cyl_n")
S = RM.section(Vc, Tc, (0, 0, 15), (0, 0, 1), tol=0.1); G = S[0]["curves"]
chk("원통 단면: 원 1 · r12 (±0.05)", len(G) == 1 and G[0]["kind"] == "circle" and abs(G[0]["r"] - 12) < 0.05, RM.curves_text(G))
Vp, Tp = noisy_mesh(plate, "plate_n")
Sp = RM.section(Vp, Tp, (0, 0, 0.2), (0, 0, 1), tol=0.1); Gp = Sp[0]["curves"]
lines = sorted(g["length"] for g in Gp if g["kind"] == "line"); arcs = [g for g in Gp if g["kind"] == "arc"]
chk("둥근 판 단면: 선 4 + 호 4 · 선 20,20,30,30 · 호 r5 · 90° (±0.05)",
    len(lines) == 4 and len(arcs) == 4 and np.allclose(lines, [20, 20, 30, 30], atol=0.05)
    and all(abs(g["r"] - 5) < 0.05 and abs(abs(g["sweep"]) - 90) < 1.0 for g in arcs),
    f"선 {np.round(lines, 3)} 호 r {[round(g['r'], 3) for g in arcs]}")
sk, sok, serr = RM.to_sketch(Gp, True)
chk("스케치: 선 4 · 호 4 · 일치 구속 8 · 접함 8 · 풀림", len(sk.lines) == 4 and len(sk.arcs) == 4
    and sum(c[0] == "coincident" for c in sk.cons) == 8 and sum(c[0] == "tangent" for c in sk.cons) == 8 and sok,
    f"구속 {len(sk.cons)} 잔차 {serr:.1e}")
Vs, Ts = noisy_mesh(shaft, "shaft_n")
Ss = RM.section(Vs, Ts, (0, 0, 0), (0, -1, 0), xdir=(1, 0, 0), tol=0.1); Gs = Ss[0]["curves"]
vr = sorted(abs(g["p0"][0] + g["p1"][0]) / 2 for g in Gs if g["kind"] == "line" and abs(g["p1"][0] - g["p0"][0]) < 0.2)
hz = sorted({round(float(g["p0"][1]), 3) for g in Gs})
chk("계단 축 세로 단면: 선 12 · 세로선 반지름 4,4,6,6,10,10 · 꼭짓점 높이 0/20/45/60 (±0.05)",
    len(Gs) == 12 and all(g["kind"] == "line" for g in Gs) and np.allclose(vr, [4, 4, 6, 6, 10, 10], atol=0.05)
    and all(min(abs(v - t) for t in (0, 20, 45, 60)) < 0.05 for v in hz), f"세로선 반지름 {np.round(vr, 3)}")
RM.curves_png([S["curves"] for S in Sp], os.path.join(OUT, "section_plate.png"), "둥근 판 z=4.2 단면 → 선 · 호", points=Sp[0]["p2"])
RM.curves_png([S["curves"] for S in Ss], os.path.join(OUT, "section_shaft.png"), "계단 축 세로 단면 → 선", points=Ss[0]["p2"])

# ═══ 3) 기본 형상 인식 ═══
def prims(shape, name, n=25000, seed=3):
    P, _ = cloud(shape, name, n, seed)
    S = RM.detect_primitives(P, tol=0.05)
    print("   ", name, "\n   " + RM.primitives_text(S).replace("\n", "\n   ")); return P, S

P, S = prims(box, "box")
pl = [g for g in S if g["kind"] == "plane"]
offs = sorted(round(abs(g["normal"] @ g["center"]), 3) for g in pl)
nerr = max(min(RM.angle_between(g["normal"], e) for e in np.eye(3)) for g in pl)
chk("상자: 평면 6 · 법선 0.5° · 거리 10/15/20 (±0.05)", len(S) == 6 and len(pl) == 6 and nerr < 0.5
    and np.allclose(offs, [10, 10, 15, 15, 20, 20], atol=0.05), f"{offs} 법선 오차 {nerr:.3f}°")
P, S = prims(cyl, "cyl")
c = [g for g in S if g["kind"] == "cylinder"]
chk("원통: 원통 1(r12 ±0.05 · 축 0.5° · 축 위치 0.05) + 평면 2", len(c) == 1 and sum(g["kind"] == "plane" for g in S) == 2
    and abs(c[0]["radius"] - 12) < 0.05 and RM.angle_between(c[0]["axis"], (0, 0, 1)) < 0.5
    and RM.line_dist(c[0]["center"], c[0]["axis"], (0, 0, 0)) < 0.05,
    f"r {c[0]['radius']:.4f} 각 {RM.angle_between(c[0]['axis'], (0, 0, 1)):.3f}°" if c else "")
P, S = prims(sph, "sph")
chk("구: 구 1 · r15 · 중심 (±0.05)", len(S) == 1 and S[0]["kind"] == "sphere" and abs(S[0]["radius"] - 15) < 0.05
    and np.linalg.norm(S[0]["center"]) < 0.05, f"r {S[0]['radius']:.4f} 중심 {np.round(S[0]['center'], 4)}")
P, S = prims(cone, "cone")
k = [g for g in S if g["kind"] == "cone"]
ha = math.degrees(math.atan(10 / 30))
ok_c = len(k) == 1 and abs(k[0]["half_angle"] - ha) < 0.5 and RM.angle_between(k[0]["axis"], (0, 0, 1)) < 0.5 \
    and RM.line_dist(k[0]["apex"], k[0]["axis"], (0, 0, 0)) < 0.05
if k:  # 꼭지 = (0,0,45) · z=0 에서 반지름 15
    g = k[0]; h0 = (np.array([0, 0, 0.0]) - g["apex"]) @ g["axis"]; r0 = abs(h0) * math.tan(math.radians(g["half_angle"]))
    ok_c = ok_c and abs(r0 - 15) < 0.05
chk("원뿔: 원뿔 1(반각 18.435° ±0.5 · 축 0.5° · 밑 반지름 15 ±0.05) + 평면 2", ok_c and sum(g["kind"] == "plane" for g in S) == 2,
    f"반각 {k[0]['half_angle']:.3f} 밑 r {r0:.4f}" if k else "")
P, S = prims(shaft, "shaft", 30000)
rs = sorted(round(g["radius"], 3) for g in S if g["kind"] == "cylinder")
chk("계단 축: 원통 3(r4/6/10 ±0.05) + 평면 4", len(rs) == 3 and np.allclose(rs, [4, 6, 10], atol=0.05)
    and sum(g["kind"] == "plane" for g in S) == 4, f"{rs}")
RM.primitives_png(P, S, os.path.join(OUT, "primitives_shaft.png"), "계단 축 점군 → 원통 3 · 평면 4")
q0, a0 = true_axis()
P, S = prims(rotz_tilt(cyl), "cyl_tilt")
c = [g for g in S if g["kind"] == "cylinder"]
chk("기운 원통(25° 기울임 · 옮김): 축 0.5° · 위치 0.05 · r 0.05", len(c) == 1 and RM.angle_between(c[0]["axis"], a0) < 0.5
    and RM.line_dist(c[0]["center"], c[0]["axis"], q0) < 0.05 and abs(c[0]["radius"] - 12) < 0.05,
    f"각 {RM.angle_between(c[0]['axis'], a0):.3f}° 위치 {RM.line_dist(c[0]['center'], c[0]['axis'], q0):.4f}" if c else "")

# ═══ 4) 회전체 재구성 ═══
def revo(shape, name, tilt=True, n=40000, seed=7, outliers=0.0):
    s = rotz_tilt(shape) if tilt else shape
    P, badm = cloud(s, name, n, seed, outliers)
    P = P[RM.remove_outliers(P)]
    R = RM.reconstruct_revolve(P, 0.05)
    d, st = RM.deviation(R["solid"], P)
    vol = R["solid"].Volume(); dv = 100 * (vol - shape.Volume()) / shape.Volume()
    print(f"    {name}: 단면 곡선 {len(R['loops'][0])} · 부피 {vol:.1f} / {shape.Volume():.1f} ({dv:+.3f}%) · 편차 {st}")
    print("   " + RM.curves_text(R["loops"][0]).replace("\n", "\n   "))
    return P, R, d, st, dv

P, R, d, st, dv = revo(shaft, "shaft_rev", outliers=0.01)
chk("계단 축(기울임 · 이상점 1%): 축 0.5° · 위치 0.05", RM.angle_between(R["axis"], a0) < 0.5 and RM.line_dist(R["axis_point"], R["axis"], q0) < 0.05,
    f"각 {RM.angle_between(R['axis'], a0):.4f}° 위치 {RM.line_dist(R['axis_point'], R['axis'], q0):.4f}")
chk("계단 축 회전 재구성: 선 7(축 선 포함) · 부피 1% 안", len(R["loops"]) == 1 and len(R["loops"][0]) == 7 and abs(dv) < 1.0, f"{dv:+.3f}%")
chk("계단 축 편차: 최대 < 0.1mm", st["max"] < 0.1, f"평균 {st['mean']:.4f} 95% {st['p95']:.4f} 최대 {st['max']:.4f}")
RM.deviation_png(P, d, os.path.join(OUT, "deviation_shaft.png"), "계단 축 재구성 ↔ 점군", stats=st)
RM.curves_png(R["loops"], os.path.join(OUT, "profile_shaft.png"), "계단 축 자오선 단면(ρ,h)", points=R["R"])
P, R, d, st, dv = revo(screw, "screw_rev")
na = sum(g["kind"] == "arc" for g in R["loops"][0])
chk("스크류 몸통(원뿔+반구 끝): 호 1 · r8 · 부피 1% 안 · 편차 최대 < 0.1", na == 1 and abs(dv) < 1.0 and st["max"] < 0.1
    and any(g["kind"] == "arc" and abs(g["r"] - 8) < 0.05 for g in R["loops"][0]), f"{dv:+.3f}% · 최대 {st['max']:.4f}")
RM.deviation_png(P, d, os.path.join(OUT, "deviation_screw.png"), "스크류 몸통 재구성 ↔ 점군", stats=st)
RM.curves_png(R["loops"], os.path.join(OUT, "profile_screw.png"), "스크류 몸통 자오선 단면", points=R["R"])
P, R, d, st, dv = revo(drum, "drum_rev", tilt=False)
chk("드럼(컵 · 벽 2 · 바닥 3): 부피 1% 안 · 편차 최대 < 0.1", abs(dv) < 1.0 and st["max"] < 0.1, f"{dv:+.3f}% · 최대 {st['max']:.4f}")
RM.deviation_png(P, d, os.path.join(OUT, "deviation_drum.png"), "드럼 재구성 ↔ 점군", stats=st)
sk = R["sketches"][0]
chk("회전 단면 → 스케치(일치 구속 = 곡선 수)", sum(c[0] == "coincident" for c in sk.cons) == len(R["loops"][0]), f"구속 {len(sk.cons)}")

# ═══ 5) 편차 지도 ═══
wrong = cq.Workplane().circle(10.5).extrude(20).faces(">Z").workplane().circle(6).extrude(25).faces(">Z").workplane().circle(4).extrude(15).val()
Pw, _ = cloud(shaft, "shaft_w", 20000, 11)
dw, sw = RM.deviation(wrong, Pw)
lower = Pw[:, 2] < 19.5
chk("편차가 틀린 곳을 짚음(굵은 쪽 r +0.5 → 그 둘레 −0.5)", abs(np.median(dw[lower & (np.hypot(Pw[:, 0], Pw[:, 1]) > 9.5)]) + 0.5) < 0.03
    and np.median(np.abs(dw[~lower])) < 0.03, f"요약 {sw}")
png = os.path.join(OUT, "deviation_shaft.png")
chk("편차 PNG 만들어짐", os.path.exists(png) and os.path.getsize(png) > 20000, png)
print(f"{ok} 통과 / {bad} 실패 · {time.time() - T0:.1f}s")
