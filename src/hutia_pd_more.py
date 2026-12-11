# 휴티아 파트 디자인 보강 2(곽두팔 2026-12-11) — 철민 판정 「없음」 가운데 이쪽 몫. hutia_model 을 고치지 않고 import 하면 등록된다.
#   분할(split: 평면으로 잘라 한쪽만) · 사용자 패턴(upattern: 점마다 복사) · 바디 옮기기/돌리기/크기(move_body)
#   · 덩어리 지우기(remove_lump: 큰 것만 남김) · 기준점(datum_point) · 기준 축(datum_axis — 원형 패턴 축으로 쓸 수 있음)
import math
import cadquery as cq
import hutia_model as M

NEW = {
    "split":       ("분할",        {"plane": "XY", "offset": 0.0, "keep": "+"}, False),
    "upattern":    ("사용자 패턴",  {"feature": "", "pts": [[20.0, 0.0, 0.0], [0.0, 20.0, 0.0]]}, False),
    "move_body":   ("바디 옮기기",  {"dx": 0.0, "dy": 0.0, "dz": 0.0, "axis": "Z", "angle": 0.0, "cx": 0.0, "cy": 0.0, "cz": 0.0, "scale": 1.0}, False),
    "remove_lump": ("덩어리 지우기", {"keep": 1.0, "min_vol": 0.0}, False),
    "datum_point": ("기준점",      {"x": 0.0, "y": 0.0, "z": 0.0}, None),
    "datum_axis":  ("기준 축",      {"x": 0.0, "y": 0.0, "z": 0.0, "dx": 0.0, "dy": 0.0, "dz": 1.0}, None),
}
M.FEATURES.update(NEW)
_AX = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}


def _half_space(pl, offset, keep, size):
    """평면(cq.Plane)에서 법선 쪽(+) 또는 반대쪽(−)을 덮는 큰 상자."""
    n = pl.zDir
    o = pl.origin + n * float(offset)
    pl2 = cq.Plane(o, pl.xDir, n)
    d = size if keep == "+" else -size
    return cq.Workplane(pl2).rect(2 * size, 2 * size).extrude(d)


def _size(solid):
    bb = solid.val().BoundingBox()
    return 4 * max(bb.xlen, bb.ylen, bb.zlen, 1.0) + abs(bb.xmin) + abs(bb.ymin) + abs(bb.zmin) + abs(bb.xmax) + abs(bb.ymax) + abs(bb.zmax)


def axis_of(ref, ctx):
    """축 참조 → (점, 방향). "X"·"Y"·"Z" 또는 기준 축 작업 id."""
    if ref in _AX:
        return cq.Vector(0, 0, 0), cq.Vector(*_AX[ref])
    a = ctx.get("axes", {}).get(ref)
    if a is None:
        raise RuntimeError(f"축을 찾지 못했습니다: {ref}")
    return a


_prev_apply = M._apply


def _apply(solid, f, ctx):
    t = f["type"]
    if t == "cpattern" and f["params"].get("axis") in ctx.get("axes", {}):
        return _cpattern_axis(solid, f, ctx)
    if t not in NEW:
        return _prev_apply(solid, f, ctx)
    p = M.resolved_params(f, ctx["env"])
    if t == "datum_point":
        ctx.setdefault("points", {})[f["id"]] = cq.Vector(p["x"], p["y"], p["z"])
        return solid, None
    if t == "datum_axis":
        d = cq.Vector(p["dx"], p["dy"], p["dz"])
        if d.Length < 1e-12:
            raise RuntimeError("축 방향이 0 입니다")
        ctx.setdefault("axes", {})[f["id"]] = (cq.Vector(p["x"], p["y"], p["z"]), d.normalized())
        return solid, None
    if solid is None:
        raise RuntimeError("앞에 입체가 없습니다(돌출 · 회전을 먼저)")
    if t == "split":
        keep = "-" if str(p.get("keep", "+")).strip() in ("-", "−") else "+"
        box = _half_space(M.get_plane(p["plane"], ctx, solid), p["offset"], keep, _size(solid))
        out = solid.intersect(box)
        return out, None
    if t == "upattern":
        src = p.get("feature") or ""
        if src not in ctx["tools"]:
            raise RuntimeError("반복할 작업을 고르세요(이 작업보다 앞에 있어야 함)")
        pts = p.get("pts") or []
        if not pts:
            raise RuntimeError("옮길 자리(점 목록)가 없습니다")
        base = ctx["tools"][src].val(); op = ctx["ops"].get(src, "union")
        copies = [base.translate(cq.Vector(*(list(map(float, q)) + [0, 0, 0])[:3])) for q in pts]
        tool = cq.Workplane(obj=M._union_all(copies))
        ctx["ops"][f["id"]] = op
        return getattr(solid, op)(tool), cq.Workplane(obj=base.fuse(tool.val()))
    if t == "move_body":
        sh = solid.val()
        c = cq.Vector(p["cx"], p["cy"], p["cz"])
        s = float(1.0 if p.get("scale") in ("", None) else p["scale"])
        if s <= 0:
            raise RuntimeError("크기 배율은 0 보다 커야 합니다")
        if abs(s - 1.0) > 1e-12:
            sh = sh.translate(-c).scale(s).translate(c)
        if abs(float(p["angle"])) > 1e-12:
            o, d = axis_of(p.get("axis", "Z"), ctx)
            if p.get("axis", "Z") in _AX:
                o = c
            sh = sh.rotate(o, o + d, float(p["angle"]))
        sh = sh.translate(cq.Vector(p["dx"], p["dy"], p["dz"]))
        return cq.Workplane(obj=sh), None
    if t == "remove_lump":
        sols = sorted(solid.val().Solids(), key=lambda x: -x.Volume())
        keep = [x for x in sols[:max(1, int(round(p["keep"])))] if x.Volume() >= float(p["min_vol"])] or sols[:1]
        return cq.Workplane(obj=keep[0] if len(keep) == 1 else cq.Compound.makeCompound(keep)), None
    raise RuntimeError(f"모르는 작업: {t}")


def _cpattern_axis(solid, f, ctx):
    """원형 패턴의 축으로 기준 축을 고른 경우(철민 원형 패턴은 X · Y · Z · 모서리만)."""
    p = M.resolved_params(f, ctx["env"])
    src = p.get("feature") or ""
    if src not in ctx["tools"]:
        raise RuntimeError("반복할 작업을 고르세요")
    o, d = axis_of(p["axis"], ctx)
    n = max(1, int(round(p["n"]))); full = abs(abs(p["angle"]) - 360) < 1e-6
    step = p["angle"] / (n if full else max(n - 1, 1))
    skip = {int(x) for x in (p.get("skip") or [])}
    base = ctx["tools"][src].val(); op = ctx["ops"].get(src, "union")
    copies = [base.rotate(o, o + d, step * i) for i in range(1, n) if (i + 1) not in skip]
    if not copies:
        return solid, None
    tool = cq.Workplane(obj=M._union_all(copies))
    ctx["ops"][f["id"]] = op
    return getattr(solid, op)(tool), cq.Workplane(obj=base.fuse(tool.val()))


M._apply = _apply
