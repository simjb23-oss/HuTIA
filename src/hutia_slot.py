# 휴티아 슬롯(Slot) — 길 스케치를 따라 단면을 쓸어 파내는 홈을 단추 하나로(조태산 2026-12-11, 곽두팔 배분 ③)
#   작업 종류 「slot」(슬롯). 길 = 같은 부품의 스케치(열린 선 · 닫힌 고리 · 스플라인 모두). 단면은 두 가지:
#     ① 저절로(profile 빈칸): 길 처음 자리에 길에 수직인 단면을 만든다 — 폭 w · 깊이 depth · 꼴 shape
#        shape "rect" 각진 홈 · "round" 둥근 바닥 홈(볼 엔드밀, 바닥 반지름 = w/2) · "circle" 길을 중심으로 한 원(지름 w, 관로 · 오링 홈)
#        깊이 방향은 길 스케치 평면의 법선 반대(면 위에 그린 길이면 안쪽으로). reverse=1 이면 반대쪽. 위로 above(mm) 더 올려 깔끔히 판다.
#     ② 단면 스케치(profile = 스케치 id): 카티아처럼 그 닫힌 단면을 그대로 쓸어 판다.
#   op 는 보통 cut(파냄). union 으로 바꾸면 같은 길을 따라 덧붙이는 리브(카티아 Rib)가 된다.
#   단면은 보정 프레네로 쓸어 굽은 길에서도 홈이 기울지 않는다(나선 · 3D 길은 frenet=1).
# 붙이기: hutia_model 다음에 `import hutia_slot` (앱 단추는 `hutia_slot.install(self)`).
import math

import numpy as np
import cadquery as cq

import hutia_model as M

DEFAULTS = {"path": "", "profile": "", "shape": "rect", "w": 6.0, "depth": 3.0, "above": 1.0, "reverse": 0.0, "frenet": 0.0}
SHAPES = {"rect": "각진 홈", "round": "둥근 바닥 홈", "circle": "원 단면(관로)"}
TR_SLOT = {"slot": ("슬롯", "Slot", "槽")}


def _v(x):
    return np.array(x.toTuple() if hasattr(x, "toTuple") else x, float)


def _path_wire(fid, ctx):
    sk, plane = M._sketch_of(fid, ctx)
    closed, opened = M.sketch_wires(sk, plane)
    ws = opened + closed
    if not ws:
        raise RuntimeError("슬롯: 길 스케치가 비었습니다")
    if len(ws) > 1:   # 가장 긴 것 하나(보조선 · 다른 그림이 같이 있을 때)
        ws = sorted(ws, key=lambda w: -w.Length())
    return ws[0], plane


def auto_profile(path, normal, shape="rect", w=6.0, depth=3.0, above=1.0):
    """길 처음 자리에 길에 수직인 단면(닫힌 Wire). 너비축 u = n × t, 깊이축 = −n(아래로)."""
    w, depth, above = float(w), float(depth), float(above)
    if w <= 0 or depth <= 0:
        raise RuntimeError(f"슬롯: 폭 · 깊이는 0 보다 커야 합니다(폭 {w:g}, 깊이 {depth:g})")
    p0 = _v(path.startPoint()); t = _v(path.tangentAt(0)); t /= np.linalg.norm(t)
    n = np.asarray(normal, float); n = n - (n @ t) * t
    if np.linalg.norm(n) < 1e-9:
        raise RuntimeError("슬롯: 길이 스케치 평면을 뚫고 나갑니다 — 평면 위 길을 쓰세요")
    n /= np.linalg.norm(n); u = np.cross(n, t)
    P = lambda a, b: cq.Vector(*(p0 + a * u + b * n))   # a = 너비 쪽, b = 위(+)/아래(−)
    h = w / 2
    if shape == "rect":
        return cq.Wire.makePolygon([P(-h, above), P(h, above), P(h, -depth), P(-h, -depth)], close=True)
    if shape == "round":
        if depth < h - 1e-9:
            raise RuntimeError(f"슬롯: 둥근 바닥 홈은 깊이가 폭의 반({h:g}) 이상이어야 합니다")
        yb = -depth + h   # 바닥 반원 중심 높이
        e = [cq.Edge.makeLine(P(-h, above), P(h, above)), cq.Edge.makeLine(P(h, above), P(h, yb)),
             cq.Edge.makeThreePointArc(P(h, yb), P(0, -depth), P(-h, yb)), cq.Edge.makeLine(P(-h, yb), P(-h, above))]
        if abs(yb - above) < 1e-9:
            e = [e[0], e[2]]
        return cq.Wire.assembleEdges(e)
    if shape == "circle":
        return cq.Wire.assembleEdges([cq.Edge.makeCircle(h, cq.Vector(*p0), cq.Vector(*t))])
    raise RuntimeError(f"슬롯: 단면 꼴 「{shape}」 을 모릅니다 — {', '.join(SHAPES)}")


def slot_tool(path, plane_normal, p, profile_groups=None):
    """길 Wire + 단면 → 쓸어 낸 입체(cq.Solid)."""
    if profile_groups:
        outer, inner = profile_groups[0]
    else:
        n = np.asarray(plane_normal, float) * (-1.0 if p.get("reverse") else 1.0)
        outer, inner = auto_profile(path, n, p.get("shape", "rect"), p.get("w", 6.0), p.get("depth", 3.0), p.get("above", 1.0)), []
    # 보정 프레네(기본) — 평면 길에서 단면이 눕거나 꼬이지 않는다. 바이노멀 고정(mode=법선)은 OCC 7.7 에서 빈 입체가 나와 안 쓴다.
    sol = cq.Solid.sweep(outer, inner, path, True, bool(p.get("frenet")))
    if not sol.isValid() or sol.Volume() <= 1e-9:
        raise RuntimeError("슬롯: 단면을 길 따라 쓸지 못했습니다(길이 단면보다 급하게 꺾이지 않는지 보세요)")
    return sol


_orig_tool = M._tool


def _tool(f, p, ctx, solid):
    if f["type"] != "slot":
        return _orig_tool(f, p, ctx, solid)
    path, plane = _path_wire(p.get("path"), ctx)
    groups = M._closed_of(p["profile"], ctx, "단면 스케치")[0] if p.get("profile") else None
    nrm = _v(plane.zDir)
    sol = slot_tool(path, nrm, p, groups)
    ctx.setdefault("slots", {})[f["id"]] = {"length": round(path.Length(), 4), "volume": round(sol.Volume(), 4),
                                             "shape": "스케치" if groups else p.get("shape", "rect")}
    return cq.Workplane(obj=sol)


if "slot" not in M.FEATURES:
    M.FEATURES["slot"] = ("슬롯", dict(DEFAULTS), True)
    M._tool = _tool
    try:
        import hutia_tags as T
        T.DEFAULT.setdefault("slot", ("슬롯", ["홈", "슬롯", "배출 홈", "나선 홈", "오링 홈"],
                                       {"w": "폭", "depth": "깊이", "above": "위 여유", "shape": "단면 꼴", "reverse": "반대쪽"}))
    except Exception:
        pass


def add_slot(part, path_fid, profile_fid="", **params):
    """부품에 슬롯 작업을 더한다(op=cut). 돌려줌: 작업 dict."""
    f = M.new_feature(part, "slot", path=path_fid, profile=profile_fid or "", **params)
    f["op"] = "cut"
    return f


# ───────── 앱 단추 ─────────
def _ask(app, title, fields):
    try:
        import hutia_gsd_extra_ui as X
        return X.ask(app, title, fields)
    except ImportError:
        a = dict(getattr(app, "_extra_answer", None) or {})
        return {k: a.get(k, d) for k, _, d, _ in fields}


def add_slot_ui(app):
    """[슬롯] 단추: 가장 최근 스케치를 길로, 값 창(폭 · 깊이 · 꼴 · 단면 스케치) → 작업 「슬롯.n」(파냄)."""
    pi = app.cur_part
    sks = app._feats_of(pi, ("sketch",))
    if not sks:
        app.statusBar().showMessage("슬롯: 먼저 홈이 지나갈 길을 스케치로 그리세요"); return None
    names = [(f"{g['name']}", g["id"]) for g in reversed(sks)]
    sel = getattr(app, "sel_feature", None)
    path0 = sel[1] if sel and sel[0] == pi and any(g["id"] == sel[1] for g in sks) else sks[-1]["id"]
    v = _ask(app, "슬롯 — 길 따라 홈 파기", [
        ("path", "길 스케치", path0, names),
        ("profile", "단면 스케치(없으면 아래 값으로 저절로)", "", [("저절로", "")] + names),
        ("shape", "단면 꼴", "rect", [(t, k) for k, t in SHAPES.items()]),
        ("w", "폭(mm)", 6.0, (0.01, 1e4)), ("depth", "깊이(mm)", 3.0, (0.01, 1e4)),
        ("reverse", "반대쪽으로", False, None), ("op", "덧붙이기(리브)로", False, None)])
    if v is None:
        return None
    app.push_undo()
    part = app.doc["parts"][pi]
    union = bool(v.pop("op", False))
    v["reverse"] = 1.0 if v.get("reverse") else 0.0
    f = add_slot(part, v.pop("path"), v.pop("profile", ""), **v)
    if union:
        f["op"] = "union"; f["name"] = f"리브(길 따라).{sum(1 for g in part['features'] if g['type'] == 'slot')}"
    app._after_add(f)
    return f


def install(app):
    if getattr(app, "_slot_installed", False):
        return False
    app._slot_installed = True
    import hutia_app as H
    from PySide6.QtWidgets import QToolButton
    from PySide6.QtCore import QSize, Qt
    for k, v in TR_SLOT.items():
        H.TR.setdefault(k, v)
    have = {k for _, k in app.tool_btns}
    pages = {wk: app.tabs.widget(i) for i, wk in enumerate(app.wb_keys)}
    page = pages.get("wb_part")
    if page is not None and "slot" not in have:
        hl = page.layout()
        at = next((i for i in range(hl.count()) if hl.itemAt(i).spacerItem() is not None), hl.count())
        b = QToolButton(); b.setIcon(app._icon("⌒")); b.setIconSize(QSize(30, 30)); b.setText(app.t("slot"))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName("slot")
        b.setToolTip("길 스케치를 따라 홈을 판다 — 폭 · 깊이만 넣으면 단면은 저절로(각진 · 둥근 바닥 · 원)")
        b.clicked.connect(lambda _=False: add_slot_ui(app))
        hl.insertWidget(at, b); app.tool_btns.append((b, "slot"))
    m = getattr(app, "menus", {}).get("insert")
    if m is not None:
        m.addAction(app.t("slot"), lambda: add_slot_ui(app))
    app.add_slot = lambda: add_slot_ui(app)
    return True
