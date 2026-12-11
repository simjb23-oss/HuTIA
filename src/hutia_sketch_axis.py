# 휴티아 스케치 축선(카티아 Sketcher Axis) — 스케치에 축선을 그리면 회전(Shaft) · 그루브가 그 축을 바로 잡는다 (김춘배 2026-12-11, 곽두팔 msg_0e084d31)
# 축선은 보통 선처럼 구속(수평 · 수직 · 일치 · 거리 …)이 걸리지만, 윤곽에는 들어가지 않는다(카티아 축선과 같음) — 돌출 · 포켓 · 스윕 단면에도 안 들어간다.
# 남의 파일은 고치지 않는다: import 하면 hutia_model._apply · _tool 을 감싼다(hutia_partdesign 과 같은 방식).
#   add_axis(sk, x0, y0, x1, y1)        Sketch 에 축선을 그린다 → 선 번호
#   set_axis(sk, line, on=True)         이미 그린 선을 축선으로(또는 되돌리기)
#   axes_of(sk)                         축선 선 번호 목록
#   to_dict(sk) · from_dict(d)          저장 · 읽기(스케치 dict 에 "axes": [선 번호…] 칸을 더한다 — 모르는 칸이라 옛 Sketch.from_dict 는 무시)
#   feature_add_axis(f, x0, y0, x1, y1) 스케치 작업(feature dict)에 바로 축선 넣기 → 선 번호
#   axis_3d(sk, plane, k=0)             k 번째 축선의 3D (점, 단위 방향)
# 회전 작업의 axis 칸:
#   "V"(기본) · "auto" · "sketch"  → 스케치에 축선이 있으면 그 축(첫 축선), 없으면 예전처럼 스케치 세로(V)
#   "axis:k"                        → k 번째 축선(0부터)
#   "H"                             → 예전처럼 스케치 가로(H) — 사람이 일부러 고른 것이라 그대로 둔다
import math

import numpy as np
import cadquery as cq

import hutia_model as M
from hutia_sketch import Sketch

USE_SKETCH_AXIS = ("V", "auto", "sketch", "", None)


# ───────── 스케치 쪽 ─────────
def axes_of(sk):
    return list(getattr(sk, "axes", []) or [])


def add_axis(sk, x0, y0, x1, y1):
    """축선을 그린다. 두 점이 같으면 방향이 없으므로 거절."""
    if math.hypot(x1 - x0, y1 - y0) < 1e-9:
        raise ValueError("축선의 두 점이 같습니다")
    i = sk.line(x0, y0, x1, y1)
    sk.axes = axes_of(sk) + [i]
    return i


def set_axis(sk, line, on=True):
    if not 0 <= line < len(sk.lines):
        raise ValueError(f"선 {line} 이 없습니다")
    a = [i for i in axes_of(sk) if i != line]
    sk.axes = a + [line] if on else a
    return sk


def to_dict(sk):
    d = sk.to_dict()
    d["axes"] = axes_of(sk)
    return d


def from_dict(d, env=None):
    sk = Sketch.from_dict(d, env=env)
    sk.axes = [int(i) for i in d.get("axes", []) if 0 <= int(i) < len(sk.lines)]
    return sk


def feature_add_axis(f, x0, y0, x1, y1):
    """스케치 작업 dict(params.sk)에 축선 선을 넣는다 → 선 번호."""
    if f.get("type") != "sketch":
        raise ValueError("스케치 작업에만 축선을 넣을 수 있습니다")
    sk = from_dict(f["params"]["sk"])
    i = add_axis(sk, x0, y0, x1, y1)
    f["params"]["sk"] = to_dict(sk)
    return i


def _profile_refs(sk):
    ax = set(axes_of(sk))
    return [r for r in sk.refs() if not (r[0] == "l" and r[1] in ax)]


def _hide_axes(sk):
    """sk.curves 가 축선을 빼고 주게 한다(only 를 따로 준 곳은 그 고른 것 중에서 축선만 뺀다)."""
    if not axes_of(sk) or getattr(sk, "_axis_hidden", False):
        return sk
    base = Sketch.curves
    keep = _profile_refs(sk)
    ax = set(axes_of(sk))

    def curves(splines=False, only=None):
        if only:
            only = [r for r in only if not (r[0] == "l" and int(r[1]) in ax)] or None
        else:
            only = keep or None
        return base(sk, splines=splines, only=only)

    sk.curves = curves
    sk._axis_hidden = True
    return sk


def axis_3d(sk, plane, k=0):
    ax = axes_of(sk)
    if not ax:
        raise RuntimeError("스케치에 축선이 없습니다")
    if not 0 <= k < len(ax):
        raise RuntimeError(f"축선 {k} 번이 없습니다(축선 {len(ax)}개)")
    a, b = sk.lines[ax[k]]
    pa, pb = plane.toWorldCoords(tuple(sk.pts[a])), plane.toWorldCoords(tuple(sk.pts[b]))
    d = pb - pa
    if d.Length < 1e-9:
        raise RuntimeError("축선 길이가 0 입니다")
    return pa, d.normalized()


def _axis_choice(p, sk):
    """(쓸 축선 번호 또는 None)."""
    a = p.get("axis", "V")
    if isinstance(a, str) and a.startswith("axis:"):
        return int(a.split(":", 1)[1])
    if a in USE_SKETCH_AXIS and axes_of(sk):
        return 0
    return None


def _check_side(wires, o, d):
    """윤곽이 축 한쪽에만 있는지(축 위에 닿는 것은 괜찮다). 가로지르면 스스로 겹친 입체가 되므로 거절(카티아도 거절)."""
    o, d = np.array(o.toTuple()), np.array(d.toTuple())
    P = np.array([w.positionAt(t).toTuple() for w in wires for t in np.linspace(0, 1, 200)])
    v = P - o
    rad = v - np.outer(v @ d, d)
    r = np.linalg.norm(rad, axis=1)
    if r.max() < 1e-9:
        raise RuntimeError("윤곽이 축선 위에만 있습니다")
    ref = rad[int(np.argmax(r))] / r.max()
    s = rad @ ref
    if s.min() < -1e-6 * max(1.0, r.max()):
        raise RuntimeError("윤곽이 축선을 가로지릅니다 — 축선 한쪽에만 그려 주세요")
    return float(r.min()), float(r.max())


def revolve_tool(p, ctx):
    """스케치 축선으로 회전 도구 입체. 축선을 쓰지 않는 경우면 None."""
    if not p.get("sketch"):
        return None
    sk, plane = M._sketch_of(p["sketch"], ctx)
    k = _axis_choice(p, sk)
    if k is None:
        return None
    o, d = axis_3d(sk, plane, k)
    groups, _ = M._closed_of(p["sketch"], ctx)
    _check_side([w for g in groups for w in [g[0]] + list(g[1])], o, d)
    ang = float(p.get("angle", 360.0))
    solids = [cq.Solid.revolve(outer, inner, ang, o, o + d) for outer, inner in groups]
    ctx.setdefault("axis_used", {})[p["sketch"]] = k
    return cq.Workplane(obj=M._union_all(solids))


# ───────── hutia_model 에 끼우기 ─────────
_orig_apply = M._apply
_orig_tool = M._tool


def _apply(solid, f, ctx):
    out = _orig_apply(solid, f, ctx)
    if f["type"] == "sketch" and f["id"] in ctx["sketches"]:
        sk, plane = ctx["sketches"][f["id"]]
        raw = f["params"].get("sk", {})
        sk.axes = [int(i) for i in (raw.get("axes") or []) if 0 <= int(i) < len(sk.lines)]
        _hide_axes(sk)
    return out


def _tool(f, p, ctx, solid):
    if f["type"] == "revolve":
        t = revolve_tool(p, ctx)
        if t is not None:
            return t
    return _orig_tool(f, p, ctx, solid)


if not getattr(M, "_sketch_axis_installed", False):
    M._apply = _apply
    M._tool = _tool
    M._sketch_axis_installed = True
