# 휴티아 곡면 힐링 · 곡면 꿰매기 명령(카티아 GSD Healing · Part Sew Surface) — 안쪽 꿰매기(hutia_gsd.join)를 명령으로 꺼낸다 (김춘배 2026-12-11, 조태산 msg_656bc6ae)
# 계산은 순수 함수(파일 · 네트워크 없음). 곡면 설계 화면에는 install(app) 한 번 — run_op 를 감싸 "heal" · "sew" 작업을 더한다(곡면 설계 파일은 그대로).
#   heal(faces, tol=0.1, max_tol=1.0)   틈(≤ tol)을 메워 한 껍질로 꿰매고 뒤틀린 모서리 · 면을 고친다 → (모양, 보고)
#                                        보고: faces · free_before(그냥 맞붙였을 때 열린 모서리) · free_after · closed · gap(메운 가장 큰 틈 근사)
#   sew_surface(solid, surface, at)      곡면을 입체에 꿰맨다 — at 점이 있는 칸(곡면과 입체가 둘러싼 곳)을
#                                        입체 안이면 덜어 내고(Remove), 밖이면 채운다(Add). 칸이 닫히지 않으면 거절 → (입체, 보고)
import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
from OCP.ShapeAnalysis import ShapeAnalysis_FreeBounds, ShapeAnalysis_ShapeTolerance
from OCP.ShapeFix import ShapeFix_Shape
from OCP.TopTools import TopTools_ListOfShape

import hutia_gsd as G

_w = G._w


def _face_list(shapes):
    out = []
    for s in shapes:
        out += s.Faces() if hasattr(s, "Faces") else [cq.Face(s)]
    return out


def _sew(faces, tol, max_tol=None):
    sw = BRepBuilderAPI_Sewing(float(tol))
    if max_tol:
        sw.SetMaxTolerance(float(max_tol))
    for f in faces:
        sw.Add(_w(f))
    sw.Perform()
    return sw.SewedShape()


def _free(sh, tol):
    fb = ShapeAnalysis_FreeBounds(sh, float(tol), False, False)
    return len(cq.Shape.cast(fb.GetClosedWires()).Edges()) + len(cq.Shape.cast(fb.GetOpenWires()).Edges())


def heal(faces, tol=0.1, max_tol=1.0):
    """틈 메우기(Healing): tol 안의 틈은 붙이고, 모서리 · 면 고치기(ShapeFix)까지."""
    fs = _face_list(faces)
    if not fs:
        raise RuntimeError("힐링할 면을 고르세요")
    if tol <= 0:
        raise RuntimeError("틈 허용(tol)은 0보다 커야 합니다")
    before = _free(_sew(fs, 1e-6), 1e-6)
    sh = _sew(fs, tol, max(tol, max_tol))
    fx = ShapeFix_Shape(sh); fx.SetPrecision(1e-6); fx.SetMaxTolerance(float(max(tol, max_tol))); fx.Perform()
    sh = fx.Shape()
    after = _free(sh, tol)
    gap = ShapeAnalysis_ShapeTolerance().Tolerance(sh, 1)   # 1 = 가장 큰 꼭짓점 · 모서리 허용 = 메운 틈 근사
    out = cq.Shape.cast(sh)
    info = {"faces": len(out.Faces()), "free_before": before, "free_after": after, "closed": after == 0, "gap": float(gap)}
    return out, info


def heal_text(info):
    k = "닫힌 껍질" if info["closed"] else "열린 껍질"
    return f"{k} — 면 {info['faces']} · 열린 모서리 {info['free_before']} → {info['free_after']} · 메운 틈 ≤ {info['gap']:.3g} mm"


def sew_surface(solid, surface, at, tol=1e-6):
    """곡면 꿰매기(Sew Surface). at = 덜어 내거나 채울 칸 안의 한 점."""
    so = solid.Solids()[0] if hasattr(solid, "Solids") and solid.Solids() else solid
    at = cq.Vector(*at)
    bb = so.BoundingBox(); bs = surface.BoundingBox()
    lo = cq.Vector(min(bb.xmin, bs.xmin), min(bb.ymin, bs.ymin), min(bb.zmin, bs.zmin))
    hi = cq.Vector(max(bb.xmax, bs.xmax), max(bb.ymax, bs.ymax), max(bb.zmax, bs.zmax))
    m = max((hi - lo).Length * 0.1, 1.0)
    lo, hi = lo - cq.Vector(m, m, m), hi + cq.Vector(m, m, m)
    box = cq.Solid.makeBox(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z, lo)
    sp = BRepAlgoAPI_Splitter()
    a = TopTools_ListOfShape(); a.Append(box.wrapped)
    t = TopTools_ListOfShape(); t.Append(so.wrapped)
    for f in _face_list([surface]):
        t.Append(f.wrapped)
    sp.SetArguments(a); sp.SetTools(t); sp.SetFuzzyValue(float(tol)); sp.Build()
    if not sp.IsDone():
        raise RuntimeError("곡면으로 입체를 나누지 못했습니다")
    cells = cq.Shape.cast(sp.Shape()).Solids()
    cell = next((c for c in cells if c.isInside(at)), None)
    if cell is None:
        raise RuntimeError("고른 점이 어느 칸에도 없습니다 — 곡면과 입체 사이 칸 안의 점을 주세요")
    cb = cell.BoundingBox(); e = 1e-6 * (hi - lo).Length
    if min(cb.xmin - lo.x, cb.ymin - lo.y, cb.zmin - lo.z, hi.x - cb.xmax, hi.y - cb.ymax, hi.z - cb.zmax) < e:
        raise RuntimeError("곡면과 입체가 그 칸을 닫지 못합니다 — 곡면 경계가 입체 면에 닿게 늘여 주세요")
    inside = so.isInside(at)
    if inside:
        out, mode = so.cut(cell), "덜어 냄(Remove)"
    else:
        out, mode = so.fuse(cell).clean(), "채움(Add)"
    out = out.Solids()[0] if len(out.Solids()) == 1 else out
    dv = out.Volume() - so.Volume()
    return out, {"mode": "remove" if inside else "add", "text": f"{mode} — 부피 {dv:+.1f} mm³", "dv": float(dv)}


# ───────── 곡면 설계 화면에 끼우기 ─────────
def install(app=None):
    """곡면 설계 작업에 heal · sew 를 더한다.
    heal: inputs = 면 · 곡면 둘 이상, params {"tol": 0.1, "max_tol": 1.0}
    sew : inputs = [입체의 면 하나, 곡면의 면 하나], params {"at": [x, y, z]} — 두 참조의 전체 모양(입체 · 곡면)을 쓴다."""
    import hutia_gsd_ui as GU
    if getattr(GU, "_heal_installed", False):
        return
    GU.OPS.setdefault("heal", "힐링")
    GU.OPS.setdefault("sew", "곡면 꿰매기")
    orig_run = GU.run_op

    def run_op(app_, o):
        p = o.get("params", {}); ins = o["inputs"]
        if o["op"] == "heal":
            s, info = heal([GU.resolve(app_, r)[0] for r in ins], float(p.get("tol", 0.1)), float(p.get("max_tol", 1.0)))
            return s, heal_text(info)
        if o["op"] == "sew":
            if len(ins) != 2:
                raise RuntimeError("입체의 면 하나와 꿰맬 곡면 하나를 고르세요")
            solid = GU.resolve(app_, ins[0])[1]; surf = GU.resolve(app_, ins[1])[1]
            if not solid.Solids():
                raise RuntimeError("첫째는 입체(부품)의 면이어야 합니다")
            s, info = sew_surface(solid, surf, p["at"])
            return s, info["text"]
        return orig_run(app_, o)
    GU.run_op = run_op
    GU._heal_installed = True
