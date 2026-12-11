"""selftest_split_edges — hutia_rev_mesh.split_long_edges 시험(CAD 식 길쭉한 원통 STL)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_rev_mesh as rm

R = []


def check(name, ok, detail=""):
    R.append(ok); print(f"[{'PASS' if ok else 'FAIL'}] {name}  {detail}")


def cad_cylinder(r=8.45, h=36.0, n=64):
    """CAD 이 내보내는 모양: 옆면은 길이 h 짜리 가는 띠, 뚜껑은 부채꼴."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    pts = np.vstack([np.c_[r * np.cos(t), r * np.sin(t), np.zeros(n)], np.c_[r * np.cos(t), r * np.sin(t), np.full(n, h)],
                     [[0, 0, 0], [0, 0, h]]])
    tri = []
    for i in range(n):
        j = (i + 1) % n
        tri += [[i, j, n + j], [i, n + j, n + i], [2 * n, j, i], [2 * n + 1, n + i, n + j]]
    return pts, np.array(tri)


def vol(p, t):
    v = p[t]; return np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6


def area(p, t):
    v = p[t]; return 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1).sum()


def edges_ok(t):
    e = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    _, c = np.unique(e, axis=0, return_counts=True); return (c == 2).all()


p, t = cad_cylinder()
p2, t2, rep = rm.split_long_edges(p, t, 1.0)
check("max edge <= 1.0 mm", rep["max_edge_after"] <= 1.0 + 1e-9, str(rep))
check("watertight (every edge x2)", edges_ok(t2))
check("volume unchanged", abs(vol(p2, t2) - vol(p, t)) < 1e-6 * abs(vol(p, t)), f"{vol(p, t):.4f} {vol(p2, t2):.4f}")
check("area unchanged", abs(area(p2, t2) - area(p, t)) < 1e-6 * area(p, t))
check("orientation kept (volume > 0)", vol(p2, t2) > 0)
ar = lambda P, T: (np.linalg.norm(P[T[:, [1, 2, 0]]] - P[T], axis=2).max(1) /
                   np.maximum(np.linalg.norm(P[T[:, [1, 2, 0]]] - P[T], axis=2).min(1), 1e-12))
def side(P, T):  # 옆면(법선이 수평) 삼각형
    v = P[T]; n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True)
    return np.abs(n[:, 2]) < 0.1
a0, a1 = ar(p, t)[side(p, t)].max(), ar(p2, t2)[side(p2, t2)].max()
print(f"[INFO] side aspect ratio max {a0:.1f} -> {a1:.2f} (needles stay: bisection only, no relaxation)")
# 구멍 있는 메시: 경계 고리 수 그대로, 경계도 이음새 맞춤
keep = np.ones(len(t), bool); keep[[0, 1, 2, 3]] = False
ph, th = rm.clean_mesh(p, t[keep])
ph2, th2, _ = rm.split_long_edges(ph, th, 2.0)
check("boundary loop count kept", len(rm.boundary_loops(th)) == len(rm.boundary_loops(th2)),
      f"{len(rm.boundary_loops(th))} {len(rm.boundary_loops(th2))}")
# 이미 짧으면 그대로
p3, t3, r3 = rm.split_long_edges(p2, t2, 5.0)
check("no-op when already short", len(t3) == len(t2) and r3["iterations"] == 0)
# 잡음 넣은 원통: 나눈 뒤 점이 원통에 고르게 → 정점 반지름 오차 그대로(새 점은 면 위)
sd = (p2[:, 2] > 1e-6) & (p2[:, 2] < 36 - 1e-6)
d = np.abs(np.hypot(p2[sd, 0], p2[sd, 1]) - 8.45).max()
check("new points stay on original facets (chord error < 0.02 mm)", d < 0.02, f"{d:.4f}")
print(f"\nRESULT {sum(R)}/{len(R)} {'ALL PASS' if all(R) else 'FAILED'}")
