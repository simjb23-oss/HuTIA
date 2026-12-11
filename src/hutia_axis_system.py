# 휴티아 좌표계(Axis System) · 평면 나선(Spiral) — 조태산 2026-12-11. 카티아 Part/GSD 의 Axis System · Spiral.
# 원본은 고치지 않는다 — import 한 줄이면 붙는다(hutia_model 의 작업 종류 「axis」 와 hutia_gsd.spiral 이 생긴다).
#
# 좌표계
#   frame(origin, x, y)            — 원점 + X 방향 + Y 방향(Y 는 X 에 수직으로 맞춘다). 오른손 좌표계.
#   frame_3pt(o, px, pxy)          — 원점 · X 축 위 점 · XY 평면 위 점.
#   frame_face(face, edge=None)    — 평평한 면(원점 = 면 가운데, Z = 면 법선), edge 를 주면 그 방향이 X.
#   rotate(fr, rx, ry, rz)         — 자기 축 기준 X → Y → Z 순서로 돌린다(도).
#   planes(fr)                     — {"XY", "YZ", "ZX"} cq.Plane. to_world · to_local 로 점을 옮긴다.
#   작업 「axis」(좌표계): params 원점 ox·oy·oz, X 방향 xx·xy·xz, Y 방향 yx·yy·yz, 돌림 rx·ry·rz, base(""=절대 · 다른 좌표계 id).
#     숫자 칸은 파라미터 식을 받는다. 다시 만들면 ctx["planes"] 에 「<id>.XY」「<id>.YZ」「<id>.ZX」 와 「<id>」(=XY) 가 생겨
#     스케치 평면 · 기준면 base 로 고를 수 있다. ctx["axes"][<id>] 에 좌표계(dict)가 남는다.
#
# 평면 나선(아르키메데스 나선, 평면 위)
#   spiral(r0, mode, r1=, turns=, pitch=, center=, normal=, xdir=, start=0, cw=False) → cq.Wire
#     mode "angle_radius"(바퀴 · 끝 반지름) · "angle_pitch"(바퀴 · 피치) · "radius_pitch"(끝 반지름 · 피치).
#     피치 = 한 바퀴에 반지름이 늘어나는 양(음수면 줄어듦). 시작각 start(도)는 xdir 에서 잰다.
import math

import numpy as np
import cadquery as cq

import hutia_model as M


def _v(a):
    return np.asarray([float(t) for t in a], float)


def _unit(a, what):
    a = _v(a); n = np.linalg.norm(a)
    if n < 1e-12:
        raise RuntimeError(f"좌표계: {what} 방향이 0 입니다")
    return a / n


def _pack(o, x, y):
    z = np.cross(x, y)
    return {"origin": tuple(o), "x": tuple(x), "y": tuple(y), "z": tuple(z)}


def frame(origin=(0, 0, 0), x=(1, 0, 0), y=(0, 1, 0)):
    o = _v(origin); x = _unit(x, "X"); y = _v(y)
    y = y - (y @ x) * x
    if np.linalg.norm(y) < 1e-9 * max(1.0, np.linalg.norm(_v(origin))):
        raise RuntimeError("좌표계: X 와 Y 방향이 나란합니다 — 다른 Y 방향을 주세요")
    return _pack(o, x, y / np.linalg.norm(y))


def frame_3pt(o, px, pxy):
    o = _v(o)
    return frame(o, _v(px) - o, _v(pxy) - o)


def frame_face(face, edge=None):
    import hutia_gsd as G
    o, n = G.plane_of(face)
    n = _unit(n, "Z")
    if edge is not None:
        a, b = _v(edge.startPoint().toTuple()), _v(edge.endPoint().toTuple())
        x = b - a
    else:
        x = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    x = x - (x @ n) * n
    if np.linalg.norm(x) < 1e-9:
        raise RuntimeError("좌표계: 모서리가 면에 수직입니다 — 면 위에 놓인 모서리를 고르세요")
    x /= np.linalg.norm(x)
    return _pack(_v(o), x, np.cross(n, x))


def _rot(k, v, deg):
    th = math.radians(deg)
    return v * math.cos(th) + np.cross(k, v) * math.sin(th) + k * (k @ v) * (1 - math.cos(th))


def rotate(fr, rx=0.0, ry=0.0, rz=0.0):
    x, y, z = _v(fr["x"]), _v(fr["y"]), _v(fr["z"])
    for i, a in ((0, rx), (1, ry), (2, rz)):
        if a:
            k = (x, y, z)[i]
            x, y, z = _rot(k, x, a), _rot(k, y, a), _rot(k, z, a)
    return _pack(_v(fr["origin"]), x, y)


def to_world(fr, p):
    p = _v(p)
    return tuple(_v(fr["origin"]) + p[0] * _v(fr["x"]) + p[1] * _v(fr["y"]) + p[2] * _v(fr["z"]))


def to_local(fr, p):
    d = _v(p) - _v(fr["origin"])
    return tuple(float(d @ _v(fr[k])) for k in ("x", "y", "z"))


def planes(fr):
    V = lambda k: cq.Vector(*fr[k])  # noqa: E731
    o = cq.Vector(*fr["origin"])
    return {"XY": cq.Plane(o, V("x"), V("z")), "YZ": cq.Plane(o, V("y"), V("x")), "ZX": cq.Plane(o, V("z"), V("y"))}


def axis_edges(fr, length=30.0):
    """화면에 그릴 X · Y · Z 축 선(빨 · 초 · 파 순서)."""
    o = cq.Vector(*fr["origin"])
    return [cq.Edge.makeLine(o, o + cq.Vector(*fr[k]) * float(length)) for k in ("x", "y", "z")]


# ───────── 작업 「axis」 ─────────
_DEF = {"ox": 0.0, "oy": 0.0, "oz": 0.0, "xx": 1.0, "xy": 0.0, "xz": 0.0, "yx": 0.0, "yy": 1.0, "yz": 0.0,
        "rx": 0.0, "ry": 0.0, "rz": 0.0, "base": ""}


def feature_frame(p, ctx):
    """작업 치수(풀린 값) → 좌표계. base 가 다른 좌표계 id 면 그 좌표계 안의 값으로 본다."""
    fr = frame((p["ox"], p["oy"], p["oz"]), (p["xx"], p["xy"], p["xz"]), (p["yx"], p["yy"], p["yz"]))
    fr = rotate(fr, p.get("rx", 0.0), p.get("ry", 0.0), p.get("rz", 0.0))
    base = p.get("base") or ""
    if base:
        b = ctx.get("axes", {}).get(base)
        if b is None:
            raise RuntimeError(f"좌표계: 기준 좌표계를 찾지 못했습니다: {base}")
        Bo = _v(b["origin"]); R = np.array([b["x"], b["y"], b["z"]]).T
        fr = _pack(Bo + R @ _v(fr["origin"]), R @ _v(fr["x"]), R @ _v(fr["y"]))
    return fr


def _register(fid, fr, ctx):
    ctx.setdefault("axes", {})[fid] = fr
    pl = planes(fr)
    for k, v in pl.items():
        ctx["planes"][f"{fid}.{k}"] = v
    ctx["planes"][fid] = pl["XY"]


_orig_apply = M._apply


def _apply(solid, f, ctx):
    if f["type"] == "axis":
        _register(f["id"], feature_frame(M.resolved_params(f, ctx["env"]), ctx), ctx)
        return solid, None
    return _orig_apply(solid, f, ctx)


if "axis" not in M.FEATURES:
    M.FEATURES["axis"] = ("좌표계", dict(_DEF), None)
    M._apply = _apply


def _patch_partdesign():
    """hutia_partdesign.sketch_plane 은 기준면만 따로 계산한다 — 좌표계 평면(<id>.XY 등)도 찾게 감싼다."""
    try:
        import hutia_partdesign as PD
    except Exception:
        return
    if getattr(PD.sketch_plane, "_axis", False):
        return
    orig = PD.sketch_plane

    def sketch_plane(part, fid, solid, env=None):
        ref = next(g for g in part["features"] if g["id"] == fid)["params"].get("plane", "")
        if isinstance(ref, str) and ref.split(".")[0] in {g["id"] for g in part["features"] if g["type"] == "axis"}:
            ctx = {"env": env or {}, "planes": {}, "axes": {}}
            for g in part["features"]:
                if g["id"] == fid:
                    break
                if g.get("suppressed"):
                    continue
                try:
                    if g["type"] == "axis":
                        _register(g["id"], feature_frame(M.resolved_params(g, ctx["env"]), ctx), ctx)
                    elif g["type"] == "datum":
                        ctx["planes"][g["id"]] = M._datum(M.resolved_params(g, ctx["env"]), ctx, solid)
                except Exception:
                    pass
            return M.get_plane(ref, ctx, solid)
        return orig(part, fid, solid, env)
    sketch_plane._axis = True
    PD.sketch_plane = sketch_plane


_patch_partdesign()


# ───────── 평면 나선 ─────────
def spiral_params(r0, mode, r1=None, turns=None, pitch=None):
    """세 방식 → (시작 반지름, 끝 반지름, 바퀴 수)."""
    r0 = float(r0)
    if r0 < 0:
        raise RuntimeError("평면 나선: 시작 반지름은 0 이상이어야 합니다")
    if mode == "angle_radius":
        r1, turns = float(r1), float(turns)
    elif mode == "angle_pitch":
        turns = float(turns); r1 = r0 + float(pitch) * turns
    elif mode == "radius_pitch":
        r1, pitch = float(r1), float(pitch)
        if abs(pitch) < 1e-12 or (r1 - r0) * pitch <= 0:
            raise RuntimeError("평면 나선: 피치 부호가 시작 → 끝 반지름 방향과 맞지 않습니다")
        turns = (r1 - r0) / pitch
    else:
        raise RuntimeError(f"평면 나선: 모르는 방식입니다: {mode}")
    if turns <= 0:
        raise RuntimeError("평면 나선: 바퀴 수는 0 보다 커야 합니다")
    if r1 < 0:
        raise RuntimeError("평면 나선: 끝 반지름이 0 보다 작아집니다 — 피치나 바퀴 수를 줄이세요")
    if max(r0, r1) < 1e-9:
        raise RuntimeError("평면 나선: 반지름이 모두 0 입니다")
    return r0, r1, turns


def spiral_points(r0, r1, turns, center=(0, 0, 0), normal=(0, 0, 1), xdir=(1, 0, 0), start=0.0, cw=False, per_turn=36):
    n = _unit(normal, "법선"); x = _v(xdir); x = x - (x @ n) * n
    if np.linalg.norm(x) < 1e-9:
        x = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0]); x = x - (x @ n) * n
    x /= np.linalg.norm(x); y = np.cross(n, x)
    m = max(8, int(math.ceil(per_turn * turns)) + 1)
    t = np.linspace(0.0, 1.0, m)
    th = math.radians(float(start)) + (-1 if cw else 1) * 2 * math.pi * turns * t
    r = r0 + (r1 - r0) * t
    c = _v(center)
    return [tuple(c + ri * (math.cos(a) * x + math.sin(a) * y)) for ri, a in zip(r, th)]


def spiral(r0, mode="angle_radius", r1=None, turns=None, pitch=None, center=(0, 0, 0), normal=(0, 0, 1),
           xdir=(1, 0, 0), start=0.0, cw=False, per_turn=36):
    r0, r1, turns = spiral_params(r0, mode, r1, turns, pitch)
    P = spiral_points(r0, r1, turns, center, normal, xdir, start, cw, per_turn)
    if r0 < 1e-9:   # 가운데에서 시작하면 첫 두 점이 너무 붙어 스플라인이 꼬인다 — 첫 점 다음 점을 하나 건너뛴다
        P = [P[0]] + P[2:]
    return cq.Wire.assembleEdges([cq.Edge.makeSpline([cq.Vector(*p) for p in P])])


try:
    import hutia_gsd as _G
    if not hasattr(_G, "spiral"):
        _G.spiral = spiral
except Exception:
    pass
