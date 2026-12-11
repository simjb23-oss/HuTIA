# 휴티아 조립 — 조립 구속을 기록(doc["mates"])으로 남기고, 부품이 바뀌면 다시 맞춘다 · 부품표(BOM) · 간섭
# 담당: 김호철(0.5). 부품 모양은 hutia_model.rebuild 가 만들고, 여기서는 배치(placement x · y · z · rx · ry · rz)만 바꾼다.
#   자리(2026-12-10 세 축): 돌림 R = Rz(rz)·Ry(ry)·Rx(rx). rx · ry 가 없는 옛 문서는 Z 둘레만(전과 같음) — hutia_model.rot_matrix · set_rot · rigid.
#   구속에 "orient": True 가 있으면(조립 작업대에서 건 같은 축 · 면 맞춤 · 맞닿음) 축 · 법선이 어긋날 때 움직일 부품을 먼저 돌려 맞춘다.
# 구속 하나 = {"type", "base", "move", "gap", "angle", "base_ref", "move_ref", "off"} — base · move 는 부품 이름.
#   base_ref · move_ref 는 hutia_model.face_ref 형식(면 고르기). 없으면 부품 전체(축 · 바닥 · 윗면)로 맞춘다.
# 순서대로 풀고, 앞 구속이 움직인 부품을 뒤 구속이 다시 쓰면 몇 번 돌려 맞춘다(최대 PASSES).
import math
import os
import cadquery as cq
import hutia_model as M

PASSES = 4
TOL = 1e-4

MATE_TYPES = {
    "coaxial": "같은 축",       # 원통 축(없으면 외형 중심)을 기준 부품 축에 맞춘다. base_ref · move_ref 로 원통 면을 고르면 그 면의 축(방향은 아무 쪽이나, 평행만)
    "stack":   "맞붙이기",       # 움직일 부품 바닥을 기준 부품 윗면에 붙인다
    "offset":  "거리",          # 맞붙이기 + 사이 거리(gap, 파라미터 식 가능)
    "flush":   "면 맞춤",        # 고른 두 면(평면)이 한 평면에 오도록(법선 방향으로만 옮김, gap 만큼 띄움)
    "contact": "면 맞닿음",      # 고른 두 면이 마주 보며 닿게(gap 만큼 띄움)
    "seat":    "안쪽 바닥에 앉히기",  # 움직일 부품 바닥을 기준 부품 안쪽 바닥(위를 보는 평면, 윗면 아래)에 닿게(gap 만큼 띄움)
    "angle":   "각도",          # Z 축 둘레 돌림 각을 기준 부품 + angle 로
    "center":  "가운데 맞춤",     # 외형 중심 X · Y · Z 를 off 만큼 띄워 맞춘다. axes=[[x,y,z]…] 를 주면 그 방향으로만 옮긴다(나머지는 다른 구속에 맡김)
    "surface": "곡면 맞닿음",     # pts=[[px,py,pz, qx,qy,qz, nx,ny,nz, gap]…] — 움직일 부품 점 p · 기준 부품 면 위 점 q · 기준 면 바깥 법선 n(각자 자기 좌표).
                                 #   점마다 n·(p − q) = gap 이 되게 n 방향으로만 옮긴다(곡면 · 자유 곡면 접촉, 법선 방향 수만큼 묶음)
    "fix":     "고정",          # 그 부품은 움직이지 않음(move 만 씀)
}
# 옛 이름(hutia_model.MATE_NAMES) 과 같은 키는 그대로 받는다
MATE_NAMES = MATE_TYPES

# 재질 밀도는 hutia_plm.density 한 곳에서(모르는 재질이면 부품표 무게 칸을 비움)


def _idx(doc, name):
    for i, p in enumerate(doc["parts"]):
        if p["name"] == name:
            return i
    raise RuntimeError(f"부품을 찾지 못했습니다: {name}")


def add(doc, kind, base, move, **kw):
    """구속 하나를 기록에 더한다. base · move 는 부품 번호나 이름."""
    if kind not in MATE_TYPES:
        raise RuntimeError(f"모르는 조립 구속: {kind}")
    nm = lambda v: doc["parts"][v]["name"] if isinstance(v, int) else v
    m = {"type": kind, "base": nm(base) if base is not None else None, "move": nm(move), "gap": kw.pop("gap", 0.0)}
    m.update(kw)
    if m["base"] == m["move"]:
        raise RuntimeError("같은 부품끼리는 구속을 걸 수 없습니다")
    doc.setdefault("mates", []).append(m)
    return m


def remove(doc, k):
    doc.get("mates", []).pop(k)


def rename_part(doc, old, new):
    """부품 이름을 바꾸면 구속 기록도 같이 바꾼다(하위 조립 목록도)."""
    for g in doc.get("groups", []):
        g["parts"] = [new if n == old else n for n in g["parts"]]
    for m in doc.get("mates", []):
        for key in ("base", "move"):
            if m.get(key) == old:
                m[key] = new


def drop_part(doc, name):
    """부품을 지우면 그 부품이 걸린 구속도 지운다. 지운 개수를 돌려준다."""
    for g in doc.get("groups", []):
        if name in g["parts"]:
            g["parts"].remove(name)
    before = len(doc.get("mates", []))
    doc["mates"] = [m for m in doc.get("mates", []) if name not in (m.get("base"), m.get("move"))]
    return before - len(doc["mates"])


# ───────── 기하 ─────────
def _placed(doc, i, built):
    return M.placed(doc["parts"][i], built[i][0])


def _axis(solid):
    """부품의 주축: 넓이가 가장 큰 원통면의 축(점, 방향). 원통이 없으면 외형 중심 + Z."""
    best, area = None, 0.0
    for f in solid.val().Faces():
        if f.geomType() == "CYLINDER":
            a = f.Area()
            if a > area:
                best, area = f, a
    if best is not None:
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        cyl = BRepAdaptor_Surface(best.wrapped).Cylinder()
        ax = cyl.Axis(); p, d = ax.Location(), ax.Direction()
        return cq.Vector(p.X(), p.Y(), p.Z()), cq.Vector(d.X(), d.Y(), d.Z())
    c = solid.val().BoundingBox().center
    return cq.Vector(c.x, c.y, c.z), cq.Vector(0, 0, 1)


_FIND = {}  # solve 한 번 동안 (입체, 면 고르기) → 면. 부품 모양은 solve 중에 안 바뀌므로 다시 찾지 않는다(면 많은 STEP 부품이 느려서)


def _find(raw, ref):
    key = (id(raw.val()), repr(sorted(ref.items())))
    if key not in _FIND:
        f = M.find_face(raw, ref)
        c = f.Center()
        try:  # 통 원통은 무게중심이 축 위라 법선이 없다(같은 축에는 법선을 안 씀)
            n = f.normalAt(c)
        except Exception:
            n = None
        _FIND[key] = (f, c, n)
    return _FIND[key]


def _rot(pl, v):
    if M.turned(pl):
        return cq.Vector(*M.mat_vec(M.rot_matrix(pl), (v.x, v.y, v.z)))
    return v


def _cyl_axis(part, raw, ref):
    """고른 원통 면의 축(점, 방향) — 배치된 좌표."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    f = _find(raw, ref)[0]
    ad = BRepAdaptor_Surface(f.wrapped)
    if ad.GetType() != GeomAbs_Cylinder:
        raise RuntimeError("같은 축은 원통 면을 골라야 합니다")
    ax = ad.Cylinder().Axis(); p, d = ax.Location(), ax.Direction()
    pl = part["placement"]
    return _rot(pl, cq.Vector(p.X(), p.Y(), p.Z())) + cq.Vector(pl["x"], pl["y"], pl["z"]), _rot(pl, cq.Vector(d.X(), d.Y(), d.Z()))


def _face(solid, ref, part, raw):
    """ref(face_ref 형식, 부품 자기 좌표에서 고른 것)로 배치된 입체의 면을 찾는다."""
    f, c, n = _find(raw, ref)
    pl = part["placement"]
    c = _rot(pl, c)
    n = _rot(pl, n) if n is not None else None
    c = c + cq.Vector(pl["x"], pl["y"], pl["z"])
    return c, n


def _inner_floor(solid, at, reach=0.0):
    """기준 부품의 안쪽 바닥 높이: 위(+Z)를 보는 평면 중 맨 윗면보다 낮고, 움직일 부품 발치(축 at 과 그 둘레 reach/2) 바로 아래에
    실제로 면이 있는 것 가운데 가장 높은 것. (컵 모양 드럼이면 안쪽 바닥 — 테두리 고리 면은 축 아래에 없으니 빠진다)"""
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_OUT
    from OCP.gp import gp_Pnt
    r = reach / 2
    probes = [(at.x, at.y)] + [(at.x + dx * r, at.y + dy * r) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))] if r > 0 else [(at.x, at.y)]
    top = solid.val().BoundingBox().zmax
    best = None
    for f in solid.val().Faces():
        if f.geomType() != "PLANE":
            continue
        c = f.Center(); n = f.normalAt(c)
        if n.z < 0.999 or c.z > top - 1e-3:
            continue
        if all(BRepClass_FaceClassifier(f.wrapped, gp_Pnt(x, y, c.z), 1e-4).State() == TopAbs_OUT for x, y in probes):
            continue
        if best is None or c.z > best:
            best = c.z
    if best is None:
        raise RuntimeError("기준 부품에 안쪽 바닥(윗면보다 낮은, 위를 보는 평면)이 없습니다")
    return best


class _BB:
    def __init__(self, c):
        self.center = c


def _bbox(doc, i, built, placed_solid):
    """배치된 외형 상자의 가운데. 돌림이 없으면 원래 상자 가운데 + 자리(입체를 옮겨 복사하지 않음)."""
    pl = doc["parts"][i]["placement"]
    if not M.turned(pl):
        raw = built[i][0]
        c = M._solid_bb(raw).center
        return _BB(cq.Vector(c.x + pl["x"], c.y + pl["y"], c.z + pl["z"]))
    return placed_solid.val().BoundingBox()


def _move(part, v):
    pl = part["placement"]
    pl["x"] += v.x; pl["y"] += v.y; pl["z"] += v.z


def _gap(m, env):
    return float(M.resolve(m.get("gap", 0.0) or 0.0, env))


def _apply(doc, m, built, env, fixed, dry=False):
    a = _idx(doc, m["base"]) if m.get("base") else None
    b = _idx(doc, m["move"])
    if b in fixed and m["type"] != "fix":
        raise RuntimeError(f"「{m['move']}」은 고정이라 움직일 수 없습니다")
    if m["type"] == "fix":
        _LAST_DIRS[:] = []
        return cq.Vector(0, 0, 0)
    if built[a][0] is None or built[b][0] is None:
        raise RuntimeError("부품 모양이 없습니다(그 부품 작업에 오류)")
    pb = doc["parts"][b]; t = m["type"]
    # 배치된 입체(통째 복사라 면 많은 STEP 부품은 느림)는 쓰는 구속만 만든다
    refs = bool(m.get("base_ref") and m.get("move_ref"))
    rot = M.turned(doc["parts"][a]["placement"]) or M.turned(pb["placement"])
    need = t in ("stack", "offset", "seat") or (t == "center" and rot) or (t == "coaxial" and not refs)
    sa = _placed(doc, a, built) if need else None
    sb = _placed(doc, b, built) if need else None
    if t == "coaxial":
        if m.get("base_ref") and m.get("move_ref"):
            pa, da = _cyl_axis(doc["parts"][a], built[a][0], m["base_ref"]); pbv, db = _cyl_axis(pb, built[b][0], m["move_ref"])
        else:
            pa, da = _axis(sa); pbv, db = _axis(sb)
        if abs(abs(da.dot(db)) - 1) > 1e-3:
            raise RuntimeError("두 축이 평행하지 않습니다(조립 작업대에서 다시 걸면 돌려 맞춥니다 — orient)")
        d = pa - pbv
        v = d - da * d.dot(da)  # 축 방향 성분은 빼고 옮긴다
        dirs = _perp2(da)
    elif t in ("stack", "offset"):
        A, B = sa.val().BoundingBox(), sb.val().BoundingBox()
        g = _gap(m, env) if t == "offset" else 0.0
        v = cq.Vector(0, 0, (A.zmax + g) - B.zmin)
        dirs = [cq.Vector(0, 0, 1)]
    elif t in ("flush", "contact"):
        if not m.get("base_ref") or not m.get("move_ref"):
            raise RuntimeError("면 맞춤 · 맞닿음은 두 부품의 면을 골라야 합니다")
        ca, na = _face(sa, m["base_ref"], doc["parts"][a], built[a][0])
        cb, nb = _face(sb, m["move_ref"], pb, built[b][0])
        if abs(abs(na.dot(nb)) - 1) > 1e-3:
            raise RuntimeError("두 면이 평행하지 않습니다(돌림은 각도 구속으로 먼저 맞추세요)")
        if t == "contact" and na.dot(nb) > 0:
            raise RuntimeError("맞닿음은 두 면이 마주 봐야 합니다(같은 쪽을 보면 면 맞춤을 쓰세요)")
        if t == "flush" and na.dot(nb) < 0:
            raise RuntimeError("면 맞춤은 두 면이 같은 쪽을 봐야 합니다(마주 보면 맞닿음을 쓰세요)")
        want = ca + na * _gap(m, env)
        v = na * (want - cb).dot(na)
        dirs = [na]
    elif t == "seat":
        B = sb.val().BoundingBox()
        if m.get("base_ref"):  # 바닥 면을 골랐으면 그 면
            ca, na = _face(sa, m["base_ref"], doc["parts"][a], built[a][0])
            if na.z < 0.999:
                raise RuntimeError("안쪽 바닥은 위를 보는 평면이어야 합니다")
            floor = ca.z
        else:
            floor = _inner_floor(sa, _axis(sb)[0], min(B.xlen, B.ylen) / 2)
        v = cq.Vector(0, 0, floor + _gap(m, env) - B.zmin)
        dirs = [cq.Vector(0, 0, 1)]
    elif t == "angle":
        pa_ = doc["parts"][a]["placement"]; ang = float(M.resolve(m.get("angle", 0.0), env))
        if not dry:
            if M.tilted(pa_) or M.tilted(pb["placement"]):   # 세 축: b 의 돌림 = Z 둘레 angle · a 의 돌림
                M.set_rot(pb["placement"], M.mat_mul(M.axis_matrix((0, 0, 1), ang), M.rot_matrix(pa_)))
            else:
                pb["placement"]["rz"] = (pa_.get("rz", 0.0) + ang) % 360.0
        _LAST_DIRS[:] = []
        return cq.Vector(0, 0, 0)
    elif t == "center":
        A, B = _bbox(doc, a, built, sa), _bbox(doc, b, built, sb)
        off = m.get("off") or [0, 0, 0]
        v = cq.Vector(A.center.x + off[0] - B.center.x, A.center.y + off[1] - B.center.y, A.center.z + off[2] - B.center.z)
        dirs = [cq.Vector(1, 0, 0), cq.Vector(0, 1, 0), cq.Vector(0, 0, 1)]
        if m.get("axes"):  # 정해 준 방향 성분만(서로 직교한다고 본다)
            w = cq.Vector(0, 0, 0); dirs = []
            for d in m["axes"]:
                d = cq.Vector(*d).normalized(); w = w + d * v.dot(d); dirs.append(d)
            v = w
    elif t == "surface":
        import numpy as np
        if not m.get("pts"):
            raise RuntimeError("곡면 맞닿음은 닿는 점(pts)이 있어야 합니다")
        pa, pl = doc["parts"][a]["placement"], pb["placement"]
        rows, rhs, dirs = [], [], []
        for r in m["pts"]:
            p = _rot(pl, cq.Vector(*r[0:3])) + cq.Vector(pl["x"], pl["y"], pl["z"])
            q = _rot(pa, cq.Vector(*r[3:6])) + cq.Vector(pa["x"], pa["y"], pa["z"])
            n = _rot(pa, cq.Vector(*r[6:9])).normalized()
            rows.append([n.x, n.y, n.z]); rhs.append(r[9] - n.dot(p - q))
            if all(abs(n.dot(d)) < 0.985 for d in dirs):  # 10° 넘게 다른 법선만 방향으로 센다
                dirs.append(n)
        # 옮기는 방향은 서로 10° 넘게 다른 법선(dirs)이 펼친 공간 안으로만 — 거의 같은 법선끼리의 옆 방향은 잘 안 정해져
        #   반올림 잔차가 옆으로 크게 튀고, 여러 부품이 이어지면 되풀이할수록 커진다(H410 18→31→29 에서 발산)
        D = np.array([[d.x, d.y, d.z] for d in dirs])
        y = np.linalg.lstsq(np.array(rows) @ D.T, np.array(rhs), rcond=None)[0]
        x = D.T @ y
        v = cq.Vector(*map(float, x))
    else:
        raise RuntimeError(f"모르는 조립 구속: {t}")
    _LAST_DIRS[:] = dirs
    if not dry:
        _move(pb, v)
    return v


def _orient(doc, m, built, fixed):
    """orient 구속: 움직일 부품의 축(같은 축) · 법선(면 맞춤 · 맞닿음)을 기준 쪽에 맞게 돌린다(고른 면 가운데 둘레).
    같은 축은 가까운 쪽 방향으로, 면 맞춤은 같은 쪽, 맞닿음은 마주 보게. 돌린 각(도)을 돌려준다."""
    t = m["type"]
    if not m.get("orient") or t not in ("coaxial", "flush", "contact") or not (m.get("base_ref") and m.get("move_ref")):
        return 0.0
    a, b = _idx(doc, m["base"]), _idx(doc, m["move"])
    if b in fixed or built[a][0] is None or built[b][0] is None:
        return 0.0
    pa, pb = doc["parts"][a], doc["parts"][b]
    if t == "coaxial":
        _, da = _cyl_axis(pa, built[a][0], m["base_ref"]); c, db = _cyl_axis(pb, built[b][0], m["move_ref"])
        want = da if da.dot(db) >= 0 else -da
    else:
        _, da = _face(None, m["base_ref"], pa, built[a][0]); c, db = _face(None, m["move_ref"], pb, built[b][0])
        if da is None or db is None:
            return 0.0
        want = da if t == "flush" else -da
    db, want = db.normalized(), want.normalized()
    cosv = max(-1.0, min(1.0, db.dot(want)))
    ang = math.degrees(math.acos(cosv))
    if ang < 1e-6:
        return 0.0
    ax = db.cross(want)
    if ax.Length < 1e-9:  # 정반대: 아무 수직 축 둘레 180°
        ax = _perp2(db)[0]
    pb["placement"] = M.rigid(pb["placement"], M.axis_matrix((ax.x, ax.y, ax.z), ang), about=(c.x, c.y, c.z))
    return ang


_LAST_DIRS = []  # 마지막 _apply 가 맞춘 방향들(그 방향 성분만 옮김) — 한 부품의 구속을 한꺼번에 풀 때 쓴다


def _perp2(d):
    d = d.normalized()
    a = cq.Vector(1, 0, 0) if abs(d.x) < 0.9 else cq.Vector(0, 1, 0)
    u = d.cross(a).normalized()
    return [u, d.cross(u)]


def _solve_part(doc, ks, mates, built, env, fixed, errs):
    """한 부품에 걸린 이동 구속들을 한꺼번에: 구속마다 (방향 d, 필요한 이동 d·v) 를 모아 최소제곱으로 한 번에 옮긴다.
    하나씩 차례로 맞추면 비스듬한 면끼리(빼기 구배 · 비탈) 서로 밀어내며 아주 천천히 모인다."""
    import numpy as np
    rows, rhs = [], []
    pb = None
    for k in ks:
        try:
            v = _apply(doc, mates[k], built, env, fixed, dry=True)
        except Exception as e:
            errs[k] = str(e) or type(e).__name__
            continue
        pb = doc["parts"][_idx(doc, mates[k]["move"])]
        for d in _LAST_DIRS:
            rows.append([d.x, d.y, d.z]); rhs.append(d.dot(v))
    if not rows:
        return 0.0
    # 거의 평행한 구속 방향(1° 차이 마주 본 면 등)끼리는 옆 방향이 잘 안 정해진다 — 작은 특이값(최대의 2% 밑)은 버려 발산을 막는다
    x = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=0.02)[0]
    v = cq.Vector(*map(float, x))
    _move(pb, v)
    return v.Length


def solve(doc, built, env=None):
    """기록된 구속을 순서대로 다시 적용(부품 모양이 바뀌어도 다시 맞춰짐).
    돌려주는 것: {구속 번호: 오류 글}. 모든 구속을 만족할 때까지 최대 PASSES 번 돌리고, 안 맞으면 「서로 어긋남」.
    하위 조립(doc["groups"])이 있으면 맨 위 하위 조립은 통째로 움직인다(hutia_asm_sub.solve_groups)."""
    if doc.get("groups"):
        import hutia_asm_sub as S
        return S.solve_groups(doc, built, env, _solve_one)
    return _solve_one(doc, built, env)


def _solve_one(doc, built, env=None):
    env = env or {}
    _FIND.clear()
    mates = doc.get("mates", [])
    fixed = {_idx(doc, m["move"]) for m in mates if m["type"] == "fix" and any(p["name"] == m["move"] for p in doc["parts"])}
    errs = {k: m["broken"] for k, m in enumerate(mates) if m.get("broken")}   # 부품 바꾸기로 이어지지 않은 구속은 건너뜀(빨강)
    # 부품마다(처음 나온 순서) 그 부품을 움직이는 구속을 모은다. 각도는 돌림이라 먼저 따로.
    groups = {}
    for k, m in enumerate(mates):
        if m["type"] != "fix" and k not in errs:
            groups.setdefault(m["move"], []).append(k)
    for _ in range(PASSES):
        moved = 0.0
        for name, ks in groups.items():
            for k in [k for k in ks if mates[k]["type"] == "angle" and k not in errs]:
                try:
                    _apply(doc, mates[k], built, env, fixed)
                except Exception as e:
                    errs[k] = str(e) or type(e).__name__
            for k in [k for k in ks if mates[k].get("orient") and k not in errs]:   # 축 · 법선 돌려 맞추기(돌림이라 옮김보다 먼저)
                try:
                    if _orient(doc, mates[k], built, fixed) > 1e-6:
                        moved = max(moved, 1.0)
                except Exception as e:
                    errs[k] = str(e) or type(e).__name__
            ks = [k for k in ks if mates[k]["type"] != "angle" and k not in errs]
            if len(ks) == 1:
                try:
                    moved = max(moved, _apply(doc, mates[ks[0]], built, env, fixed).Length)
                except Exception as e:
                    errs[ks[0]] = str(e) or type(e).__name__
            elif ks:
                moved = max(moved, _solve_part(doc, ks, mates, built, env, fixed, errs))
        if moved < TOL:
            break  # 멈췄어도 아래에서 하나씩 확인 — 한꺼번에 풀면 서로 어긋난 구속이 중간값에 멈추므로
    for k, m in enumerate(mates):  # 마지막에도 움직이면 서로 어긋난 구속
        if k not in errs:
            try:
                if m["type"] != "fix" and _apply(doc, m, built, env, fixed, dry=True).Length > 1e-3:
                    errs[k] = "다른 구속과 어긋납니다(같은 부품을 두 구속이 다른 자리로 끕니다)"
            except Exception as e:
                errs[k] = str(e)
    return errs


def status(doc):
    """부품마다 몇 개의 구속에 걸렸는지 · 고정인지. 화면 트리에 쓰도록."""
    out = {p["name"]: {"mates": 0, "fixed": False} for p in doc["parts"]}
    for m in doc.get("mates", []):
        if m.get("move") in out:
            out[m["move"]]["mates"] += 1
            if m["type"] == "fix":
                out[m["move"]]["fixed"] = True
    return out


def describe(m):
    t = MATE_TYPES.get(m["type"], m["type"])
    if m["type"] == "fix":
        return f"{t}: {m['move']}"
    extra = ""
    if m["type"] in ("offset", "flush", "contact", "seat") and m.get("gap"):
        extra = f" (거리 {m['gap']})"
    if m["type"] == "angle":
        extra = f" ({m.get('angle', 0)}°)"
    return f"{t}: {m['base']} ← {m['move']}{extra}"


def rebuild_doc(doc):
    """문서 전체: 파라미터 → 부품마다 다시 만들기 → 조립 구속 다시 맞추기. hutia_model.rebuild_doc 대신 쓴다."""
    env, perrs = M.eval_params(doc)
    built = [M.rebuild(p, env=env) for p in doc["parts"]]
    merrs = solve(doc, built, env)
    return built, env, perrs, merrs


# ───────── 부품표(BOM) · 간섭 ─────────
def _base_name(name):
    """「볼트.2」 → 「볼트」: 같은 부품을 여러 개 놓은 것을 한 줄로 센다."""
    head, _, tail = name.rpartition(".")
    return head if head and tail.isdigit() else name


def bom(doc, built):
    """부품표: [{no, name, material, qty, mass_g, volume_cm3, size}] — 숨긴 부품도 넣는다(조립에 들어가니까)."""
    rows, seen = [], {}
    for part, b in zip(doc["parts"], built):
        s = b[0]
        key = (_base_name(part["name"]), part.get("material", "스테인리스"))
        vol = s.val().Volume() / 1000.0 if s is not None else 0.0
        if key in seen:
            seen[key]["qty"] += 1
            continue
        bb = s.val().BoundingBox() if s is not None else None
        r = {"name": key[0], "material": key[1], "qty": 1, "volume_cm3": round(vol, 2),
             "mass_g": (lambda d: round(vol * d, 1) if d else None)(__import__("hutia_plm").density(key[1])),
             "size": f"{bb.xlen:.0f}x{bb.ylen:.0f}x{bb.zlen:.0f}" if bb else ""}
        seen[key] = r; rows.append(r)
    for i, r in enumerate(rows, 1):
        r["no"] = i
    return rows


def bom_csv(rows, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["번호", "부품명", "재질", "수량", "무게(g)", "부피(cm³)", "외형(mm)"])
        for r in rows:
            w.writerow([r["no"], r["name"], r["material"], r["qty"], r["mass_g"], r["volume_cm3"], r["size"]])
    return path


def interference(doc, built, tol=1e-3, skip_hidden=True, pairs=None):
    """겹치는 부품 쌍: [(이름1, 이름2, 겹친 부피 mm³)] — 0 보다 큰 것만.
    상자가 안 겹치는 쌍은 불리언 없이 건너뛴다(65개 조립이면 2,080쌍 → 상자 겹침 쌍만). 숨긴(참고) 부품은 기본으로 뺀다.
    pairs=[(i, j)…] 를 주면 그 쌍만 본다."""
    n = len(doc["parts"])
    solids = [None if (skip_hidden and doc["parts"][i].get("hidden")) else _placed(doc, i, built) for i in range(n)]
    boxes = [s.val().BoundingBox() if s is not None else None for s in solids]

    def over(a, b):
        return a.xmin <= b.xmax and b.xmin <= a.xmax and a.ymin <= b.ymax and b.ymin <= a.ymax and a.zmin <= b.zmax and b.zmin <= a.zmax
    out = []
    for i, j in (pairs or [(i, j) for i in range(n) for j in range(i + 1, n)]):
        if solids[i] is None or solids[j] is None or not over(boxes[i], boxes[j]):
            continue
        try:
            v = solids[i].intersect(solids[j]).val().Volume()
        except Exception:
            v = 0.0
        if v > tol:
            out.append((doc["parts"][i]["name"], doc["parts"][j]["name"], round(v, 2)))
    return out


def explode(doc, built, scale=1.0, by_tree=True):
    """분해도 배치: {부품 이름: (dx, dy, dz)} — 기준(고정) 부품은 그대로, 나머지는 조립 가운데에서 바깥으로.
    by_tree=True 면 구속 나무(기준 → 부모 → 자식)의 깊이만큼 더 멀리(안쪽 부품이 먼저 빠지는 순서가 보이게).
    배치는 바꾸지 않는다 — 그릴 때 더해서 쓴다."""
    import numpy as np
    n = len(doc["parts"])
    cen, size = {}, {}
    for i in range(n):
        if built[i][0] is None:
            continue
        bb = _placed(doc, i, built).val().BoundingBox()
        cen[i] = np.array([bb.center.x, bb.center.y, bb.center.z]); size[i] = bb.DiagonalLength
    fixed = {m["move"] for m in doc.get("mates", []) if m["type"] == "fix"}
    parent = {}
    for m in doc.get("mates", []):
        if m["type"] != "fix" and m.get("base") and m["move"] not in parent:
            parent[m["move"]] = m["base"]

    def depth(name, k=0):
        while name in parent and k < 50:
            name = parent[name]; k += 1
        return k
    c0 = np.mean([cen[i] for i in cen], axis=0)
    big = max(size.values()) if size else 1.0
    out = {}
    for i, c in cen.items():
        name = doc["parts"][i]["name"]
        if name in fixed:
            out[name] = (0.0, 0.0, 0.0); continue
        d = c - c0; L = np.linalg.norm(d)
        d = d / L if L > 1e-6 else np.array([0, 0, 1.0])
        far = (L * 0.6 + 0.15 * big) * scale * (1 + 0.35 * (depth(name) - 1 if by_tree else 0))
        out[name] = tuple(float(x) for x in d * far)
    return out


def assembly_solid(doc, built, include_hidden=False):
    """배치된 부품을 한 덩어리(Compound)로 — 조립 STEP 내보내기 · 조립 도면용."""
    shapes = []
    for i, p in enumerate(doc["parts"]):
        if p.get("hidden") and not include_hidden:
            continue
        s = _placed(doc, i, built)
        if s is not None:
            shapes.append(s.val())
    if not shapes:
        raise RuntimeError("조립할 부품 모양이 없습니다")
    return cq.Workplane("XY").newObject([cq.Compound.makeCompound(shapes)])


def export_step(doc, built, path, baked=False):
    """조립 STEP: 부품마다 이름 · 색이 붙은 조립(cq.Assembly)으로 내보낸다 — FreeCAD 에서 부품 트리로 열린다.
    부품 모양은 자기 좌표 + STEP 위치(세 축 돌림 · 옮김). baked=True 면 옛 방식(놓인 모양을 그대로)."""
    import hutia_engine as E
    asm = cq.Assembly(name="HuTIA")
    for i, p in enumerate(doc["parts"]):
        s = _placed(doc, i, built)
        if s is None or p.get("hidden"):
            continue
        rgb = p.get("color") or E.PRESETS.get(p.get("material"), E.PRESETS["스테인리스"])[0]
        if baked:
            asm.add(s, name=p["name"], color=cq.Color(*rgb))
        else:   # 모양은 자기 좌표, 자리는 STEP 위치(돌림 행렬 + 옮김) — 다시 넣으면 자리가 그대로 돌아온다
            asm.add(built[i][0], name=p["name"], color=cq.Color(*rgb), loc=_loc(p["placement"]))
    asm.export(path) if hasattr(asm, "export") else asm.save(path, exportType="STEP")
    _step_unicode(path)
    return path


def _loc(pl):
    from OCP.gp import gp_Trsf
    R = M.rot_matrix(pl); tr = gp_Trsf()
    tr.SetValues(R[0][0], R[0][1], R[0][2], pl.get("x", 0.0), R[1][0], R[1][1], R[1][2], pl.get("y", 0.0),
                 R[2][0], R[2][1], R[2][2], pl.get("z", 0.0))
    return cq.Location(tr)


def read_step_asm(path):
    """조립 STEP → [(이름, 자기 좌표 모양 cq.Shape, 자리 dict)]. 부품마다 STEP 위치(쌓인 것 모두 곱함)를 자리로 되돌린다.
    휴티아가 내보낸 STEP 이 아니어도(다른 CAD 조립) 부품 · 위치가 있으면 그대로 읽는다."""
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.TDF import TDF_LabelSequence, TDF_Label
    from OCP.TDataStd import TDataStd_Name
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.gp import gp_Trsf
    d = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    r = STEPCAFControl_Reader(); r.SetNameMode(True)
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError(f"STEP 을 읽지 못했습니다: {path}")
    r.Transfer(d)
    st = XCAFDoc_DocumentTool.ShapeTool_s(d.Main())

    def name_of(l):
        a = TDataStd_Name()
        return a.Get().ToExtString() if l.FindAttribute(TDataStd_Name.GetID_s(), a) else ""

    out = []

    def walk(l, trsf, nm):
        nm = name_of(l) or nm
        if st.IsReference_s(l):
            ref = TDF_Label(); st.GetReferredShape_s(l, ref)
            t2 = trsf.Multiplied(st.GetLocation_s(l).Transformation())
            return walk(ref, t2, name_of(l) or nm)
        if st.IsAssembly_s(l):
            comps = TDF_LabelSequence(); st.GetComponents_s(l, comps)
            for k in range(1, comps.Length() + 1):
                walk(comps.Value(k), trsf, nm)
            return
        sh = st.GetShape_s(l)
        if sh.IsNull():
            return
        R = [[trsf.Value(i, j) for j in (1, 2, 3)] for i in (1, 2, 3)]
        pl = {"x": trsf.Value(1, 4), "y": trsf.Value(2, 4), "z": trsf.Value(3, 4)}
        M.set_rot(pl, R)
        out.append((nm or f"부품.{len(out) + 1}", cq.Shape.cast(sh), pl))

    labs = TDF_LabelSequence(); st.GetFreeShapes(labs)
    for k in range(1, labs.Length() + 1):
        walk(labs.Value(k), gp_Trsf(), "")
    return out


def import_step_asm(path, out_dir, doc=None):
    """조립 STEP 을 부품마다 나눠 넣는다: out_dir/부품이름.step(자기 좌표) + step 피처 부품 + 자리. doc 이 없으면 새 문서."""
    import re
    doc = doc if doc is not None else M.new_doc()
    if doc.get("parts") and not doc["parts"][0]["features"] and len(doc["parts"]) == 1:
        doc["parts"].clear()
    os.makedirs(out_dir, exist_ok=True)
    have = {p["name"] for p in doc["parts"]}
    for nm, sh, pl in read_step_asm(path):
        name = nm; k = 2
        while name in have:
            name = f"{nm}.{k}"; k += 1
        have.add(name)
        fn = os.path.join(out_dir, re.sub(r'[\/:*?"<>|]', "_", name) + ".step")
        cq.exporters.export(cq.Workplane(obj=sh), fn)
        p = M.new_part(name)
        p["features"].append({"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": fn}, "op": "union", "suppressed": False})
        p["placement"].update(pl)
        for key in ("rx", "ry"):
            if key not in pl:
                p["placement"].pop(key, None)
        doc["parts"].append(p)
    return doc


def _step_unicode(path):
    r"""STEP 규칙(ISO 10303-21)대로 한글 이름을 \X2\(UTF-16 4자리)\X0\ 로 바로잡는다.
    OpenCascade 는 UTF-8 바이트를 글자 하나씩(Latin-1)으로 \X2\00EB0093…\X0\ 처럼 써서 FreeCAD 에서 이름이 깨진다."""
    import re
    with open(path, "rb") as fp:
        txt = fp.read().decode("utf-8", errors="surrogateescape")

    def enc(u):
        return "\\X2\\" + "".join(f"{ord(c):04X}" for c in u) + "\\X0\\"

    def fix(m):
        h = m.group(1)
        cps = [int(h[k:k + 4], 16) for k in range(0, len(h), 4)]
        if all(c < 256 for c in cps):
            try:
                return enc(bytes(cps).decode("utf-8"))
            except UnicodeDecodeError:
                pass
        return m.group(0)
    out = re.sub(r"\\X2\\([0-9A-F]+)\\X0\\", fix, txt)
    def raw(m):  # OpenCascade 가 UTF-8 바이트를 한 글자씩(Latin-1) 다시 UTF-8 로 써 둔 것 → 바이트로 되돌려 읽는다
        u = m.group(0)
        try:
            u = u.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        return enc(u)
    out = re.sub(r"[^\x00-\x7f]+", raw, out)
    if out != txt:
        with open(path, "w", encoding="ascii", errors="replace", newline="") as fp:
            fp.write(out)
