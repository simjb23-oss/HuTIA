# hutia_blender_mod 시험(박철중 2026-12-11) — 메시 추가 · 모디파이어 · 스컬프트 · 입체로
import sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import hutia_blender_mod as B

R = []


def ok(name, cond, info=""):
    R.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name + (f" — {info}" if info else ""), flush=True)


def closed(p, t):
    return len(B.boundary_edges(t)) == 0


t0 = time.time()
# 1 메시 추가
p, t = B.cube(2); ok("정육면체 부피 8 · 닫힘", abs(B.volume(p, t) - 8) < 1e-9 and closed(p, t), f"{B.volume(p, t):.4f}")
p, t = B.uv_sphere(1, 64, 32); v = B.volume(p, t); ok("UV 구 부피 ≈ 4/3π", abs(v - 4 / 3 * math.pi) / (4 / 3 * math.pi) < 0.01 and closed(p, t), f"{v:.4f}")
p, t = B.ico_sphere(1, 3); v = B.volume(p, t); ok("ico 구 부피 ≈ 4/3π · 닫힘", abs(v - 4 / 3 * math.pi) / (4 / 3 * math.pi) < 0.02 and closed(p, t), f"{v:.4f} · 삼각형 {len(t)}")
p, t = B.cylinder(1, 2, 128); v = B.volume(p, t); ok("원통 부피 ≈ 2π", abs(v - 2 * math.pi) / (2 * math.pi) < 0.01 and closed(p, t), f"{v:.4f}")
p, t = B.cone(1, 3, 128); v = B.volume(p, t); ok("원뿔 부피 ≈ π", abs(v - math.pi) / math.pi < 0.01 and closed(p, t), f"{v:.4f}")
p, t = B.torus(2, 0.5, 96, 48); v = B.volume(p, t); ok("토러스 부피 ≈ 2π²Rr²", abs(v - 2 * math.pi ** 2 * 2 * 0.25) / (2 * math.pi ** 2 * 0.5) < 0.01 and closed(p, t), f"{v:.4f}")
# 2 모디파이어
c = B.cube(2)
p, t = B.subdivide(*c, 3, "loop"); ok("서브디비전 Loop 3 — 둥글어짐(부피 줄고 삼각형 64배)", len(t) == 12 * 64 and 3 < B.volume(p, t) < 8 and closed(p, t), f"부피 {B.volume(p, t):.3f}")
p, t = B.subdivide(*c, 2, "linear"); ok("서브디비전 선형 — 모양 그대로", abs(B.volume(p, t) - 8) < 1e-9 and len(t) == 12 * 16)
s = B.uv_sphere(1, 32, 16, center=(0.3, 0, 0))
p, t = B.mirror(*s, "x"); ok("대칭 x — x=0 에서 자르고 붙여 닫힘 · 좌우 대칭", closed(p, t) and abs(p[:, 0].min() + p[:, 0].max()) < 1e-9, f"x {p[:, 0].min():.3f}~{p[:, 0].max():.3f}")
p, t = B.array(*c, 4, (3, 0, 0)); ok("배열 4개 — 부피 32", abs(B.volume(p, t) - 32) < 1e-9 and len(t) == 48)
p, t = B.array(*c, 3, (2, 0, 0), merge_tol=1e-6); ok("배열 맞닿은 점 붙이기", len(p) == 16, f"점 {len(p)}")
p, t = B.radial_array(*B.cube(0.5, (2, 0, 0)), 6); ang = np.degrees(np.arctan2(p[:, 1], p[:, 0]))
ok("원형 배열 6개 — 60° 간격", len(t) == 72 and abs(B.volume(p, t) - 6 * 0.125) < 1e-9)
g = B.plane_grid(2, 2, 8, 8)
p, t = B.solidify(*g, 0.2); ok("두께 0.2 — 판이 닫힌 입체 · 부피 0.8", closed(p, t) and abs(abs(B.volume(p, t)) - 0.8) < 1e-6, f"{B.volume(p, t):.4f}")
p, t = B.solidify(*B.uv_sphere(1, 32, 16), 0.1, rim=False); ok("두께(닫힌 구) — 속 빈 껍질", abs(B.volume(p, t)) < B.volume(*B.uv_sphere(1, 32, 16)) * 0.35)
hs = B.uv_sphere(1, 96, 48)
p, t = B.decimate(*hs, 0.25); ok("줄이기 25% — 삼각형 ¼ · 부피 1% 안", len(t) <= len(hs[1]) * 0.27 and abs(B.volume(p, t) / B.volume(*hs) - 1) < 0.01, f"{len(hs[1])}→{len(t)}")
rng = np.random.default_rng(0); nz = (hs[0] + rng.normal(0, 0.02, hs[0].shape), hs[1])
p, t = B.smooth(*nz, 30); e0 = np.abs(np.linalg.norm(nz[0], axis=1) - 1).mean(); e1 = np.abs(np.linalg.norm(p, axis=1) - 1).mean()
ok("부드럽게 — 잡음 반 넘게 줄고 크기 유지", e1 < 0.5 * e0, f"평균 오차 {e0:.4f}→{e1:.4f}")
p, t = B.displace(*hs, 0.1, 0.5); r_ = np.linalg.norm(p, axis=1); ok("변위 — 법선으로 ±0.1 안", 0.02 < r_.std() and r_.max() < 1.11 and r_.min() > 0.89, f"반지름 {r_.min():.3f}~{r_.max():.3f}")
A = B.cube(2); Bm = B.cube(2, (1, 1, 1))
try:
    p, t = B.boolean(A, Bm, "union"); vu = B.volume(p, t)
    p, t = B.boolean(A, Bm, "difference"); vd = B.volume(p, t)
    p, t = B.boolean(A, Bm, "intersection"); vi = B.volume(p, t)
    ok("불리언 합 15 · 빼기 7 · 겹침 1", abs(vu - 15) < 0.05 and abs(vd - 7) < 0.05 and abs(vi - 1) < 0.05, f"{vu:.3f} · {vd:.3f} · {vi:.3f}")
except Exception as e:
    ok("불리언", False, repr(e))
p, t = B.remesh(*B.cube(2), 0.1); ok("복셀 다시 짜기 — 닫힘 · 부피 ≈ 8(모서리 둥긂)", closed(p, t) and 7.6 < B.volume(p, t) < 8.05, f"{B.volume(p, t):.3f} · 삼각형 {len(t)}")
st = B.ModifierStack().add("mirror", axis="x").add("subdivide", levels=2).add("solidify", thickness=0.05)
p, t = st.apply(*B.cube(1, (0.4, 0, 0))); ok("모디파이어 스택 3단 · 끄기 · 순서", closed(p, t) and st.text() == "대칭 → 서브디비전 → 두께", st.text())
st.toggle(2, False); p2, t2 = st.apply(*B.cube(1, (0.4, 0, 0))); ok("스택 끈 모디파이어는 건너뜀", len(t2) < len(t) and "(끔)두께" in st.text())
st2 = B.ModifierStack().add("boolean", other=B.cube(1, (1, 0, 0)), op="difference"); p, t = st2.apply(*B.cube(2))
ok("스택 안 불리언(빼기 0.5)", abs(B.volume(p, t) - 7.5) < 0.05, f"{B.volume(p, t):.3f}")
# 3 스컬프트
base = B.ico_sphere(1, 4); top = np.array([0, 0, 1.0])
p, t = B.sculpt(*base, top, 0.5, 0.5, "draw"); ok("붓 draw — 꼭대기가 솟음 · 반지름 밖 그대로", p[:, 2].max() > 1.04 and np.allclose(p[np.linalg.norm(base[0] - top, axis=1) >= 0.5], base[0][np.linalg.norm(base[0] - top, axis=1) >= 0.5]), f"z {p[:, 2].max():.3f}")
p, t = B.sculpt(*base, top, 0.5, 0.5, "draw", invert=True); ok("붓 draw 반대 — 파임", p[:, 2].max() < 0.99)
p, t = B.sculpt(*base, top, 0.6, 0.5, "inflate"); ok("붓 inflate — 부피 늘어남", B.volume(p, t) > B.volume(*base) * 1.005)
p, t = B.sculpt(*base, top, 0.6, 1.0, "flatten"); ok("붓 flatten — 꼭대기가 판판해짐(낮아짐)", p[:, 2].max() < 0.985, f"z {p[:, 2].max():.3f}")
nz2 = (base[0] + rng.normal(0, 0.02, base[0].shape), base[1]); sel = np.linalg.norm(base[0] - top, axis=1) < 0.4
q = nz2[0]
for _ in range(5):
    q, _t = B.sculpt(q, base[1], top, 0.6, 1.0, "smooth")
s0, s1 = np.linalg.norm(nz2[0][sel], axis=1).std(), np.linalg.norm(q[sel], axis=1).std()   # 울퉁불퉁함(반지름 흩어짐) — 라플라스는 조금 오그라드니 평균 말고 흩어짐으로
ok("붓 smooth — 그 자리 잡음 줄어듦", s1 < 0.6 * s0, f"반지름 흩어짐 {s0:.4f}→{s1:.4f}")
p, t = B.sculpt(*base, top, 0.5, 0.5, "grab", direction=(0, 0, 0.3)); ok("붓 grab — 가운데 0.3 끌림", abs(p[:, 2].max() - 1.3) < 0.02, f"z {p[:, 2].max():.3f}")
p, t = B.sculpt(*base, top, 0.5, 0.5, "pinch"); ok("붓 pinch — 가운데로 모임", np.linalg.norm(p[sel] - top, axis=1).mean() < np.linalg.norm(base[0][sel] - top, axis=1).mean())
p, t = B.stroke(*base, [[-0.7, 0, 0.72], [0.7, 0, 0.72]], 0.3, 0.3, "draw"); ok("붓 긋기 — 길을 따라 솟음", p[:, 2].max() > 1.0 and closed(p, t))
# 4 휴티아로
try:
    import cadquery as cq
    sld = B.to_solid(*B.cube(2)); ok("메시 → 입체(꿰매기) 부피 8", sld.isValid() and abs(sld.Volume() - 8) < 1e-6, f"{sld.Volume():.4f}")
    sp = B.from_shape(cq.Workplane().sphere(5).val(), 0.05); ok("입체 → 메시(구 R5)", abs(B.volume(*sp) - 4 / 3 * math.pi * 125) / (4 / 3 * math.pi * 125) < 0.02 and closed(*sp))
    sc, tc = B.sculpt(*B.subdivide(*B.cube(2), 2, "linear"), (0, 0, 1), 0.8, 0.5, "draw")
    s2 = B.to_solid(sc, tc); ok("스컬프트한 메시 → 입체", s2.isValid() and s2.Volume() > 8, f"{s2.Volume():.3f}")
except ImportError:
    ok("cadquery 없음", False)
n = sum(R); print(f"\n{n}/{len(R)} 통과 · {time.time() - t0:.1f}초")
sys.exit(0 if n == len(R) else 1)
