# 휴티아 모델 — 파라메트릭 기록(스펙 트리) · 다시 만들기 · 조립 · 도면
# 문서 = 부품 여러 개 + 파라미터 표 + 조립 구속, 부품 = 작업(feature) 순서 기록.
# 앞 작업의 치수(또는 파라미터)를 바꾸면 뒤 작업 · 조립 · 도면이 전부 다시 만들어진다.
# 저장 파일(.hutia)은 이 기록(JSON)이고, STEP · IGES · STL 은 내보내기다.
# 0.5: 스케치(평면 · 기준면 · 면 위) · 스윕 · 로프트 · 직선/원형 패턴 · 대칭 · 기준면 · 모서리 골라 필렛/모따기 · 파라미터 표(식)
import ast, copy, json, math
import cadquery as cq
import hutia_engine as E
from hutia_sketch import Sketch, arc_mid

FORMAT = "hutia/2"
OLD_FORMATS = ("hutia/1",)

# 작업 종류: 이름 · 기본 치수 · 새 입체를 만드는지(True: op 를 고름, False: 앞 입체를 고침, None: 모양 없음)
FEATURES = {
    "sketch":   ("스케치",     {"plane": "XY", "sk": {"pts": [], "lines": [], "circles": [], "arcs": [], "cons": [], "fixed": []}}, None),
    "datum":    ("기준면",     {"base": "XY", "offset": 10.0, "angle": 0.0}, None),
    "pad":      ("돌출",       {"profile": "rect", "w": 50.0, "h": 30.0, "d": 40.0, "pts": [], "x": 0.0, "y": 0.0, "z": 0.0, "depth": 20.0, "draft": 0.0, "sketch": "", "mid": 0.0, "reverse": 0.0}, True),
    "revolve":  ("회전",       {"pts": [[0, 0], [20, 0], [20, 40], [0, 40]], "angle": 360.0, "z": 0.0, "sketch": "", "axis": "V"}, True),
    "screw":    ("스크류 나선", {"outer_r": 15.0, "core_r": 9.0, "pitch": 12.0, "height": 60.0, "z": 0.0}, True),
    "sweep":    ("스윕",       {"profile": "", "path": "", "helix": 0.0, "pitch": 12.0, "height": 48.0, "radius": 10.0, "z": 0.0, "frenet": 1.0}, True),
    "loft":     ("로프트",     {"sections": [], "ruled": 0.0}, True),
    "hole":     ("구멍",       {"d": 5.0, "x": 0.0, "y": 0.0}, False),
    "pattern":  ("구멍 패턴",   {"d": 4.0, "cx": 0.0, "cy": 0.0, "r": 20.0, "n": 6.0, "start": 0.0}, False),
    "lpattern": ("직선 패턴",   {"feature": "", "n": 3.0, "dx": 20.0, "dy": 0.0, "dz": 0.0}, False),
    "cpattern": ("원형 패턴",   {"feature": "", "n": 6.0, "angle": 360.0, "axis": "Z", "cx": 0.0, "cy": 0.0}, False),
    "mirror":   ("대칭",       {"feature": "", "plane": "YZ"}, False),
    "fillet":   ("필렛",       {"r": 1.0, "sel": "all", "edges": []}, False),
    "chamfer":  ("모따기",     {"d": 1.0, "edges": [], "sel": ""}, False),
    "shell":    ("속 비우기",   {"t": 2.0, "open": ">Z"}, False),
    "boss":     ("보스",       {"x": 0.0, "y": 0.0, "dia": 10.0, "h": 8.0, "hole": 3.0}, False),
    "rib":      ("리브",       {"x0": 0.0, "y0": 0.0, "x1": 30.0, "y1": 0.0, "t": 2.0, "h": 10.0, "z0": ""}, False),
    "step":     ("STEP",       {"path": ""}, True),
    # 0.6 곡면(hutia_surface) — skin: 닫힌 단면들(둥근 사각 a·b·n·z·rot 또는 스케치 id)을 C2 B-스플라인으로, apex 를 주면 돔
    "skin":     ("곡면 로프트", {"sections": [{"a": 40.0, "b": 40.0, "n": 2.0, "z": 0.0, "rot": 0.0}, {"a": 30.0, "b": 30.0, "n": 2.0, "z": 40.0, "rot": 0.0}],
                                "apex": "", "m": 32.0}, True),
    "g2fillet": ("곡률 연속 필렛", {"d": 4.0, "edges": [], "sel": ""}, False),
    # 사출 부품(hutia_molding) — 빼기 방향 +Z, 실패하면 건너뛰고 경고(_warn)에 남김
    "draft":    ("빼기 구배",   {"angle": 1.0, "sel": "auto", "neutral": ""}, False),
    "vshell":   ("두께 다른 쉘", {"t": 2.0, "open": ">Z", "thick": []}, False),
    "mrib":     ("구배 리브",   {"x0": 0.0, "y0": 0.0, "x1": 30.0, "y1": 0.0, "t": 1.5, "h": 10.0, "z0": "", "draft": 1.0, "root_r": 0.5, "h1": "", "strict": 0.0}, False),
    "mboss":    ("나사 보스",   {"x": 0.0, "y": 0.0, "od": 8.0, "hole": 3.0, "h": 10.0, "z0": "", "draft": 0.5, "gussets": 0.0, "root_r": 0.4, "hole_depth": "", "strict": 0.0}, False),
    "snap":     ("스냅핏",     {"x": 0.0, "y": 0.0, "z0": 0.0, "L": 12.0, "t": 1.6, "w": 6.0, "overhang": 1.0, "angle": 0.0, "lead": 30.0, "material": "ABS"}, False),
}
OPS = ["union", "cut", "intersect"]
OP_NAMES = {"union": "합치기", "cut": "빼기", "intersect": "교집합"}


def new_doc():
    return {"format": FORMAT, "units": "mm", "params": [], "mates": [], "parts": [new_part("부품.1")]}


def new_part(name):
    return {"name": name, "features": [], "placement": {"x": 0.0, "y": 0.0, "z": 0.0, "rz": 0.0},
            "material": "스테인리스", "color": None, "hidden": False}


def new_feature(part, ftype, **over):
    label, defaults, _ = FEATURES[ftype]
    n = sum(1 for f in part["features"] if f["type"] == ftype) + 1
    used = {f["id"] for f in part["features"]}
    i = 1
    while f"f{i}" in used:
        i += 1
    p = copy.deepcopy(defaults); p.update(over)
    f = {"id": f"f{i}", "type": ftype, "name": f"{label}.{n}", "params": p, "op": "union", "suppressed": False}
    part["features"].append(f)
    return f


# ───────── 파라미터 표(이름 = 식) ─────────
_FUNCS = {k: getattr(math, k) for k in ("sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sqrt", "radians", "degrees", "floor", "ceil")}
_FUNCS.update({"abs": abs, "min": min, "max": max, "round": round})
_CONSTS = {"pi": math.pi, "e": math.e}


def safe_eval(expr, env):
    """사칙연산 · 괄호 · math 함수 · 파라미터 이름만 되는 계산기(eval 안 씀)."""
    tree = ast.parse(str(expr).strip().lstrip("="), mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id in env:
                return float(env[n.id])
            if n.id in _CONSTS:
                return _CONSTS[n.id]
            raise NameError(f"모르는 이름: {n.id}")
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            ops = {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b, ast.Div: lambda: a / b,
                   ast.Pow: lambda: a ** b, ast.Mod: lambda: a % b, ast.FloorDiv: lambda: a // b}
            if type(n.op) in ops:
                return ops[type(n.op)]()
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords:
            return float(_FUNCS[n.func.id](*[ev(a) for a in n.args]))
        raise ValueError("식에 쓸 수 없는 것이 있습니다")
    return ev(tree)


def eval_params(doc):
    """파라미터 표를 계산한다. 돌려주는 것: ({이름: 값}, {이름: 오류}). 줄 순서와 상관없이 서로 참조해도 된다."""
    rows = doc.get("params", [])
    env, errs, left = {}, {}, list(rows)
    while left:
        nxt = []
        for r in left:
            try:
                env[r["name"]] = safe_eval(r["expr"], env)
            except NameError:
                nxt.append(r)
            except Exception as e:
                errs[r["name"]] = str(e)
        if len(nxt) == len(left):
            for r in nxt:
                try:
                    safe_eval(r["expr"], env)
                except Exception as e:
                    errs[r["name"]] = f"{e} (없는 이름이거나 서로 물고 도는 식)"
            break
        left = nxt
    return env, errs


def resolve(v, env):
    """치수 값: 숫자면 그대로, 「=식」 글자면 파라미터 표로 계산."""
    if isinstance(v, str) and v.strip().startswith("="):
        return safe_eval(v, env)
    if isinstance(v, list):  # 점 목록 · 단면 목록 안쪽의 식도 푼다(예: revolve pts [["=D/2-4", 0], …])
        return [resolve(x, env) for x in v]
    return v


def resolve_sheet(sm, env):
    """판금 기록 안(플랜지 · 구멍 dict 까지)의 「=식」 을 모두 계산한 사본. 지름 0 이하 구멍은 뺀다(「구멍 없음」). (주철민 0.9)"""
    def deep(v):
        if isinstance(v, dict):
            return {k: deep(x) for k, x in v.items()}
        if isinstance(v, list):
            return [deep(x) for x in v]
        return resolve(v, env)
    out = deep(sm)
    if isinstance(out.get("holes"), list):
        out["holes"] = [h for h in out["holes"] if not isinstance(h, dict) or float(h.get("d", 0) or 0) > 0]
    return out


def resolved_params(f, env):
    return {k: resolve(v, env) for k, v in f["params"].items()}


# ───────── 면 · 모서리 참조(다시 만들어도 같은 것을 찾게) ─────────
# 면 · 모서리 번호는 다시 만들면 바뀐다. 그래서 「법선 · 맨 끝 면인지 · 입체 크기 안에서의 상대 위치」를 저장하고,
# 다시 만들 때 그 조건에 가장 맞는 것을 찾는다(앞 치수가 바뀌어 입체가 커져도 상대 위치는 그대로).
def _bbox_rel(bb, p):
    def r(v, a, l):
        return (v - a) / l if l > 1e-9 else 0.5
    return [r(p.x, bb.xmin, bb.xlen), r(p.y, bb.ymin, bb.ylen), r(p.z, bb.zmin, bb.zlen)]


_BB_CACHE = __import__("weakref").WeakKeyDictionary()


def _solid_bb(solid):
    """입체 외형 상자 — 같은 입체면 한 번만 잰다(면 많은 STEP 부품은 한 번에 10초 넘게 걸려서. 김호철 2026-12-10)."""
    v = solid.val()
    try:
        bb = _BB_CACHE.get(v)
        if bb is None:
            bb = _BB_CACHE[v] = _bb_file(v)
        return bb
    except TypeError:  # 약한 참조가 안 되는 것
        return v.BoundingBox()


def _bb_file(v):
    """STEP 에서 읽은 입체는 정확한 외형 상자를 캐시 옆 .bb 에 적어 두고 다음에 열 때 읽는다
    (H410 65개 처음 열 때 상자 재기만 80초 → 0초. 곽두팔 2026-12-10)."""
    cfile = _STEP_SRC.get(v)
    if cfile:
        try:
            with open(cfile + ".bb", encoding="utf-8") as fp:
                c = [float(x) for x in fp.read().split()]
            from OCP.Bnd import Bnd_Box
            b = Bnd_Box(); b.Update(*c)
            from cadquery.occ_impl.geom import BoundBox
            return BoundBox(b)
        except Exception:
            pass
    bb = v.BoundingBox()
    if cfile:
        try:
            with open(cfile + ".bb", "w", encoding="utf-8") as fp:
                fp.write(" ".join(repr(float(x)) for x in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)))
        except Exception:
            pass
    return bb


def face_ref(solid, idx):
    faces = solid.val().Faces(); f = faces[idx]
    bb = _solid_bb(solid); c = f.Center()
    ref = {"type": f.geomType(), "c": [c.x, c.y, c.z], "rel": _bbox_rel(bb, c)}
    if f.geomType() == "PLANE":
        n = f.normalAt(c); ref["n"] = [n.x, n.y, n.z]
        same = [g for g in faces if g.geomType() == "PLANE" and g.normalAt(g.Center()).dot(n) > 0.9999]
        d = [g.Center().dot(n) for g in same]
        ref["ext"] = "max" if c.dot(n) >= max(d) - 1e-6 else ("min" if c.dot(n) <= min(d) + 1e-6 else "")
    return ref


_FACE_INFO = __import__("weakref").WeakKeyDictionary()


class _Faces:
    """한 입체의 면 목록 · 종류 · 가운데 · 법선 — 같은 입체면 한 번만 만든다(조립 구속이 같은 부품 면을 수백 번 찾음. 곽두팔 2026-12-10)."""
    __slots__ = ("faces", "types", "_c", "_n", "__weakref__")

    def __init__(self, v):
        self.faces = v.Faces(); self.types = [f.geomType() for f in self.faces]; self._c = {}; self._n = {}

    def center(self, i):
        c = self._c.get(i)
        if c is None:
            c = self._c[i] = self.faces[i].Center()
        return c

    def normal(self, i):
        n = self._n.get(i)
        if n is None:
            n = self._n[i] = self.faces[i].normalAt(self.center(i))
        return n


def _faces(solid):
    v = solid.val()
    try:
        fi = _FACE_INFO.get(v)
        if fi is None:
            fi = _FACE_INFO[v] = _Faces(v)
        return fi
    except TypeError:  # 약한 참조가 안 되는 것
        return _Faces(v)


def find_face(solid, ref):
    fi = _faces(solid); bb = _solid_bb(solid)
    t = ref.get("type", "PLANE")
    cand = [i for i, ty in enumerate(fi.types) if ty == t]
    if ref.get("n"):
        n = cq.Vector(*ref["n"])
        cand = [i for i in cand if fi.normal(i).dot(n) > 0.999]
        if cand and ref.get("ext") in ("max", "min"):
            # 맨 끝 면은 face_ref 와 같은 기준(0.9999)으로 — 빼기 구배로 1° 안쪽 기운 면이 끼면 엉뚱한 면이 맨 끝이 된다(김호철 2026-12-10)
            cand = [i for i in cand if fi.normal(i).dot(n) > 0.9999] or cand
            key = lambda i: fi.center(i).dot(n)
            cand = [max(cand, key=key) if ref["ext"] == "max" else min(cand, key=key)]
    if not cand:
        raise RuntimeError("고른 면을 찾지 못했습니다(앞 작업이 바뀌어 그 면이 없어짐)")
    rel = ref["rel"]
    return fi.faces[min(cand, key=lambda i: sum((a - b) ** 2 for a, b in zip(_bbox_rel(bb, fi.center(i)), rel)))]


def edge_ref(solid, idx):
    e = solid.val().Edges()[idx]; bb = _solid_bb(solid)
    m = e.positionAt(0.5); t = e.tangentAt(0.5)
    return {"type": e.geomType(), "m": [m.x, m.y, m.z], "rel": _bbox_rel(bb, m), "t": [t.x, t.y, t.z], "len": e.Length()}


def find_edges(solid, refs):
    edges = solid.val().Edges(); bb = _solid_bb(solid)
    out = []
    for ref in refs:
        cand = [e for e in edges if e.geomType() == ref["type"]] or edges
        t = cq.Vector(*ref["t"])

        def score(e):
            rel = _bbox_rel(bb, e.positionAt(0.5))
            d = sum((a - b) ** 2 for a, b in zip(rel, ref["rel"])) ** 0.5
            return d + 0.3 * (1 - abs(e.tangentAt(0.5).dot(t)))
        best = min(cand, key=score)
        if score(best) > 0.35:
            raise RuntimeError("고른 모서리를 찾지 못했습니다(앞 작업이 바뀌어 그 모서리가 없어짐)")
        if not any(best.isSame(o) for o in out):
            out.append(best)
    return out


# ───────── 평면(스케치 · 기준면) ─────────
BASE_PLANES = {"XY": ((0, 0, 0), (1, 0, 0), (0, 0, 1)), "XZ": ((0, 0, 0), (1, 0, 0), (0, -1, 0)),
               "YZ": ((0, 0, 0), (0, 1, 0), (1, 0, 0))}
PLANE_NAMES = {"XY": "XY 평면", "XZ": "XZ 평면(정면)", "YZ": "YZ 평면(옆면)"}


def _plane_from_face(face):
    c = face.Center(); n = face.normalAt(c)
    # 원점은 세계 원점을 그 면에 내린 점 — 앞 치수가 바뀌어도 스케치 좌표가 안 밀린다
    o = n * c.dot(n)
    xd = cq.Vector(1, 0, 0) if abs(n.x) < 0.9 else cq.Vector(0, 1, 0)
    xd = (xd - n * xd.dot(n)).normalized()
    return cq.Plane(o, xd, n)


def get_plane(ref, ctx, solid):
    """스케치 평면 참조 → cq.Plane. "XY"·"XZ"·"YZ" · 기준면 작업 id · {"face": 면 참조}."""
    if isinstance(ref, dict) and "face" in ref:
        if solid is None:
            raise RuntimeError("면 위 스케치인데 앞에 입체가 없습니다")
        return _plane_from_face(find_face(solid, ref["face"]))
    if ref in BASE_PLANES:
        o, x, n = BASE_PLANES[ref]
        return cq.Plane(cq.Vector(*o), cq.Vector(*x), cq.Vector(*n))
    if ref in ctx["planes"]:
        return ctx["planes"][ref]
    raise RuntimeError(f"평면을 찾지 못했습니다: {ref}")


def _datum(p, ctx, solid):
    if p.get("normal"):   # 틀을 그대로 준 기준면(역설계 단면 → 스케치): 원점 · x 방향 · 법선
        return cq.Plane(cq.Vector(*p["origin"]), cq.Vector(*p["xdir"]), cq.Vector(*p["normal"]))
    base = get_plane(p["base"], ctx, solid)
    pl = cq.Plane(base.origin + base.zDir * p["offset"], base.xDir, base.zDir)
    if p.get("angle"):
        pl = pl.rotated((p["angle"], 0, 0))  # 평면의 x 축을 돌림축으로 기울임
    return pl


# ───────── 스케치 → 윤곽(wire) ─────────
def _curves(sk, only=None):
    try:  # 주철민 스케치: 스플라인을 매끈한 곡선으로, only = 고른 선만(스윕 길 · 로프트 단면 고르기)
        return sk.curves(splines=True, only=only or None)
    except TypeError:
        return sk.curves()


def sketch_wires(sk, plane, only=None):
    """풀린 스케치를 평면 위 3D 선으로. 돌려주는 것: (닫힌 고리 목록, 열린 선 목록)."""
    W = lambda p: plane.toWorldCoords((p[0], p[1]))
    edges = []
    for c in _curves(sk, only):
        if c[0] == "spline":
            pts = [W(q) for q in c[1]]
            if len(pts) >= 2:
                edges.append(cq.Edge.makeSpline(pts, periodic=bool(c[2])))
            continue
        if c[0] == "line":
            if math.dist(c[1], c[2]) > 1e-7:
                edges.append(cq.Edge.makeLine(W(c[1]), W(c[2])))
        elif c[0] == "arc":
            edges.append(cq.Edge.makeThreePointArc(W(c[2]), W(arc_mid(c[1], c[2], c[3])), W(c[3])))
        else:
            edges.append(cq.Edge.makeCircle(c[2], W(c[1]), plane.zDir))
    if not edges:
        return [], []
    wires = cq.Wire.combine(edges, tol=1e-5)
    return [w for w in wires if w.IsClosed()], [w for w in wires if not w.IsClosed()]


def _inside(face, p):
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    return BRepClass_FaceClassifier(face.wrapped, gp_Pnt(p.x, p.y, p.z), 1e-6).State() == TopAbs_IN


def profile_groups(closed):
    """닫힌 고리들 → [(바깥, [안쪽 구멍들])]. 큰 고리 안에 든 작은 고리는 구멍이 된다."""
    faces = sorted(((cq.Face.makeFromWires(w), w) for w in closed), key=lambda fw: -fw[0].Area())
    groups = []
    for f, w in faces:
        p = w.startPoint()  # 고리 위의 한 점이 큰 고리 안에 있으면 구멍
        host = next((g for g in groups if _inside(g[2], p)), None)
        if host is not None:
            host[1].append(w)
        else:
            groups.append((w, [], f))
    return [(g[0], g[1]) for g in groups]


def _sketch_of(fid, ctx):
    if fid not in ctx["sketches"]:
        raise RuntimeError(f"스케치를 찾지 못했습니다: {fid or '(안 고름)'}")
    return ctx["sketches"][fid]


def _union_all(shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out.fuse(s)
    return out.clean()


PAD_PROFILES = ("rect", "circle", "poly")


def _profile(p):
    wp = cq.Workplane("XY").workplane(offset=p.get("z", 0.0)).center(p.get("x", 0.0), p.get("y", 0.0))
    kind = p.get("profile") or "rect"
    if kind == "circle":
        return wp.circle(p["d"] / 2)
    if kind == "poly":
        if len(p.get("pts") or []) < 3:
            raise ValueError(f"돌출 단면 「poly」 에는 점이 3개 이상 필요합니다(지금 {len(p.get('pts') or [])}개)")
        return wp.polyline([tuple(q) for q in p["pts"]]).close()
    if kind == "rect":
        return wp.rect(p["w"], p["h"])
    raise ValueError(f"돌출 단면 이름 「{kind}」 을 모릅니다 — {', '.join(PAD_PROFILES)} 중 하나를 쓰세요(스케치는 sketch 칸에)")


def _closed_of(fid, ctx, what="스케치", only=None):
    sk, plane = _sketch_of(fid, ctx)
    closed, _ = sketch_wires(sk, plane, only)
    if not closed:
        raise RuntimeError(f"{what}에 닫힌 모양이 없습니다")
    return profile_groups(closed), plane


def _tool(f, p, ctx, solid):
    """새 입체를 만드는 작업이면 그 도구 입체(cq.Workplane)를 돌려준다."""
    t = f["type"]
    if t == "pad":
        if p.get("sketch"):
            groups, plane = _closed_of(p["sketch"], ctx)
            n = plane.zDir * (-1 if p.get("reverse") else 1)
            solids = []
            for outer, inner in groups:
                s = cq.Solid.extrudeLinear(outer, inner, n * p["depth"], taper=p.get("draft") or 0)
                if p.get("mid"):
                    s = s.translate(n * (-p["depth"] / 2))
                solids.append(s)
            return cq.Workplane(obj=_union_all(solids))
        return _profile(p).extrude(p["depth"], taper=p["draft"]) if p["draft"] else _profile(p).extrude(p["depth"])
    if t == "revolve":
        if p.get("sketch"):
            groups, plane = _closed_of(p["sketch"], ctx)
            ax = plane.yDir if p.get("axis", "V") == "V" else plane.xDir
            o = plane.origin
            return cq.Workplane(obj=_union_all([cq.Solid.revolve(a, b, p["angle"], o, o + ax) for a, b in groups]))
        wp = cq.Workplane("XZ").polyline([tuple(q) for q in p["pts"]]).close()  # (반지름, 높이) — cx · cy 로 축을 옮김
        return wp.revolve(p["angle"], (0, 0, 0), (0, 1, 0)).translate((p.get("cx", 0.0), p.get("cy", 0.0), p.get("z", 0.0)))
    if t == "screw":
        return E.screw(p["outer_r"], p["core_r"], p["pitch"], p["height"]).translate((0, 0, p.get("z", 0.0)))
    if t == "sweep":
        groups, plane = _closed_of(p["profile"], ctx, "단면 스케치", p.get("profile_edges"))
        if p.get("helix"):
            path = cq.Wire.makeHelix(p["pitch"], p["height"], p["radius"]).translate(cq.Vector(0, 0, p.get("z", 0.0)))
        else:
            psk, pplane = _sketch_of(p["path"], ctx)
            c2, o2 = sketch_wires(psk, pplane, p.get("path_edges"))
            if not (o2 or c2):
                raise RuntimeError("길 스케치가 비었습니다")
            path = (o2 or c2)[0]
        outer, inner = groups[0]
        return cq.Workplane(obj=cq.Solid.sweep(outer, inner, path, True, bool(p.get("frenet", 1))))
    if t == "loft":
        secs = p.get("sections") or []
        if len(secs) < 2:
            raise RuntimeError("로프트는 단면 스케치가 2개 이상 있어야 합니다")
        se = p.get("section_edges") or []
        wires = [_closed_of(fid, ctx, f"{fid} 스케치", se[i] if i < len(se) else None)[0][0][0] for i, fid in enumerate(secs)]
        return cq.Workplane(obj=cq.Solid.makeLoft(wires, bool(p.get("ruled"))))
    if t == "step":
        return cq.Workplane(obj=read_step(safe_path(p["path"], ctx.get("base_dir"))))
    return None


_STEP_MEM = {}  # (경로, 크기, 고친 때) → 입체 — 한 번 연 STEP 은 이 실행 안에서 다시 읽지 않는다


_STEP_SRC = __import__("weakref").WeakKeyDictionary()  # STEP 에서 읽은 입체 → 캐시 파일(.bbrep) 자리
_VOL_MEM = __import__("weakref").WeakKeyDictionary()


def volume_of(shape):
    """입체 부피(mm³). 같은 입체는 한 번만 잰다. STEP 에서 읽은 입체는 캐시 옆 .vol 에 적어 두어
    다음에 열 때도 다시 재지 않는다(H410 65개 열 때마다 30초 → 0초. 곽두팔 2026-12-10)."""
    try:
        v = _VOL_MEM.get(shape)
    except TypeError:
        return float(shape.Volume())
    if v is not None:
        return v
    cfile = _STEP_SRC.get(shape)
    if cfile:
        try:
            with open(cfile + ".vol", encoding="utf-8") as fp:
                v = float(fp.read().strip())
        except Exception:
            v = None
    if v is None:
        v = float(shape.Volume())
        if cfile:
            try:
                with open(cfile + ".vol", "w", encoding="utf-8") as fp:
                    fp.write(repr(v))
            except Exception:
                pass
    _VOL_MEM[shape] = v
    return v


def read_step(path):
    """STEP 읽기(빠르게). 처음 한 번은 STEP 을 읽어 옆 .hutia_cache/ 에 바이너리 BRep 으로 두고,
    다음부터는 그것을 읽는다(STEP 번역을 건너뜀 — H410 65개 기준 몇 배 빠름). STEP 이 바뀌면(크기 · 고친 때) 새로 만든다.
    캐시를 못 쓰면(읽기 전용 폴더 등) 그냥 STEP 을 읽는다. (김호철 2026-12-10)"""
    import os, hashlib
    st = os.stat(path)
    key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    if key in _STEP_MEM:
        return _STEP_MEM[key]
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    h = hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:16]
    cdir = os.path.join(os.path.dirname(path), ".hutia_cache")
    cfile = os.path.join(cdir, f"{os.path.splitext(os.path.basename(path))[0]}.{h}.bbrep")
    shape = None
    if os.path.exists(cfile):
        try:
            sh = TopoDS_Shape()
            BinTools.Read_s(sh, cfile)
            if not sh.IsNull():
                shape = cq.Shape.cast(sh)
        except Exception:
            shape = None
    if shape is None:
        shape = cq.importers.importStep(path).val()
        try:
            os.makedirs(cdir, exist_ok=True)
            BinTools.Write_s(shape.wrapped, cfile)
        except Exception:
            pass
    _STEP_MEM[key] = shape
    try:
        if os.path.exists(cfile):
            _STEP_SRC[shape] = cfile
    except TypeError:
        pass
    return shape


def safe_path(path, base_dir=None):
    """남이 보낸 .hutia 를 여는 순간 네트워크로 접속(로그인 정보 유출)하지 않게: UNC · URL · 네트워크 드라이브는 막고,
    상대 경로는 .hutia 파일 옆에서 찾는다."""
    import os, re
    p = str(path).strip()
    bs = chr(92)
    if p.startswith((bs + bs, "//")) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:[/" + "\\" + bs + r"]{2}", p) or re.match(r"^[a-zA-Z]{2,}:", p):
        raise RuntimeError("네트워크 경로 · 주소는 열지 않습니다(파일 옆에 STEP 을 두세요)")
    if not os.path.isabs(p):
        p = os.path.join(base_dir or os.getcwd(), p)
    p = os.path.abspath(p)
    if os.name == "nt":
        import ctypes
        drive = os.path.splitdrive(p)[0]
        if not drive or ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4:  # 4 = 네트워크 드라이브
            raise RuntimeError("네트워크 드라이브의 파일은 열지 않습니다(이 PC 에 복사해 두세요)")
    return p


MAX_COUNT = 1000  # 패턴 개수 상한 — 「n: 1억」 같은 파일로 멈추지 않게


def _count(n):
    n = int(round(float(n)))
    if not 1 <= n <= MAX_COUNT:
        raise RuntimeError(f"개수는 1~{MAX_COUNT} 사이여야 합니다(지금 {n})")
    return n


def _hole_tool(solid, d, pts):
    bb = solid.val().BoundingBox()
    h = (bb.zmax - bb.zmin) + 20
    return cq.Workplane("XY").workplane(offset=bb.zmax + 10).pushPoints(pts).circle(d / 2).extrude(-h)


def _mirror_shape(shape, plane_ref, ctx):
    if plane_ref in ("XY", "XZ", "YZ"):
        return shape.mirror(plane_ref)
    pl = get_plane(plane_ref, ctx, None)
    return shape.mirror(pl.zDir, pl.origin)


def _apply(solid, f, ctx):
    """작업 하나를 적용. 돌려주는 것: (새 입체, 도구 입체 또는 None)."""
    t = f["type"]
    if t == "sketch":  # 말 명령으로 고친 이름 치수(params "dim:이름")를 스케치 구속에 맞춘다(주철민 hutia_sketch.sync_named)
        import hutia_sketch as SK
        SK.sync_named(f)
    p = resolved_params(f, ctx["env"])
    if t == "sketch":
        plane = get_plane(p["plane"], ctx, solid)
        sk = Sketch.from_dict(p["sk"], env=lambda e: safe_eval(e, ctx["env"]))
        good, err = sk.solve()
        if not good:
            raise RuntimeError(f"스케치 구속이 서로 맞지 않습니다(오차 {err:.3g})")
        ctx["sketches"][f["id"]] = (sk, plane)
        return solid, None
    if t == "datum":
        ctx["planes"][f["id"]] = _datum(p, ctx, solid)
        return solid, None
    if t == "skin":
        import hutia_surface as SF
        secs = []
        for sc in p["sections"]:
            if isinstance(sc, str):  # 스케치 id — 그 스케치의 닫힌 선(스플라인 포함)
                if sc not in ctx["sketches"]:
                    raise RuntimeError(f"단면 스케치를 찾지 못했습니다: {sc}")
                secs.append(ctx["sketches"][sc][0].val() if hasattr(ctx["sketches"][sc][0], "val") else ctx["sketches"][sc][0])
            elif isinstance(sc, dict) and sc.get("pts"):  # 잰 점 목록 단면 [[x, y], ...] + z (원본 단면을 그대로 잇기, 단면마다 점 수 같게)
                zz = safe_eval(sc["z"], ctx["env"]) if isinstance(sc.get("z"), str) else float(sc.get("z", 0.0))
                secs.append([(float(q[0]), float(q[1]), zz) for q in sc["pts"]])
            else:
                q = {k: safe_eval(v, ctx["env"]) if isinstance(v, str) else v for k, v in sc.items()}
                secs.append(SF.superellipse(q["a"], q["b"], q.get("n", 2.0), q.get("z", 0.0), q.get("rot", 0.0), m=int(p.get("m", 32))))
        if len(secs) < 2:
            raise RuntimeError("단면이 둘 이상 있어야 합니다")
        apex = p.get("apex") or None
        if isinstance(apex, str):
            apex = None
        tool = cq.Workplane(obj=SF.skin_solid(secs, apex=apex, m=int(p.get("m", 32))))
        if solid is None:
            return tool, tool
        return getattr(solid, f.get("op", "union"))(tool), tool
    if FEATURES[t][2]:
        tool = _tool(f, p, ctx, solid)
        if solid is None:
            return tool, tool
        return getattr(solid, f.get("op", "union"))(tool), tool
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출·회전을 먼저)")
    if t == "hole":
        tool = _hole_tool(solid, p["d"], [(p["x"], p["y"])])
        ctx["ops"][f["id"]] = "cut"
        return solid.cut(tool), tool
    if t == "pattern":
        tool = _hole_tool(solid, p["d"], E.circular_points(p["cx"], p["cy"], p["r"], _count(p["n"]), p["start"]))
        ctx["ops"][f["id"]] = "cut"
        return solid.cut(tool), tool
    if t in ("lpattern", "cpattern", "mirror"):
        src = p.get("feature") or ""
        if t == "mirror" and not src:  # 몸 전체 대칭
            m = cq.Workplane(obj=_mirror_shape(solid.val(), p["plane"], ctx))
            if p.get("keep") is False:   # 원본은 남기지 않고 뒤집은 모양만(조립 [대칭] 의 왼쪽 · 오른쪽 새 부품)
                return m, m
            return solid.union(m), m
        if src not in ctx["tools"]:
            raise RuntimeError("반복할 작업을 고르세요(돌출 · 포켓 · 구멍처럼 모양을 만드는 작업, 이 작업보다 앞에 있어야 함)")
        base = ctx["tools"][src].val(); op = ctx["ops"].get(src, "union")
        copies = []
        if t == "lpattern":
            for i in range(1, _count(p["n"])):
                copies.append(base.translate(cq.Vector(p["dx"], p["dy"], p["dz"]) * i))
        elif t == "cpattern":
            axis = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[p.get("axis", "Z")]
            n = _count(p["n"]); full = abs(abs(p["angle"]) - 360) < 1e-6
            step = p["angle"] / (n if full else max(n - 1, 1))
            c = cq.Vector(p.get("cx", 0), p.get("cy", 0), 0)
            for i in range(1, n):
                copies.append(base.rotate(c, c + cq.Vector(*axis), step * i))
        else:
            copies.append(_mirror_shape(base, p["plane"], ctx))
        if not copies:
            return solid, None
        tool = cq.Workplane(obj=_union_all(copies))
        ctx["ops"][f["id"]] = op
        # 반복한 것을 또 반복할 수 있게 원본 + 사본을 도구로 남긴다(예: 원형 패턴 구멍을 높이로 직선 패턴)
        return getattr(solid, op)(tool), cq.Workplane(obj=base.fuse(tool.val()))
    if t == "fillet":
        es = find_edges(solid, p["edges"]) if p.get("edges") else (solid.edges() if p.get("sel", "all") in ("all", "") else solid.edges(p["sel"])).vals()
        try:
            return solid.newObject(es).fillet(p["r"]), None
        except Exception:  # 복잡한 곡면: 묶음 → 하나씩 → 반지름 줄이기, 안 되는 모서리만 건너뜀(hutia_molding.safe_fillet)
            import hutia_molding as MO
            rep = []; det = []
            out = MO.safe_fillet(solid, es, p["r"], rep, detail=det)
            if det and all(d["status"] == "건너뜀" for d in det):  # 한 모서리도 못 걸면 조용히 넘기지 않고 이 작업만 오류(빨강)
                raise RuntimeError(f"필렛 R{p['r']} 을 고른 모서리 {len(det)}개 어디에도 걸 수 없어요 — 반지름을 줄이세요")
            if rep:
                ctx.setdefault("warn", {})[f["id"]] = " · ".join(rep)
            bad = [d for d in det if d["status"] != "그대로"]
            if bad:  # 화면 · AI 가 어느 모서리 때문인지 짚도록(줄인 것 · 건너뛴 것)
                ctx.setdefault("fillet", {})[f["id"]] = bad
            return out, None
    if t == "g2fillet":
        import hutia_surface as SF
        es = find_edges(solid, p["edges"]) if p.get("edges") else (solid.edges(p["sel"]).vals() if p.get("sel") else [])
        if not es:
            raise RuntimeError("곡률 연속 필렛을 걸 모서리를 고르세요")
        return SF.g2_blend(solid, es, p["d"]), None
    if t == "chamfer":
        if p.get("edges"):
            return solid.newObject(find_edges(solid, p["edges"])).chamfer(p["d"]), None
        sel = solid.edges() if p.get("sel", "") in ("all", "") else solid.edges(p["sel"])
        return sel.chamfer(p["d"]), None
    if t == "shell":
        out = E.shell_out(solid, p["t"], p.get("open", ">Z"))
        import hutia_molding as MO
        MO.remember_hollow(ctx, solid, out, p.get("open", ">Z"), p["t"], f.get("name") or FEATURES["shell"][0])
        return out, None
    if t == "boss":
        return E.add_boss(solid, p["x"], p["y"], p["dia"], p["h"], p["hole"]), None
    if t == "rib":
        z0 = p.get("z0", "")
        return E.add_rib(solid, p["x0"], p["y0"], p["x1"], p["y1"], p["t"], p["h"], None if z0 in ("", None) else float(z0)), None
    if t in ("draft", "vshell", "mrib", "mboss", "snap"):
        import hutia_molding as MO
        rep = []
        z0 = p.get("z0", "")
        z0 = None if z0 in ("", None) else float(z0)
        if t == "draft":
            nz = p.get("neutral", "")
            out = MO.draft(solid, p["angle"], p.get("sel") or "auto", neutral=None if nz in ("", None) else float(nz), report=rep)
        elif t == "vshell":
            out = MO.vshell(solid, p["t"], p.get("open", ">Z"), [(a, float(b)) for a, b in (p.get("thick") or [])], rep,
                            prior=ctx.get("hollow"))
            MO.remember_hollow(ctx, solid, out, p.get("open", ">Z"), p["t"], f.get("name") or FEATURES["vshell"][0])
        elif t == "mrib":
            h1 = p.get("h1", "")
            out = MO.rib(solid, p["x0"], p["y0"], p["x1"], p["y1"], p["t"], p["h"], z0, p["draft"], p["root_r"], report=rep,
                         h1=None if h1 in ("", None) else float(h1), strict=bool(p.get("strict")))
        elif t == "mboss":
            hd = p.get("hole_depth", "")
            out = MO.boss(solid, p["x"], p["y"], p["od"], p["hole"], p["h"], z0, p["draft"], hole_depth=None if hd in ("", None) else float(hd),
                          gussets=int(p.get("gussets") or 0),
                          root_r=p["root_r"], report=rep, strict=bool(p.get("strict")))
        else:
            out = MO.snap_hook(solid, p["x"], p["y"], p["z0"], p["L"], p["t"], p["w"], p["overhang"], p["angle"], p["lead"],
                               material=p.get("material", "ABS"), report=rep, strict=bool(p.get("strict")))
        if rep:  # 필렛을 줄이거나 건너뛴 것은 「⛔」로 시작 — 화면이 빨갛게(모양이 말한 값과 다름)
            ctx.setdefault("warn", {})[f["id"]] = ("⛔ " if MO.severe(rep) else "") + " · ".join(rep)
        return out, None
    raise RuntimeError(f"모르는 작업: {t}")


class _Ctx(dict):
    """다시 만들기 중간 결과(입체 · 스케치). 문서 사본(되돌리기 · 미리 보기)에 무거운 입체가 복사되지 않게 한다."""
    def __deepcopy__(self, memo):
        return None


def _empty(new, ftype):
    """빈 결과인가. 가져온 STEP 은 솔리드가 있는지만 본다(곡면 많은 부품은 부피 적분이 몇 초씩 걸려서 — 김호철 2026-12-10)."""
    if ftype == "step":
        return not new.val().Solids()
    return new.val().Volume() < 1e-9


def rebuild(part, upto=None, env=None, before=False, base_dir=None):
    """처음부터 순서대로 다시 만든다. 돌려주는 것: (입체, {작업 id: 오류 글}, {작업 id: 도구 입체}).
    before=True 면 upto 작업 바로 앞까지만 만든다(그 작업이 받는 입체 — 면 · 모서리 고르기용)."""
    solid, errors = None, {}
    ctx = {"env": env or {}, "tools": {}, "ops": {}, "sketches": {}, "planes": {}, "base_dir": base_dir}
    if part.get("sheet"):  # 판금 부품(김호철 hutia_sheetmetal): 접은 모양 위에 작업을 이어 간다
        try:
            import hutia_sheetmetal as S
            sm = resolve_sheet(part["sheet"], ctx["env"])
            solid = S.folded(sm)
        except Exception as e:
            errors["sheet"] = f"판금: {e}"
    for f in part["features"]:
        if before and upto and f["id"] == upto:
            break
        if not f.get("suppressed"):
            try:
                new, tool = _apply(solid, f, ctx)
                if FEATURES[f["type"]][2] is not None and (new is None or not new.vals() or _empty(new, f["type"])):
                    raise RuntimeError("결과 입체가 비었습니다")
                solid = new
                if tool is not None:
                    ctx["tools"][f["id"]] = tool
                    ctx["ops"].setdefault(f["id"], f.get("op", "union"))
            except Exception as e:  # 카티아처럼 그 작업만 빨갛게 표시하고 나머지는 이어 간다
                errors[f["id"]] = str(e) or type(e).__name__
        if upto and f["id"] == upto:
            break
    part["_warn"] = ctx.get("warn", {})  # 멈추지 않은 경고(필렛 반지름 줄임 · 구배 건너뛴 면 · 스냅핏 변형률) — 저장 안 됨
    part["_ctx"] = _Ctx(ctx)  # 화면이 스케치 · 기준면을 그릴 때 씀(저장 안 됨, 되돌리기 사본에도 안 들어감)
    return solid, errors, ctx["tools"]


def hole_overcuts(part, solid, tools, tol=0.5):
    """구멍 뚫림 점검: 같은 구멍 작업(구멍 · 그 원형/직선 패턴 · 대칭)에서 다른 구멍보다 깊게 뚫린 구멍을 찾는다.
    구멍 컷은 위에서 아래로 전부 뚫으므로, 리브 · 보스 같은 다른 피처 밑에 놓인 구멍은 그 피처까지 뚫어 버린다(예제 드럼 리브 75mm).
    돌려줌: [{"feature": 구멍 작업 id, "name": 이름, "n": 뚫린 구멍 수, "of": 그 작업 구멍 수, "depth": 보통 깊이, "max": 가장 깊은 것, "pts": [(x, y, 깊이)]}]"""
    if solid is None or not tools:
        return []
    group, names = {}, {}
    for f in part["features"]:
        if f.get("suppressed"):
            continue
        if f["type"] in ("hole", "pattern"):
            group[f["id"]] = f["id"]; names[f["id"]] = f.get("name", f["id"])
        elif f["type"] in ("cpattern", "lpattern", "mirror") and (f["params"].get("feature") or "") in group:
            group[f["id"]] = group[f["params"]["feature"]]
    if not group:
        return []
    cyl = []  # 입체의 Z 축 원통면: (x, y, r, z0, z1)
    for fc in solid.val().Faces():
        if fc.geomType() != "CYLINDER":
            continue
        c = fc._geomAdaptor().Cylinder(); ax = c.Axis()
        if abs(abs(ax.Direction().Z()) - 1) > 1e-6:
            continue
        bb = fc.BoundingBox(); loc = ax.Location()
        cyl.append((loc.X(), loc.Y(), c.Radius(), bb.zmin, bb.zmax))
    per, seen = {}, set()
    for fid, gid in group.items():
        t = tools.get(fid)
        if t is None:
            continue
        for so in t.val().Solids():
            bb = so.BoundingBox(); x, y, r = bb.center.x, bb.center.y, bb.xlen / 2
            key = (gid, round(x, 3), round(y, 3))
            if key in seen:  # 패턴 도구에 원본이 같이 들어 있기도 하다
                continue
            seen.add(key)
            zs = [(z0, z1) for cx, cy, cr, z0, z1 in cyl if abs(cx - x) < 1e-3 and abs(cy - y) < 1e-3 and abs(cr - r) < 1e-3]
            if zs:
                per.setdefault(gid, []).append((x, y, max(z[1] for z in zs) - min(z[0] for z in zs)))
    out = []
    for gid, hs in per.items():
        base = min(h[2] for h in hs)
        bad = [h for h in hs if h[2] > base + max(tol, 0.5 * base)]
        if bad:
            out.append({"feature": gid, "name": names[gid], "n": len(bad), "of": len(hs), "depth": round(base, 3),
                        "max": round(max(h[2] for h in bad), 3), "pts": [(round(x, 3), round(y, 3), round(d, 3)) for x, y, d in bad]})
    return out


def placed(part, solid):
    """놓인 자리: 자기 좌표 → X 둘레 rx → Y 둘레 ry → Z 둘레 rz(모두 원점 둘레, 도) → 옮김 x · y · z.
    rx · ry 가 없으면(옛 문서) Z 둘레만 — 전과 같다."""
    pl = part["placement"]
    if solid is None:
        return None
    s = solid
    if pl.get("rx"):
        s = s.rotate((0, 0, 0), (1, 0, 0), pl["rx"])
    if pl.get("ry"):
        s = s.rotate((0, 0, 0), (0, 1, 0), pl["ry"])
    if pl.get("rz"):
        s = s.rotate((0, 0, 0), (0, 0, 1), pl["rz"])
    return s.translate((pl["x"], pl["y"], pl["z"]))


# ───────── 자리 돌림(세 축) — 김호철 2026-12-10. 행렬 R = Rz(rz) · Ry(ry) · Rx(rx) ─────────
def rot_matrix(pl):
    """자리의 돌림 행렬(3×3 리스트). rx · ry 가 없으면 Z 둘레만."""
    def rx(a):
        c, s = math.cos(a), math.sin(a); return [[1, 0, 0], [0, c, -s], [0, s, c]]
    def ry(a):
        c, s = math.cos(a), math.sin(a); return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
    def rz(a):
        c, s = math.cos(a), math.sin(a); return [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    R = rz(math.radians(float(pl.get("rz", 0.0) or 0.0)))
    for a, f in ((pl.get("ry"), ry), (pl.get("rx"), rx)):
        if a:
            R = mat_mul(R, f(math.radians(float(a))))
    return R


def mat_mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_vec(R, v):
    return (R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2], R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2],
            R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2])


def axis_matrix(d, deg):
    """단위 방향 d 둘레 deg 도 돌림 행렬(로드리게스)."""
    L = math.sqrt(sum(x * x for x in d)) or 1.0; x, y, z = (c / L for c in d)
    a = math.radians(deg); c, s = math.cos(a), math.sin(a); t = 1 - c
    return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y], [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]


def set_rot(pl, R):
    """행렬 R 을 자리 rx · ry · rz 로(Z-Y-X 순). 기울지 않았으면(rx = ry = 0) rx · ry 칸은 지워 옛 형식 그대로 둔다."""
    sy = -R[2][0]
    sy = max(-1.0, min(1.0, sy))
    ry = math.asin(sy)
    if abs(math.cos(ry)) > 1e-9:
        rx = math.atan2(R[2][1], R[2][2]); rz = math.atan2(R[1][0], R[0][0])
    else:  # 짐벌 잠김(ry = ±90°): rx 를 0 으로
        rx = 0.0; rz = math.atan2(-R[0][1], R[1][1])
    rx, ry, rz = (round(math.degrees(v), 9) for v in (rx, ry, rz))
    pl["rz"] = rz % 360.0 if abs(rz % 360.0 - 360.0) > 1e-9 else 0.0
    for k, v in (("rx", rx), ("ry", ry)):
        if abs(v) > 1e-9:
            pl[k] = v
        else:
            pl.pop(k, None)
    return pl


def to_world(pl, p):
    """부품 자기 좌표 점 → 조립 좌표(R · p + 옮김)."""
    q = mat_vec(rot_matrix(pl), p)
    return (q[0] + pl.get("x", 0.0), q[1] + pl.get("y", 0.0), q[2] + pl.get("z", 0.0))


def to_local(pl, p):
    """조립 좌표 점 → 부품 자기 좌표(Rᵀ · (p − 옮김))."""
    R = rot_matrix(pl); d = (p[0] - pl.get("x", 0.0), p[1] - pl.get("y", 0.0), p[2] - pl.get("z", 0.0))
    return tuple(R[0][i] * d[0] + R[1][i] * d[1] + R[2][i] * d[2] for i in range(3))


def rot_np(pl):
    """numpy 3×3 돌림 행렬(여러 점을 한꺼번에: 점 N×3 @ R.T)."""
    import numpy as np
    return np.array(rot_matrix(pl), float)


def vtk_matrix(pl):
    """자리 → vtkTransform 에 넣을 4×4 값 16개(행 순)."""
    R = rot_matrix(pl); t = (pl.get("x", 0.0), pl.get("y", 0.0), pl.get("z", 0.0))
    return [R[0][0], R[0][1], R[0][2], t[0], R[1][0], R[1][1], R[1][2], t[1], R[2][0], R[2][1], R[2][2], t[2], 0, 0, 0, 1]


def tilted(pl):
    """Z 둘레 말고도 돌았는지(rx · ry)."""
    return bool(pl.get("rx") or pl.get("ry"))


def turned(pl):
    return bool(pl.get("rz") or pl.get("rx") or pl.get("ry"))


def rigid(pl, R, about=(0.0, 0.0, 0.0), shift=(0.0, 0.0, 0.0)):
    """자리에 통째 움직임을 더한다: 점 about 을 지나는 돌림 R 다음 옮김 shift(조립 좌표). 새 자리(사본)를 돌려준다."""
    out = dict(pl)
    p = (pl["x"] - about[0], pl["y"] - about[1], pl["z"] - about[2]); q = mat_vec(R, p)
    out["x"], out["y"], out["z"] = (q[k] + about[k] + shift[k] for k in range(3))
    return set_rot(out, mat_mul(R, rot_matrix(pl)))


# ───────── 조립 구속(기록으로 남고, 다시 만들 때마다 다시 맞춘다) ─────────
MATE_NAMES = {"coaxial": "같은 축", "stack": "맞붙이기", "offset": "거리"}


def _part_index(doc, name):
    for i, p in enumerate(doc["parts"]):
        if p["name"] == name:
            return i
    raise RuntimeError(f"부품을 찾지 못했습니다: {name}")


def constrain_coaxial(doc, base_i, move_i, solids):
    a, b = solids[base_i].val().BoundingBox(), solids[move_i].val().BoundingBox()
    pl = doc["parts"][move_i]["placement"]
    pl["x"] += a.center.x - b.center.x
    pl["y"] += a.center.y - b.center.y


def constrain_stack(doc, base_i, move_i, solids, gap=0.0):
    """맞붙이기: 움직일 부품의 바닥을 기준 부품 윗면(+거리)에 붙인다."""
    a, b = solids[base_i].val().BoundingBox(), solids[move_i].val().BoundingBox()
    doc["parts"][move_i]["placement"]["z"] += (a.zmax + gap) - b.zmin


def add_mate(doc, kind, base_i, move_i, gap=0.0):
    m = {"type": kind, "base": doc["parts"][base_i]["name"], "move": doc["parts"][move_i]["name"], "gap": gap}
    doc.setdefault("mates", []).append(m)
    return m


def solve_mates(doc, built, env):
    """기록된 조립 구속을 순서대로 다시 적용(부품 모양이 바뀌어도 다시 맞춰짐). 돌려주는 것: {구속 번호: 오류}."""
    errs = {}
    for k, m in enumerate(doc.get("mates", [])):
        try:
            a, b = _part_index(doc, m["base"]), _part_index(doc, m["move"])
            solids = [placed(p, bl[0]) for p, bl in zip(doc["parts"], built)]
            if solids[a] is None or solids[b] is None:
                raise RuntimeError("부품 모양이 없습니다")
            if m["type"] == "coaxial":
                constrain_coaxial(doc, a, b, solids)
            else:
                gap = float(resolve(m.get("gap", 0.0), env)) if m["type"] == "offset" else 0.0
                constrain_stack(doc, a, b, solids, gap)
        except Exception as e:
            errs[k] = str(e)
    return errs


def rebuild_doc(doc):
    """문서 전체: 파라미터 계산 → 부품마다 다시 만들기 → 조립 구속 다시 맞추기."""
    env, perrs = eval_params(doc)
    import os
    base = os.path.dirname(doc["_path"]) if doc.get("_path") else None
    built = []
    for p in doc["parts"]:
        if p.get("external"):  # 큰 조립: 바깥 부품은 불러온 것만 모양이 있다(hutia_bigasm)
            import hutia_bigasm as B
            built.append(B.built_for(p))
        else:
            built.append(rebuild(p, env=env, base_dir=base))
    try:  # 조립 구속은 김호철 모듈(hutia_assembly)이 있으면 그쪽(면 맞춤 · 각도 등 더 많음)
        import hutia_assembly as A
        merrs = A.solve(doc, built, env)
    except ImportError:
        merrs = solve_mates(doc, built, env)
    try:  # PLM(김호철 hutia_plm): 품번 채우기 · 무게(실제 부피 × 밀도) · 치수 변경 기록. 실패해도 만들기는 그대로
        import hutia_plm as P
        P.after_rebuild(doc, built, env)
    except ImportError:
        pass
    except Exception as e:
        doc["_plm_error"] = str(e)
    return built, env, perrs, merrs


def interference_report(solids):
    out = []
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            if solids[i] is not None and solids[j] is not None:
                out.append((i, j, E.interference(solids[i], solids[j])))
    return out


# ───────── 저장 · 내보내기 ─────────
def save(doc, path):
    clean = {k: v for k, v in doc.items() if not k.startswith("_")}
    clean["parts"] = [{k: v for k, v in p.items() if not k.startswith("_")} for p in doc["parts"]]
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(clean, fp, ensure_ascii=False, indent=1)


def load(path):
    with open(path, encoding="utf-8") as fp:
        doc = json.load(fp)
    if doc.get("format") not in (FORMAT,) + OLD_FORMATS:
        raise RuntimeError("휴티아 파일(.hutia)이 아닙니다")
    doc["format"] = FORMAT
    doc.setdefault("params", []); doc.setdefault("mates", [])
    doc["_path"] = path  # STEP 상대 경로 기준(저장 안 됨)
    for p in doc.get("parts", []):  # 큰 조립: 열 때는 바깥 부품을 불러오지 않는다(상자만) — 부분 불러오기
        if isinstance(p.get("external"), dict):
            p["external"]["loaded"] = False
    return doc


def export(solid, path):
    low = path.lower()
    if low.endswith((".igs", ".iges")):
        from OCP.IGESControl import IGESControl_Writer
        w = IGESControl_Writer("MM", 1); w.AddShape(solid.val().wrapped); w.ComputeModel(); w.Write(path)
    else:
        cq.exporters.export(solid, path)  # .step/.stp/.stl


# ───────── 도면(3면도 + 치수) → PDF · DXF ─────────
def _project(shape, direction, xdir):
    """숨은선 제거 투영(HLR). 보이는 모서리를 2D 선 목록으로 돌려준다."""
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    algo = HLRBRep_Algo(); algo.Add(shape)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*direction), gp_Dir(*xdir))))
    algo.Update(); algo.Hide()
    h = HLRBRep_HLRToShape(algo)
    lines = []
    for comp in (h.VCompound(), h.OutLineVCompound(), h.Rg1LineVCompound()):
        if comp is None or comp.IsNull():
            continue
        for e in cq.Shape.cast(comp).Edges():
            n = 2 if e.geomType() == "LINE" else 24
            pts = [e.positionAt(i / n) for i in range(n + 1)]
            lines.append([(p.x, p.y) for p in pts])
    return lines


def drawing_views(solid):
    s = solid.val().wrapped
    views = {
        "정면도": _project(s, (0, -1, 0), (1, 0, 0)),
        "평면도": _project(s, (0, 0, 1), (1, 0, 0)),
        "우측면도": _project(s, (1, 0, 0), (0, 1, 0)),
    }
    return views


def _bounds(lines):
    xs = [x for l in lines for x, _ in l]; ys = [y for l in lines for _, y in l]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 1, 1)


def _layout(views):
    """3각법(KS) 배치: 정면도 왼쪽 아래, 평면도 위, 우측면도 오른쪽."""
    b = {k: _bounds(v) for k, v in views.items()}
    fw = b["정면도"][2] - b["정면도"][0]; fh = b["정면도"][3] - b["정면도"][1]
    gap = max(fw, fh) * 0.35 + 10
    off = {"정면도": (-b["정면도"][0], -b["정면도"][1]),
           "평면도": (-b["평면도"][0], fh + gap - b["평면도"][1]),
           "우측면도": (fw + gap - b["우측면도"][0], -b["우측면도"][1])}
    return b, off


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def export_drawing(solid, path, title="휴티아 도면", part_name="부품"):
    views = drawing_views(solid)
    b, off = _layout(views)
    bb = solid.val().BoundingBox()
    dims = {"정면도": (bb.xlen, bb.zlen), "평면도": (bb.xlen, bb.ylen), "우측면도": (bb.ylen, bb.zlen)}
    if path.lower().endswith(".dxf"):
        import ezdxf
        doc = ezdxf.new("R2010", setup=True); msp = doc.modelspace()
        doc.layers.add("OUTLINE", color=7); doc.layers.add("DIM", color=3)
        for k, lines in views.items():
            ox, oy = off[k]
            for l in lines:
                msp.add_lwpolyline([(x + ox, y + oy) for x, y in l], dxfattribs={"layer": "OUTLINE"})
            x0, y0, x1, y1 = b[k]
            dw = msp.add_linear_dim(base=(x0 + ox, y0 + oy - 8), p1=(x0 + ox, y0 + oy), p2=(x1 + ox, y0 + oy),
                                    dxfattribs={"layer": "DIM"}); dw.render()
            dh = msp.add_linear_dim(base=(x1 + ox + 8, y0 + oy), p1=(x1 + ox, y0 + oy), p2=(x1 + ox, y1 + oy), angle=90,
                                    dxfattribs={"layer": "DIM"}); dh.render()
            msp.add_text(k, height=3, dxfattribs={"layer": "DIM"}).set_placement((x0 + ox, y1 + oy + 4))
        doc.saveas(path)
        return path
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for fn in ("Malgun Gothic", "NanumGothic"):
        if any(fn == f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = fn; break
    fig = plt.figure(figsize=(11.69, 8.27))  # A4 가로
    ax = fig.add_axes([0.04, 0.12, 0.92, 0.82]); ax.set_aspect("equal"); ax.axis("off")
    for k, lines in views.items():
        ox, oy = off[k]
        for l in lines:
            ax.plot([x + ox for x, _ in l], [y + oy for _, y in l], color="black", lw=0.7)
        x0, y0, x1, y1 = b[k]; w, h = dims[k]
        ax.annotate("", (x0 + ox, y0 + oy - 6), (x1 + ox, y0 + oy - 6), arrowprops=dict(arrowstyle="<->", lw=0.5, color="#0a7a3d"))
        ax.text((x0 + x1) / 2 + ox, y0 + oy - 9, _n(w), ha="center", va="top", fontsize=7, color="#0a7a3d")
        ax.annotate("", (x1 + ox + 6, y0 + oy), (x1 + ox + 6, y1 + oy), arrowprops=dict(arrowstyle="<->", lw=0.5, color="#0a7a3d"))
        ax.text(x1 + ox + 8, (y0 + y1) / 2 + oy, _n(h), va="center", rotation=90, fontsize=7, color="#0a7a3d")
        ax.text(x0 + ox, y1 + oy + 4, k, fontsize=8)
    tb = fig.add_axes([0.6, 0.02, 0.38, 0.08]); tb.axis("off")
    tb.add_patch(plt.Rectangle((0, 0), 1, 1, fill=False, lw=1))
    tb.text(0.02, 0.62, f"{title}  ·  {part_name}", fontsize=9)
    tb.text(0.02, 0.2, f"단위 mm  ·  3각법  ·  외형 {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f}  ·  HUROM", fontsize=7)
    fig.savefig(path); plt.close(fig)
    return path


# ───────── 원액기 예제 부품(시험 · 시연용) ─────────
def demo_screw():
    part = new_part("스크류")
    new_feature(part, "revolve", pts=[[0, 0], [22, 0], [22, 6], [12, 10], [10, 70], [0, 70]], angle=360.0)
    new_feature(part, "screw", outer_r=20.0, core_r=11.0, pitch=14.0, height=56.0, z=10.0)
    f = new_feature(part, "pad", profile="rect", w=8.0, h=8.0, depth=15.0, z=60.0); f["op"] = "cut"; f["name"] = "축 사각 홈"
    return part


def demo_drum():
    part = new_part("드럼")
    new_feature(part, "pad", profile="circle", d=110.0, depth=90.0, draft=1.0)
    new_feature(part, "shell", t=2.5, open=">Z")
    new_feature(part, "pattern", d=8.0, cx=0.0, cy=0.0, r=30.0, n=6.0, start=0.0)
    new_feature(part, "hole", d=12.0, x=0.0, y=0.0)
    return part


# 0.9 회전체: 나선 날(helix_blade) 작업 등록 — 주철민 hutia_rotary
try:
    import sys as _sys, hutia_rotary as _R
    _R.register(_sys.modules[__name__])
except ImportError:
    pass

# 원뿔 몸체(cone_body) 작업 등록 — 박철중 hutia_cone
try:
    import sys as _sys, hutia_cone as _C
    _C.register(_sys.modules[__name__])
except ImportError:
    pass
