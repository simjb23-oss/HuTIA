# 휴티아 기구 운동(Kinematics) 1차 — 박철중. 모터가 돌면 스크류 · 회전솔이 축 둘레로 돌고, 한 바퀴 동안 부딪힘(간섭 부피)과 가장 좁은 틈을 기록한다.
#   쓰는 법:
#     drv = [{"part": "스크류", "ratio": 1.0}, {"part": "회전솔", "ratio": -1.0}]     # ratio = 모터 한 바퀴에 그 부품이 도는 바퀴(음수 = 반대 방향)
#     res = MO.study(doc, built, drv, steps=24)                                         # built = rebuild_doc 결과(부품 자리 · 구속 반영)
#     res["max_interf"] (mm³, 0 이면 안 부딪힘) · res["min_gap"] = {"gap", "a", "b", "angle"} · res["frames"][k] = 각도마다 기록
#   축: 그 부품이 놓인 자리의 Z 축(부품 상자 가운데) — 같은 축 구속(coaxial)으로 맞춘 착즙기 부품 그대로. 다른 축은 drv 에 "axis": (x, y) 로.
#   점검 짝: 도는 부품 ↔ 서 있는 부품, 다르게 도는 부품끼리. 서로 상대 운동이 없는 짝(같은 축 · 같은 ratio)은 한 번만 잰다.
#   상자가 틈 한도(reach)보다 멀리 떨어진 짝은 건너뛴다(틈 = 상자 거리 이상이라 최소 틈이 될 수 없음).
import math
import time

import cadquery as cq
import numpy as np

import hutia_model as M


def _placed(doc, built):
    return [M.placed(p, b[0]) if b[0] is not None and not p.get("hidden") else None for p, b in zip(doc["parts"], built)]


def _axis_of(s):
    bb = s.val().BoundingBox()
    return (bb.center.x, bb.center.y)


def _turn(s, axis, deg):
    if abs(deg) < 1e-12:
        return s
    x, y = axis
    return s.rotate((x, y, 0), (x, y, 1), deg)


def _rbox(s, axis):
    """축 둘레로 돌 때 쓸고 지나가는 상자(원통을 감싼 상자)."""
    bb = s.val().BoundingBox(); x, y = axis
    r = max(math.hypot(px - x, py - y) for px in (bb.xmin, bb.xmax) for py in (bb.ymin, bb.ymax))
    return (x - r, y - r, bb.zmin, x + r, y + r, bb.zmax)


def _box(s):
    bb = s.val().BoundingBox()
    return (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)


def _box_dist(a, b):
    d = [max(0.0, a[i] - b[i + 3], b[i] - a[i + 3]) for i in range(3)]
    return math.sqrt(sum(v * v for v in d))


def _common(a, b):
    try:
        c = a.val().intersect(b.val())
        return c.Volume() if c is not None else 0.0
    except Exception:
        return 0.0


def _mesh(s, tol=0.01):
    """입체 → (꼭짓점 N×3, 삼각형 M×3). tol = 겉면과 삼각형 사이 최대 거리(mm) — 틈 값의 오차 한도."""
    vs, ts = s.val().tessellate(tol, 0.1)
    return np.array([(v.x, v.y, v.z) for v in vs], float), np.array(ts, np.int64)


def _rot_pts(P, axis, deg):
    if abs(deg) < 1e-12:
        return P
    t = math.radians(deg); c, s_ = math.cos(t), math.sin(t); x, y = axis
    Q = P.copy(); dx, dy = P[:, 0] - x, P[:, 1] - y
    Q[:, 0] = x + c * dx - s_ * dy; Q[:, 1] = y + s_ * dx + c * dy
    return Q


def _poly(P, T):
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    pts = vtkPoints(); pts.SetData(numpy_to_vtk(np.ascontiguousarray(P), deep=True))
    cells = np.hstack([np.full((len(T), 1), 3, np.int64), T]).ravel()
    ca = vtkCellArray(); ca.SetCells(len(T), numpy_to_vtkIdTypeArray(cells, deep=True))
    pd = vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(ca)
    return pd


def _crop(P, box, pad):
    m = np.all((P >= np.array(box[:3]) - pad) & (P <= np.array(box[3:]) + pad), axis=1)
    return m


class _Field:
    """한 부품의 거리장 — 쉬는 자세(0°) 삼각망으로 한 번만 만든다(VTK vtkImplicitPolyDataDistance, 안쪽이 음수).
    도는 부품끼리 잴 때는 묻는 점을 이 부품 자세로 거꾸로 돌려 넣는다 — 위치 찾개(locator)를 다시 만들지 않는다."""
    def __init__(self, P, T):
        from vtkmodules.vtkFiltersCore import vtkImplicitPolyDataDistance
        self.P, self.T = P, T
        self.box = (*P.min(0), *P.max(0))
        self.f = vtkImplicitPolyDataDistance(); self.f.SetInput(_poly(P, T))

    def eval(self, Q):
        from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
        from vtkmodules.vtkCommonCore import vtkDoubleArray
        out = vtkDoubleArray()
        self.f.FunctionValue(numpy_to_vtk(np.ascontiguousarray(Q), deep=True), out)
        return vtk_to_numpy(out).copy()


def _dist(fa, pose_a, fb, pose_b, reach):
    """두 부품 사이 가장 짧은 거리(부호: 음수 = 파고듦). pose = (축, 각도). 꼭짓점 → 상대 겉면, 양쪽으로. 돌려줌 (거리, 자리)."""
    best, at = float("inf"), None
    for (F, pf, G, pg) in ((fa, pose_a, fb, pose_b), (fb, pose_b, fa, pose_a)):
        P = _rot_pts(F.P, *pf)                       # F 꼭짓점의 지금 자리
        Q = _rot_pts(P, pg[0], -pg[1])               # G 쉬는 자세로
        m = _crop(Q, G.box, reach)
        if not m.any():
            continue
        d = G.eval(Q[m])
        k = int(np.argmin(d))
        if d[k] < best:
            best = float(d[k]); at = tuple(round(float(v), 2) for v in P[m][k])
    return best, at


def study(doc, built, drivers, steps=24, turns=1.0, reach=10.0, tol=1e-3, mesh_tol=0.01, contact=0.02, progress=None):
    """모터 turns 바퀴를 steps 칸으로 나눠 돌리며 짝마다 간섭 부피 · 틈을 잰다. 돌려줌 = 결과 dict(위 설명)."""
    t0 = time.time()
    names = [p["name"] for p in doc["parts"]]
    solids = _placed(doc, built)
    drv = {}
    for d in drivers:
        if d["part"] not in names:
            raise ValueError(f"돌릴 부품이 없습니다: {d['part']}")
        i = names.index(d["part"])
        if solids[i] is None:
            raise ValueError(f"{d['part']} 입체가 없습니다(먼저 만들기 · 숨김 풀기)")
        drv[i] = {"ratio": float(d.get("ratio", 1.0)), "axis": tuple(d["axis"]) if d.get("axis") else _axis_of(solids[i])}
    live = [i for i, s in enumerate(solids) if s is not None]
    pairs, skipped = [], []
    for ai, a in enumerate(live):
        for b in live[ai + 1:]:
            ma, mb = drv.get(a), drv.get(b)
            if ma is None and mb is None:
                continue  # 둘 다 서 있음 — 운동과 상관없음(조립 간섭 점검이 따로 있다)
            same = ma and mb and abs(ma["ratio"] - mb["ratio"]) < 1e-12 and max(abs(ma["axis"][0] - mb["axis"][0]), abs(ma["axis"][1] - mb["axis"][1])) < 1e-6
            ba = _rbox(solids[a], ma["axis"]) if ma else _box(solids[a])
            bb_ = _rbox(solids[b], mb["axis"]) if mb else _box(solids[b])
            if _box_dist(ba, bb_) > reach:
                skipped.append((names[a], names[b])); continue
            pairs.append((a, b, bool(same)))
    fields = {i: _Field(*_mesh(solids[i], mesh_tol)) for i in {x for a, b, _ in pairs for x in (a, b)}}
    pose = lambda i, ang: (drv[i]["axis"], ang * drv[i]["ratio"]) if i in drv else ((0.0, 0.0), 0.0)
    frames = []
    best = {"gap": float("inf"), "a": None, "b": None, "angle": None, "at": None}   # 맞닿은 짝(틈 ≤ contact)은 뺀 가장 좁은 틈
    touch = set()
    worst = {"vol": 0.0, "a": None, "b": None, "angle": None}
    static_done, last = {}, {}
    n = max(1, int(steps))
    for k in range(n):
        ang = 360.0 * turns * k / n
        rows = []
        for a, b, same in pairs:
            if same and (a, b) in static_done:
                vol, gap, at = static_done[(a, b)]
            else:
                pad = min(reach, last.get((a, b), reach) + 1.0)   # 앞 칸 틈 + 1mm 안의 꼭짓점만 — 틈이 그보다 커졌으면 다시 넓게
                gap, at = _dist(fields[a], pose(a, ang), fields[b], pose(b, ang), pad)
                if gap > pad and pad < reach:
                    gap, at = _dist(fields[a], pose(a, ang), fields[b], pose(b, ang), reach)
                last[(a, b)] = max(gap, 0.0)
                vol = 0.0
                if gap < -contact:  # 파고듦 — 정확한 입체 겹침 부피를 잰다(닿기만 한 것은 부피 0)
                    ta = _turn(solids[a], drv[a]["axis"], ang * drv[a]["ratio"]) if a in drv else solids[a]
                    tb = _turn(solids[b], drv[b]["axis"], ang * drv[b]["ratio"]) if b in drv else solids[b]
                    vol = _common(ta, tb)
                if vol <= tol:
                    vol = 0.0  # 음수 거리가 삼각망 오차뿐이었으면 입체로는 안 겹침
                gap = 0.0 if vol > 0 else max(gap, 0.0)
                if same:
                    static_done[(a, b)] = (vol, gap, at)
            rows.append({"a": names[a], "b": names[b], "interf": round(vol, 4), "gap": round(gap, 4), "at": at})
            if vol > worst["vol"]:
                worst = {"vol": vol, "a": names[a], "b": names[b], "angle": ang}
            if vol <= tol and gap <= contact:
                touch.add((names[a], names[b]))
            elif vol <= tol and gap < best["gap"]:
                best = {"gap": gap, "a": names[a], "b": names[b], "angle": ang, "at": at}
        frames.append({"angle": round(ang, 3), "pairs": rows,
                       "interf": round(sum(r["interf"] for r in rows), 4),
                       "min_gap": round(min((r["gap"] for r in rows), default=float("inf")), 4)})
        if progress:
            progress(k + 1, n)
    hits = sorted({(r["a"], r["b"]) for f in frames for r in f["pairs"] if r["interf"] > tol})
    return {"drivers": [{"part": names[i], **v} for i, v in drv.items()], "steps": n, "turns": turns,
            "pairs": [(names[a], names[b]) for a, b, _ in pairs], "skipped": skipped, "frames": frames,
            "max_interf": round(worst["vol"], 4), "worst": worst, "hits": hits, "contacts": sorted(touch), "mesh_tol": mesh_tol,
            "min_gap": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in best.items()},
            "time_s": round(time.time() - t0, 2)}


def summary(res):
    """사람이 읽을 몇 줄."""
    g = res["min_gap"]
    L = [f"모터 {res['turns']:g}바퀴 · {res['steps']}칸 — 도는 부품: " + ", ".join(f"{d['part']}(×{d['ratio']:g})" for d in res["drivers"])]
    if res["max_interf"] > 0:
        L.append(f"✗ 부딪힘: " + ", ".join(f"{a}↔{b}" for a, b in res["hits"]) + f" · 가장 큰 간섭 {res['max_interf']:g} mm³"
                 f"({res['worst']['a']}↔{res['worst']['b']}, {res['worst']['angle']:g}°)")
    else:
        L.append("✓ 한 바퀴 동안 부딪힘 없음(간섭 0)")
    if res.get("contacts"):
        L.append("맞닿음(틈 0 · 파고듦 없음): " + ", ".join(f"{a}↔{b}" for a, b in res["contacts"]))
    if g["a"]:
        L.append(f"가장 좁은 틈 {g['gap']:g} mm(±{res.get('mesh_tol', 0.01):g}) — {g['a']}↔{g['b']} · 모터 {g['angle']:g}°" + (f" · 자리 {g['at']}" if g.get("at") else ""))
    L.append(f"잰 짝 {len(res['pairs'])}개 · 멀어서 건너뛴 짝 {len(res['skipped'])}개 · {res['time_s']}초")
    return L


def juicer_with_brush(doc=None):
    """착즙기 4부품 + 회전솔. 회전솔은 스트레이너 바깥 ~ 드럼 리브 안쪽 고리 틈에서 돌며 스트레이너 겉을 닦는다(치수는 식으로 따라감).
    솔 끝 ~ 스트레이너 0.5 · 솔 고리 바깥 ~ 리브 안쪽 1.5 · 바닥 위 0.5."""
    import juicer_parts as J
    import hutia_library as L
    if doc is None:
        doc = J.add_mates(J.juicer_doc())
    L.insert(doc, "회전솔")
    P = {r["name"]: r for r in doc["params"]}
    P["ring_w"]["expr"] = "2.5"; P["wiper_l"]["expr"] = "2"
    P["brush_d"]["expr"] = "strainer_d + 2*(ring_w + wiper_l) + 1"
    P["brush_h"]["expr"] = "screw_h"
    for r in ("brush_d", "brush_h"):
        P[r].pop("min", None); P[r].pop("max", None)  # 식으로 따라가니 범위 칸은 뺀다
    names = [p["name"] for p in doc["parts"]]
    i = names.index
    doc["mates"] = [m for m in doc.get("mates", []) if "회전솔" not in (m["base"], m["move"])]
    M.add_mate(doc, "coaxial", i("드럼"), i("회전솔"))
    M.add_mate(doc, "offset", i("드럼"), i("회전솔"), "=-(drum_h - wall) + 0.5")
    return doc


JUICER_DRIVERS = [{"part": "스크류", "ratio": 1.0}, {"part": "회전솔", "ratio": -1.0}]
