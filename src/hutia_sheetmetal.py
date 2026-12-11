# 휴티아 판금 — 벽(바닥판) · 모서리 굽힘(플랜지) · 플랜지 위 플랜지 · 헴 · 릴리프 · 펼치기 · 펼친 도면
# 담당: 김호철(0.6). 판금 부품 = 기록 하나(dict)라 .hutia 에 그대로 저장되고, 치수를 바꾸면 접은 모양과 펼친 모양이 같이 바뀐다.
#   sm = {"t": 두께, "r": 안쪽 굽힘 반지름, "k": K 계수(중립면 위치 0~0.5), "material": 재질,
#         "base": [[x, y]…] 바닥판 다각형(반시계 방향), "holes": [{"d", "x", "y"}…],
#         "flanges": [{"edge": 바닥판 변 번호, "h": 곧은 벽 길이, "angle": 굽힘 각, "dir": "up"|"down",
#                      "r": (없으면 sm["r"]), "inset0": 시작 쪽 들임, "inset1": 끝 쪽 들임,
#                      "next": [{"h", "angle", "dir", "r", "hem", "gap"}…]  플랜지 위 플랜지(앞 벽 끝에서 이어 굽힘, 폭은 같음),
#                      "relief": {"type": "rect"|"round", "w": 폭, "d": 깊이}  들임이 있는 굽힘 끝에 바닥판을 따 내는 릴리프}…]}
#   헴 = 180° 굽힘 하나(접어 겹침). 안쪽 반지름 = gap/2 — gap 0 이면 맞붙은 헴(closed), 띄우면 열린 헴(open).
# 굽힘 길이(BA) = 각(rad) × (r + k·t). 펼친 모양 = 바닥판 + 변마다 Σ(BA + h) 만큼 바깥으로 뻗은 띠, 굽힘마다 굽힘선 2줄.
# 모서리는 열린 모서리(코너 릴리프)로 둔다 — 이웃 플랜지끼리 겹치지 않는다.
import math
import cadquery as cq

K_TABLE = {  # 재질별 K 계수 기본값(에어 벤딩, r ≈ t 기준) — 회사 실측값이 생기면 여기를 고친다
    "스테인리스": 0.44, "알루미늄": 0.40, "구리": 0.42, "냉연강판(SPCC)": 0.42, "아연도강판(SGCC)": 0.42,
}
MIN_R = {"스테인리스": 1.0, "알루미늄": 1.0, "냉연강판(SPCC)": 0.5, "아연도강판(SGCC)": 0.5, "구리": 0.5}  # × t


def new_sheet(w=100.0, h=60.0, t=1.0, r=1.0, material="스테인리스"):
    """사각 바닥판 하나(원점 중심)로 시작한다."""
    return {"t": t, "r": r, "k": K_TABLE.get(material, 0.44), "material": material,
            "base": [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]], "holes": [], "flanges": []}


def add_flange(sm, edge, h, angle=90.0, direction="up", **kw):
    f = {"edge": int(edge), "h": float(h), "angle": float(angle), "dir": direction}
    f.update(kw)
    sm["flanges"].append(f)
    return f


def add_flange_on(sm, flange, h, angle=90.0, direction="up", r=None):
    """플랜지 위 플랜지: flange(번호) 의 맨 끝 벽에서 이어 굽힌다(폭은 그 플랜지와 같음)."""
    seg = {"h": float(h), "angle": float(angle), "dir": direction}
    if r is not None:
        seg["r"] = float(r)
    sm["flanges"][int(flange)].setdefault("next", []).append(seg)
    return seg


def add_hem(sm, length, gap=0.0, flange=None, edge=None, direction="up"):
    """헴(180° 접기). flange 번호를 주면 그 플랜지 끝에, edge 를 주면 바닥판 변에 바로.
    direction 「up」 = 재료 쪽으로 접힘(위로 세운 벽이면 상자 안쪽). gap = 접혀 겹친 두 판 안쪽 면 사이 틈."""
    seg = {"h": float(length), "angle": 180.0, "dir": direction, "r": float(gap) / 2, "hem": True, "gap": float(gap)}
    if flange is not None:
        sm["flanges"][int(flange)].setdefault("next", []).append(seg)
        return seg
    if edge is None:
        raise RuntimeError("헴은 플랜지 번호나 바닥판 변 번호가 있어야 합니다")
    f = {"edge": int(edge), **seg}
    sm["flanges"].append(f)
    return f


def set_relief(sm, flange, kind="rect", w=None, d=None):
    """굽힘 릴리프: 들임이 있는 굽힘 끝(바닥판 쪽)을 폭 w · 깊이 d 로 따 낸다. 기본 w = t, d = r + t + 0.5.
    kind 「rect」 네모 · 「round」 안쪽 끝이 반원(긴 구멍)."""
    f = sm["flanges"][int(flange)]
    t, r = float(sm["t"]), float(f.get("r", sm["r"]))
    f["relief"] = {"type": kind, "w": float(w if w is not None else t), "d": float(d if d is not None else r + t + 0.5)}
    return f["relief"]


def segments(sm, f):
    """플랜지 하나의 굽힘 줄 [(angle, r, h, dir, hem)…] — 첫째가 바닥판 변의 굽힘, 다음부터 플랜지 위 플랜지 · 헴."""
    r0 = float(sm["r"])
    return [(float(x["angle"]), float(x.get("r", r0)), float(x["h"]), x.get("dir", "up"), bool(x.get("hem")))
            for x in [f] + list(f.get("next", []))]


def _area(pts):
    return sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts))) / -2.0


def _base(sm):
    pts = [tuple(map(float, p)) for p in sm["base"]]
    if len(pts) < 3:
        raise RuntimeError("바닥판은 점이 3개 이상이어야 합니다")
    return pts if _area(pts) > 0 else pts[::-1]  # 반시계 방향으로 맞춘다(바깥 법선 계산용)


def bend_allowance(angle, r, t, k):
    return math.radians(angle) * (r + k * t)


def bend_deduction(angle, r, t, k):
    """굽힘 공제(BD): 바깥 치수 두 변 합 − 펼친 길이. 도면 · 견적에서 쓰는 값."""
    ossb = math.tan(math.radians(angle) / 2) * (r + t)
    return 2 * ossb - bend_allowance(angle, r, t, k)


def _edge(pts, i):
    n = len(pts)
    if not 0 <= i < n:
        raise RuntimeError(f"바닥판에 {i}번 변이 없습니다(0~{n - 1})")
    p0, p1 = pts[i], pts[(i + 1) % n]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]; L = math.hypot(dx, dy)
    e = (dx / L, dy / L); nrm = (e[1], -e[0])  # 반시계 다각형의 바깥 법선
    return p0, p1, e, nrm, L


def _span(f, p0, p1, e, L):
    a, b = float(f.get("inset0", 0.0)), float(f.get("inset1", 0.0))
    if a + b >= L - 1e-6:
        raise RuntimeError("들임이 변 길이보다 깁니다")
    s0 = (p0[0] + e[0] * a, p0[1] + e[1] * a); s1 = (p1[0] - e[0] * b, p1[1] - e[1] * b)
    return s0, s1, L - a - b


def check(sm):
    """설계 규칙: 두께 · 반지름 · 벽 길이 · 각도 · 헴 길이 · 릴리프. 돌려주는 것: 경고 글 목록(빈 목록이면 통과)."""
    t, r = float(sm["t"]), float(sm["r"])
    out = []
    if t <= 0: out.append("두께는 0보다 커야 합니다")
    mr = MIN_R.get(sm.get("material"), 0.5) * t
    for i, f in enumerate(sm["flanges"]):
        for j, (ang, sr, sh, sd, hem) in enumerate(segments(sm, f)):
            tag = f"플랜지 {i + 1}" + (f"의 {j + 1}단" if j else "")
            if hem:  # 헴은 반지름 대신 눌러 접을 길이를 본다
                if sh < 4 * t - 1e-9:
                    out.append(f"{tag} 헴: 길이 {sh} 이 짧아 눌러 접을 수 없습니다(최소 4t = {4 * t:.2f})")
                continue
            if sr < mr - 1e-9:
                out.append(f"{tag}: 굽힘 반지름 {sr} 이 {sm.get('material')} 최소 {mr:.2f}(= {MIN_R.get(sm.get('material'), 0.5)}t) 보다 작아 갈라질 수 있습니다")
            if not 0 < ang <= 180:
                out.append(f"{tag}: 각도는 0 초과 180 이하")
            if sh < 2 * t + sr:
                out.append(f"{tag}: 벽 {sh} 이 너무 짧아 프레스 금형에 안 걸립니다(최소 {2 * t + sr:.2f} = 2t + r)")
        fr = float(f.get("r", r))
        inset = float(f.get("inset0", 0)) > 1e-9 or float(f.get("inset1", 0)) > 1e-9
        rl = f.get("relief")
        if inset and not rl:
            out.append(f"플랜지 {i + 1}: 들임이 있는데 릴리프가 없어 굽힘 끝이 찢어질 수 있습니다(set_relief)")
        if rl:
            if float(rl["w"]) < t - 1e-9:
                out.append(f"플랜지 {i + 1}: 릴리프 폭 {rl['w']} 은 두께 {t} 이상이어야 합니다")
            if float(rl["d"]) < fr + t - 1e-9:
                out.append(f"플랜지 {i + 1}: 릴리프 깊이 {rl['d']} 는 r + t = {fr + t:.2f} 이상이어야 합니다")
    edges = [f["edge"] for f in sm["flanges"]]
    for e in set(edges):
        if edges.count(e) > 1:
            out.append(f"{e}번 변에 플랜지가 둘입니다")
    for h in sm["holes"]:
        x, y, d = float(h["x"]), float(h["y"]), float(h["d"])
        pts = _base(sm)
        for i in range(len(pts)):
            p0, p1, e, nrm, L = _edge(pts, i)
            dist = abs((x - p0[0]) * nrm[0] + (y - p0[1]) * nrm[1])
            if any(f["edge"] == i for f in sm["flanges"]) and dist - d / 2 < 2 * t + r:
                out.append(f"구멍 Ø{d}({x}, {y}): {i}번 굽힘선에 너무 가까워 늘어납니다(최소 {2 * t + r:.2f})")
    return out


# ───────── 접은 모양(3D) ─────────
def _chain_profile(t, segs):
    """굽힘 줄 단면(로컬 u = 바깥, w = 위). 아래 면(기준선)을 따라 걷고, 재료는 진행 방향 왼쪽으로 t.
    위로 굽힘 = 왼쪽으로 돎(중심은 기준선에서 r + t), 아래로 굽힘 = 오른쪽으로 돎(중심은 r).
    돌려주는 것: (시작 (기준, 반대 면), [(종류, (기준 mid, 기준 끝), (반대 mid, 반대 끝))…])."""
    left = lambda d: (-d[1], d[0])
    off = lambda p, d: (p[0] + left(d)[0] * t, p[1] + left(d)[1] * t)
    rot = lambda v, a: (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a))
    p, d = (0.0, 0.0), (1.0, 0.0)
    start = (p, off(p, d))
    ops = []
    for ang, r, h, dr, hem in segs:
        r = max(r, 0.05 * t)  # 맞붙은 헴(r = 0)은 모양만 아주 작은 반지름으로(펼친 길이는 r 그대로)
        up = dr != "down"
        n = left(d)
        c = (p[0] + n[0] * (r + t), p[1] + n[1] * (r + t)) if up else (p[0] - n[0] * r, p[1] - n[1] * r)
        th = math.radians(ang) * (1 if up else -1)

        def turn(a, p=p, c=c, d=d):
            v = rot((p[0] - c[0], p[1] - c[1]), a)
            return (c[0] + v[0], c[1] + v[1]), rot(d, a)
        (pm, dm), (pe, de) = turn(th / 2), turn(th)
        ops.append(("arc", (pm, pe), (off(pm, dm), off(pe, de))))
        p, d = pe, de
        if h > 1e-9:
            q = (p[0] + d[0] * h, p[1] + d[1] * h)
            ops.append(("line", (None, q), (None, off(q, d))))
            p = q
    return start, ops


def _chain_solid(pl, t, segs, length):
    (a0, b0), ops = _chain_profile(t, segs)
    w = cq.Workplane(pl).moveTo(*a0)
    for kind, (m, e), _ in ops:
        w = w.threePointArc(m, e) if kind == "arc" else w.lineTo(*e)
    w = w.lineTo(*ops[-1][2][1])
    for k in range(len(ops) - 1, -1, -1):  # 반대 면을 거꾸로 걸어 닫는다
        kind, _, (m, e) = ops[k]
        prev = ops[k - 1][2][1] if k > 0 else b0
        w = w.threePointArc(m, prev) if kind == "arc" else w.lineTo(*prev)
    return w.close().extrude(length)


def _relief_cuts(sm, pts):
    """릴리프로 따 낼 바닥판 조각(입체, 두께 t)들. 들임이 있는 끝에만 — 들임이 없으면 이미 열린 모서리."""
    t = float(sm["t"])
    cuts = []
    for f in sm["flanges"]:
        rl = f.get("relief")
        if not rl:
            continue
        p0, p1, e, nrm, L = _edge(pts, f["edge"])
        s0, s1, Ls = _span(f, p0, p1, e, L)
        w, dd = float(rl["w"]), float(rl["d"])
        for at, sg, ins in ((s0, -1, float(f.get("inset0", 0))), (s1, 1, float(f.get("inset1", 0)))):
            if ins <= 1e-9:
                continue
            ww = min(w, ins)
            a = at; b = (at[0] + e[0] * sg * ww, at[1] + e[1] * sg * ww)
            rr = ww / 2
            dep = max(dd - rr, 0.0) if rl.get("type") == "round" else dd
            q = [(a[0] + nrm[0] * 0.01, a[1] + nrm[1] * 0.01), (b[0] + nrm[0] * 0.01, b[1] + nrm[1] * 0.01),
                 (b[0] - nrm[0] * dep, b[1] - nrm[1] * dep), (a[0] - nrm[0] * dep, a[1] - nrm[1] * dep)]
            cut = cq.Workplane("XY").polyline(q).close().extrude(t)
            if rl.get("type") == "round":  # 안쪽 끝을 반원으로(긴 구멍) — 굽힘 끝 응력이 덜 모인다
                mc = ((a[0] + b[0]) / 2 - nrm[0] * dep, (a[1] + b[1]) / 2 - nrm[1] * dep)
                cut = cut.union(cq.Workplane("XY").center(*mc).circle(rr).extrude(t))
            cuts.append(cut)
    return cuts


def folded(sm):
    """접은 판금 입체."""
    t = float(sm["t"])
    pts = _base(sm)
    body = cq.Workplane("XY").polyline(pts).close().extrude(t)
    for h in sm["holes"]:
        body = body.cut(cq.Workplane("XY").center(float(h["x"]), float(h["y"])).circle(float(h["d"]) / 2).extrude(t))
    for f in sm["flanges"]:
        p0, p1, e, nrm, L = _edge(pts, f["edge"])
        s0, s1, Ls = _span(f, p0, p1, e, L)
        pl = cq.Plane(origin=(s1[0], s1[1], 0), xDir=(nrm[0], nrm[1], 0), normal=(-e[0], -e[1], 0))
        body = body.union(_chain_solid(pl, t, segments(sm, f), Ls))
    for c in _relief_cuts(sm, pts):
        body = body.cut(c)
    return body


# ───────── 펼치기 ─────────
def flat_pattern(sm):
    """펼친 모양: (판 2D 면을 두께만큼 세운 입체, 굽힘선 [{p0, p1, angle, dir, r, ba, edge, step, hem, center}…])."""
    t, k = float(sm["t"]), float(sm["k"])
    pts = _base(sm)
    face = cq.Workplane("XY").polyline(pts).close().extrude(t)
    bends = []
    for f in sm["flanges"]:
        p0, p1, e, nrm, L = _edge(pts, f["edge"])
        s0, s1, Ls = _span(f, p0, p1, e, L)
        cum = 0.0
        for j, (ang, r, h, dr, hem) in enumerate(segments(sm, f)):
            ba = bend_allowance(ang, r, t, k)
            for off in (cum, cum + ba):  # 굽힘 시작 · 끝 선
                bends.append({"p0": (s0[0] + nrm[0] * off, s0[1] + nrm[1] * off), "p1": (s1[0] + nrm[0] * off, s1[1] + nrm[1] * off),
                              "angle": ang, "dir": dr, "r": r, "ba": ba, "edge": f["edge"], "step": j + 1, "hem": hem,
                              "center": off == cum})
            cum += ba + h
        q = [s0, s1, (s1[0] + nrm[0] * cum, s1[1] + nrm[1] * cum), (s0[0] + nrm[0] * cum, s0[1] + nrm[1] * cum)]
        face = face.union(cq.Workplane("XY").polyline(q).close().extrude(t))
    for h in sm["holes"]:
        face = face.cut(cq.Workplane("XY").center(float(h["x"]), float(h["y"])).circle(float(h["d"]) / 2).extrude(t))
    for c in _relief_cuts(sm, pts):
        face = face.cut(c)
    return face, bends


def flat_size(sm):
    face, _ = flat_pattern(sm)
    bb = face.val().BoundingBox()
    return bb.xlen, bb.ylen


def _bend_word(bd):
    return ("헴 " if bd.get("hem") else "") + ("위" if bd["dir"] == "up" else "아래")


def flat_sheet(sm, title="휴티아 판금 전개도", part_name="판금", size="A3", author="휴티아", rev="A", date=None):
    """펼친 도면: 외곽 · 구멍 · 굽힘선(점선) + 굽힘 표기(「위 90° R1」 · 「헴 위 180° R0」) + 외형 치수 + 표제란 + 굽힘 표."""
    import hutia_drawing as D
    face, bends = flat_pattern(sm)
    lines = D.project(face.val().wrapped, *D.VIEW_DIRS["평면도"])
    b = D._bounds(lines)
    sh = D.Sheet(size)
    sh.rect(D.MARGIN, D.MARGIN, sh.w - D.MARGIN, sh.h - D.MARGIN, 0.7)
    W, H = b[2] - b[0], b[3] - b[1]
    s = D._pick_scale(W, H, sh.w - 2 * D.MARGIN - 70, sh.h - 2 * D.MARGIN - D.TB_H - 80)
    ox = D.MARGIN + 30 + (sh.w - 2 * D.MARGIN - 70 - W * s) / 2; oy = D.MARGIN + D.TB_H + 30 + (sh.h - 2 * D.MARGIN - D.TB_H - 80 - H * s) / 2

    def P(x, y): return (ox + (x - b[0]) * s, oy + (y - b[1]) * s)
    for l in lines:
        sh.line([P(x, y) for x, y in l], 0.5)
    for i, bd in enumerate(bends):
        sh.line([P(*bd["p0"]), P(*bd["p1"])], 0.25, "--", "#1f5fbf", "BEND")
        if bd["center"]:
            m = ((bd["p0"][0] + bd["p1"][0]) / 2, (bd["p0"][1] + bd["p1"][1]) / 2)
            ang = math.degrees(math.atan2(bd["p1"][1] - bd["p0"][1], bd["p1"][0] - bd["p0"][0]))
            if ang > 90 or ang <= -90: ang += 180
            # 글자는 굽힘 시작선에서 바닥판 쪽(굽힘 띠 반대)으로 띄운다 — 변 방향에 따라 글자 위/아래를 고른다
            ex, ey = bd["p1"][0] - bd["p0"][0], bd["p1"][1] - bd["p0"][1]; L = math.hypot(ex, ey) or 1.0
            ix, iy = -ey / L, ex / L  # 바닥판 쪽(= 바깥 법선의 반대)
            nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
            mm = P(*m); mm = (mm[0] + ix * 1.5, mm[1] + iy * 1.5)
            sh.text(*mm, f"{_bend_word(bd)} {D._n(bd['angle'])}° R{D._n(bd['r'])}", 2.8, "center",
                    "bottom" if nx * ix + ny * iy > 0 else "top", ang, "#1f5fbf", "BEND")
    sh.dim(P(b[0], b[1]), P(b[2], b[1]), (0, -10), D._n(W))
    sh.dim(P(b[2], b[1]), P(b[2], b[3]), (10, 0), D._n(H))
    sh.text(D.MARGIN + 4, sh.h - D.MARGIN - 8, "전개도 — 굽힘선은 파란 점선(굽힘 시작 · 끝), 글자는 굽힘 방향 · 각 · 안쪽 반지름", D.TXT)
    # 굽힘 표: 왼쪽 아래
    t, k = float(sm["t"]), float(sm["k"])
    rows = [f"두께 {D._n(t)} · K {D._n(k)} · 굽힘 {len(bends) // 2}곳"] + \
           [f"{i + 1}. 변 {bd['edge']}{' · ' + str(bd['step']) + '단' if bd.get('step', 1) > 1 else ''} · {_bend_word(bd)} {D._n(bd['angle'])}° · R{D._n(bd['r'])} · BA {bd['ba']:.2f}"
            for i, bd in enumerate([x for x in bends if x["center"]])]
    for j, txt in enumerate(reversed(rows)):
        sh.text(D.MARGIN + 4, D.MARGIN + 4 + j * 5.5, txt, 3.0)
    vol = face.val().Volume()
    D.title_block(sh, title=title, part=part_name, dwg_no=f"HT-SM-{part_name}", material=f"{sm.get('material')} t{D._n(t)}",
                  scale=D.scale_label(s), author=author, rev=rev,
                  mass=f"{vol / 1000 * __import__('hutia_plm').rho(sm.get('material')):.1f} g", date=date)
    sh.meta = {"scale": s, "bends": bends, "size": (W, H)}
    return sh


def export_flat(sm, path, **kw):
    """펼친 도면 → .dxf(레이저 · 절곡 업체용, 굽힘선 BEND 레이어) · .pdf · .png · .svg"""
    import hutia_drawing as D
    sh = flat_sheet(sm, **kw)
    D.render(sh, path)
    return path
