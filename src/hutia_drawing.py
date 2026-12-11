# 휴티아 도면 — 부품 도면(3면도 + 단면 A-A + 외형 · 구멍 지름 · 반지름 치수 + 표제란) · 조립 도면(풍선 번호 + 부품표)
# 담당: 김호철(0.5). hutia_model 의 도면 함수(export_drawing 등)를 옮겨 와 키운 것 — 부르는 모양은 같다.
# 종이 좌표(mm) 위에 「그릴 것 목록」을 한 번 만들고, 그 목록을 PDF · PNG · SVG(matplotlib) 와 DXF(ezdxf) 가 똑같이 그린다.
# 척도는 KS 표준 척도(5:1 … 1:20) 중 종이에 들어가는 가장 큰 것을 고른다 — 인쇄하면 자로 재도 맞는다.
import datetime
import math
import cadquery as cq

SHEETS = {"A4": (297.0, 210.0), "A3": (420.0, 297.0)}
SCALES = [5.0, 2.0, 1.0, 0.5, 0.2, 0.1, 0.05]
MARGIN = 10.0
TB_W, TB_H = 180.0, 36.0          # 표제란
TXT = 3.5                          # 글자 높이(mm)
GREEN = "#0a7a3d"

# 밀도는 한 곳(hutia_plm.rho — 해석 재질 표 + 보조 표)에서만 읽는다. 표에 없는 재질이면 ValueError.


# ───────── 투영(숨은선 제거) ─────────
VIEW_DIRS = {  # 3각법(KS): (보는 방향, 종이 오른쪽) → 종이 좌표 = (오른쪽, 위)
    "정면도": ((0, -1, 0), (1, 0, 0)),   # (X, Z)
    "평면도": ((0, 0, 1), (1, 0, 0)),    # (X, Y)
    "우측면도": ((1, 0, 0), (0, 1, 0)),  # (Y, Z)
}


def _to2d(view, p):
    x, y, z = p
    return {"정면도": (x, z), "평면도": (x, y), "우측면도": (y, z)}[view]


# 나선 · 자유 곡면(BSPLINE 등)이 있으면 정밀 숨은선(HLRBRep_Algo)이 수십 초~분이 걸린다(스크류 평면도 75초).
# 그런 입체는 메시로 근사한 숨은선(HLRBRep_PolyAlgo)으로 그린다 — 종이 위 오차는 POLY_TOL(mm, 실물) 안.
EXACT_TYPES = {"PLANE", "CYLINDER", "CONE", "SPHERE", "TORUS"}
POLY_FACES = 400          # 면이 이보다 많아도 근사로
POLY_TOL = 0.05           # 메시 허용 오차(외형 대각선 비율 0.1% 와 이 값 중 큰 것)


def needs_poly(shape):
    faces = cq.Shape.cast(shape).Faces()
    return len(faces) > POLY_FACES or any(f.geomType() not in EXACT_TYPES for f in faces)


def _chain(segs, tol=1e-4):
    """근사 숨은선은 짧은 직선 토막으로 나온다 — 끝이 이어진 토막을 한 줄로 잇고, 거의 곧은 점은 덜어 낸다(PDF 크기)."""
    key = lambda p: (round(p[0] / tol), round(p[1] / tol))
    ends = {}
    for i, (a, b) in enumerate(segs):
        ends.setdefault(key(a), []).append(i); ends.setdefault(key(b), []).append(i)
    used = [False] * len(segs)
    out = []
    for i in range(len(segs)):
        if used[i]:
            continue
        used[i] = True
        line = list(segs[i])
        for grow_front in (False, True):
            while True:
                tip = line[0] if grow_front else line[-1]
                nxt = next((j for j in ends.get(key(tip), []) if not used[j]), None)
                if nxt is None:
                    break
                used[nxt] = True
                a, b = segs[nxt]
                far = b if key(a) == key(tip) else a
                if grow_front:
                    line.insert(0, far)
                else:
                    line.append(far)
        out.append(_thin(line))
    return out


def _thin(line, tol=0.01):
    """곧은 줄 위의 가운데 점을 뺀다(tol mm 안에서)."""
    if len(line) < 3:
        return line
    keep = [line[0]]
    for k in range(1, len(line) - 1):
        a, b, c = keep[-1], line[k], line[k + 1]
        dx, dy = c[0] - a[0], c[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1e-9 or abs((b[0] - a[0]) * dy - (b[1] - a[1]) * dx) / L > tol:
            keep.append(b)
    keep.append(line[-1])
    return keep


def _mesh(shape):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    bb = cq.Shape.cast(shape).BoundingBox()
    BRepMesh_IncrementalMesh(shape, max(POLY_TOL, bb.DiagonalLength * 0.001), False, 0.3, True)


def project_both(shape, direction, xdir, poly=None):
    """(보이는 선, 숨은 선)을 한 번의 숨은선 계산으로. poly=None 이면 입체를 보고 정밀/근사를 고른다."""
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    if poly is None:
        poly = needs_poly(shape)
    pr = HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*direction), gp_Dir(*xdir)))
    if poly:
        from OCP.HLRBRep import HLRBRep_PolyAlgo, HLRBRep_PolyHLRToShape
        _mesh(shape)
        algo = HLRBRep_PolyAlgo(shape); algo.Projector(pr); algo.Update()
        h = HLRBRep_PolyHLRToShape(); h.Update(algo)
    else:
        from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
        algo = HLRBRep_Algo(); algo.Add(shape); algo.Projector(pr)
        algo.Update(); algo.Hide()
        h = HLRBRep_HLRToShape(algo)
    res = []
    for comps in ((h.VCompound(), h.OutLineVCompound(), h.Rg1LineVCompound()), (h.HCompound(), h.OutLineHCompound())):
        lines, segs = [], []
        for comp in comps:
            if comp is None or comp.IsNull():
                continue
            for e in cq.Shape.cast(comp).Edges():
                if e.geomType() == "LINE":  # 끝점은 매개변수로(길이 0 토막에 positionAt 를 쓰면 OCC 오류)
                    a, b = e.startPoint(), e.endPoint()
                    if abs(a.x - b.x) + abs(a.y - b.y) > 1e-9:
                        (segs if poly else lines).append([(a.x, a.y), (b.x, b.y)])
                else:
                    try:
                        pts = [e.positionAt(i / 72) for i in range(73)]
                    except Exception:
                        continue
                    lines.append([(p.x, p.y) for p in pts])
        res.append(lines + (_chain(segs) if segs else []))
    return res[0], res[1]


def project(shape, direction, xdir, hidden=False):
    """보이는 모서리(hidden=True 면 숨은 모서리)를 2D 선 목록으로."""
    return project_both(shape, direction, xdir)[1 if hidden else 0]


def drawing_views(solid):
    """옛 모양(hutia_model.drawing_views) 그대로: {이름: 보이는 선}."""
    s = solid.val().wrapped
    return {k: project(s, d, x) for k, (d, x) in VIEW_DIRS.items()}


def _bounds(lines):
    xs = [x for l in lines for x, _ in l]; ys = [y for l in lines for _, y in l]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 1.0, 1.0)


def _n(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


# ───────── 형상에서 치수 뽑기 ─────────
def _cyl(face):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    s = BRepAdaptor_Surface(face.wrapped)
    c = s.Cylinder(); ax = c.Axis(); p, d = ax.Location(), ax.Direction()
    return (p.X(), p.Y(), p.Z()), (d.X(), d.Y(), d.Z()), c.Radius(), s.LastUParameter() - s.FirstUParameter()


def _surf_pt(f):
    """면 위 가운데(uv) 점과 그 점의 바깥 법선(면 방향 반영)."""
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.BRepTools import BRepTools
    from OCP.gp import gp_Pnt, gp_Vec
    u0, u1, v0, v1 = BRepTools.UVBounds_s(f.wrapped)
    p, n = gp_Pnt(), gp_Vec()
    BRepGProp_Face(f.wrapped).Normal((u0 + u1) / 2, (v0 + v1) / 2, p, n)
    return p, n


def features(solid):
    """Z 축과 나란한 원통면을 구멍(안쪽) · 바깥 지름 · 둥근 모서리(반원 미만)로 나눈다.
    돌려주는 것: {"holes": [(x, y, 지름, z0, z1)], "outer": [(지름, z0, z1)], "radii": [(x, y, 반지름)]}"""
    out = {"holes": [], "outer": [], "radii": []}
    acc = {}  # 같은 축 · 반지름 · 높이의 조각 면(OCC 가 원통을 반쪽 둘로 나누기도 함)을 모은다
    for f in solid.val().Faces():
        if f.geomType() == "CONE":  # 기울기(구배) 준 바깥 둘레: 가장 큰 지름을 바깥 지름으로
            bb = f.BoundingBox()
            if abs(bb.xlen - bb.ylen) < 1e-3 * max(bb.xlen, 1):
                out["outer"].append((bb.xlen, bb.zmin, bb.zmax))
            continue
        if f.geomType() != "CYLINDER":
            continue
        try:
            (px, py, pz), d, r, span = _cyl(f)
        except Exception:
            continue
        if abs(abs(d[2]) - 1) > 1e-6:
            continue
        bb = f.BoundingBox()
        # 면 법선이 축 쪽을 보면 재료가 바깥 = 구멍. (면 방향 REVERSED 만 보면 나선에 잘린 원통 조각이 구멍으로 잘못 잡힌다)
        c, n = _surf_pt(f)
        inward = (c.X() - px) * n.X() + (c.Y() - py) * n.Y() < 0
        key = (round(px, 3), round(py, 3), round(r, 4), round(bb.zmin, 2), round(bb.zmax, 2), inward)
        acc[key] = acc.get(key, 0.0) + span
    for (px, py, r, z0, z1, inward), span in acc.items():
        if span >= 2 * math.pi - 1e-3:
            if inward:
                out["holes"].append((px, py, 2 * r, z0, z1))
            else:
                out["outer"].append((2 * r, z0, z1))
        elif span < math.pi + 1e-3:
            out["radii"].append((px, py, r))
    return out


def _group_holes(holes, tol=0.01):
    """같은 지름 · 같은 깊이 구멍끼리 묶는다 → [(지름, [(x, y)…], z0, z1)]"""
    groups = []
    for x, y, dia, z0, z1 in sorted(holes, key=lambda h: -h[2]):
        for g in groups:
            if abs(g[0] - dia) < tol and abs(g[2] - z0) < 0.5 and abs(g[3] - z1) < 0.5:
                if not any(abs(px - x) < 1e-3 and abs(py - y) < 1e-3 for px, py in g[1]):
                    g[1].append((x, y))
                break
        else:
            groups.append([dia, [(x, y)], z0, z1])
    return groups


def mass_g(solid, material):
    import hutia_plm as P
    return solid.val().Volume() / 1000.0 * P.rho(material)


# ───────── 그릴 것 목록 ─────────
class Sheet:
    """종이(mm) 위 그릴 것: line(점들, 굵기, 모양) · text · fill(다각형) · hatch(고리들)."""

    def __init__(self, size="A3"):
        self.name = size
        self.w, self.h = SHEETS[size]
        self.items = []

    def line(self, pts, lw=0.35, style="-", color="black", layer="OUTLINE"):
        self.items.append(("line", [tuple(p) for p in pts], lw, style, color, layer))

    def text(self, x, y, s, size=TXT, ha="left", va="baseline", rot=0.0, color="black", layer="TEXT"):
        self.items.append(("text", x, y, str(s), size, ha, va, rot, color, layer))

    def fill(self, pts, color="black", layer="DIM"):
        self.items.append(("fill", [tuple(p) for p in pts], color, layer))

    def hatch(self, loops, layer="HATCH"):
        self.items.append(("hatch", [[tuple(p) for p in l] for l in loops], layer))

    def rect(self, x0, y0, x1, y1, lw=0.5, layer="FRAME"):
        self.line([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], lw, layer=layer)

    # 화살표 · 치수
    def arrow(self, tip, frm, size=2.5, color=GREEN):
        dx, dy = tip[0] - frm[0], tip[1] - frm[1]; L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        b = (tip[0] - ux * size, tip[1] - uy * size)
        self.fill([tip, (b[0] - uy * size * 0.3, b[1] + ux * size * 0.3), (b[0] + uy * size * 0.3, b[1] - ux * size * 0.3)], color)

    def dim(self, p1, p2, off, label, color=GREEN):
        """p1 · p2 사이 길이 치수. off = 치수선을 띄울 (dx, dy). 글자는 치수선 가운데 위."""
        a = (p1[0] + off[0], p1[1] + off[1]); b = (p2[0] + off[0], p2[1] + off[1])
        ext = 1.5
        L = math.hypot(*off) or 1.0
        ex, ey = off[0] / L * ext, off[1] / L * ext
        self.line([p1, (a[0] + ex, a[1] + ey)], 0.18, color=color, layer="DIM")
        self.line([p2, (b[0] + ex, b[1] + ey)], 0.18, color=color, layer="DIM")
        self.line([a, b], 0.18, color=color, layer="DIM")
        self.arrow(a, b); self.arrow(b, a)
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if ang > 90 or ang <= -90:
            ang += 180
        nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
        self.text((a[0] + b[0]) / 2 + nx * 1.0, (a[1] + b[1]) / 2 + ny * 1.0, label, 3.0, "center", "bottom", ang, color, "DIM")

    def leader(self, tip, at, label, color=GREEN):
        """지시선: tip(가리킬 곳) → at(글자 자리) + 가로 꺾임 + 글자"""
        right = at[0] >= tip[0]
        land = (at[0] + (8 if right else -8), at[1])
        self.line([tip, at, land], 0.18, color=color, layer="DIM")
        self.arrow(tip, at)
        self.text(at[0] + (1 if right else -1), at[1] + 0.8, label, 3.0, "left" if right else "right", "bottom", 0, color, "DIM")


# ───────── 부품 도면 ─────────
def _pick_scale(need_w, need_h, avail_w, avail_h):
    for s in SCALES:
        if need_w * s <= avail_w and need_h * s <= avail_h:
            return s
    return SCALES[-1]


def scale_label(s):
    return f"{_n(s)}:1" if s >= 1 else f"1:{_n(1 / s)}"


def _section(solid):
    """단면 A-A: 외형 중심 Y 에서 XZ 평면으로 잘라 앞쪽 반을 덜어 낸 입체와 잘린 면 고리들."""
    bb = solid.val().BoundingBox()
    cy = bb.center.y
    big = cq.Workplane("XY").box(bb.xlen + 20, bb.ylen + 20, bb.zlen + 20).translate((bb.center.x, cy + (bb.ylen + 20) / 2, bb.center.z))
    half = solid.intersect(big)
    if not half.vals() or half.val().Volume() < 1e-6:
        raise RuntimeError("단면이 비었습니다")
    loops = []
    for f in half.val().Faces():
        if f.geomType() != "PLANE":
            continue
        c = f.Center(); n = f.normalAt(c)
        if abs(c.y - cy) < 1e-4 and n.y < -0.999:
            for w in [f.outerWire()] + list(f.innerWires()):
                pts = []
                for e in w.Edges():  # 모서리 방향이 제각각이라 앞 끝에 이어지게 뒤집어 가며 잇는다
                    k = 1 if e.geomType() == "LINE" else 24
                    seg = [(q.x, q.z) for q in (e.positionAt(i / k) for i in range(k + 1))]
                    if pts:
                        d0 = math.dist(pts[-1], seg[0]); d1 = math.dist(pts[-1], seg[-1])
                        if d1 < d0:
                            seg.reverse()
                    elif len(w.Edges()) > 1:
                        e2 = w.Edges()[1]
                        a, b = e2.positionAt(0), e2.positionAt(1)
                        if min(math.dist(seg[0], (a.x, a.z)), math.dist(seg[0], (b.x, b.z))) < min(math.dist(seg[-1], (a.x, a.z)), math.dist(seg[-1], (b.x, b.z))):
                            seg.reverse()
                    pts += seg
                loops.append(pts)
    return half, loops, cy


def _spans(loops, axis, at):
    """잘린 면 고리들(종이 아닌 실물 x · z)을 선 하나(axis=0: z=at 가로선, 1: x=at 세로선)로 자른 재료 구간 [(a, b)…]."""
    cs = []
    for l in loops:
        for (x0, z0), (x1, z1) in zip(l, l[1:] + l[:1]):
            u0, v0, u1, v1 = (x0, z0, x1, z1) if axis == 0 else (z0, x0, z1, x1)
            if (v0 <= at) != (v1 <= at) and v1 != v0:
                cs.append(u0 + (at - v0) * (u1 - u0) / (v1 - v0))
    cs.sort()
    return [(cs[i], cs[i + 1]) for i in range(0, len(cs) - 1, 2)]


def thickness(loops, bb):
    """컵 모양(속 비움)이면 벽 두께 · 바닥 두께를 단면에서 잰다. 돌려주는 것: {"wall": (x0, x1, z), "bottom": (x, z0, z1)} — 아니면 빈 dict."""
    out = {}
    for f in (0.55, 0.4, 0.7, 0.25):  # 리브 · 턱이 걸리면 다른 높이에서
        zm = bb.zmin + bb.zlen * f
        sp = _spans(loops, 0, zm)
        if len(sp) == 2 and sp[1][0] - sp[0][1] > 0.5 * bb.xlen and max(b - a for a, b in sp) < 0.25 * bb.xlen:
            break
    else:
        return out
    w = min(sp, key=lambda ab: ab[1] - ab[0])  # 얇은 쪽(리브가 붙은 쪽 말고)
    out["wall"] = (w[0], w[1], zm)
    if True:
        for x in (bb.center.x, (sp[0][1] + bb.center.x) / 2):  # 가운데에 구멍이 있으면 벽과 가운데 사이에서
            vs = _spans(loops, 1, x)
            if len(vs) == 1 and abs(vs[0][0] - bb.zmin) < 1e-3 and vs[0][1] - vs[0][0] < 0.25 * bb.zlen:
                out["bottom"] = (x, vs[0][0], vs[0][1])
                break
    return out


def part_sheet(solid, title="휴티아 도면", part_name="부품", material="스테인리스", dwg_no=None,
               author="휴티아", rev="A", size="A3", section=True, hidden=True, date=None):
    sh = Sheet(size)
    W, H = sh.w, sh.h
    sh.rect(MARGIN, MARGIN, W - MARGIN, H - MARGIN, 0.7)
    s3 = solid.val().wrapped
    poly = needs_poly(s3)
    both = {k: project_both(s3, d, x, poly) for k, (d, x) in VIEW_DIRS.items()}
    views = {k: v[0] for k, v in both.items()}
    hid = {k: v[1] for k, v in both.items()} if hidden else {}
    b = {k: _bounds(v) for k, v in views.items()}
    sec = None
    if section:
        try:
            half, loops, cy = _section(solid)
            sec = (project_both(half.val().wrapped, *VIEW_DIRS["정면도"], poly)[0], loops, cy)
            b["단면 A-A"] = _bounds(sec[0])
        except Exception:
            sec = None
    fw = b["정면도"][2] - b["정면도"][0]; fh = b["정면도"][3] - b["정면도"][1]
    tw = b["평면도"][3] - b["평면도"][1]; rw = b["우측면도"][2] - b["우측면도"][0]
    cols = [fw, rw] + ([fw] if sec else [])
    gap = 28.0  # 종이 위 뷰 사이(치수 자리)
    avail_w = W - 2 * MARGIN - 20 - gap * len(cols)
    avail_h = H - 2 * MARGIN - TB_H - 24 - gap * 2 - 24
    s = _pick_scale(sum(cols), fh + tw, avail_w, avail_h)
    # 자리: 정면도 왼쪽 아래 · 평면도 그 위 · 우측면도 오른쪽 · 단면 A-A 맨 오른쪽(정면도 줄)
    x0 = MARGIN + 18; y0 = MARGIN + TB_H + 22
    y0 += max(0.0, (avail_h - (fh + tw) * s) / 2)
    x0 += max(0.0, (avail_w - sum(cols) * s) / 2)
    org = {"정면도": (x0, y0), "평면도": (x0, y0 + fh * s + gap + 24), "우측면도": (x0 + fw * s + gap, y0)}
    if sec:
        org["단면 A-A"] = (org["우측면도"][0] + rw * s + gap, y0)

    def P(view, x, y):
        ox, oy = org[view]; bx, by = b[view][0], b[view][1]
        return (ox + (x - bx) * s, oy + (y - by) * s)

    for k, lines in views.items():
        for l in lines:
            sh.line([P(k, x, y) for x, y in l], 0.5)
        for l in hid.get(k, []):
            sh.line([P(k, x, y) for x, y in l], 0.25, "--", "#555555", "HIDDEN")
    bb = solid.val().BoundingBox()
    size3 = {"정면도": (bb.xlen, bb.zlen), "평면도": (bb.xlen, bb.ylen), "우측면도": (bb.ylen, bb.zlen)}
    for k in ("정면도", "평면도", "우측면도"):
        X0, Y0, X1, Y1 = b[k]; w, h = size3[k]
        sh.dim(P(k, X0, Y0), P(k, X1, Y0), (0, -8), _n(w))
        sh.dim(P(k, X1, Y0), P(k, X1, Y1), (8, 0), _n(h))
        sh.text((P(k, X0, Y0)[0] + P(k, X1, Y0)[0]) / 2, P(k, X0, Y0)[1] - 19, k, TXT, "center")
    # 중심선(돌림 부품): 정면도 · 단면에 축
    ft = features(solid)
    if ft["outer"] or ft["holes"]:
        ax_x = bb.center.x
        for k in ("정면도",) + (("단면 A-A",) if sec else ()):
            sh.line([P(k, ax_x, b[k][1] - 4 / s), P(k, ax_x, b[k][3] + 4 / s)], 0.18, "-.", "#c0392b", "CENTER")
    # 바깥 지름 Ø — 가장 큰 바깥 원통 하나를 정면도 위쪽에
    if ft["outer"]:
        d, z0, z1 = max(ft["outer"], key=lambda o: o[0])
        cx = bb.center.x
        zz = min(z1, b["정면도"][3])
        sh.dim(P("정면도", cx - d / 2, zz), P("정면도", cx + d / 2, zz), (0, 6), "Ø" + _n(d))
    # 구멍 Ø — 평면도에 지시선 「n-Ø d」, 같은 지름은 한 번만
    holes = _group_holes(ft["holes"])
    callouts = []
    for i, (dia, pts, z0, z1) in enumerate(holes[:8]):
        x, y = pts[0]
        tip = P("평면도", x + dia / 2 * 0.7071, y + dia / 2 * 0.7071)
        X1, Y1 = b["평면도"][2], b["평면도"][3]
        at = (P("평면도", X1, Y1)[0] + 16, P("평면도", X1, Y1)[1] - 6 - i * 7)
        # 관통: 구멍 양 끝 바로 바깥이 둘 다 재료가 아니면(빈 곳이면) 관통, 아니면 막힌 구멍 깊이
        v = solid.val()
        thru = not v.isInside(cq.Vector(x, y, z0 - 0.05)) and not v.isInside(cq.Vector(x, y, z1 + 0.05))
        label = (f"{len(pts)}-" if len(pts) > 1 else "") + "Ø" + _n(dia) + (" 관통" if thru else f" 깊이 {_n(z1 - z0)}")
        sh.leader(tip, at, label)
        callouts.append(label)
        for (hx, hy) in pts:  # 구멍 중심 십자선
            c = P("평면도", hx, hy); r = max(dia / 2 * s + 1.5, 2.5)
            sh.line([(c[0] - r, c[1]), (c[0] + r, c[1])], 0.13, "-.", "#c0392b", "CENTER")
            sh.line([(c[0], c[1] - r), (c[0], c[1] + r)], 0.13, "-.", "#c0392b", "CENTER")
    # 반지름 R — 평면도에 서로 다른 값 4개까지
    seen = []
    for (x, y, r) in ft["radii"]:
        if any(abs(r - q) < 1e-3 for q in seen) or len(seen) >= 4:
            continue
        seen.append(r)
        tip = P("평면도", x + r * 0.7071, y - r * 0.7071)
        sh.leader(tip, (tip[0] + 6, tip[1] - 6), "R" + _n(r))
    # 단면 A-A: 반 덜어 낸 모양 + 잘린 면 빗금 + 평면도에 자른 선
    if sec:
        lines, loops, cy = sec
        for l in lines:
            sh.line([P("단면 A-A", x, y) for x, y in l], 0.5)
        if loops:
            sh.hatch([[P("단면 A-A", x, y) for x, y in l] for l in loops])
        X0, Y0, X1, Y1 = b["단면 A-A"]
        thk = thickness(loops, bb)  # 벽 · 바닥 두께(컵 모양일 때)
        # 얇은 두께는 종이 위에서 1~2mm 라 치수선 대신 지시선 「벽 t3」 · 「바닥 t3」
        if "wall" in thk:
            wx0, wx1, wz = thk["wall"]
            tip = P("단면 A-A", (wx0 + wx1) / 2, wz)
            sh.leader(tip, (tip[0] - 8, tip[1] + 10), "벽 t" + _n(wx1 - wx0))  # 바깥 왼쪽으로
        if "bottom" in thk:
            bx, bz0, bz1 = thk["bottom"]
            tip = P("단면 A-A", bx, (bz0 + bz1) / 2)
            sh.leader(tip, (tip[0] + 12, tip[1] - 12), "바닥 t" + _n(bz1 - bz0))  # 아래 바깥으로
        sh.meta_thk = thk
        sh.text((P("단면 A-A", X0, Y0)[0] + P("단면 A-A", X1, Y0)[0]) / 2, P("단면 A-A", X0, Y0)[1] - 19, "단면 A-A", TXT, "center")
        a0 = P("평면도", b["평면도"][0], cy); a1 = P("평면도", b["평면도"][2], cy)
        sh.line([(a0[0] - 16, a0[1]), (a1[0] + 16, a1[1])], 0.25, "-.", "#c0392b", "CENTER")
        for (px, py), sgn in ((a0, -1), (a1, 1)):
            q = (px + sgn * 16, py)
            sh.line([q, (q[0], q[1] + 5)], 0.5, layer="CENTER")  # 보는 방향(정면에서 +Y 쪽을 봄 → 위로 꺾임)
            sh.arrow((q[0], q[1] + 5), (q[0], q[1]), 2.5, "black")
            sh.text(q[0] + sgn * 1.5, q[1] + 1, "A", 4.0, "left" if sgn > 0 else "right", "bottom")
    # 표제란
    m = mass_g(solid, material)
    title_block(sh, title=title, part=part_name, dwg_no=dwg_no or f"HT-{part_name}", material=material,
                scale=scale_label(s), author=author, rev=rev, mass=f"{m:.1f} g", date=date)
    sh.meta = {"scale": s, "holes": callouts, "radii": seen, "section": bool(sec), "thickness": getattr(sh, "meta_thk", {})}
    return sh


def title_block(sh, title, part, dwg_no, material, scale, author="휴티아", rev="A", mass="", date=None):
    x1, y0 = sh.w - MARGIN, MARGIN
    x0, y1 = x1 - TB_W, y0 + TB_H
    sh.rect(x0, y0, x1, y1, 0.7)
    date = date or datetime.date.today().isoformat()
    # 칸: 위 줄(도면 이름 · 부품명) / 가운데 2줄(도번 · 재질 · 척도 / 작성 · 날짜 · 판 · 무게) / 아래(투상 · 단위 · 회사)
    rows = [y0, y0 + 9, y0 + 18, y0 + 27, y1]
    for y in rows[1:-1]:
        sh.line([(x0, y), (x1, y)], 0.35, layer="FRAME")
    cols = [x0, x0 + 60, x0 + 120, x1]
    for x in cols[1:-1]:
        sh.line([(x, y0), (x, y0 + 27)], 0.35, layer="FRAME")

    def cell(ci, ri, label, val):
        cx = cols[ci] + 1.5; cy = rows[ri] + 1.6
        sh.text(cx, cy + 4.3, label, 2.2, color="#666666")
        sh.text(cx, cy, val, 3.2)
    sh.text(x0 + 2, y1 - 6.5, f"{title}  ·  {part}", 4.5)
    cell(0, 2, "도번", dwg_no); cell(1, 2, "재질", material); cell(2, 2, "척도", scale)
    cell(0, 1, "작성", author); cell(1, 1, "날짜", date); cell(2, 1, "판 · 무게", f"{rev}  ·  {mass}" if mass else rev)
    cell(0, 0, "투상", "3각법"); cell(1, 0, "단위", "mm"); cell(2, 0, "회사", "HUROM")
    # 3각법 기호(작은 원뿔대 두 개)
    sx, sy = cols[1] - 16, rows[0] + 4.5
    sh.line([(sx, sy - 2), (sx, sy + 2), (sx + 5, sy + 3), (sx + 5, sy - 3), (sx, sy - 2)], 0.25, layer="FRAME")
    for r in (3.0, 2.0):  # 3각법: 원뿔대 옆모습 왼쪽 · 동심원 오른쪽
        sh.line([(sx + 10 + r * math.cos(t / 24 * 2 * math.pi), sy + r * math.sin(t / 24 * 2 * math.pi)) for t in range(25)], 0.25, layer="FRAME")


def bom_table(sh, rows, x1=None, y0=None):
    """부품표: 표제란 바로 위, 아래에서 위로(KS: 번호 1 이 맨 아래)."""
    x1 = x1 or sh.w - MARGIN
    y0 = y0 or MARGIN + TB_H
    widths = [12, 62, 50, 16, 40]
    heads = ["번호", "부품명", "재질", "수량", "무게(g)"]
    x0 = x1 - sum(widths); rh = 7.0
    allrows = [[str(r["no"]), r["name"], r["material"], str(r["qty"]), _n(r["mass_g"])] for r in rows] + [heads]
    for i, vals in enumerate(allrows):
        yy = y0 + i * rh
        sh.rect(x0, yy, x1, yy + rh, 0.35)
        x = x0
        for w, v in zip(widths, vals):
            sh.line([(x, yy), (x, yy + rh)], 0.35, layer="FRAME")
            sh.text(x + 1.5, yy + 2.2, v, 3.0 if i < len(rows) else 3.0)
            x += w
    return y0 + len(allrows) * rh


# ───────── 조립 도면 ─────────
def assembly_sheet(doc, built, title="휴티아 조립도", author="휴티아", rev="A", size="A3", date=None):
    import hutia_assembly as A
    import hutia_model as M
    rows = A.bom(doc, built)
    comp = A.assembly_solid(doc, built)
    sh = Sheet(size)
    W, H = sh.w, sh.h
    sh.rect(MARGIN, MARGIN, W - MARGIN, H - MARGIN, 0.7)
    s3 = comp.val().wrapped
    vf = project(s3, *VIEW_DIRS["정면도"]); vt = project(s3, *VIEW_DIRS["평면도"])
    bf, bt = _bounds(vf), _bounds(vt)
    fw, fh = bf[2] - bf[0], bf[3] - bf[1]; tw, th = bt[2] - bt[0], bt[3] - bt[1]
    bom_top = MARGIN + TB_H + 7.0 * (len(rows) + 1)
    BAL = 70.0  # 정면도 오른쪽 풍선 줄 자리
    # 배치 두 가지 중 척도가 큰 쪽: 위아래(평면도가 정면도 위) · 옆(정면도 | 풍선 | 평면도, 윗줄 맞춤 — 오른쪽 위 빈 곳을 쓴다)
    s_stack = _pick_scale(fw, fh + th, W - 2 * MARGIN - 200 - 40, H - 2 * MARGIN - 50 - 30)
    s_side = _pick_scale(fw + BAL + tw, fh, W - 2 * MARGIN - 30 - 20, H - 2 * MARGIN - 18 - 14)
    if s_side > s_stack:  # 옆 배치는 평면도가 부품표 · 표제란과 겹치지 않을 때만
        top_y = MARGIN + 18 + fh * s_side
        right_x = MARGIN + 30 + (fw + tw) * s_side + BAL
        if right_x > W - MARGIN - 4 or (right_x > W - MARGIN - TB_W and top_y - th * s_side < bom_top + 12):
            s_side = 0.0
    if s_side > s_stack:
        s = s_side
        org_f = (MARGIN + 30, MARGIN + 18); org_t = (org_f[0] + fw * s + BAL, org_f[1] + (fh - th) * s)
    else:
        s = s_stack
        org_f = (MARGIN + 30, MARGIN + 30); org_t = (MARGIN + 30, MARGIN + 30 + fh * s + 30)

    def PF(x, y): return (org_f[0] + (x - bf[0]) * s, org_f[1] + (y - bf[1]) * s)
    def PT(x, y): return (org_t[0] + (x - bt[0]) * s, org_t[1] + (y - bt[1]) * s)
    for l in vf: sh.line([PF(x, y) for x, y in l], 0.5)
    for l in vt: sh.line([PT(x, y) for x, y in l], 0.5)
    sh.text(*PF(bf[0], bf[3] + 6 / s), "정면도", TXT); sh.text(*PT(bt[0], bt[3] + 6 / s), "평면도", TXT)
    sh.dim(PF(bf[0], bf[1]), PF(bf[2], bf[1]), (0, -8), _n(fw))
    sh.dim(PF(bf[2], bf[1]), PF(bf[2], bf[3]), (8, 0), _n(fh))
    # 풍선 번호: 부품 외형 중심(정면도) → 오른쪽 바깥 원
    no = {}
    for r in rows:
        no[r["name"]] = r["no"]
    tips = []
    for i, p in enumerate(doc["parts"]):
        sp = M.placed(p, built[i][0])
        if sp is None or p.get("hidden"):
            continue
        c = sp.val().BoundingBox().center
        tips.append((PF(c.x, c.z), p))
    tips.sort(key=lambda t: -t[0][1])  # 위에 있는 부품부터 위 풍선 — 지시선이 서로 엇갈리지 않게
    for k, (tip, p) in enumerate(tips):
        bx = PF(bf[2], 0)[0] + 45; by = PF(0, bf[3])[1] - 8 - k * 14
        sh.line([tip, (bx - 5, by)], 0.25, color="black", layer="DIM")
        sh.fill([(tip[0] + 0.8 * math.cos(t / 8 * 2 * math.pi), tip[1] + 0.8 * math.sin(t / 8 * 2 * math.pi)) for t in range(9)], "black")
        sh.line([(bx + 5 * math.cos(t / 36 * 2 * math.pi), by + 5 * math.sin(t / 36 * 2 * math.pi)) for t in range(37)], 0.35, layer="DIM")
        from hutia_assembly import _base_name
        sh.text(bx, by - 1.3, str(no.get(_base_name(p["name"]), "?")), 3.5, "center")
    bom_table(sh, rows)
    total = sum(r["mass_g"] * r["qty"] for r in rows)
    title_block(sh, title=title, part=f"조립 · 부품 {sum(r['qty'] for r in rows)}개", dwg_no="HT-ASM",
                material="부품표 참조", scale=scale_label(s), author=author, rev=rev, mass=f"{total:.1f} g", date=date)
    errs = A.interference(doc, built)
    if errs:
        sh.text(W - MARGIN - 4, H - MARGIN - 6, "간섭: " + ", ".join(f"{a}↔{b} {v}mm³" for a, b, v in errs[:4]), 3.0, "right", color="#c0392b")
    sh.meta = {"scale": s, "bom": rows, "interference": errs}
    return sh


# ───────── 그리기(PDF · PNG · SVG / DXF) ─────────
def render(sh, path):
    low = path.lower()
    if low.endswith(".dxf"):
        return _render_dxf(sh, path)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Polygon, PathPatch
    from matplotlib.path import Path
    for fn in ("Malgun Gothic", "NanumGothic"):
        if any(fn == f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = fn; break
    plt.rcParams["hatch.linewidth"] = 0.4
    inch = 25.4
    fig = plt.figure(figsize=(sh.w / inch, sh.h / inch))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, sh.w); ax.set_ylim(0, sh.h); ax.set_aspect("equal"); ax.axis("off")
    pt = 72 / inch  # mm → pt
    ls = {"-": "solid", "--": (0, (4, 2)), "-.": (0, (8, 2, 1.5, 2))}
    for it in sh.items:
        if it[0] == "line":
            _, pts, lw, st, col, _ = it
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=col, lw=lw * pt, linestyle=ls.get(st, "solid"), solid_capstyle="round")
        elif it[0] == "text":
            _, x, y, s, size, ha, va, rot, col, _ = it
            ax.text(x, y, s, fontsize=size * pt / 0.72, ha=ha, va=va, rotation=rot, color=col, rotation_mode="anchor")
        elif it[0] == "fill":
            ax.add_patch(Polygon(it[1], closed=True, color=it[2], lw=0))
        elif it[0] == "hatch":
            verts, codes = [], []
            for l in it[1]:
                if len(l) < 3: continue
                verts += l + [l[0]]; codes += [Path.MOVETO] + [Path.LINETO] * (len(l) - 1) + [Path.CLOSEPOLY]
            if verts:
                ax.add_patch(PathPatch(Path(verts, codes), facecolor="none", edgecolor="#333333", hatch="////", lw=0.3))
    dpi = 200 if low.endswith(".png") else None
    fig.savefig(path, dpi=dpi); plt.close(fig)
    return path


def _render_dxf(sh, path):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    doc = ezdxf.new("R2010", setup=True); msp = doc.modelspace()
    for name, col in (("OUTLINE", 7), ("HIDDEN", 8), ("CENTER", 1), ("DIM", 3), ("TEXT", 7), ("FRAME", 7), ("HATCH", 8), ("BEND", 5)):
        if name not in doc.layers:
            doc.layers.add(name, color=col)
    doc.layers.get("HIDDEN").dxf.linetype = "DASHED" if "DASHED" in doc.linetypes else "Continuous"
    doc.layers.get("CENTER").dxf.linetype = "CENTER" if "CENTER" in doc.linetypes else "Continuous"
    doc.styles.add("HUTIA", font="malgun.ttf")
    al = {("left", "baseline"): TextEntityAlignment.LEFT, ("center", "baseline"): TextEntityAlignment.CENTER,
          ("right", "baseline"): TextEntityAlignment.RIGHT, ("left", "bottom"): TextEntityAlignment.BOTTOM_LEFT,
          ("center", "bottom"): TextEntityAlignment.BOTTOM_CENTER, ("right", "bottom"): TextEntityAlignment.BOTTOM_RIGHT,
          ("center", "top"): TextEntityAlignment.TOP_CENTER, ("left", "top"): TextEntityAlignment.TOP_LEFT}
    for it in sh.items:
        if it[0] == "line":
            _, pts, lw, st, col, layer = it
            msp.add_lwpolyline(pts, dxfattribs={"layer": layer})
        elif it[0] == "text":
            _, x, y, s, size, ha, va, rot, col, layer = it
            t = msp.add_text(s, height=size, rotation=rot, dxfattribs={"layer": layer, "style": "HUTIA"})
            t.set_placement((x, y), align=al.get((ha, va), TextEntityAlignment.LEFT))
        elif it[0] == "fill":
            h = msp.add_hatch(color=3, dxfattribs={"layer": it[3]}); h.paths.add_polyline_path(it[1], is_closed=True)
        elif it[0] == "hatch":
            h = msp.add_hatch(dxfattribs={"layer": it[2]}); h.set_pattern_fill("ANSI31", scale=0.5)
            for l in it[1]:
                if len(l) >= 3:
                    h.paths.add_polyline_path(l, is_closed=True)
    doc.saveas(path)
    return path


# ───────── 바깥에서 부르는 것(hutia_model 과 같은 모양) ─────────
def export_drawing(solid, path, title="휴티아 도면", part_name="부품", **kw):
    """부품 도면 → .pdf · .png · .svg · .dxf. kw: material · dwg_no · author · rev · size(A3/A4) · section · hidden"""
    sh = part_sheet(solid, title=title, part_name=part_name, **kw)
    render(sh, path)
    return path


def export_assembly_drawing(doc, built, path, title="휴티아 조립도", **kw):
    sh = assembly_sheet(doc, built, title=title, **kw)
    render(sh, path)
    return path
