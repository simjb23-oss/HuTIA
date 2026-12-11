# 설계 규정 검사 고칠 곳 2개(김호철 2026-12-11, 곽두팔 주간 일정 msg_9967c862 ①) — 원본 hutia_design_rules · _ui 는 고치지 않고 install() 로 감싼다
#
#   ① 곡면 구배: 원래 MOLD-DRAFT 는 hutia_molding.draft_check 를 써서 「평면」 옆벽만 봤다 → 곧은 원통 · 세운 모서리 R · 자유 곡면 옆벽이 구배 0° 여도 합격.
#      여기서는 평면은 법선 하나, 곡면은 삼각형마다 |n·d| 로 재고(hutia_draft_check 의 삼각망 · 법선 함수 그대로),
#      곡면은 구배 모자란 넓이가 그 면의 CURVED_FRAC(5%) · 0.5mm² 넘고 파팅선이 그 면을 지나가지 않을 때만 센다 — 가로 누운 원통 · 공처럼 파팅선이 지나가는 곡면은
#      모자란 띠가 넓이의 1% 안팎이라 세지 않는다. 경계 ±3° 안 곡면 삼각형은 곡면의 정확한 법선으로 다시 잰다.
#      빼기 방향 짐작(guess_pull)은 곡면 구배 + 언더컷(광선이 제 몸에 막히는 넓이)까지 넣어 고른다 — 컵을 옆으로 빼는 방향을 거른다.
#   ② 두께 경고: 원래 MOLD-WALL-VAR = (95% − 5%) / 평균 이라 리브 뿌리 · 보스 · 끝단 광선 때문에 실부품이 모두 경고(54~166%).
#      여기서는 기준 살두께 t0 = 넓이 가중 가운데 값, 「t0 ±25% 안에 드는 넓이 비율」이 WALL_IN_MIN(60%) 이상이면 합격.
#      두꺼운 곳(> 1.5 t0)은 싱크 마크 자리로 넓이 비율만 정보로 적는다.
#      MOLD-WALL(오류)은 5%~95% 범위 대신 기준 살두께 t0 가 권장 범위 안인지 + 얇은 곳(5%)이 권장 최소의 0.5배 이상인지로 본다.
#
#   install()  → R.check_draft · RU.guess_pull · RU.check 를 바꿔 끼운다(앱 · 출도 검사 · 캐시 모두 새 판정). 두 번 불러도 한 번만.
#   check(solid, material, pull=None, walls=None) → RU.check 와 같은 모양 {"rows","human","material","pull","counts"}
#   draft_faces(solid, angle_min, pull) → {"faces","area","plane","curved","list"} · undercut_area(solid, pull) · wall_stats(t, area) → {"t0","p5","p95","in_frac","thick_frac"}
import math

import numpy as np

import hutia_design_rules as R

CURVED_FRAC = 0.05      # 곡면: 구배 모자란 넓이 비율이 이보다 크고
CURVED_MIN = 0.5        #       그 넓이가 0.5mm² 넘고, 면 안에서 각이 ±최소 각을 양쪽으로 넘나들지(= 파팅선이 그 면을 지나감) 않을 때 센다
WALL_BAND = 0.25        # 기준 살두께 ±25%
WALL_IN_MIN = 0.60      # 그 띠 안 넓이가 60% 이상이면 두께 고름 합격
THICK_X = 1.5           # 두꺼운 곳 = 기준의 1.5배 넘는 곳(싱크 마크 자리)
THIN_X = 0.5            # 얇은 곳(5%)이 권장 최소의 이 배 아래면 오류
_AX = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def _shape(s):
    return s.val() if hasattr(s, "val") else s


# ───────── ① 곡면 구배 ─────────
_FT = {}
NEAR = 3.0              # 판정 경계 ± 이 안(도)의 곡면 삼각형은 곡면의 정확한 법선으로 다시 잰다(거친 삼각망 법선 오차)
UNDERCUT_W = 3.0        # 빼기 방향 짐작: 언더컷은 금형으로 아예 못 빼니 구배 모자람보다 3배 무겁게
N_RAY = 3000            # 빼기 방향 짐작 때 언더컷을 볼 광선 수(넓이 비례로 고른 삼각형 가운데)


class _Face:
    __slots__ = ("i", "kind", "f", "n", "a", "c", "exact")

    def __init__(self, i, kind, f, n, a, c):
        self.i, self.kind, self.f, self.n, self.a, self.c = i, kind, f, n, a, c
        self.exact = np.zeros(len(a), bool)


def _faces(solid):
    """면마다 _Face(번호, 종류, 법선 N×3, 넓이 N, 삼각형 가운데 N×3). 같은 입체는 한 번만 삼각망을 짠다."""
    import hutia_draft_check as DC
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    s = _shape(solid)
    k = id(s.wrapped)
    if k in _FT and _FT[k][0] is s.wrapped:
        return _FT[k][1]
    diag = max(DC._diag(s), 1e-6)
    BRepMesh_IncrementalMesh(s.wrapped, diag * 0.004, False, 0.3, True)
    out = []
    for i, f in enumerate(s.Faces()):
        kind = f.geomType()
        pts, tris = DC._mesh(f)
        if pts is None or not len(tris):
            n = f.normalAt(); c = f.Center()
            fo = _Face(i, kind, f, np.array([[n.x, n.y, n.z]]), np.array([f.Area()]), np.array([[c.x, c.y, c.z]]))
            fo.exact[:] = True; out.append(fo); continue
        nn, ok, ar = DC.tri_normals(pts, tris)
        cen = pts[tris].mean(axis=1)
        if kind == "PLANE":                       # 평면은 정확한 법선 하나(삼각형은 언더컷 광선 자리로만 쓴다)
            n = f.normalAt(f.Center()); nn = np.tile([n.x, n.y, n.z], (len(tris), 1))
        fo = _Face(i, kind, f, nn[ok], ar[ok], cen[ok])
        if kind == "PLANE":
            fo.exact[:] = True
        out.append(fo)
    if len(_FT) > 16:
        _FT.clear()
    _FT[k] = (s.wrapped, out)
    return out


def _refine(fo, idx):
    """곡면 삼각형 idx 의 법선을 곡면 위 정확한 법선(가운데 점을 면에 내린 자리)으로 바꾼다 — 한 번 잰 것은 다시 안 잰다."""
    idx = idx[~fo.exact[idx]]
    if not len(idx):
        return
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    from OCP.BRep import BRep_Tool
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.gp import gp_Pnt, gp_Vec
    sas = ShapeAnalysis_Surface(BRep_Tool.Surface_s(fo.f.wrapped))
    g = BRepGProp_Face(fo.f.wrapped)     # 면 방향(REVERSED)까지 반영한 법선
    P, N = gp_Pnt(), gp_Vec()
    for k in idx:
        try:
            uv = sas.ValueOfUV(gp_Pnt(*fo.c[k]), 1e-6)
            g.Normal(uv.X(), uv.Y(), P, N)
        except Exception:
            continue
        n = np.array([N.X(), N.Y(), N.Z()]); L = np.linalg.norm(n)
        if L > 1e-14:
            fo.n[k] = n / L
    fo.exact[idx] = True


def _bad(fo, d, lim):
    s = np.abs(fo.n @ d)
    if fo.kind != "PLANE":
        near = np.nonzero(s < math.sin(math.radians(min(89.0, lim + NEAR))))[0]
        if len(near):
            _refine(fo, near); s = np.abs(fo.n @ d)
    return s < math.sin(math.radians(lim))


def draft_faces(solid, angle_min=0.5, pull=(0, 0, 1)):
    """구배 모자란 옆벽: 평면은 |n·d| < sin(각), 곡면은 그런 삼각형 넓이가 면의 CURVED_FRAC 넘을 때. (양쪽 금형 — 부호는 안 본다, 원래 규정과 같음)"""
    d = np.asarray(pull, float); d = d / np.linalg.norm(d)
    rows, area, npl, ncu = [], 0.0, 0, 0
    for fo in _faces(solid):
        bad = _bad(fo, d, angle_min)
        ba = float(fo.a[bad].sum()); tot = float(fo.a.sum()) or 1.0
        if fo.kind == "PLANE":
            if not bad.any():
                continue
            npl += 1
        else:
            sd = fo.n @ d; lim = math.sin(math.radians(angle_min))
            if ba / tot <= CURVED_FRAC or ba <= CURVED_MIN or (sd.min() < -lim and sd.max() > lim):
                continue
            ncu += 1
        area += ba
        rows.append({"index": fo.i, "kind": fo.kind, "bad_area": round(ba, 2), "frac": round(ba / tot, 3)})
    return {"faces": npl + ncu, "area": round(area, 1), "plane": npl, "curved": ncu, "list": rows}


def check_draft(solid, material="ABS", pull=(0, 0, 1), textured=0.0):
    lim = R.molding_rules(material)["draft_min"] + textured / 0.025
    d = draft_faces(solid, lim, pull)
    return [R._row("MOLD-DRAFT", d["faces"] == 0, d["faces"], 0,
                   f"구배 {lim:.1f}° 미만 옆벽 {d['faces']}면(평면 {d['plane']} · 곡면 {d['curved']}) · {d['area']}mm²")]


def _tree(solid):
    # 앱에서는 sys.modules["vtk"] 가 줄인 묶음(hutia_vtk)이라 vtk.util · vtkOBBTree 가 없다 → vtkmodules 에서 바로(곽두팔 2026-12-11)
    import types
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
    from vtkmodules.vtkFiltersGeneral import vtkOBBTree
    vtk = types.SimpleNamespace(vtkPoints=vtkPoints, vtkPolyData=vtkPolyData, vtkCellArray=vtkCellArray, vtkOBBTree=vtkOBBTree)
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    s = _shape(solid); key = ("obb", id(s.wrapped))
    if key in _FT and _FT[key][0] is s.wrapped:
        return _FT[key][1]
    _faces(solid)
    import hutia_draft_check as DC
    P, T, off = [], [], 0
    for f in s.Faces():
        p, t = DC._mesh(f)
        if p is None or not len(t):
            continue
        P.append(p); T.append(t + off); off += len(p)
    P = np.vstack(P); T = np.vstack(T)
    pd = vtk.vtkPolyData(); vp = vtk.vtkPoints(); vp.SetData(numpy_to_vtk(P.astype(float), deep=True)); pd.SetPoints(vp)
    cells = np.hstack([np.full((len(T), 1), 3), T]).astype(np.int64).ravel()
    ca = vtk.vtkCellArray(); ca.SetCells(len(T), numpy_to_vtkIdTypeArray(cells, deep=True)); pd.SetPolys(ca)
    tree = vtk.vtkOBBTree(); tree.SetDataSet(pd); tree.BuildLocator()
    v = (tree, float(np.linalg.norm(P.max(0) - P.min(0))))
    _FT[key] = (s.wrapped, v)
    return v


def undercut_area(solid, pull):
    """빼기 방향 ±d 로 금형 두 쪽을 뺄 때 막히는 넓이(어림): 넓이 비례로 고른 삼각형 가운데에서 법선 쪽(+d 또는 −d)으로 광선을 쏴
    제 몸에 맞으면 언더컷. 컵을 옆으로 빼는 것처럼 구배는 모자라지 않아도 못 빼는 방향을 거른다."""
    import vtk
    fs = _faces(solid); tree, span = _tree(solid)
    d = np.asarray(pull, float); d = d / np.linalg.norm(d)
    N = np.vstack([fo.n for fo in fs]); A = np.concatenate([fo.a for fo in fs]); C = np.vstack([fo.c for fo in fs])
    sd = N @ d; use = np.abs(sd) > 0.05
    if not use.any():
        return 0.0
    idx = np.nonzero(use)[0]
    if len(idx) > N_RAY:
        rng = np.random.default_rng(0); idx = rng.choice(idx, N_RAY, replace=False, p=A[idx] / A[idx].sum())
        w = A[use].sum() / len(idx); ws = np.full(len(idx), w)
    else:
        ws = A[idx]
    eps = 1e-3 * span; pts = vtk.vtkPoints(); blocked = 0.0
    for k, wk in zip(idx, ws):
        dirn = d if sd[k] > 0 else -d
        p0 = C[k] + N[k] * eps + dirn * eps
        if tree.IntersectWithLine(p0.tolist(), (p0 + dirn * 2 * span).tolist(), pts, None) != 0 and pts.GetNumberOfPoints():
            blocked += wk
    return round(float(blocked), 1)


def guess_pull(solid, material="ABS"):
    """X · Y · Z 중 「구배 모자란 옆벽 넓이(곡면 포함) + 3 × 언더컷 넓이」가 가장 작은 축 → ((x, y, z), {축: 넓이})"""
    lim = R.molding_rules(material)["draft_min"]
    area = {ax: round(draft_faces(solid, lim, v)["area"] + UNDERCUT_W * undercut_area(solid, v), 1) for ax, v in _AX.items()}
    best = min(area, key=lambda k: area[k])
    return tuple(int(c) for c in _AX[best]), area


# ───────── ② 두께 경고 ─────────
def _wq(t, w, qs):
    o = np.argsort(t); c = np.cumsum(w[o]) / w.sum()
    return [float(t[o][min(np.searchsorted(c, q), len(o) - 1)]) for q in qs]


def wall_stats(t, area):
    """삼각형마다 살두께 t · 넓이 → 기준 살두께(넓이 가운데 값)와 고름 비율."""
    t = np.asarray(t, float); w = np.asarray(area, float)
    ok = ~np.isnan(t) & (w > 0)
    if not ok.any():
        return None
    t, w = t[ok], w[ok]
    p5, t0, p95 = _wq(t, w, (0.05, 0.5, 0.95))
    W = w.sum()
    inb = float(w[np.abs(t - t0) <= WALL_BAND * t0].sum() / W)
    thick = float(w[t > THICK_X * t0].sum() / W)
    return {"t0": round(t0, 2), "p5": round(p5, 2), "p95": round(p95, 2), "in_frac": round(inb, 3), "thick_frac": round(thick, 3)}


def check_wall(st, material="ABS"):
    r = R.molding_rules(material)
    t0, p5 = st["t0"], st["p5"]
    ok = r["wall_min"] <= t0 <= r["wall_max"] and p5 >= THIN_X * r["wall_min"] - 1e-9
    out = [R._row("MOLD-WALL", ok, (t0, p5), (r["wall_min"], r["wall_max"]),
                  f"기준 살두께 {t0:.2f}mm (권장 {r['wall_min']}~{r['wall_max']}) · 얇은 곳 5% {p5:.2f}mm (최소 {THIN_X * r['wall_min']:.2f})"),
           R._row("MOLD-WALL-VAR", st["in_frac"] >= WALL_IN_MIN - 1e-9, st["in_frac"], WALL_IN_MIN,
                  f"기준 살두께 ±{WALL_BAND * 100:.0f}% 안 넓이 {st['in_frac'] * 100:.0f}% (권장 {WALL_IN_MIN * 100:.0f}% 이상 — 모자라면 수축 · 휨) · "
                  f"두꺼운 곳(>{THICK_X}배) {st['thick_frac'] * 100:.0f}%")]
    return out


def measure(solid, material="ABS"):
    import hutia_thickness as TH
    r = R.molding_rules(material)
    a = TH.analyze(_shape(solid), tmin=r["wall_min"], tmax=r["wall_max"], nmax=8000)
    p, tri = a["pts"], a["tris"]
    ar = 0.5 * np.linalg.norm(np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]]), axis=1)
    return wall_stats(a["t"], ar), a


# ───────── 묶음 검사(RU.check 자리) ─────────
def check(solid, material="ABS", pull=None, walls=None, **kw):
    import hutia_design_rules_ui as RU
    mat, known = RU.rule_material(material)
    info = []
    if not known:
        info.append(f"재질 「{material or '없음'}」을 규정 표에서 못 찾아 ABS 기준으로 봤습니다")
    if pull is None:
        pull, areas = guess_pull(solid, mat)
        info.append("빼기 방향 짐작 " + ("+X" if pull[0] else "+Y" if pull[1] else "+Z") + " (곡면 구배 모자람 + 3×언더컷 넓이 " +
                    " · ".join(f"{k} {v:.0f}" for k, v in areas.items()) + " mm²)")
    else:
        info.append(f"빼기 방향 {tuple(pull)}(부품 속성)")
    wall_rows = []
    if walls is not None:            # 숫자로 준 살두께는 원래 규정(최소 · 최대 · 차이)
        wall_rows = R.check_wall(walls, mat)
    else:
        st, a = measure(solid, mat)
        if st is None:
            info.append("살두께를 못 쟀습니다(광선이 맞은편 벽에 안 닿음)")
        else:
            wall_rows = check_wall(st, mat)
            info.append(f"살두께 잼: 5% {st['p5']} · 기준(가운데) {st['t0']} · 95% {st['p95']} mm (넓이 기준, 못 잰 곳 {a['nan_pct']}%)")
    rows = wall_rows + R.check_part(solid=solid, material=mat, walls=None, pull=pull, **kw)
    for r in rows:
        r["level"] = RU.level(r)
    rows += [{"rule": "측정", "ok": True, "value": None, "limit": None, "msg": m, "level": "정보"} for m in info]
    done = {r["rule"].split("-")[0] + "-" + r["rule"].split("-")[1] if r["rule"].count("-") else r["rule"] for r in rows}
    human = [R.rule(x[0]) for x in R.RULES if not x[4] or x[0] not in done]
    counts = {lv: sum(1 for r in rows if r["level"] == lv) for lv in RU.LEVELS}
    return {"rows": rows, "human": human, "material": mat, "pull": tuple(pull), "counts": counts}


def install():
    import hutia_design_rules_ui as RU
    if getattr(RU, "_rules_fix", False):
        return
    R.check_draft = check_draft          # check_part 가 부르는 구배 판정
    RU.guess_pull = guess_pull
    RU.check = check                     # check_part_of(캐시) · 화면 · 출도 검사가 모두 이걸 부른다
    RU._CACHE.clear()
    RU._rules_fix = True
