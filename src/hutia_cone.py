# 휴티아 원뿔 몸체(cone_body) — 스크류 심 · 드럼 · 컵처럼 아래/위 반지름이 다른 회전 몸통. (담당: 박철중)
# 아래 r0 → 위 r1, 높이 height, 시작 z. 속을 비우려면 bore(가운데 구멍 지름, 0=안 뚫음).
# 아래 · 위 축 토막(shaft_r · shaft_h)을 더할 수 있다(스크류 아래 축 자리). 모든 값은 파라미터 식을 받는다.
import cadquery as cq

DEFAULTS = {"z": 0.0, "height": 80.0, "r0": 20.0, "r1": 12.0, "bore": 0.0,
            "bot_r": 0.0, "bot_h": 0.0, "top_r": 0.0, "top_h": 0.0}
TAG = ("원뿔 몸체", ["원뿔 몸통", "원뿔 심", "테이퍼 몸통", "심", "몸체"],
       {"r0": "아래 반지름", "r1": "위 반지름", "height": "높이", "z": "시작 높이", "bore": "속 구멍 지름",
        "bot_r": "아래 축 반지름", "bot_h": "아래 축 길이", "top_r": "위 축 반지름", "top_h": "위 축 길이"})


def cone_tool(p):
    z, h = float(p["z"]), float(p["height"])
    if h <= 0 or p["r0"] <= 0 or p["r1"] < 0:
        raise RuntimeError("원뿔 몸체: 높이 · 아래 반지름은 0 보다 커야 합니다")
    pts = [(0, z), (p["r0"], z), (max(p["r1"], 1e-3), z + h), (0, z + h)]
    w = cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))
    if p.get("bot_r") and p.get("bot_h"):
        w = w.union(cq.Workplane("XY").workplane(offset=z - p["bot_h"]).circle(p["bot_r"]).extrude(p["bot_h"] + 0.01))
    if p.get("top_r") and p.get("top_h"):
        w = w.union(cq.Workplane("XY").workplane(offset=z + h - 0.01).circle(p["top_r"]).extrude(p["top_h"] + 0.01))
    if p.get("bore"):
        bb = w.val().BoundingBox()
        w = w.cut(cq.Workplane("XY").workplane(offset=bb.zmin - 1).circle(p["bore"] / 2).extrude(bb.zlen + 2))
    return w


def register(M):
    if "cone_body" in M.FEATURES:
        return
    M.FEATURES["cone_body"] = ("원뿔 몸체", dict(DEFAULTS), True)
    old = M._tool

    def _tool(f, p, ctx, solid):
        if f["type"] == "cone_body":
            return cone_tool(p)
        return old(f, p, ctx, solid)
    M._tool = _tool
    try:
        import hutia_tags as T
        T.DEFAULT.setdefault("cone_body", TAG)
    except Exception:
        pass
