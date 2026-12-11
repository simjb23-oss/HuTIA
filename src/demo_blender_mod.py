# hutia_blender_mod 보기 그림(박철중 2026-12-11) → docs/blender/blender_mod.png
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import hutia_blender_mod as B

def show(ax, m, title):
    p, t = m; tri = p[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    L = np.array([0.4, -0.5, 0.75]); L /= np.linalg.norm(L); s = 0.35 + 0.65 * np.clip(n @ L, 0, 1)
    ax.add_collection3d(Poly3DCollection(tri, facecolors=np.c_[0.55 * s, 0.7 * s, 0.9 * s], edgecolors="none"))
    c = (p.max(0) + p.min(0)) / 2; r = (p.max(0) - p.min(0)).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_axis_off(); ax.set_title(title, fontsize=10); ax.view_init(25, -60)

plt.rcParams["font.family"] = "Malgun Gothic"
fig = plt.figure(figsize=(14, 7))
cases = []
cases.append((B.subdivide(*B.cube(2), 3, "loop"), "정육면체 + 서브디비전 3"))
cases.append((B.ModifierStack().add("mirror", axis="x").add("subdivide", levels=2).apply(*B.cube(1, (0.6, 0, 0))), "대칭 → 서브디비전 스택"))
cases.append((B.radial_array(*B.cylinder(0.25, 1.0, 24, (1.6, 0, 0)), 8), "원형 배열 8"))
cases.append((B.boolean(B.cube(2), B.uv_sphere(1.3, 48, 24), "difference"), "불리언 빼기(정육면체 - 구)"))
s = B.ico_sphere(1, 5)
s = B.stroke(*s, [[-0.8, -0.2, 0.6], [0, 0.1, 0.99], [0.8, -0.2, 0.6]], 0.25, 0.6, "draw")
s = B.sculpt(*s, (0, -1, 0), 0.5, 0.6, "draw", invert=True)
s = B.sculpt(*s, (0, 0, -1), 0.6, 0.15, "grab", direction=(0, 0, -0.4))
cases.append((s, "스컬프트(긋기 · 파기 · 끌기)"))
cases.append((B.solidify(*B.displace(*B.plane_grid(3, 3, 60, 60), 0.0), 0.15) if False else B.solidify(*(lambda g: (g[0] + np.c_[0 * g[0][:, :2], 0.3 * np.sin(2 * g[0][:, 0]) * np.cos(2 * g[0][:, 1])], g[1]))(B.plane_grid(3, 3, 60, 60)), 0.15), "물결 판 + 두께"))
for i, (m, tt) in enumerate(cases):
    show(fig.add_subplot(2, 3, i + 1, projection="3d"), m, f"{tt}\n삼각형 {len(m[1]):,}")
fig.suptitle("휴티아 블렌더식 메시 모델링 (hutia_blender_mod)", fontsize=13)
os.makedirs("docs/blender", exist_ok=True); fig.savefig("docs/blender/blender_mod.png", dpi=90, bbox_inches="tight"); print("ok")
