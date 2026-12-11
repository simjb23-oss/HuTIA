# 휴티아 도면 — 연속 치수 · 누적 치수(병렬 · 누진) · 구멍 표
# 담당: 조태산(2026-12-11). hutia_drawing 은 고치지 않고, 그 Sheet 위에 그릴 것을 더 넣는다.
#
#   연속 치수(chain)   : 기준 끝 → 다음 점 → 다음 점 … 이웃끼리 한 줄로 이어 잰다.
#   병렬 치수(baseline): 모든 점을 한 기준 끝에서 잰다. 치수선을 한 칸씩 띄워 쌓는다.
#   누진 치수(ordinate): 병렬 치수를 한 줄로 — 기점(작은 원) 0 에서 점마다 화살표, 값은 치수 보조선 끝에(KS B 0001).
#   구멍 표(hole table): 구멍마다 기호(A1, A2, B1 …)를 달고, 표에 X · Y(기준 구석에서) · 지름 · 깊이를 적는다.
#
# 쓰는 법
#   sh = D.part_sheet(solid, ...)                       # 원래 도면
#   info = add_hole_table(sh, solid)                    # 평면도에 기호 + 표
#   add_position_dims(sh, solid, mode="chain")          # 평면도에 구멍 위치 연속 치수(또는 "baseline" · "ordinate")
#   또는 한 번에: part_sheet_plus(solid, hole_table=True, position_dims="ordinate", **part_sheet 인자)
#
# 낱개로(다른 뷰 · 다른 점들): chain_dims / baseline_dims / ordinate_dims(sh, P, pts, axis, ...)
#   P = 모델(뷰 좌표 u, v) → 종이(mm) 함수. pts = [(u, v)…]. 값은 모델 길이로 적는다(척도와 무관).
import math
import string

import cadquery as cq
import hutia_drawing as D

GREEN = D.GREEN
EXT_GAP = 1.0      # 치수 보조선이 형상에서 떨어지는 틈(종이 mm)
EXT_OVER = 1.5     # 치수 보조선이 치수선을 넘는 길이
STEP = 7.0         # 병렬 치수 줄 사이
TOL = 1e-3


# ───────── 공통 ─────────
def _uniq(vals, tol=TOL):
    out = []
    for v in sorted(vals):
        if not out or abs(v - out[-1]) > tol:
            out.append(v)
    return out


def _paper_pt(P, axis, a, other):
    return P(a, other) if axis == "x" else P(other, a)


def _ext(sh, frm, to, axis, color):
    """frm(형상 위 점) → to(치수선 위 점) 보조선. 틈 EXT_GAP, 넘침 EXT_OVER."""
    if axis == "x":
        sgn = 1 if to[1] >= frm[1] else -1
        a = (frm[0], frm[1] + sgn * EXT_GAP); b = (to[0], to[1] + sgn * EXT_OVER)
    else:
        sgn = 1 if to[0] >= frm[0] else -1
        a = (frm[0] + sgn * EXT_GAP, frm[1]); b = (to[0] + sgn * EXT_OVER, to[1])
    if (b[0] - a[0]) * (to[0] - frm[0]) + (b[1] - a[1]) * (to[1] - frm[1]) > 0:
        sh.line([a, b], 0.18, color=color, layer="DIM")


def _dim_seg(sh, pa, pb, axis, label, color, text_side=1):
    """치수선 pa–pb(같은 줄 위) + 양끝 화살표 + 가운데 글자. 짧으면 화살표를 바깥에서 안으로."""
    L = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
    sh.line([pa, pb], 0.18, color=color, layer="DIM")
    if L >= 7.0:
        sh.arrow(pa, pb, color=color); sh.arrow(pb, pa, color=color)
    else:  # 좁은 칸: 화살표를 밖에 두고 안쪽을 가리킨다
        ux, uy = (pb[0] - pa[0]) / (L or 1), (pb[1] - pa[1]) / (L or 1)
        sh.line([(pa[0] - ux * 4, pa[1] - uy * 4), pa], 0.18, color=color, layer="DIM")
        sh.line([pb, (pb[0] + ux * 4, pb[1] + uy * 4)], 0.18, color=color, layer="DIM")
        sh.arrow(pa, (pa[0] - ux * 4, pa[1] - uy * 4), color=color)
        sh.arrow(pb, (pb[0] + ux * 4, pb[1] + uy * 4), color=color)
    mx, my = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
    if axis == "x":
        sh.text(mx, my + 1.0 * text_side, label, 3.0, "center", "bottom" if text_side > 0 else "top", 0, color, "DIM")
    else:  # 세로 치수: 글자를 90° 돌려 왼쪽에서 읽는다
        sh.text(mx - 1.0, my, label, 3.0, "center", "bottom", 90, color, "DIM")


def _line_pos(P, pts, axis, side, gap):
    """치수선 자리(종이). x 축 치수는 점들 위/아래(side=+1 위), y 축 치수는 오른쪽/왼쪽(side=+1 오른쪽)."""
    paper = [P(u, v) for u, v in pts]
    if axis == "x":
        return (max(p[1] for p in paper) if side > 0 else min(p[1] for p in paper)) + side * gap
    return (max(p[0] for p in paper) if side > 0 else min(p[0] for p in paper)) + side * gap


def _stations(pts, axis, base):
    """축 방향 값 → 그 값을 가진 점(보조선 시작점). base 가 있으면 맨 앞에 넣는다."""
    k = 0 if axis == "x" else 1
    st = {}
    for p in pts:
        key = round(p[k] / TOL) * TOL
        hit = next((s for s in st if abs(s - p[k]) <= TOL), None)
        if hit is None:
            st[key] = p
    if base is not None and not any(abs(s - base[k]) <= TOL for s in st):
        st[base[k]] = base
    vals = sorted(st)
    return vals, st


LABEL_PITCH = 3.6  # 누진 치수 값 글자 사이 최소 간격(글자 높이 3 + 틈)
JOG = 3.0          # 벌린 글자를 잇는 꺾은 선 길이


def _spread(xs, pitch):
    """정렬된 자리 xs 를 순서를 지키며 서로 pitch 이상 떨어지게. 겹치는 덩어리는 원래 가운데를 중심으로 벌린다."""
    groups = [[x] for x in xs]
    pos = list(xs)
    changed = True
    while changed:
        changed = False
        out, gpos = [], []
        for g, p in zip(groups, pos):
            if out and p - (gpos[-1] + (len(out[-1]) - 1) * pitch) < pitch:
                m = out[-1] + g
                mean = sum(m) / len(m)
                out[-1] = m; gpos[-1] = mean - (len(m) - 1) * pitch / 2
                changed = True
            else:
                out.append(g); gpos.append(p)
        groups, pos = out, gpos
    res = []
    for g, p in zip(groups, pos):
        res += [p + i * pitch for i in range(len(g))]
    return res


# ───────── 연속 · 병렬 · 누진 치수 ─────────
def chain_dims(sh, P, pts, axis="x", base=None, side=1, gap=8.0, color=GREEN):
    """연속 치수. base(뷰 좌표 점)가 있으면 그 끝에서 시작. 돌려주는 것: 이웃 사이 값 목록(모델 mm)."""
    vals, st = _stations(pts, axis, base)
    if len(vals) < 2:
        return []
    pos = _line_pos(P, list(st.values()), axis, side, gap)
    on = []
    for v in vals:
        p = P(*st[v])
        q = (p[0], pos) if axis == "x" else (pos, p[1])
        _ext(sh, p, q, axis, color)
        on.append(q)
    out = []
    for i in range(len(vals) - 1):
        d = vals[i + 1] - vals[i]
        _dim_seg(sh, on[i], on[i + 1], axis, D._n(d), color, side)
        out.append(d)
    sh.meta_dims = getattr(sh, "meta_dims", []) + [("chain", axis, out)]
    return out


def baseline_dims(sh, P, pts, axis="x", base=None, side=1, gap=8.0, step=STEP, color=GREEN):
    """병렬(누적) 치수: 모든 점을 base 에서 잰다. base 가 없으면 가장 작은 값의 점. 돌려주는 것: base 에서의 값 목록."""
    vals, st = _stations(pts, axis, base)
    if len(vals) < 2:
        return []
    k = 0 if axis == "x" else 1
    b0 = base[k] if base is not None else vals[0]
    pos0 = _line_pos(P, list(st.values()), axis, side, gap)
    bp = P(*st[min(st, key=lambda s: abs(s - b0))])
    out = []
    targets = [v for v in vals if abs(v - b0) > TOL]
    # 기준에서 가까운 것부터 안쪽 줄에(선이 서로 엇갈리지 않게)
    targets.sort(key=lambda v: abs(v - b0))
    last = pos0 + side * step * (len(targets) - 1)
    _ext(sh, bp, (bp[0], last) if axis == "x" else (last, bp[1]), axis, color)
    for i, v in enumerate(targets):
        pos = pos0 + side * step * i
        p = P(*st[v])
        q = (p[0], pos) if axis == "x" else (pos, p[1])
        qb = (bp[0], pos) if axis == "x" else (pos, bp[1])
        _ext(sh, p, q, axis, color)
        _dim_seg(sh, qb, q, axis, D._n(abs(v - b0)), color, side)
        out.append(abs(v - b0))
    sh.meta_dims = getattr(sh, "meta_dims", []) + [("baseline", axis, out)]
    return out


def ordinate_dims(sh, P, pts, axis="x", base=None, side=1, gap=8.0, color=GREEN):
    """누진 치수(KS B 0001): 한 줄 치수선, 기점에 작은 원과 0, 점마다 화살표 하나, 값은 보조선 끝에 세워 적는다."""
    vals, st = _stations(pts, axis, base)
    if len(vals) < 2:
        return []
    k = 0 if axis == "x" else 1
    b0 = base[k] if base is not None else vals[0]
    pos = _line_pos(P, list(st.values()), axis, side, gap)
    bp = P(*st[min(st, key=lambda s: abs(s - b0))])
    o = (bp[0], pos) if axis == "x" else (pos, bp[1])
    _ext(sh, bp, o, axis, color)
    ends = []
    out = []
    for v in vals:
        p = P(*st[v])
        q = (p[0], pos) if axis == "x" else (pos, p[1])
        ends.append(q)
        if abs(v - b0) <= TOL:
            continue
        _ext(sh, p, q, axis, color)
        sh.arrow(q, o, color=color)
        out.append(v - b0)
    # 치수선: 가장 먼 두 끝까지
    sh.line([min(ends + [o]), max(ends + [o])], 0.18, color=color, layer="DIM")
    # 기점 기호(지름 2mm 원) + 0
    r = 1.0
    sh.line([(o[0] + r * math.cos(t / 16 * 2 * math.pi), o[1] + r * math.sin(t / 16 * 2 * math.pi)) for t in range(17)], 0.18, color=color, layer="DIM")
    # 값 글자가 서로 겹치면(점 사이가 글자 높이보다 좁으면) 글자 자리를 벌리고 꺾은 지시선으로 잇는다
    k = 0 if axis == "x" else 1
    want = [q[k] for q in ends]
    put = _spread(want, LABEL_PITCH)
    for v, q, w, u in zip(vals, ends, want, put):
        lab = D._n(abs(v - b0)) if abs(v - b0) > TOL else "0"
        jog = abs(u - w) > 1e-6
        tip = q[1 - k] + side * EXT_OVER                      # 보조선 끝(치수선 바깥)
        foot = tip + side * (JOG if jog else 0.0)               # 글자 시작
        if jog:
            a = (w, tip) if axis == "x" else (tip, w)
            b = (u, foot) if axis == "x" else (foot, u)
            sh.line([a, b], 0.13, color=color, layer="DIM")
        if axis == "x":  # 보조선 끝 쪽에 세워서(왼쪽에서 읽음)
            sh.text(u - 0.8, foot + side * 0.6, lab, 3.0, "left" if side > 0 else "right", "bottom", 90, color, "DIM")
        else:
            sh.text(foot + side * 0.6, u + 0.8, lab, 3.0, "left" if side > 0 else "right", "bottom", 0, color, "DIM")
    sh.meta_dims = getattr(sh, "meta_dims", []) + [("ordinate", axis, out)]
    return out


# ───────── 평면도 자리 다시 찾기 ─────────
def plan_map(solid, sh, section=True):
    """part_sheet 가 평면도를 놓은 자리와 같은 P(x, y) → 종이 를 돌려준다(part_sheet 와 같은 계산).
    돌려주는 것: (P, 평면도 외형 (X0, Y0, X1, Y1), 척도)"""
    W, H = sh.w, sh.h
    s3 = solid.val().wrapped
    poly = D.needs_poly(s3)
    b = {k: D._bounds(D.project_both(s3, d, x, poly)[0]) for k, (d, x) in D.VIEW_DIRS.items()}
    sec = False
    if section:
        try:
            half, loops, cy = D._section(solid)
            D._bounds(D.project_both(half.val().wrapped, *D.VIEW_DIRS["정면도"], poly)[0])
            sec = True
        except Exception:
            sec = False
    fw = b["정면도"][2] - b["정면도"][0]; fh = b["정면도"][3] - b["정면도"][1]
    tw = b["평면도"][3] - b["평면도"][1]; rw = b["우측면도"][2] - b["우측면도"][0]
    cols = [fw, rw] + ([fw] if sec else [])
    gap = 28.0
    avail_w = W - 2 * D.MARGIN - 20 - gap * len(cols)
    avail_h = H - 2 * D.MARGIN - D.TB_H - 24 - gap * 2 - 24
    s = D._pick_scale(sum(cols), fh + tw, avail_w, avail_h)
    x0 = D.MARGIN + 18; y0 = D.MARGIN + D.TB_H + 22
    y0 += max(0.0, (avail_h - (fh + tw) * s) / 2)
    x0 += max(0.0, (avail_w - sum(cols) * s) / 2)
    ox, oy = (x0, y0 + fh * s + gap + 24)
    bx, by = b["평면도"][0], b["평면도"][1]

    def P(x, y):
        return (ox + (x - bx) * s, oy + (y - by) * s)
    return P, b["평면도"], s


# ───────── 구멍 표 ─────────
def _is_thru(v, c, dia, z0, z1, n=8):
    """관통인지: 구멍 벽 바로 안쪽 고리(반지름 0.9) 점들의 아래 · 위가 모두 비어 있어야 관통.
    가운데 한 점만 보면 바닥 가운데에 작은 구멍(축 구멍)이 있는 막힌 보어(드럼 Ø73)를 관통으로 잘못 본다."""
    r = dia / 2 * 0.9
    for k in range(n):
        a = 2 * math.pi * k / n
        x, y = c[0] + r * math.cos(a), c[1] + r * math.sin(a)
        if v.isInside(cq.Vector(x, y, z0 - 0.05)) or v.isInside(cq.Vector(x, y, z1 + 0.05)):
            return False
    return True


def hole_rows(solid, origin="corner"):
    """구멍 목록 → 표 줄. 같은 지름 · 깊이끼리 같은 글자(A, B, …), 그 안에서 X 다음 Y 순서로 번호.
    origin: "corner"(평면도 외형 왼쪽 아래 구석) · "center"(외형 가운데) · (x, y) 직접.
    돌려주는 것: [{"tag", "x", "y", "dia", "depth"(None=관통), "z0", "z1", "mx", "my"(모델 좌표)}…], (원점 x, y)"""
    ft = D.features(solid)
    bb = solid.val().BoundingBox()
    if origin == "corner":
        o = (bb.xmin, bb.ymin)
    elif origin == "center":
        o = (bb.center.x, bb.center.y)
    else:
        o = tuple(origin)
    v = solid.val()
    rows = []
    letters = string.ascii_uppercase
    for gi, (dia, pts, z0, z1) in enumerate(D._group_holes(ft["holes"])):
        thru = _is_thru(v, pts[0], dia, z0, z1)
        tag0 = letters[gi] if gi < 26 else letters[gi // 26 - 1] + letters[gi % 26]
        for i, (hx, hy) in enumerate(sorted(pts, key=lambda p: (round(p[0], 3), round(p[1], 3)))):
            rows.append({"tag": f"{tag0}{i + 1}", "x": hx - o[0], "y": hy - o[1], "dia": dia,
                         "depth": None if thru else z1 - z0, "z0": z0, "z1": z1, "mx": hx, "my": hy})
    return rows, o


def _bbox_items(sh):
    """그려진 것들의 종이 위 상자 목록(겹침 검사용). 글자는 대략 크기로."""
    boxes = []
    for it in sh.items:
        if it[0] in ("line", "fill"):
            pts = it[1]
        elif it[0] == "hatch":
            pts = [p for l in it[1] for p in l]
        elif it[0] == "text":
            _, x, y, s, size = it[:5]
            w = len(s) * size * 0.8
            pts = [(x - w, y - size), (x + w, y + size)]
        else:
            continue
        if not pts:
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return boxes


def _overlaps(box, boxes, frame):
    x0, y0, x1, y1 = box
    for b in boxes:
        if b == frame:
            continue
        if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0:
            # 표 전체를 감싸는 큰 틀(종이 테두리)은 빼고 본다
            return True
    return False


HT_W = [14, 22, 22, 18, 22]      # 기호 · X · Y · 지름 · 깊이
HT_RH = 6.0
HT_MAX = 24                      # 표에 적을 줄 최대(넘으면 「외 n개」 줄)


def hole_table(sh, rows, at=None, origin_label="기준: 왼쪽 아래 구석"):
    """구멍 표를 종이에 그린다. at=(x 왼쪽, y 위) 없으면 빈 자리를 찾는다(오른쪽 위 → 표제란 위 → 왼쪽 위).
    돌려주는 것: 표 상자 (x0, y0, x1, y1)"""
    shown = rows[:HT_MAX]
    more = len(rows) - len(shown)
    n = 2 + len(shown) + (1 if more else 0)  # 제목 줄 + 머리 줄 + 줄들
    w = sum(HT_W); h = n * HT_RH
    W, H = sh.w, sh.h
    frame = (D.MARGIN, D.MARGIN, W - D.MARGIN, H - D.MARGIN)
    if at is None:
        boxes = _bbox_items(sh)
        cands = [(W - D.MARGIN - 2 - w, H - D.MARGIN - 2),                 # 오른쪽 위
                 (W - D.MARGIN - w, D.MARGIN + D.TB_H + 2 + h),            # 표제란 바로 위
                 (D.MARGIN + 2, H - D.MARGIN - 2)]                         # 왼쪽 위
        at = cands[0]
        for c in cands:
            if not _overlaps((c[0], c[1] - h, c[0] + w, c[1]), boxes, frame):
                at = c
                break
        else:
            sh.meta_hole_table_overlap = True
    x0, ytop = at
    y = ytop
    sh.rect(x0, ytop - h, x0 + w, ytop, 0.35, "TABLE")
    # 제목
    y -= HT_RH
    sh.line([(x0, y), (x0 + w, y)], 0.35, layer="TABLE")
    sh.text(x0 + 1.5, y + 1.8, f"구멍 표  ({origin_label})", 3.0, layer="TABLE")
    heads = ["기호", "X", "Y", "지름", "깊이"]
    body = [heads] + [[r["tag"], D._n(r["x"]), D._n(r["y"]), "Ø" + D._n(r["dia"]),
                       "관통" if r["depth"] is None else D._n(r["depth"])] for r in shown]
    if more:
        body.append([f"외 {more}개", "", "", "", ""])
    for i, vals in enumerate(body):
        y -= HT_RH
        sh.line([(x0, y), (x0 + w, y)], 0.35 if i else 0.5, layer="TABLE")
        x = x0
        for j, (cw, v) in enumerate(zip(HT_W, vals)):
            if j:
                sh.line([(x, y), (x, y + HT_RH)], 0.35, layer="TABLE")
            sh.text(x + cw - 1.5 if (i and j and v and v[0] != "외") else x + 1.5, y + 1.8, v, 3.0,
                    "right" if (i and j) else "left", layer="TABLE")  # 숫자는 오른쪽 맞춤
            x += cw
    return (x0, ytop - h, x0 + w, ytop)


def tag_holes(sh, P, rows, color=GREEN, scale=1.0):
    """평면도 구멍 옆에 기호(A1 …)."""
    for r in rows:
        c = P(r["mx"], r["my"])
        rr = r["dia"] / 2 * scale
        sh.text(c[0] + rr * 0.7071 + 0.8, c[1] + rr * 0.7071 + 0.8, r["tag"], 2.5, "left", "bottom", 0, color, "DIM")


def add_hole_table(sh, solid, origin="corner", at=None, tags=True, section=True):
    """part_sheet 결과에 구멍 기호 + 구멍 표를 넣는다. 구멍이 없으면 아무것도 안 그린다.
    돌려주는 것: {"rows": 줄 목록, "box": 표 상자 | None, "origin": 원점(모델)}"""
    rows, o = hole_rows(solid, origin)
    if not rows:
        sh.meta_hole_table = {"rows": [], "box": None, "origin": o}
        return sh.meta_hole_table
    P, _, s = plan_map(solid, sh, section)
    if tags:
        tag_holes(sh, P, rows, scale=s)
    # 원점 기호(평면도 위 기준 구석에 작은 원)
    c = P(*o)
    sh.line([(c[0] + 1.2 * math.cos(t / 16 * 2 * math.pi), c[1] + 1.2 * math.sin(t / 16 * 2 * math.pi)) for t in range(17)], 0.25, color=GREEN, layer="DIM")
    lab = {"corner": "기준: 왼쪽 아래 구석", "center": "기준: 외형 가운데"}.get(origin, f"기준: ({D._n(o[0])}, {D._n(o[1])})") if isinstance(origin, str) else f"기준: ({D._n(o[0])}, {D._n(o[1])})"
    box = hole_table(sh, rows, at, lab)
    sh.meta_hole_table = {"rows": rows, "box": box, "origin": o}
    return sh.meta_hole_table


def add_position_dims(sh, solid, mode="chain", axes=("x", "y"), section=True):
    """평면도 구멍 중심 위치를 외형 왼쪽(아래) 끝에서 잰다. mode: chain(연속) · baseline(병렬) · ordinate(누진).
    x 치수는 평면도 위쪽, y 치수는 왼쪽에. 돌려주는 것: {"x": 값들, "y": 값들}"""
    rows, _ = hole_rows(solid)
    if not rows:
        return {}
    P, (X0, Y0, X1, Y1), s = plan_map(solid, sh, section)
    pts = [(r["mx"], r["my"]) for r in rows]
    fn = {"chain": chain_dims, "baseline": baseline_dims, "ordinate": ordinate_dims}[mode]
    out = {}
    if "x" in axes:  # 기준 = 외형 왼쪽 끝(위쪽 모서리 높이에서)
        out["x"] = fn(sh, P, [(x, Y1) for x, _ in pts], "x", base=(X0, Y1), side=1, gap=8.0)
    if "y" in axes:  # 기준 = 외형 아래 끝(왼쪽 모서리에서). 전체 치수는 오른쪽이라 왼쪽에 둔다
        out["y"] = fn(sh, P, [(X0, y) for _, y in pts], "y", base=(X0, Y0), side=-1, gap=24.0)  # 단면 자른 선 끝(16mm) · 「A」 글자 바깥
    return out


def part_sheet_plus(solid, hole_table=True, position_dims=None, hole_origin="corner", **kw):
    """part_sheet + 구멍 표 + 구멍 위치 치수(position_dims: None · "chain" · "baseline" · "ordinate")."""
    sh = D.part_sheet(solid, **kw)
    sec = kw.get("section", True)
    if position_dims:
        sh.meta["position_dims"] = add_position_dims(sh, solid, position_dims, section=sec)
    if hole_table:
        sh.meta["hole_table"] = add_hole_table(sh, solid, hole_origin, section=sec)
    return sh
