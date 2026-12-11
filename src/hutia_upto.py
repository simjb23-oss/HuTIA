# 휴티아 패드 · 포켓 「면까지」(주철민 2026-12-10) — 카티아 Pad/Pocket 의 Up to next · Up to last · Up to plane · Up to surface.
# hutia_partdesign 끝에서 import 한 줄로 붙는다(hutia_model 은 고치지 않음 — M._tool · P._pocket_tool 을 감쌈).
#   params["until"]  ""(치수 그대로) | "next"(다음 면까지) | "last"(마지막 면까지)
#                    | "XY" · "XZ" · "YZ" · 기준면 작업 id · "pub:부품/이름"(평면까지 — 기울어도 됨)
#                    | {"face": 면 참조}(입체의 그 면까지 — 곡면이면 그 면 모양대로 자름)
#   params["until_offset"] 평면 · 면까지일 때 그 면에서 더(+) · 덜(-) 간다(평면만).
#   방향은 스케치면 법선(reverse 면 반대), 사각 · 원 · 다각형이면 depth 부호(+Z / -Z). 구배(draft) · 가운데(mid)는 「면까지」 에선 쓰지 않는다.
import cadquery as cq
import hutia_model as M
import hutia_partdesign as P

NAMES = {"": "치수", "next": "다음 면까지", "last": "마지막 면까지"}


def _base(p, ctx):
    """밀어 낼 단면 면들과 방향(단위 벡터)."""
    if p.get("sketch"):
        groups, plane = M._closed_of(p["sketch"], ctx)
        n = plane.zDir * (-1 if p.get("reverse") else 1)
        return [cq.Face.makeFromWires(o, list(i)) for o, i in groups], n.normalized()
    wp = M._profile(p)
    faces = wp.extrude(1.0).faces("<Z").vals()  # 단면 = 두께 1 로 밀어 본 바닥
    d = p.get("depth", 1.0)
    try:
        d = float(d)
    except (TypeError, ValueError):
        d = 1.0
    return faces, cq.Vector(0, 0, -1 if d < 0 else 1)


def _span(faces, solid):
    pts = [f.Center() for f in faces]
    bb = cq.Compound.makeCompound(faces).BoundingBox()
    L = bb.DiagonalLength + 10
    if solid is not None:
        sb = solid.val().BoundingBox()
        L += sb.DiagonalLength + max((pts[0] - sb.center).Length, 0)
    return 2 * L


def _pieces(shape):
    return list(shape.Solids())


def _near(pieces, ref, tol=1e-4):
    """ref(면 묶음)에 닿은(가장 가까운) 조각."""
    best, bd = None, None
    for s in pieces:
        d = s.distance(ref)
        if bd is None or d < bd:
            best, bd = s, d
    return best, bd


def _halfspace(face, keep_pt):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeHalfSpace
    from OCP.gp import gp_Pnt
    return cq.Shape.cast(BRepPrimAPI_MakeHalfSpace(face.wrapped, gp_Pnt(keep_pt.x, keep_pt.y, keep_pt.z)).Solid())


def until_tool(f, p, ctx, solid, cut=False):
    u = p.get("until")
    faces, n = _base(p, ctx)
    L = _span(faces, solid)
    long_ = M._union_all([cq.Solid.extrudeLinear(fc, n * L) for fc in faces])
    start = cq.Compound.makeCompound(faces)
    end = start.translate(n * L)
    c0 = start.Center()
    if u in ("next", "last"):
        if solid is None:
            raise RuntimeError(f"「{NAMES[u]}」 은 앞에 입체가 있어야 합니다")
        S = solid.val()
        if u == "next":
            if cut:   # 포켓: 처음 만나는 살 덩어리까지
                parts = _pieces(long_.intersect(S))
                if not parts:
                    raise RuntimeError("파낼 방향에 살이 없습니다(방향을 바꿔 보세요)")
                tool, _ = _near(parts, start)
            else:     # 패드: 처음 만나는 면까지 비어 있는 곳
                parts = _pieces(long_.cut(S))
                tool, d = _near(parts, start)
                if tool is None or tool.distance(end) < 1e-4:
                    raise RuntimeError("뻗는 방향에 만나는 면이 없습니다(방향을 바꾸거나 다른 끝을 고르세요)")
        else:         # 마지막 면까지 = 끝 쪽 빈 곳만 뺀 것
            if not _pieces(long_.intersect(S)):
                raise RuntimeError("뻗는 방향에 입체가 없습니다(방향을 바꿔 보세요)")
            tool = long_
            for s in _pieces(long_.cut(S)):
                if s.distance(end) < 1e-4:
                    tool = tool.cut(s)
        return cq.Workplane(obj=tool.clean())
    # 평면 · 면까지
    off = float(p.get("until_offset") or 0.0)
    if isinstance(u, dict) and "face" in u:
        if solid is None:
            raise RuntimeError("면까지 — 앞에 입체가 없습니다")
        fc = M.find_face(solid, u["face"])
        if fc.geomType() == "PLANE":
            c = fc.Center(); nn = fc.normalAt(c)
            lim = cq.Face.makePlane(4 * L, 4 * L, basePnt=c + nn * off, dir=nn)
        else:
            if off:
                raise RuntimeError("곡면까지는 더 가기(until_offset)를 쓸 수 없습니다")
            lim = fc
    else:
        pl = M.get_plane(u, ctx, solid)
        lim = cq.Face.makePlane(4 * L, 4 * L, basePnt=pl.origin + pl.zDir * off, dir=pl.zDir)
    try:
        hs = _halfspace(lim, c0)
        parts = _pieces(long_.intersect(hs))
    except Exception:
        parts = []
    if not parts:  # 곡면이 단면보다 작으면 반쪽 공간이 안 만들어진다 — 면으로 쪼개 앞쪽 조각
        sp = long_.split(lim) if hasattr(long_, "split") else None
        parts = _pieces(sp) if sp is not None else []
        parts = [s for s in parts if s.distance(start) < 1e-4]
    tool, d = _near(parts, start) if parts else (None, None)
    if tool is None or d > 1e-4:
        raise RuntimeError("단면에서 그 면까지 갈 수 없습니다(면이 반대쪽에 있거나 단면을 다 덮지 못함)")
    if tool.distance(end) < 1e-4:
        raise RuntimeError("그 면이 뻗는 방향과 만나지 않습니다(평행하거나 반대쪽)")
    return cq.Workplane(obj=tool)


_orig_tool = M._tool


def _tool(f, p, ctx, solid):
    if f["type"] == "pad" and p.get("until"):
        return until_tool(f, p, ctx, solid, cut=bool(p.get("_cut")) or f.get("op") == "cut")
    return _orig_tool(f, p, ctx, solid)


M._tool = _tool

_orig_pocket_tool = P._pocket_tool


def _pocket_tool(f, p, ctx, solid):
    if p.get("until"):
        q = dict(p); q["_cut"] = 1
        return until_tool({"type": "pad", "params": q}, q, ctx, solid, cut=True)
    return _orig_pocket_tool(f, p, ctx, solid)


P._pocket_tool = _pocket_tool
