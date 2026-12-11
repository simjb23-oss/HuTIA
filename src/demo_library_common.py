# 공통 부품 8개 그림(박철중 2026-12-11) → docs/library_common/common_parts.png
import sys, os, copy; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import hutia_model as M, hutia_library as L, hutia_library_common as C, hutia_blender_mod as B
plt.rcParams["font.family"] = "Malgun Gothic"
fig = plt.figure(figsize=(16, 8))
for i, t in enumerate(C.COMMON):
    d = L.make(t["name"]); built = M.rebuild_doc(copy.deepcopy(d))[0]; s = built[0][0].val()
    p, tr = B.from_shape(s, 0.02 * s.BoundingBox().DiagonalLength / 10, 0.2); tri = p[tr]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    Lg = np.array([0.4, -0.5, 0.75]); Lg /= np.linalg.norm(Lg); sh = 0.35 + 0.65 * np.clip(n @ Lg, 0, 1)
    ax = fig.add_subplot(2, 4, i + 1, projection="3d")
    ax.add_collection3d(Poly3DCollection(tri, facecolors=np.c_[0.55 * sh, 0.7 * sh, 0.9 * sh], edgecolors="none"))
    c = (p.max(0) + p.min(0)) / 2; r = (p.max(0) - p.min(0)).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r); ax.set_axis_off(); ax.view_init(28, -55)
    ax.set_title(f"{t['name']} ({d['parts'][0]['material']})\n부피 {s.Volume():.0f} mm³", fontsize=10)
fig.suptitle("휴티아 가전 공통 부품 라이브러리 (기본값)", fontsize=13)
os.makedirs("docs/library_common", exist_ok=True); fig.savefig("docs/library_common/common_parts.png", dpi=85, bbox_inches="tight"); print("ok")
