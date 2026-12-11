# 휴티아 파트 디자인 보강(주철민 2026-12-10) — hutia_model.py 를 고치지 않고 import 하면 작업 종류가 등록된다.
#   포켓(pocket) · 그루브(groove) · 두께 주기(thickness) · 면 지우기(remove_face) · 변수 필렛(vfillet) · 나사산 구멍(thread_hole)
#   + 패턴 · 대칭 새 칸(건너뛰기 · 방향 모서리 · 축 모서리 · 대칭 면) · 스케치 3D 모서리 투영(sk["proj"])
# 설계 트리 편집: move_feature(순서 바꾸기) · rollback_to / rollback_clear(그 단계까지 되돌려 보기) · insert_feature(되돌린 자리에 넣기)
#   · edit_feature(앞 단계 고친 뒤 다시 계산) · build(되돌림 표시를 지켜 다시 만들기)
import copy, math
import cadquery as cq
import hutia_model as M

# ───────── 작업 종류 등록 ─────────
_PAD_DEF = {"profile": "rect", "w": 20.0, "h": 10.0, "d": 10.0, "pts": [], "x": 0.0, "y": 0.0, "z": 0.0, "depth": 5.0,
            "draft": 0.0, "sketch": "", "mid": 0.0, "reverse": 0.0, "through": 0.0}
NEW = {
    "pocket":      ("포켓",       _PAD_DEF, False),
    "groove":      ("그루브",     {"pts": [[5, 0], [7, 0], [7, 2], [5, 2]], "angle": 360.0, "z": 0.0, "cx": 0.0, "cy": 0.0, "sketch": "", "axis": "V"}, False),
    "thickness":   ("두께 주기",   {"t": 1.0, "faces": [], "sel": ""}, False),
    "remove_face": ("면 지우기",   {"faces": [], "sel": ""}, False),
    "vfillet":     ("변수 필렛",   {"edges": [], "sel": "", "r1": 1.0, "r2": 2.0}, False),
    "thread_hole": ("나사산 구멍", {"size": "M3", "x": 0.0, "y": 0.0, "z": "", "depth": 8.0, "thread_depth": "", "dir": "-Z",
                                    "tip": 118.0, "modeled": 0.0}, False),
}
M.FEATURES.update(NEW)

# ISO 보통 나사: 호칭 → (바깥 지름, 피치)
ISO = {"M2": (2.0, 0.4), "M2.5": (2.5, 0.45), "M3": (3.0, 0.5), "M4": (4.0, 0.7), "M5": (5.0, 0.8), "M6": (6.0, 1.0),
       "M8": (8.0, 1.25), "M10": (10.0, 1.5), "M12": (12.0, 1.75)}


def thread_spec(size):
    """호칭(M3 · M3x0.35)을 (바깥 지름, 피치, 드릴 지름=바깥-1.0825P)로."""
    s = str(size).upper().replace(" ", "")
    if "X" in s:
        a, b = s.split("X"); d, p = float(a.lstrip("M")), float(b)
    elif s in ISO:
        d, p = ISO[s]
    else:
        raise RuntimeError(f"나사 호칭 「{size}」 을 모릅니다 — {', '.join(ISO)} 또는 M3x0.35 꼴")
    return d, p, round(d - 1.0825 * p, 4)


def _faces_of(solid, p):
    if p.get("faces"):
        return [M.find_face(solid, r) for r in p["faces"]]
    if p.get("sel"):
        return solid.faces(p["sel"]).vals()
    raise RuntimeError("면을 고르세요")


def _edges_of(solid, p):
    if p.get("edges"):
        return M.find_edges(solid, p["edges"])
    if p.get("sel"):
        return solid.edges(p["sel"]).vals()
    raise RuntimeError("모서리를 고르세요")


def _pocket_tool(f, p, ctx, solid):
    q = dict(p)
    if q.get("through"):  # 끝까지: 입체를 넉넉히 지나가게
        bb = solid.val().BoundingBox(); span = bb.zlen + bb.xlen + bb.ylen + 10
        if not q.get("sketch"):
            q["depth"] = span * (1 if q.get("depth", 1) >= 0 else -1)
            q["z"] = q.get("z", 0.0) - (span / 2 if q.get("mid") else 0)
        else:
            q["depth"] = span; q["mid"] = 1.0
    return M._tool({"type": "pad", "params": q}, q, ctx, solid)


def _thickness(solid, faces, t):
    """두께 주기: 고른 평면을 법선 방향으로 t 만큼 밀어(+) 붙이거나 깎는다(-). 곡면은 면을 띄워(offset) 그 사이를 채운다."""
    out = solid
    for fc in faces:
        n = fc.normalAt(fc.Center())
        if fc.geomType() == "PLANE":
            prism = cq.Solid.extrudeLinear(fc, n * abs(t)) if t > 0 else cq.Solid.extrudeLinear(fc, n * -abs(t))
        else:
            from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeThickSolid
            from OCP.TopTools import TopTools_ListOfShape
            mk = BRepOffsetAPI_MakeThickSolid()
            mk.MakeThickSolidBySimple(fc.wrapped, t)
            mk.Build()
            prism = cq.Shape.cast(mk.Shape())
        out = out.union(cq.Workplane(obj=prism)) if t > 0 else out.cut(cq.Workplane(obj=prism))
    return out


def _remove_faces(solid, faces):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    df = BRepAlgoAPI_Defeaturing()
    df.SetShape(solid.val().wrapped)
    for fc in faces:
        df.AddFaceToRemove(fc.wrapped)
    df.SetRunParallel(False)
    df.Build()
    if not df.IsDone():
        raise RuntimeError("면을 지우고 둘레를 이어 붙이지 못했습니다(필렛 · 구멍 · 돌기처럼 둘레 면을 늘려 막을 수 있는 면만 됩니다)")
    return cq.Workplane(obj=cq.Shape.cast(df.Shape()).clean())


def _vfillet(solid, edges, r1, r2):
    """변수 필렛: 모서리 시작 r1 → 끝 r2 로 곧게 바뀐다."""
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    mk = BRepFilletAPI_MakeFillet(solid.val().wrapped)
    for e in edges:
        mk.Add(float(r1), float(r2), e.wrapped)
    mk.Build()
    if not mk.IsDone():
        raise RuntimeError(f"변수 필렛을 걸지 못했습니다(반지름 {r1}→{r2} 가 옆 면보다 큼)")
    return cq.Workplane(obj=cq.Shape.cast(mk.Shape()))


def _thread_tool(x, y, z, size, depth, tdepth, down, tip, modeled):
    D, P, d = thread_spec(size)
    s = -1 if down else 1
    drill = cq.Solid.makeCylinder(d / 2, depth, cq.Vector(x, y, z), cq.Vector(0, 0, s))
    if tip and tip < 180:
        h = (d / 2) / math.tan(math.radians(tip / 2))
        drill = drill.fuse(cq.Solid.makeCone(d / 2, 0, h, cq.Vector(x, y, z + s * depth), cq.Vector(0, 0, s)))
    if not modeled:
        return drill, (D, P, d)
    # 모델 나사산: 피치 P 의 60° 삼각 단면을 나선으로 쓸어 드릴 구멍에 더한다(바깥 지름 D 까지 판다)
    L = min(tdepth, depth)
    hgt = 0.8660 * P
    r0 = d / 2 - 0.05
    sec = cq.Workplane("XZ").polyline([(r0, -P * 0.45), (D / 2, -0.02), (D / 2, 0.02), (r0, P * 0.45)]).close().val()
    helix = cq.Wire.makeHelix(P, L, r0)
    th = cq.Solid.sweep(sec, [], helix, True, True)
    if down:
        th = th.mirror("XY").translate(cq.Vector(0, 0, 0))
    th = th.translate(cq.Vector(x, y, z))
    return drill.fuse(th), (D, P, d)


_orig_apply = M._apply


def _apply(solid, f, ctx):
    t = f["type"]
    if t not in NEW:
        return _orig_apply(solid, f, ctx)
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출 · 회전을 먼저)")
    p = M.resolved_params(f, ctx["env"])
    if t == "pocket":
        tool = _pocket_tool(f, p, ctx, solid)
        ctx["ops"][f["id"]] = "cut"
        return solid.cut(tool), tool
    if t == "groove":
        tool = M._tool({"type": "revolve", "params": p}, p, ctx, solid)
        ctx["ops"][f["id"]] = "cut"
        return solid.cut(tool), tool
    if t == "thickness":
        return _thickness(solid, _faces_of(solid, p), float(p["t"])), None
    if t == "remove_face":
        return _remove_faces(solid, _faces_of(solid, p)), None
    if t == "vfillet":
        return _vfillet(solid, _edges_of(solid, p), p["r1"], p["r2"]), None
    if t == "thread_hole":
        bb = solid.val().BoundingBox()
        down = str(p.get("dir", "-Z")).upper() != "+Z"
        z = p.get("z")
        z = (bb.zmax if down else bb.zmin) if z in ("", None) else float(z)
        td = p.get("thread_depth")
        td = float(p["depth"]) if td in ("", None) else float(td)
        tool, spec = _thread_tool(p["x"], p["y"], z, p["size"], float(p["depth"]), td, down, float(p.get("tip") or 0), bool(p.get("modeled")))
        ctx.setdefault("threads", {})[f["id"]] = {"size": p["size"], "D": spec[0], "pitch": spec[1], "drill": spec[2], "depth": td,
                                                   "at": [p["x"], p["y"], z], "dir": "-Z" if down else "+Z", "modeled": bool(p.get("modeled"))}
        ctx["ops"][f["id"]] = "cut"
        tool = cq.Workplane(obj=tool)
        return solid.cut(tool), tool
    raise RuntimeError(f"모르는 작업: {t}")


M._apply = _apply


# ───────── 설계 트리 편집 ─────────
_REF_KEYS = ("sketch", "profile", "path", "feature", "sections", "plane", "base")


def refs_of(f):
    """이 작업이 가리키는 다른 작업 id(스케치 · 경로 · 반복할 작업 · 기준면)."""
    out = set()
    for k in _REF_KEYS:
        v = f["params"].get(k)
        for x in (v if isinstance(v, list) else [v]):
            if isinstance(x, str) and x.startswith("f") and x[1:].isdigit():
                out.add(x)
    return out


def _index(part, fid):
    for i, f in enumerate(part["features"]):
        if f["id"] == fid:
            return i
    raise KeyError(f"작업 {fid} 이 없습니다")


def move_feature(part, fid, to):
    """작업 fid 를 to 번째(0부터)로 옮긴다. 가리키는 작업보다 앞으로, 또는 자기를 가리키는 작업보다 뒤로는 못 간다."""
    fs = part["features"]; i = _index(part, fid); f = fs[i]
    to = max(0, min(int(to), len(fs) - 1))
    order = fs[:i] + fs[i + 1:]; order.insert(to, f)
    pos = {g["id"]: k for k, g in enumerate(order)}
    for g in order:
        for r in refs_of(g):
            if r in pos and pos[r] > pos[g["id"]]:
                raise RuntimeError(f"「{g['name']}」 이 「{next(h['name'] for h in order if h['id'] == r)}」 을 쓰므로 그보다 앞에 둘 수 없습니다")
    part["features"][:] = order
    return order


def rollback_to(part, fid):
    """fid 작업까지만 만들어 보이게 한다(뒤 작업은 지우지 않음). None 이면 끝까지."""
    if fid is not None:
        _index(part, fid)
    part["rollback"] = fid
    return part


def rollback_clear(part):
    part.pop("rollback", None)
    return part


def insert_feature(part, ftype, **over):
    """되돌려 둔 자리(rollback) 바로 뒤에 새 작업을 넣는다. 되돌림이 없으면 맨 뒤. 넣은 작업이 새 되돌림 자리가 된다."""
    f = M.new_feature(part, ftype, **over)
    rb = part.get("rollback")
    if rb:
        part["features"].pop()
        part["features"].insert(_index(part, rb) + 1, f)
        part["rollback"] = f["id"]
    return f


def edit_feature(part, fid, env=None, **params):
    """앞 단계 치수를 고치고 처음부터 다시 계산. 돌려주는 것: (입체, 오류, 고치기 전 부피, 고친 뒤 부피)."""
    before, _, _ = build(part, env)
    v0 = before.val().Volume() if before is not None else 0.0
    f = part["features"][_index(part, fid)]
    f["params"].update(params)
    after, err, _ = build(part, env)
    return after, err, v0, (after.val().Volume() if after is not None else 0.0)


def build(part, env=None, base_dir=None):
    """되돌림 표시(rollback)를 지켜 다시 만든다."""
    return M.rebuild(part, upto=part.get("rollback"), env=env, base_dir=base_dir)


def tree(part):
    """설계 트리 글(화면 · 대화용): 번호 · 이름 · 종류 · 끔 · 되돌림 자리."""
    rb = part.get("rollback"); out = []; past = False
    for i, f in enumerate(part["features"]):
        mark = "  (꺼짐)" if f.get("suppressed") else ""
        out.append(f"{i + 1:>2}. {'· ' if past else ''}{f['name']} [{M.FEATURES[f['type']][0]}]{mark}")
        if rb and f["id"] == rb:
            out.append("    ── 여기까지 보기 ──"); past = True
    return "\n".join(out)


# ───────── 패턴 · 대칭 값 창용(주철민 2026-12-10) ─────────
# 직선 패턴 · 원형 패턴 · 대칭에 새 칸을 더한다(옛 파일의 dx · dy · dz · axis · plane 은 그대로 된다):
#   skip      — 건너뛸 낱개 번호 목록(1 = 원본, 2 부터 사본)
#   lpattern  — step(간격) · dir("X" | "Y" | "Z" | "edge") · dir_edge(곧은 모서리 참조) · reverse
#   cpattern  — axis("X" | "Y" | "Z" | "edge") · axis_edge(곧은 모서리 · 원 모서리 참조 — 원이면 그 중심축) · cx · cy · angle(360 이면 고르게)
#   mirror    — plane("XY" | "XZ" | "YZ" | 기준면 id | "face") · plane_face(평면 참조)
_EXT_KEYS = ("skip", "step", "dir", "dir_edge", "axis_edge", "plane_face")


def _edge_axis(e):
    """모서리 → (지나는 점, 방향). 곧은 선은 그 선, 원 · 호는 중심을 지나는 법선 축."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Circle
    c = BRepAdaptor_Curve(e.wrapped); t = c.GetType()
    if t == GeomAbs_Line:
        ln = c.Line(); p, d = ln.Location(), ln.Direction()
    elif t == GeomAbs_Circle:
        ci = c.Circle(); p, d = ci.Location(), ci.Axis().Direction()
    else:
        raise RuntimeError("축 · 방향은 곧은 모서리나 원 모서리를 고르세요")
    return cq.Vector(p.X(), p.Y(), p.Z()), cq.Vector(d.X(), d.Y(), d.Z()).normalized()


def _skips(p, n):
    out = set()
    for s in p.get("skip") or []:
        k = int(round(float(s)))
        if k == 1:
            raise RuntimeError("1번은 원본이라 건너뛸 수 없습니다(2 부터)")
        if not 2 <= k <= n:
            raise RuntimeError(f"건너뛸 번호 {k} 이 1~{n} 밖입니다")
        out.add(k)
    return out


def pattern_places(solid, p, ftype, ctx=None):
    """사본 자리: [(낱개 번호, 옮기는 함수)] — 원본(1번)은 빼고, 건너뛴 번호도 뺀다."""
    if ftype == "lpattern":
        n = M._count(p["n"])
        if p.get("dir") in ("X", "Y", "Z", "edge"):
            if p["dir"] == "edge":
                if not p.get("dir_edge"):
                    raise RuntimeError("방향 모서리를 3D 에서 고르세요")
                _, d = _edge_axis(M.find_edges(solid, p["dir_edge"])[0])
            else:
                d = cq.Vector(*{"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[p["dir"]])
            v = d * float(p.get("step", 20.0)) * (-1 if p.get("reverse") else 1)
        else:
            v = cq.Vector(p["dx"], p["dy"], p["dz"])
        sk = _skips(p, n)
        return [(i + 1, (lambda s, i=i: s.translate(v * i))) for i in range(1, n) if i + 1 not in sk]
    if ftype == "cpattern":
        n = M._count(p["n"])
        if p.get("axis") == "edge":
            if not p.get("axis_edge"):
                raise RuntimeError("돌릴 축(모서리)을 3D 에서 고르세요")
            c, d = _edge_axis(M.find_edges(solid, p["axis_edge"])[0])
        else:
            d = cq.Vector(*{"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[p.get("axis", "Z")])
            c = cq.Vector(p.get("cx", 0), p.get("cy", 0), 0)
        full = abs(abs(float(p["angle"])) - 360) < 1e-6
        step = float(p["angle"]) / (n if full else max(n - 1, 1))
        sk = _skips(p, n)
        return [(i + 1, (lambda s, i=i: s.rotate(c, c + d, step * i))) for i in range(1, n) if i + 1 not in sk]
    # mirror
    if p.get("plane") == "face":
        if not p.get("plane_face"):
            raise RuntimeError("대칭 면(평면)을 3D 에서 고르세요")
        fc = M.find_face(solid, p["plane_face"][0])
        if fc.geomType() != "PLANE":
            raise RuntimeError("대칭 면은 평면이어야 합니다")
        o = fc.Center(); nrm = fc.normalAt(o)
        return [(2, lambda s: s.mirror(nrm, o))]
    return [(2, lambda s: M._mirror_shape(s, p["plane"], ctx or {"planes": {}}))]


def _pattern_apply(solid, f, ctx):
    p = M.resolved_params(f, ctx["env"]); t = f["type"]
    src = p.get("feature") or ""
    if t == "mirror" and not src:  # 몸 전체 대칭
        (_, fn), = pattern_places(solid, p, t, ctx)
        m = cq.Workplane(obj=fn(solid.val()))
        return solid.union(m), m
    if src not in ctx["tools"]:
        raise RuntimeError("반복할 작업을 고르세요(구멍 · 포켓 · 돌출처럼 모양을 만드는 작업, 이 작업보다 앞에 있어야 함)")
    base = ctx["tools"][src].val(); op = ctx["ops"].get(src, "union")
    places = pattern_places(solid, p, t, ctx)
    ctx.setdefault("instances", {})[f["id"]] = [k for k, _ in places]
    if not places:
        return solid, None
    tool = cq.Workplane(obj=M._union_all([fn(base) for _, fn in places]))
    ctx["ops"][f["id"]] = op
    return getattr(solid, op)(tool), cq.Workplane(obj=base.fuse(tool.val()))


def feature_of_face(part, face, upto=None, env=None):
    """3D 에서 고른 면(cq.Face) → 그 면을 만든 작업 id(구멍 · 포켓 · 돌출 …, 뒤 작업 먼저). 없으면 None."""
    _, _, tools = M.rebuild(part, upto=upto, env=env, before=bool(upto))
    c = face.Center(); v = cq.Vertex.makeVertex(c.x, c.y, c.z)
    order = [g["id"] for g in part["features"]]
    for fid in sorted(tools, key=lambda k: -order.index(k) if k in order else 0):
        try:
            if tools[fid].val().distance(v) < 1e-4:
                return fid
        except Exception:
            continue
    return None


# ───────── 스케치에 3D 모서리 가져오기(카티아 「3D 요소 투영」) ─────────
# 스케치 sk["proj"] = [{"edge": 모서리 참조(스케치 앞 입체 기준), "kind": "line"|"circle"|"arc"|"spline", "pts": [점 번호…]}]
#   line: 두 끝점 · circle: 중심점(반지름 구속이 따라감) · arc: 중심 · 시작 · 끝 · spline: 지나는 점들 — 모두 고정 점.
#   다시 만들 때 그 모서리를 다시 찾아 점을 옮긴다 → 원래 모양이 바뀌면 투영선도 따라간다.
def project_edge(e, plane, n=12):
    """3D 모서리를 스케치 평면에 내린 모양: ("line", A, B) · ("circle", C, r) · ("arc", C, A, B) · ("spline", [점…], 닫힘)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Circle

    def L(v):
        q = plane.toLocalCoords(v); return (round(q.x, 9) + 0.0, round(q.y, 9) + 0.0)
    c = BRepAdaptor_Curve(e.wrapped); t = c.GetType()
    if t == GeomAbs_Line:
        A, B = L(e.startPoint()), L(e.endPoint())
        if math.dist(A, B) < 1e-6:
            raise RuntimeError("스케치 면에 수직인 모서리라 점으로 보입니다 — 다른 모서리를 고르세요")
        return ("line", A, B)
    if t == GeomAbs_Circle:
        ci = c.Circle(); ax = ci.Axis().Direction(); nz = plane.zDir
        dot = ax.X() * nz.x + ax.Y() * nz.y + ax.Z() * nz.z
        if abs(dot) > 1 - 1e-6:
            loc = ci.Location(); C = L(cq.Vector(loc.X(), loc.Y(), loc.Z())); r = ci.Radius()
            if e.IsClosed():
                return ("circle", C, r)
            A, B = L(e.startPoint()), L(e.endPoint())
            return ("arc", C, A, B) if dot > 0 else ("arc", C, B, A)
    pts = [L(e.positionAt(k / n)) for k in range(n + 1)]
    a = pts[0]; b = max(pts, key=lambda q: math.dist(q, a))
    span = math.dist(a, b)
    if span < 1e-6:
        raise RuntimeError("스케치 면에 수직인 모서리라 점으로 보입니다 — 다른 모서리를 고르세요")
    off = max(abs((b[0] - a[0]) * (q[1] - a[1]) - (q[0] - a[0]) * (b[1] - a[1])) / span for q in pts)
    if off < 1e-6:   # 옆에서 본 원 · 곡선 = 곧은 선
        far = max(pts, key=lambda q: math.dist(q, b))
        return ("line", far, b)
    closed = e.IsClosed()
    return ("spline", pts[:-1] + [pts[0]] if closed else pts, closed)


def proj_add(sk, ref, shape):
    """풀이용 Sketch(hutia_sketch.Sketch)에 투영 모양을 넣고 기록을 돌려준다."""
    kind = shape[0]
    if kind == "line":
        li = sk.line(*shape[1], *shape[2]); pts = list(sk.lines[li])
    elif kind == "circle":
        ci = sk.circle(*shape[1], shape[2]); pts = [sk.circles[ci][0]]
        sk.add("radius", ci, float(shape[2]))
    elif kind == "arc":
        ai = sk.arc(*shape[1], *shape[2], *shape[3]); c, a, b = sk.arcs[ai]; pts = [sk.circles[c][0], a, b]
    else:
        P, closed = shape[1], shape[2]
        ids = [sk.point(*q) for q in (P[:-1] if closed else P)]
        sk.splines.append(ids + [ids[0]] if closed else ids); pts = ids
    for q in pts:
        sk.fixed.add(q)
    return {"edge": ref, "kind": kind, "pts": list(pts)}


def proj_update(skd, solid, plane):
    """저장된 스케치 dict 의 투영 점을 지금 입체의 그 모서리에 맞춘다. 돌려주는 것: 옮긴 점 수."""
    moved = 0
    for rec in skd.get("proj") or []:
        try:
            e = M.find_edges(solid, [rec["edge"]])[0]
        except RuntimeError:
            raise RuntimeError("투영한 3D 모서리를 찾지 못했습니다(앞 작업이 바뀌어 그 모서리가 없어짐) — 스케치에서 그 투영선을 지우고 다시 가져오세요")
        shape = project_edge(e, plane)
        P = skd["pts"]; ids = rec["pts"]
        if shape[0] != rec["kind"]:
            raise RuntimeError(f"투영한 모서리 모양이 바뀌었습니다({rec['kind']} → {shape[0]})")
        if shape[0] == "line":
            A, B = shape[1], shape[2]
            if math.dist(P[ids[0]], B) + math.dist(P[ids[1]], A) < math.dist(P[ids[0]], A) + math.dist(P[ids[1]], B):
                A, B = B, A   # 끝점 순서를 지킨다(이어 그린 선이 뒤집히지 않게)
            new = [A, B]
        elif shape[0] == "circle":
            new = [shape[1]]
            ci = next((k for k, c in enumerate(skd["circles"]) if c[0] == ids[0]), None)
            if ci is not None:
                skd["circles"][ci][1] = float(shape[2])
                for c in skd["cons"]:
                    if c[0] == "radius" and c[1] == ci and not isinstance(c[-1], str):
                        c[-1] = float(shape[2])
        elif shape[0] == "arc":
            new = [shape[1], shape[2], shape[3]]
        else:
            q = shape[1][:-1] if shape[2] else shape[1]
            if len(q) != len(ids):
                raise RuntimeError("투영한 곡선 점 수가 바뀌었습니다")
            new = q
        for i, xy in zip(ids, new):
            if math.dist(P[i], xy) > 1e-9:
                moved += 1
            P[i] = [float(xy[0]), float(xy[1])]
    return moved


def sketch_plane(part, fid, solid, env=None):
    """스케치 fid 의 평면(cq.Plane) — 기준면 위 스케치도."""
    f = next(g for g in part["features"] if g["id"] == fid)
    ctx = {"env": env or {}, "planes": {}}
    for g in part["features"]:
        if g["id"] == fid:
            break
        if g["type"] == "datum" and not g.get("suppressed"):
            try:
                ctx["planes"][g["id"]] = M._datum(M.resolved_params(g, ctx["env"]), ctx, solid)
            except Exception:
                pass
    return M.get_plane(f["params"]["plane"], ctx, solid)


_pd_apply = M._apply


def _apply2(solid, f, ctx):
    t = f["type"]
    if t in ("lpattern", "cpattern", "mirror") and solid is not None and any(k in f["params"] for k in _EXT_KEYS):
        return _pattern_apply(solid, f, ctx)
    if t == "sketch" and (f["params"].get("sk") or {}).get("proj"):
        if solid is None:
            raise RuntimeError("투영할 3D 입체가 앞에 없습니다")
        proj_update(f["params"]["sk"], solid, M.get_plane(f["params"]["plane"], ctx, solid))
    return _pd_apply(solid, f, ctx)


M._apply = _apply2


# 멀티바디 · 퍼블리케이션(주철민 2026-12-10) — 바디 · 바디 더하기/빼기/교차 · 공개 이름(pub:부품/이름 · @부품/이름.cz)
import hutia_multibody  # noqa: E402,F401

# 패드 · 포켓 「면까지」 · 스케치 슬롯 · 다각형 · 코너 · 모따기(주철민 2026-12-10)
import hutia_upto  # noqa: E402,F401
import hutia_sketch_shapes  # noqa: E402,F401
import hutia_pd_more2  # noqa: E402,F401  면 바꾸기 · 면 지우기 강화 · union trim · 면 두께(곽두팔 2026-12-11)
import hutia_sketch_more  # noqa: E402,F401  스케치 분석 · 타원 · 코닉 · 교선 · 실루엣(곽두팔 2026-12-11)

# 파워카피 · 사용자 피처(UDF) (주철민 2026-12-11)
import hutia_powercopy  # noqa: E402,F401

# 감싸기 · 슬롯 작업 종류 — 파일 열기에도 쓰이게(조태산 2026-12-11)
import hutia_wrap, hutia_slot  # noqa: E402,F401
