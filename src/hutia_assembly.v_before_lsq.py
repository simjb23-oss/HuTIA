# 휴티아 조립 — 조립 구속을 기록(doc["mates"])으로 남기고, 부품이 바뀌면 다시 맞춘다 · 부품표(BOM) · 간섭
# 담당: 김호철(0.5). 부품 모양은 hutia_model.rebuild 가 만들고, 여기서는 배치(placement x · y · z · rz)만 바꾼다.
# 구속 하나 = {"type", "base", "move", "gap", "angle", "base_ref", "move_ref", "off"} — base · move 는 부품 이름.
#   base_ref · move_ref 는 hutia_model.face_ref 형식(면 고르기). 없으면 부품 전체(축 · 바닥 · 윗면)로 맞춘다.
# 순서대로 풀고, 앞 구속이 움직인 부품을 뒤 구속이 다시 쓰면 몇 번 돌려 맞춘다(최대 PASSES).
import math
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
    """부품 이름을 바꾸면 구속 기록도 같이 바꾼다."""
    for m in doc.get("mates", []):
        for key in ("base", "move"):
            if m.get(key) == old:
                m[key] = new


def drop_part(doc, name):
    """부품을 지우면 그 부품이 걸린 구속도 지운다. 지운 개수를 돌려준다."""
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
        _FIND[key] = (f, c, f.normalAt(c))
    return _FIND[key]


def _rot(pl, v):
    if pl.get("rz"):
        a = math.radians(pl["rz"]); ca, sa = math.cos(a), math.sin(a)
        return cq.Vector(v.x * ca - v.y * sa, v.x * sa + v.y * ca, v.z)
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
    if pl.get("rz"):
        a = math.radians(pl["rz"]); ca, sa = math.cos(a), math.sin(a)
        c = cq.Vector(c.x * ca - c.y * sa, c.x * sa + c.y * ca, c.z)
        n = cq.Vector(n.x * ca - n.y * sa, n.x * sa + n.y * ca, n.z)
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
    if not pl.get("rz"):
        raw = built[i][0]
        c = M._solid_bb(raw).center
        return _BB(cq.Vector(c.x + pl["x"], c.y + pl["y"], c.z + pl["z"]))
    return placed_solid.val().BoundingBox()


def _move(part, v):
    pl = part["placement"]
    pl["x"] += v.x; pl["y"] += v.y; pl["z"] += v.z


def _gap(m, env):
    return float(M.resolve(m.get("gap", 0.0) or 0.0, env))


def _apply(doc, m, built, env, fixed):
    a = _idx(doc, m["base"]) if m.get("base") else None
    b = _idx(doc, m["move"])
    if b in fixed and m["type"] != "fix":
        raise RuntimeError(f"「{m['move']}」은 고정이라 움직일 수 없습니다")
    if m["type"] == "fix":
        return cq.Vector(0, 0, 0)
    if built[a][0] is None or built[b][0] is None:
        raise RuntimeError("부품 모양이 없습니다(그 부품 작업에 오류)")
    pb = doc["parts"][b]; t = m["type"]
    # 배치된 입체(통째 복사라 면 많은 STEP 부품은 느림)는 쓰는 구속만 만든다
    refs = bool(m.get("base_ref") and m.get("move_ref"))
    rot = bool(doc["parts"][a]["placement"].get("rz") or pb["placement"].get("rz"))
    need = t in ("stack", "offset", "seat") or (t == "center" and rot) or (t == "coaxial" and not refs)
    sa = _placed(doc, a, built) if need else None
    sb = _placed(doc, b, built) if need else None
    if t == "coaxial":
        if m.get("base_ref") and m.get("move_ref"):
            pa, da = _cyl_axis(doc["parts"][a], built[a][0], m["base_ref"]); pbv, db = _cyl_axis(pb, built[b][0], m["move_ref"])
        else:
            pa, da = _axis(sa); pbv, db = _axis(sb)
        if abs(abs(da.dot(db)) - 1) > 1e-3:
            raise RuntimeError("두 축이 평행하지 않습니다(휴티아 조립은 아직 돌림 축 Z 만 맞춥니다)")
        d = pa - pbv
        v = d - da * d.dot(da)  # 축 방향 성분은 빼고 옮긴다
    elif t in ("stack", "offset"):
        A, B = sa.val().BoundingBox(), sb.val().BoundingBox()
        g = _gap(m, env) if t == "offset" else 0.0
        v = cq.Vector(0, 0, (A.zmax + g) - B.zmin)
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
    elif t == "angle":
        want = doc["parts"][a]["placement"].get("rz", 0.0) + float(M.resolve(m.get("angle", 0.0), env))
        pb["placement"]["rz"] = want % 360.0
        return cq.Vector(0, 0, 0)
    elif t == "center":
        A, B = _bbox(doc, a, built, sa), _bbox(doc, b, built, sb)
        off = m.get("off") or [0, 0, 0]
        v = cq.Vector(A.center.x + off[0] - B.center.x, A.center.y + off[1] - B.center.y, A.center.z + off[2] - B.center.z)
        if m.get("axes"):  # 정해 준 방향 성분만(서로 직교한다고 본다)
            w = cq.Vector(0, 0, 0)
            for d in m["axes"]:
                d = cq.Vector(*d).normalized(); w = w + d * v.dot(d)
            v = w
    else:
        raise RuntimeError(f"모르는 조립 구속: {t}")
    _move(pb, v)
    return v


def solve(doc, built, env=None):
    """기록된 구속을 순서대로 다시 적용(부품 모양이 바뀌어도 다시 맞춰짐).
    돌려주는 것: {구속 번호: 오류 글}. 모든 구속을 만족할 때까지 최대 PASSES 번 돌리고, 안 맞으면 「서로 어긋남」."""
    env = env or {}
    _FIND.clear()
    mates = doc.get("mates", [])
    fixed = {_idx(doc, m["move"]) for m in mates if m["type"] == "fix" and any(p["name"] == m["move"] for p in doc["parts"])}
    errs = {}
    for _ in range(PASSES):
        moved = 0.0
        for k, m in enumerate(mates):
            if k in errs:
                continue
            try:
                v = _apply(doc, m, built, env, fixed)
                moved = max(moved, v.Length)
            except Exception as e:
                errs[k] = str(e) or type(e).__name__
        if moved < TOL:
            return errs
    for k, m in enumerate(mates):  # 마지막에도 움직이면 서로 어긋난 구속
        if k not in errs:
            try:
                if _apply(doc, m, built, env, fixed).Length > 1e-3:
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


def interference(doc, built, tol=1e-3):
    """겹치는 부품 쌍: [(이름1, 이름2, 겹친 부피 mm³)] — 0 보다 큰 것만."""
    solids = [_placed(doc, i, built) for i in range(len(doc["parts"]))]
    out = []
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            if solids[i] is None or solids[j] is None:
                continue
            try:
                v = solids[i].intersect(solids[j]).val().Volume()
            except Exception:
                v = 0.0
            if v > tol:
                out.append((doc["parts"][i]["name"], doc["parts"][j]["name"], round(v, 2)))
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


def export_step(doc, built, path):
    """조립 STEP: 부품마다 이름 · 색이 붙은 조립(cq.Assembly)으로 내보낸다 — FreeCAD 에서 부품 트리로 열린다."""
    import hutia_engine as E
    asm = cq.Assembly(name="HuTIA")
    for i, p in enumerate(doc["parts"]):
        s = _placed(doc, i, built)
        if s is None or p.get("hidden"):
            continue
        rgb = p.get("color") or E.PRESETS.get(p.get("material"), E.PRESETS["스테인리스"])[0]
        asm.add(s, name=p["name"], color=cq.Color(*rgb))
    asm.export(path) if hasattr(asm, "export") else asm.save(path, exportType="STEP")
    _step_unicode(path)
    return path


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
