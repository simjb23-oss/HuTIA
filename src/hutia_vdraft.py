# 휴티아 가변 구배(Variable Angle Draft) — 주철민 2026-12-11 (곽두팔 「기능 채우기」 주철민 ②)
#   작업 종류 「vdraft」(가변 구배). 빼기 방향은 부품 +Z, 중립면(각이 0 이 되는 높이)은 neutral(빈칸 = 바닥).
#   mode "faces": 면마다 다른 각 — params faces = [[면 참조, 각°], …] (면 참조는 M.face_ref 꼴). 못 기울이는 면은 건너뛰고 경고.
#   mode "along": 바깥 벽을 따라 각이 바뀐다 — params angles = [[x, y, 각°], …](그 자리에서의 각) 또는 [[t, 각°], …]
#                 (t = 중립 단면 바깥 둘레를 따라 0~1, 시작은 +X 끝 점에서 반시계). 점 사이는 둘레 길이로 선형 보간, 한 바퀴 이어짐.
#                 중립 단면 바깥 둘레를 높이마다 안쪽으로 H·tan(각) 만큼 들인 봉투(룰드 곡면)로 잘라 낸다 — 안쪽 구멍 · 포켓은 그대로.
#                 아래 단면이 가장 넓은 몸통(돌출 · 하우징 바깥 벽)에 쓴다. 중립면 아래는 곧게 둔다.
# 붙이기: hutia_model 다음에 `import hutia_vdraft` 한 줄. 네트워크 · 파일 쓰기 없음.
import math

import cadquery as cq
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepOffsetAPI import BRepOffsetAPI_DraftAngle
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds
from OCP.TopTools import TopTools_HSequenceOfShape
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopoDS import TopoDS
from OCP.BRepCheck import BRepCheck_Analyzer

import hutia_model as M

DEFAULTS = {"mode": "along", "angle": 1.0, "neutral": "", "faces": [], "angles": []}
TAG = ("가변 구배", ["가변 빼기 구배", "변하는 구배", "면마다 구배", "구배"],
       {"angle": "기본 각", "neutral": "중립면 높이"})


def _wp(s):
    return s if isinstance(s, cq.Workplane) else cq.Workplane(obj=s)


def _valid(shape):
    try:
        return shape is not None and BRepCheck_Analyzer(shape).IsValid() and cq.Shape.cast(shape).Volume() > 1e-6
    except Exception:
        return False


# ───────── 면마다 다른 각 ─────────
def draft_faces(solid, faces_angles, neutral=None, report=None):
    """faces_angles = [(cq.Face, 각°), …] → 면마다 그 각으로 기울인 입체. 한꺼번에 안 되면 하나씩."""
    report = report if report is not None else []
    s = _wp(solid); v = s.val(); bb = v.BoundingBox()
    z0 = bb.zmin if neutral is None else float(neutral)
    pln = gp_Pln(gp_Pnt(0, 0, z0), gp_Dir(0, 0, 1)); d = gp_Dir(0, 0, 1)
    mk = BRepOffsetAPI_DraftAngle(v.wrapped); done = 0
    for i, (f, a) in enumerate(faces_angles):
        mk.Add(f.wrapped, d, math.radians(a), pln, True)
        if not mk.AddDone():
            mk.Remove(f.wrapped); report.append(f"면 {i + 1} 은 기울일 수 없어 건너뜀"); continue
        done += 1
    if not done:
        report.append("구배를 걸 면이 없습니다"); return s
    mk.Build()
    if mk.IsDone() and _valid(mk.Shape()):
        return _wp(cq.Shape.cast(mk.Shape()).clean())
    out = s   # 하나씩(앞 결과에서 같은 자리 면을 다시 찾는다)
    for i, (f, a) in enumerate(faces_angles):
        c = f.Center(); n0 = f.normalAt(c)
        try:
            g = min(out.val().Faces(), key=lambda q: (q.Center() - c).Length - 5 * q.normalAt(q.Center()).dot(n0))
            one = BRepOffsetAPI_DraftAngle(out.val().wrapped); one.Add(g.wrapped, d, math.radians(a), pln, True)
            if one.AddDone():
                one.Build()
                if one.IsDone() and _valid(one.Shape()):
                    out = _wp(cq.Shape.cast(one.Shape())); continue
        except Exception:
            pass
        report.append(f"면 {i + 1} 구배 실패 — 건너뜀")
    return out


# ───────── 둘레를 따라 바뀌는 각 ─────────
def _section_outer(shape, z):
    """높이 z 단면의 바깥 고리 — 순서대로 놓인 모서리 목록."""
    sec = BRepAlgoAPI_Section(shape, gp_Pln(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1)))
    sec.Build()
    seq = TopTools_HSequenceOfShape()
    ex = TopExp_Explorer(sec.Shape(), TopAbs_EDGE)
    while ex.More():
        seq.Append(ex.Current()); ex.Next()
    if seq.Length() == 0:
        raise RuntimeError(f"높이 {z:.2f} 에 단면이 없습니다(중립면이 부품 밖)")
    wires = TopTools_HSequenceOfShape()
    ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(seq, 1e-5, False, wires)
    best, area = None, -1.0
    for i in range(1, wires.Length() + 1):
        w = cq.Wire(TopoDS.Wire_s(wires.Value(i)))
        if not w.IsClosed():
            continue
        a = cq.Face.makeFromWires(w).Area()
        if a > area:
            best, area = w, a
    if best is None:
        raise RuntimeError("단면 바깥 고리가 닫히지 않았습니다")
    out = []
    we = BRepTools_WireExplorer(best.wrapped)
    while we.More():
        out.append(cq.Edge(we.Current())); we.Next()
    return out


def _edge_pts(e, reverse):
    """모서리 위 점 · 접선(고리 진행 방향) — 직선 6칸, 곡선 24칸."""
    k = 6 if e.geomType() == "LINE" else 24
    ts = [i / k for i in range(k + 1)]
    if reverse:
        ts = ts[::-1]
    pts = [e.positionAt(t) for t in ts]
    tan = [e.tangentAt(t) * (-1 if reverse else 1) for t in ts]
    return pts, tan


def _ordered(edges):
    """모서리마다 (점들, 접선들) — 앞 모서리 끝과 이어지게 방향을 맞춘다."""
    out = []
    for i, e in enumerate(edges):
        a, b = e.startPoint(), e.endPoint()
        if i == 0:
            nxt = edges[1] if len(edges) > 1 else e
            rev = min((a - nxt.startPoint()).Length, (a - nxt.endPoint()).Length) < min((b - nxt.startPoint()).Length, (b - nxt.endPoint()).Length) - 1e-9
        else:
            prev_end = out[-1][0][-1]
            rev = (b - prev_end).Length < (a - prev_end).Length
        out.append(_edge_pts(e, rev))
    return out


def angle_fn(samples, controls, default):
    """samples = [(x, y)] 둘레 점(순서대로) → 각 점의 t(0~1) 와 각°를 주는 함수(controls 를 둘레 길이로 선형 보간)."""
    s = [0.0]
    for (x0, y0), (x1, y1) in zip(samples, samples[1:]):
        s.append(s[-1] + math.hypot(x1 - x0, y1 - y0))
    L = s[-1] or 1.0
    i0 = max(range(len(samples)), key=lambda i: (round(samples[i][0], 6), -abs(samples[i][1])))
    t = [((v - s[i0]) / L) % 1.0 for v in s]
    ctl = []
    for c in controls or []:
        if len(c) >= 3:
            j = min(range(len(samples)), key=lambda i: (samples[i][0] - c[0]) ** 2 + (samples[i][1] - c[1]) ** 2)
            ctl.append((t[j], float(c[2])))
        else:
            ctl.append((float(c[0]) % 1.0, float(c[1])))
    ctl.sort()

    def at(tt):
        if not ctl:
            return float(default)
        if len(ctl) == 1:
            return ctl[0][1]
        for (ta, aa), (tb, ab) in zip(ctl, ctl[1:] + [(ctl[0][0] + 1.0, ctl[0][1])]):
            x = tt if tt >= ta else tt + 1.0
            if ta <= x <= tb:
                return aa + (ab - aa) * ((x - ta) / (tb - ta) if tb > ta else 0.0)
        return ctl[0][1]
    return t, at


def draft_along(solid, angles, default=1.0, neutral=None, report=None):
    """둘레를 따라 각이 바뀌는 구배. angles 는 [[x, y, 각], …] 또는 [[t, 각], …]."""
    report = report if report is not None else []
    s = _wp(solid); v = s.val(); bb = v.BoundingBox()
    z0 = (bb.zmin if neutral is None else float(neutral)) + 1e-3
    zt = bb.zmax + 1.0; H = zt - z0
    edges = _section_outer(v.wrapped, z0)
    ped = _ordered(edges)
    flat = [(p.x, p.y) for pts, _ in ped for p in pts]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(flat, flat[1:] + flat[:1]))
    ccw = area > 0
    t_all, at = angle_fn(flat, angles, default)

    def inward(tv):
        return cq.Vector(-tv.y, tv.x, 0).normalized() if ccw else cq.Vector(tv.y, -tv.x, 0).normalized()

    # 점마다 들일 거리 · 꼭짓점은 두 변의 들임을 만나게(마이터)
    k = 0; moved = []
    for ei, (pts, tans) in enumerate(ped):
        row = []
        for j, (p, tv) in enumerate(zip(pts, tans)):
            a = at(t_all[k]); k += 1
            if a < 0 or a >= 30:
                raise RuntimeError(f"구배 각 {a:.1f}° 는 0 ~ 30° 안이어야 합니다")
            dd = H * math.tan(math.radians(a))
            n = inward(tv)
            if j in (0, len(pts) - 1):
                other = ped[ei - 1][1][-1] if j == 0 else ped[(ei + 1) % len(ped)][1][0]
                m = inward(other)
                c = n.dot(m)
                n = (n + m) * (1.0 / (1.0 + c)) if c > -0.9 else n
            row.append(cq.Vector(p.x + n.x * dd, p.y + n.y * dd, zt))
        moved.append(row)
    for ei in range(len(moved)):   # 이웃 모서리 끝 점을 하나로
        nb = moved[(ei + 1) % len(moved)]
        mid = (moved[ei][-1] + nb[0]) * 0.5
        moved[ei][-1] = mid; nb[0] = mid
    bot = cq.Wire.assembleEdges(edges)
    top_edges = []
    for (pts, _), row, e in zip(ped, moved, edges):
        if e.geomType() == "LINE" and len({round(math.atan2((q - row[0]).y, (q - row[0]).x), 6) for q in row[1:]}) == 1:
            top_edges.append(cq.Edge.makeLine(row[0], row[-1]))
        else:
            top_edges.append(cq.Edge.makeSpline(row))
    # 바닥 고리도 같은 순서 · 방향으로 다시 세운다(로프트 짝 맞춤)
    bot_edges = []
    for (pts, _), e in zip(ped, edges):
        a, b = pts[0], pts[-1]
        if (e.startPoint() - a).Length < 1e-6:
            bot_edges.append(e)
        else:
            bot_edges.append(cq.Edge(e.wrapped.Reversed()))
    bot = cq.Wire.assembleEdges(bot_edges)
    top = cq.Wire.assembleEdges(top_edges)
    side = cq.Solid.makeLoft([bot, top], True)
    env = side
    below = z0 - bb.zmin + 1.0
    if below > 1e-3:
        prism = cq.Solid.extrudeLinear(cq.Face.makeFromWires(bot), cq.Vector(0, 0, -below))
        env = side.fuse(prism).clean()
    out = v.intersect(env)
    sol = out.Solids()
    if not sol or not _valid(out.wrapped):
        report.append("가변 구배 실패 — 원래 모양 그대로")
        return s
    if len(sol) > 1:
        out = max(sol, key=lambda q: q.Volume())
        report.append("구배로 떨어져 나간 작은 조각은 버림")
    return _wp(out.clean())


def wall_angle(solid, x, y, z):
    """(x, y, z) 에서 가장 가까운 바깥 면의 구배 각°(수직이면 0, 위로 갈수록 안으로 들어오면 +)."""
    v = _wp(solid).val(); p = cq.Vector(x, y, z)
    f = min(v.Faces(), key=lambda q: q.distance(cq.Vertex.makeVertex(x, y, z)))
    n = f.normalAt(p)
    return math.degrees(math.asin(max(-1.0, min(1.0, n.z))))


# ───────── 작업 등록 ─────────
_orig_apply = M._apply


def _apply(solid, f, ctx):
    if f["type"] != "vdraft":
        return _orig_apply(solid, f, ctx)
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출 · 회전을 먼저)")
    p = M.resolved_params(f, ctx["env"])
    nz = p.get("neutral", "")
    nz = None if nz in ("", None) else float(M.resolve(nz, ctx["env"]))
    rep = []
    if p.get("mode", "along") == "faces":
        fa = [(M.find_face(solid, r), float(M.resolve(a, ctx["env"]))) for r, a in (p.get("faces") or [])]
        out = draft_faces(solid, fa, nz, rep)
    else:
        ang = [[float(M.resolve(x, ctx["env"])) for x in c] for c in (p.get("angles") or [])]
        out = draft_along(solid, ang, float(p.get("angle", 1.0)), nz, rep)
    if rep:
        ctx.setdefault("warn", {})[f["id"]] = ("⛔ " if any("실패" in r for r in rep) else "") + " · ".join(rep)
    return out, None


if "vdraft" not in M.FEATURES:
    M.FEATURES["vdraft"] = ("가변 구배", dict(DEFAULTS), False)
    M._apply = _apply
    try:
        import hutia_tags as T
        T.DEFAULT.setdefault("vdraft", TAG)
    except Exception:
        pass
