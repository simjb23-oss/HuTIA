# 휴티아 도면 보강 2(김호철 2026-12-11) — 카티아 Drafting 의 Offset Section View · Diameter/Radius/Angle Dimension · 공차 표기.
# hutia_drafting 끝(hutia_drafting_assoc import 뒤)에 import 한 줄로 붙는다. geometry · _render(DR) 와 dim_value · dim_label · draw_item(DM) 을 감싼다.
#
#   계단 단면(Offset Section)   add_offset_section(dw, doc, pts, pos=None, parent=None, label=None)
#       pts = 부모 뷰 2D(실물 mm) 꺾은선 3점 이상. 첫 마디 방향이 자르는 방향, 꺾은 마디(jog)는 자르는 방향을 따라 앞으로만 간다.
#       v["path"] 에 꺾은선을 두고, 보는 쪽(+dir)에서 꺾은선 앞을 덜어 낸 입체를 투영한다. 자르는 마디(첫 마디와 나란한 것)마다 빗금.
#       부모 뷰에는 꺾은 자른 선(일점쇄선 · 끝 · 꺾인 곳 굵게) · 화살표 · 이름을 그린다. 깨진 뷰 · 부분 단면은 같이 쓰지 않는다.
#   지름 · 반지름 · 각도 치수   add_diameter / add_radius(dw, doc, c, p, view=None, tol=None) · add_angle(dw, doc, c, p, q, r, view=None, tol=None)
#       점은 종이 mm. 지름 · 반지름: c = 원 가운데, p = 둘레 위 점(글이 놓일 쪽). 각도: c = 꼭짓점, p · q = 두 변 위 점, r = 호 반지름(종이 mm).
#       pick_circle(dw, doc, vid, x, y) = 누른 자리 가까운 원(뷰 방향과 축이 나란한 3D 원 모서리) → (가운데 종이 점, 종이 반지름, 실물 반지름).
#   공차 표기   치수의 tol 에 ① 「±0.1」 「+0.1/-0.05」 같은 글 ② 끼워맞춤 「H7」 「h8」(값으로 자동: 「Ø20 H7 (+0.021/0)」)
#       ③ {"pm": 0.1} · {"up": 0.1, "lo": -0.05} · {"fit": "H7"} 를 준다. 직선 치수도 같다. set_prefix(dw, gid, "Ø") 로 옆에서 본 지름 표시.
import math
import re

import cadquery as cq

import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drawing as D
import hutia_drawing_auto as DA

THIN = 0.18
DIM_KINDS = ("dia", "rad", "ang")
FIT_RE = re.compile(r"^\s*([A-Za-z]{1,2})(\d{1,2})\s*$")


class DraftError(DR.DraftError):
    pass


# ───────── 계단 단면 ─────────
def _unit2(a, b):
    L = math.hypot(a, b)
    return (a / L, b / L) if L > 1e-12 else (0.0, 0.0)


def _path_frame(par, pts):
    """꺾은선 → (자르는 방향 2D t, 보는 쪽 2D n, 3D d_s, 3D t)."""
    t2 = _unit2(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    t3 = DR._unit(DR._add(DR.to3d(par, *pts[1]), DR._neg(DR.to3d(par, *pts[0]))))
    d_s = DR._cross(t3, par["dir"])
    n2 = DR.to2d(par, d_s); n2 = _unit2(*n2)
    return t2, n2, d_s, t3


def _check_path(pts):
    if len(pts) < 3:
        raise DraftError("계단 단면은 점이 셋 이상이어야 합니다(곧은 단면은 [단면도])")
    for a, b in zip(pts, pts[1:]):
        if math.dist(a, b) < 1e-6:
            raise DraftError("꺾은선에 같은 점이 겹쳤습니다")
    t = _unit2(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    s = [p[0] * t[0] + p[1] * t[1] for p in pts]
    if any(s[i + 1] < s[i] - 1e-6 for i in range(len(s) - 1)):
        raise DraftError("꺾은선이 자르는 방향 뒤로 돌아갑니다 — 첫 마디 방향으로만 나아가게 그리세요")


def cut_segments(v):
    """자르는 마디(첫 마디와 나란한 것)의 (시작, 끝) 2D 점 — 빗금 · 굵은 표시용."""
    pts = v["path"]; t = _unit2(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    out = []
    for a, b in zip(pts, pts[1:]):
        u = _unit2(b[0] - a[0], b[1] - a[1])
        if abs(u[0] * t[1] - u[1] * t[0]) < 0.02:
            out.append((a, b))
    return out


def add_offset_section(dw, doc, pts, pos=None, parent=None, label=None):
    """Offset Section View — 활성 뷰에서 꺾은선(3점 이상)을 찍고 놓을 자리를 누른다."""
    par = DR._parent(dw, parent)
    if par["type"] in ("section", "detail"):
        raise DraftError("계단 단면은 정면도 · 투상도 · 보조 투상도에서 자릅니다")
    pts = [[float(p[0]), float(p[1])] for p in pts]
    _check_path(pts)
    t2, n2, d_s, t3 = _path_frame(par, pts)
    solid, _ = DR.solid_of(doc, dw)
    bb = solid.val().BoundingBox()
    p0 = DR._add(DR.to3d(par, *pts[0]), DR._mul(par["dir"], DR._dot((bb.center.x, bb.center.y, bb.center.z), par["dir"])))
    lab = label or DR._next_label(dw)
    v = {"id": DR._uniq(dw, f"Section view {lab}-{lab}"), "type": "section", "label": lab, "dir": d_s, "xdir": t3, "p0": p0,
         "cut": [pts[0], pts[1]], "path": pts, "pframe": {"dir": list(par["dir"]), "xdir": list(par["xdir"])},
         "pos": [0.0, 0.0], "parent": par["id"]}
    DR.sheet(dw)["views"].append(v)
    try:
        DR.geometry(dw, doc, v)
    except Exception:
        DR.sheet(dw)["views"].remove(v); raise
    v["pos"] = [float(c) for c in (pos or DR._free_pos(dw, doc, v, DR._beside_front(dw, doc, v)))]
    dw["steps"].append("Offset Section View")
    return v


def _removed_prism(dw, doc, v):
    """꺾은선 앞(보는 쪽) 전체를 덮는 기둥 — 이것을 빼면 계단 단면 입체."""
    par = v["pframe"]          # 부모 뷰 방향(렌더 중 parent 를 잠시 떼어도 되게 뷰에 적어 둠)
    solid, _ = DR.solid_of(doc, dw)
    bb = solid.val().BoundingBox()
    L = 2 * max(bb.xlen, bb.ylen, bb.zlen) + 40
    pts = v["path"]; t2, n2, _, _ = _path_frame(par, pts)
    a = (pts[0][0] - t2[0] * L, pts[0][1] - t2[1] * L); b = (pts[-1][0] + t2[0] * L, pts[-1][1] + t2[1] * L)
    poly = [a] + [tuple(p) for p in pts] + [b, (b[0] + n2[0] * L, b[1] + n2[1] * L), (a[0] + n2[0] * L, a[1] + n2[1] * L)]
    dc = DR._dot((bb.center.x, bb.center.y, bb.center.z), par["dir"])
    base = [cq.Vector(*DR._add(DR.to3d(par, *p), DR._mul(par["dir"], dc - L))) for p in poly]
    face = cq.Face.makeFromWires(cq.Wire.makePolygon(base, close=True))
    return cq.Solid.extrudeLinear(face, cq.Vector(*DR._mul(par["dir"], 2 * L)))


def geometry(dw, doc, v):
    if not v.get("path") or v["type"] != "section":
        return _o_geometry(dw, doc, v)
    solid, sk = DR.solid_of(doc, dw)
    par = v["pframe"]
    g_key = DR._key("plus", sk, {k: v[k] for k in v if k not in ("pos", "name", "parent")})
    if g_key in DR._CACHE:
        return DR._CACHE[g_key]
    kept = solid.cut(cq.Workplane().add(_removed_prism(dw, doc, v)))
    if not kept.vals() or kept.val().Volume() < 1e-6:
        raise DraftError("꺾은선이 부품을 지나지 않습니다")
    if kept.val().Volume() > solid.val().Volume() - 1e-6:
        raise DraftError("꺾은선 앞쪽에 덜어 낼 부품이 없습니다")
    poly = D.needs_poly(kept.val().wrapped)
    out = {"vis": D.project_both(kept.val().wrapped, v["dir"], v["xdir"], poly)[0], "hid": [], "loops": [], "shape": kept}
    jogs = []   # 꺾인 마디(자르는 방향과 직각) 자리의 세로선은 그리지 않는다(카티아 계단 단면처럼 꺾인 자리는 선 없음)
    cuts = cut_segments(v)
    for a, b in zip(v["path"], v["path"][1:]):
        if (a, b) not in cuts:
            sa, sb = DR._dot(DR.to3d(par, *a), v["xdir"]), DR._dot(DR.to3d(par, *b), v["xdir"])
            if abs(sa - sb) < 1e-6:
                jogs.append(sa)
    if jogs:
        out["vis"] = [l for l in out["vis"] if not any(all(abs(x - s) < 1e-4 for x, _ in l) for s in jogs)]
    seen = []
    for a, _b in cuts:
        p3 = DR.to3d(par, *a)
        off = DR._dot(p3, v["dir"])
        if any(abs(off - o) < 1e-6 for o in seen):
            continue
        seen.append(off)
        out["loops"] += DM.loops_on(kept.val(), p3, v["dir"], v)
    out["bounds"] = D._bounds(out["vis"]) if out["vis"] else (0, 0, 1, 1)
    out["cuts"] = len(seen)
    DR._CACHE[g_key] = out
    return out


def _render(dw, doc):
    S = DR.sheet(dw)
    held = [(v, v.pop("parent")) for v in S["views"] if v.get("path") and "parent" in v]   # 원래 곧은 자른 선은 안 그리게
    try:
        sh = _o_render(dw, doc)
    finally:
        for v, p in held:
            v["parent"] = p
    n = 0
    for v, pid in held:
        try:
            par = DR.view(dw, pid)
        except DR.DraftError:
            continue
        _draw_path_mark(sh, dw, doc, par, v); n += 1
    sh.meta["offset_sections"] = n
    return sh


def _draw_path_mark(sh, dw, doc, par, v):
    Pp = DR.P(dw, doc, par); sp = DR.vscale(dw, par)
    pts = v["path"]; t2, _, _, _ = _path_frame(par, pts)
    ext = 6 / sp
    a = (pts[0][0] - t2[0] * ext, pts[0][1] - t2[1] * ext); b = (pts[-1][0] + t2[0] * ext, pts[-1][1] + t2[1] * ext)
    full = [a] + [tuple(p) for p in pts] + [b]
    pp = [Pp(*p) for p in full]
    sh.line(pp, 0.25, "-.", DR.RED, "CENTER")
    for k in range(1, len(pts) - 1):   # 꺾인 곳 굵게(양쪽 2 mm)
        c = pp[k + 1]
        for o in (pp[k], pp[k + 2]):
            L = math.dist(c, o) or 1.0
            sh.line([c, (c[0] + (o[0] - c[0]) / L * 2.5, c[1] + (o[1] - c[1]) / L * 2.5)], 0.6, layer="CENTER")
    look = DR.to2d(par, DR._neg(v["dir"])); Ll = math.hypot(*look) or 1.0; look = (look[0] / Ll, look[1] / Ll)
    for e, o, sg in ((pp[0], pp[1], -1), (pp[-1], pp[-2], 1)):
        u = _unit2(e[0] - o[0], e[1] - o[1])
        sh.line([(e[0] - u[0] * 3, e[1] - u[1] * 3), e], 0.6, layer="CENTER")
        q = (e[0] + look[0] * 6, e[1] + look[1] * 6)
        sh.line([e, q], 0.35, layer="CENTER"); sh.arrow(q, e, 2.4, "black")
        sh.text(q[0] + u[0] * 2, q[1] + u[1] * 2, v["label"], 4.0, "left" if u[0] >= 0 else "right", "center")


# ───────── 공차 표기 ─────────
def _sg(x):
    if not x:
        return "0"
    s = f"{abs(x):.3f}".rstrip("0").rstrip(".")
    return ("+" if x > 0 else "-") + s


def fit_dev(d, code):
    """끼워맞춤 편차(위, 아래) mm — H7(구멍) · h8(축)만 표에서 값을 낸다. 모르는 기호는 None."""
    if code == "H7":
        return DA.fit(d, "H7")
    if code == "h8":
        return DA.fit(d, "h8")
    return None


def tol_label(value, tol):
    """치수 값 옆에 붙는 공차 글."""
    if tol in (None, "", {}):
        return ""
    if isinstance(tol, dict):
        if "fit" in tol:
            tol = tol["fit"]
        elif "pm" in tol:
            return f"±{D._n(float(tol['pm']))}"
        elif "up" in tol or "lo" in tol:
            return f"{_sg(float(tol.get('up', 0)))}/{_sg(float(tol.get('lo', 0)))}"
        else:
            return ""
    s = str(tol).strip()
    m = FIT_RE.match(s)
    if m:
        dev = fit_dev(value or 0.0, s)
        return s if dev is None else f"{s} ({_sg(dev[0])}/{_sg(dev[1])})"
    return s


def dim_value(dw, doc, it):
    k = it.get("dkind")
    if k not in DIM_KINDS:
        return _o_dim_value(dw, doc, it)
    c, p = DM.abs_pt(dw, it, "c"), DM.abs_pt(dw, it, "p")
    if k == "ang":
        q = DM.abs_pt(dw, it, "q")
        a1 = math.atan2(p[1] - c[1], p[0] - c[0]); a2 = math.atan2(q[1] - c[1], q[0] - c[0])
        d = abs(math.degrees(a2 - a1)) % 360
        return min(d, 360 - d)
    if it.get("view") and doc is not None:
        v = DR.view(dw, it["view"])
        a, b = DR.paper_to_view(dw, doc, v, *c), DR.paper_to_view(dw, doc, v, *p)
        r = math.dist(a, b)
    else:
        r = math.dist(c, p) / (DR.sheet(dw)["scale"] or 1.0)
    return 2 * r if k == "dia" else r


def dim_label(it):
    if it.get("text"):
        return str(it["text"])
    k = it.get("dkind"); val = it.get("value", 0.0)
    head = {"dia": "Ø", "rad": "R"}.get(k, it.get("prefix") or "")
    body = (f"{val:.1f}".rstrip("0").rstrip(".") + "°") if k == "ang" else D._n(val)
    t = tol_label(val, it.get("tol"))
    return head + body + (f" {t}" if t else "")


# ───────── 지름 · 반지름 · 각도 치수 ─────────
def _new(dw, doc, it):
    DM._add(dw, it)
    it["value"] = dim_value(dw, doc, it)
    return it


def add_diameter(dw, doc, c, p, view=None, tol=None):
    if math.dist(c, p) < 1e-6:
        raise DraftError("지름 치수: 가운데와 둘레 점이 같습니다")
    return _new(dw, doc, {"kind": "dim", "dkind": "dia", "view": view, "c": DM._rel(dw, view, c), "p": DM._rel(dw, view, p),
                          "off": 0.0, "text": None, "tol": tol})


def add_radius(dw, doc, c, p, view=None, tol=None):
    if math.dist(c, p) < 1e-6:
        raise DraftError("반지름 치수: 가운데와 둘레 점이 같습니다")
    return _new(dw, doc, {"kind": "dim", "dkind": "rad", "view": view, "c": DM._rel(dw, view, c), "p": DM._rel(dw, view, p),
                          "off": 0.0, "text": None, "tol": tol})


def add_angle(dw, doc, c, p, q, r=None, view=None, tol=None):
    if math.dist(c, p) < 1e-6 or math.dist(c, q) < 1e-6:
        raise DraftError("각도 치수: 꼭짓점과 변 위 점이 같습니다")
    a1 = math.atan2(p[1] - c[1], p[0] - c[0]); a2 = math.atan2(q[1] - c[1], q[0] - c[0])
    if abs(math.sin(a2 - a1)) < 1e-6:
        raise DraftError("각도 치수: 두 변이 한 줄입니다")
    r = float(r or 0.6 * min(math.dist(c, p), math.dist(c, q)))
    return _new(dw, doc, {"kind": "dim", "dkind": "ang", "view": view, "c": DM._rel(dw, view, c), "p": DM._rel(dw, view, p),
                          "q": DM._rel(dw, view, q), "off": r, "text": None, "tol": tol})


def set_prefix(dw, gid, prefix):
    """직선 치수 앞 기호(예: 옆에서 본 지름 「Ø」). None 이면 뺌."""
    it = DM.item(dw, gid)
    if it.get("kind") != "dim" or it.get("dkind") in DIM_KINDS:
        raise DraftError("직선 치수에만 앞 기호를 붙입니다")
    it["prefix"] = prefix or None
    return it


def pick_circle(dw, doc, vid, x, y, tol=3.0):
    """뷰 vid 에서 종이 (x, y) 가까운 원(축이 뷰 방향과 나란한 3D 원 · 호) → (가운데 종이, 종이 반지름, 실물 반지름) 또는 None."""
    v = DR.view(dw, vid)
    solid, _ = DR.solid_of(doc, dw)
    Pv = DR.P(dw, doc, v); s = DR.vscale(dw, v)
    best = None
    for e in solid.val().Edges():
        if e.geomType() != "CIRCLE":
            continue
        circ = e._geomAdaptor().Circle(); ax = circ.Axis().Direction(); ce = circ.Location()
        if abs(abs(DR._dot((ax.X(), ax.Y(), ax.Z()), v["dir"])) - 1) > 1e-3:
            continue
        c = Pv(*DR.to2d(v, (ce.X(), ce.Y(), ce.Z()))); rp = circ.Radius() * s
        d = abs(math.dist(c, (x, y)) - rp)
        if d <= tol and (best is None or d < best[0]):
            best = (d, c, rp, circ.Radius())
    return best and best[1:]


def _arrow_along(sh, tip, u, size=2.5):
    """tip 에서 u 반대쪽으로 꼬리 — 화살표 머리가 u 방향을 가리킨다."""
    sh.arrow(tip, (tip[0] - u[0] * 5, tip[1] - u[1] * 5), size)


def draw_item(sh, dw, it):
    k = it.get("dkind")
    if it.get("kind") != "dim" or k not in DIM_KINDS:
        return _o_draw_item(sh, dw, it)
    c, p = DM.abs_pt(dw, it, "c"), DM.abs_pt(dw, it, "p")
    lab = dim_label(it)
    if k in ("dia", "rad"):
        u = _unit2(p[0] - c[0], p[1] - c[1]); r = math.dist(c, p)
        a = (c[0] - u[0] * r, c[1] - u[1] * r) if k == "dia" else c
        out = (p[0] + u[0] * 6, p[1] + u[1] * 6)            # 글은 둘레 바깥 꺾은 선 위
        ha = "left" if u[0] >= 0 else "right"
        knee = (out[0] + (1 if u[0] >= 0 else -1) * DA.text_w(lab, 3.0), out[1])
        sh.line([a, p, out, knee], THIN, color=D.GREEN, layer="DIM")
        _arrow_along(sh, p, u)
        if k == "dia":
            _arrow_along(sh, a, (-u[0], -u[1]))
        sh.text(out[0], out[1] + 0.8, lab, 3.0, ha, "bottom", 0.0, D.GREEN, "DIM")
        return [p, a, p, a, out]
    q = DM.abs_pt(dw, it, "q"); r = it.get("off") or 10.0
    a1 = math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])); a2 = math.degrees(math.atan2(q[1] - c[1], q[0] - c[0]))
    sweep = (a2 - a1) % 360
    if sweep > 180:
        a1, a2, sweep = a2, a1, 360 - sweep
    pts = DM._arc_pts(c, r, a1, a1 + sweep)
    sh.line(pts, THIN, color=D.GREEN, layer="DIM")
    for ang, sg in ((a1, -1), (a1 + sweep, 1)):     # 변 연장 보조선 · 화살표(호의 접선 방향)
        e = (c[0] + r * math.cos(math.radians(ang)), c[1] + r * math.sin(math.radians(ang)))
        leg = p if ang == a1 else q
        if math.dist(c, leg) < r:
            sh.line([leg, (c[0] + (r + 2) * math.cos(math.radians(ang)), c[1] + (r + 2) * math.sin(math.radians(ang)))], THIN, color=D.GREEN, layer="DIM")
        tang = (-math.sin(math.radians(ang)) * sg, math.cos(math.radians(ang)) * sg)
        _arrow_along(sh, e, tang)
    mid = math.radians(a1 + sweep / 2)
    m = (c[0] + (r + 1.5) * math.cos(mid), c[1] + (r + 1.5) * math.sin(mid))
    rot = math.degrees(mid) - 90
    if rot > 90 or rot <= -90:
        rot += 180
    sh.text(m[0], m[1], lab, 3.0, "center", "bottom", rot, D.GREEN, "DIM")
    e1 = (c[0] + r * math.cos(math.radians(a1)), c[1] + r * math.sin(math.radians(a1)))
    e2 = (c[0] + r * math.cos(math.radians(a1 + sweep)), c[1] + r * math.sin(math.radians(a1 + sweep)))
    return [e1, e2, e1, e2, m] + pts


# ───────── 붙이기 ─────────
_o_geometry, _o_render = DR.geometry, DR._render
_o_dim_value, _o_draw_item = DM.dim_value, DM.draw_item
DR.geometry = geometry
DR._render = _render
DM.dim_value = dim_value
DM.dim_label = dim_label
DM.draw_item = draw_item
