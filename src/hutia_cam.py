# 휴티아 가공(CAM) 1차 — 곽두팔. 2.5D 윤곽 · 포켓 · 드릴 공구 경로 → G코드(Fanuc 꼴) · 공구 경로 점검.
#   쓰는 법:
#     ops = [C.contour(solid, tool_d=6), C.pocket(solid, tool_d=6, z_bottom=10), C.drill(solid)]
#     txt = C.gcode(ops, rpm=8000, feed=800)      # 문자열(.nc 로 저장)
#     rep = C.verify(solid, ops)                   # 공구가 부품을 파먹는지 · 포켓을 다 깎는지
#   좌표는 부품 좌표(mm) 그대로 — 공작물 원점은 부품 원점. 경로는 공구 끝 중심점.
#   한계(1차): 평 엔드밀 · 3축 · 위에서 본 2.5D 만(옆 구멍 · 곡면 가공 없음). 원호는 짧은 직선으로 나눔.
import math
import numpy as np
import cadquery as cq

SAFE = 5.0  # 부품 맨 위에서 띄우는 높이


def _bb(solid):
    v = solid.val() if hasattr(solid, "val") else solid
    return v, v.BoundingBox()


def _faces_at(v, z):
    """높이 z 단면의 면들(cq Face)."""
    bb = v.BoundingBox()
    big = max(bb.xlen, bb.ylen) * 2 + 20
    pl = cq.Face.makePlane(big, big, basePnt=cq.Vector(bb.center.x, bb.center.y, z), dir=cq.Vector(0, 0, 1))
    return list(v.intersect(pl).Faces())


def _area(w):
    try:
        return cq.Face.makeFromWires(w).Area()
    except Exception:
        return 0.0


def _offset(w, d, grow):
    """wire 를 |d| 만큼 키우거나(grow) 줄인다 — 방향(시계 · 반시계)과 상관없이. 못 하면 []."""
    a0 = _area(w)
    for s in (d, -d):
        try:
            out = w.offset2D(s, "arc")
        except Exception:
            continue
        out = [o for o in out if _area(o) > 1e-6]
        if not out:
            continue
        a = sum(_area(o) for o in out)
        if (a > a0) == grow:
            return out
    return []


def _pts(w, z, step=0.5):
    n = max(8, int(math.ceil(w.Length() / step)))
    ps = w.positions(list(np.linspace(0, 1, n + 1)))
    return [(p.x, p.y, z) for p in ps]


def _levels(z_top, z_bottom, step_down):
    n = max(1, int(math.ceil((z_top - z_bottom) / step_down - 1e-9)))
    return [z_top - (z_top - z_bottom) * (i + 1) / n for i in range(n)]


def contour(solid, tool_d=6.0, z_bottom=None, step_down=3.0, z_top=None):
    """바깥 윤곽 — 단면 바깥선을 공구 반지름만큼 밖으로. z_bottom 기본 = 부품 바닥."""
    v, bb = _bb(solid)
    r = tool_d / 2
    z_top = bb.zmax if z_top is None else z_top
    z_bottom = bb.zmin if z_bottom is None else z_bottom
    passes = []
    for z in _levels(z_top, z_bottom, step_down):
        zc = max(z, bb.zmin + 1e-3)  # 바닥 높이에서 자르면 단면이 비므로 살짝 위
        fs = _faces_at(v, zc)
        if not fs:
            continue
        outer = max((f.outerWire() for f in fs), key=_area)
        for o in _offset(outer, r, grow=True):
            passes.append(_pts(o, z))
    return {"type": "contour", "tool_d": tool_d, "passes": passes, "z_bottom": z_bottom}


def pocket(solid, tool_d=6.0, z_bottom=None, step_down=3.0, stepover=0.45, z_top=None):
    """위가 열린 포켓 — 단면의 안쪽 구멍(inner wire)을 공구 반지름만큼 줄이고, stepover×지름 씩 안으로 더 줄여 가며 깎는다.
    공구보다 작은 구멍은 건너뛴다(드릴 몫). z_bottom = 포켓 바닥 높이."""
    v, bb = _bb(solid)
    r = tool_d / 2
    z_top = bb.zmax if z_top is None else z_top
    if z_bottom is None:
        raise ValueError("포켓 바닥 높이(z_bottom)를 주세요")
    passes, regions = [], []
    for z in _levels(z_top, z_bottom, step_down):
        fs = _faces_at(v, z + 1e-3)
        for f in fs:
            for hole in f.innerWires():
                ring = _offset(hole, r, grow=False)
                if ring and abs(z - z_bottom) < 1e-9:  # 공구가 들어가는 구멍만 바닥 점검 대상
                    regions.append(hole)
                k = 0
                while ring and k < 200:
                    for w in ring:
                        passes.append(_pts(w, z))
                    ring = [x for w in ring for x in _offset(w, tool_d * stepover, grow=False)]
                    k += 1
    return {"type": "pocket", "tool_d": tool_d, "passes": passes, "z_bottom": z_bottom, "_regions": regions}


def drill(solid, min_d=0.5, max_d=30.0):
    """세로(Z) 축 원통 구멍을 찾아 드릴 점으로. 돌려줌 holes = [{x, y, d, z_top, z_bottom}]."""
    v, bb = _bb(solid)
    found = {}
    for f in v.Faces():
        if f.geomType() != "CYLINDER":
            continue
        ax = f._geomAdaptor().Cylinder().Axis()
        dz = ax.Direction().Z()
        if abs(abs(dz) - 1) > 1e-6:
            continue
        loc = ax.Location()
        rad = f._geomAdaptor().Cylinder().Radius()
        # 구멍인지(안쪽을 보는 면) — 면 법선이 축 쪽을 보면 구멍
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        u0, u1, v0, v1 = f._uvBounds()
        pp = BRepAdaptor_Surface(f.wrapped).Value((u0 + u1) / 2, (v0 + v1) / 2)
        c = cq.Vector(pp.X(), pp.Y(), pp.Z()); n = f.normalAt()
        to_axis = cq.Vector(loc.X() - c.x, loc.Y() - c.y, 0)
        if to_axis.Length < 1e-9 or n.dot(to_axis) <= 0:
            continue
        d = 2 * rad
        if not (min_d <= d <= max_d):
            continue
        fb = f.BoundingBox()
        key = (round(loc.X(), 3), round(loc.Y(), 3), round(d, 3))
        h = found.setdefault(key, {"x": key[0], "y": key[1], "d": key[2], "z_top": fb.zmax, "z_bottom": fb.zmin, "_span": 0.0})
        h["z_top"] = max(h["z_top"], fb.zmax); h["z_bottom"] = min(h["z_bottom"], fb.zmin)
        h["_span"] += u1 - u0  # 원통 둘레 각(라디안) — 모서리 필렛(1/4 원통)과 구멍(한 바퀴)을 가른다
    holes = sorted(({k: v for k, v in h.items() if k != "_span"} for h in found.values() if h["_span"] > 2 * math.pi * 0.99),
                   key=lambda h: (h["d"], h["x"], h["y"]))
    return {"type": "drill", "holes": holes}


def gcode(ops, rpm=8000, feed=800.0, plunge=200.0, safe=None, name="HUTIA"):
    """공구 경로 → G코드 문자열. 드릴은 G81(구멍 지름마다 공구 바꿈 T 번호)."""
    zs = [p[2] for op in ops for ps in op.get("passes", []) for p in ps] + [h["z_top"] for op in ops for h in op.get("holes", [])]
    safe = (max(zs) if zs else 0) + SAFE if safe is None else safe
    L = [f"%", f"O0001 ({name})", "G21 G90 G17 G40 G49 G80"]
    tool = 0
    for op in ops:
        if op["type"] in ("contour", "pocket"):
            tool += 1
            L += [f"(--- {op['type']} D{op['tool_d']:g} ---)", f"T{tool} M06", f"S{rpm} M03", f"G00 Z{safe:.3f}"]
            for ps in op["passes"]:
                x, y, z = ps[0]
                L += [f"G00 X{x:.3f} Y{y:.3f}", f"G01 Z{z:.3f} F{plunge:g}"]
                L += [f"G01 X{p[0]:.3f} Y{p[1]:.3f} F{feed:g}" if i == 1 else f"X{p[0]:.3f} Y{p[1]:.3f}" for i, p in enumerate(ps[1:], 1)]
                L.append(f"G00 Z{safe:.3f}")
        elif op["type"] == "drill":
            for d in sorted({h["d"] for h in op["holes"]}):
                tool += 1
                L += [f"(--- drill D{d:g} ---)", f"T{tool} M06", f"S{min(rpm, int(30000 / max(d, 1)))} M03", f"G00 Z{safe:.3f}"]
                hs = [h for h in op["holes"] if h["d"] == d]
                for i, h in enumerate(hs):
                    if i == 0:
                        L.append(f"G81 X{h['x']:.3f} Y{h['y']:.3f} Z{h['z_bottom'] - 0.3 * d:.3f} R{h['z_top'] + 1:.3f} F{plunge:g}")
                    else:
                        L.append(f"X{h['x']:.3f} Y{h['y']:.3f}")
                L += ["G80", f"G00 Z{safe:.3f}"]
    L += ["M05", "M30", "%"]
    return "\n".join(L) + "\n"


def stats(ops, feed=800.0, plunge=200.0):
    """자르는 길이(mm) · 어림 시간(분)."""
    cut = 0.0; down = 0.0
    for op in ops:
        for ps in op.get("passes", []):
            a = np.asarray(ps)
            cut += float(np.linalg.norm(np.diff(a[:, :2], axis=0), axis=1).sum())
            down += SAFE
        for h in op.get("holes", []):
            down += (h["z_top"] - h["z_bottom"]) + 1
    return {"cut_mm": round(cut, 1), "time_min": round(cut / feed + down / plunge, 2)}


def verify(solid, ops, n_sample=400):
    """공구 경로 점검. gouge = 공구(평 엔드밀을 끝 위 r 높이의 공으로 어림)가 부품을 파먹은 깊이 최대(mm, 0 이면 안전).
    uncut = 포켓 바닥에서 공구가 지나가지 않은 곳의 비율(0 이면 다 깎음)."""
    from scipy.spatial import cKDTree
    v, bb = _bb(solid)
    rep = {"gouge": 0.0, "uncut": 0.0, "checked": 0}
    for op in ops:
        if op["type"] not in ("contour", "pocket"):
            continue
        r = op["tool_d"] / 2
        pts = [p for ps in op["passes"] for p in ps]
        if not pts:
            continue
        idx = np.linspace(0, len(pts) - 1, min(n_sample, len(pts))).astype(int)
        for i in idx:
            x, y, z = pts[i]
            c = cq.Vertex.makeVertex(x, y, z + r + 0.01)
            dist = v.distance(c) if not v.isInside(cq.Vector(x, y, z + r + 0.01)) else -1.0
            rep["gouge"] = max(rep["gouge"], r - dist if dist < r - 1e-3 else 0.0)
            rep["checked"] += 1
        if op["type"] == "pocket" and op.get("_regions"):
            tree = cKDTree(np.asarray([(p[0], p[1]) for ps in op["passes"] for p in ps if abs(p[2] - op["z_bottom"]) < 1e-6]))
            miss = tot = 0
            from matplotlib.path import Path
            for w in op["_regions"]:
                poly = Path(np.asarray([(x, y) for x, y, _ in _pts(w, 0, 0.2)]))
                fb = w.BoundingBox()
                g = np.asarray([(gx, gy) for gx in np.arange(fb.xmin + 0.25, fb.xmax, 0.5) for gy in np.arange(fb.ymin + 0.25, fb.ymax, 0.5)])
                g = g[poly.contains_points(g)]
                tot += len(g)
                miss += int((tree.query(g)[0] > r + 0.05).sum()) if len(g) else 0
            rep["uncut"] = max(rep["uncut"], miss / tot if tot else 0.0)
    rep["gouge"] = round(rep["gouge"], 4); rep["uncut"] = round(rep["uncut"], 4)
    return rep
