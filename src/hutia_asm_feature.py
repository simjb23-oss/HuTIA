# 휴티아 조립 피처(Assembly Feature) — 주철민 2026-12-11 (곽두팔 「기능 채우기」 주철민 ③)
#   조립 상태(조립 좌표)에서 구멍 · 포켓 하나를 정하면 그 도구가 지나가는 부품 여럿을 한 번에 판다.
#   문서 doc["asm_features"] = [{id, name, kind "hole"|"pocket", origin[x,y,z], dir[x,y,z], xdir, d, depth, pts[[u,v]…], parts[이름…], suppressed}]
#     parts 가 비었으면 도구가 닿는 부품 모두. depth 빈칸 = 끝까지(관통).
#   부품마다 트리에 「<이름> (조립)」 작업(종류 asmcut, 빼기)이 생긴다 — 부품 자기 좌표로 바꾼 도구라 부품만 따로 다시 만들어도 구멍이 있다.
#   rebuild_doc 이 부품 자리(조립 구속)가 바뀐 것을 보면 부품 작업을 새 자리에 맞춰 한 번 더 만든다 — 부품이 움직여도 구멍은 조립 자리를 따른다.
# 붙이기: hutia_model 다음에 `import hutia_asm_feature` 한 줄. 네트워크 · 파일 쓰기 없음.
import copy
import math

import cadquery as cq
from OCP.BRepExtrema import BRepExtrema_DistShapeShape

import hutia_model as M

THRU = 10000.0
KIND_NAMES = {"hole": "조립 구멍", "pocket": "조립 포켓"}
_DEF_CUT = {"src": "", "kind": "hole", "o": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0], "xdir": [1.0, 0.0, 0.0],
            "d": 5.0, "depth": "", "pts": []}
TAG = ("조립 피처", ["조립 구멍", "조립 포켓", "같이 뚫기"], {"d": "지름", "depth": "깊이"})


def _unit(v):
    L = math.sqrt(sum(float(c) ** 2 for c in v)) or 1.0
    return [float(c) / L for c in v]


def _xdir(dirv, xdir=None):
    d = _unit(dirv)
    x = _unit(xdir) if xdir else ([1.0, 0.0, 0.0] if abs(d[0]) < 0.9 else [0.0, 1.0, 0.0])
    k = sum(a * b for a, b in zip(x, d))
    return _unit([a - k * b for a, b in zip(x, d)])


def tool(kind, o, dirv, xdir=None, d=5.0, depth=None, pts=None):
    """도구 입체(cq.Solid): o 에서 dir 쪽으로 depth(없으면 관통)."""
    dn = _unit(dirv); h = THRU if depth in ("", None) else float(depth)
    if h <= 0:
        raise RuntimeError("깊이는 0 보다 커야 합니다")
    o = cq.Vector(*map(float, o)); D = cq.Vector(*dn)
    if kind == "hole":
        if float(d) <= 0:
            raise RuntimeError("구멍 지름은 0 보다 커야 합니다")
        return cq.Solid.makeCylinder(float(d) / 2, h, o, D)
    if kind == "pocket":
        if not pts or len(pts) < 3:
            raise RuntimeError("포켓은 꼭짓점이 3개 이상 있어야 합니다")
        X = cq.Vector(*_xdir(dn, xdir)); Y = D.cross(X)
        ring = [o + X * float(u) + Y * float(v) for u, v in pts]
        w = cq.Wire.makePolygon(ring + [ring[0]])
        return cq.Solid.extrudeLinear(cq.Face.makeFromWires(w), D * h)
    raise RuntimeError(f"모르는 조립 피처: {kind}")


def _resolve(v, env):
    return float(M.resolve(v, env)) if v not in ("", None) else None


def world_tool(af, env=None):
    env = env or {}
    return tool(af.get("kind", "hole"), [_resolve(c, env) for c in af["origin"]], [_resolve(c, env) for c in af["dir"]],
                af.get("xdir"), _resolve(af.get("d", 5.0), env) or 0.0, _resolve(af.get("depth", ""), env),
                [[_resolve(u, env), _resolve(v, env)] for u, v in (af.get("pts") or [])])


# ───────── 만들기 · 고치기 ─────────
def _new_id(doc):
    used = {a["id"] for a in doc.get("asm_features", [])}
    i = 1
    while f"af{i}" in used:
        i += 1
    return f"af{i}"


def add(doc, kind, origin, direction=(0, 0, -1), d=5.0, depth="", parts=None, pts=None, xdir=None, name=None):
    """조립 피처 하나를 더한다(만든 dict). 다음 rebuild_doc 때 부품에 들어간다."""
    if kind not in KIND_NAMES:
        raise ValueError(f"kind 는 {list(KIND_NAMES)}")
    lst = doc.setdefault("asm_features", [])
    n = sum(1 for a in lst if a.get("kind") == kind) + 1
    af = {"id": _new_id(doc), "name": name or f"{KIND_NAMES[kind]}.{n}", "kind": kind, "origin": list(origin),
          "dir": list(direction), "xdir": list(xdir) if xdir else None, "d": d, "depth": depth,
          "pts": [list(p) for p in (pts or [])], "parts": list(parts or []), "suppressed": False}
    lst.append(af)
    return af


def add_hole(doc, origin, direction=(0, 0, -1), d=5.0, depth="", parts=None, name=None):
    return add(doc, "hole", origin, direction, d=d, depth=depth, parts=parts, name=name)


def add_pocket(doc, origin, pts, direction=(0, 0, -1), depth="", parts=None, xdir=None, name=None):
    return add(doc, "pocket", origin, direction, depth=depth, parts=parts, pts=pts, xdir=xdir, name=name)


def remove(doc, af_id):
    doc["asm_features"] = [a for a in doc.get("asm_features", []) if a["id"] != af_id]


def _local_spec(pl, af, env):
    """조립 좌표 도구 → 부품 자기 좌표 칸(o · dir · xdir)."""
    R = M.rot_matrix(pl)
    inv = lambda v: [sum(R[k][i] * v[k] for k in range(3)) for i in range(3)]   # Rᵀ·v
    o = M.to_local(pl, [_resolve(c, env) for c in af["origin"]])
    dn = _unit([_resolve(c, env) for c in af["dir"]])
    x = _xdir(dn, af.get("xdir"))
    r6 = lambda v: [round(c, 9) for c in v]
    return {"src": af["id"], "kind": af.get("kind", "hole"), "o": r6(o), "dir": r6(inv(dn)), "xdir": r6(inv(x)),
            "d": af.get("d", 5.0), "depth": af.get("depth", ""), "pts": copy.deepcopy(af.get("pts") or [])}


def _touches(a, b):
    ba, bb = a.BoundingBox(), b.BoundingBox()
    if ba.xmax < bb.xmin or bb.xmax < ba.xmin or ba.ymax < bb.ymin or bb.ymax < ba.ymin or ba.zmax < bb.zmin or bb.zmax < ba.zmin:
        return False
    m = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped); m.Perform()
    return m.IsDone() and m.Value() < 1e-4


def hit_parts(doc, built, af, env=None):
    """도구가 닿는 부품 이름들(이미 뚫린 부품도 구멍 벽이 닿아 들어간다)."""
    t = world_tool(af, env)
    out = []
    for p, b in zip(doc["parts"], built):
        if b[0] is None or p.get("hidden"):
            continue
        if _touches(M.placed(p, b[0]).val(), t):
            out.append(p["name"])
    return out


def sync(doc, built, env=None):
    """조립 피처 → 부품마다 asmcut 작업을 맞춘다. 바뀐 부품이 있으면 True."""
    env = env or {}
    want = {}   # 부품 이름 → [spec…]
    for af in doc.get("asm_features", []):
        if af.get("suppressed"):
            continue
        try:
            names = af.get("parts") or hit_parts(doc, built, af, env)
            af.pop("_err", None)
        except Exception as e:   # 도구를 못 만듦(지름 0 등) — 그 피처만 건너뛰고 까닭을 남긴다
            af["_err"] = str(e); names = []
        for p in doc["parts"]:
            if p["name"] in names:
                want.setdefault(p["name"], []).append((af, _local_spec(p["placement"], af, env)))
    changed = False
    for p in doc["parts"]:
        have = [f for f in p["features"] if f["type"] == "asmcut"]
        specs = want.get(p["name"], [])
        ids = {af["id"] for af, _ in specs}
        for f in have:
            if f["params"].get("src") not in ids:
                p["features"].remove(f); changed = True
        for af, spec in specs:
            f = next((g for g in p["features"] if g["type"] == "asmcut" and g["params"].get("src") == af["id"]), None)
            if f is None:
                f = M.new_feature(p, "asmcut", **spec); f["op"] = "cut"; f["name"] = f"{af['name']} (조립)"; changed = True
            elif any(f["params"].get(k) != v for k, v in spec.items()) or f["name"] != f"{af['name']} (조립)":
                f["params"].update(spec); f["name"] = f"{af['name']} (조립)"; changed = True
    return changed


def report(doc):
    """[(조립 피처 이름, 뚫린 부품 이름들)]."""
    out = []
    for af in doc.get("asm_features", []):
        names = [p["name"] for p in doc["parts"] if any(f["type"] == "asmcut" and f["params"].get("src") == af["id"] for f in p["features"])]
        out.append((af["name"], names))
    return out


# ───────── hutia_model 에 끼우기 ─────────
def _tool_local(p):
    return cq.Workplane(obj=tool(p.get("kind", "hole"), p["o"], p["dir"], p.get("xdir"), p.get("d", 5.0), p.get("depth", ""),
                                 p.get("pts")))


def install():
    if "asmcut" in M.FEATURES:
        return
    M.FEATURES["asmcut"] = ("조립 피처", copy.deepcopy(_DEF_CUT), True)
    old_tool = M._tool

    def _tool(f, p, ctx, solid):
        if f["type"] == "asmcut":
            return _tool_local(p)
        return old_tool(f, p, ctx, solid)
    M._tool = _tool
    old_rebuild = M.rebuild_doc

    def rebuild_doc(doc):
        out = old_rebuild(doc)
        if not doc.get("asm_features") and not any(f["type"] == "asmcut" for p in doc["parts"] for f in p["features"]):
            return out
        for _ in range(3):   # 작업을 맞추고 다시 만든다 — 그 사이 자리가 바뀌면 한 번 더(구멍이 조립 자리를 따른다)
            if not sync(doc, out[0], out[1]):
                break
            out = old_rebuild(doc)
        return out
    rebuild_doc._asm_feature = True
    M.rebuild_doc = rebuild_doc
    try:
        import hutia_tags as T
        T.DEFAULT.setdefault("asmcut", TAG)
    except Exception:
        pass


install()
