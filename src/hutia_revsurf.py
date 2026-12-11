# 휴티아 회전 곡면(Revolve Surface) 완성 — 곡면 설계 트리 작업으로(조태산 2026-12-11, 곽두팔 배분 ①)
#   계산은 김춘배 hutia_gsd_more3.revolve(두 각 · 축 가로지름 거절)를 쓰고, 「일부」로 남았던 빈 곳을 채운다.
#     · 곡면 작업 「revsurf」(회전 곡면): 트리에 남고 다시 고치기 · 저장 · 되돌리기가 된다.
#     · 단면: 고른 모서리들(곡면 세트 선 · 부품 모서리 — 이어진 것은 한 줄로) 또는 부품 스케치(sketch = "부품번호:스케치id").
#     · 축: 고른 곧은 선(axis="pick" — 마지막에 고른 곧은 모서리) · X/Y/Z(점 origin 지나는) · 스케치 축 H/V(스케치 단면일 때).
#     · 두 각 angle1(앞) · angle2(뒤), 합 360 이하. 360 이고 단면 양 끝이 축에 닿으면 닫힌 껍질 → solid=1 이면 입체로 닫는다.
#   보고: 면 수 · 넓이 · 닫힘 여부(입체면 부피).
# 붙이기(hutia_app, hutia_gsd_extra_ui.install(self) 다음): import hutia_revsurf; hutia_revsurf.install(self)
import json

import numpy as np
import cadquery as cq

import hutia_gsd_more3 as G3

NAMES = {"revsurf": "회전 곡면"}
AXES = {"X": (1.0, 0, 0), "Y": (0, 1.0, 0), "Z": (0, 0, 1.0)}


def _p(x):
    return np.array(x.toTuple(), float)


def _same(a, b, tol):
    """같은 자리 모서리(복사본이라 isSame 이 아니어도) — 양 끝 · 가운데가 같으면."""
    pa = [_p(a.startPoint()), _p(a.endPoint())]; pb = [_p(b.startPoint()), _p(b.endPoint())]
    ends = (np.linalg.norm(pa[0] - pb[0]) < tol and np.linalg.norm(pa[1] - pb[1]) < tol) or            (np.linalg.norm(pa[0] - pb[1]) < tol and np.linalg.norm(pa[1] - pb[0]) < tol)
    return bool(ends and np.linalg.norm(_p(a.positionAt(0.5)) - _p(b.positionAt(0.5))) < tol)


def chain(edges, whole=None, tol=1e-4):
    """고른 모서리들 → 한 줄(Wire). 하나만 골랐고 whole(그 모서리가 든 모양)이 있으면 끝끼리 붙은 모서리를 모두 이어 붙인다(꺾여도)."""
    es = list(edges)
    if len(es) == 1 and whole is not None:
        pool = whole.Edges(); got = [es[0]]
        ends = [_p(es[0].startPoint()), _p(es[0].endPoint())]
        grew = True
        while grew:
            grew = False
            for e in pool:
                if any(e.isSame(g) or _same(e, g, tol) for g in got):
                    continue
                a, b = _p(e.startPoint()), _p(e.endPoint())
                for i, q in enumerate(ends):
                    if np.linalg.norm(a - q) < tol or np.linalg.norm(b - q) < tol:
                        # 갈래(한 점에 셋 이상)면 이어 붙이지 않는다 — 면 테두리처럼 단순한 줄만
                        n_at = sum(1 for x in pool if any(np.linalg.norm(_p(v) - q) < tol for v in (x.startPoint(), x.endPoint())))
                        if n_at > 2:
                            continue
                        got.append(e); ends[i] = b if np.linalg.norm(a - q) < tol else a
                        grew = True; break
                if grew:
                    break
        es = got
    ws = cq.Wire.combine(es, tol=tol)
    if len(ws) != 1:
        raise RuntimeError(f"회전 곡면: 고른 단면 선이 한 줄로 이어지지 않습니다({len(ws)}토막)")
    return ws[0]


def make(profile, axis, angle1=360.0, angle2=0.0, solid=False):
    """단면 Wire · 축 → (모양, 보고 dict). solid 면 닫힌 껍질을 입체로."""
    s, rep = G3.revolve(profile, axis, angle1, angle2)
    sh = cq.Shell.makeShell(s.Faces()) if isinstance(s, cq.Face) else s
    o, d = G3._axis(axis)
    ends = [_p(profile.startPoint()), _p(profile.endPoint())]
    on_ax = [float(np.linalg.norm((q - o) - ((q - o) @ d) * d)) < 1e-6 for q in ends]
    closed_prof = profile.IsClosed()
    rep["closed"] = bool(rep["angle"] >= 360 - 1e-9 and (closed_prof or all(on_ax)))
    if solid:
        if not rep["closed"]:
            raise RuntimeError("회전 곡면: 입체로 닫으려면 360° 이고 단면이 닫혔거나 양 끝이 축에 닿아야 합니다")
        try:
            out = cq.Solid.makeSolid(cq.Shell.makeShell(sh.Faces()))
            if out.Volume() < 0:
                out = cq.Solid(out.wrapped.Reversed())
        except Exception:
            raise RuntimeError("회전 곡면: 닫힌 껍질을 입체로 만들지 못했습니다")
        rep["volume"] = round(out.Volume(), 6)
        return out, rep
    return s, rep


def _sketch_profile(app, key, which="V"):
    """"부품번호:스케치id" → (단면 Wire, 스케치 축 (점, 방향))."""
    import hutia_model as M
    try:
        pi, fid = str(key).split(":", 1); pi = int(pi)
        sk, plane = (app.doc["parts"][pi].get("_ctx") or {}).get("sketches", {})[fid]
    except Exception:
        raise RuntimeError(f"회전 곡면: 스케치 「{key}」 를 찾지 못했습니다(부품을 다시 만들어 보세요)")
    closed, opened = M.sketch_wires(sk, plane)
    ws = opened + closed
    if not ws:
        raise RuntimeError("회전 곡면: 스케치가 비었습니다")
    ax = plane.yDir if str(which).upper() == "V" else plane.xDir
    # 스케치 원점은 부품 자기 좌표 — 놓인 자리(placement)만큼 옮긴다
    part = app.doc["parts"][pi]
    w = max(ws, key=lambda x: x.Length())
    try:
        w = M.placed(part, cq.Workplane(obj=w)).val()
        o = M.placed(part, cq.Workplane(obj=cq.Vertex.makeVertex(*plane.origin.toTuple()))).val()
        a2 = M.placed(part, cq.Workplane(obj=cq.Vertex.makeVertex(*(plane.origin + ax).toTuple()))).val()
        org, d = _p(o), _p(a2) - _p(o)
    except Exception:
        org, d = _p(plane.origin), _p(ax)
    return w, (tuple(org), tuple(d))


# ───────── 앱에 붙이기 ─────────
def _run(orig_run):
    def run_op(app_, o):
        if o["op"] not in NAMES:
            return orig_run(app_, o)
        import hutia_gsd_ui as GU
        p = dict(o.get("params", {}))
        ins = o.get("inputs", [])
        got = [(r, *GU.resolve(app_, r)) for r in ins if r["kind"] == "edge"]
        ax_mode = str(p.get("axis", "Z"))
        if p.get("sketch"):
            prof, sk_axis = _sketch_profile(app_, p["sketch"], p.get("sketch_axis", "V"))
            axis = sk_axis if ax_mode in ("sketch", "pick", "") else (tuple(p.get("origin", (0, 0, 0))), AXES.get(ax_mode, AXES["Z"]))
        else:
            if ax_mode == "pick":
                if len(got) < 2 or got[-1][1].geomType() != "LINE":
                    raise RuntimeError("회전 곡면: 단면 선들 뒤에 축이 될 곧은 선을 마지막으로 고르세요")
                axis = got[-1][1]; got = got[:-1]
            else:
                axis = (tuple(p.get("origin", (0, 0, 0))), AXES.get(ax_mode, AXES["Z"]))
            if not got:
                raise RuntimeError("회전 곡면: 돌릴 단면 선(모서리)을 고르세요")
            # 한 선만 골랐고 그 선이 선 묶음(면 없는 곡선 세트 · 꺾은선)에 들어 있으면 이어진 선까지 — 면 테두리는 그 선 하나만
            whole = got[0][2] if (len(got) == 1 and p.get("chain", True)) else None
            if whole is not None and hasattr(whole, "Faces") and whole.Faces():
                whole = None
            prof = chain([e for _, e, _ in got], whole)
        s, rep = make(prof, axis, float(p.get("angle1", 360.0)), float(p.get("angle2", 0.0)), bool(p.get("solid", False)))
        txt = f"{rep['angle']:g}° · 면 {rep['faces']} · 넓이 {rep['area']:.1f} mm²"
        if "volume" in rep:
            txt += f" · 입체 {rep['volume']:.1f} mm³"
        elif rep["closed"]:
            txt += " · 닫힌 껍질(「입체로」 켜면 입체)"
        return s, txt
    return run_op


def _ask(app, title, fields):
    try:
        import hutia_gsd_extra_ui as X
        return X.ask(app, title, fields)
    except ImportError:
        a = dict(getattr(app, "_extra_answer", None) or {})
        return {k: a.get(k, d) for k, _, d, _ in fields}


def install(app=None):
    import hutia_gsd_ui as GU
    if not getattr(GU, "_revsurf_installed", False):
        GU.OPS.setdefault("revsurf", NAMES["revsurf"])
        GU.run_op = _run(GU.run_op)
        try:
            GU.TIPS["revsurf"] = ("돌릴 단면 선을 고르세요(한 선만 골라도 이어진 선까지) → 축은 X/Y/Z 또는 「고른 곧은 선」(마지막에 고름). "
                                  "고른 선이 없으면 가장 최근 스케치를 단면으로, 스케치의 세로(V) 축으로 돌립니다")
            GU.GLYPH["revsurf"] = "↻"
        except Exception:
            pass
        # 스케치 단면을 쓴 회전 곡면은 스케치만 고쳐도(부품 입체는 그대로) 다시 계산되게 — 곡면 다시 계산 열쇠에 그 스케치를 넣는다
        orig_key = GU._key

        def _key(app_):
            sig = []
            for o in app_.doc.get("gsd", []):
                key = (o.get("params") or {}).get("sketch") if o.get("op") == "revsurf" else None
                if key:
                    try:
                        pi, fid = str(key).split(":", 1)
                        g = next(g for g in app_.doc["parts"][int(pi)]["features"] if g["id"] == fid)
                        sig.append(json.dumps(g["params"], sort_keys=True, default=str))
                    except Exception:
                        sig.append(str(key))
            return (orig_key(app_), tuple(sig)) if sig else orig_key(app_)
        GU._key = _key
        GU._revsurf_installed = True
    if app is None or getattr(app, "_revsurf_app", False):
        return
    app._revsurf_app = True

    def go():
        s = GU.selection(app)
        E = [r for r in s if r["kind"] == "edge"]
        sk_key = ""
        if not E:   # 고른 선이 없으면 지금 부품의 가장 최근 스케치
            pi = getattr(app, "cur_part", 0)
            sks = [g for g in app.doc["parts"][pi]["features"] if g["type"] == "sketch"] if app.doc.get("parts") else []
            if not sks:
                app.statusBar().showMessage("회전 곡면: 돌릴 단면 선을 고르거나 스케치를 먼저 그리세요"); return None
            sk_key = f"{pi}:{sks[-1]['id']}"
        axes = [("Z 축", "Z"), ("X 축", "X"), ("Y 축", "Y")] + ([("마지막에 고른 곧은 선", "pick")] if len(E) >= 2 else []) \
            + ([("스케치 축", "sketch")] if sk_key else [])
        v = _ask(app, "회전 곡면", [("axis", "축", "sketch" if sk_key else ("pick" if len(E) >= 2 else "Z"), axes),
                                 ("sketch_axis", "스케치 축(스케치 단면일 때)", "V", [("세로(V)", "V"), ("가로(H)", "H")]),
                                 ("angle1", "각 1(앞, °)", 360.0, (-360, 360)), ("angle2", "각 2(뒤, °)", 0.0, (-360, 360)),
                                 ("solid", "닫히면 입체로", False, None)])
        if v is None:
            return None
        v = dict(v)
        if sk_key:
            v["sketch"] = sk_key
        GU.show_panel(app); o = GU.add_op(app, "revsurf", E, v); app.refresh_view()
        return o
    app.gsd_revsurf = go
    menu = getattr(app, "gsd_make_menu", None)
    if menu is not None:
        a = menu.addAction(NAMES["revsurf"]); a.setToolTip(GU.TIPS.get("revsurf", "")); a.triggered.connect(lambda *_: go())
        acts = getattr(app, "gsd_tb_actions", None)
        if isinstance(acts, dict):
            acts[NAMES["revsurf"]] = a
