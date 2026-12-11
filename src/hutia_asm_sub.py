# 휴티아 조립 4차 — 하위 조립 · 자유도 · 부품 바꾸기 (김호철 2026-12-10)
#   하위 조립  doc["groups"] = [{"name": "스크류 묶음", "parts": [부품 이름…], "parent": 위 하위 조립 이름 | None, "pn"?}]
#             부품은 한 하위 조립에만 든다. 맨 위 하위 조립은 통째(강체)로 움직인다 — 밖 부품과의 구속이 안의 한 부품을 끌면
#             같은 움직임을 나머지 부품에도 준다(hutia_assembly.solve). 안끼리 구속은 그대로 풀린다.
#   자유도    부품마다 걸린 구속(움직일 쪽)에서 막힌 이동 방향 · 돌림 축을 모아 남은 이동 · 돌림을 센다.
#             0 = 완전 구속(초록) · 남음 = 덜 묶임(주황) · 구속 오류(서로 어긋남 · 못 찾음 · 이어지지 않음) = 넘침(빨강).
#             하위 조립 안 부품은 하위 조립 전체의 자유도(밖 구속만)를 같이 쓴다.
#   부품 바꾸기 부품 하나를 다른 STEP · .hutia 로 바꾸고, 걸린 구속의 면을 새 모양에서 같은 자리 · 같은 모양의 면으로 다시 잇는다.
#             못 이은 구속은 m["broken"] 에 까닭을 적고(빨강) 풀 때 건너뛴다. 먼저 같은 자기 좌표로 보고, 못 이은 것이 있으면
#             [모양 맞춰 놓기](상자 · 주축 후보 → 면 짝 맞춤)로 새 모양을 옛 모양에 겹치게 자리를 옮겨 다시 잇는다(6차).
import copy
import math
import os

import numpy as np
import cadquery as cq

import hutia_model as M

TOL_FACE = 0.05     # 면 다시 잇기: 같은 평면 · 같은 축으로 볼 거리(mm)
TOL_R = 0.02        # 원통 반지름 차(mm)


# ───────── 하위 조립 ─────────
def groups(doc):
    return doc.setdefault("groups", [])


def group(doc, name):
    return next((g for g in doc.get("groups", []) if g["name"] == name), None)


def group_of(doc, part_name):
    """부품이 바로 든 하위 조립(없으면 None)."""
    return next((g for g in doc.get("groups", []) if part_name in g["parts"]), None)


def top_group(doc, part_name):
    g = group_of(doc, part_name)
    while g is not None and g.get("parent") and group(doc, g["parent"]) is not None:
        g = group(doc, g["parent"])
    return g


def children(doc, name):
    return [g for g in doc.get("groups", []) if g.get("parent") == name]


def members(doc, name):
    """하위 조립(안의 하위 조립까지)의 부품 이름 — 문서 순서."""
    g = group(doc, name)
    if g is None:
        return []
    out = list(g["parts"])
    for c in children(doc, name):
        out += members(doc, c["name"])
    order = {p["name"]: i for i, p in enumerate(doc["parts"])}
    return sorted(set(out), key=lambda n: order.get(n, 1e9))


def make_group(doc, names, gname, parent=None):
    """부품(또는 하위 조립 이름)을 묶어 새 하위 조립. 다른 하위 조립에 들어 있던 부품은 빼서 옮긴다."""
    if not gname or group(doc, gname) is not None or any(p["name"] == gname for p in doc["parts"]):
        raise RuntimeError(f"하위 조립 이름이 비었거나 이미 있습니다: {gname}")
    pnames = {p["name"] for p in doc["parts"]}
    parts = [n for n in names if n in pnames]
    subs = [n for n in names if group(doc, n) is not None]
    if not parts and not subs:
        raise RuntimeError("묶을 부품을 고르세요")
    par = parent
    if par is None:   # 고른 것이 모두 같은 하위 조립 안이면 그 안에 새로 만든다
        ps = {(group_of(doc, n) or {}).get("name") for n in parts} | {group(doc, n).get("parent") for n in subs}
        par = ps.pop() if len(ps) == 1 else None
    for n in parts:
        g0 = group_of(doc, n)
        if g0 is not None:
            g0["parts"].remove(n)
    for n in subs:
        group(doc, n)["parent"] = gname
    g = {"name": gname, "parts": parts, "parent": par}
    groups(doc).append(g)
    return g


def ungroup(doc, gname):
    """하위 조립을 푼다 — 안의 부품 · 하위 조립은 한 층 위로."""
    g = group(doc, gname)
    if g is None:
        raise RuntimeError(f"하위 조립이 없습니다: {gname}")
    up = group(doc, g.get("parent")) if g.get("parent") else None
    if up is not None:
        up["parts"] += g["parts"]
    for c in children(doc, gname):
        c["parent"] = g.get("parent")
    doc["groups"].remove(g)
    return g


def drop_part(doc, name):
    for g in doc.get("groups", []):
        if name in g["parts"]:
            g["parts"].remove(name)


def rename_part(doc, old, new):
    for g in doc.get("groups", []):
        g["parts"] = [new if n == old else n for n in g["parts"]]


def _delta(old, new):
    """자리 old → new 의 통째 움직임(R, 옮김): new = R·old + t."""
    R0, R1 = np.array(M.rot_matrix(old)), np.array(M.rot_matrix(new))
    R = R1 @ R0.T
    t = np.array([new["x"], new["y"], new["z"]]) - R @ np.array([old["x"], old["y"], old["z"]])
    return R.tolist(), t.tolist()


def carry(doc, name, old, new, before=None, skip=()):
    """부품 name 이 자리 old → new 로 움직였을 때 같은 맨 위 하위 조립의 나머지 부품을 같은 만큼(before = 그때 자리들)."""
    g = top_group(doc, name)
    if g is None:
        return []
    R, t = _delta(old, new)
    moved = []
    for p in doc["parts"]:
        n = p["name"]
        if n == name or n in skip or n not in members(doc, g["name"]):
            continue
        pl0 = (before or {}).get(n, p["placement"])
        p["placement"] = M.rigid(pl0, R, shift=t)
        moved.append(n)
    return moved


def move_group(doc, gname, R=None, about=(0.0, 0.0, 0.0), shift=(0.0, 0.0, 0.0)):
    """하위 조립 통째로: 점 about 둘레 돌림 R 다음 옮김 shift."""
    R = R or [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
    ns = set(members(doc, gname))
    for p in doc["parts"]:
        if p["name"] in ns:
            p["placement"] = M.rigid(p["placement"], R, about=about, shift=shift)
    return sorted(ns)


def _same(a, b):
    return all(abs(float(a.get(k, 0.0) or 0.0) - float(b.get(k, 0.0) or 0.0)) < 1e-9 for k in ("x", "y", "z", "rx", "ry", "rz"))


def solve_groups(doc, built, env, solve_one):
    """하위 조립이 있으면: 한 번 풀고 → 밖 구속에 끌린 부품의 움직임을 그 맨 위 하위 조립 전체에(풀기 전 자리 기준) → 다시(최대 3번)."""
    tops = [g for g in doc.get("groups", []) if not g.get("parent") or group(doc, g["parent"]) is None]
    if not tops:
        return solve_one(doc, built, env)
    mates = doc.get("mates", [])
    errs = {}
    for _ in range(3):
        before = {p["name"]: copy.deepcopy(p["placement"]) for p in doc["parts"]}
        errs = solve_one(doc, built, env)
        changed = False
        for g in tops:
            ns = set(members(doc, g["name"]))
            fixed = any(m["type"] == "fix" and m.get("move") in ns for m in mates)
            drivers = [m["move"] for m in mates if m["type"] != "fix" and m.get("move") in ns and m.get("base") not in ns]
            d = next((n for n in drivers if not _same(before[n], doc["parts"][_ix(doc, n)]["placement"])), None)
            if d is None:
                continue
            if fixed:   # 고정된 하위 조립을 밖 구속이 끌면 — 되돌리고 오류
                for n in ns:
                    doc["parts"][_ix(doc, n)]["placement"] = before[n]
                for k, m in enumerate(mates):
                    if m.get("move") in ns and m.get("base") not in ns and m["type"] != "fix":
                        errs[k] = f"하위 조립 「{g['name']}」 이 고정이라 움직일 수 없습니다"
                continue
            carry(doc, d, before[d], doc["parts"][_ix(doc, d)]["placement"], before=before)
            changed = True
        if not changed:
            break
    return errs


def _ix(doc, name):
    return next(i for i, p in enumerate(doc["parts"]) if p["name"] == name)


# ───────── 자유도 ─────────
def _rows(doc, built, m):
    """구속 하나가 움직일 부품에서 막는 (이동 방향들, 돌림 축들) — 조립 좌표."""
    import hutia_assembly as A
    t = m["type"]
    if t == "fix":
        I = [(1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)]
        return I, I
    mi = _ix(doc, m["move"]); part = doc["parts"][mi]; raw = built[mi][0]
    if t == "coaxial":
        if m.get("move_ref"):
            _p, d = A._cyl_axis(part, raw, m["move_ref"])
            d = np.array([d.x, d.y, d.z])
        else:
            d = np.array([0.0, 0.0, 1.0])
        P = _perp(d)
        return P, P
    if t in ("flush", "contact", "offset", "stack", "seat") or (t in ("coin", "dist") and m.get("move_ref")):
        n = np.array([0.0, 0.0, 1.0])
        if m.get("move_ref"):
            try:
                _c, nv = A._face(None, m["move_ref"], part, raw)
                if nv is not None:
                    n = np.array([nv.x, nv.y, nv.z])
            except Exception:
                pass
        return [tuple(n)], _perp(n)
    if t == "angle":
        return [], [(0.0, 0.0, 1.0)]
    if t == "center":
        ax = m.get("axes") or [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        return [tuple(a) for a in ax], []
    if t == "surface":
        pl = part["placement"]
        return [tuple(M.mat_vec(M.rot_matrix(pl), q[6:9])) for q in m.get("pts", [])], []
    return [], []


def _perp(d):
    d = np.asarray(d, float); d = d / (np.linalg.norm(d) or 1.0)
    a = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = np.cross(d, a); e1 /= np.linalg.norm(e1); e2 = np.cross(d, e1)
    return [tuple(e1), tuple(e2)]


def _free(rows):
    """막힌 방향들 → 남은 방향(정규 직교 바탕)."""
    if not rows:
        return [np.array(v) for v in ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))]
    A_ = np.array(rows, float)
    _u, s, vt = np.linalg.svd(A_)
    rank = int((s > 1e-6 * max(1.0, s[0])).sum())
    return [vt[k] for k in range(rank, 3)]


def dof(doc, built, mate_errs=None):
    """{부품 이름: {"t": [남은 이동 방향], "r": [남은 돌림 축], "n": 남은 수, "state": "full" | "under" | "over", "why": 글}}"""
    mates = doc.get("mates", [])
    errs = mate_errs or {}
    out = {}
    body = {}   # 부품 → 같이 움직이는 덩어리(맨 위 하위 조립 이름 또는 부품 이름)
    for p in doc["parts"]:
        g = top_group(doc, p["name"])
        body[p["name"]] = ("g", g["name"]) if g else ("p", p["name"])
    rows_t, rows_r, over, nm = {}, {}, {}, {}
    for k, m in enumerate(mates):
        mv = m.get("move")
        if mv not in body:
            continue
        b = body[mv]
        if b[0] == "g" and m.get("base") in members(doc, b[1]):
            continue   # 하위 조립 안끼리 — 덩어리 자유도에는 안 셈
        nm[b] = nm.get(b, 0) + 1
        if k in errs or m.get("broken"):
            over.setdefault(b, []).append(f"{k + 1}번 {m.get('broken') or errs[k]}")
            continue
        try:
            t, r = _rows(doc, built, m)
        except Exception as e:
            over.setdefault(b, []).append(f"{k + 1}번 {e}"); continue
        rows_t.setdefault(b, []).extend(t); rows_r.setdefault(b, []).extend(r)
    for p in doc["parts"]:
        b = body[p["name"]]
        ft, fr = _free(rows_t.get(b, [])), _free(rows_r.get(b, []))
        n = len(ft) + len(fr)
        if b in over:
            st, why = "over", "넘침 — " + " · ".join(over[b])
        elif n == 0:
            st, why = "full", "완전 구속"
        else:
            st, why = "under", f"덜 묶임 — 이동 {len(ft)} · 돌림 {len(fr)}"
        if b[0] == "g":
            why += f" (하위 조립 {b[1]} 통째)"
        out[p["name"]] = {"t": [v.tolist() for v in ft], "r": [v.tolist() for v in fr], "n": n, "state": st, "why": why, "mates": nm.get(b, 0)}
    return out


# ───────── 부품 바꾸기 ─────────
def _feats_from(path):
    """STEP · .hutia 파일 → (피처들, 재질, 파라미터들)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".step", ".stp"):
        return [{"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": path}, "op": "union", "suppressed": False}], None, []
    if ext == ".hutia":
        d = M.load(path)
        if not d["parts"]:
            raise RuntimeError("빈 .hutia 입니다")
        p = d["parts"][0]
        feats = copy.deepcopy(p["features"])
        base = os.path.dirname(os.path.abspath(path))
        for f in feats:   # 상대 경로 STEP 은 그 파일 옆으로
            if f["type"] == "step" and not os.path.isabs(f["params"].get("path", "")):
                f["params"]["path"] = os.path.join(base, f["params"]["path"])
        return feats, p.get("material"), d.get("params", [])
    raise RuntimeError(f"STEP · .hutia 만 됩니다: {path}")


def _geo(face):
    """면 → (종류, 정보) — 다시 잇기 비교용(자기 좌표)."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    t = face.geomType(); c = face.Center()
    info = {"c": np.array([c.x, c.y, c.z]), "area": face.Area()}
    if t == "PLANE":
        n = face.normalAt(c); info["n"] = np.array([n.x, n.y, n.z])
    ad = BRepAdaptor_Surface(face.wrapped)
    if ad.GetType() == GeomAbs_Cylinder:
        cy = ad.Cylinder(); ax = cy.Axis(); p, d = ax.Location(), ax.Direction()
        info.update(r=cy.Radius(), p=np.array([p.X(), p.Y(), p.Z()]), d=np.array([d.X(), d.Y(), d.Z()]))
    return t, info


def _dist(face, pt):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.gp import gp_Pnt
    v = BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, pt))).Vertex()
    ds = BRepExtrema_DistShapeShape(face.wrapped, v)
    return ds.Value() if ds.IsDone() else 1e9


def _xf_geo(g, xf):
    """면 정보 g(새 모양 자기 좌표)를 xf=(R, t) 로 옮긴 것 — 옛 모양 자기 좌표로."""
    if xf is None:
        return g
    R, t = xf; o = dict(g); o["c"] = R @ g["c"] + t
    if "n" in g:
        o["n"] = R @ g["n"]
    if "p" in g:
        o["p"] = R @ g["p"] + t; o["d"] = R @ g["d"]
    return o


def match_face(old_raw, ref, new_raw, xf=None, geos=None):
    """옛 모양에서 ref 로 고른 면과 같은 자리 · 같은 모양의 면을 새 모양에서 — (면 번호, 까닭).
    xf=(R, t): 새 자기 좌표 → 옛 자기 좌표(원점이 다른 개정판을 맞춰 놓은 뒤). geos: 새 면 정보를 미리 잰 것."""
    try:
        of = M.find_face(old_raw, ref)
    except Exception as e:
        return None, f"옛 면을 못 찾음({e})"
    t, o = _geo(of)
    best = None
    for i, f in enumerate(new_raw.val().Faces()):
        if f.geomType() != t:
            continue
        _tt, g = geos[i] if geos else _geo(f)
        g = _xf_geo(g, xf)
        if "r" in o:
            if "r" not in g or abs(g["r"] - o["r"]) > TOL_R or abs(abs(float(g["d"] @ o["d"])) - 1) > 1e-4:
                continue
            w = g["p"] - o["p"]; off = np.linalg.norm(w - (w @ o["d"]) * o["d"])
            if off > TOL_FACE:
                continue
            score = off + abs(float((g["c"] - o["c"]) @ o["d"])) * 1e-3
        elif t == "PLANE":
            if float(g["n"] @ o["n"]) < 0.9999 or abs(float((g["c"] - o["c"]) @ o["n"])) > TOL_FACE:
                continue
            q = o["c"] if xf is None else xf[0].T @ (o["c"] - xf[1])   # 옛 면 가운데를 새 자기 좌표로
            dd = _dist(f, q)
            if dd > max(TOL_FACE, 0.0):
                continue   # 옛 면 가운데가 새 면 위에 없으면(구멍 · 다른 자리) 다른 면
            score = dd + abs(g["area"] - o["area"]) / max(o["area"], 1e-9) * 1e-3
        else:
            score = np.linalg.norm(g["c"] - o["c"])
            if score > TOL_FACE:
                continue
        if best is None or score < best[0]:
            best = (score, i)
    if best is None:
        return None, "새 모양에 같은 자리 · 같은 모양의 면이 없음"
    return best[1], ""


# ───────── 모양 맞춰 놓기(원점이 다른 개정판 — 6차) ─────────
def _mass(raw):
    """(무게 중심, 주축 3개(열), 상자 대각선)."""
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    sh = raw.val(); gp = GProp_GProps(); BRepGProp.VolumeProperties_s(sh.wrapped, gp)
    c = gp.CentreOfMass(); I = gp.MatrixOfInertia()
    Im = np.array([[I.Value(i, j) for j in (1, 2, 3)] for i in (1, 2, 3)])
    _w, E = np.linalg.eigh(Im)
    return np.array([c.X(), c.Y(), c.Z()]), E, sh.BoundingBox().DiagonalLength


def _cube_rots():
    """축을 90° 단위로 돌린 24 가지."""
    import itertools
    out = []
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product((1, -1), repeat=3):
            R = np.zeros((3, 3))
            for r, (c, s_) in enumerate(zip(perm, sg)):
                R[r, c] = s_
            if np.linalg.det(R) > 0:
                out.append(R)
    return out


def _off(o, g2):
    """옛 면 o 와 옮긴 새 면 g2 의 어긋남(mm) — 평면: 법선 쪽 거리 · 원통: 축끼리 수직 거리 · 그 밖: 가운데 거리."""
    if "r" in o:
        w = g2["p"] - o["p"]; return float(np.linalg.norm(w - (w @ o["d"]) * o["d"]))
    if "n" in o:
        return abs(float((g2["c"] - o["c"]) @ o["n"]))
    return float(np.linalg.norm(g2["c"] - o["c"]))


def _pairs(old_t, new_t, xf, tol):
    """xf 로 옮긴 새 면 ↔ 옛 면 짝(종류 · 방향 · 반지름 · 넓이 반~두 배 · 어긋남 tol 안) — [(옛 번호, 새 번호)].
    개정판은 면이 늘거나 줄 수 있어 넓이는 느슨하게 보고, 같은 넓이 · 가까운 가운데를 먼저 고른다."""
    out, used = [], set()
    for i, (t, o) in enumerate(old_t):
        best = None
        for j, (tn, g) in enumerate(new_t):
            if tn != t or j in used:
                continue
            ra = g["area"] / max(o["area"], 1e-9)
            if not 0.5 <= ra <= 2.0:
                continue
            g2 = _xf_geo(g, xf)
            if "n" in o and ("n" not in g2 or float(g2["n"] @ o["n"]) < 0.999):
                continue
            if "r" in o and ("r" not in g2 or abs(g2["r"] - o["r"]) > TOL_R or abs(abs(float(g2["d"] @ o["d"])) - 1) > 1e-3):
                continue
            dd = _off(o, g2)
            if dd > tol:
                continue
            sc = dd + abs(math.log(ra)) + 1e-3 * float(np.linalg.norm(g2["c"] - o["c"]))
            if best is None or sc < best[0]:
                best = (sc, j)
        if best:
            out.append((i, best[1])); used.add(best[1])
    return out


def _refine_t(old_t, new_t, R, pairs, it=12):
    """짝 면으로 옮김 t 다시(평면: 법선 쪽 · 원통: 축에 수직 쪽 · 그 밖: 가운데). 바뀐 면(길어진 끝 등)에 끌리지 않게
    어긋남이 큰 짝의 무게를 줄여 가며(IRLS, 절댓값 합 최소) 푼다."""
    rows = []
    for i, j in pairs:
        o, g = old_t[i][1], new_t[j][1]
        if "r" in o:
            d = o["d"]; P = np.eye(3) - np.outer(d, d); rows.append((P, P @ (o["p"] - R @ g["p"])))
        elif "n" in o:
            n = o["n"]; rows.append((n[None, :], np.array([n @ (o["c"] - R @ g["c"])])))
        else:
            rows.append((np.eye(3), o["c"] - R @ g["c"]))
    if not rows:
        return None
    A0 = np.vstack([r[0] for r in rows])
    if np.linalg.matrix_rank(A0, tol=1e-6) < 3:
        return None
    w = np.ones(len(rows)); t = None
    for _ in range(it):
        A_ = np.vstack([r[0] * w[k] for k, r in enumerate(rows)]); b_ = np.concatenate([r[1] * w[k] for k, r in enumerate(rows)])
        t = np.linalg.lstsq(A_, b_, rcond=None)[0]
        res = np.array([np.linalg.norm(r[0] @ t - r[1]) for r in rows])
        w = 1.0 / np.sqrt(np.maximum(res, 1e-6))
    keep = [r for r, e in zip(rows, res) if e < 0.05]   # 끝으로: 거의 맞는 짝만으로 한 번 더(바뀐 면은 뺌)
    if keep and np.linalg.matrix_rank(np.vstack([r[0] for r in keep]), tol=1e-6) == 3:
        t = np.linalg.lstsq(np.vstack([r[0] for r in keep]), np.concatenate([r[1] for r in keep]), rcond=None)[0]
    return t


def align_shape(old_raw, new_raw):
    """새 모양을 옛 모양과 가장 잘 겹치게 놓는 (R, t) — 새 자기 좌표 → 옛 자기 좌표.
    상자(무게 중심) · 축 90° 24 가지와 주축 맞춤 4 가지를 후보로, 면 짝 맞춤으로 옮김을 다듬고 짝이 가장 많은 것을 고른다.
    돌려줌 {"R", "t", "pairs": 짝 수, "of": 옛 면 수, "how": 글} 또는 None."""
    co, Eo, Lo = _mass(old_raw); cn, En, Ln = _mass(new_raw)
    old_t = [_geo(f) for f in old_raw.val().Faces()]; new_t = [_geo(f) for f in new_raw.val().Faces()]
    cands = [("상자 · 축 90°", R) for R in _cube_rots()]
    for sg in ((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)):
        R = Eo @ np.diag(sg) @ En.T
        if np.linalg.det(R) < 0:
            R = Eo @ np.diag([-sg[0], sg[1], sg[2]]) @ En.T
        cands.append(("주축", R))
    coarse = max(0.1 * max(Lo, Ln), 1.0); fine = max(TOL_FACE, 1e-4 * max(Lo, Ln))
    best = None
    for how, R in cands:
        t = co - R @ cn
        pr = _pairs(old_t, new_t, (R, t), coarse)
        if not pr:
            continue
        t2 = _refine_t(old_t, new_t, R, pr)
        if t2 is not None:
            t = t2
        n = len(_pairs(old_t, new_t, (R, t), fine))
        if best is None or (n, len(pr)) > best[0]:
            best = ((n, len(pr)), how, R, t, n)
    if best is None:
        return None
    _k, how, R, t, n = best
    return {"R": R, "t": t, "pairs": n, "of": len(old_t), "how": how + " → 면 짝 맞춤"}


def _xf_place(pl, R, t):
    """옛 부품 자리 pl 에 맞춤 (R, t) 를 더한 새 부품 자리: P_new(x) = P_old(R x + t)."""
    out = dict(pl); w = M.to_world(pl, tuple(float(v) for v in t))
    out["x"], out["y"], out["z"] = (float(v) for v in w)
    return M.set_rot(out, (M.rot_np(pl) @ R).tolist())


def _link(doc, name, old_raw, new_raw, xf):
    """걸린 구속의 면을 새 모양에서 찾는다(문서는 안 바꿈)."""
    geos = [_geo(f) for f in new_raw.val().Faces()]
    rep = {"kept": [], "relinked": [], "broken": {}, "refs": {}}
    for k, m in enumerate(doc.get("mates", [])):
        sides = [s for s in ("base", "move") if m.get(s) == name]
        if not sides:
            continue
        bad = None; touched = False; refs = {}
        for s in sides:
            ref = m.get(s + "_ref")
            if not ref:
                continue
            i, why = match_face(old_raw, ref, new_raw, xf=xf, geos=geos)
            if i is None:
                bad = why; break
            refs[s + "_ref"] = M.face_ref(new_raw, i)
            touched = touched or refs[s + "_ref"] != ref
        if bad:
            rep["broken"][k] = f"부품을 바꾸며 이어지지 않음: {bad}"
        else:
            rep["refs"][k] = refs; (rep["relinked"] if touched else rep["kept"]).append(k)
    return rep


def replace_part(doc, built, pi, path, base_dir=None, env=None, align=True):
    """부품 pi 를 path(STEP · .hutia) 로 바꾼다. 이름 · 자리 · 품번(plm)은 그대로, 걸린 구속의 면은 다시 잇는다.
    같은 자기 좌표로 못 이은 구속이 있으면(원점이 다른 개정판) 새 모양을 옛 모양에 맞춰 놓고(자리를 옮겨) 다시 잇는다.
    돌려줌 {"kept": [구속 번호], "relinked": [구속 번호], "broken": {구속 번호: 까닭}, "aligned": None | {how, pairs, of, R, t}}."""
    part = doc["parts"][pi]; name = part["name"]
    old_raw = built[pi][0]
    feats, mat, params = _feats_from(path)
    newp = copy.deepcopy(part); newp["features"] = feats
    for k in ("ctx", "pattern", "sheet"):
        newp.pop(k, None)
    if mat:
        newp["material"] = mat
    have = {r["name"] for r in doc.get("params", [])}
    for r in params:   # .hutia 파라미터는 없는 것만 문서에
        if r["name"] not in have:
            doc.setdefault("params", []).append(copy.deepcopy(r))
    env2 = env if env is not None else M.eval_params(doc)[0]
    nb = M.rebuild(newp, env=env2, base_dir=base_dir)
    new_raw = nb[0]
    if new_raw is None:
        raise RuntimeError("새 모양을 만들지 못했습니다: " + "; ".join(f"{k} {v}" for k, v in (nb[1] or {}).items()))
    rep = _link(doc, name, old_raw, new_raw, None); rep["aligned"] = None
    if rep["broken"] and align:
        al = align_shape(old_raw, new_raw)
        if al is not None and np.linalg.norm(al["R"] - np.eye(3)) + np.linalg.norm(al["t"]) > 1e-6:
            rep2 = _link(doc, name, old_raw, new_raw, (al["R"], al["t"]))
            if len(rep2["broken"]) < len(rep["broken"]):
                rep = rep2
                rep["aligned"] = {"how": al["how"], "pairs": al["pairs"], "of": al["of"], "t": [round(float(v), 4) for v in al["t"]],
                                  "R": [[round(float(v), 6) for v in r] for r in al["R"]]}
                newp["placement"] = _xf_place(part["placement"], al["R"], al["t"])
    for k, m in enumerate(doc.get("mates", [])):
        if m.get("base") != name and m.get("move") != name:
            continue
        m.pop("broken", None)
        if k in rep["broken"]:
            m["broken"] = rep["broken"][k]
        else:
            m.update(rep["refs"].get(k, {}))
    rep.pop("refs", None)
    part.clear(); part.update(newp)
    part.setdefault("plm", {}).setdefault("history", []).append({"replaced_from": os.path.basename(path)})
    return rep
