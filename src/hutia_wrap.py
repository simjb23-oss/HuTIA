# 휴티아 감싸기(Wrap) — 평면에 그린 선 · 모양을 원통 · 원뿔 · 회전면에 감는다(조태산 2026-12-11, 곽두팔 배분 ②)
#   쓰임: 믹서기 용기 눈금 · 로고 · 글자 띠를 곡면에 새기기 / 돋우기, 원통 위 나선 아닌 자유 곡선 홈 길.
#   감는 법: 곡면의 회전축(d)과 그린 선의 무게중심에서 축으로 내린 방향(ref)으로 틀을 잡고,
#            그린 점 p 의 높이 h = (p−o)·d, 옆 거리 s = (p−o)·(d×ref) 를 → 높이 h 의 곡면 반지름 r(h) 에서 각 θ = s / r(h) 로 옮긴다.
#            그래서 높이마다 옆 길이(둘레 길이)가 그대로 지켜진다 — 원통은 정확한 전개, 원뿔 · 회전면은 높이별 둘레 보존.
#   ① wrap_curve(curve, face, off)          그린 선(Edge · Wire · 여러 개) → 곡면 위 3D 곡선(B-스플라인)
#   ② wrap_face(wire, face)                 닫힌 선 → 곡면 위 조각 면(감싸기 곡면)
#   ③ wrap_solid(groups, face, lo, hi)      닫힌 모양(바깥 + 구멍) → 곡면 법선 방향 lo~hi 두께 입체(새기기 · 돋우기 도구)
#   곡면 작업 「wrap」(감싸기) · 부품 작업 「wrap_emboss」(감싸기 새기기: 스케치 + 고른 면 + 깊이, op cut/union).
# 붙이기: hutia_model 다음에 `import hutia_wrap` · 앱은 `hutia_wrap.install(self)`(곡면 「선 · 점 · 평면」 메뉴 + 부품 단추).
import math

import numpy as np
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_SurfaceOfRevolution, GeomAbs_Sphere, GeomAbs_Torus
from OCP.BRepTools import BRepTools
from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.ShapeFix import ShapeFix_Face

import hutia_model as M

NAMES = {"wrap": "감싸기 곡선"}
TR_WRAP = {"wrap_emboss": ("감싸기 새기기", "Wrap emboss", "包覆刻印")}
EMB_DEFAULTS = {"sketch": "", "face": None, "depth": 0.5, "above": 0.2, "n": 0.0}


def _v(x):
    if hasattr(x, "toTuple"):
        x = x.toTuple()
    return np.asarray(x, float)


# ───────── 곡면 틀: 축 · 높이별 반지름 ─────────
class Frame:
    """곡면 face 의 회전축 o · d 와 반지름 r(h)."""

    def __init__(self, face):
        if not isinstance(face, cq.Face):
            sh = face if hasattr(face, "Faces") else cq.Shape.cast(face)
            fs = sh.Faces()
            if len(fs) != 1:
                raise RuntimeError(f"감싸기: 감길 곡면은 면 하나여야 합니다(지금 {len(fs)}면)")
            face = fs[0]
        self.face = face
        ad = BRepAdaptor_Surface(face.wrapped)
        t = ad.GetType()
        if t == GeomAbs_Cylinder:
            ax = ad.Cylinder().Axis(); self.kind = "원통"
        elif t == GeomAbs_Cone:
            ax = ad.Cone().Axis(); self.kind = "원뿔"
        elif t == GeomAbs_SurfaceOfRevolution:
            ax = ad.AxeOfRevolution(); self.kind = "회전면"
        elif t == GeomAbs_Sphere:
            ax = ad.Sphere().Position().Axis(); self.kind = "구"
        elif t == GeomAbs_Torus:
            ax = ad.Torus().Axis(); self.kind = "토러스"
        else:
            raise RuntimeError("감싸기: 원통 · 원뿔 · 회전면(구 · 토러스 포함)만 감을 수 있습니다 — 고른 면은 " + face.geomType())
        L, D = ax.Location(), ax.Direction()
        self.o = np.array([L.X(), L.Y(), L.Z()]); self.d = np.array([D.X(), D.Y(), D.Z()])
        # 높이별 반지름 — 면(다듬기 전 곡면) 격자 점에서
        u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
        s = BRep_Tool.Surface_s(face.wrapped)
        H, R = [], []
        for u in np.linspace(u0, u1, 9):
            for v in np.linspace(v0, v1, 81):
                p = s.Value(float(u), float(v)); q = np.array([p.X(), p.Y(), p.Z()]) - self.o
                h = q @ self.d; H.append(h); R.append(np.linalg.norm(q - h * self.d))
        H, R = np.array(H), np.array(R)
        k = np.argsort(H); H, R = H[k], R[k]
        hu, idx = np.unique(np.round(H, 6), return_index=True)
        self.hs = hu; self.rs = np.array([R[(H.round(6) == h)].mean() for h in hu])
        self.hmin, self.hmax = float(H.min()), float(H.max())
        if self.rs.min() < 1e-6 and self.kind not in ("원뿔", "구"):
            raise RuntimeError("감싸기: 곡면이 축 위를 지납니다")

    def r(self, h):
        if len(self.hs) == 1:
            return float(self.rs[0])
        if self.kind == "원통":
            return float(self.rs.mean())
        # 범위 밖은 끝 기울기로 늘인다(원뿔이 짧을 때)
        if h < self.hs[0] or h > self.hs[-1]:
            i = (0, 1) if h < self.hs[0] else (-2, -1)
            h0, h1, r0, r1 = self.hs[i[0]], self.hs[i[1]], self.rs[i[0]], self.rs[i[1]]
            return float(r0 + (r1 - r0) * (h - h0) / (h1 - h0)) if abs(h1 - h0) > 1e-12 else float(r0)
        return float(np.interp(h, self.hs, self.rs))

    def setup(self, pts):
        """그린 점들의 무게중심으로 ref(축 → 그린 곳) · side 방향을 정한다."""
        c = np.mean(pts, axis=0) - self.o
        rad = c - (c @ self.d) * self.d
        if np.linalg.norm(rad) < 1e-9:   # 축 위에 그렸으면 X(또는 Y) 쪽
            for g in ((1.0, 0, 0), (0, 1.0, 0)):
                rad = np.asarray(g) - (np.asarray(g) @ self.d) * self.d
                if np.linalg.norm(rad) > 1e-6:
                    break
        self.ref = rad / np.linalg.norm(rad)
        self.side = np.cross(self.d, self.ref)

    def map(self, P, off=0.0):
        """점들 P(N×3) → 곡면(+ 법선 방향 off) 위 점들."""
        Q = np.asarray(P, float) - self.o
        h = Q @ self.d; s = Q @ self.side
        out = np.empty_like(Q)
        for i in range(len(Q)):
            r = self.r(h[i])
            if r < 1e-9:
                raise RuntimeError("감싸기: 그린 선이 곡면의 꼭짓점(반지름 0) 높이를 지납니다")
            th = s[i] / r
            nrm = self._normal(h[i], th) if off else None
            base = self.o + h[i] * self.d + r * (math.cos(th) * self.ref + math.sin(th) * self.side)
            out[i] = base if nrm is None else base + off * nrm
        return out

    def _normal(self, h, th):
        """높이 h · 각 th 자리의 바깥 법선(반지름 기울기 dr/dh 를 반영 — 원뿔은 비스듬)."""
        e = 1e-3 * max(1.0, abs(self.hmax - self.hmin))
        dr = (self.r(h + e) - self.r(h - e)) / (2 * e)
        radial = math.cos(th) * self.ref + math.sin(th) * self.side
        n = radial - dr * self.d
        return n / np.linalg.norm(n)


def _edges(curve):
    if isinstance(curve, (list, tuple)):
        out = []
        for c in curve:
            out += _edges(c)
        return out
    return curve.Edges() if hasattr(curve, "Edges") else [cq.Edge(curve)]


def _samples(e, n=None):
    L = e.Length()
    k = int(n or max(24, min(400, L / 0.5)))
    if e.geomType() == "LINE":
        k = max(12, min(k, 80))
    return np.array([e.positionAt(t, "length").toTuple() for t in np.linspace(0, 1, k)])


def _spline(Q, closed):
    pts = [cq.Vector(*map(float, q)) for q in (Q[:-1] if closed else Q)]
    return cq.Edge.makeSpline(pts, periodic=closed)


def _wrap_edges(edges, F, off=0.0, n=None):
    out = []
    for e in edges:
        P = _samples(e, n)
        closed = bool(np.linalg.norm(P[0] - P[-1]) < 1e-7)
        out.append(_spline(F.map(P, off), closed))
    return out


def _assemble(edges):
    ws = cq.Wire.combine(edges, tol=1e-4)
    return ws


def _dev(face, edges, k=30):
    """감은 선이 곡면에서 떨어진 최대 거리(mm)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.gp import gp_Pnt
    m = 0.0
    for e in edges:
        for t in np.linspace(0, 1, k):
            p = e.positionAt(t)
            dd = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(p.x, p.y, p.z)).Vertex(), face.wrapped)
            m = max(m, dd.Value())
    return m


def wrap_curve(curve, face, off=0.0, n=None, report=None):
    """그린 선 → 곡면 위 3D 곡선. 이어진 것은 Wire 로, 여럿이면 Compound."""
    F = Frame(face); es = _edges(curve)
    if not es:
        raise RuntimeError("감싸기: 감을 선이 없습니다")
    F.setup(np.vstack([_samples(e, 24) for e in es]))
    out = _wrap_edges(es, F, off, n)
    ws = _assemble(out)
    if report is not None:
        report.update(kind=F.kind, dev=_dev(F.face, out) if not off else None, length=sum(e.Length() for e in out),
                      flat_length=sum(e.Length() for e in es), wires=len(ws))
    return ws[0] if len(ws) == 1 else cq.Compound.makeCompound(ws)


def _face_on(F, outer, holes=()):
    """곡면 위에 감은 닫힌 Wire(바깥 + 구멍)로 조각 면."""
    srf = BRep_Tool.Surface_s(F.face.wrapped)

    def mk(o, rev=False):
        m = BRepBuilderAPI_MakeFace(srf, (o.wrapped.Reversed() if rev else o.wrapped), True)
        if not m.IsDone():
            raise RuntimeError("감싸기 곡면: 곡면 위에 면을 만들지 못했습니다")
        fx = ShapeFix_Face(m.Face()); fx.Perform()
        return cq.Face(fx.Face())
    f = mk(outer)
    if f.Area() > F.face.Area() * 0.999 + 1e-6 or f.Area() < 1e-9:   # 고리 방향이 거꾸로면 바깥(나머지 전부)이 잡힌다 → 뒤집어 다시
        f = mk(outer, True)
    for h in holes:
        hf = mk(h)
        if hf.Area() > F.face.Area() * 0.999 + 1e-6:
            hf = mk(h, True)
        f = f.cut(hf).Faces()[0]
    return f


def wrap_face(wire, face, report=None):
    """닫힌 그린 선 → 곡면 위 조각 면. wire 가 [(바깥, [구멍…])] 이면 구멍 뚫린 면들(Compound)."""
    F = Frame(face)
    if isinstance(wire, list) and wire and isinstance(wire[0], tuple):
        groups = wire
    else:
        es = _edges(wire)
        F.setup(np.vstack([_samples(e, 24) for e in es]))
        ws = _assemble(_wrap_edges(es, F))
        if len(ws) != 1 or not ws[0].IsClosed():
            raise RuntimeError("감싸기 곡면: 닫힌 선 하나를 고르세요")
        f = _face_on(F, ws[0])
        if report is not None:
            report.update(kind=F.kind, area=f.Area())
        return f
    allw = [w for o, ins in groups for w in [o] + list(ins)]
    F.setup(np.vstack([_samples(e, 24) for w in allw for e in w.Edges()]))
    W_ = lambda w: cq.Wire.assembleEdges(_wrap_edges(w.Edges(), F))
    fs = [_face_on(F, W_(o), [W_(h) for h in ins]) for o, ins in groups]
    if report is not None:
        report.update(kind=F.kind, area=sum(f.Area() for f in fs))
    return fs[0] if len(fs) == 1 else cq.Compound.makeCompound(fs)


def _thick(F, f, amount):
    """조각 면 f 를 곡면 바깥(+) · 안(−) 쪽으로 |amount| 만큼 두껍게."""
    c = f.Center(); n = _v(f.normalAt(c))
    q = _v(c) - F.o; rad = q - (q @ F.d) * F.d
    outward = float(n @ rad) > 0
    t = abs(amount) if (amount > 0) == outward else -abs(amount)
    return f.thicken(t)


def wrap_solid(groups, face, lo=-0.5, hi=0.2, n=None):
    """닫힌 모양들 [(바깥 Wire, [구멍 Wire…])] → 곡면 법선 방향 lo~hi(mm) 두께의 입체(여럿이면 합침).
    lo < 0 = 곡면 안쪽, hi > 0 = 바깥쪽. 새기기는 (−깊이, +여유), 돋우기는 (−여유, +높이)."""
    if hi <= lo or lo > 0 or hi < 0:
        raise RuntimeError("감싸기 입체: 두께 범위는 안쪽(−) ~ 바깥(+) 이어야 합니다")
    F = Frame(face)
    allw = [w for o, ins in groups for w in [o] + list(ins)]
    F.setup(np.vstack([_samples(e, 24) for w in allw for e in w.Edges()]))
    W_ = lambda w: cq.Wire.assembleEdges(_wrap_edges(w.Edges(), F, 0.0, n))
    out = None
    for o, ins in groups:
        f = _face_on(F, W_(o), [W_(h) for h in ins])
        parts = [_thick(F, f, x) for x in (lo, hi) if abs(x) > 1e-9]
        s = parts[0] if len(parts) == 1 else parts[0].fuse(parts[1])
        out = s if out is None else out.fuse(s)
    if out is None or out.Volume() <= 1e-12:
        raise RuntimeError("감싸기 입체를 만들지 못했습니다")
    return out.clean()


# ───────── 부품 작업 「감싸기 새기기」 ─────────
_orig_apply = M._apply


def _apply(solid, f, ctx):
    if f["type"] != "wrap_emboss":
        return _orig_apply(solid, f, ctx)
    if solid is None:
        raise RuntimeError("감싸기 새기기: 앞에 입체가 없습니다")
    p = M.resolved_params(f, ctx["env"])
    if not p.get("face"):
        raise RuntimeError("감싸기 새기기: 감을 곡면(면)을 고르지 않았습니다")
    face = M.find_face(solid, p["face"])
    if isinstance(face, int):
        face = solid.val().Faces()[face]
    groups = M._closed_of(p["sketch"], ctx, "감쌀 모양 스케치")[0]
    d, a = float(p.get("depth", 0.5)), float(p.get("above", 0.2))
    if d <= 0:
        raise RuntimeError("감싸기 새기기: 깊이(높이)는 0 보다 커야 합니다")
    cut = f.get("op", "cut") == "cut"
    tool = wrap_solid(groups, face, -d if cut else -a, a if cut else d, int(p["n"]) if p.get("n") else None)
    ctx["ops"][f["id"]] = "cut" if cut else "union"
    tw = cq.Workplane(obj=tool)
    return (solid.cut(tw) if cut else solid.union(tw)), tw


if "wrap_emboss" not in M.FEATURES:
    M.FEATURES["wrap_emboss"] = ("감싸기 새기기", dict(EMB_DEFAULTS), False)
    M._apply = _apply
    try:
        import hutia_tags as T
        T.DEFAULT.setdefault("wrap_emboss", ("감싸기 새기기", ["눈금 새기기", "로고 새기기", "글자 돋우기", "감싸기"],
                                              {"depth": "깊이(높이)", "above": "여유"}))
    except Exception:
        pass


def add_emboss(part, solid, face_idx, sketch_fid, depth=0.5, emboss=False, **kw):
    """부품에 「감싸기 새기기」 작업을 더한다. solid = 그 부품의 지금 입체(면 참조를 만들 것), emboss=True 면 돋우기."""
    f = M.new_feature(part, "wrap_emboss", sketch=sketch_fid, face=M.face_ref(solid, face_idx), depth=float(depth), **kw)
    f["op"] = "union" if emboss else "cut"
    if emboss:
        f["name"] = f"감싸기 돋우기.{sum(1 for g in part['features'] if g['type'] == 'wrap_emboss')}"
    return f


# ───────── 앱: 곡면 작업 「감싸기 곡선」 + 부품 단추 ─────────
def _run(orig_run):
    def run_op(app_, o):
        if o["op"] not in NAMES:
            return orig_run(app_, o)
        import hutia_gsd_ui as GU
        p = dict(o.get("params", {}))
        got = [(r, GU.resolve(app_, r)[0]) for r in o.get("inputs", [])]
        F = [x for r, x in got if r["kind"] == "face"]
        E = [x for r, x in got if r["kind"] == "edge"]
        if len(F) != 1 or not E:
            raise RuntimeError("감싸기: 감을 선(모서리)들과 감길 곡면(면) 하나를 고르세요")
        rep = {}
        if p.get("surface"):
            s = wrap_face(E, F[0], report=rep)
            return s, f"{rep['kind']}에 감은 조각 면 · 넓이 {rep['area']:.1f} mm²"
        s = wrap_curve(E, F[0], float(p.get("off", 0.0)), report=rep)
        dv = f" · 곡면과 어긋남 {rep['dev']:.4f} mm" if rep.get("dev") is not None else ""
        lvl = "ok" if rep.get("dev") is None or rep["dev"] < 0.01 else "warn"
        return s, f"{rep['kind']}에 감음 · 길이 {rep['flat_length']:.1f} → {rep['length']:.1f} mm{dv}", lvl
    return run_op


def _ask(app, title, fields):
    try:
        import hutia_gsd_extra_ui as X
        return X.ask(app, title, fields)
    except ImportError:
        a = dict(getattr(app, "_extra_answer", None) or {})
        return {k: a.get(k, d) for k, _, d, _ in fields}


def add_emboss_ui(app):
    """[감싸기 새기기]: 부품에서 원통 · 원뿔 면 하나를 고르고 누름 → 가장 최근 스케치의 닫힌 모양을 감아 새김(돋우기 선택)."""
    pi = app.cur_part
    faces = [idx for (q, kind, idx) in app.sel_items if q == pi and kind == "face"]
    sks = app._feats_of(pi, ("sketch",))
    if not faces or not sks:
        app.statusBar().showMessage("감싸기 새기기: 감을 모양을 스케치로 그리고, 부품의 원통 · 원뿔 면 하나를 고른 뒤 누르세요"); return None
    solid = app.built[pi][0]
    names = [(g["name"], g["id"]) for g in reversed(sks)]
    v = _ask(app, "감싸기 새기기 — 스케치 모양을 곡면에 감아 새김", [
        ("sketch", "감을 모양 스케치", sks[-1]["id"], names),
        ("depth", "깊이 · 높이(mm)", 0.5, (0.001, 1e3)), ("emboss", "돋우기(끄면 새기기)", False, None)])
    if v is None:
        return None
    try:
        Frame(solid.val().Faces()[faces[0]])
    except RuntimeError as e:
        app.statusBar().showMessage(str(e)); return None
    app.push_undo()
    f = add_emboss(app.doc["parts"][pi], solid, faces[0], v["sketch"], v["depth"], bool(v.get("emboss")))
    app._after_add(f)
    return f


def install(app=None):
    import hutia_gsd_ui as GU
    if not getattr(GU, "_wrap_installed", False):
        for k, v in NAMES.items():
            GU.OPS.setdefault(k, v)
        GU.run_op = _run(GU.run_op)
        try:
            GU.TIPS["wrap"] = "평면에 그린 선(모서리)들을 고르고 마지막에 원통 · 원뿔 · 회전 곡면 하나를 고르세요 → 둘레 길이를 지켜 곡면에 감은 곡선"
            GU.GLYPH["wrap"] = "◎"
        except Exception:
            pass
        GU._wrap_installed = True
    if app is None or getattr(app, "_wrap_app", False):
        return
    app._wrap_app = True

    def go_wrap():
        s = GU.selection(app)
        E = [r for r in s if r["kind"] == "edge"]; F = [r for r in s if r["kind"] == "face"]
        if not E or len(F) != 1:
            app.statusBar().showMessage("감싸기 곡선: 감을 선들(Ctrl)과 감길 곡면 하나를 고르세요"); return None
        v = _ask(app, "감싸기 곡선", [("off", "곡면에서 띄우기(mm)", 0.0, (-1e3, 1e3)), ("surface", "닫힌 선이면 곡면 조각으로", False, None)])
        if v is None:
            return None
        GU.show_panel(app); o = GU.add_op(app, "wrap", E + F, dict(v)); app.refresh_view()
        return o
    app.gsd_wrap = go_wrap
    menu = getattr(app, "gsd_wire_menu", None)
    if menu is not None:
        a = menu.addAction(NAMES["wrap"]); a.setToolTip(GU.TIPS.get("wrap", "")); a.triggered.connect(lambda *_: go_wrap())
        acts = getattr(app, "gsd_tb_actions", None)
        if isinstance(acts, dict):
            acts[NAMES["wrap"]] = a
    # 부품 작업대 단추
    import hutia_app as H
    from PySide6.QtWidgets import QToolButton
    from PySide6.QtCore import QSize, Qt
    for k, v in TR_WRAP.items():
        H.TR.setdefault(k, v)
    have = {k for _, k in app.tool_btns}
    pages = {wk: app.tabs.widget(i) for i, wk in enumerate(app.wb_keys)}
    page = pages.get("wb_part")
    if page is not None and "wrap_emboss" not in have:
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        b = QToolButton(); b.setIcon(app._icon("◎")); b.setIconSize(QSize(30, 30)); b.setText(app.t("wrap_emboss"))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName("wrap_emboss")
        b.setToolTip("스케치 모양(눈금 · 로고)을 고른 원통 · 원뿔 면에 감아 새기거나 돋운다")
        b.clicked.connect(lambda _=False: add_emboss_ui(app))
        hl.insertWidget(at, b); app.tool_btns.append((b, "wrap_emboss"))
    m = getattr(app, "menus", {}).get("insert")
    if m is not None:
        m.addAction(app.t("wrap_emboss"), lambda: add_emboss_ui(app))
    app.add_wrap_emboss = lambda: add_emboss_ui(app)
