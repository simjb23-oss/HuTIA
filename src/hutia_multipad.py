# 휴티아 멀티 패드 · 구배 필렛 패드(카티아 Part Design 「Multi-Pad」 · 「Drafted Filleted Pad」) — 주철민 2026-12-11 (곽두팔 「파트 · 금형」 ① ②)
# hutia_model 은 고치지 않는다(FEATURES 에 더하고 M._tool 을 감싼다 — 돌출과 같이 union/cut 은 f["op"]).
#
#   "multipad"(멀티 패드): 한 스케치의 닫힌 영역(도메인)마다 다른 길이로 돌출.
#       params {"sketch": 스케치 id, "depth": 기본 길이, "domains": [[x, y, 길이], …], "reverse": 0|1, "draft": 0}
#       (x, y) 는 스케치 평면 좌표에서 그 영역 안의 한 점. 맞는 줄이 없는 영역은 기본 길이, 길이 0 이면 그 영역은 뺀다.
#       영역은 고리끼리 몇 겹 안에 드는지로 나눈다 — 짝수 겹 = 영역, 홀수 겹 = 바로 바깥 영역의 구멍
#       (구멍 안의 섬도 따로 한 영역이 된다. 그냥 돌출의 profile_groups 는 섬을 구멍으로 봄).
#       길이 칸에 「=식」 이 된다.
#   "dfpad"(구배 필렛 패드): 돌출 + 옆면 구배 + 옆 모서리 · 윗 모서리 · 아랫 모서리 필렛을 한 작업으로.
#       params 돌출과 같은 단면 칸(sketch 또는 profile · w · h · d · pts · x · y · z) +
#              {"depth", "draft": 구배°, "neutral": "bottom"|"top"(각이 0 인 쪽), "r_side", "r_top", "r_bottom", "reverse"}
#       필렛은 카티아와 같은 순서(옆 → 위 → 아래)로 걸고, 안 걸리는 반지름은 그 필렛만 건너뛰고 경고를 남긴다.
# 붙이기: hutia_model 다음 아무 데나 `import hutia_multipad`, 화면은 hutia_partdesign_ui 뒤에 `hutia_multipad.install(self)`.
# 네트워크 · 파일 쓰기 없음.
import math
import os

import cadquery as cq

import hutia_model as M

MP, DF = "multipad", "dfpad"
MP_LABEL, DF_LABEL = "멀티 패드", "구배 필렛 패드"
# 0.5 배포는 멀티 패드만 단추 · 메뉴에 낸다(구배 필렛 패드는 0.6). 계산은 그대로라 dfpad 가 든 파일도 열린다.
SHOW_DFPAD = os.environ.get("HUTIA_DFPAD", "0") == "1"
MP_DEF = {"sketch": "", "depth": 20.0, "domains": [], "reverse": 0.0, "draft": 0.0}
DF_DEF = {"sketch": "", "profile": "rect", "w": 50.0, "h": 30.0, "d": 40.0, "pts": [], "x": 0.0, "y": 0.0, "z": 0.0,
          "depth": 20.0, "draft": 3.0, "neutral": "bottom", "r_side": 3.0, "r_top": 1.0, "r_bottom": 0.0, "reverse": 0.0}
TAGS = {MP: (MP_LABEL, ["멀티패드", "여러 길이 돌출", "영역마다 돌출", "multi pad"], {"depth": "기본 길이"}),
        DF: (DF_LABEL, ["구배 필렛 돌출", "구배 패드", "필렛 패드", "drafted filleted pad"],
             {"depth": "길이", "draft": "구배", "r_side": "옆 필렛", "r_top": "윗 필렛"})}


# ───────── 영역 나누기 ─────────
def _face(w, holes=()):
    return cq.Face.makeFromWires(w, list(holes))


def domains(closed):
    """닫힌 고리들 → [(바깥 고리, [구멍 고리…])]. 몇 겹 안에 드는지(짝 · 홀)로 영역과 구멍을 가른다. 넓이 큰 것부터."""
    items = sorted(((_face(w), w) for w in closed), key=lambda fw: -fw[0].Area())
    parent, depth = {}, {}
    for i, (f, w) in enumerate(items):
        p = w.startPoint()
        hosts = [j for j in range(i) if M._inside(items[j][0], p)]
        parent[i] = max(hosts, key=lambda j: depth[j]) if hosts else None   # 가장 안쪽 것이 바로 바깥
        depth[i] = depth[parent[i]] + 1 if hosts else 0
    out = {i: (items[i][1], []) for i in range(len(items)) if depth[i] % 2 == 0}
    for i in range(len(items)):
        if depth[i] % 2 == 1:
            out[parent[i]][1].append(items[i][1])
    return [out[i] for i in sorted(out)]


def inside_point(outer, inner, plane):
    """영역 안(구멍 밖)의 한 점을 스케치 평면 좌표 (x, y) 로."""
    f = _face(outer, inner)
    c = f.Center()
    if M._inside(f, c):
        q = plane.toLocalCoords(c); return (round(q.x, 4), round(q.y, 4))
    bb = f.BoundingBox()
    lo, hi = plane.toLocalCoords(cq.Vector(bb.xmin, bb.ymin, bb.zmin)), plane.toLocalCoords(cq.Vector(bb.xmax, bb.ymax, bb.zmax))
    x0, x1 = sorted((lo.x, hi.x)); y0, y1 = sorted((lo.y, hi.y))
    for n in (8, 24, 64):
        for a in range(1, n):
            for b in range(1, n):
                x, y = x0 + (x1 - x0) * a / n, y0 + (y1 - y0) * b / n
                if M._inside(f, plane.toWorldCoords((x, y))):
                    return (round(x, 4), round(y, 4))
    q = plane.toLocalCoords(c)
    return (round(q.x, 4), round(q.y, 4))


def _closed(sketch_id, ctx):
    sk, plane = M._sketch_of(sketch_id, ctx)
    closed, _ = M.sketch_wires(sk, plane)
    if not closed:
        raise RuntimeError("스케치에 닫힌 모양이 없습니다")
    return closed, plane


def sketch_domains(sketch_id, ctx):
    """화면 · 말 명령용: 스케치의 영역 목록 [(x, y, 넓이)] — 기본 domains 칸을 채울 때."""
    closed, plane = _closed(sketch_id, ctx)
    return [(*inside_point(o, i, plane), round(_face(o, i).Area(), 3)) for o, i in domains(closed)]


# ───────── 멀티 패드 ─────────
def multipad_tool(p, ctx, env=None):
    closed, plane = _closed(p.get("sketch"), ctx)
    n = plane.zDir * (-1 if p.get("reverse") else 1)
    ev = lambda v: float(M.resolve(v, env or ctx.get("env", {})))
    rows = [(ev(r[0]), ev(r[1]), ev(r[2])) for r in (p.get("domains") or []) if len(r) >= 3]
    used, solids = set(), []
    for outer, inner in domains(closed):
        f = _face(outer, inner)
        hit = next((k for k, (x, y, _) in enumerate(rows) if k not in used and M._inside(f, plane.toWorldCoords((x, y)))), None)
        depth = rows[hit][2] if hit is not None else ev(p.get("depth", 20.0))
        if hit is not None:
            used.add(hit)
        if abs(depth) < 1e-9:
            continue
        d = n * depth
        dr = float(M.resolve(p.get("draft") or 0, env or ctx.get("env", {})))
        if abs(dr) > 1e-12 and depth > 0:
            solids.append(_tapered(outer, inner, plane, n, depth, dr, "bottom"))
        else:
            solids.append(cq.Solid.extrudeLinear(outer, inner, d))
    miss = [k for k in range(len(rows)) if k not in used]
    if miss:
        ctx.setdefault("warn", {})[ctx.get("_fid", "")] = f"멀티 패드: 어느 영역에도 안 드는 점 {len(miss)}개는 무시함 — " + \
            ", ".join(f"({rows[k][0]:g}, {rows[k][1]:g})" for k in miss)
    if not solids:
        raise RuntimeError("멀티 패드: 돌출할 영역이 없습니다(길이가 모두 0)")
    return cq.Workplane(obj=M._union_all(solids))


# ───────── 구배 필렛 패드 ─────────
def _groups_and_plane(p, ctx):
    if p.get("sketch"):
        closed, plane = _closed(p["sketch"], ctx)
        return domains(closed), plane
    wires = [w for w in M._profile(p).vals() if isinstance(w, cq.Wire)]
    if not wires:
        raise RuntimeError("구배 필렛 패드: 단면이 없습니다")
    plane = cq.Plane(origin=(0, 0, float(p.get("z", 0.0))), xDir=(1, 0, 0), normal=(0, 0, 1))
    return domains(wires), plane


def _cap_edges(solid, plane, n, h):
    """밑면(평면 위) · 윗면(h 만큼 위) 둘레 모서리와 나머지(옆) 모서리."""
    o = plane.origin
    lvl = lambda v: (v - o).dot(n)
    bot, top, side = [], [], []
    for e in solid.Edges():
        a, b, m = lvl(e.startPoint()), lvl(e.endPoint()), lvl(e.positionAt(0.5))
        if max(abs(a), abs(b), abs(m)) < 1e-4:
            bot.append(e)
        elif max(abs(a - h), abs(b - h), abs(m - h)) < 1e-4:
            top.append(e)
        else:
            side.append(e)
    return bot, top, side


def _tapered(outer, inner, plane, n, depth, draft, neutral):
    """구배 돌출. 바깥 벽은 n 쪽으로 좁아지고 구멍 벽은 n 쪽으로 넓어진다(금형에서 빠지는 쪽).
    neutral "bottom" = 스케치 평면이 각 0(밑면이 스케치 크기), "top" = 윗면이 스케치 크기.
    cadquery 의 taper 돌출은 구멍 고리를 빼먹어서 바깥 · 구멍을 따로 만들어 뺀다."""
    def prism(w, ang):
        if neutral == "top":
            w2 = w.translate(n * depth)
            return cq.Solid.extrudeLinear(w2, [], n * -depth, taper=-ang)
        return cq.Solid.extrudeLinear(w, [], n * depth, taper=ang)
    s = prism(outer, draft)
    for h in inner:
        s = s.cut(prism(h, -draft)) if abs(draft) > 1e-12 else s.cut(cq.Solid.extrudeLinear(h, [], n * depth))
    return cq.Solid(s.wrapped) if not isinstance(s, cq.Solid) and s.ShapeType() == "Solid" else (s.Solids()[0] if len(s.Solids()) == 1 else s)


def dfpad_solid(outer, inner, plane, depth, draft, neutral, rs, rt, rb, reverse, warn):
    n = plane.zDir * (-1 if reverse else 1)
    if abs(draft) < 1e-12:
        s = cq.Solid.extrudeLinear(outer, list(inner), n * depth)
    else:
        s = _tapered(outer, inner, plane, n, depth, draft, neutral)
    for key, r in (("옆", rs), ("위", rt), ("아래", rb)):
        if r <= 1e-9:
            continue
        bot, top, side = _cap_edges(s, plane, n, depth)
        es = {"옆": side, "위": top, "아래": bot}[key]
        if not es:
            continue
        try:
            t = s.fillet(r, es)
            if not t.isValid() or t.Volume() <= 0:
                raise ValueError("결과가 깨짐")
            s = t
        except Exception as e:
            warn.append(f"{key} 필렛 R{r:g} 못 걸어 건너뜀({type(e).__name__})")
    return s


def dfpad_tool(p, ctx, env=None):
    groups, plane = _groups_and_plane(p, ctx)
    ev = lambda k, d=0.0: float(M.resolve(p.get(k, d), env or ctx.get("env", {})))
    depth = ev("depth", 20.0)
    if depth <= 0:
        raise RuntimeError("구배 필렛 패드: 길이는 0 보다 커야 합니다")
    warn = []
    solids = [dfpad_solid(o, i, plane, depth, ev("draft"), p.get("neutral") or "bottom",
                          ev("r_side"), ev("r_top"), ev("r_bottom"), bool(p.get("reverse")), warn) for o, i in groups]
    if warn:
        ctx.setdefault("warn", {})[ctx.get("_fid", "")] = "구배 필렛 패드: " + " · ".join(dict.fromkeys(warn))
    return cq.Workplane(obj=M._union_all(solids))


# ───────── 작업 등록 ─────────
_orig_tool = M._tool


def _tool(f, p, ctx, solid):
    if f["type"] == MP:
        ctx["_fid"] = f.get("id", ""); return multipad_tool(p, ctx)
    if f["type"] == DF:
        ctx["_fid"] = f.get("id", ""); return dfpad_tool(p, ctx)
    return _orig_tool(f, p, ctx, solid)


if MP not in M.FEATURES:
    M.FEATURES[MP] = (MP_LABEL, dict(MP_DEF), True)
    M.FEATURES[DF] = (DF_LABEL, dict(DF_DEF), True)
    M._tool = _tool
    try:
        import hutia_tags as T
        for k, v in TAGS.items():
            T.DEFAULT.setdefault(k, v)
    except Exception:
        pass


# ───────── 화면 ─────────
def _pick_sketch(app, pi):
    sks = app._feats_of(pi, ("sketch",))
    if not sks:
        return None
    sel = getattr(app, "sel_feature", None)
    if sel and sel[0] == pi and any(s["id"] == sel[1] for s in sks):
        return sel[1]
    return sks[-1]["id"]


def add_multipad(app, sketch=None, depth=20.0, domains_=None):
    """멀티 패드 더하기. 스케치를 안 주면 고른 스케치(없으면 마지막 스케치). 영역마다 기본 길이로 domains 칸을 채운다."""
    from PySide6.QtWidgets import QMessageBox
    pi = app.cur_part
    sk = sketch or _pick_sketch(app, pi)
    if not sk:
        QMessageBox.information(app, "휴티아", f"{MP_LABEL}: 닫힌 영역이 여럿인 스케치를 먼저 그리세요."); return None
    if domains_ is None:
        try:
            part = app.doc["parts"][pi]
            M.rebuild(part, env=getattr(app, "env", {}) or {})
            ctx = dict(part.get("_ctx") or {}); ctx.setdefault("env", getattr(app, "env", {}) or {})
            domains_ = [[x, y, depth] for x, y, _ in sketch_domains(sk, ctx)]
        except Exception:
            domains_ = []
    app.push_undo()
    f = M.new_feature(app.doc["parts"][pi], MP, sketch=sk, depth=depth, domains=domains_)
    app._after_add(f)
    return f


def add_dfpad(app, sketch=None, **over):
    """구배 필렛 패드 더하기. 고른 스케치가 있으면 그것, 없으면 사각 단면(첫 작업이 아니면 윗면 위)."""
    pi = app.cur_part
    part = app.doc["parts"][pi]
    sk = sketch if sketch is not None else _pick_sketch(app, pi)
    app.push_undo()
    prm = dict(over)
    if sk:
        prm["sketch"] = sk
    elif part["features"] and app.built[pi][0] is not None:
        prm.setdefault("z", app.built[pi][0].val().BoundingBox().zmax)
    f = M.new_feature(part, DF, **prm)
    app._after_add(f)
    return f


def install(app):
    if getattr(app, "_multipad_ui", False):
        return
    app._multipad_ui = True
    app.add_multipad = lambda *a, **k: add_multipad(app, *a, **k)
    app.add_dfpad = lambda *a, **k: add_dfpad(app, *a, **k)
    app.multipad_btns = {}
    try:   # 파트 디자인 탭: [패드](pad_sk) 바로 뒤에
        from PySide6.QtWidgets import QToolButton
        from PySide6.QtCore import Qt, QSize
        page = app.tabs.widget(app.wb_keys.index("wb_part"))
        hl = page.layout()
        pad = next((b for b, k in getattr(app, "tool_btns", []) if k in ("pad_sk", "pad") and hl.indexOf(b) >= 0), None)
        at = hl.indexOf(pad) + 1 if pad is not None else hl.count()
        for k, lab, glyph, tip, fn in (
                (MP, MP_LABEL, "▥", "한 스케치의 닫힌 영역마다 다른 길이로 돌출(속성 창 domains 에서 영역별 길이)", lambda *_: add_multipad(app)),
                (DF, DF_LABEL, "◭", "돌출 + 옆면 구배 + 옆 · 위 · 아래 모서리 필렛을 한 번에", lambda *_: add_dfpad(app)))[:2 if SHOW_DFPAD else 1]:
            b = QToolButton(); b.setIcon(app._icon(glyph, "#1565c0")); b.setIconSize(QSize(30, 30)); b.setText(lab)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName(f"pd_{k}")
            b.setToolTip(tip); b.clicked.connect(fn)
            hl.insertWidget(at, b); at += 1
            app.tool_btns.append((b, k)); app.multipad_btns[k] = b
    except Exception as e:
        print("멀티 패드 단추를 못 붙임:", e)
    m = getattr(app, "menus", {}).get("edit")
    if m is not None:
        for k, lab, fn in ((MP, MP_LABEL, lambda *_: add_multipad(app)), (DF, DF_LABEL, lambda *_: add_dfpad(app)))[:2 if SHOW_DFPAD else 1]:
            a = m.addAction(lab + "…"); a.triggered.connect(fn); app.acts[k] = a
