# 휴티아 AI 다시 만들기 — 원본(STEP/BREP)을 읽어 특징을 글로 뽑고, AI 가 피처 트리를 짜고,
# 원본과 비교(부피 차 · 겉면 어긋남)해 어긋난 곳을 다시 AI 에게 보여 주며 고치게 한다.
# 좋아지면 남기고 나빠지면 되돌린다(점수 = 1 mm 안 겉면 % − 부피 차 %×1.5). 합격: 부피 ±3% · 최대 어긋남 1 mm.
import copy, json, math, re
import cadquery as cq
import hutia_model as M
import hutia_molding as MO
import hutia_compare as C

PASS_VOL, PASS_DEV = 3.0, 1.0


# ───────── 원본 읽기 ─────────
def load_ref(path):
    p = str(path)
    if p.lower().endswith(".brep"):
        return cq.Shape.importBrep(p)
    return cq.importers.importStep(p).val()


def optimal_bbox(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box(); BRepBndLib.AddOptimal_s(shape.wrapped, b, False, False)
    return [round(v, 2) for v in b.Get()]


def probe(ref, max_rows=60):
    """원본을 AI 가 읽을 글로: 크기 · 부피 · 면 종류 · 수평 평면(높이별) · 세로 원통(기둥 · 구멍) · 세운 평면(리브 · 벽)."""
    import collections
    s = ref
    lines = [f"크기(최적 상자) {optimal_bbox(s)} · 부피 {s.Volume():.0f} mm3 · 면 {len(s.Faces())}개 "
             f"{dict(collections.Counter(f.geomType() for f in s.Faces()))}"]
    hz = []; cyl = collections.defaultdict(list); vert = []
    for f in s.Faces():
        t = f.geomType(); bb = f.BoundingBox()
        try:
            n = f.normalAt()
        except Exception:
            continue
        if t == "PLANE" and abs(abs(n.z) - 1) < 1e-3:
            hz.append((f.Area(), bb.zmin, n.z, bb))
        elif t == "PLANE" and abs(n.z) < 0.2 and bb.zlen > 2 and f.Area() > 5:
            vert.append((f.Area(), n, bb))
        elif t == "CYLINDER":
            try:
                c = f._geomAdaptor().Cylinder(); ax = c.Axis().Direction(); l = c.Location()
            except Exception:
                continue
            if abs(ax.Z()) > 0.95:
                cyl[(round(c.Radius(), 2), round(l.X(), 1), round(l.Y(), 1))].append((bb.zmin, bb.zmax))
    lines.append("## 수평 평면(높이 z · 위+/아래- · 넓이 · x범위 · y범위) — 넓은 순")
    for A, z, nz, bb in sorted(hz, key=lambda r: -r[0])[:max_rows]:
        lines.append(f"z{z:.2f} {'+' if nz > 0 else '-'} A{A:.0f} x[{bb.xmin:.1f},{bb.xmax:.1f}] y[{bb.ymin:.1f},{bb.ymax:.1f}]")
    lines.append("## 세로 원통(반지름 · 중심 x,y · z범위) — 기둥 · 보스 · 구멍")
    for (r, x, y), zs in sorted(cyl.items(), key=lambda kv: -kv[0][0])[:max_rows]:
        if r >= 1.0:
            lines.append(f"r{r} ({x},{y}) z[{min(a for a, _ in zs):.1f},{max(b for _, b in zs):.1f}]")
    lines.append("## 세운 평면(넓이 · 법선 · 상자) — 리브 · 벽 · 거싯, 넓은 순")
    for A, n, bb in sorted(vert, key=lambda r: -r[0])[:max_rows]:
        lines.append(f"A{A:.0f} n({n.x:+.2f},{n.y:+.2f}) x[{bb.xmin:.1f},{bb.xmax:.1f}] y[{bb.ymin:.1f},{bb.ymax:.1f}] z[{bb.zmin:.1f},{bb.zmax:.1f}]")
    return "\n".join(lines)


def section_text(ref, angle=0.0, cx=0.0, cy=0.0, rmax=200.0):
    """(cx,cy) 를 지나는 세로 단면(angle°)의 윤곽 — (반지름, 높이) 선분. 회전체 · 링 윤곽을 읽을 때."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    a = math.radians(angle); d = cq.Vector(math.cos(a), math.sin(a), 0); n = cq.Vector(-math.sin(a), math.cos(a), 0)
    o = cq.Vector(cx, cy, 0)
    pl = cq.Face.makePlane(4 * rmax, 4 * rmax, o, n)
    m = BRepAlgoAPI_Section(ref.wrapped, pl.wrapped); m.Build()
    segs = []
    for e in cq.Shape.cast(m.Shape()).Edges():
        p0, p1 = e.startPoint(), e.endPoint()
        r0, r1 = (p0 - o).dot(d), (p1 - o).dot(d)
        if min(r0, r1) >= -0.01:
            segs.append(f"({r0:.2f},{p0.z:.2f})-({r1:.2f},{p1.z:.2f}) {e.geomType()[:4]}")
    return f"## 단면 {angle}° 중심({cx},{cy}) — (반지름,높이)\n" + "\n".join(sorted(segs))


# ───────── 되풀이 배치 찾기 · 높이별 단면 ─────────
def _circle_fit(P):
    """점들(2D)에 원 맞추기(대수식) → (cx, cy, r, 반지름 흔들림)."""
    import numpy as np
    x, y = P[:, 0], P[:, 1]
    A = np.c_[2 * x, 2 * y, np.ones(len(x))]
    (cx, cy, k), *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    r = math.sqrt(max(k + cx * cx + cy * cy, 0.0)); d = np.hypot(x - cx, y - cy)
    return float(cx), float(cy), r, float(np.abs(d - r).max())


def _ring1(P, cx, cy, min_n=3):
    """한 반지름 위 점들: 같은 각도 간격으로 되풀이되는지. 한 칸에 m 개(대칭 쌍 등)가 들어도 된다. 빈 칸도 찾는다."""
    import numpy as np
    n = len(P)
    if n < min_n:
        return None
    r = float(np.hypot(P[:, 0] - cx, P[:, 1] - cy).mean())
    ang = np.sort(np.degrees(np.arctan2(P[:, 1] - cy, P[:, 0] - cx)) % 360)
    tol = max(0.3, math.degrees(0.15 / max(r, 1.0)))
    # 1) 칸 N 개에 m 개씩 꽉 참
    for m in (1, 2, 3, 4):
        if n % m or n // m < min_n:
            continue
        N = n // m; step = 360.0 / N
        res = (ang - ang[0]) % step; res = np.where(res > step - tol, res - step, res)
        cl = np.sort(res)
        groups = np.split(cl, np.where(np.diff(cl) > tol)[0] + 1)
        if len(groups) == m and all(len(g) == N and np.ptp(g) <= tol for g in groups):
            return {"n": N, "total": N, "per": m, "r": round(r, 2), "start": round((ang[0] + 180) % 360 - 180, 2),
                    "step": round(step, 3), "missing": [], "arc": 360.0}
    # 2) 빈 칸이 있거나 원호(360 을 다 돌지 않음) — 한 칸에 m 개면 먼저 묶어 칸 가운데 각으로
    for m in (1, 2, 3, 4):
        if n % m or n // m < min_n:
            continue
        A = ang
        if m > 1:
            g0 = np.r_[np.diff(ang), ang[0] + 360 - ang[-1]]
            k = (int(g0.argmax()) + 1) % n
            A = np.r_[ang[k:], ang[:k] + 360]
            ch = A.reshape(-1, m)
            if np.ptp(ch, axis=1).max() > 0.4 * np.diff(ch.mean(1)).min():
                continue
            spans = ch - ch[:, :1]
            if np.ptp(spans, axis=0).max() > tol:
                continue
            A = np.sort(ch.mean(1) % 360)
        N = len(A)
        gaps = np.r_[np.diff(A), A[0] + 360 - A[-1]]
        if gaps.min() < tol:
            continue
        step = float(gaps.min()); q = gaps / step
        big = int(gaps.argmax())
        inner = np.delete(q, big)
        if np.abs(inner - np.round(inner)).max() * step > tol:
            continue
        full = 360.0 / step
        closed = abs(full - round(full)) * step <= tol and abs(q[big] - round(q[big])) * step <= tol
        a0 = A[(big + 1) % N]
        if closed:
            total = int(round(full)); arc = 360.0
            holes = [round(float((a + j * step + 180) % 360 - 180), 1) for a, g in zip(A, q) for j in range(1, int(round(g)))]
            if not holes:
                a0 = A[0]
        else:  # 원호: 가장 큰 빈칸이 끝
            total = int(round(float(np.delete(q, big).sum()))) + 1; arc = step * (total - 1)
            holes = [round(float((a + j * step + 180) % 360 - 180), 1) for i, (a, g) in enumerate(zip(A, q)) if i != big for j in range(1, int(round(g)))]
        return {"n": N, "total": total, "per": m, "r": round(r, 2), "start": round(float((a0 + 180) % 360 - 180), 2),
                "step": round(step, 3), "missing": holes, "arc": round(arc, 2)}
    return None


def _ring(P, min_n=3, tol=0.25):
    """같은 모양의 중심점들(2D)이 원 위에 같은 각도 간격으로 놓였는지. 반지름이 둘 이상 섞였으면 반지름별로 나눠 본다.
    맞으면 dict(n, total, per, cx, cy, r, start, step, missing) — 여러 반지름이면 가장 많은 것."""
    import numpy as np
    P = np.asarray(P, float)
    if len(P) < min_n:
        return None
    cx, cy, r, err = _circle_fit(P)
    if r < 1.0:
        return None
    d = np.hypot(P[:, 0] - cx, P[:, 1] - cy)
    order = np.argsort(d); ds = d[order]
    cuts = np.where(np.diff(ds) > max(tol, 0.004 * r))[0] + 1
    best = None
    for idx in np.split(order, cuts):
        if len(idx) < min_n or np.ptp(d[idx]) > max(tol, 0.004 * r) * 2:
            continue
        ring = _ring1(P[idx], cx, cy, min_n)
        if ring and (best is None or ring["n"] * ring["per"] > best["n"] * best["per"]):
            best = ring
    if best:
        best.update(cx=round(cx, 2), cy=round(cy, 2))
    return best


def find_patterns(ref, min_n=3):
    """원본 면을 (종류 · 넓이 · 높이 범위)로 묶고, 같은 묶음의 면 중심이 원 위에 같은 간격으로 놓이면 「N개 원형 배치」.
    같은 중심 · 같은 간격 · 같은 칸 수끼리 다시 합쳐 피처 하나 = 줄 하나로 돌려준다."""
    import collections
    groups = collections.defaultdict(list)
    for f in ref.Faces():
        A = f.Area()
        if A < 0.3:
            continue
        bb = f.BoundingBox(); c = f.Center()
        groups[(f.geomType(), round(A, 1), round(bb.zmin, 1), round(bb.zmax, 1))].append((c.x, c.y))
    found = {}
    for (t, A, z0, z1), v in groups.items():
        ring = _ring(v, min_n) if len(v) >= min_n else None
        if not ring:
            continue
        key = (ring["total"], round(ring["cx"]), round(ring["cy"]))
        g = found.get(key)
        if g is None:
            g = found[key] = dict(ring, faces=0, area=0.0, z=[z0, z1], r_rng=[ring["r"], ring["r"]])
        g["faces"] += 1; g["area"] += A * len(v)
        g["z"] = [min(g["z"][0], z0), max(g["z"][1], z1)]
        g["r_rng"] = [min(g["r_rng"][0], ring["r"]), max(g["r_rng"][1], ring["r"])]
        if ring["n"] > g["n"]:
            g.update(n=ring["n"], missing=ring["missing"], start=ring["start"])
    return sorted((g for g in found.values() if g["faces"] >= 2), key=lambda g: -g["area"])


def patterns_text(pats, top=12):
    if not pats:
        return "## 되풀이 배치: 찾은 것 없음"
    rows = ["## 되풀이 배치(같은 모양이 같은 각도로 되풀이됨 — 하나만 만들고 cpattern 으로 되풀이할 것)"]
    for g in pats[:top]:
        part = "" if g["n"] == g["total"] else f" · {g['total']}칸 중 {g['n']}개(빈 자리 {g['missing'][:6]}°)"
        if g.get("arc", 360.0) < 359.9:
            part += f" · 원호(cpattern angle={g['arc']}, 첫 각부터)"
        rows.append(f"{g['n']}개 원형 배치 — 중심({g['cx']},{g['cy']}) · 간격 {g['step']}° · 첫 각 {g['start']}° · "
                    f"반지름 {g['r_rng'][0]:.1f}~{g['r_rng'][1]:.1f} · z[{g['z'][0]},{g['z'][1]}] · 면 {g['faces']}종{part}")
    return "\n".join(rows)


SECTION_LIMIT_S = 20.0   # 한 높이 단면 제한 — 넘으면 그 높이는 건너뛰고 기록(루프 전체는 멈추지 않는다)
_MESH = {}


def _mesh(ref, tol=0.05):
    """원본 겉면 삼각망(hutia_compare 와 같은 것) — 원본 하나에 한 번만 만든다."""
    k = id(ref)
    if k not in _MESH or _MESH[k][0] is not ref:
        _MESH.clear(); _MESH[k] = (ref, C._poly(ref, tol))
    return _MESH[k][1]


def _vtk_cut(ref, z):
    """삼각망을 z 평면으로 잘라(vtkCutter) 이어진 점열들 → [N×2 배열]. BRep 단면보다 수십~수백 배 빠르다."""
    import numpy as np
    from vtkmodules.vtkCommonDataModel import vtkPlane
    from vtkmodules.vtkFiltersCore import vtkCutter, vtkStripper
    from vtkmodules.util.numpy_support import vtk_to_numpy
    pl = vtkPlane(); pl.SetOrigin(0, 0, z); pl.SetNormal(0, 0, 1)
    cu = vtkCutter(); cu.SetCutFunction(pl); cu.SetInputData(_mesh(ref)); cu.Update()
    st = vtkStripper(); st.SetInputConnection(cu.GetOutputPort()); st.JoinContiguousSegmentsOn(); st.Update()
    out = st.GetOutput()
    if out.GetNumberOfPoints() == 0:
        return []
    X = vtk_to_numpy(out.GetPoints().GetData())[:, :2]
    lines = out.GetLines(); lines.InitTraversal()
    from vtkmodules.vtkCommonCore import vtkIdList
    ids = vtkIdList(); segs = []
    while lines.GetNextCell(ids):
        segs.append([ids.GetId(i) for i in range(ids.GetNumberOfIds())])
    # 끊긴 조각(면 경계에서 점이 안 합쳐진 곳)은 끝점끼리 이어 붙인다
    segs = [X[q] for q in segs if len(q) >= 2]
    loops = []
    while segs:
        cur = segs.pop()
        for _ in range(len(segs) + 1):
            if np.hypot(*(cur[0] - cur[-1])) < 1e-3:
                break
            j = next((j for j, q in enumerate(segs) if np.hypot(*(q[0] - cur[-1])) < 1e-3 or np.hypot(*(q[-1] - cur[-1])) < 1e-3), None)
            if j is None:
                break
            q = segs.pop(j)
            cur = np.r_[cur, (q if np.hypot(*(q[0] - cur[-1])) < 1e-3 else q[::-1])[1:]]
        if np.hypot(*(cur[0] - cur[-1])) < 1e-3:
            cur = cur[:-1]
        if len(cur) >= 3:
            loops.append(cur)
    return loops


def _brep_cut(ref, z):
    """예전 방식(BRep 단면) — 삼각망 자르기가 실패할 때만."""
    import numpy as np
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
    from OCP.TopTools import TopTools_HSequenceOfShape
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_EDGE
    pl = cq.Face.makePlane(2000, 2000, cq.Vector(0, 0, z), cq.Vector(0, 0, 1))
    near = [f for f in ref.Faces() if (lambda bb: bb.zmin - 1e-6 <= z <= bb.zmax + 1e-6)(f.BoundingBox())]
    if not near:
        return []
    m = BRepAlgoAPI_Section(cq.Compound.makeCompound(near).wrapped, pl.wrapped); m.Build()
    seq = TopTools_HSequenceOfShape(); ex = TopExp_Explorer(m.Shape(), TopAbs_EDGE)
    while ex.More():
        seq.Append(ex.Current()); ex.Next()
    if seq.Length() == 0:
        return []
    wires = TopTools_HSequenceOfShape(); ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(seq, 1e-4, False, wires)
    out = []
    for i in range(1, wires.Length() + 1):
        w = cq.Wire(wires.Value(i))
        k = max(24, min(400, int(w.Length() / 0.4)))
        out.append(np.array([tuple(w.positionAt(t))[:2] for t in np.linspace(0, 1, k, endpoint=False)]))
    return out


def _with_limit(fn, *a, limit=None):
    """fn 을 따로 돌려 limit 초 안에 안 끝나면 None(그 높이는 건너뜀)."""
    import threading
    box = {}
    t = threading.Thread(target=lambda: box.setdefault("r", fn(*a)), daemon=True)
    t.start(); t.join(SECTION_LIMIT_S if limit is None else limit)
    return box.get("r") if not t.is_alive() else None


SECTION_LOG = []   # 높이마다 (z, 방식, 초) — 건너뛴 높이도 남는다


def _loops_at(ref, z):
    """높이 z 수평 단면의 닫힌 고리들 → [(넓이, 중심, 점 배열)]. 넓이 + 는 바깥 테두리, − 는 구멍(감는 방향 기준).
    삼각망 자르기(VTK) 를 먼저, 안 되면 BRep 단면. 한 높이 SECTION_LIMIT_S 초 넘으면 건너뛰고 SECTION_LOG 에 남긴다."""
    import time
    import numpy as np
    t0 = time.time(); how = "vtk"
    try:
        polys = _with_limit(_vtk_cut, ref, z)
    except Exception:
        polys = None
    if not polys:
        how = "brep"
        polys = _with_limit(_brep_cut, ref, z, limit=max(1.0, SECTION_LIMIT_S - (time.time() - t0)))
    dt = round(time.time() - t0, 2)
    if polys is None:
        SECTION_LOG.append((z, "건너뜀(시간 넘음)", dt)); print(f"[단면] z={z} {dt}s 넘어 건너뜀", flush=True)
        return []
    SECTION_LOG.append((z, how, dt))
    out = []
    for P in polys:
        x, y = P[:, 0], P[:, 1]
        cr = x * np.roll(y, -1) - np.roll(x, -1) * y
        A = 0.5 * float(cr.sum())
        if abs(A) >= 0.2:   # 중심은 넓이 중심(삼각망 점은 고르게 찍히지 않아 점 평균은 쏠린다)
            c = np.array([((x + np.roll(x, -1)) * cr).sum(), ((y + np.roll(y, -1)) * cr).sum()]) / (6 * A)
            out.append((A, c, P))
    # 안팎: 다른 고리 안에 든 횟수가 홀수면 구멍
    from matplotlib.path import Path
    paths = [Path(P) for _, _, P in out]
    res = []
    for i, (A, c, P) in enumerate(out):
        depth = sum(1 for j, pa in enumerate(paths) if j != i and abs(out[j][0]) > abs(A) and pa.contains_point(c))
        res.append((abs(A) if depth % 2 == 0 else -abs(A), c, P))
    return res


def _simplify(P, eps):
    """닫힌 점열 줄이기(더글러스-포이커)."""
    import numpy as np

    def dp(Q):
        if len(Q) < 3:
            return list(Q)
        a, b = Q[0], Q[-1]; d = b - a; L = float(np.hypot(*d))
        dist = np.abs(d[0] * (Q[:, 1] - a[1]) - d[1] * (Q[:, 0] - a[0])) / L if L > 1e-9 else np.hypot(*(Q - a).T)
        i = int(dist.argmax())
        if dist[i] <= eps:
            return [a, b]
        return dp(Q[:i + 1])[:-1] + dp(Q[i:])
    i = int(np.hypot(*(P - P.mean(0)).T).argmax())
    Q = np.r_[P[i:], P[:i], P[i:i + 1]]
    return dp(Q)[:-1]


def _loop_text(A, c, P, eps):
    import numpy as np
    d = np.hypot(*(P - c).T); r = d.mean()
    kind = "살" if A > 0 else "구멍"
    if d.std() < 0.01 * r + 0.02:   # 삼각망 단면: 꼭짓점은 원 위, 그 사이는 현이라 조금 안쪽 → 위쪽 분위수가 참 반지름
        return f"{kind} 원 중심({c[0]:.2f},{c[1]:.2f}) r{float(np.percentile(d, 90)):.2f}"
    Q = _simplify(P, eps)
    e = eps
    while len(Q) > (60 if abs(A) > 2000 else 28) and e < 5:
        e *= 2; Q = _simplify(P, e)
    pts = ",".join(f"[{q[0]:.1f},{q[1]:.1f}]" for q in Q)
    return f"{kind} 넓이{abs(A):.0f} 중심({c[0]:.1f},{c[1]:.1f}) 꺾은선{len(Q)}점(±{e:.1f}) [{pts}]"


def auto_heights(ref, n=6):
    """단면 높이 n 곳: 면 넓이가 몰린 높이(잔 모양이 많은 곳)에 더 자주 — 넓이 가중 분위수, 서로 1.5 mm 넘게 떨어지게.
    수평 평면에 딱 걸리지 않게 0.137 mm 비킨다."""
    import numpy as np
    zc, w = [], []
    for f in ref.Faces():
        bb = f.BoundingBox(); A = f.Area()
        if A > 0.05:
            zc.append((bb.zmin + bb.zmax) / 2); w.append(math.sqrt(A))  # 큰 면 하나가 다 끌고 가지 않게
    zc, w = np.array(zc), np.array(w); o = np.argsort(zc); zc, w = zc[o], np.cumsum(w[o]) / w.sum()
    out = []
    for q in np.linspace(0, 1, n + 2)[1:-1]:
        z = float(zc[np.searchsorted(w, q)]) + 0.137
        if all(abs(z - a) > 1.5 for a in out):
            out.append(z)
    bb = ref.BoundingBox(); k = 0
    while len(out) < n and k < 40:  # 모자라면 빈 높이를 메운다
        k += 1
        cand = sorted(set([bb.zmin + 0.5, bb.zmax - 0.5] + [(a + b) / 2 for a, b in zip(sorted(out), sorted(out)[1:])]), key=lambda z: -min(abs(z - a) for a in out))
        out.append(cand[0] + 0.137)
    return sorted(round(z, 2) for z in out)


def zsections_text(ref, zs=None, n=6, eps=0.3, top=25):
    """높이 여러 곳(기본 6곳)의 수평 단면 — 고리마다 원(중심 · 반지름) 또는 줄인 꺾은선.
    같은 고리가 원형으로 되풀이되면 「N개 원형 배치 … 하나:」 한 줄로 묶는다."""
    import numpy as np
    bb = ref.BoundingBox()
    if zs is None:
        zs = auto_heights(ref, n)
    rows = []
    for z in zs:
        loops = _loops_at(ref, z)
        rows.append(f"### z={z} — 고리 {len(loops)}개")
        used = set(); lines = []
        order = sorted(range(len(loops)), key=lambda i: -abs(loops[i][0]))
        for i in order:
            if i in used:
                continue
            A, c, P = loops[i]
            same = [j for j in order if j not in used and (loops[j][0] > 0) == (A > 0)
                    and abs(abs(loops[j][0]) - abs(A)) < 0.03 * abs(A) + 0.3]
            ring = _ring([loops[j][1] for j in same]) if len(same) >= 3 else None
            if ring:
                used.update(same)
                gap = (f" 빈 자리 {ring['missing'][:6]}°" if ring["missing"] else "") + (f" 원호 angle={ring['arc']}" if ring.get("arc", 360) < 359.9 else "")
                lines.append(f"{ring['n']}개 원형 배치(중심({ring['cx']},{ring['cy']}) 간격 {ring['step']}° 첫 각 {ring['start']}°{gap}) 하나: "
                             + _loop_text(A, c, P, eps))
            else:
                used.add(i); lines.append(_loop_text(A, c, P, eps))
        rows += lines[:top] + ([f"… 고리 {len(lines) - top}개 더"] if len(lines) > top else [])
    return "## 높이별 수평 단면(x,y) — 살=재료 바깥 테두리, 구멍=그 안의 빈 곳\n" + "\n".join(rows)


EXAMPLE = """## 예제 — 사람이 직접 짠 H410 Base 트리 일부(원본 대비 1 mm 안 98%대). 이런 식으로 짠다:
f1 revolve «몸통 회전» pts=[[0,5.52],[71.3,5.52],[76.5,6.6],…,[84.48,21.02],…,[0,8.52]] — 바닥판 + 둥근 바깥벽을 단면 하나로
f7 pad «통풍 슬롯» op=cut profile=poly pts=[날개꼴 4점] x=0 y=-13 z=4 depth=6 — 하나만 만들고
f8 cpattern «슬롯 원형 패턴» feature=f7 n=16 angle=360 cx=0 cy=-13 — 되풀이 배치 목록의 중심 · 개수를 그대로
f20 mboss «기둥 1» x=66.97 y=11.81 od=13.94 hole=4.5 h=79 z0=8.52 draft=1
f30 mrib «거싯» x0,y0 → x1,y1 t=1.2 h=38.5 h1=4 z0=8.52 draft=0.5 — 높이가 줄어드는 삼각 거싯
f40 pad «세움 리브» profile=poly(반지름 76.4~81.7 · 폭 1.4) z=9 depth=17 → cpattern n=11 angle=250
  (빈 자리가 있으면 첫 각에 하나 만들고 angle 을 줄여 이어진 범위만 되풀이, 나머지는 따로)
f50 pad «루버 날개(곧은 막대)» profile=poly pts=[r15→r41 곧은 막대, 폭 3.85→4.48, 바깥 끝 반원] y=-13 z=2.02 depth=2.5
  → cpattern n=16 cx=0 cy=-13 — 슬롯 사이 막대는 휜 날개꼴이 아니라 반지름 방향 곧은 막대로(폭만 바깥으로 조금 넓게)
f60 pad «스위치 자리 자르기» op=cut 상자 x[-100,-66] y±25.3 → f61 revolve «볼록 벽» pts=[몸통 단면 그대로] cx=-33.2 cy=0 angle=25
  → mirror XZ — 몸통 둥근 벽이 한쪽만 불룩 튀어나온 곳은 몸통 단면을 다른 중심(cx)으로 짧게 돌려 붙인다
가운데가 (0,0) 이 아닌 배치는 cpattern 의 cx · cy 에 그 중심을 꼭 준다. 원형으로 되풀이되는 것을 하나하나 add 하지 않는다."""


# ───────── 비교 · 어긋난 곳 ─────────
def score(c):
    return c["within_pct"] - 1.5 * abs(c["vol_diff_pct"])


def passed(c):
    return abs(c["vol_diff_pct"]) <= PASS_VOL and c["max_dev"] <= PASS_DEV


def devmap_text(c, cell=12.0, top=15, thr=1.0):
    """1 mm 넘게 어긋난 점을 칸(cell mm)별로 모아: 원본에만 있는 것(빠뜨림) · 만든 것에만 있는 것(남음)."""
    import collections
    out = []
    for side, P, D in [("원본에만 있음(빠진 모양)", c["_pb"], c["_db"]), ("만든 것에만 있음(남는 모양)", c["_pa"], c["_da"])]:
        m = D > thr
        cells = collections.defaultdict(list)
        for p, dv in zip(P[m], D[m]):
            cells[(int(p[0] // cell), int(p[1] // cell))].append((float(p[2]), float(dv)))
        out.append(f"## {side}: {int(m.sum())}/{len(D)} 점")
        for (i, j), v in sorted(cells.items(), key=lambda kv: -len(kv[1]))[:top]:
            zs = [a for a, _ in v]
            out.append(f"x[{i*cell:.0f},{(i+1)*cell:.0f}] y[{j*cell:.0f},{(j+1)*cell:.0f}] 점{len(v)} z[{min(zs):.1f},{max(zs):.1f}] 최대{max(b for _, b in v):.1f}mm")
    return "\n".join(out)


def summary(c):
    return {k: v for k, v in c.items() if not k.startswith("_")}


# ───────── AI 에게 줄 글 · 답 적용 ─────────
FEATURE_HELP = """피처 종류(type)와 치수(params) — 단위 mm · 도, 빼기 방향 +Z:
- pad: 돌출. profile "circle"(d) | "rect"(w,h) | "poly"(pts [[x,y],...]), x,y = 단면 중심(poly 는 pts 에 더함), z = 시작 높이, depth, draft(°, 위로 좁아짐). op "union"|"cut"
- revolve: 회전. pts [[반지름,높이],...] 닫힌 윤곽, angle, cx,cy = 회전축 위치
- mboss: 나사 보스. x,y,od(뿌리 바깥 지름),hole,hole_depth,h,z0,draft,gussets,root_r
- mrib: 구배 리브. x0,y0,x1,y1,t(뿌리 두께),h(시작 높이),h1(끝 높이 — 주면 삼각 거싯),z0,draft,root_r
- snap: 스냅핏 후크. x,y,z0,L,t,w,overhang,angle,lead,material
- draft: 옆벽 빼기 구배. angle, sel "auto"
- vshell: 속 비우기. t, open ">Z", thick [[면 선택자, 두께],...]
- cpattern: 원형 패턴. feature(앞 피처 id), n, angle, axis "Z", cx, cy  · lpattern: feature,n,dx,dy,dz · mirror: feature, plane "XZ"|"YZ"
- fillet: r, sel(cadquery 선택자) — 실패하면 반지름을 줄이거나 그 모서리만 건너뜀
치수에 "=식" 으로 파라미터 표 이름을 쓸 수 있다(예: "=2*Pr")."""

ANSWER = """답은 JSON 하나만(설명 · 코드 울타리 없이):
{"params": [{"name": "R", "expr": "84.5"}],             // 파라미터 표에 더하거나 고칠 것(없으면 빈 목록)
 "add": [{"type": "pad", "name": "이름", "op": "union", "params": {...}}],   // 맨 뒤에 더할 피처
 "set": {"f12": {"d": 9.0}},                              // 있는 피처 치수 고치기(피처 id → 치수)
 "off": ["f7"],                                           // 끌 피처(지우지 않음)
 "why": "한 줄 이유"}
한 번에 너무 많이 바꾸지 말고 어긋난 곳이 큰 것부터 고친다. 처음(피처가 없을 때)은 큰 몸통부터 add 로 트리를 짠다."""


def tree_text(doc):
    rows = []
    for f in doc["parts"][0]["features"]:
        p = {k: v for k, v in f["params"].items() if v not in ("", [], None)}
        rows.append(f"{f['id']} {f['type']} «{f['name']}» op={f.get('op','union')}{' (꺼짐)' if f.get('suppressed') else ''} {json.dumps(p, ensure_ascii=False)}")
    params = ", ".join(f"{r['name']}={r['expr']}" for r in doc.get("params", []))
    return f"파라미터: {params or '없음'}\n" + ("\n".join(rows) or "(피처 없음)")


def build_prompt(goal, probe_txt, doc, c=None, dev_txt="", errors=None, history=(), extra=""):
    parts = ["너는 휴롬 원액기 부품을 3D CAD(휴티아) 피처 트리로 다시 만드는 설계자다. 원본을 그대로 베끼지 않고 사출 설계 피처로 짠다.",
             "## 사람이 한 말\n" + goal.strip(),
             "## 원본 특징\n" + probe_txt + ("\n\n" + extra if extra else ""),
             "## 지금 피처 트리\n" + tree_text(doc)]
    if c:
        parts.append(f"## 원본 대비 점수\n부피 차 {c['vol_diff_pct']}% · 최대 어긋남 {c['max_dev']}mm · 평균 {c['mean_dev']}mm · "
                     f"1mm 안 겉면 {c['within_pct']}% (합격: 부피 ±{PASS_VOL}% · 최대 {PASS_DEV}mm)\n" + dev_txt)
    if errors:
        parts.append("## 다시 만들기 오류(피처 id: 까닭)\n" + "\n".join(f"{k}: {v}" for k, v in errors.items()))
    if history:
        parts.append("## 지난 시도\n" + "\n".join(history[-6:]))
    parts += ["## 피처\n" + FEATURE_HELP, EXAMPLE, "## 답 형식\n" + ANSWER]
    return "\n\n".join(parts)


def parse(ans):
    if isinstance(ans, dict):
        return ans
    s = ans.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("JSON 답이 아닙니다")
    s = re.sub(r"//[^\n]*", "", s[i:j + 1])
    return json.loads(s)


MAX_ADD = 40


def apply_plan(doc, plan):
    """AI 답을 문서에 적용(제자리). 모르는 종류 · 없는 id · 너무 많은 추가는 거른다. 돌려주는 것: 바뀐 줄 목록."""
    part = doc["parts"][0]; done = []
    names = {r["name"]: r for r in doc.setdefault("params", [])}
    for r in plan.get("params") or []:
        n, e = str(r.get("name", "")).strip(), str(r.get("expr", "")).strip()
        if not re.match(r"^[A-Za-z_가-힣][\w가-힣]*$", n) or not e:
            continue
        if n in names:
            names[n]["expr"] = e
        else:
            doc["params"].append({"name": n, "expr": e}); names[n] = doc["params"][-1]
        done.append(f"파라미터 {n}={e}")
    ids = {f["id"]: f for f in part["features"]}
    for fid, ch in (plan.get("set") or {}).items():
        if fid in ids and isinstance(ch, dict):
            for k, v in ch.items():
                if k in ids[fid]["params"] or k in M.FEATURES[ids[fid]["type"]][1]:
                    ids[fid]["params"][k] = v
            done.append(f"{fid} 고침 {ch}")
    for fid in plan.get("off") or []:
        if fid in ids:
            ids[fid]["suppressed"] = True; done.append(f"{fid} 끔")
    for a in (plan.get("add") or [])[:MAX_ADD]:
        t = a.get("type")
        if t not in M.FEATURES or t in ("step", "sketch"):
            done.append(f"모르는 종류 건너뜀: {t}"); continue
        known = M.FEATURES[t][1]
        prm = {k: v for k, v in (a.get("params") or {}).items() if k in known or k in ("cx", "cy", "h1", "hole_depth")}
        f = M.new_feature(part, t, **prm)
        if a.get("op") in M.OPS:
            f["op"] = a["op"]
        if a.get("name"):
            f["name"] = str(a["name"])[:40]
        done.append(f"{f['id']} 더함 {t} «{f['name']}»")
    return done


def build(doc):
    env, perr = M.eval_params(doc)
    solid, errs, _ = M.rebuild(doc["parts"][0], env=env)
    errs = dict(errs); errs.update({f"파라미터 {k}": v for k, v in perr.items()})
    return solid, errs


def grade(solid, ref):
    """표준 채점기(hutia_compare) 하나로 — 점 배열까지 받아 어긋난 곳 칸 지도를 만든다."""
    return C.compare(solid, ref, keep=True)


def fit_loop(doc, ref, goal, rounds=15, ask=None, n=40000, log=print, probe_txt=None, extra=None, zs=None):
    """AI 다시 만들기: (doc 은 빈 문서여도 됨) → 매 회 비교 · 어긋난 곳을 보여 주고 AI 가 고침 → 좋아지면 남김.
    ask(prompt)->글 은 기본 hutia_ai.ask_model(Claude). 돌려주는 것: (가장 좋은 doc, 그 비교 결과, 기록)."""
    if ask is None:
        import hutia_ai as AI
        AI.MAX_TOKENS = max(AI.MAX_TOKENS, 8000)  # 트리 전체를 쓸 수 있게
        ask = AI.ask_model
    probe_txt = probe_txt or probe(ref)
    if extra is None:  # 되풀이 배치 + 높이 6곳 단면(원본에서 한 번만 뽑는다)
        extra = patterns_text(find_patterns(ref)) + "\n\n" + zsections_text(ref, zs)
    best, best_c, hist = copy.deepcopy(doc), None, []
    solid, errs = build(best) if best["parts"][0]["features"] else (None, {})
    if solid is not None and solid.vals():
        best_c = grade(solid, ref)
    for k in range(rounds):
        dev = devmap_text(best_c) if best_c else ""
        prompt = build_prompt(goal, probe_txt, best, best_c, dev, errs, hist, extra)
        try:
            plan = parse(ask(prompt))
        except Exception as e:
            hist.append(f"{k+1}회: 답을 못 읽음({e})"); log(hist[-1]); continue
        trial = copy.deepcopy(best)
        changes = apply_plan(trial, plan)
        solid, terrs = build(trial)
        if solid is None or not solid.vals():
            hist.append(f"{k+1}회: 입체가 안 나옴 — 되돌림 ({plan.get('why','')})"); log(hist[-1]); errs = terrs; continue
        c = grade(solid, ref)
        good = best_c is None or score(c) > score(best_c)
        hist.append(f"{k+1}회 {'남김' if good else '되돌림'}: 부피 {c['vol_diff_pct']}% · 최대 {c['max_dev']} · 1mm안 {c['within_pct']}% · "
                    f"{plan.get('why','')[:80]} · 바뀐 것 {len(changes)}")
        log(hist[-1])
        if good:
            best, best_c, errs = trial, c, terrs
            if passed(c):
                hist.append("합격"); log("합격"); break
    return best, best_c, hist


if __name__ == "__main__":  # 명령 줄: python hutia_reverse.py 원본.step "H410 Base 를 사출 피처로" [회수] [시작.hutia] [저장.hutia]
    import sys
    ref = load_ref(sys.argv[1])
    start = M.load(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] != "-" else M.new_doc()
    best, c, hist = fit_loop(start, ref, sys.argv[2], rounds=int(sys.argv[3]) if len(sys.argv) > 3 else 15)
    M.save(best, sys.argv[5] if len(sys.argv) > 5 else "ai_result.hutia")
    print(json.dumps(summary(c) if c else {}, ensure_ascii=False))
