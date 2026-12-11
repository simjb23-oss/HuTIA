# 휴티아 배율 · 비례 · 금형 수축 보정 (박철중 2026-12-11, 곽두팔 기능 채우기 ④ — CATIA Scaling · Affinity)
#   scaling(배율)    한 배율로 키우기 · 줄이기. 기준 = 원점 · 입체 가운데 · 점(cx, cy, cz). plane 을 XY · XZ · YZ 로 주면
#                    그 평면에서 수직 방향으로만 늘린다(CATIA Scaling 의 평면 기준). 모양 종류(원 · 평면)는 그대로.
#   affinity(비례)   축마다 따로 x · y · z 배율(CATIA Affinity). 기준 = 원점 · 가운데 · 점. 축은 문서 축(X · Y · Z) 또는 기준 축계
#                    (ox, oy, oz + 방향 xdir · zdir). 원은 타원이 되므로 면이 B-스플라인으로 바뀔 수 있다.
#   shrink(수축 보정) 금형 치수 = 부품 치수 × (1 + 수축률). 값을 비우면 부품 재질의 수축률(hutia_mold.SHRINK · 재질표)을 쓴다.
#                    흐름 방향 · 직각 방향이 다르면 pct_x · pct_y · pct_z 로 축마다(빈칸이면 pct). 기준 = 입체 가운데(기본).
#   셋 다 hutia_model 을 고치지 않고 FEATURES · _apply 에 더한다(hutia_pd_more 방식). 값은 「=식」 도 된다.
#   끼우기: import hutia_affinity; hutia_affinity.install(self)  — 파트 디자인 탭 단추 3개 + 삽입 메뉴
import sys
import cadquery as cq
import hutia_model as M

NEW = {
    "scaling":  ("배율",     {"ratio": 1.0, "ref": "origin", "cx": 0.0, "cy": 0.0, "cz": 0.0, "plane": ""}, False),
    "affinity": ("비례",     {"x": 1.0, "y": 1.0, "z": 1.0, "ref": "origin", "cx": 0.0, "cy": 0.0, "cz": 0.0,
                              "xdir": [1.0, 0.0, 0.0], "zdir": [0.0, 0.0, 1.0]}, False),
    "shrink":   ("수축 보정", {"material": "", "pct": "", "pct_x": "", "pct_y": "", "pct_z": "", "ref": "center",
                              "cx": 0.0, "cy": 0.0, "cz": 0.0}, False),
}
TAGS = {"scaling": ("배율", ["스케일", "크기 배율", "키우기", "줄이기"], {"ratio": "배율"}),
        "affinity": ("비례", ["축 배율", "어피니티", "늘리기"], {"x": "x 배율", "y": "y 배율", "z": "z 배율"}),
        "shrink": ("수축 보정", ["금형 수축", "수축률", "성형 수축"], {"pct": "수축률"})}
_cur = {"part": None}
_prev = {}


# ───────── 모양 계산 ─────────
def _solid(solid):
    if solid is None:
        raise RuntimeError("늘릴 입체가 없습니다 — 먼저 몸체를 만드세요")
    return solid.val() if hasattr(solid, "val") else solid


def _center(sh, p):
    ref = str(p.get("ref", "origin") or "origin")
    if ref == "center":
        bb = sh.BoundingBox(); return cq.Vector((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, (bb.zmin + bb.zmax) / 2)
    if ref == "point":
        return cq.Vector(float(p["cx"]), float(p["cy"]), float(p["cz"]))
    return cq.Vector(0, 0, 0)


def _unit(v, name):
    v = cq.Vector(*[float(x) for x in v])
    if v.Length < 1e-12:
        raise RuntimeError(f"{name} 방향이 0 입니다")
    return v.normalized()


def gtransform(sh, kx, ky, kz, c=cq.Vector(0, 0, 0), xdir=(1, 0, 0), zdir=(0, 0, 1)):
    """축계(c, xdir, zdir) 기준 축마다 배율. 셋이 같으면 닮음 변환(모양 종류 유지), 다르면 일반 변환."""
    from OCP.gp import gp_GTrsf, gp_Mat, gp_XYZ, gp_Trsf, gp_Pnt
    from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform, BRepBuilderAPI_Transform
    for k in (kx, ky, kz):
        if not k > 0:
            raise RuntimeError("배율은 0 보다 커야 합니다")
    if abs(kx - ky) < 1e-12 and abs(ky - kz) < 1e-12:
        t = gp_Trsf(); t.SetScale(gp_Pnt(c.x, c.y, c.z), float(kx))
        return cq.Shape.cast(BRepBuilderAPI_Transform(sh.wrapped, t, True).Shape())
    ez = _unit(zdir, "z"); ex = _unit(xdir, "x")
    ex = (ex - ez * ex.dot(ez))
    if ex.Length < 1e-9:
        raise RuntimeError("x 방향이 z 방향과 겹칩니다")
    ex = ex.normalized(); ey = ez.cross(ex)
    R = [[ex.x, ey.x, ez.x], [ex.y, ey.y, ez.y], [ex.z, ey.z, ez.z]]     # 열 = 축계 축
    K = (kx, ky, kz)
    A = [[sum(R[i][m] * K[m] * R[j][m] for m in range(3)) for j in range(3)] for i in range(3)]   # R · K · Rᵀ
    tr = [c.x - sum(A[0][j] * (c.x, c.y, c.z)[j] for j in range(3)),
          c.y - sum(A[1][j] * (c.x, c.y, c.z)[j] for j in range(3)),
          c.z - sum(A[2][j] * (c.x, c.y, c.z)[j] for j in range(3))]
    g = gp_GTrsf(gp_Mat(*A[0], *A[1], *A[2]), gp_XYZ(*tr))
    return cq.Shape.cast(BRepBuilderAPI_GTransform(sh.wrapped, g, True).Shape())


def shrink_pct(material):
    """재질 → 성형 수축률 %. hutia_mold.SHRINK(재질표 포함) 에 없으면 None."""
    try:
        import hutia_mold as MO
        v = MO.SHRINK.get(material)
        if v is not None:
            return float(v)
    except Exception:
        pass
    try:
        import hutia_materials as HM
        v = HM.shrink(material)
        return None if v is None else float(v)
    except Exception:
        return None


def _blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def shrink_values(p, material=None):
    """수축 보정 값 → (pct_x, pct_y, pct_z, 쓴 재질). pct 가 비면 재질표에서."""
    mat = (p.get("material") or "").strip() if isinstance(p.get("material"), str) else p.get("material")
    mat = mat or material
    if _blank(p.get("pct")):
        base = shrink_pct(mat) if mat else None
        if base is None:
            raise RuntimeError(f"재질 「{mat or '없음'}」 의 수축률을 모릅니다 — 수축률(%)을 직접 넣으세요")
    else:
        base = float(p["pct"])
    out = [base if _blank(p.get(k)) else float(p[k]) for k in ("pct_x", "pct_y", "pct_z")]
    for v in out:
        if not (-5.0 <= v <= 10.0):
            raise RuntimeError(f"수축률 {v:g}% 는 범위 밖입니다(−5 ~ 10%)")
    return out[0], out[1], out[2], mat


def cache_key(f, part, env=None):
    """다시 만들기 캐시 키에 더할 값 — 피처 글 밖에서 오는 것: 부품 재질과 그 재질의 수축률(재질표를 고쳐도 다시)."""
    pm = (f.get("params") or {}).get("material")
    mats = [m.strip() for m in (pm, part.get("material")) if isinstance(m, str) and m.strip()]
    return repr([(m, shrink_pct(m)) for m in mats])


def _apply_new(solid, f, ctx):
    t = f["type"]
    p = M.resolved_params(f, ctx["env"])
    sh = _solid(solid)
    if t == "scaling":
        k = float(p["ratio"]); c = _center(sh, p)
        pl = str(p.get("plane", "") or "").upper()
        if pl in ("XY", "XZ", "YZ"):
            kk = {"XY": (1, 1, k), "XZ": (1, k, 1), "YZ": (k, 1, 1)}[pl]
            return cq.Workplane(obj=gtransform(sh, *kk, c)), None
        return cq.Workplane(obj=gtransform(sh, k, k, k, c)), None
    if t == "affinity":
        return cq.Workplane(obj=gtransform(sh, float(p["x"]), float(p["y"]), float(p["z"]), _center(sh, p),
                                           p.get("xdir") or (1, 0, 0), p.get("zdir") or (0, 0, 1))), None
    if t == "shrink":
        part = _cur["part"]
        px, py, pz, mat = shrink_values(p, part.get("material") if part else None)
        ctx.setdefault("warn", {})[f["id"]] = f"수축 보정 {mat or ''} x {px:g}% · y {py:g}% · z {pz:g}%".replace("  ", " ")
        return cq.Workplane(obj=gtransform(sh, 1 + px / 100, 1 + py / 100, 1 + pz / 100, _center(sh, dict(p, ref=p.get("ref") or "center")))), None
    raise RuntimeError(t)


def add_shrink(doc, part_index, pct=None):
    """부품 끝에 수축 보정 피처를 더한다(금형 치수 만들기). pct 를 안 주면 재질표 값. → 피처 dict"""
    part = doc["parts"][part_index]
    f = M.new_feature(part, "shrink")
    if pct is not None:
        f["params"]["pct"] = pct
    if f not in part["features"]:
        part["features"].append(f)
    return f


# ───────── 끼우기 ─────────
def install(app=None):
    if not _prev:
        M.FEATURES.update(NEW)
        _prev["apply"] = M._apply
        _prev["rebuild"] = M.rebuild

        def _apply(solid, f, ctx):
            if f["type"] in NEW:
                return _apply_new(solid, f, ctx)
            return _prev["apply"](solid, f, ctx)

        def rebuild(part, *a, **k):       # 수축 보정이 부품 재질을 알 수 있게(ctx 에는 부품이 없음)
            old = _cur["part"]; _cur["part"] = part
            try:
                return _prev["rebuild"](part, *a, **k)
            finally:
                _cur["part"] = old
        M._apply = _apply; M.rebuild = rebuild
        try:  # 재질을 바꾸면 캐시에 남은 옛 수축 값을 쓰지 않게
            import hutia_rebuild_cache as RC
            RC.KEY_EXTRA["shrink"] = cache_key
        except Exception:
            pass
        try:
            import hutia_tags as T
            for k, v in TAGS.items():
                T.DEFAULT.setdefault(k, v)
        except Exception:
            pass
    if app is not None:
        _install_ui(app)
    return True


def uninstall():
    if _prev:
        M._apply = _prev.pop("apply"); M.rebuild = _prev.pop("rebuild")
        RC = sys.modules.get("hutia_rebuild_cache")
        if RC is not None and RC.KEY_EXTRA.get("shrink") is cache_key:
            RC.KEY_EXTRA.pop("shrink")
        for k in NEW:
            M.FEATURES.pop(k, None)


TOOLS = [("scaling", "⤢", "배율", "몸 전체를 한 배율로 — 기준 원점 · 가운데(center) · 점(point), 평면(XY · XZ · YZ)을 주면 그 수직 방향만"),
         ("affinity", "⇲", "비례", "축마다 따로 늘리기(x · y · z 배율) — 기준 원점 · 가운데 · 점, 축 방향 xdir · zdir"),
         ("shrink", "◫", "수축 보정", "금형 치수 = 부품 × (1 + 수축률). 비우면 부품 재질의 수축률(PP 1.5% · ABS 0.5% …), 축마다 pct_x · y · z")]


def _install_ui(app):
    if getattr(app, "aff_btns", None) is not None:
        return
    from PySide6.QtCore import Qt, QSize
    from PySide6.QtWidgets import QToolButton, QSpacerItem
    app.aff_btns = {}
    try:
        i = app.wb_keys.index("wb_part")
        hl = app.tabs.widget(i).layout()
        at = next(k for k in range(hl.count()) if isinstance(hl.itemAt(k), QSpacerItem))
        for n, (ft, glyph, name, tip) in enumerate(TOOLS):
            b = QToolButton(); b.setIcon(app._icon(glyph, "#1f5fa8")); b.setIconSize(QSize(30, 30)); b.setText(name); b.setToolTip(tip)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName("aff_" + ft)
            b.clicked.connect(lambda _=False, t=ft: app.add_feature(t))
            hl.insertWidget(at + n, b); app.aff_btns[ft] = b
    except Exception as e:
        print("배율 · 비례 단추를 못 붙임:", e)
    m = getattr(app, "menus", {}).get("insert_more")
    if m is not None:
        for ft, _, name, tip in TOOLS:
            a = m.addAction(name, lambda t=ft: app.add_feature(t)); a.setToolTip(tip)
