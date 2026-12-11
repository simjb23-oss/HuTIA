# 휴티아 원액기(슬로우 착즙기) 특화 기능 — 스크류 압축비 · 망 구멍 배치 · 스크류-드럼 틈 · 세척성 · 식품 재질 · 보고
# 기존 파일은 건드리지 않는다. 나선 날 치수 이름은 hutia_rotary 와 같다(core_r0/1 · outer_r0/1 · pitch0/1 · t_root/t_tip · starts · hand).
#   「0」 = 아래, 「1」 = 위. 휴롬처럼 위에서 넣고 아래로 짜내면 inlet="top"(기본).
import math

try:
    import cadquery as cq
except Exception:  # 숫자 계산만 쓸 때는 cadquery 없이도 돈다
    cq = None

# ───────── 사출 · 세척 기준 상수 ─────────
MIN_WEB = 0.3        # 망 구멍 사이 살 최소(mm) — 회사 실측값으로 바꿀 것
MIN_HOLE = 0.25      # 망 구멍 최소 지름(mm) — 회사 실측값으로 바꿀 것
MIN_CLEAN_R = 0.5    # 오목 모서리 필렛 최소 반지름(mm) — 회사 실측값으로 바꿀 것
MAX_DEPTH_RATIO = 3.0  # 홈 깊이/폭 이 이보다 크면 「좁고 깊은 홈」 — 회사 실측값으로 바꿀 것
GAP_MIN, GAP_MAX = 0.3, 2.5  # 스크류 날 끝 ~ 드럼(스크린) 안쪽 틈 허용(mm) — 회사 실측값으로 바꿀 것
DEFAULT_RPM = 43.0

SCREW_DEFAULTS = {"z": 0.0, "height": 60.0, "core_r0": 10.0, "core_r1": 10.0, "outer_r0": 20.0, "outer_r1": 20.0,
                  "pitch0": 14.0, "pitch1": 14.0, "t_root": 4.0, "t_tip": 2.0, "starts": 1.0, "hand": 1.0, "overlap": 0.5}


def _lerp(a, b, s):
    return a + (b - a) * s


def _screw(p):
    q = dict(SCREW_DEFAULTS); q.update(p or {})
    return q


def _drum_r(drum, z, z0, h):
    """드럼(스크린) 안 반지름. drum = 숫자 | (아래, 위) | [(z, r), ...] 꺾은선."""
    if isinstance(drum, (int, float)):
        return float(drum)
    if isinstance(drum, (tuple, list)) and len(drum) == 2 and all(isinstance(v, (int, float)) for v in drum):
        return _lerp(drum[0], drum[1], min(max((z - z0) / h, 0.0), 1.0))
    pts = sorted(drum)
    if z <= pts[0][0]:
        return pts[0][1]
    for (za, ra), (zb, rb) in zip(pts, pts[1:]):
        if z <= zb:
            return _lerp(ra, rb, (z - za) / (zb - za) if zb > za else 0.0)
    return pts[-1][1]


# ═════════ 1. 스크류 압축비 ═════════
def groove_area(p, drum, zl):
    """아래에서 zl 높이의 「축 방향 단위 길이당 빈 부피」 A(z) (mm²).
    = π(R² − r심²) − 날이 차지하는 몫. 날은 축 방향 두께 t(r)(뿌리 t_root → 끝 t_tip 곧게), 피치 p 마다 starts 장이라
      반지름 r 에서 둘레의 n·t(r)/p 만큼 막는다 → 날 몫 = (2πn/p)∫ r·t(r) dr."""
    q = _screw(p)
    h = q["height"]; s = zl / h
    rc = _lerp(q["core_r0"], q["core_r1"], s)
    ro = _lerp(q["outer_r0"], q["outer_r1"], s)
    pt = _lerp(q["pitch0"], q["pitch1"], s)
    R = _drum_r(drum, q["z"] + zl, q["z"], h)
    n = int(round(q["starts"]))
    ri = rc - q.get("overlap", 0.0)            # hutia_rotary 단면은 심 안쪽 overlap 부터 t_root
    b = (q["t_tip"] - q["t_root"]) / (ro - ri)  # t(r) = a + b r
    a = q["t_root"] - b * ri
    top = min(ro, R)
    blade = 0.0
    if top > rc:
        blade = 2 * math.pi * n / pt * (a * (top ** 2 - rc ** 2) / 2 + b * (top ** 3 - rc ** 3) / 3)
    return max(math.pi * (R ** 2 - rc ** 2) - blade, 0.0), pt


def groove_curve(p, drum, n=60):
    """높이별 홈 부피 곡선. 돌려줌: [{z, A(mm²), pitch, v_turn(mL, 한 바퀴 피치 길이 홈 부피)}]."""
    q = _screw(p); out = []
    for i in range(n + 1):
        zl = q["height"] * i / n
        A, pt = groove_area(q, drum, zl)
        out.append({"z": q["z"] + zl, "A": A, "pitch": pt, "v_turn": A * pt / 1000.0})
    return out


def free_volume(p, drum, n=400):
    """날 사이 빈 부피 전체(mm³) — ∫A dz(심프슨)."""
    q = _screw(p); h = q["height"]; n += n % 2
    f = [groove_area(q, drum, h * i / n)[0] for i in range(n + 1)]
    return h / n / 3 * (f[0] + f[-1] + 4 * sum(f[1:-1:2]) + 2 * sum(f[2:-1:2]))


def compression(p, drum, rpm=DEFAULT_RPM, inlet="top", n=60):
    """입구/출구 홈 부피, 압축비(입구÷출구), 이론 처리량(mL/min).
    이론 처리량 = 입구 단면 A × 피치 × rpm (홈이 꽉 찬다고 볼 때 한 바퀴에 피치만큼 밀려 내려감)."""
    c = groove_curve(p, drum, n)
    a, b = (c[-1], c[0]) if inlet == "top" else (c[0], c[-1])
    ratio = a["v_turn"] / b["v_turn"] if b["v_turn"] > 0 else float("inf")
    return {"inlet_v_turn_ml": a["v_turn"], "outlet_v_turn_ml": b["v_turn"], "ratio": ratio,
            "flow_in_ml_min": a["v_turn"] * rpm, "flow_out_ml_min": b["v_turn"] * rpm, "rpm": rpm, "inlet": inlet,
            "free_volume_ml": free_volume(p, drum) / 1000.0, "curve": c}


def cad_free_volume(p, drum_r, per_turn=24):
    """교차 검사용 — cadquery 로 실제 입체를 만들어 빈 부피(mm³). 드럼은 곧은 원통(drum_r)."""
    import hutia_rotary as HR
    q = _screw(p)
    z, h = q["z"], q["height"]
    kw = {k: q[k] for k in HR.DEFAULTS if k in q}; kw["per_turn"] = per_turn
    tool = HR.blade_tool(kw)
    drum = cq.Workplane("XY").workplane(offset=z).circle(drum_r).extrude(h)
    core = HR.screw_body(q["core_r0"], q["core_r1"], h, z=z)
    space = drum.cut(core)
    return space.val().Volume() - space.intersect(tool).val().Volume()


def plot_curve(res, path, title="스크류 홈 부피 곡선"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ("Malgun Gothic", "NanumGothic", "AppleGothic"):
        if any(f == x.name for x in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = f; break
    plt.rcParams["axes.unicode_minus"] = False
    c = res["curve"]
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=120)
    ax.plot([r["z"] for r in c], [r["v_turn"] for r in c], color="#2a6fdb", lw=2.2)
    ax.set_xlabel("높이 z (mm, 아래 → 위)"); ax.set_ylabel("한 피치 홈 부피 (mL)")
    ax.set_title(f"{title} — 압축비 {res['ratio']:.2f} · 처리량 {res['flow_in_ml_min']:.0f} mL/min @ {res['rpm']:g} rpm", fontsize=10)
    ax.grid(alpha=0.3); ax.spines[["top", "right"]].set_visible(False)
    zi = c[-1] if res["inlet"] == "top" else c[0]; zo = c[0] if res["inlet"] == "top" else c[-1]
    ax.annotate("입구", (zi["z"], zi["v_turn"]), textcoords="offset points", xytext=(-30, 8))
    ax.annotate("출구", (zo["z"], zo["v_turn"]), textcoords="offset points", xytext=(4, 8))
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path


# ═════════ 2. 드럼/스크린 망 구멍 배치 ═════════
def screen_eval(R, H, d, n_around, n_rows, row_pitch, stagger=True, t=0.0):
    """정해진 배치의 실제 개구율 · 살 두께 · 사출 가능. R = 구멍 뚫는 면(바깥) 반지름, t = 벽 두께(안쪽 살은 더 좁다)."""
    N = n_around * n_rows
    oa = N * math.pi * d * d / 4 / (2 * math.pi * R * H)
    ri = R - t
    sc = 2 * math.pi * ri / n_around                  # 안쪽 면 둘레 간격(가장 좁은 곳)
    webs = {"둘레": sc - d}
    if stagger:
        webs["대각"] = math.hypot(sc / 2, row_pitch) - d
        if n_rows > 2:
            webs["축"] = 2 * row_pitch - d
    elif n_rows > 1:
        webs["축"] = row_pitch - d
    web = min(webs.values())
    probs = []
    if d < MIN_HOLE:
        probs.append(f"구멍 지름 {d:g} < {MIN_HOLE:g} mm")
    if web < MIN_WEB:
        probs.append(f"살 {web:.3f} < {MIN_WEB:g} mm")
    band = n_rows * row_pitch if n_rows else H
    return {"n": N, "n_around": n_around, "n_rows": n_rows, "row_pitch": row_pitch, "d": d, "open_ratio": oa,
            "open_ratio_band": N * math.pi * d * d / 4 / (2 * math.pi * R * min(band, H)),
            "web_min": web, "webs": webs, "moldable": not probs, "problems": probs, "R": R, "H": H, "t": t, "stagger": stagger}


def screen_layout(R, H, d, target_oa=None, spacing=None, stagger=True, t=0.0, margin=None):
    """목표 개구율(또는 중심 간격)로 구멍 배치. 엇갈림이면 정삼각 격자: 개구율 = (πd²/4)/(s²·√3/2)."""
    if spacing is None:
        if not target_oa:
            raise ValueError("target_oa 나 spacing 중 하나는 주세요")
        k = math.sqrt(3) / 2 if stagger else 1.0
        spacing = d * math.sqrt(math.pi / (4 * k * target_oa))
    n_around = max(int(math.floor(2 * math.pi * R / spacing)), 1)
    if stagger and n_around % 2:
        n_around -= 0  # 홀수도 엇갈림 가능(반 칸 돌림) — 그대로 둔다
    row_pitch = spacing * (math.sqrt(3) / 2 if stagger else 1.0)
    margin = d if margin is None else margin
    usable = H - 2 * margin - d
    n_rows = max(int(math.floor(usable / row_pitch)) + 1, 1) if usable >= 0 else 0
    r = screen_eval(R, H, d, n_around, n_rows, row_pitch, stagger, t)
    r.update({"spacing": spacing, "target_oa": target_oa, "margin": margin,
              "z0": margin + d / 2 + (usable - (n_rows - 1) * row_pitch) / 2})
    return r


def screen_holes(lay):
    """배치 → 구멍 중심 [(각도 rad, z)]."""
    out = []
    for j in range(lay["n_rows"]):
        off = (math.pi / lay["n_around"]) if (lay["stagger"] and j % 2) else 0.0
        z = lay["z0"] + j * lay["row_pitch"]
        for i in range(lay["n_around"]):
            out.append((2 * math.pi * i / lay["n_around"] + off, z))
    return out


def screen_solid(lay):
    """망 원통(바깥 R · 두께 t · 높이 H)에 실제로 구멍을 뚫은 입체(cq.Workplane)."""
    R, H, t, d = lay["R"], lay["H"], lay["t"], lay["d"]
    tube = cq.Workplane("XY").circle(R).circle(R - t).extrude(H)
    L = t + 2.0
    cyls = []
    for a, z in screen_holes(lay):
        dirv = cq.Vector(math.cos(a), math.sin(a), 0)
        base = cq.Vector(0, 0, z) + dirv * (R - t - 1.0)
        cyls.append(cq.Solid.makeCylinder(d / 2, L, base, dirv))
    return tube.cut(cq.Workplane(obj=cq.Compound.makeCompound(cyls)))


# ═════════ 3. 스크류-드럼 틈새 ═════════
def clearance(p, drum, gap_min=GAP_MIN, gap_max=GAP_MAX, n=200):
    """높이별 날 끝 반지름 vs 드럼 안 반지름. 돌려줌: 최소 틈 · 그 높이 · 어긋난 구간 [(z0, z1, 종류)]."""
    q = _screw(p); h = q["height"]; rows = []
    for i in range(n + 1):
        zl = h * i / n; z = q["z"] + zl
        ro = _lerp(q["outer_r0"], q["outer_r1"], zl / h)
        R = _drum_r(drum, z, q["z"], h)
        g = R - ro
        kind = "간섭" if g < 0 else ("좁음" if g < gap_min else ("넓음" if g > gap_max else None))
        rows.append((z, ro, R, g, kind))
    bad, cur = [], None
    for z, _, _, _, k in rows:
        if k and cur and cur[2] == k:
            cur[1] = z
        else:
            if cur:
                bad.append(tuple(cur)); cur = None
            if k:
                cur = [z, z, k]
    if cur:
        bad.append(tuple(cur))
    gm = min(rows, key=lambda r: r[3])
    return {"min_gap": gm[3], "z_at_min": gm[0], "max_gap": max(r[3] for r in rows), "bad": bad, "ok": not bad,
            "gap_min": gap_min, "gap_max": gap_max, "rows": rows}


# ═════════ 4. 세척성 ═════════
def _face_normal(f, p):
    return f.normalAt(p).normalized()


def _concave_edge(solid, e, f1, f2, eps=0.02):
    """날카로운 모서리가 오목(안쪽 구석)인지. 법선 n1·n2 로 p + ε(n1 − n2) 가 살 안이면 오목."""
    p = e.positionAt(0.5)
    try:
        n1, n2 = _face_normal(f1, p), _face_normal(f2, p)
    except Exception:
        return None
    if n1.dot(n2) > math.cos(math.radians(10)):   # 거의 매끈하게 이어짐(필렛 접선) — 모서리 아님
        return None
    q1 = p + (n1 - n2) * eps
    q2 = p + (n2 - n1) * eps
    return solid.isInside(q1, 1e-4) and solid.isInside(q2, 1e-4)


def _edge_faces(solid):
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(solid.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    out = []
    for i in range(1, m.Extent() + 1):
        fl = list(m.FindFromIndex(i))
        if len(fl) == 2:
            out.append((cq.Edge(m.FindKey(i)), cq.Face(fl[0]), cq.Face(fl[1])))
    return out


def _cyl(f):
    ad = f._geomAdaptor()
    try:
        c = ad.Cylinder()
    except Exception:
        return None
    ax = c.Axis()
    return c.Radius(), cq.Vector(ax.Location()), cq.Vector(ax.Direction())


def cleanability(shape, min_r=MIN_CLEAN_R, max_ratio=MAX_DEPTH_RATIO):
    """오목 모서리(필렛 R < min_r, 날카로운 구석은 R=0) · 좁고 깊은 홈(깊이/폭 > max_ratio) 목록."""
    solid = shape.val() if hasattr(shape, "val") else shape
    corners, grooves = [], []
    for e, f1, f2 in _edge_faces(solid):
        if _concave_edge(solid, e, f1, f2):
            corners.append({"r": 0.0, "kind": "날카로운 구석", "at": tuple(round(v, 2) for v in e.Center().toTuple()), "len": e.Length()})
    faces = solid.Faces()
    for f in faces:
        if f.geomType() != "CYLINDER":
            continue
        cy = _cyl(f)
        if not cy:
            continue
        r, loc, ax = cy
        try:   # 면 위 한 점(원통 전체면 Center 는 축 위라 못 씀) — uv 가운데
            u0, u1, w0, w1 = f._uvBounds()
            sf = f._geomAdaptor()
            pt = sf.Value((u0 + u1) / 2, (w0 + w1) / 2)
            p = cq.Vector(pt.X(), pt.Y(), pt.Z())
            n = _face_normal(f, p)
        except Exception:
            continue
        v = p - loc; v = v - ax * v.dot(ax)            # 축에서 면으로
        concave = n.dot(v) < 0                         # 법선이 축 쪽 → 오목(구석 필렛 · 구멍)
        if not concave:
            continue
        hs = [ (vv.toTuple()) for vv in f.Vertices()]
        span = (max(cq.Vector(*x).dot(ax) for x in hs) - min(cq.Vector(*x).dot(ax) for x in hs)) if hs else 0.0
        full = abs(f.Area() - 2 * math.pi * r * span) < 0.02 * max(f.Area(), 1e-9)
        if full:   # 한 바퀴 다 도는 구멍 — 깊이/지름
            if span / (2 * r) > max_ratio:
                grooves.append({"kind": "깊은 구멍", "width": 2 * r, "depth": span, "ratio": span / (2 * r), "at": tuple(round(x, 2) for x in p.toTuple())})
            if r < min_r:
                corners.append({"r": r, "kind": "작은 구멍", "at": tuple(round(x, 2) for x in p.toTuple()), "len": span})
        elif r < min_r:
            corners.append({"r": r, "kind": "작은 필렛", "at": tuple(round(x, 2) for x in p.toTuple()), "len": span})
    # 마주 보는 평행 평면 쌍 = 홈 벽
    pl = []
    for f in faces:
        if f.geomType() == "PLANE":
            c = f.Center(); pl.append((f, c, _face_normal(f, c)))
    for i in range(len(pl)):
        for j in range(i + 1, len(pl)):
            fa, ca, na = pl[i]; fb, cb, nb = pl[j]
            if na.dot(nb) > -0.999:
                continue
            w = (cb - ca).dot(na)
            if w <= 1e-6:              # 법선이 서로를 향해야(빈 쪽을 사이에 둠)
                continue
            u = na.cross(cq.Vector(0, 0, 1) if abs(na.z) < 0.9 else cq.Vector(1, 0, 0)).normalized()
            v2 = na.cross(u).normalized()
            def rng(f, d):
                xs = [cq.Vector(*x.toTuple()).dot(d) for x in f.Vertices()]
                return min(xs), max(xs)
            ou = min(rng(fa, u)[1], rng(fb, u)[1]) - max(rng(fa, u)[0], rng(fb, u)[0])
            ov = min(rng(fa, v2)[1], rng(fb, v2)[1]) - max(rng(fa, v2)[0], rng(fb, v2)[0])
            if ou <= 0 or ov <= 0:
                continue
            mid = (ca + cb) * 0.5
            if solid.isInside(mid, 1e-4):
                continue
            depth = min(ou, ov)
            if depth / w > max_ratio:
                grooves.append({"kind": "좁고 깊은 홈", "width": w, "depth": depth, "ratio": depth / w, "at": tuple(round(x, 2) for x in mid.toTuple())})
    bad_c = [c for c in corners if c["r"] < min_r]
    return {"concave_bad": bad_c, "grooves": grooves, "ok": not bad_c and not grooves,
            "min_r": min((c["r"] for c in bad_c), default=None), "rule_r": min_r, "rule_ratio": max_ratio}


# ═════════ 5. 식품 접촉 재질 ═════════
# 일반 공개 자료 기준 대략값 — 등급(그레이드)·공급사 성적서로 확인할 것.
MATERIALS = {
    "Tritan": {"food": "적합", "max_c": 100, "note": "BPA 없음 · 투명 · 식기세척기 가능. 드럼·스크린·용기", "alias": ["트라이탄", "tritan", "코폴리에스터"]},
    "PP": {"food": "적합", "max_c": 110, "note": "내열·내약품 좋음. 카로틴(당근) 착색 잘 됨", "alias": ["폴리프로필렌", "pp"]},
    "ABS": {"food": "주의", "max_c": 80, "note": "식품 직접 접촉은 등급 제한 — 외장·비접촉 권장. 식기세척기 고온에 약함", "alias": ["abs"]},
    "PC": {"food": "주의", "max_c": 120, "note": "BPA 주의(비스페놀A 용출 우려, 영유아 용품 금지) — 신규 식품 접촉 부품엔 Tritan 권장", "alias": ["폴리카보네이트", "pc"]},
    "PEI": {"food": "적합", "max_c": 170, "note": "식품 등급(FDA) 있음 · 고온 · 고가. 내열 부품용", "alias": ["울템", "ultem", "pei"]},
    "POM": {"food": "적합", "max_c": 100, "note": "식품 등급 있음 · 마찰 좋음(기어·부싱·스크류 축). 강산·염소 장기 접촉 약함", "alias": ["아세탈", "폴리아세탈", "pom"]},
    "SUS304": {"food": "적합", "max_c": 400, "note": "망(스크린)·칼날. 염분 많은 즙 장기면 SUS316 검토", "alias": ["스테인리스", "스텐", "sus", "sts304", "sus304"]},
    "실리콘": {"food": "적합", "max_c": 200, "note": "식품용(백금 경화) 패킹·브러시. 냄새·색 흡착", "alias": ["silicone", "실리콘고무", "si"]},
}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(MATERIALS, "food")
except Exception:
    pass


def _mat_key(name):
    k = str(name).strip().lower().replace(" ", "")
    for m, v in MATERIALS.items():
        if k == m.lower() or k in [a.lower().replace(" ", "") for a in v["alias"]]:
            return m
    return None


def check_material(name, temp_c=None, food_contact=True):
    """재질이 식품 접촉 · 사용 온도에 맞는지. 돌려줌: {ok, material, reasons, note}."""
    m = _mat_key(name)
    if not m:
        return {"ok": False, "material": name, "reasons": [f"표에 없는 재질 「{name}」"], "note": ""}
    v = MATERIALS[m]; rs = []
    if food_contact and v["food"] != "적합":
        rs.append(f"식품 접촉 {v['food']}: {v['note']}")
    if temp_c is not None and temp_c > v["max_c"]:
        rs.append(f"사용 온도 {temp_c:g}℃ > 최고 {v['max_c']}℃")
    return {"ok": not rs, "material": m, "reasons": rs, "note": v["note"], "max_c": v["max_c"], "food": v["food"]}


# ═════════ 기존 휴롬 문서(juicer_parts.juicer_doc)에서 값 읽기 ═════════
def from_juicer_doc(doc=None):
    """juicer_doc 파라미터 → 스크류 · 드럼(스트레이너 안) · 현재 망 배치 값."""
    if doc is None:
        import juicer_parts
        doc = juicer_parts.juicer_doc()
    import hutia_model as M
    env, _ = M.eval_params(doc)
    ro = env["screw_d"] / 2
    screw = {"z": 10.0, "height": env["screw_h"] - 22, "core_r0": 8.8, "core_r1": 8.8, "outer_r0": ro, "outer_r1": ro,
             "pitch0": env["pitch"], "pitch1": env["pitch"], "t_root": 5.2, "t_tip": 2.4, "starts": 1, "overlap": 0.0}
    drum_in = env["strainer_d"] / 2 - env["wall"]
    screen = screen_eval(env["strainer_d"] / 2, env["screw_h"], 2.0, 24, 5, 10.0, stagger=False, t=env["wall"])
    return {"env": env, "screw": screw, "drum_r": drum_in, "screen": screen}


# ═════════ 6. 보고 ═════════
def report(screw, drum, rpm=DEFAULT_RPM, inlet="top", screen=None, materials=None, solids=None):
    """요약 dict + 한국어 글. screen = screen_layout/screen_eval 결과, materials = {부품: (재질, 온도)}, solids = {이름: 입체}."""
    comp = compression(screw, drum, rpm, inlet)
    cl = clearance(screw, drum)
    S = {"compression_ratio": round(comp["ratio"], 3), "inlet_v_turn_ml": round(comp["inlet_v_turn_ml"], 3),
         "outlet_v_turn_ml": round(comp["outlet_v_turn_ml"], 3), "flow_ml_min": round(comp["flow_in_ml_min"], 1), "rpm": rpm,
         "free_volume_ml": round(comp["free_volume_ml"], 2), "min_gap": round(cl["min_gap"], 3), "gap_ok": cl["ok"], "gap_bad": cl["bad"]}
    L = ["■ 원액기 점검 보고",
         f"1) 스크류 압축비 {comp['ratio']:.2f} (입구 {comp['inlet_v_turn_ml']:.2f} mL → 출구 {comp['outlet_v_turn_ml']:.2f} mL / 피치), "
         f"이론 처리량 {comp['flow_in_ml_min']:.0f} mL/min @ {rpm:g} rpm, 날 사이 빈 부피 {comp['free_volume_ml']:.1f} mL",
         f"2) 날 끝 틈 최소 {cl['min_gap']:.2f} mm (z={cl['z_at_min']:.1f}) — " + ("허용 범위 안" if cl["ok"] else
            "어긋남: " + ", ".join(f"{a:.1f}~{b:.1f} mm {k}" for a, b, k in cl["bad"]))]
    if screen:
        S["screen"] = {k: screen[k] for k in ("n", "open_ratio", "web_min", "moldable")}
        L.append(f"3) 망 구멍 {screen['n']}개 · 개구율 {screen['open_ratio'] * 100:.1f}% · 최소 살 {screen['web_min']:.2f} mm — "
                 + ("사출 가능" if screen["moldable"] else "사출 어려움: " + ", ".join(screen["problems"])))
    if materials:
        S["materials"] = {}
        for part, (mat, tc) in materials.items():
            r = check_material(mat, tc); S["materials"][part] = r["ok"]
            L.append(f"4) {part}: {r['material']} " + ("적합" if r["ok"] else "주의 — " + "; ".join(r["reasons"])))
    if solids:
        S["clean"] = {}
        for nm, sh in solids.items():
            r = cleanability(sh); S["clean"][nm] = r["ok"]
            L.append(f"5) {nm} 세척성: " + ("좋음" if r["ok"] else
                     f"오목 모서리 {len(r['concave_bad'])}곳(R<{r['rule_r']:g}) · 깊은 홈 {len(r['grooves'])}곳"))
    S["ok"] = cl["ok"] and (not screen or screen["moldable"]) and all(S.get("materials", {}).values()) and all(S.get("clean", {}).values())
    return S, "\n".join(L)
