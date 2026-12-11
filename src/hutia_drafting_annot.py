# 휴티아 도면 보강 3(김호철 2026-12-11) — 카티아 Drafting 의 Weld Symbol · Hole Table · Breakout View 완성.
# hutia_drafting 끝(hutia_drafting_plus import 뒤)에 import 한 줄로 붙는다. DM.draw_item · pick_item · edit_item · _cut_solid · add_breakout · _render 를 감싼다.
#
#   용접 기호(Weld Symbol, KS B 0052 · ISO 2553 기준 — 화살표 쪽 = 기선 아래, 반대쪽 = 기선 위)
#       add_weld(dw, tip, knee, view=None, wtype="fillet", side="arrow", size="", length="", all_around=False, field=False, tail="")
#       tip = 화살표 끝(이음매), knee = 기선이 시작하는 꺾인 곳(종이 mm). 기선은 tip 반대쪽으로 REF_L 만큼.
#       wtype: fillet 필렛 · v V형 · bevel 베벨(한쪽 V) · square I형 · spot 점 · plug 플러그 · seam 심
#       side: arrow(화살표 쪽) · other(반대쪽) · both(양쪽 — 점 · 심은 기선 위 가운데)
#       size = 다리 길이 · 목 두께 글(예 「5」 「a4」), length = 길이 · 피치 글(예 「50」 「4×50(100)」), 둘레 용접(○) · 현장 용접(깃발), 꼬리 글(공정 · 참고)
#   구멍 표(Hole Table, 도면 작업대 뷰에서) — 뷰 방향과 나란한 구멍(원통 면)을 3D 에서 찾아 표 · 기호(A1 …)를 단다.
#       add_hole_table(dw, doc, vid, at, origin="corner")   at = 표 왼쪽 위(종이 mm). origin: corner(뷰 외형 왼쪽 아래) · center
#       표는 그릴 때마다 3D 에서 다시 읽는다 — 구멍을 더하거나 옮기면 표 · 기호가 같이 바뀐다. 같은 지름 · 깊이는 같은 글자.
#       hole_rows(dw, doc, vid, origin) = [{"tag", "x", "y", "dia", "depth"(None = 관통), "c"(종이 점), "r"(종이 반지름)}…]
#   부분 단면 완성(Breakout View)
#       add_breakout(…, depth="hole")  깊이 = 테두리 안을 지나는 구멍 축(뷰 방향과 직각인 구멍)까지 — 구멍 속을 반으로 갈라 보인다.
#                                       3D 가 바뀌면 구멍 축을 다시 찾는다(bo["depth_to"] = "hole").
#       edit_breakout(dw, doc, vid, i, depth=…, pts=…) · delete_breakout(dw, vid, i)  — 하나씩 고치기 · 지우기(전에는 다 지우기만 됨)
import math
import string

import cadquery as cq

import hutia_drafting as DR
import hutia_drafting_more as DM
import hutia_drawing as D
import hutia_drawing_dims as DD

THIN = 0.18
REF_L = 22.0        # 기선 길이(종이 mm)
SYM_AT = 10.0       # 꺾인 곳에서 기호 가운데까지
SYM_H = 3.2         # 기호 높이
WTYPES = {"fillet": "필렛", "v": "V형 맞대기", "bevel": "베벨(한쪽 V)", "square": "I형 맞대기", "spot": "점 용접", "plug": "플러그", "seam": "심 용접"}
SIDES = {"arrow": "화살표 쪽", "other": "반대쪽", "both": "양쪽"}
ON_LINE = ("spot", "seam")       # 기선 위 가운데에 걸치는 기호
ORIGINS = {"corner": "뷰 외형 왼쪽 아래", "center": "뷰 외형 가운데"}


class DraftError(DR.DraftError):
    pass


# ───────── 용접 기호 ─────────
def _check_weld(wtype, side):
    if wtype not in WTYPES:
        raise DraftError(f"용접 종류는 {' · '.join(WTYPES)} 가운데 하나")
    if side not in SIDES:
        raise DraftError(f"용접 쪽은 {' · '.join(SIDES)} 가운데 하나")


def add_weld(dw, tip, knee, view=None, wtype="fillet", side="arrow", size="", length="", all_around=False, field=False, tail=""):
    if math.dist(tip, knee) < 2.0:
        raise DraftError("용접 기호: 화살표 끝과 꺾인 곳이 너무 가깝습니다(2 mm 이상)")
    _check_weld(wtype, side)
    it = {"kind": "weld", "view": view, "p": DM._rel(dw, view, tip), "q": DM._rel(dw, view, knee), "wtype": wtype, "side": side,
          "size": str(size or ""), "length": str(length or ""), "all_around": bool(all_around), "field": bool(field), "tail": str(tail or "")}
    DM._add(dw, it); dw["steps"][-1] = "Weld Symbol"
    return it


def weld_label(it):
    sd = "양쪽" if it["side"] == "both" else SIDES[it["side"]]
    s = f"{WTYPES[it['wtype']]} · {sd}"
    if it.get("size"):
        s += f" · {it['size']}"
    if it.get("length"):
        s += f" × {it['length']}"
    if it.get("all_around"):
        s += " · 둘레"
    if it.get("field"):
        s += " · 현장"
    return s


def _sym(wtype, h):
    """기호 꼴(기선 위쪽 기준, u = 기선 방향, s = 위로) — 선 목록."""
    w = 0.6 * h
    if wtype == "fillet":
        return [[(-w, 0), (-w, h), (w, 0)]]
    if wtype == "v":
        return [[(-w, h), (0, 0), (w, h)]]
    if wtype == "bevel":
        return [[(-w / 2, h), (-w / 2, 0)], [(-w / 2, 0), (w, h)]]
    if wtype == "square":
        return [[(-w / 2, 0), (-w / 2, h)], [(w / 2, 0), (w / 2, h)]]
    if wtype == "plug":
        return [[(-w, 0), (-w, 0.7 * h), (w, 0.7 * h), (w, 0)]]
    return []


def _weld_geo(dw, it):
    tip, knee = DM.abs_pt(dw, it, "p"), DM.abs_pt(dw, it, "q")
    dx = 1.0 if knee[0] >= tip[0] else -1.0
    end = (knee[0] + dx * REF_L, knee[1])
    return tip, knee, end, dx


def draw_weld(sh, dw, it):
    tip, knee, end, dx = _weld_geo(dw, it)
    g = D.GREEN
    sh.line([tip, knee, end], THIN, color=g, layer="WELD")
    sh.arrow(tip, knee, 2.5)
    cx = knee[0] + dx * SYM_AT
    h = SYM_H
    sides = [1, -1] if it["side"] == "both" else ([-1] if it["side"] == "arrow" else [1])
    if it["wtype"] in ON_LINE:
        r = h / 2
        sh.line(DM._arc_pts((cx, knee[1]), r, 0, 360, 40), THIN, color=g, layer="WELD")
        if it["wtype"] == "seam":
            for yy in (knee[1] + r * 0.45, knee[1] - r * 0.45):
                sh.line([(cx - r * 1.6, yy), (cx + r * 1.6, yy)], THIN, color=g, layer="WELD")
        sides_txt = [1]
    else:
        for s in sides:
            for poly in _sym(it["wtype"], h):
                sh.line([(cx + a, knee[1] + s * b) for a, b in poly], THIN, color=g, layer="WELD")   # 수직 다리는 늘 왼쪽(ISO 2553)
        sides_txt = sides
    for s in sides_txt:   # 크기는 기호 왼쪽, 길이는 기호 오른쪽(화살 방향과 상관없이 — ISO 2553)
        va = "bottom" if s > 0 else "top"
        yy = knee[1] + s * 0.6
        if it.get("size"):
            sh.text(cx - (0.6 * h + 1.0), yy, it["size"], 2.5, "right", va, 0.0, g, "WELD")
        if it.get("length"):
            sh.text(cx + (0.6 * h + 1.0), yy, it["length"], 2.5, "left", va, 0.0, g, "WELD")
    if it.get("all_around"):
        sh.line(DM._arc_pts(knee, 1.4, 0, 360, 32), THIN, color=g, layer="WELD")
    if it.get("field"):
        top = (knee[0], knee[1] + 5.0)
        sh.line([knee, top], THIN, color=g, layer="WELD")
        sh.fill([top, (knee[0] + dx * 3.0, top[1] - 1.0), (knee[0], top[1] - 2.0)], g, "WELD")
    if it.get("tail"):
        sh.line([(end[0] + dx * 2.5, end[1] + 2.0), end, (end[0] + dx * 2.5, end[1] - 2.0)], THIN, color=g, layer="WELD")
        sh.text(end[0] + dx * 3.5, end[1], it["tail"], 2.5, "left" if dx > 0 else "right", "center", 0.0, g, "WELD")
    return [tip, knee, end]


# ───────── 구멍 표(도면 작업대) ─────────
def _cyl(face):
    c = face._geomAdaptor().Cylinder()
    ax = c.Axis(); d = ax.Direction(); o = ax.Location()
    return (o.X(), o.Y(), o.Z()), (d.X(), d.Y(), d.Z()), c.Radius()


def _t_range(face, o, d):
    ts = [DR._dot((p.x - o[0], p.y - o[1], p.z - o[2]), d) for p in (v.Center() for v in face.Vertices())]
    if not ts:
        bb = face.BoundingBox()
        ts = [DR._dot((x - o[0], y - o[1], z - o[2]), d) for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)]
    return min(ts), max(ts)


def _holes3d(solid, v, parallel=True):
    """뷰 방향과 나란한(parallel) 또는 직각인 구멍 원통 → [{"o", "d", "r", "t0", "t1", "thru"}…] (같은 축 · 반지름은 합침)."""
    sv = solid.val()
    groups = {}
    for f in sv.Faces():
        if f.geomType() != "CYLINDER":
            continue
        o, d, r = _cyl(f)
        cs = abs(DR._dot(d, v["dir"]))
        if (parallel and abs(cs - 1) > 1e-3) or (not parallel and cs > 1e-3):
            continue
        t0, t1 = _t_range(f, o, d)
        if t1 - t0 < 1e-6:
            continue
        # 축 위 점을 기준 꼴로(축 방향 성분 0) — 같은 축끼리 같은 열쇠
        k = DR._dot(o, d); base = tuple(o[i] - k * d[i] for i in range(3)); t0, t1 = t0 + k, t1 + k
        sg = 1.0 if (d[0], d[1], d[2]) >= (0, 0, 0) else -1.0
        dd = tuple(sg * x for x in d)
        if sg < 0:
            t0, t1 = -t1, -t0
        key = tuple(round(x, 3) for x in base) + tuple(round(x, 4) for x in dd) + (round(r, 4),)
        g = groups.setdefault(key, {"o": base, "d": dd, "r": r, "t0": t0, "t1": t1})
        g["t0"] = min(g["t0"], t0); g["t1"] = max(g["t1"], t1)
    out = []
    for g in groups.values():
        o, d, r = g["o"], g["d"], g["r"]
        mid = [o[i] + d[i] * (g["t0"] + g["t1"]) / 2 for i in range(3)]
        if sv.isInside(cq.Vector(*mid)):
            continue                     # 속이 찬 기둥(보스) — 구멍 아님
        g["thru"] = _thru(sv, o, d, r, g["t0"], g["t1"])
        out.append(g)
    return out


def _thru(sv, o, d, r, t0, t1, n=8):
    """양 끝 바로 밖 고리(반지름 0.9)가 모두 비어 있으면 관통."""
    a = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = DR._cross(d, a)
    L = math.sqrt(sum(x * x for x in u)); u = tuple(x / L for x in u)
    w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    for t in (t0 - 0.05, t1 + 0.05):
        for k in range(n):
            ang = 2 * math.pi * k / n
            p = [o[i] + d[i] * t + 0.9 * r * (math.cos(ang) * u[i] + math.sin(ang) * w[i]) for i in range(3)]
            if sv.isInside(cq.Vector(*p)):
                return False
    return True


def hole_rows(dw, doc, vid, origin="corner"):
    v = DR.view(dw, vid)
    if origin not in ORIGINS:
        raise DraftError(f"구멍 표 기준은 {' · '.join(ORIGINS)} 가운데 하나")
    solid, _ = DR.solid_of(doc, dw)
    g = DR.geometry(dw, doc, v); x0, y0, x1, y1 = g["bounds"]
    o2 = (x0, y0) if origin == "corner" else ((x0 + x1) / 2, (y0 + y1) / 2)
    Pv = DR.P(dw, doc, v); s = DR.vscale(dw, v)
    hs = []
    for hh in _holes3d(solid, v, parallel=True):
        c2 = DR.to2d(v, hh["o"])
        hs.append((round(2 * hh["r"], 4), None if hh["thru"] else round(hh["t1"] - hh["t0"], 4), c2, hh["r"]))
    # 같은 지름 · 깊이 = 같은 글자(큰 지름부터), 그 안에서 X 다음 Y
    kinds = sorted({(a, b) for a, b, _, _ in hs}, key=lambda k: (-k[0], k[1] is None, k[1] or 0))
    L = string.ascii_uppercase
    rows = []
    for gi, kd in enumerate(kinds):
        tag0 = L[gi] if gi < 26 else L[gi // 26 - 1] + L[gi % 26]
        pts = sorted([h for h in hs if (h[0], h[1]) == kd], key=lambda h: (round(h[2][0], 3), round(h[2][1], 3)))
        for i, (dia, dep, c2, r) in enumerate(pts):
            rows.append({"tag": f"{tag0}{i + 1}", "x": c2[0] - o2[0], "y": c2[1] - o2[1], "dia": dia, "depth": dep,
                         "qty": len(pts), "c": Pv(*c2), "r": r * s})
    return rows


def add_hole_table(dw, doc, vid, at, origin="corner"):
    v = DR.view(dw, vid)
    if v["type"] == "detail":
        raise DraftError("상세도에는 구멍 표를 달 수 없습니다 — 부모 뷰를 고르세요")
    rows = hole_rows(dw, doc, vid, origin)
    if not rows:
        raise DraftError(f"{vid} 에서 동그랗게 보이는 구멍이 없습니다 — 구멍 축과 나란히 보는 뷰(평면도 등)를 고르세요")
    it = {"kind": "holetable", "view": None, "src": vid, "p": [float(at[0]), float(at[1])], "origin": origin, "rows": rows}
    DM._add(dw, it); dw["steps"][-1] = "Hole Table"
    return it


HT_W = DD.HT_W + [14]          # 기호 · X · Y · 지름 · 깊이 · 개수


def hole_table_qty(sh, rows, at, origin_label):
    """DD.hole_table 에 「개수」 칸을 더한 판 — 같은 글자(같은 지름 · 깊이) 묶음의 첫 줄에 그 묶음 개수(김일 2026-12-11).
    옛 기록(qty 없음)은 표 안의 같은 글자 줄을 세어 채운다."""
    cnt = {}
    for r in rows:
        cnt[r["tag"].rstrip("0123456789")] = cnt.get(r["tag"].rstrip("0123456789"), 0) + 1
    shown = rows[:DD.HT_MAX]
    more = len(rows) - len(shown)
    n = 2 + len(shown) + (1 if more else 0)
    w = sum(HT_W); h = n * DD.HT_RH
    x0, ytop = at
    y = ytop
    sh.rect(x0, ytop - h, x0 + w, ytop, 0.35, "TABLE")
    y -= DD.HT_RH
    sh.line([(x0, y), (x0 + w, y)], 0.35, layer="TABLE")
    sh.text(x0 + 1.5, y + 1.8, f"구멍 표  ({origin_label})", 3.0, layer="TABLE")
    body = [["기호", "X", "Y", "지름", "깊이", "개수"]]
    seen = set()
    for r in shown:
        g = r["tag"].rstrip("0123456789")
        q = "" if g in seen else str(r.get("qty") or cnt[g]); seen.add(g)
        body.append([r["tag"], D._n(r["x"]), D._n(r["y"]), "Ø" + D._n(r["dia"]),
                     "관통" if r["depth"] is None else D._n(r["depth"]), q])
    if more:
        body.append([f"외 {more}개", "", "", "", "", ""])
    for i, vals in enumerate(body):
        y -= DD.HT_RH
        sh.line([(x0, y), (x0 + w, y)], 0.35 if i else 0.5, layer="TABLE")
        x = x0
        for j, (cw, v) in enumerate(zip(HT_W, vals)):
            if j:
                sh.line([(x, y), (x, y + DD.HT_RH)], 0.35, layer="TABLE")
            sh.text(x + cw - 1.5 if (i and j and v and v[0] != "외") else x + 1.5, y + 1.8, v, 3.0,
                    "right" if (i and j) else "left", layer="TABLE")
            x += cw
    return (x0, ytop - h, x0 + w, ytop)


def draw_holetable(sh, dw, it):
    rows = it.get("rows") or []
    lab = f"기준: {ORIGINS.get(it.get('origin'), '')} · {it.get('src')}"
    if it.get("lost"):
        lab = f"⚠ 뷰 {it.get('src')} 없음 — 마지막 값"
    box = hole_table_qty(sh, [dict(r) for r in rows], tuple(it["p"]), lab)
    if not it.get("lost"):
        for r in rows:
            c = r["c"]; rr = r["r"]
            sh.text(c[0] + rr * 0.7071 + 0.8, c[1] + rr * 0.7071 + 0.8, r["tag"], 2.5, "left", "bottom", 0, D.GREEN, "DIM")
    x0, y0, x1, y1 = box
    it["box"] = [x0, y0, x1, y1]
    return [(x0, y1), (x1, y1), (x1, y0), (x0, y0)]


# ───────── 부분 단면 완성 ─────────
def _in_poly(p, poly):
    x, y = p; inside = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def hole_depth(dw, doc, v, pts):
    """테두리 pts(뷰 2D) 안을 지나는 구멍 축(뷰 방향과 직각) 가운데 보는 쪽에서 가장 가까운 것까지의 깊이."""
    solid, _ = DR.solid_of(doc, dw)
    front, back = DM._depth_range(dw, doc, v)
    best = None
    for hh in _holes3d(solid, v, parallel=False):
        o, d = hh["o"], hh["d"]
        hit = False
        for k in range(21):
            t = hh["t0"] + (hh["t1"] - hh["t0"]) * k / 20
            if _in_poly(DR.to2d(v, tuple(o[i] + d[i] * t for i in range(3))), pts):
                hit = True; break
        if not hit:
            continue
        dep = front - DR._dot(o, v["dir"])
        if 1e-6 < dep < front - back - 1e-6 and (best is None or dep < best):
            best = dep
    return best


def _bo_view(dw, doc, vid):
    v = DR.view(dw, vid)
    if not v.get("breakouts"):
        raise DraftError(f"{vid} 에 부분 단면이 없습니다")
    return v


def edit_breakout(dw, doc, vid, i, depth="keep", pts=None):
    v = _bo_view(dw, doc, vid); bos = v["breakouts"]
    if not 0 <= i < len(bos):
        raise DraftError(f"부분 단면 번호는 0 ~ {len(bos) - 1}")
    bo = bos[i]
    if pts is not None:
        pts = [[float(x), float(y)] for x, y in pts]
        if len(pts) < 3 or abs(DM._area(pts)) < 1e-6:
            raise DraftError("부분 단면 테두리는 넓이가 있는 점 셋 이상")
        bo["pts"] = pts
    if depth != "keep":
        front, back = DM._depth_range(dw, doc, v)
        if depth == "hole":
            dd = hole_depth(dw, doc, v, bo["pts"])
            if dd is None:
                raise DraftError("테두리 안을 지나는 구멍 축이 없습니다(뷰 방향과 직각인 구멍)")
            bo["depth"], bo["depth_to"] = dd, "hole"
        else:
            if depth is not None and not (0 < float(depth) < front - back):
                raise DraftError(f"깊이는 0 ~ {front - back:.1f} mm 사이로 주세요")
            bo["depth"] = None if depth is None else float(depth); bo.pop("depth_to", None)
    elif bo.get("depth_to") == "hole":
        dd = hole_depth(dw, doc, v, bo["pts"])
        if dd is not None:
            bo["depth"] = dd
    dw["steps"].append("Breakout View (edit)")
    return bo


def delete_breakout(dw, vid, i):
    v = DR.view(dw, vid); bos = v.get("breakouts") or []
    if not 0 <= i < len(bos):
        raise DraftError("지울 부분 단면 번호가 없습니다")
    bos.pop(i)
    if not bos:
        v.pop("breakouts", None)
    return len(bos)


_o_add_breakout = DM.add_breakout


def add_breakout(dw, doc, vid, pts, depth=None):
    if depth != "hole":
        return _o_add_breakout(dw, doc, vid, pts, depth)
    v = DR.view(dw, vid)
    pp = [[float(x), float(y)] for x, y in pts]
    dd = hole_depth(dw, doc, v, pp)
    if dd is None:
        raise DraftError("테두리 안을 지나는 구멍 축이 없습니다(뷰 방향과 직각인 구멍) — 깊이를 숫자로 주세요")
    v = _o_add_breakout(dw, doc, vid, pts, dd)
    v["breakouts"][-1]["depth_to"] = "hole"
    return v


_o_cut_solid = DM._cut_solid


def _cut_solid(dw, doc, v, wave=False):
    """「구멍 축까지」 부분 단면은 자를 때마다 3D 에서 축을 다시 찾는다(모양이 바뀌면 따라감)."""
    if any(bo.get("depth_to") == "hole" for bo in v.get("breakouts") or []):
        for bo in v["breakouts"]:
            if bo.get("depth_to") == "hole":
                try:
                    dd = hole_depth(dw, doc, v, bo["pts"])
                except Exception:
                    dd = None
                if dd is not None:
                    bo["depth"] = dd
    return _o_cut_solid(dw, doc, v, wave)


# ───────── 감싸기 ─────────
_o_draw_item, _o_pick_item, _o_edit_item, _o_render = DM.draw_item, DM.pick_item, DM.edit_item, DR._render


def draw_item(sh, dw, it):
    k = it.get("kind")
    if k == "weld":
        return draw_weld(sh, dw, it)
    if k == "holetable":
        return draw_holetable(sh, dw, it)
    return _o_draw_item(sh, dw, it)


def pick_item(dw, x, y, tol=1.5):
    for it in DM._items(dw):
        if it.get("kind") == "weld":
            tip, knee, end, _ = _weld_geo(dw, it)
            if min(DM._seg_d((x, y), tip, knee), DM._seg_d((x, y), knee, end)) <= tol:
                return it["id"]
        elif it.get("kind") == "holetable" and it.get("box"):
            x0, y0, x1, y1 = it["box"]
            if x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol:
                return it["id"]
    return _o_pick_item(dw, x, y, tol)


WELD_KEYS = ("wtype", "side", "size", "length", "all_around", "field", "tail")


def edit_item(dw, doc, gid, **kw):
    it = DM.item(dw, gid)
    if it.get("kind") == "weld":
        for k, v in kw.items():
            if k in ("p", "q"):
                it[k] = DM._rel(dw, it.get("view"), v)
            elif k in ("all_around", "field"):
                it[k] = bool(v)
            elif k in WELD_KEYS:
                it[k] = "" if v is None else str(v)
            else:
                raise DraftError(f"용접 기호에서 고칠 수 없는 칸: {k}")
        _check_weld(it["wtype"], it["side"])
        return it
    if it.get("kind") == "holetable":
        for k, v in kw.items():
            if k == "origin":
                if v not in ORIGINS:
                    raise DraftError(f"구멍 표 기준은 {' · '.join(ORIGINS)} 가운데 하나")
                it["origin"] = v
            elif k == "p":
                it["p"] = [float(v[0]), float(v[1])]
            else:
                raise DraftError(f"구멍 표에서 고칠 수 없는 칸: {k}")
        it["rows"] = hole_rows(dw, doc, it["src"], it["origin"])
        return it
    return _o_edit_item(dw, doc, gid, **kw)


def _render(dw, doc):
    S = DR.sheet(dw)
    for it in S.get("sketch", []):          # 구멍 표: 그리기 전에 3D 에서 다시 읽기
        if it.get("kind") == "holetable":
            try:
                it["rows"] = hole_rows(dw, doc, it["src"], it.get("origin", "corner")); it.pop("lost", None)
            except DR.DraftError:
                it["lost"] = True
    sh = _o_render(dw, doc)
    sh.meta["welds"] = sum(1 for it in S.get("sketch", []) if it.get("kind") == "weld")
    sh.meta["hole_tables"] = sum(1 for it in S.get("sketch", []) if it.get("kind") == "holetable")
    return sh


DM.draw_item = draw_item
DM.pick_item = pick_item
DM.edit_item = edit_item
DM._cut_solid = _cut_solid
DM.add_breakout = add_breakout
DR._render = _render
DM.edit_breakout = edit_breakout
DM.delete_breakout = delete_breakout
