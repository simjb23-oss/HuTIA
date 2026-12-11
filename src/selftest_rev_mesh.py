"""selftest_rev_mesh — hutia_rev_mesh 시험 + 결과 그림(selftest_rev_mesh.png).

python selftest_rev_mesh.py   (PYTHONUTF8=1 권장)
그림은 numpy + zlib 만으로 그립니다(VTK · matplotlib 없어도 됨). 글자는 영어.
"""
import os
import sys
import tempfile
import zlib
import struct

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_rev_mesh as rm  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}  {detail}")


# ---------------------------------------------------------------- 시험 모양

def icosphere(r=20.0, sub=4):
    t = (1 + 5 ** 0.5) / 2
    v = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t],
         [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]]
    f = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4],
         [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8],
         [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
    v = [np.array(p, float) / np.linalg.norm(p) for p in v]
    for _ in range(sub):
        cache = {}
        nf = []

        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                m = v[a] + v[b]
                v.append(m / np.linalg.norm(m))
                cache[k] = len(v) - 1
            return cache[k]
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        f = nf
    return np.array(v) * r, np.array(f, dtype=np.int64)


def punch_holes(pts, tris, centers, radius):
    cen = pts[tris].mean(1)
    keep = np.ones(len(tris), bool)
    for c in centers:
        keep &= np.linalg.norm(cen - c, axis=1) > radius
    return rm.clean_mesh(pts, tris[keep])


# ---------------------------------------------------------------- 그림 (작은 래스터)

FONT = {  # 3x5 글꼴
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
    "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "Q": "010101101111011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
    "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
    "Y": "101101010010010", "Z": "111001010100111", "0": "111101101101111", "1": "010110010010111",
    "2": "110001010100111", "3": "110001010001110", "4": "101101111001001", "5": "111100110001110",
    "6": "011100111101111", "7": "111001010010010", "8": "111101111101111", "9": "111101111001110",
    ".": "000000000000010", "%": "101001010100101", "-": "000000111000000", ":": "000010000010000",
    "/": "001001010100100", ">": "100010001010100", "=": "000111000111000", "(": "010100100100010",
    ")": "010001001001010", " ": "000000000000000", "_": "000000000000111", ",": "000000000010100",
}


class Canvas:
    def __init__(self, w, h, bg=(255, 255, 255)):
        self.w, self.h = w, h
        self.img = np.zeros((h, w, 3), np.uint8)
        self.img[:] = bg
        self.z = np.full((h, w), -np.inf)

    def text(self, x, y, s, col=(20, 20, 20), scale=2):
        for ch in s.upper():
            g = FONT.get(ch, FONT[" "])
            for i, bit in enumerate(g):
                if bit == "1":
                    r, c = divmod(i, 3)
                    self.img[y + r * scale:y + (r + 1) * scale, x + c * scale:x + (c + 1) * scale] = col
            x += 4 * scale

    def dots(self, xy, z, cols, size=1):
        xy = np.round(xy).astype(int)
        for dx in range(-size + 1, size):
            for dy in range(-size + 1, size):
                x = xy[:, 0] + dx; y = xy[:, 1] + dy
                ok = (x >= 0) & (x < self.w) & (y >= 0) & (y < self.h)
                o = np.argsort(z[ok])
                xs, ys, cs = x[ok][o], y[ok][o], cols[ok][o]
                zz = z[ok][o]
                front = zz >= self.z[ys, xs]
                self.img[ys[front], xs[front]] = cs[front]
                self.z[ys[front], xs[front]] = zz[front]

    def tri_fill(self, p2, z, tris, cols):
        """삼각형 채우기(z 버퍼)."""
        for t, col in zip(tris, cols):
            a, b, c = p2[t]
            x0 = int(max(0, np.floor(min(a[0], b[0], c[0]))))
            x1 = int(min(self.w - 1, np.ceil(max(a[0], b[0], c[0]))))
            y0 = int(max(0, np.floor(min(a[1], b[1], c[1]))))
            y1 = int(min(self.h - 1, np.ceil(max(a[1], b[1], c[1]))))
            if x1 < x0 or y1 < y0:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-12:
                continue
            l1 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / den
            l2 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / den
            l3 = 1 - l1 - l2
            ins = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if not ins.any():
                continue
            zz = l1 * z[t[0]] + l2 * z[t[1]] + l3 * z[t[2]]
            yy, xx = np.nonzero(ins)
            yy += y0; xx += x0
            zv = zz[ins]
            front = zv > self.z[yy, xx]
            self.img[yy[front], xx[front]] = col
            self.z[yy[front], xx[front]] = zv[front]

    def line(self, p, q, col):
        n = int(max(abs(q[0] - p[0]), abs(q[1] - p[1]))) + 1
        xs = np.round(np.linspace(p[0], q[0], n)).astype(int)
        ys = np.round(np.linspace(p[1], q[1], n)).astype(int)
        ok = (xs >= 0) & (xs < self.w) & (ys >= 0) & (ys < self.h)
        self.img[ys[ok], xs[ok]] = col

    def save(self, path):
        raw = b"".join(b"\0" + self.img[y].tobytes() for y in range(self.h))

        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
        with open(path, "wb") as f:
            f.write(png)


def view(pts, ox, oy, scale, rot):
    q = pts @ rot.T
    return np.stack([ox + q[:, 0] * scale, oy - q[:, 1] * scale], 1), q[:, 2]


def rot_xy(ax, ay):
    cx, sx, cy, sy = np.cos(ax), np.sin(ax), np.cos(ay), np.sin(ay)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    return rx @ ry


def shade(pts, tris, rot, base):
    v = pts[tris]
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    n = n @ rot.T
    light = np.array([0.3, 0.5, 0.8]); light /= np.linalg.norm(light)
    k = 0.35 + 0.65 * np.clip(n @ light, 0, 1)
    return (np.asarray(base, float)[None] * k[:, None]).clip(0, 255).astype(np.uint8)


# ---------------------------------------------------------------- 시험

def main():
    rng = np.random.default_rng(7)
    R = 20.0
    out_dir = os.path.dirname(os.path.abspath(__file__))
    tmp = tempfile.mkdtemp(prefix="revmesh_")

    # 1) denoise: 구 + 잡음 0.02mm + 튀는 점 1%
    n = 20000
    d = rng.normal(size=(n, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    sphere = d * R + rng.normal(scale=0.02, size=(n, 3))
    n_out = n // 100
    od = rng.normal(size=(n_out, 3)); od /= np.linalg.norm(od, axis=1, keepdims=True)
    outl = od * (R + rng.choice([-1, 1], n_out) * rng.uniform(1.0, 6.0, n_out))[:, None]
    cloud = np.vstack([sphere, outl])
    truth = np.r_[np.zeros(n, bool), np.ones(n_out, bool)]
    clean, keep, rep = rm.denoise(cloud)
    caught = (~keep & truth).sum() / n_out
    lost = (~keep & ~truth).sum() / n
    check("denoise outlier catch > 95%", caught > 0.95, f"caught={caught:.1%} lost_good={lost:.2%} {rep}")
    check("denoise keeps good points (loss < 2%)", lost < 0.02)

    # 2) fill_holes: 구 메시에 구멍 3개
    sp, st = icosphere(R, 4)
    hp, ht = punch_holes(sp, st, [np.array([0, 0, R]), np.array([R, 0, 0]),
                                  np.array([0, -R * 0.7071, -R * 0.7071])], 4.0)
    fp, ft, frep = rm.fill_holes(hp, ht)
    check("fill_holes loops before = 3", frep["loops_before"] == 3, str(frep))
    check("fill_holes loops after = 0", frep["loops_after"] == 0)
    e = np.sort(np.concatenate([ft[:, [0, 1]], ft[:, [1, 2]], ft[:, [2, 0]]]), axis=1)
    _, cnt = np.unique(e, axis=0, return_counts=True)
    check("filled mesh is watertight (every edge x2)", (cnt == 2).all())
    vol = (np.einsum("ij,ij->i", fp[ft[:, 0]], np.cross(fp[ft[:, 1]], fp[ft[:, 2]]))).sum() / 6
    check("filled mesh orientation consistent (volume > 0)", vol > 0, f"vol={vol:.0f}")

    # 3) decimate: 구 sub5 (20480) -> 25%
    dp, dt = icosphere(R, 5)
    rp, rt, drep = rm.decimate(dp, dt, ratio=0.25)
    ratio = drep["tris_after"] / drep["tris_before"]
    check("decimate ratio near 25% (20-30%)", 0.20 <= ratio <= 0.30, str(drep))
    check("decimate max deviation < 0.3 mm", drep["max_dev_mm"] < 0.3)
    _, _, drep10 = rm.decimate(dp, dt, ratio=0.05)
    check("decimate 5% reports larger deviation", drep10["max_dev_mm"] > drep["max_dev_mm"], str(drep10))

    # 4) STL 왕복
    for asc in (False, True):
        p = os.path.join(tmp, f"rt_{int(asc)}.stl")
        rm.write_stl(p, fp, ft, ascii=asc)
        p2, t2 = rm.read_stl(p)
        same = len(p2) == len(fp) and len(t2) == len(ft) and np.allclose(np.sort(p2, 0), np.sort(fp, 0), atol=1e-4)
        check(f"STL round trip ({'ascii' if asc else 'binary'})", same, f"pts={len(p2)} tris={len(t2)}")

    # 5) voxel_down
    vp, vrep = rm.voxel_down(clean, 2.0)
    check("voxel_down reduces points", vrep["after"] < vrep["before"] / 2, str(vrep))
    check("voxel_down stays on sphere (radius err < 0.2 mm)",
          np.abs(np.linalg.norm(vp, axis=1) - R).mean() < 0.2)

    # 6) mesh_deviation 직접
    test = np.array([[0, 0, R + 1.0], [0, 0, 0.0]])
    dev = rm.mesh_deviation(test, dp, dt)
    check("mesh_deviation known distances", abs(dev[0] - 1.0) < 0.02 and abs(dev[1] - R) < 0.05, str(dev))

    passed = sum(ok for _, ok in RESULTS)
    total = len(RESULTS)
    print(f"\nRESULT {passed}/{total} {'ALL PASS' if passed == total else 'FAILED'}")

    # ---------------- 그림 3칸
    W, H = 1200, 490
    cv = Canvas(W, H)
    rot = rot_xy(-0.5, 0.6)
    s = 8.0
    # 칸 1: 점군 (회색 남김, 빨강 뺌, 파랑 놓친 튀는 점)
    xy, z = view(cloud, 200, 250, s, rot)
    cols = np.tile(np.array([[170, 170, 170]], np.uint8), (len(cloud), 1))
    cols[~keep] = (220, 30, 30)
    cols[truth & keep] = (30, 60, 220)
    order = np.r_[np.nonzero(keep)[0], np.nonzero(~keep)[0]]
    cv.dots(xy[order], z[order] + np.where(~keep[order], 1e3, 0), cols[order], size=1)
    cv.dots(xy[~keep], z[~keep] + 1e3, cols[~keep], size=2)
    cv.text(20, 15, "1 DENOISE", scale=3)
    cv.text(20, 400, f"OUTLIERS CAUGHT {caught*100:.1f}% ({(~keep & truth).sum()}/{n_out})", scale=2)
    cv.text(20, 420, f"GOOD POINTS LOST {lost*100:.2f}%", scale=2)
    cv.text(20, 440, "RED = REMOVED", col=(220, 30, 30), scale=2)

    # 칸 2: 구멍 메움 (메운 삼각형 주황)
    rot2 = rot_xy(0.25, -0.785)
    xy2, z2 = view(fp, 600, 250, s, rot2)
    base = np.tile(np.array([[150, 180, 210]], float), (len(ft), 1))
    base[len(ht):] = (240, 150, 40)
    cols2 = np.array([shade(fp, ft[i:i + 1], rot2, base[i])[0] for i in range(len(ft))])
    cv.tri_fill(xy2, z2, ft, cols2)
    cv.text(420, 15, "2 FILL HOLES", scale=3)
    cv.text(420, 400, f"BOUNDARY LOOPS {frep['loops_before']} -> {frep['loops_after']}", scale=2)
    cv.text(420, 420, f"ADDED TRIS {frep['added_triangles']}", scale=2)
    cv.text(420, 440, "ORANGE = FILLED", col=(220, 120, 20), scale=2)

    # 칸 3: 줄인 메시 (선)
    xy3, z3 = view(rp, 1000, 250, s, rot)
    cols3 = shade(rp, rt, rot, (170, 210, 160))
    cv.tri_fill(xy3, z3, rt, cols3)
    for t in rt:
        if (rp[t].mean(0) @ rot.T)[2] > 0:
            for a, b in ((0, 1), (1, 2), (2, 0)):
                cv.line(xy3[t[a]], xy3[t[b]], (60, 90, 60))
    cv.text(820, 15, "3 DECIMATE", scale=3)
    cv.text(820, 400, f"TRIS {drep['tris_before']} -> {drep['tris_after']}", scale=2)
    cv.text(820, 420, f"MAX DEV {drep['max_dev_mm']:.3f} MM", scale=2)
    cv.text(820, 440, f"MEAN DEV {drep['mean_dev_mm']:.3f} MM", scale=2)
    cv.text(20, H - 22, f"SELFTEST {passed}/{total}", col=(0, 130, 0) if passed == total else (200, 0, 0), scale=3)
    for x in (400, 800):
        cv.line((x, 10), (x, H - 10), (200, 200, 200))
    png = os.path.join(out_dir, "selftest_rev_mesh.png")
    cv.save(png)
    print("PNG", png)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
