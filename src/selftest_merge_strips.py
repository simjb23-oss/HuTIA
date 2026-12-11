"""merge_strips 시험 — CAD 에서 뽑은 STL 처럼 가늘고 긴 삼각형 띠로 된 원통(H410 아래 축 꼴).
실행: python selftest_merge_strips.py [그림 폴더]"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_rev_fit as F  # noqa: E402

rng = np.random.default_rng(3)
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
NOISE, R, L, N = 0.02, 8.45, 72.0, 96
res = []


def check(name, ok, msg):
    res.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {msg}")


def strip_cylinder(n=N, r=R, rings=(0.0, 36.0, 72.0), cap=True, poly=None):
    """둘레 n 조각, 높이 방향 고리 몇 개뿐인 원통(삼각형 길이 36mm) + 위 뚜껑 고리판."""
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = np.array([(r * np.cos(a), r * np.sin(a), z) for z in rings for a in th])
    T, lab = [], []
    for j in range(len(rings) - 1):
        for i in range(n):
            a, b = j * n + i, j * n + (i + 1) % n
            T += [(a, b, b + n), (a, b + n, a + n)]
            lab += [i, i]                     # 둘레 조각마다 띠 하나(평면으로 갈라진 상태 흉내)
    if cap:   # 위 고리판(안지름 r → 바깥 r+6), 평면이라 합쳐지면 안 된다
        top = (len(rings) - 1) * n
        o = len(V)
        V = np.vstack([V, [(1.7 * r * np.cos(a), 1.7 * r * np.sin(a), rings[-1]) for a in th]])
        for i in range(n):
            a, b = top + i, top + (i + 1) % n
            T += [(a, o + i, o + (i + 1) % n), (a, o + (i + 1) % n, b)]
            lab += [n, n]
    V = V + rng.normal(0, NOISE, V.shape)
    return V, np.array(T), np.array(lab)


V, T, lab = strip_cylinder()
before = len(set(lab))
t0 = time.time()
lab2, models, rep = F.merge_strips(V, T, lab)
dt = time.time() - t0
cyl = [m for m in models.values()]
check("strips -> one cylinder", len(cyl) == 1 and rep[0]["strips"] == N,
      f"{before} regions -> {len(set(lab2))}, report {rep} ({dt:.1f}s)")
m = cyl[0]
e = abs(m["radius"] - R) / R * 100
check("radius 1%", e < 1, f"r={m['radius']:.4f} (err {e:.3f}%), axis z {abs(m['axis'][2]):.6f}")
check("cap stays plane", (lab2 == N).sum() == 2 * N, f"cap triangles {(lab2 == N).sum()}")

# 다각기둥(6각, 꺾임 60°)은 원통으로 합치면 안 된다
V6, T6, l6 = strip_cylinder(n=6, cap=False)
l6b, m6, r6 = F.merge_strips(V6, T6, l6)
check("hexagon prism not merged", not m6, f"regions {len(set(l6b))}, report {r6}")

# 원통 둘레 절반은 띠, 절반은 이미 원통으로 잡힌 경우: 띠 48개만 하나로
Vh, Th, lh = strip_cylinder(cap=False)
lh = np.where(lh >= N // 2, N + 5, lh)   # 뒤쪽 절반을 한 덩어리(평면 아님)로
lhb, mh, rh = F.merge_strips(Vh, Th, lh)
check("half strips merged", len(mh) == 1 and rh[0]["strips"] == N // 2 and abs(rh[0]["radius"] - R) / R < 0.01,
      f"report {rh}")

# 색 지도: 띠마다 평면 맞춤 vs 합친 원통
dev_plane = np.zeros(len(V))
for r in range(N):
    idx = np.unique(T[lab == r])
    dev_plane[idx] = F.distance(F.fit_plane(V[idx]), V[idx])
cyl_idx = np.unique(T[lab2 == min(models)])
png1 = os.path.join(OUT, "merge_before_after.png")
st = F.devmap(V[cyl_idx], m, png1, title="MERGE STRIPS: 96 PLANES -> 1 CYLINDER R8.45", limit=0.1)
check("devmap after merge", st["max"] < 6 * NOISE, f"max {st['max']:.4f} mean {st['mean']:.4f} rms {st['rmse']:.4f}")
print(f"(per-strip plane max {np.abs(dev_plane).max():.4f} -- planes fit too, which is why strips were accepted)")
print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
