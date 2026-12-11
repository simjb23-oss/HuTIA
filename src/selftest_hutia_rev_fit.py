"""hutia_rev_fit 시험. 실행: python selftest_hutia_rev_fit.py [그림 폴더]
통과 기준(박철중 님 분배): 잡음 0.02mm 원통 · 원뿔에서 반지름 · 각 오차 1% 안."""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_rev_fit as F  # noqa: E402

rng = np.random.default_rng(7)
NOISE = 0.02
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
results = []


def check(name, ok, msg):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {msg}")


def rot(a):
    """z 축을 a 로 돌리는 회전."""
    a = F._unit(a)
    u, w = F._frame(a)
    return np.c_[u, w, a]


def ang(a, b):
    return np.degrees(np.arccos(min(1.0, abs(F._unit(a) @ F._unit(b)))))


def grid_mesh(nu, nv, f, closed_u=True):
    """(u,v) 격자 → 점과 삼각형."""
    us = np.linspace(0, 1, nu, endpoint=not closed_u)
    vs = np.linspace(0, 1, nv)
    U, V = np.meshgrid(us, vs, indexing="ij")
    P = f(U.ravel(), V.ravel())
    tris = []
    nu_e = nu if closed_u else nu - 1
    for i in range(nu_e):
        i2 = (i + 1) % nu
        for j in range(nv - 1):
            a, b, c, d = i * nv + j, i2 * nv + j, i2 * nv + j + 1, i * nv + j + 1
            tris += [(a, b, c), (a, c, d)]
    return P, np.array(tris)


R_AX = F._unit([0.3, -0.5, 0.8])
M = rot(R_AX)
C0 = np.array([5.0, -3.0, 12.0])

# 1. 원통 r=12.5, 길이 40, 기울어진 축, 법선 방향 잡음 0.02
r = 12.5
def cyl(u, v, span=1.0):
    th = 2 * np.pi * u * span
    loc = np.c_[r * np.cos(th), r * np.sin(th), 40 * v]
    nrm = np.c_[np.cos(th), np.sin(th), 0 * v]
    loc += nrm * rng.normal(0, NOISE, len(u))[:, None]
    return loc @ M.T + C0
cp, ct = grid_mesh(96, 40, cyl)
m = F.fit_cylinder(cp)
e = abs(m["radius"] - r) / r * 100
check("cylinder", e < 1 and ang(m["axis"], R_AX) < 0.5,
      f"r={m['radius']:.4f} (err {e:.3f}%), axis err {ang(m['axis'], R_AX):.3f} deg, rmse {m['rmse']:.4f}")
cyl_model, cyl_pts, cyl_tris = m, cp, ct

# 1b. 반쪽 원통(180도)
hp, _ = grid_mesh(60, 30, lambda u, v: cyl(u, v, 0.5), closed_u=False)
m = F.fit_cylinder(hp)
e = abs(m["radius"] - r) / r * 100
check("cylinder 180deg", e < 1, f"r={m['radius']:.4f} (err {e:.3f}%), axis err {ang(m['axis'], R_AX):.3f} deg")

# 2. 원뿔 반각 25도, 꼭짓점에서 10~40mm 구간
T = np.radians(25.0)
def cone(u, v):
    th = 2 * np.pi * u
    h = 10 + 30 * v
    loc = np.c_[h * np.tan(T) * np.cos(th), h * np.tan(T) * np.sin(th), h]
    nrm = np.c_[np.cos(T) * np.cos(th), np.cos(T) * np.sin(th), -np.sin(T) * np.ones_like(th)]
    loc += nrm * rng.normal(0, NOISE, len(u))[:, None]
    return loc @ M.T + C0
kp, kt = grid_mesh(96, 40, cone)
m = F.fit_cone(kp)
e = abs(m["half_angle_deg"] - 25) / 25 * 100
apex_err = np.linalg.norm(m["apex"] - C0)
check("cone", e < 1 and ang(m["axis"], R_AX) < 0.5,
      f"half angle={m['half_angle_deg']:.4f} deg (err {e:.3f}%), apex err {apex_err:.4f} mm, "
      f"axis err {ang(m['axis'], R_AX):.3f} deg, rmse {m['rmse']:.4f}")
# 원뿔 반지름 오차(높이 25mm)
r25 = 25 * np.tan(np.radians(m["half_angle_deg"]))
r25t = 25 * np.tan(T)
check("cone radius@h25", abs(r25 - r25t) / r25t * 100 < 1, f"{r25:.4f} vs {r25t:.4f}")

# 3. 평면 · 구
pp = rng.uniform(-20, 20, (2000, 3)); pp[:, 2] = rng.normal(0, NOISE, 2000)
pp = pp @ M.T + C0
m = F.fit_plane(pp)
check("plane", ang(m["normal"], R_AX) < 0.1, f"normal err {ang(m['normal'], R_AX):.4f} deg, rmse {m['rmse']:.4f}")
dirs = F._unit(rng.normal(size=(3000, 3)).T).T if False else rng.normal(size=(3000, 3))
dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
sp = C0 + dirs * (8 + rng.normal(0, NOISE, 3000))[:, None]
m = F.fit_sphere(sp)
check("sphere", abs(m["radius"] - 8) / 8 * 100 < 1 and np.linalg.norm(m["center"] - C0) < 0.05,
      f"r={m['radius']:.4f}, center err {np.linalg.norm(m['center'] - C0):.4f}")

# 4. 자유곡면 (물결면)
fu = rng.uniform(-20, 20, (4000, 2))
fz = 2 * np.sin(fu[:, 0] / 6) * np.cos(fu[:, 1] / 8) + rng.normal(0, NOISE, 4000)
fp = np.c_[fu, fz] @ M.T + C0
m = F.fit_freeform(fp)
check("freeform", m["rmse"] < 3 * NOISE, f"rmse {m['rmse']:.4f}, coeffs {m['n_coeffs']}")

# 5. auto_fit 이 맞는 종류를 고르는지
for name, P, want in [("plane", pp, "plane"), ("sphere", sp, "sphere"), ("cylinder", cp, "cylinder"),
                      ("cone", kp, "cone"), ("wavy", fp, "freeform")]:
    t0 = time.time()
    pick, cands = F.auto_fit(P)
    tab = " ".join(f"{k}={v['rmse']:.3f}" for k, v in cands.items())
    check(f"auto_fit {name}", pick["type"] == want, f"-> {pick['type']} ({time.time() - t0:.1f}s) [{tab}]")

# 6. segment: 뚜껑 덮은 원통 메시 → 옆면 1 + 뚜껑 2
n = 64
th = np.linspace(0, 2 * np.pi, n, endpoint=False)
side_v = []
for z in np.linspace(0, 40, 21):
    side_v += [(r * np.cos(a), r * np.sin(a), z) for a in th]
V = np.array(side_v)
T_ = []
for j in range(20):
    for i in range(n):
        a, b = j * n + i, j * n + (i + 1) % n
        T_ += [(a, b, b + n), (a, b + n, a + n)]
cb = len(V); V = np.vstack([V, [0, 0, 0]]); ctop = len(V); V = np.vstack([V, [0, 0, 40]])
for i in range(n):
    T_ += [(cb, (i + 1) % n, i), (ctop, 20 * n + i, 20 * n + (i + 1) % n)]
V = V + rng.normal(0, NOISE, V.shape)
T_ = np.array(T_)
lab = F.segment(V, T_, angle_deg=20)
sizes = np.bincount(lab[lab >= 0])
check("segment mesh", len(sizes) == 3 and sizes[0] == 20 * n * 2,
      f"{len(sizes)} regions, sizes {sizes.tolist()}")
side = F.region_points(V, T_, lab, 0)
m = F.auto_fit(side)[0]
check("segment->fit side", m["type"] == "cylinder" and abs(m["radius"] - r) / r < 0.01,
      f"{m['type']} r={m.get('radius', float('nan')):.4f}")
# 점 모드: 뚜껑 덮은 원통 표면에서 고르게 뽑은 점
ns, nc = 6000, 1200
a_ = rng.uniform(0, 2 * np.pi, ns)
side_p = np.c_[r * np.cos(a_), r * np.sin(a_), rng.uniform(0, 40, ns)]
rr = r * np.sqrt(rng.uniform(0, 1, 2 * nc)); aa = rng.uniform(0, 2 * np.pi, 2 * nc)
caps = np.c_[rr * np.cos(aa), rr * np.sin(aa), np.r_[np.zeros(nc), np.full(nc, 40.0)]]
Pc = np.vstack([side_p, caps]) + rng.normal(0, NOISE, (ns + 2 * nc, 3))
labp = F.segment(Pc, None, angle_deg=20)
szp = np.bincount(labp[labp >= 0])
truth = np.r_[np.zeros(ns, int), np.ones(nc, int), np.full(nc, 2)]
pure = min(np.bincount(truth[labp == g]).max() / (labp == g).sum() for g in range(min(3, len(szp))))
check("segment points", len(szp) >= 3 and pure > 0.99 and szp[:3].sum() > 0.85 * len(Pc),
      f"{len(szp)} regions, top3 {szp[:3].tolist()}, unlabeled {(labp < 0).sum()}, purity {pure:.4f}")

# 7. 색 지도 PNG
png = os.path.join(OUT, "devmap_cylinder.png")
t0 = time.time()
st = F.devmap(cyl_pts, cyl_model, png, tris=cyl_tris,
              title="HUTIA REV FIT  CYLINDER R12.5 NOISE 0.02")
check("devmap", os.path.getsize(png) > 5000 and st["max"] < 6 * NOISE,
      f"max {st['max']:.4f} mean {st['mean']:.4f} rmse {st['rmse']:.4f} mm ({time.time() - t0:.1f}s) -> {png}")
png2 = os.path.join(OUT, "devmap_cone_points.png")
F.devmap(kp, F.fit_cone(kp), png2, title="HUTIA REV FIT  CONE 25DEG (POINTS)")

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
