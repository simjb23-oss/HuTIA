# 쓸기(길잡이 · 등뼈 · 고정 방향) · 곡률 빗 · 이음 검사 자체 시험 (박철중 2026-12-10, 곽두팔 msg_b6b470a1 3·4)
import sys, os, math
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cadquery as cq
import hutia_gsd as G

ok = []
def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)
V = cq.Vector

def bent_path():
    """굽은 막대 길: 곧게 40 → R15 로 90° 굽이 → 곧게 45 (세 모서리, 접선 이어짐)."""
    l1 = cq.Edge.makeLine(V(0, 0, 0), V(40, 0, 0))
    arc = cq.Edge.makeThreePointArc(V(40, 0, 0), V(40 + 15 * math.sin(math.pi / 4), 15 - 15 * math.cos(math.pi / 4), 0), V(55, 15, 0))
    l2 = cq.Edge.makeLine(V(55, 15, 0), V(55, 60, 0))
    return [l1, arc, l2]

def surf_pts(s, k=15):
    vs, _ = s.tessellate(0.05, 0.2)
    return np.array([v.toTuple() for v in vs])

def dist_to(shape, P):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    return np.array([BRepExtrema_DistShapeShape(cq.Vertex.makeVertex(*map(float, p)).wrapped, shape.wrapped).Value() for p in P])

# ① 접선 사슬: 곧은 줄 하나를 고르면 굽이 · 다음 줄까지 이어진다
E = bent_path()
ch = G.tangent_chain(E[0], E)
check("① 접선 이어 고르기 — 곧게 · 굽이 · 곧게 세 모서리 한 줄", isinstance(ch, cq.Wire) and len(ch.Edges()) == 3, f"길이 {ch.Length():.2f}")
path = ch

# ② 둥근 막대(관): 원 단면 r3 + 길잡이 하나(= 등뼈) → 길에서 늘 3 mm
circ = cq.Edge.makeCircle(3, V(0, 0, 0), V(1, 0, 0))
s, rp = G.sweep_guided([circ], [path])
d = dist_to(path, surf_pts(s))
check("② 원 단면 쓸기 — 굽은 길에서 모두 3 mm(±0.03)", abs(d.min() - 3) < 0.03 and abs(d.max() - 3) < 0.03, f"{d.min():.4f}~{d.max():.4f} · 닫힘 {rp['closed']}")
check("② 단면 41개 · 크기 그대로", rp["sections"] == 41 and abs(rp["scale_min"] - 1) < 1e-9 and abs(rp["scale_max"] - 1) < 1e-9)

# ③ 네모 막대(8×4, 모서리 4개): 평평한 길이면 비틀림 없이 높이(z)가 ±2 그대로
rect = cq.Wire.makePolygon([V(0, -4, -2), V(0, 4, -2), V(0, 4, 2), V(0, -4, 2)], close=True).Edges()
s, rp = G.sweep_guided(rect, [path])
Z = np.vstack(rp["pts"])[:, 2]
check("③ 네모 단면(모서리 4개) 쓸기 — 비틀림 없음(z 가 ±2 안) · 면 4장", len(s.Faces()) == 4 and abs(Z.min() + 2) < 0.02 and abs(Z.max() - 2) < 0.02 and rp["twist"] < 0.5, f"z {Z.min():.3f}~{Z.max():.3f} · 돌아감 {rp['twist']:.2f}°")
end = rp["pts"][-1]; c_end = end.mean(0)
check("③ 끝 단면이 길 끝(55,60)에 서고 너비 8 · 높이 4", np.linalg.norm(c_end[:2] - [55, 60]) < 0.1 and abs(np.ptp(end[:, 0]) - 8) < 0.1 and abs(np.ptp(end[:, 2]) - 4) < 0.05,
      f"중심 {np.round(c_end, 2)} · 너비 {np.ptp(end[:, 0]):.2f}")

# ④ 길잡이 두 개: 벌어지는 두 레일 사이를 쓸면 단면이 같이 커진다(10 → 20)
g1 = cq.Edge.makeLine(V(0, -5, 0), V(50, -10, 0)); g2 = cq.Edge.makeLine(V(0, 5, 0), V(50, 10, 0))
prof = cq.Edge.makeThreePointArc(V(0, -5, 0), V(0, 0, 4), V(0, 5, 0))
s, rp = G.sweep_guided([prof], [g1, g2])
e = rp["pts"][-1]
check("④ 길잡이 둘 — 끝 단면 양 끝이 두 레일 끝에", np.linalg.norm(e[0] - [50, -10, 0]) < 0.05 and np.linalg.norm(e[-1] - [50, 10, 0]) < 0.05, f"{np.round(e[0], 3)} · {np.round(e[-1], 3)}")
check("④ … 크기 1 → 2 배(높이 4 → 8)", abs(rp["scale_max"] - 2) < 0.01 and abs(e[:, 2].max() - 8) < 0.1, f"배율 {rp['scale_max']:.3f} · 높이 {e[:, 2].max():.2f}")

# ⑤ 길잡이 하나 + 등뼈 선: 등뼈 둘레를 도는 길잡이(나선)를 따라 단면이 돈다 / 고정 방향이면 안 돈다
spine = cq.Edge.makeLine(V(0, 0, 0), V(0, 0, 40))
hel = G.helix(80, 40, 10)   # 40 높이에 반 바퀴
bar = cq.Edge.makeLine(V(0, 0, 0), V(10, 0, 0))
s, rp = G.sweep_guided([bar], [hel], spine=spine, mode="guide")
e = rp["pts"][-1]
check("⑤ 길잡이 따라 — 나선 따라 단면이 180° 돎(끝이 (−10,0,40))", np.linalg.norm(e[-1] - [-10, 0, 40]) < 0.1 and abs(rp["twist"] - 180) < 1, f"끝 {np.round(e[-1], 2)} · 돎 {rp['twist']:.1f}°")
s2, rp2 = G.sweep_guided([bar], [hel], spine=spine, mode="fixed", fixed=(1, 0, 0))
e2 = rp2["pts"][-1]
check("⑤ 고정 방향(X) — 단면이 돌지 않음(끝이 (10,0,40))", np.linalg.norm(e2[-1] - [10, 0, 40]) < 0.05 and rp2["twist"] < 0.5, f"끝 {np.round(e2[-1], 2)}")

# ⑥ 고정 방향 Z: 오르내리는 길에서도 단면이 늘 Z 를 품는다(치마)
up = G.curve([(0, 0, 0), (30, 0, 10), (60, 20, 10), (80, 40, 0)])
wall = cq.Edge.makeLine(V(0, 0, 0), V(0, 0, 6))
s, rp = G.sweep_guided([wall], [up], mode="fixed", fixed=(0, 0, 1))
dev = []
for P in rp["pts"]:
    v = P[-1] - P[0]; dev.append(math.degrees(math.acos(abs(v[2]) / np.linalg.norm(v))))
Pd = G._dense_len(up, 600); hor = []
for P, s_ in zip(rp["pts"], np.linspace(0, 1, rp["sections"])):
    _, T = G._at(Pd, s_); v = (P[-1] - P[0]); v = v - (v @ T) * T
    side = np.cross(T, [0, 0, 1]); side /= np.linalg.norm(side); hor.append(abs(float(v @ side)) / np.linalg.norm(v))
check("⑥ … 단면이 옆으로 눕지 않음(옆 성분 0)", max(hor) < 1e-6, f"{max(hor):.2e}")

# ⑦ 곡률 빗
cb = G.curvature_comb(cq.Edge.makeCircle(10, V(0, 0, 0), V(0, 0, 1)))
check("⑦ 원 R10 곡률 빗 — κ 0.1 고르게 · 굽는 쪽 안 바뀜", abs(cb["kmax"] - 0.1) < 1e-6 and abs(cb["kmin"] - 0.1) < 1e-6 and cb["inflect"] == 0 and abs(cb["rmin"] - 10) < 1e-4)
tip_r = np.linalg.norm(cb["tips"][:, :2], axis=1)
check("⑦ … 가시는 바깥쪽(곡률 중심 반대)", np.all(tip_r > 10.0 + 1e-6), f"끝 반지름 {tip_r.min():.2f}")
cb2 = G.curvature_comb(G.curve([(0, 0, 0), (20, 10, 0), (40, -10, 0), (60, 0, 0)]))
check("⑦ S 곡선 — 굽는 쪽 바뀐 자리 잡음", cb2["inflect"] >= 1, f"{cb2['inflect']}곳 · κ 최대 {cb2['kmax']:.4f}")
cb3 = G.curvature_comb(cq.Edge.makeLine(V(0, 0, 0), V(10, 0, 0)))
check("⑦ 곧은 선 — κ 0 · 가시 없음", cb3["kmax"] < 1e-9 and np.allclose(cb3["tips"], cb3["pts"]))

# ⑧ 이음 검사: 평면 + 접하는 원통 = G1(곡률 0 ↔ 0.1) / 평면 + 평면 = G2 / 10° 꺾임 = G0 빨강 / 0.5 떨어짐 = 끊김
rect_f = lambda pts: cq.Face.makeFromWires(cq.Wire.makePolygon([V(*p) for p in pts], close=True))
flat = rect_f([(-20, 0, 0), (0, 0, 0), (0, 30, 0), (-20, 30, 0)])
arcq = cq.Edge.makeThreePointArc(V(0, 0, 0), V(10 * math.sin(math.pi / 4), 0, 10 - 10 * math.cos(math.pi / 4)), V(10, 0, 10))
q2 = [G.extrude_surf(arcq, (0, 1, 0), 30)]   # 평면 z=0 에 x=0 에서 접하는 1/4 원통 R10
r = G.seam_check(flat, q2[0])
check("⑧ 평면 + 접하는 원통 R10 — G1(틈 0 · 꺾임 0 · 곡률 차 0.1)", r["grade"] == "G1" and r["G0"] < 1e-3 and r["G1"] < 0.1 and abs(r["G2"] - 0.1) < 0.005, G.seam_text(r)[0])
check("⑧ … 점마다 노랑(곡률 끊김)", all(x == "warn" for x in r["lvl"]))
flat2 = rect_f([(0, 0, 0), (20, 0, 0), (20, 30, 0), (0, 30, 0)])
r = G.seam_check(flat, flat2)
check("⑧ 평면 + 평면 — G2 · 모두 초록", r["grade"] == "G2" and all(x == "ok" for x in r["lvl"]), G.seam_text(r)[0])
a = math.radians(10)
tilt = rect_f([(0, 0, 0), (20 * math.cos(a), 0, 20 * math.sin(a)), (20 * math.cos(a), 30, 20 * math.sin(a)), (0, 30, 0)])
r = G.seam_check(flat, tilt)
check("⑧ 10° 꺾인 평면 — G0 · 꺾임 10° · 빨강", r["grade"] == "G0" and abs(r["G1"] - 10) < 0.01 and all(x == "bad" for x in r["lvl"]), G.seam_text(r)[0])
gapf = rect_f([(0.5, 0, 0), (20, 0, 0), (20, 30, 0), (0.5, 30, 0)])
r = G.seam_check(flat, gapf)
check("⑧ 0.5 mm 떨어진 평면 — 끊김 · 틈 0.5", r["grade"] == "끊김" and abs(r["G0"] - 0.5) < 1e-3, G.seam_text(r)[0])
# 휜 이음: 곡률이 바뀌는 이음(사인 면을 둘로 자름) — 같은 곡면 두 조각이면 G2
wave = G.extrude_surf(G.curve([(x, 0, 3 * math.sin(x / 8)) for x in np.linspace(-30, 30, 25)]), (0, 1, 0), 30)
parts = G.split(wave, rect_f([(5, -1, -10), (5, 31, -10), (5, 31, 10), (5, -1, 10)]))
r = G.seam_check(parts[0], parts[1])
check("⑧ 같은 휜 면을 자른 두 조각 — G2", r["grade"] == "G2", G.seam_text(r)[0])

print(f"\n자체 시험 {sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
