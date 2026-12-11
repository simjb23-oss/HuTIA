# 휴티아 금형 2 — 파팅 라인 찾기 · 계단(평면 아닌) 파팅으로 코어/캐비티 나누기 (박철중)
# hutia_mold(곽두팔)의 구배 분석을 그대로 쓰고, 파팅면을 「위로 보는 면을 빼는 방향으로 끝까지 민 그림자」로 만든다.
#   parting_line(shape, pull)            위로 보는 면(캐비티 · 위 평면)과 아래로 보는 면 · 곧은 벽 사이 모서리 = 파팅 라인
#   core_cavity(shape, pull, margin)     블록 − 부품을 그림자 경계에서 나눔 → 파팅이 평면이 아니어도(계단 · 곡면) 맞물림
#   파팅 높이가 한 평면이 아닌 부품(H410 Base 처럼 바닥 · 날개 · 상자 높이가 다른 것)에 split_mold 대신 쓴다.
import cadquery as cq
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.gp import gp_Vec
import hutia_mold as HM


def _up_faces(sol, pull, min_draft):
    fa = HM.draft_analysis(sol, pull, min_draft)
    faces = sol.Faces()
    up = [faces[f["i"]] for f in fa if f["side"] == "cavity" or (f["side"] == "flat" and f["draft_min"] > 0)]
    return up, fa


def parting_line(shape, pull=(0, 0, 1), min_draft=HM.MIN_DRAFT):
    """위로 보는 면과 그 밖의 면이 만나는 모서리들(cq.Edge 목록)."""
    sol = HM._solid(shape)
    up, _ = _up_faces(sol, pull, min_draft)
    upset = [f.wrapped for f in up]
    out = []
    for e in sol.Edges():
        adj = [f for f in sol.Faces() if any(e.isSame(x) for x in f.Edges())]
        n_up = sum(1 for f in adj if any(f.wrapped.IsSame(u) for u in upset))
        if 0 < n_up < len(adj):
            out.append(e)
    return out


def core_cavity(shape, pull=(0, 0, 1), margin=15.0, min_draft=HM.MIN_DRAFT):
    """반환 {"cavity", "core", "block", "line"(파팅 라인 모서리), "up_faces"}. pull 쪽 판 = 캐비티."""
    sol = HM._solid(shape)
    bb = HM._bbox(sol)
    x0, x1, y0, y1 = bb.xmin - margin, bb.xmax + margin, bb.ymin - margin, bb.ymax + margin
    z0, z1 = bb.zmin - margin, bb.zmax + margin
    if tuple(pull) != (0, 0, 1):
        raise ValueError("core_cavity 는 지금 +Z 빼기만 됩니다(부품을 돌려 넣어 주세요)")
    blk = cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
    up, _ = _up_faces(sol, pull, min_draft)
    if not up:
        raise RuntimeError("위로 보는 면이 없어 파팅을 정할 수 없습니다")
    H = z1 - bb.zmin + 1.0
    shadow = None
    for f in up:   # 위로 보는 면을 블록 위까지 민 기둥 = 캐비티가 차지하는 곳
        pr = cq.Shape.cast(BRepPrimAPI_MakePrism(f.wrapped, gp_Vec(0, 0, H)).Shape())
        shadow = pr if shadow is None else shadow.fuse(pr)
    shadow = shadow.fuse(sol).clean()   # 부품 자신도 넣어 틈 없이(부품은 어차피 뺀다)
    cav = blk.intersect(cq.Workplane().add(shadow)).cut(cq.Workplane().add(sol))
    core = blk.cut(cq.Workplane().add(shadow))
    return {"cavity": cav, "core": core, "block": [x1 - x0, y1 - y0, z1 - z0],
            "line": parting_line(sol, pull, min_draft), "up_faces": len(up)}
