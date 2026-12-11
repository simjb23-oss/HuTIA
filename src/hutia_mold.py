# 휴티아 금형 — 빼기 구배 분석 · 언더컷 찾기 · 수축 보정 · 파팅면으로 코어/캐비티 나누기
# 담당: 곽두팔(0.7 금형 1차). 휴롬 사출 부품(드럼·스크류·뚜껑·스트레이너)을 금형 업체에 넘기기 전에 돌리는 점검.
#   pull = 빼는 방향(캐비티가 열리는 쪽, 기본 +Z). 면마다 구배각 = 90° − (법선과 pull 사이 각).
#   구배 > 0: 캐비티 쪽 면 · 구배 < 0: 코어 쪽 면 · |구배| < 최소 구배: 구배 부족(곧은 벽).
#   언더컷 = 면 위 점에서 그 면이 빠져나갈 쪽(+pull 또는 −pull)으로 쏜 선이 부품에 다시 부딪히는 경우.
import math
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.gp import gp_Lin, gp_Pnt, gp_Dir
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.TopAbs import TopAbs_IN, TopAbs_ON, TopAbs_REVERSED
from OCP.gp import gp_Pnt2d

SHRINK = {  # 재질별 성형 수축률(%) 기본값 — 금형 업체 실측값이 오면 여기를 고친다
    "PP": 1.5, "ABS": 0.5, "PC": 0.6, "트라이탄": 0.6, "POM": 2.0, "PA66": 1.5, "PBT": 1.5, "울템(PEI)": 0.6,
}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(SHRINK, "shrink")
except Exception:
    pass
MIN_DRAFT = 1.0  # 도, 사출 일반 기준(손잡이·보이는 면은 0.5 도 가능, 시보 면은 3 도 이상)


def _unit(v):
    v = [float(x) for x in v]
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _solid(shape):
    return shape.val() if isinstance(shape, cq.Workplane) else shape


def _bbox(sol):
    """화면에 한 번 그린 부품은 옛 삼각형이 붙어 있어 크기를 잘못 잰다(철민 님 찾음) — 지우고 정확히 잰다."""
    from OCP.BRepTools import BRepTools
    BRepTools.Clean_s(sol.wrapped)
    return sol.BoundingBox(tolerance=1e-4)


def _samples(face, n=5):
    """면 위 점 n×n(면 안쪽에 드는 것만)과 그 자리 바깥 법선."""
    f = face.wrapped
    ad = BRepAdaptor_Surface(f)
    u0, u1, v0, v1 = ad.FirstUParameter(), ad.LastUParameter(), ad.FirstVParameter(), ad.LastVParameter()
    rev = f.Orientation() == TopAbs_REVERSED
    cls = BRepClass_FaceClassifier()
    out = []
    for i in range(n):
        for j in range(n):
            u = u0 + (u1 - u0) * (i + 0.5) / n
            v = v0 + (v1 - v0) * (j + 0.5) / n
            cls.Perform(f, gp_Pnt2d(u, v), 1e-6)
            if cls.State() not in (TopAbs_IN, TopAbs_ON):
                continue
            pr = BRepLProp_SLProps(ad, u, v, 1, 1e-6)
            if not pr.IsNormalDefined():
                continue
            nn = pr.Normal()
            nv = [nn.X(), nn.Y(), nn.Z()]
            if rev:
                nv = [-x for x in nv]
            p = pr.Value()
            out.append(([p.X(), p.Y(), p.Z()], nv))
    if not out:  # 아주 좁은 면 — 가운데 한 점
        c = face.Center()
        nv = face.normalAt(c)
        out.append(([c.x, c.y, c.z], [nv.x, nv.y, nv.z]))
    return out


def draft_of(normal, pull):
    d = sum(a * b for a, b in zip(_unit(normal), _unit(pull)))
    return math.degrees(math.asin(max(-1.0, min(1.0, d))))


def draft_analysis(shape, pull=(0, 0, 1), min_draft=MIN_DRAFT, n=5):
    """면마다 {"i", "kind", "area", "draft_min", "draft_max", "side", "center"}.
    side: cavity(구배+) · core(구배−) · flat(pull 에 수직, 빼기 쉬움) · straight(구배 부족) · mixed(한 면이 양쪽에 걸침)."""
    s = _solid(shape)
    res = []
    for i, f in enumerate(s.Faces()):
        ds = [draft_of(nv, pull) for _, nv in _samples(f, n)]
        lo, hi = min(ds), max(ds)
        if lo >= 89.0 or hi <= -89.0:
            side = "flat"
        elif lo >= min_draft:
            side = "cavity"
        elif hi <= -min_draft:
            side = "core"
        elif lo > -min_draft and hi < min_draft:
            side = "straight"
        else:
            side = "mixed"
        c = f.Center()
        res.append({"i": i, "kind": f.geomType(), "area": f.Area(), "draft_min": lo, "draft_max": hi,
                    "side": side, "center": [c.x, c.y, c.z]})
    return res


def _hits(isec, p, d, skip=1e-3):
    """점 p 에서 방향 d 로 쏜 반직선이 부품과 만나는 거리들(자기 자리 skip 이하는 뺀다)."""
    lin = gp_Lin(gp_Pnt(*p), gp_Dir(*d))
    isec.Perform(lin, skip, 1e9)
    return [isec.WParameter(k) for k in range(1, isec.NbPnt() + 1) if isec.WParameter(k) > skip]


def undercuts(shape, pull=(0, 0, 1), n=4, min_draft=MIN_DRAFT):
    """빼는 방향으로 막힌 면 목록 [{"i", "area", "blocked", "of", "center"}]. blocked = 막힌 점 / 본 점."""
    s = _solid(shape)
    pu = _unit(pull)
    isec = IntCurvesFace_ShapeIntersector()
    isec.Load(s.wrapped, 1e-6)
    out = []
    for i, f in enumerate(s.Faces()):
        bad = tot = 0
        for p, nv in _samples(f, n):
            dr = draft_of(nv, pu)
            if abs(dr) < min_draft:  # 곧은 벽은 구배 부족에서 따로 잡는다
                continue
            d = pu if dr > 0 else [-x for x in pu]
            q = [p[k] + nv[k] * 1e-3 for k in range(3)]  # 면에서 살짝 띄워 쏜다
            tot += 1
            if _hits(isec, q, d):
                bad += 1
        if bad:
            c = f.Center()
            out.append({"i": i, "area": f.Area(), "blocked": bad, "of": tot, "center": [c.x, c.y, c.z]})
    return out


def shrink(shape, material="PP", pct=None, center=(0, 0, 0)):
    """수축 보정 — 금형 치수 = 부품 치수 × (1 + 수축률). 반환: (보정된 Workplane, 쓴 %)."""
    p = SHRINK.get(material, 1.0) if pct is None else float(pct)
    sol = _solid(shape)
    k = 1.0 + p / 100.0
    from OCP.gp import gp_GTrsf, gp_Mat, gp_XYZ
    from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform
    g = gp_GTrsf(gp_Mat(k, 0, 0, 0, k, 0, 0, 0, k), gp_XYZ(*[c * (1 - k) for c in center]))
    t = BRepBuilderAPI_GTransform(sol.wrapped, g, True)
    return cq.Workplane().add(cq.Shape.cast(t.Shape())), p


def split_mold(shape, parting_z=None, margin=15.0):
    """+Z 로 빼는 2판 금형: 부품을 감싼 블록에서 부품을 빼고 파팅면(z=parting_z, 기본 = 가장 넓은 단면 높이)에서 나눈다.
    반환 {"cavity": 위 판, "core": 아래 판, "parting_z", "block": [x, y, z 크기]}."""
    sol = _solid(shape)
    bb = _bbox(sol)
    if parting_z is None:
        parting_z = widest_z(sol)
    x0, x1 = bb.xmin - margin, bb.xmax + margin
    y0, y1 = bb.ymin - margin, bb.ymax + margin
    z0, z1 = bb.zmin - margin, bb.zmax + margin
    blk = cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
    blk = blk.cut(cq.Workplane().add(sol))
    up = cq.Workplane().box(x1 - x0 + 2, y1 - y0 + 2, z1 - parting_z + 1, centered=False).translate((x0 - 1, y0 - 1, parting_z))
    dn = cq.Workplane().box(x1 - x0 + 2, y1 - y0 + 2, parting_z - z0 + 1, centered=False).translate((x0 - 1, y0 - 1, z0 - 1))
    return {"cavity": blk.intersect(up), "core": blk.intersect(dn), "parting_z": parting_z,
            "block": [x1 - x0, y1 - y0, z1 - z0]}


def widest_z(shape, steps=40):
    """Z 방향으로 잘라 단면 넓이가 가장 큰 높이(파팅면 후보)."""
    sol = _solid(shape)
    bb = _bbox(sol)
    best, bz = -1.0, (bb.zmin + bb.zmax) / 2
    big = 4 * max(bb.xlen, bb.ylen) + 10
    for k in range(1, steps):
        z = bb.zmin + bb.zlen * k / steps
        sl = cq.Workplane().add(sol).intersect(
            cq.Workplane().box(big, big, 1e-3).translate(((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, z)))
        try:
            a = sl.val().Volume() / 1e-3
        except Exception:
            continue
        if a > best + 1e-6:
            best, bz = a, z
    return bz


def check(shape, pull=(0, 0, 1), min_draft=MIN_DRAFT):
    """금형 업체에 넘기기 전 점검. 반환: (문제 목록[str], 요약 dict)."""
    fa = draft_analysis(shape, pull, min_draft)
    uc = undercuts(shape, pull, min_draft=min_draft)
    issues = []
    for f in fa:
        if f["side"] == "straight":
            issues.append(f"구배 부족: 면 {f['i']}({f['kind']}, {f['area']:.0f}㎟) 구배 {f['draft_min']:.2f}°~{f['draft_max']:.2f}° — {min_draft}° 이상 주세요")
        elif f["side"] == "mixed":
            issues.append(f"파팅 걸침: 면 {f['i']}({f['kind']}) 한 면이 코어·캐비티 양쪽({f['draft_min']:.1f}°~{f['draft_max']:.1f}°) — 면을 나누거나 파팅선을 그 면 끝으로")
    for u in uc:
        issues.append(f"언더컷: 면 {u['i']}({u['area']:.0f}㎟) 빼는 방향이 막힘({u['blocked']}/{u['of']}점) — 슬라이드·리프터가 필요하거나 모양을 바꾸세요")
    area = lambda side: sum(f["area"] for f in fa if f["side"] == side)
    summ = {"faces": len(fa), "cavity_area": area("cavity"), "core_area": area("core"), "flat_area": area("flat"),
            "straight": sum(1 for f in fa if f["side"] == "straight"), "mixed": sum(1 for f in fa if f["side"] == "mixed"),
            "undercut": len(uc)}
    return issues, summ


def report_md(name, shape, material="PP", pull=(0, 0, 1), min_draft=MIN_DRAFT):
    issues, s = check(shape, pull, min_draft)
    lines = [f"# 금형 점검 — {name}", "",
             f"- 재질 {material} · 수축률 {SHRINK.get(material, 1.0)}% · 빼는 방향 {tuple(pull)} · 최소 구배 {min_draft}°",
             f"- 면 {s['faces']}개 · 캐비티 {s['cavity_area']:.0f}㎟ · 코어 {s['core_area']:.0f}㎟ · 평면 {s['flat_area']:.0f}㎟",
             f"- 구배 부족 {s['straight']} · 파팅 걸침 {s['mixed']} · 언더컷 {s['undercut']}", ""]
    lines += [f"{k + 1}. {t}" for k, t in enumerate(issues)] or ["문제 없음 — 금형 업체에 넘겨도 됩니다."]
    return "\n".join(lines) + "\n"
