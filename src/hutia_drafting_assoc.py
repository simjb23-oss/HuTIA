# 휴티아 도면 작업대 보강 2(주철민 2026-12-11) — 카티아 Drafting 의 연관성(Associativity) · 중심선(Center Line / Axis Line) · 데이텀 편집.
# hutia_drafting 끝에서 import 한 줄로 붙는다(hutia_drafting_more 뒤). geometry · P 는 more 의 것을 그대로 쓰고 _render · _dimension · tree 를 감싼다.
#
#   3D 가 바뀌어도 손댄 것 유지(이름표)
#       뷰에 붙은 2D 그림(선 · 원 · 호 · 치수 · 보조선)의 점마다, 깨기 구간마다, 부분 단면마다 3D 모서리 · 꼭짓점 · 원 가운데에 이름표를 단다.
#       it["tags"] = {"p": {"sig": 3D 서명, "off": 종이 mm 띄움, "at": 단 때 자리, "vk": 뷰 상태 열쇠, "status": "ok"|"lost", "name": "V3"…}}
#       그릴 때마다 뷰 상태(3D 모양 · 척도 · 깨기)가 바뀌었으면 서명으로 다시 찾아 붙인다. 못 찾으면 그 자리에 두고 빨간 「떨어짐」.
#       사람이 끌어 옮기면(자리가 at 과 다르면) 새 자리에서 이름표를 다시 단다. 원 · 호 반지름이 구멍 둘레와 같았으면 반지름도 따라간다.
#       깨기 구간은 뷰 외형 안 비율로(길이가 늘면 같은 비율 자리), 부분 단면은 가장 가까운 원 가운데 · 꼭짓점에 붙어 같이 옮겨 간다.
#   중심선 · 축선 자동   v["centerlines"](없으면 켬) — 원통(구멍 · 축)이 반 바퀴 넘게 보이면
#       보는 방향과 나란한 축 → 십자 중심선, 수직인 축 → 축선(양끝 2.5 mm 더). 같은 축은 하나로 잇고, 깨진 구간에선 끊는다.
#       set_centerlines(dw, vid, on)
#   데이텀 편집   dw["gdt"] = {"datums": [{"letter", "name", "view", "sig"(면), "fu", "side", "status"}], "frames": {종류: [글자…]}}
#       add_datum(dw, doc, vid, x, y, letter=None, name=None) — 뷰의 면(모서리로 보이는 평면 · 원통)을 눌러 데이텀 대상으로
#       move_datum · rename_datum · delete_datum · set_frame(dw, 종류, ["A", "B"]) — 기준 체계(1차 · 2차 · 3차)
#       처음 고칠 때 자동 데이텀(A 바닥면 · B 바깥 지름 축)을 그대로 옮겨 와 시작한다. 지운 글자를 쓰는 틀은 빨갛게.
import math

import cadquery as cq

import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drawing as D
import hutia_drawing_auto as DA
import hutia_model as M

LOST = "#e02020"
SNAP_V, SNAP_L = 1.5, 1.0        # 이름표를 달 거리(종이 mm): 꼭짓점 · 원 가운데 / 곧은 모서리
FIND = 0.3                        # 다시 찾기 점수 한계(작을수록 엄격)
FORM = ("flatness", "straightness", "circularity", "cylindricity")   # 데이텀을 못 붙이는 모양 공차


class DraftError(DR.DraftError):
    pass


# ───────── 3D 서명 ─────────
def _v(p):
    return (p.x, p.y, p.z)


def _bb(solid):
    return M._solid_bb(solid)


def _rel(bb, p):
    return M._bbox_rel(bb, cq.Vector(*p))


def _diag(bb):
    return math.sqrt(bb.xlen ** 2 + bb.ylen ** 2 + bb.zlen ** 2) or 1.0


def _circle(e):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    c = BRepAdaptor_Curve(e.wrapped).Circle(); ax = c.Axis()
    o, d = ax.Location(), ax.Direction()
    return (o.X(), o.Y(), o.Z()), (d.X(), d.Y(), d.Z()), c.Radius()


def entities(solid):
    """이름표 후보: 꼭짓점(V) · 원 가운데(C) · 곧은 모서리(L). 차례가 바뀌어도 이름은 서명으로 찾는다."""
    if getattr(solid, "_th_ents", None) is not None:
        return solid._th_ents
    s = solid.val() if hasattr(solid, "val") else solid
    out = []; seen = []
    for i, x in enumerate(s.Vertices()):
        out.append({"t": "V", "p": _v(x.Center()), "name": f"V{i + 1}"})
    k = 0
    for e in s.Edges():
        g = e.geomType()
        if g == "CIRCLE":
            c, n, r = _circle(e)
            if any(math.dist(c, q) < 1e-6 and abs(r - rr) < 1e-6 and abs(DR._dot(n, nn)) > 0.9999 for q, nn, rr in seen):
                continue
            seen.append((c, n, r)); k += 1
            out.append({"t": "C", "p": c, "n": DR._unit(n), "r": r, "name": f"C{k}"})
        elif g == "LINE":
            a, b = _v(e.startPoint()), _v(e.endPoint())
            out.append({"t": "L", "a": a, "b": b, "p": tuple((a[i] + b[i]) / 2 for i in range(3)),
                        "d": DR._unit(tuple(b[i] - a[i] for i in range(3))), "name": f"E{len(out) + 1}"})
    try:
        solid._th_ents = out
    except AttributeError:
        pass
    return out


def _score(bb, sig, e):
    if e["t"] != sig["t"]:
        return 9.0
    rd = math.dist(_rel(bb, e["p"]), sig["rel"]); ad = math.dist(e["p"], sig["p"]) / _diag(bb)
    s = min(rd, ad)
    if e["t"] == "C":
        s += 0.2 * min(1.0, abs(e["r"] - sig["r"]) / max(sig["r"], 1e-6)) + 0.3 * (1 - abs(DR._dot(e["n"], sig["n"])))   # 구멍 지름을 바꿔도 따라감
    elif e["t"] == "L":
        s += 0.3 * (1 - abs(DR._dot(e["d"], sig["d"])))
    return s


def find(solid, sig):
    """서명 → 지금 입체의 같은 것(없으면 None)."""
    bb = _bb(solid)
    best = min(entities(solid), key=lambda e: _score(bb, sig, e), default=None)
    return best if best is not None and _score(bb, sig, best) <= FIND else None


def _sig(solid, e):
    out = {k: e[k] for k in e if k != "name"}
    out["rel"] = _rel(_bb(solid), e["p"])
    return out


# ───────── 뷰 안 자리 ─────────
def _vkey(dw, doc, v):
    """뷰 상태 열쇠(3D 모양 · 방향 · 척도 · 깨기 · 부분 단면) — 이름표 기록은 빼고."""
    _, sk = DR.solid_of(doc, dw)
    st = {k: v[k] for k in v if k not in ("pos", "name", "centerlines", "breaks", "breakouts")}
    st["breaks"] = [(b["axis"], b["a"], b["b"]) for b in v.get("breaks") or []]
    st["breakouts"] = [(b["pts"], b.get("depth")) for b in v.get("breakouts") or []]
    return DR._key("assoc", sk, st, DR.vscale(dw, v))


_PV = {}


def _paper(dw, doc, v, p3):
    """3D 점 → 종이. P 를 만들 때 도면 열쇠를 셈하므로 같은 그리기 안에서는 한 번만 만든다."""
    k = (id(dw), v["id"], _PV.get("gen"))
    f = _PV.get(k)
    if f is None:
        f = _PV[k] = DR.P(dw, doc, v)
    return f(*DR.to2d(v, p3))


def _fresh():
    """뷰 상태가 바뀔 수 있으면(깨기를 옮김 · 3D 바뀜) P 를 다시 만든다."""
    g = _PV.get("gen", 0) + 1; _PV.clear(); _PV["gen"] = g


def _seen(v, e):
    """그 뷰에서 점으로 보이는 원 가운데만(원이 보는 방향과 나란할 때)."""
    return e["t"] != "C" or abs(DR._dot(e["n"], v["dir"])) > 0.99


def _ent_pt(dw, doc, v, e, frac=None):
    if e["t"] == "L" and frac is not None:
        p3 = tuple(e["a"][i] + (e["b"][i] - e["a"][i]) * frac for i in range(3))
        return _paper(dw, doc, v, p3)
    return _paper(dw, doc, v, e["p"])


def nearest(dw, doc, v, pt):
    """종이 점 → (가장 가까운 이름표 후보, 모서리 위 비율 또는 None, 거리)."""
    solid, _ = DR.solid_of(doc, dw)
    best = None
    for e in entities(solid):
        if not _seen(v, e):
            continue
        if e["t"] == "L":
            a, b = _paper(dw, doc, v, e["a"]), _paper(dw, doc, v, e["b"])
            L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
            if L2 < 1e-10:
                continue
            t = max(0.0, min(1.0, ((pt[0] - a[0]) * (b[0] - a[0]) + (pt[1] - a[1]) * (b[1] - a[1])) / L2))
            q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            d = math.dist(pt, q)
            if d <= SNAP_L and (best is None or d + 0.6 < best[2]):   # 꼭짓점 · 원 가운데가 먼저
                best = (e, t, d + 0.6)
        else:
            d = math.dist(pt, _paper(dw, doc, v, e["p"]))
            if d <= SNAP_V and (best is None or d < best[2]):
                best = (e, None, d)
    return best


def _tag_point(dw, doc, v, pt, vk):
    n = nearest(dw, doc, v, pt)
    if n is None:
        return None
    solid, _ = DR.solid_of(doc, dw)
    e, frac, _ = n
    q = _ent_pt(dw, doc, v, e, frac)
    return {"sig": _sig(solid, e), "frac": frac, "off": [pt[0] - q[0], pt[1] - q[1]], "vk": vk, "status": "ok", "name": e["name"]}


def _resolve_point(dw, doc, v, tag, vk):
    solid, _ = DR.solid_of(doc, dw)
    e = find(solid, tag["sig"])
    if e is None:
        tag["status"] = "lost"; tag["vk"] = vk
        return None
    q = _ent_pt(dw, doc, v, e, tag.get("frac"))
    tag.update(status="ok", vk=vk, name=e["name"], sig=_sig(solid, e))
    return (q[0] + tag["off"][0], q[1] + tag["off"][1])


# ───────── 2D 그림 이름표 ─────────
PT_KEYS = ("p", "q", "c")


def _same(a, b):
    return a is not None and b is not None and abs(a[0] - b[0]) < 1e-7 and abs(a[1] - b[1]) < 1e-7


def _proj_r(dw, v, e):
    return e["r"] * DR.vscale(dw, v)


def sync_items(dw, doc):
    """뷰에 붙은 2D 그림: 사람이 옮겼으면 이름표를 다시 달고, 뷰 상태가 바뀌었으면 이름표로 다시 붙인다."""
    S = DR.sheet(dw); lost = 0
    for it in S.get("sketch", []):
        if not it.get("view"):
            continue
        try:
            v = DR.view(dw, it["view"])
        except DR.DraftError:
            continue
        vk = _vkey(dw, doc, v); o = v["pos"]
        tags = it.setdefault("tags", {}); delta = None; free = []
        for k in PT_KEYS:
            if k not in it:
                continue
            tg = tags.get(k)
            if tg is None or not _same(tg.get("at"), it[k]):          # 새로 그렸거나 사람이 옮김 → 지금 자리에서 다시 달기
                ab = (it[k][0] + o[0], it[k][1] + o[1])
                tg = _tag_point(dw, doc, v, ab, vk)
                if tg is None:
                    tags.pop(k, None); free.append(k)
                    continue
                if k == "c" and it["kind"] in ("circle", "arc"):          # 반지름이 원 둘레와 같으면 반지름도 따라감
                    solid, _ = DR.solid_of(doc, dw); e = find(solid, tg["sig"])
                    if e is not None and e["t"] == "C" and abs(_proj_r(dw, v, e) - it["r"]) < 0.3:
                        tg["r_k"] = it["r"] / _proj_r(dw, v, e)
                tg["at"] = list(it[k]); tags[k] = tg
            elif tg["vk"] != vk:                                          # 3D · 척도 · 깨기가 바뀜 → 다시 붙이기
                ab = _resolve_point(dw, doc, v, tg, vk)
                if ab is not None:
                    new = [ab[0] - o[0], ab[1] - o[1]]
                    if delta is None:
                        delta = (new[0] - it[k][0], new[1] - it[k][1])
                    it[k] = new
                    if k == "c" and tg.get("r_k"):
                        solid, _ = DR.solid_of(doc, dw)
                        it["r"] = tg["r_k"] * _proj_r(dw, v, find(solid, tg["sig"]))
                tg["at"] = list(it[k])
            if tg.get("status") == "lost":
                lost += 1
        if delta is not None:   # 이름표 없는 점은 같은 그림의 붙은 점을 따라 같이 옮김(모양 그대로)
            for k in free:
                it[k] = [it[k][0] + delta[0], it[k][1] + delta[1]]
        it["lost"] = any(t.get("status") == "lost" for t in tags.values())
    return lost


# ───────── 깨기 · 부분 단면 이름표 ─────────
def _box2d(dw, doc, v):
    solid, _ = DR.solid_of(doc, dw)
    bb = _bb(solid)
    pts = [DR.to2d(v, (x, y, z)) for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _inside(p, poly):
    c = False; n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i - 1], poly[i]
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def sync_breaks(dw, doc, v):
    """깨기: 외형 안 비율로 따라감. 부분 단면: 가장 가까운 원 가운데 · 꼭짓점(뷰 2D 실물)에 붙어 옮겨 감."""
    lost = 0
    _, sk = DR.solid_of(doc, dw)
    if not (v.get("breaks") or v.get("breakouts")):
        return 0
    box = _box2d(dw, doc, v); solid, _ = DR.solid_of(doc, dw)
    for br in v.get("breaks") or []:
        k = 0 if br["axis"] == "x" else 1; lo, hi = box[k], box[k + 2]; L = (hi - lo) or 1.0
        t = br.get("tag")
        moved = t is not None and (abs(t["a"] - br["a"]) > 1e-9 or abs(t["b"] - br["b"]) > 1e-9)
        if t is None or moved:   # 새로 깸 · 사람이 고침 → 지금 자리를 비율로
            br["tag"] = {"fa": (br["a"] - lo) / L, "fb": (br["b"] - lo) / L, "sk": sk, "a": br["a"], "b": br["b"]}
        elif t["sk"] != sk:
            br["a"], br["b"] = lo + t["fa"] * L, lo + t["fb"] * L
            t.update(sk=sk, a=br["a"], b=br["b"])
    for bo in v.get("breakouts") or []:
        t = bo.get("tag"); pts = bo["pts"]
        cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        if t is None or (t["sk"] == sk and not _same(t["pts0"][0], pts[0])):
            best = None   # 원(구멍 · 축) 가운데가 먼저 — 테두리 안에 있으면 그것, 없으면 가장 가까운 꼭짓점
            for e in entities(solid):
                if e["t"] == "L":
                    continue
                q = DR.to2d(v, e["p"]); d = math.dist(q, (cx, cy))
                key = (0 if e["t"] == "C" and _inside(q, pts) else 1, d)
                if best is None or key < best[0]:
                    best = (key, e, q)
            if best is None:
                bo.pop("tag", None); continue
            bo["tag"] = {"sig": _sig(solid, best[1]), "q": list(best[2]), "sk": sk, "pts0": [list(p) for p in pts], "status": "ok",
                         "name": best[1]["name"]}
        elif t["sk"] != sk:
            e = find(solid, t["sig"])
            if e is None:
                t.update(status="lost", sk=sk); lost += 1
                continue
            q = DR.to2d(v, e["p"]); dx, dy = q[0] - t["q"][0], q[1] - t["q"][1]
            bo["pts"] = [[p[0] + dx, p[1] + dy] for p in pts]
            t.update(q=list(q), sk=sk, pts0=[list(p) for p in bo["pts"]], status="ok", name=e["name"], sig=_sig(solid, e))
        elif t.get("status") == "lost":
            lost += 1
    return lost


# ───────── 중심선 · 축선 ─────────
def set_centerlines(dw, vid, on=True):
    v = DR.view(dw, vid); v["centerlines"] = bool(on)
    return v


def axes(shape):
    """원통 · 원뿔 면 → [(축 점, 축 방향, 반지름, 축 위 [t0, t1])] — 같은 축 같은 반지름은 하나로, 반 바퀴 넘는 것만."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepTools import BRepTools
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone
    s = shape.val() if hasattr(shape, "val") else shape
    groups = []
    for f in s.Faces():
        ad = BRepAdaptor_Surface(f.wrapped)
        ty = ad.GetType()
        if ty == GeomAbs_Cylinder:
            ax = ad.Cylinder().Axis(); r = ad.Cylinder().Radius()
        elif ty == GeomAbs_Cone:
            ax = ad.Cone().Axis(); r = ad.Cone().RefRadius()
        else:
            continue
        o = ax.Location(); d = ax.Direction()
        o, d = (o.X(), o.Y(), o.Z()), DR._unit((d.X(), d.Y(), d.Z()))
        u0, u1, _, _ = BRepTools.UVBounds_s(f.wrapped)
        ts = [DR._dot(tuple(_v(p)[i] - o[i] for i in range(3)), d) for p in [x.Center() for x in f.Vertices()] + [f.Center()]]
        bbf = f.BoundingBox()
        ts += [DR._dot(tuple(c[i] - o[i] for i in range(3)), d) for c in
               [(x, y, z) for x in (bbf.xmin, bbf.xmax) for y in (bbf.ymin, bbf.ymax) for z in (bbf.zmin, bbf.zmax)]]
        span = (min(ts), max(ts))
        for g in groups:   # 같은 축(나란하고 한 줄 위)
            if abs(abs(DR._dot(g["d"], d)) - 1) < 1e-6:
                w = tuple(o[i] - g["o"][i] for i in range(3)); t = DR._dot(w, g["d"])
                off = math.sqrt(max(0.0, DR._dot(w, w) - t * t))
                if off < 1e-4:
                    sg = 1 if DR._dot(g["d"], d) > 0 else -1
                    a, b = sorted((t + sg * span[0], t + sg * span[1]))
                    g["t"] = [min(g["t"][0], a), max(g["t"][1], b)]
                    key = round(r, 4)
                    g["ang"][key] = g["ang"].get(key, 0.0) + (u1 - u0); g["r"] = max(g["r"], r)
                    break
        else:
            groups.append({"o": o, "d": d, "r": r, "t": [span[0], span[1]], "ang": {round(r, 4): u1 - u0}})
    return [(g["o"], g["d"], g["r"], g["t"]) for g in groups if max(g["ang"].values()) >= math.pi * 0.99]


def _break_runs(v, pts2):
    """뷰 2D 점들 중 깬 구간 안을 빼고 이어진 토막들."""
    brs = v.get("breaks") or []
    if not brs:
        return [pts2]
    k = 0 if brs[0]["axis"] == "x" else 1
    runs, cur = [], []
    for p in pts2:
        if any(br["a"] < p[k] < br["b"] for br in brs):
            if len(cur) > 1:
                runs.append(cur)
            cur = []
        else:
            cur.append(p)
    if len(cur) > 1:
        runs.append(cur)
    return runs


def _in_break(v, p2):
    brs = v.get("breaks") or []
    k = 0 if brs and brs[0]["axis"] == "x" else 1
    return any(br["a"] < p2[k] < br["b"] for br in brs)


def _has_cross(sh, c, tol=0.3):
    """이미 그 점을 지나는 가로 · 세로 중심선이 둘 다 있나(자동 치수의 부품 가운데 십자)."""
    h = w = False
    for it in sh.items:
        if it[0] == "line" and it[5] == "CENTER" and len(it[1]) == 2:
            (x0, y0), (x1, y1) = it[1]
            if abs(y0 - c[1]) < tol and abs(y1 - c[1]) < tol and min(x0, x1) - tol <= c[0] <= max(x0, x1) + tol:
                h = True
            if abs(x0 - c[0]) < tol and abs(x1 - c[0]) < tol and min(y0, y1) - tol <= c[1] <= max(y0, y1) + tol:
                w = True
    return h and w


def draw_centerlines(sh, dw, doc):
    n = 0
    for v in DR.sheet(dw)["views"]:
        if v["type"] == "detail" or v.get("centerlines") is False:
            continue
        g = DR.geometry(dw, doc, v); Pv = DR.P(dw, doc, v); s = DR.vscale(dw, v)
        for o, d, r, (t0, t1) in axes(g["shape"]):
            if abs(DR._dot(d, v["dir"])) > 0.999:                       # 원으로 보임 → 십자
                c2 = DR.to2d(v, o)
                if _in_break(v, c2):
                    continue
                c = Pv(*c2); L = r * s + 2.5
                if _has_cross(sh, c):
                    continue
                sh.line([(c[0] - L, c[1]), (c[0] + L, c[1])], 0.18, "-.", DR.RED, "CENTER")
                sh.line([(c[0], c[1] - L), (c[0], c[1] + L)], 0.18, "-.", DR.RED, "CENTER"); n += 1
            elif abs(DR._dot(d, v["dir"])) < 1e-3:                      # 옆에서 보임 → 축선
                ext = 2.5 / s
                ps = [DR.to2d(v, tuple(o[i] + d[i] * (t0 - ext + (t1 - t0 + 2 * ext) * j / 60) for i in range(3))) for j in range(61)]
                for run in _break_runs(v, ps):
                    sh.line([Pv(*run[0]), Pv(*run[-1])], 0.18, "-.", DR.RED, "CENTER")
                n += 1
    return n


# ───────── 데이텀 편집 ─────────
def _face_sig(solid, f):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder
    bb = _bb(solid); ad = BRepAdaptor_Surface(f.wrapped); c = _v(f.Center())
    if ad.GetType() == GeomAbs_Plane:
        n = f.normalAt(f.Center())
        return {"t": "PLANE", "n": [n.x, n.y, n.z], "p": c, "rel": _rel(bb, c), "area": f.Area()}
    if ad.GetType() == GeomAbs_Cylinder:
        ax = ad.Cylinder().Axis(); o, d = ax.Location(), ax.Direction()
        return {"t": "CYLINDER", "axis": [d.X(), d.Y(), d.Z()], "o": [o.X(), o.Y(), o.Z()], "r": ad.Cylinder().Radius(),
                "p": c, "rel": _rel(bb, c), "area": f.Area()}
    return None


def find_face(solid, sig):
    s = solid.val(); bb = _bb(solid); best = None
    for f in s.Faces():
        q = _face_sig(solid, f)
        if q is None or q["t"] != sig["t"]:
            continue
        if q["t"] == "PLANE":
            if DR._dot(q["n"], sig["n"]) < 0.999:
                continue
            sc = min(math.dist(q["rel"], sig["rel"]), math.dist(q["p"], sig["p"]) / _diag(bb))
            sc += 0.1 * min(1.0, abs(math.log(max(q["area"], 1e-9) / max(sig["area"], 1e-9))))
        else:
            if abs(DR._dot(q["axis"], sig["axis"])) < 0.999:
                continue
            sc = min(math.dist(q["rel"], sig["rel"]), math.dist(q["p"], sig["p"]) / _diag(bb)) + abs(q["r"] - sig["r"]) / max(sig["r"], 1e-6)
        if best is None or sc < best[0]:
            best = (sc, f, q)
    return (best[1], best[2]) if best and best[0] <= FIND else (None, None)


def _face_lines(dw, doc, v, f, sig=None):
    """면의 모서리 → 종이 선들. 옆으로 보이는 원통은 옆선(실루엣) 둘도."""
    out = []
    for e in f.Edges():
        k = 1 if e.geomType() == "LINE" else 24
        out.append([_paper(dw, doc, v, _v(e.positionAt(i / k))) for i in range(k + 1)])
    if sig and sig["t"] == "CYLINDER" and abs(DR._dot(sig["axis"], v["dir"])) < 1e-3:
        o, d = sig["o"], DR._unit(sig["axis"]); side = DR._unit(DR._cross(d, v["dir"]))
        bbf = f.BoundingBox()
        ts = [DR._dot(tuple(c[i] - o[i] for i in range(3)), d) for c in [(a, b, z) for a in (bbf.xmin, bbf.xmax) for b in (bbf.ymin, bbf.ymax) for z in (bbf.zmin, bbf.zmax)]]
        for sg in (1, -1):
            out.append([_paper(dw, doc, v, tuple(o[i] + d[i] * t + side[i] * sg * sig["r"] for i in range(3))) for t in (min(ts), max(ts))])
    return out


def pick_face(dw, doc, v, x, y, tol=3.0):
    """뷰 종이 (x, y) 가까이 보이는 면(모서리로 보이는 평면 · 옆으로 보이는 원통 먼저)."""
    solid, _ = DR.solid_of(doc, dw); best = None
    for f in solid.val().Faces():
        sig = _face_sig(solid, f)
        if sig is None:
            continue
        d = min((DM._seg_d((x, y), l[i - 1], l[i]) for l in _face_lines(dw, doc, v, f, sig) for i in range(1, len(l))), default=99.0)
        if d > tol:
            continue
        if sig["t"] == "PLANE":
            pref = 0 if abs(DR._dot(sig["n"], v["dir"])) < 1e-3 else 2
        else:
            pref = 1 if abs(DR._dot(sig["axis"], v["dir"])) < 1e-3 else 2
        depth = -DR._dot(sig["p"], v["dir"])
        key = (round(d, 1), pref, depth)
        if best is None or key < best[0]:
            best = (key, f, sig)
    if best is None:
        raise DraftError("그 자리에 데이텀으로 쓸 면(평면 · 원통)이 없습니다 — 모서리 가까이 누르세요")
    return best[1], best[2]


def _face_name(sig):
    if sig["t"] == "CYLINDER":
        return f"Ø{DA._n(2 * sig['r'])} 축"
    n = sig["n"]
    if n[2] < -0.999:
        return "바닥면"
    if n[2] > 0.999:
        return "윗면"
    return "옆면"


def _gdt(dw):
    return dw.get("gdt")


def _auto_datums(dw, doc):
    """지금 자동으로 넣는 데이텀(A 바닥면 · 축대칭이면 B 바깥 지름 축)을 편집용 목록으로."""
    solid, _ = DR.solid_of(doc, dw); s = solid.val(); bb = s.BoundingBox()
    views = DR.sheet(dw)["views"]
    side = next((v for v in views if v["type"] in ("front", "projection") and abs(v["dir"][2]) < 1e-6 and abs(DR._up(v)[2] - 1) < 1e-6), None)
    vid = side["id"] if side else (views[0]["id"] if views else None)
    out = []
    low = [f for f in s.Faces() if (q := _face_sig(solid, f)) and q["t"] == "PLANE" and q["n"][2] < -0.999 and abs(q["p"][2] - bb.zmin) < 1e-4]
    if low:
        f = max(low, key=lambda f: f.Area())
        out.append({"letter": "A", "name": "바닥면", "view": vid, "sig": _face_sig(solid, f), "fu": 0.45, "status": "ok"})
    ft = D.features(solid)
    if ft["outer"] and abs(bb.xlen - bb.ylen) < 1e-3 * max(bb.xlen, 1):
        cyl = [(q, f) for f in s.Faces() if (q := _face_sig(solid, f)) and q["t"] == "CYLINDER" and abs(abs(q["axis"][2]) - 1) < 1e-6]
        if cyl:
            q, f = max(cyl, key=lambda t: t[0]["r"])
            out.append({"letter": "B", "name": "바깥 지름 축", "view": vid, "sig": q, "fu": 0.5, "side": 1, "status": "ok"})
    return out


def _start(dw, doc):
    g = _gdt(dw)
    if g is None:
        g = dw["gdt"] = {"datums": _auto_datums(dw, doc), "frames": {}}
    return g


def datums(dw, doc):
    g = _gdt(dw)
    return g["datums"] if g else _auto_datums(dw, doc)


def _datum(dw, letter):
    d = next((d for d in (_gdt(dw) or {}).get("datums", []) if d["letter"] == letter), None)
    if d is None:
        raise DraftError(f"데이텀 「{letter}」 이 없습니다")
    return d


def _check_letter(letter):
    letter = str(letter).strip().upper()
    if len(letter) != 1 or not ("A" <= letter <= "Z") or letter in "IOQ":
        raise DraftError("데이텀 글자는 A~Z 한 글자(I · O · Q 빼고)입니다")
    return letter


def _place(dw, doc, v, f, sig, x, y):
    """누른 자리 → 면 위 비율 fu(평면: 투영된 모서리 위 · 원통: 축 위) · 원통이면 어느 쪽 옆선(side)."""
    lines = _face_lines(dw, doc, v, f)
    if sig["t"] == "CYLINDER":
        o, d = sig["o"], DR._unit(sig["axis"])
        bbf = f.BoundingBox()
        ts = [DR._dot(tuple(c[i] - o[i] for i in range(3)), d) for c in [(a, b, z) for a in (bbf.xmin, bbf.xmax) for b in (bbf.ymin, bbf.ymax) for z in (bbf.zmin, bbf.zmax)]]
        t0, t1 = min(ts), max(ts)
        a, b = _paper(dw, doc, v, tuple(o[i] + d[i] * t0 for i in range(3))), _paper(dw, doc, v, tuple(o[i] + d[i] * t1 for i in range(3)))
        L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1.0
        fu = max(0.05, min(0.95, ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / L2))
        side = 1 if ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) >= 0 else -1
        return fu, side
    pts = [p for l in lines for p in l]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    horiz = (max(xs) - min(xs)) >= (max(ys) - min(ys))
    lo, hi = (min(xs), max(xs)) if horiz else (min(ys), max(ys))
    return max(0.05, min(0.95, ((x if horiz else y) - lo) / ((hi - lo) or 1.0))), None


def add_datum(dw, doc, vid, x, y, letter=None, name=None):
    """뷰 vid 의 종이 (x, y) 가까운 면을 데이텀 대상으로. 글자가 없으면 다음 글자."""
    g = _start(dw, doc); v = DR.view(dw, vid)
    if v["type"] == "detail":
        raise DraftError("데이텀은 상세도가 아닌 뷰에 놓으세요")
    f, sig = pick_face(dw, doc, v, x, y)
    used = {d["letter"] for d in g["datums"]}
    if letter is None:
        letter = next(c for c in "ABCDEFGHJKLMNPRSTUVWXYZ" if c not in used)
    letter = _check_letter(letter)
    if letter in used:
        raise DraftError(f"데이텀 「{letter}」 이 이미 있습니다 — 옮기려면 move_datum")
    fu, side = _place(dw, doc, v, f, sig, x, y)
    d = {"letter": letter, "name": name or _face_name(sig), "view": vid, "sig": sig, "fu": fu, "side": side, "status": "ok"}
    g["datums"].append(d); dw["steps"].append("Datum Feature")
    return d


def move_datum(dw, doc, letter, vid, x, y):
    _start(dw, doc); d = _datum(dw, letter); v = DR.view(dw, vid)
    f, sig = pick_face(dw, doc, v, x, y)
    fu, side = _place(dw, doc, v, f, sig, x, y)
    d.update(view=vid, sig=sig, fu=fu, side=side, status="ok", name=_face_name(sig) if d["name"] == _face_name(d["sig"]) else d["name"])
    return d


def rename_datum(dw, doc, old, new, name=None):
    g = _start(dw, doc); d = _datum(dw, old); new = _check_letter(new)
    if new != old and any(o["letter"] == new for o in g["datums"]):
        raise DraftError(f"데이텀 「{new}」 이 이미 있습니다")
    d["letter"] = new
    if name:
        d["name"] = name
    for k, fr in g["frames"].items():   # 기준 체계의 글자도 같이
        g["frames"][k] = [new if c == old else c for c in fr]
    return d


def delete_datum(dw, doc, letter):
    g = _start(dw, doc); _datum(dw, letter)
    g["datums"] = [d for d in g["datums"] if d["letter"] != letter]
    return [k for k, fr in g["frames"].items() if letter in fr]   # 이 글자를 쓰던 틀(빨갛게 보임)


# 자동 도면(DR._dimension)에서 공차 틀이 가리키는 곳: 평행도 = 윗면, 평면도 · 흔들림 = 바닥면, 직각도 = 바깥 원통(축)
DEFAULT_REFS = {"parallelism": ("A",), "runout": ("B",), "perpendicularity": ("A",)}


def frame_target(solid, kind):
    """기하공차 kind 의 틀이 가리키는 면의 서명(_face_sig). 모르면 None."""
    best = None
    for f in solid.val().Faces():
        q = _face_sig(solid, f)
        if q is None:
            continue
        if kind in ("parallelism", "flatness", "runout") and q["t"] == "PLANE":
            up = kind == "parallelism"
            if abs(q["n"][2] - (1 if up else -1)) < 1e-6:
                key = q["p"][2] if up else -q["p"][2]
                if best is None or key > best[0] + 1e-6 or (abs(key - best[0]) <= 1e-6 and q["area"] > best[1]["area"]):
                    best = (key, q)
        elif kind == "perpendicularity" and q["t"] == "CYLINDER" and abs(abs(q["axis"][2]) - 1) < 1e-6:
            if best is None or q["r"] > best[0] + 1e-6:
                best = (q["r"], q)
    return best[1] if best else None


def same_feature(a, b, tol=1e-3):
    """두 면 서명이 같은 형체인가(같은 평면 · 같은 축 원통)."""
    if not a or not b or a["t"] != b["t"]:
        return False
    if a["t"] == "PLANE":
        return DR._dot(a["n"], b["n"]) > 0.999 and abs(DR._dot(tuple(a["p"][i] - b["p"][i] for i in range(3)), a["n"])) < tol
    ax = DR._unit(a["axis"])
    if abs(abs(DR._dot(ax, DR._unit(b["axis"]))) - 1) > 1e-6:
        return False
    w = tuple(b["o"][i] - a["o"][i] for i in range(3)); t = DR._dot(w, ax)
    return math.sqrt(max(DR._dot(w, w) - t * t, 0.0)) < tol and abs(a["r"] - b["r"]) < tol   # 같은 축 · 같은 지름


def self_refs(dw, doc, kind=None, refs=None):
    """공차 틀이 가리키는 형체를 그 틀의 데이텀으로 쓴 것 [(종류, 글자)]. kind · refs 를 주면 그 하나만 본다."""
    g = _gdt(dw)
    if not g:
        return []
    solid, _ = DR.solid_of(doc, dw)
    if solid is None:
        return []
    by = {d["letter"]: d for d in g["datums"]}
    kinds = [kind] if kind else sorted(set(g["frames"]) | set(DEFAULT_REFS))
    out = []
    for k in kinds:
        rs = refs if (kind and refs is not None) else g["frames"].get(k, DEFAULT_REFS.get(k, ()))
        tgt = frame_target(solid, k)
        for r in rs or ():
            d = by.get(r)
            if d and d.get("sig") and same_feature(tgt, d["sig"]):
                out.append((k, r))
    return out


def unused_datums(dw, sh=None):
    """선언했지만 어느 공차 틀에서도 안 쓰는 데이텀 글자. sh 를 주면 그 종이에 그린 틀까지 본다."""
    g = _gdt(dw)
    if not g:
        return []
    used = {r for fr in g["frames"].values() for r in fr}
    used |= set((getattr(sh, "_datum_state", None) or {}).get("used", ()))
    return sorted(d["letter"] for d in g["datums"] if d["letter"] not in used)


def set_frame(dw, doc, kind, refs):
    """기하공차 종류 kind 의 데이텀 기준 체계(1차 · 2차 · 3차). refs = ["A", "B"] · [] · None(자동으로 되돌림)."""
    g = _start(dw, doc)
    if kind not in DA.SYM_NAMES:
        raise DraftError(f"모르는 기하공차 종류: {kind}")
    if refs is None:
        g["frames"].pop(kind, None); return None
    refs = [_check_letter(r) for r in refs]
    if kind in FORM and refs:
        raise DraftError(f"{DA.SYM_NAMES[kind]} 는 모양 공차라 데이텀을 붙이지 않습니다")
    if len(refs) > 3:
        raise DraftError("데이텀은 1차 · 2차 · 3차까지 셋입니다")
    if len(set(refs)) != len(refs):
        raise DraftError("같은 데이텀을 두 번 쓸 수 없습니다")
    have = {d["letter"] for d in g["datums"]}
    miss = [r for r in refs if r not in have]
    if miss:
        raise DraftError(f"없는 데이텀: {', '.join(miss)} — 먼저 데이텀을 놓으세요")
    sr = self_refs(dw, doc, kind, refs)
    if sr:
        raise DraftError(f"{DA.SYM_NAMES[kind]} 틀이 가리키는 면이 데이텀 {', '.join(r for _, r in sr)} 와 같은 면입니다 — "
                         "자기 자신을 기준으로 잴 수 없습니다(다른 면의 데이텀을 고르세요)")
    g["frames"][kind] = refs
    _sync_fta(dw, doc, kind, refs)
    return refs


def _sync_fta(dw, doc, kind, refs):
    """3D 주석(FTA)이 있으면 같은 기하공차의 데이텀도 맞춘다(2D · 3D 같은 글)."""
    try:
        part = DR._part(doc, dw["part"])
    except DR.DraftError:
        return
    for a in part.get("fta") or []:
        if a.get("kind") == "gdt" and a.get("key") == kind:
            a["datums"] = list(refs)
            try:
                import hutia_fta as F
                a["text"] = F._text(a)
            except Exception:
                pass


def _datum_foot(dw, doc, d):
    """데이텀 기호 자리(종이)와 방향. 면을 못 찾으면 None."""
    solid, _ = DR.solid_of(doc, dw)
    f, q = find_face(solid, d["sig"])
    if f is None:
        return None
    v = DR.view(dw, d["view"])
    if q["t"] == "CYLINDER":
        o, ax = q["o"], DR._unit(q["axis"])
        bbf = f.BoundingBox()
        ts = [DR._dot(tuple(c[i] - o[i] for i in range(3)), ax) for c in [(a, b, z) for a in (bbf.xmin, bbf.xmax) for b in (bbf.ymin, bbf.ymax) for z in (bbf.zmin, bbf.zmax)]]
        t = min(ts) + (max(ts) - min(ts)) * d.get("fu", 0.5)
        a2 = DR.to2d(v, ax); L = math.hypot(*a2)
        if L < 1e-6:   # 축이 보는 방향 — 원 둘레 오른쪽
            c = _paper(dw, doc, v, o); return (c[0] + q["r"] * DR.vscale(dw, v), c[1]), (1.0, 0.0), f, q
        nrm = (-a2[1] / L * d.get("side", 1), a2[0] / L * d.get("side", 1))
        c = _paper(dw, doc, v, tuple(o[i] + ax[i] * t for i in range(3))); r = q["r"] * DR.vscale(dw, v)
        return (c[0] + nrm[0] * r, c[1] + nrm[1] * r), nrm, f, q
    lines = _face_lines(dw, doc, v, f)
    pts = [p for l in lines for p in l]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    n2 = DR.to2d(v, q["n"]); L = math.hypot(*n2)
    direc = (n2[0] / L, n2[1] / L) if L > 1e-6 else (0.0, -1.0)
    if (max(xs) - min(xs)) >= (max(ys) - min(ys)):
        x = min(xs) + (max(xs) - min(xs)) * d.get("fu", 0.5)
        y = (max(ys) if direc[1] > 0 else min(ys)) if L > 1e-6 else (min(ys) + max(ys)) / 2
        return (x, y), direc, f, q
    y = min(ys) + (max(ys) - min(ys)) * d.get("fu", 0.5)
    x = (max(xs) if direc[0] > 0 else min(xs)) if L > 1e-6 else (min(xs) + max(xs)) / 2
    return (x, y), direc, f, q


def _recolor(sh, start, color):
    for i in range(start, len(sh.items)):
        it = list(sh.items[i])
        if it[0] == "line":
            it[4] = color
        elif it[0] == "text":
            it[8] = color
        elif it[0] == "fill":
            it[2] = color
        sh.items[i] = tuple(it)


def _boxes(sh):
    """종이에 이미 놓인 글 · 틀의 네모들(겹침 피하기용)."""
    out = []
    for it in sh.items:
        if it[0] == "text" and it[9] in ("DIM", "TEXT"):
            _, x, y, t, size, ha, va = it[:7]
            w = DA.text_w(t, size); x0 = x - {"left": 0, "center": w / 2, "right": w}.get(ha, 0)
            out.append((x0, y - size * 0.3, x0 + w, y + size))
        elif it[0] == "line" and it[5] == "DIM" and len(it[1]) == 5 and it[1][0] == it[1][-1]:   # 기하공차 틀 칸
            xs = [p[0] for p in it[1]]; ys = [p[1] for p in it[1]]
            out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def _free_len(sh, foot, direc, lens=(7.0, 11.0), stem=True):
    """데이텀 줄기 · 네모가 다른 글 · 틀과 겹치지 않는 줄기 길이(7 · 11 mm, 안 되면 None)."""
    boxes = _boxes(sh)
    for L in lens:
        bx, by = foot[0] + direc[0] * (L + 3.2), foot[1] + direc[1] * (L + 3.2)
        if stem:
            r = (min(foot[0], bx) - 4.5, min(foot[1], by) - 4.5, max(foot[0], bx) + 4.5, max(foot[1], by) + 4.5)
        else:   # 네모만
            r = (bx - 4.5, by - 4.5, bx + 4.5, by + 4.5)
        if not any(r[0] < b[2] and b[0] < r[2] and r[1] < b[3] and b[1] < r[3] for b in boxes):
            return L
    return None


def _dia_dim_end(sh, dw, doc, d, q, foot, nrm):
    """원통(축) 데이텀: 그 원통의 Ø 치수선을 종이에서 찾아 끝점과 바깥 방향을 돌려준다(ISO 5459 — 축 데이텀은
    기호를 치수선 끝, 치수선과 한 줄로). 못 찾으면 None(옛 자리: 원통 옆선)."""
    import re
    v = DR.view(dw, d["view"])
    want = 2 * q["r"]
    L_paper = want * DR.vscale(dw, v)
    texts = []
    for it in sh.items:
        if it[0] == "text" and it[9] == "DIM" and str(it[3]).startswith("Ø"):
            m = re.match(r"Ø\s*([0-9]+(?:\.[0-9]+)?)", str(it[3]))
            if m and abs(float(m.group(1)) - want) < 0.05 + 1e-3 * want:
                texts.append((it[1], it[2]))
    if not texts:
        return None
    best = None
    for it in sh.items:
        if it[0] != "line" or it[5] != "DIM" or len(it[1]) != 2:
            continue
        a, b = it[1]
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        if ln < 1e-6 or abs(ln - L_paper) > 0.05 + 0.01 * L_paper:
            continue
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        # 글자와 가까운 것(글이 옆으로 비켜 나도 30 mm 안) · 데이텀 자리(원통 옆)와 가까운 것
        dt = min(math.hypot(mx - x, my - y) for x, y in texts)
        if dt > 30:
            continue
        df = min(math.hypot(a[0] - foot[0], a[1] - foot[1]), math.hypot(b[0] - foot[0], b[1] - foot[1]))
        key = (round(dt, 1) > 8, df)
        if best is None or key < best[0]:
            best = (key, a, b)
    if best is None:
        return None
    _, a, b = best
    side = d.get("side", 1)
    # 끝 고르기: 원통 옆선 자리(foot)와 같은 쪽 끝, 같으면 오른쪽 · 위쪽
    da = (a[0] - foot[0]) * nrm[0] + (a[1] - foot[1]) * nrm[1]
    db = (b[0] - foot[0]) * nrm[0] + (b[1] - foot[1]) * nrm[1]
    end, other = (b, a) if (db, b[0] + b[1]) >= (da, a[0] + a[1]) else (a, b)
    if side < 0 and abs(da - db) < 1e-6:
        end, other = other, end
    u = (end[0] - other[0], end[1] - other[1]); n = math.hypot(*u)
    return (end[0], end[1]), (u[0] / n, u[1] / n)


def _ext_foot(sh, dw, doc, d):
    """면 데이텀 기호를 면 연장선 위 바깥(면 끝에서 5 · 8 · 11 mm)에 놓을 자리. 돌려줌 = (발, 방향, 줄기 길이, 면 끝) 또는 None."""
    r0 = _datum_foot(dw, doc, dict(d, fu=0.0)); r1 = _datum_foot(dw, doc, dict(d, fu=1.0))
    if not r0 or not r1:
        return None
    e0, e1, direc = r0[0], r1[0], r0[1]
    span = math.hypot(e1[0] - e0[0], e1[1] - e0[1])
    if span < 1e-6:
        return None
    t = ((e1[0] - e0[0]) / span, (e1[1] - e0[1]) / span)
    for gap in (5.0, 8.0, 11.0):
        for edge, sgn in ((e0, -1), (e1, 1)) if d.get("fu", 0.5) <= 0.5 else ((e1, 1), (e0, -1)):
            foot = (edge[0] + t[0] * sgn * gap, edge[1] + t[1] * sgn * gap)
            L = _free_len(sh, foot, direc, (4.0, 7.0, 11.0))
            if L:
                return foot, direc, L, edge
    return None


def draw_datums(sh, dw, doc):
    """편집한 데이텀을 그린다. 돌려줌 = (주기 글, 떨어진 글자)."""
    notes, lost = [], []
    for d in _gdt(dw)["datums"]:
        try:
            r = _datum_foot(dw, doc, d)
        except DR.DraftError:
            r = None
        if r is None:
            d["status"] = "lost"; lost.append(d["letter"])
            at = d.get("last")
            if at:
                i0 = len(sh.items); DA.datum_symbol(sh, at[0], d["letter"], tuple(at[1]))
                sh.text(at[0][0] + 2, at[0][1] + 2, "떨어짐", 2.5, color=LOST, layer="DIM"); _recolor(sh, i0, LOST)
            notes.append(f"{d['letter']}: {d['name']} (떨어짐)")
            continue
        foot, direc, _, q = r
        dd = _dia_dim_end(sh, dw, doc, d, q, foot, direc) if q["t"] == "CYLINDER" else None
        if dd:   # 축 데이텀 → Ø 치수선 끝(줄기는 치수선과 한 줄)
            foot, direc = dd
            L = _free_len(sh, foot, direc, (4.0, 7.0, 11.0)) or next(
                (x for x in (16.0, 22.0, 28.0) if _free_len(sh, foot, direc, (x,), stem=False)), 4.0)
            d["status"] = "ok"; d["sig"] = q; d["last"] = [list(foot), list(direc)]; d["at_dim"] = True
            DA.datum_symbol(sh, foot, d["letter"], direc, L)
            notes.append(f"{d['letter']}: {d['name']}")
            continue
        d.pop("at_dim", None)
        L = _free_len(sh, foot, direc)
        if L is None:   # 그 자리가 막혔으면 같은 면 다른 자리(가까운 것부터)
            fu0 = d.get("fu", 0.5)
            for fu in sorted((0.15, 0.25, 0.35, 0.65, 0.75, 0.85), key=lambda t: abs(t - fu0)):
                r2 = _datum_foot(dw, doc, dict(d, fu=fu)); L = r2 and _free_len(sh, r2[0], r2[1])
                if L:
                    foot, direc = r2[0], r2[1]; break
            ext = None if L or q["t"] == "CYLINDER" else _ext_foot(sh, dw, doc, d)
            if ext:   # 면 위가 다 막혔으면 면 연장선 위(면 끝 바깥)에 — 연장선을 그어 이음
                foot, direc, L, edge = ext
                sh.line([edge, (foot[0] + (foot[0] - edge[0]) / max(math.hypot(foot[0] - edge[0], foot[1] - edge[1]), 1e-9) * 2.5,
                                foot[1] + (foot[1] - edge[1]) / max(math.hypot(foot[0] - edge[0], foot[1] - edge[1]), 1e-9) * 2.5)],
                        0.18, color=D.GREEN, layer="DIM")
            if not L:   # 면 위 어디도 막혔으면 줄기를 길게(틀 너머로)
                foot, direc = r[0], r[1]
                L = next((x for x in (16.0, 22.0, 28.0, 34.0, 40.0) if _free_len(sh, foot, direc, (x,), stem=False)), 7.0)
        d["status"] = "ok"; d["sig"] = q; d["last"] = [list(foot), list(direc)]
        DA.datum_symbol(sh, foot, d["letter"], direc, L)
        notes.append(f"{d['letter']}: {d['name']}")
    return notes, lost


# ───────── 그리기 · 트리(감싸기) ─────────
_o_render, _o_dimension, _o_tree, _o_draw_item = DR._render, DR._dimension, DR.tree, DM.draw_item


def _dimension(dw, doc, sh, maps):
    g = _gdt(dw)
    if not g:
        return _o_dimension(dw, doc, sh, maps)
    have = {d["letter"] for d in g["datums"]}
    o_sym, o_frame = DA.datum_symbol, DA.gdt_frame
    bad, used = [], set()
    try:
        selfk = {k for k, _ in self_refs(dw, doc)}
    except Exception:
        selfk = set()

    def frame(sh_, x, y, kind, tol, refs=(), dia=False, color="black"):
        refs = tuple(g["frames"].get(kind, refs)); used.update(refs)
        if any(r not in have for r in refs) or kind in selfk:   # 없는 데이텀 · 자기 면 기준 → 빨강
            bad.append(kind); i0 = len(sh_.items)
            out = o_frame(sh_, x, y, kind, tol, refs, dia, LOST); _recolor(sh_, i0, LOST)
            return out
        return o_frame(sh_, x, y, kind, tol, refs, dia, color)
    DA.datum_symbol = lambda *a, **k: None      # 자동 데이텀 기호는 빼고 편집한 것만
    DA.gdt_frame = frame
    try:
        dims, gdts, _ = _o_dimension(dw, doc, sh, maps)
    finally:
        DA.datum_symbol, DA.gdt_frame = o_sym, o_frame
    notes, lost = draw_datums(sh, dw, doc)
    sh._datum_state = {"lost": lost, "bad_frames": bad, "self_ref": sorted(selfk), "used": sorted(used)}
    return dims, gdts, notes


def draw_item(sh, dw, it):
    i0 = len(sh.items)
    out = _o_draw_item(sh, dw, it)
    if it.get("lost"):
        _recolor(sh, i0, LOST)
        if out:
            p = out[0]; sh.text(p[0] + 1.5, p[1] + 1.5, "떨어짐", 2.5, color=LOST, layer="DIM")
    return out


def _render(dw, doc):
    S = DR.sheet(dw); lost = 0
    _fresh()
    for v in S["views"]:
        if v["type"] != "detail":
            lost += sync_breaks(dw, doc, v)
    _fresh()
    lost += sync_items(dw, doc)
    o_settle = DA.settle_labels; nc = [0]

    def settle(sh_, lbl):   # 중심선은 글 자리 잡기(뷰 이름 · 겹침 피하기) 전에 — 글이 중심선을 비켜 간다
        nc[0] = draw_centerlines(sh_, dw, doc)
        return o_settle(sh_, lbl)
    DA.settle_labels = settle
    try:
        sh = _o_render(dw, doc)
    finally:
        DA.settle_labels = o_settle
    for v in S["views"]:   # 부분 단면 이름표를 잃은 것은 테두리를 빨갛게
        for bo in v.get("breakouts") or []:
            if (bo.get("tag") or {}).get("status") == "lost":
                Pv = DR.P(dw, doc, v); c = Pv(*bo["pts"][0])
                sh.text(c[0] + 1, c[1] + 1, "떨어짐", 2.5, color=LOST, layer="DIM")
    nc = nc[0]
    st = getattr(sh, "_datum_state", None) or {"lost": [], "bad_frames": []}
    sh.meta.update(centerlines=nc, detached=lost + len(st["lost"]), datum_lost=st["lost"], bad_frames=st["bad_frames"],
                   self_ref=st.get("self_ref", []), unused_datums=unused_datums(dw, sh))
    if _gdt(dw):
        sh.meta["datums"] = [f"{d['letter']}: {d['name']}" for d in _gdt(dw)["datums"]]
    sh.meta["tree"] = [t for _, t, _ in tree(dw)]
    return sh


def tree(dw):
    out = []
    for depth, text, vid in _o_tree(dw):
        if vid:
            v = next((o for s in dw["sheets"] for o in s["views"] if o["id"] == vid), None)
            if v is not None:
                n = sum(1 for bo in v.get("breakouts") or [] if (bo.get("tag") or {}).get("status") == "lost")
                n += sum(1 for s in dw["sheets"] for it in s.get("sketch", []) if it.get("view") == vid and it.get("lost"))
                if n:
                    text += f"  ⚠ 떨어짐 {n}"
                if v.get("centerlines") is False:
                    text += "  (중심선 끔)"
        out.append((depth, text, vid))
    g = _gdt(dw)
    if g:
        out.append((1, "데이텀(Datum) " + " · ".join(d["letter"] + ("⚠" if d.get("status") == "lost" else "") for d in g["datums"]), None))
        for k, fr in g["frames"].items():
            out.append((2, f"{DA.SYM_NAMES.get(k, k)} | " + (" | ".join(fr) if fr else "데이텀 없음"), None))
    return out


DR._render = _render
DR._dimension = _dimension
DR.tree = tree
DM.draw_item = draw_item
