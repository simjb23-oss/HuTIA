"""selftest_rev_section — hutia_rev_section 시험.  python selftest_rev_section.py [out.png]"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_rev_section as rs  # noqa: E402


def prism(outline, h, caps=True):
    """닫힌 2D 외곽선(K,2)을 z 0..h 로 밀어 올린 삼각형 메시."""
    K = len(outline)
    lo = np.column_stack([outline, np.zeros(K)])
    hi = np.column_stack([outline, np.full(K, h)])
    pts = [lo, hi]
    tris = []
    for i in range(K):
        j = (i + 1) % K
        tris += [(i, j, K + j), (i, K + j, K + i)]
    if caps:
        c = outline.mean(0)
        pts += [np.array([[c[0], c[1], 0.0], [c[0], c[1], h]])]
        cb, ct = 2 * K, 2 * K + 1
        for i in range(K):
            j = (i + 1) % K
            tris += [(cb, j, i), (ct, K + i, K + j)]
    return np.vstack(pts), np.array(tris)


def box(dx, dy, dz):
    P = np.array([[x, y, z] for z in (0, dz) for y in (0, dy) for x in (0, dx)], float)
    T = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                  [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])
    return P, T


def circle_pts(r, n, c=(0, 0)):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.column_stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)])


def stadium(L, r, n_arc):
    a1 = np.linspace(-math.pi / 2, math.pi / 2, n_arc)
    a2 = np.linspace(math.pi / 2, 3 * math.pi / 2, n_arc)
    right = np.column_stack([L / 2 + r * np.cos(a1), r * np.sin(a1)])
    left = np.column_stack([-L / 2 + r * np.cos(a2), r * np.sin(a2)])
    return np.vstack([right, left])


results = []
panels = []


def check(name, ok, info=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {info}")


def count(prims):
    c = {}
    for p in prims:
        c[p["type"]] = c.get(p["type"], 0) + 1
    return c


# 1 원통: 축에 수직으로 자르면 원 하나, 반지름 오차 0.01mm 안
R = 10.0
P, T = prism(circle_pts(R, 720), 20.0)
loops = rs.section(P, T, (0, 0, 7.3), (0, 0, 1))
check("cylinder: one loop", len(loops) == 1, f"loops={len(loops)}")
pr = rs.recognize(loops[0], tol=0.01)
ok = len(pr) == 1 and pr[0]["type"] == "circle" and abs(pr[0]["r"] - R) < 0.01
check("cylinder: circle r err<0.01", ok,
      f"got={count(pr)} r={pr[0].get('r', float('nan')):.5f}")
check("cylinder: center at origin", np.linalg.norm(pr[0]["center"]) < 0.01)
panels.append(("CYLINDER Z=7.3", loops[0], pr))

# 1b 원통 축이 기울어져도(법선 방향 단면) 원
ax = np.array([1.0, 1.0, 2.0]) / math.sqrt(6)
z = np.array([0, 0, 1.0])
k = np.cross(z, ax); s = np.linalg.norm(k); k /= s; c = z.dot(ax)
Kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
Rm = np.eye(3) + s * Kx + (1 - c) * Kx @ Kx
P2 = P @ Rm.T + np.array([5.0, -3.0, 2.0])
loops = rs.section(P2, T, np.array([5.0, -3.0, 2.0]) + 11.0 * ax, ax)
pr = rs.recognize(loops[0], tol=0.01)
check("tilted cylinder: circle r err<0.01",
      len(pr) == 1 and pr[0]["type"] == "circle" and abs(pr[0]["r"] - R) < 0.01,
      f"got={count(pr)}")

# 2 상자: 선 4개
P, T = box(40, 30, 20)
loops = rs.section(P, T, (0, 0, 5), (0, 0, 1))
pr = rs.recognize(loops[0], tol=0.01)
check("box z-cut: 4 lines", count(pr) == {"line": 4}, f"got={count(pr)}")
L = sorted(round(float(np.linalg.norm(p["p1"] - p["p0"])), 6) for p in pr)
check("box z-cut: sides 30,30,40,40", L == [30, 30, 40, 40], f"{L}")
panels.append(("BOX Z=5", loops[0], pr))
loops = rs.section(P, T, (12.5, 0, 0), (1, 0, 0))
pr = rs.recognize(loops[0], tol=0.01)
check("box x-cut: 4 lines", count(pr) == {"line": 4}, f"got={count(pr)}")
# 꼭짓점을 정확히 지나는 단면(z=0 면 위)도 끊기지 않아야
loops = rs.section(P, T, (0, 0, 20), (0, 0, 1))
check("box cut on top face: no crash", isinstance(loops, list), f"loops={len(loops)}")

# 3 장공(슬롯): 선 2 + 원호 2
P, T = prism(stadium(20.0, 5.0, 181), 10.0)
loops = rs.section(P, T, (0, 0, 4), (0, 0, 1))
pr = rs.recognize(loops[0], tol=0.01)
cnt = count(pr)
check("slot: 2 lines + 2 arcs", cnt == {"line": 2, "arc": 2}, f"got={cnt}")
arcs = [p for p in pr if p["type"] == "arc"]
check("slot: arc r err<0.01", arcs and all(abs(a["r"] - 5) < 0.01 for a in arcs),
      f"r={[round(a['r'], 5) for a in arcs]}")
panels.append(("SLOT", loops[0], pr))

# 4 물결 고리: 스플라인
t = np.linspace(0, 2 * math.pi, 400, endpoint=False)
rr = 10 + 0.8 * np.sin(6 * t)
P, T = prism(np.column_stack([rr * np.cos(t), rr * np.sin(t)]), 10.0)
loops = rs.section(P, T, (0, 0, 5), (0, 0, 1))
pr = rs.recognize(loops[0], tol=0.01)
sp = [p for p in pr if p["type"] == "spline"]
check("wavy: spline found", len(sp) >= 1, f"got={count(pr)}")
check("wavy: spline dev<=tol", all(p["dev"] <= 0.01 + 1e-9 for p in sp),
      f"dev={[round(p['dev'], 4) for p in sp]}")
panels.append(("WAVY", loops[0], pr))

# 5 뚜껑 없는 원통을 축 따라 자르면 열린 사슬 2개(선)
P, T = prism(circle_pts(R, 720), 20.0, caps=False)
loops, closed, frame = rs.section(P, T, (0, 0, 0), (0, 1, 0), return_info=True)
check("open tube: 2 open chains", len(loops) == 2 and not any(closed),
      f"loops={len(loops)} closed={closed}")
pr = rs.recognize(loops[0], tol=0.01, closed=False)
check("open tube: one line", count(pr) == {"line": 1}, f"got={count(pr)}")

# 6 to_sketch: dict · 메서드 있는 스케치 · 목록만 있는 스케치
P, T = prism(stadium(20.0, 5.0, 181), 10.0)
pr = rs.recognize(rs.section(P, T, (0, 0, 4), (0, 0, 1))[0], tol=0.01)
d = rs.to_sketch(pr)
check("to_sketch dict", len(d["lines"]) == 2 and len(d["arcs"]) == 2)


class MethodSketch:
    def __init__(self):
        self.log = []

    def line(self, p0, p1):
        self.log.append(("line", p0, p1))

    def arc(self, center, radius, start_angle, end_angle):
        self.log.append(("arc", center, radius, start_angle, end_angle))

    def circle(self, center, r):
        self.log.append(("circle", center, r))


ms = rs.to_sketch(pr, MethodSketch())
kinds = sorted(x[0] for x in ms.log)
check("to_sketch methods by param name", kinds == ["arc", "arc", "line", "line"], f"{kinds}")


class ListSketch:
    pass


ls = rs.to_sketch(rs.recognize(rs.section(*prism(np.column_stack([rr * np.cos(t), rr * np.sin(t)]), 10.0),
                                          (0, 0, 5), (0, 0, 1))[0], tol=0.01), ListSketch())
check("to_sketch splines list", len(getattr(ls, "splines", [])) >= 1)

try:  # 휴티아 PC 에서는 진짜 Sketch 로도 넣어 본다
    import hutia_sketch  # noqa: F401
    sk = rs.to_sketch(pr, hutia_sketch.Sketch())
    check("to_sketch real hutia_sketch.Sketch", sk is not None)
except ImportError:
    print("[SKIP] hutia_sketch not importable here")

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "selftest_rev_section.png")
rs.render_png(out, panels, "HUTIA REV SECTION SELFTEST", (1400, 520))
check("png written", os.path.getsize(out) > 1000, out)

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} passed")
sys.exit(0 if n_ok == len(results) else 1)
