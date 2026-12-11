# 휴티아 곡면 설계(GSD) 작업대 화면 — 채우기 · 잇기 · 늘이기 · 돌출 곡면 · 나누기 · 자르기 · 붙이기 · 입체로 + 보기 메뉴 줄무늬 · 곡률 색 (박철중 2026-12-10)
# hutia_surface_ui(곡률 · 제브라 · 이음 검사)를 이어 받는다. 계산은 hutia_gsd.
# 앱에 붙이기: install(app) 한 줄(hutia_app 이 작업대를 등록할 때 부른다). hutia_model 은 고치지 않는다 —
# 곡면은 문서의 doc["gsd"] 목록(작업 기록)으로 저장되고, 부품을 다시 만들면 같이 다시 계산된다(앞 부품 면을 참조한 곡면은 따라 바뀜).
#
# 화면에서 고르는 법: 위 도구 줄 [면] · [모서리] 로 고르기 종류를 바꾸고 3D 에서 누른다(Ctrl+누르기 = 더하기). 섞어 골라도 누른 순서 그대로(_stamp).
# 왼쪽 설계 트리: 「곡면 묶음.1 (Geometrical Set)」 아래 작업이 만든 순서대로 — 오른쪽 단추는 파트 디자인 트리와 같은 줄(gsd_menu).
#   부품 면 · 모서리와 곡면 세트의 면 · 모서리를 섞어 고를 수 있다. 자르기는 「남길 쪽」을 누른 자리로 정한다.
import json
import math

import numpy as np
import cadquery as cq
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLabel, QDoubleSpinBox, QComboBox,
                               QListWidget, QListWidgetItem, QDockWidget, QMenu, QMessageBox, QToolButton, QApplication, QCheckBox, QFrame)
from PySide6.QtGui import QAction, QColor
from PySide6.QtCore import QSize

import hutia_gsd as G
import hutia_surface as SF

OPS = {"fill": "채우기", "blend": "잇기", "extend": "늘이기", "extrude": "돌출 곡면", "split": "나누기", "trim": "자르기", "join": "붙이기",
       "import": "곡면 넣기", "sweep": "쓸기", "split_edge": "경계 나누기", "fillet2": "면 이음 필렛", "offset": "곡면 띄우기",
       "multisec": "다중 단면 곡면", "translate": "옮기기", "rotate": "돌리기", "symmetry": "대칭", "scale": "크기",
       "point": "점", "line": "선", "plane": "평면", "spline": "3D 스플라인", "helix": "나선", "project": "투영", "intersect": "교차선"}   # 곡면 넣기 = STEP 면(닫히지 않은 겉면도)을 곡면 세트로 — 부품은 입체만 받으므로(박철중 2026-12-10)
SURF_RGB = (0.45, 0.72, 0.95)
PLANE_RGB = (0.95, 0.82, 0.35)   # 만든 평면은 옅은 노랑(카티아처럼 곡면과 구별)
WIRE_OPS = ("point", "line", "plane", "spline", "helix", "project", "intersect")
XF_OPS = ("translate", "rotate", "symmetry", "scale")   # 옮기기 · 돌리기 · 대칭 · 크기 — 원본을 참조한 사본(원본이 바뀌면 따라 바뀜)
AXES = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}
PLANES = {"YZ(X 법선)": (1, 0, 0), "ZX(Y 법선)": (0, 1, 0), "XY(Z 법선)": (0, 0, 1)}
PROJ_DIRS = {"면에 수직": None, "아래로(−Z)": (0, 0, -1), "위로(+Z)": (0, 0, 1), "−X": (-1, 0, 0), "+X": (1, 0, 0), "−Y": (0, -1, 0), "+Y": (0, 1, 0)}


# ───────── 문서 ↔ 모양 ─────────
def _gsd(app):
    return app.doc.setdefault("gsd", [])


def _part_shape(app, pi):
    import hutia_model as M
    b = app.built[pi][0] if pi < len(app.built) else None
    return None if b is None else M.placed(app.doc["parts"][pi], b).val()


def _src_shape(app, ref):
    if ref["src"] == "part":
        return _part_shape(app, ref["pi"])
    return app.gsd_built.get(ref["id"], (None, ""))[0]


def resolve(app, ref):
    """참조 → (모양 조각, 그 조각이 속한 전체 모양)."""
    s = _src_shape(app, ref)
    if s is None:
        raise RuntimeError("참조한 모양이 없습니다(앞 작업이 실패했거나 지워짐)")
    items = {"face": s.Faces, "edge": s.Edges, "vertex": s.Vertices}[ref["kind"]]()
    if ref["idx"] >= len(items):
        raise RuntimeError("참조한 면 · 모서리 번호가 없어졌습니다(앞 모양이 바뀜)")
    return items[ref["idx"]], s


def _owner_face(edge, whole):
    """모서리가 속한 면(그 모양 안에서). 열린 곡면 가장자리면 그 면 하나."""
    for f in whole.Faces():
        if any(edge.isSame(e) for e in f.Edges()):
            return f
    return None


def edge_owner(app, ref):
    """참조한 모서리가 속한 면. 경계 나누기 토막이면 나누기 전 모서리의 면을 따라간다."""
    e, whole = resolve(app, ref)
    f = _owner_face(e, whole)
    if f is None and ref.get("src") == "gsd":
        o = next((o for o in _gsd(app) if o["id"] == ref["id"]), None)
        if o is not None and o["op"] == "split_edge" and o["inputs"]:
            return edge_owner(app, o["inputs"][0])
    return f


def _ref_label(app, r):
    if r["src"] == "part":
        nm = app.doc["parts"][r["pi"]]["name"] if r["pi"] < len(app.doc["parts"]) else "?"
    else:
        nm = next((o.get("name", o["id"]) for o in _gsd(app) if o["id"] == r["id"]), r.get("id"))
    return f"{nm} · {dict(face='면', edge='모서리', vertex='점')[r['kind']]} {r['idx'] + 1}"


def run_op(app, o):
    """작업 하나 계산 → (모양, 보고 글)."""
    p = o.get("params", {}); ins = o["inputs"]
    if o["op"] == "fill":
        bnd = []
        for r in ins:
            e, whole = resolve(app, r)
            if r["kind"] != "edge":
                raise RuntimeError("채우기는 모서리(닫힌 경계)를 고르세요")
            nb = edge_owner(app, r) if p.get("cont", "G1") == "G1" else None
            bnd.append((e, nb) if nb is not None else e)
        f, rep = G.fill(bnd, points=p.get("points", []), cont=p.get("cont", "G1"))
        if p.get("cont", "G1") != "G1":
            return f, f"경계 틈 {rep['G0']:.4f} mm", ("ok" if rep["G0"] <= 0.01 else "warn")
        t, lvl = G.g1_text({"G0": rep["G0"], "G1": math.degrees(rep["G1"])})
        return f, "경계 " + t.replace("이음 ", ""), lvl
    if o["op"] == "blend":
        (ea, wa), (eb, wb) = resolve(app, ins[0]), resolve(app, ins[1])
        fa, fb = edge_owner(app, ins[0]), edge_owner(app, ins[1])
        if fa is None or fb is None:
            raise RuntimeError("잇기: 고른 모서리가 어느 면의 가장자리인지 찾지 못했습니다")
        sp = resolve(app, p["spine"])[0] if p.get("spine") else None
        f, rep = G.blend(fa, ea, fb, eb, tension=p.get("tension", 1.0), matches=[tuple(map(tuple, m)) for m in p.get("matches", [])], spine=sp)
        t, lvl = G.g1_text(rep)
        extra = (f" · 맞춤점 {len(p['matches'])}쌍" if p.get("matches") else "") + (" · 등뼈 선" if sp is not None else "")
        return f, t + extra, lvl
    if o["op"] == "extend":
        f, _ = resolve(app, ins[0]); side = p.get("side", "umax")
        if len(ins) > 1 and ins[1]["kind"] == "edge":
            e, _ = resolve(app, ins[1]); side = side_of_edge(f, e)
        out = G.extend(f, side, p.get("length", 5.0), int(p.get("cont", 2)))
        return out, f"{side} 쪽으로 {p.get('length', 5.0):g} mm — 넓이 {f.Area():.1f} → {out.Area():.1f} mm²"
    if o["op"] == "extrude":
        e, _ = resolve(app, ins[0]); d = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[p.get("dir", "Z")]
        L = p.get("length", 10.0)
        s = G.extrude_surf(e, d if L >= 0 else tuple(-x for x in d), abs(L))
        return s, f"{p.get('dir', 'Z')} 로 {L:g} mm — 넓이 {s.Area():.1f} mm²"
    if o["op"] == "sweep":
        k = int(p.get("n_prof", 1)); ng = int(p.get("n_guides", 1))
        prof = [resolve(app, r)[0] for r in ins[:k]]

        def chain(r):   # 곧은 줄 하나를 골라도 접선으로 이어진 굽이 · 다음 줄까지 한 줄로(굽은 막대)
            e, whole = resolve(app, r)
            return G.tangent_chain(e, whole.Edges())
        guides = [chain(r) for r in ins[k:k + ng]]
        spine = chain(ins[k + ng]) if p.get("spine") and len(ins) > k + ng else None
        fx = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[p.get("fixed", "Z")]
        md = p.get("mode", "guide")
        s, rp = G.sweep_guided(prof, guides, spine, mode=md, fixed=fx)
        txt = (f"단면 {rp['sections']}개 · 길잡이 {ng}" + (" · 등뼈 선" if spine is not None else "")
               + (f" · 고정 방향 {p.get('fixed', 'Z')}" if md == "fixed" else " · 길잡이 따라")
               + (f" · 크기 {rp['scale_min']:.2f}~{rp['scale_max']:.2f}배" if ng == 2 else "")
               + (f" · 끝 단면 {rp['twist']:.0f}° 돎" if rp["twist"] > 0.5 else "") + f" · 넓이 {s.Area():.1f} mm²")
        return s, txt
    if o["op"] == "multisec":
        k = int(p.get("n_sec", len(ins))); ng = len(ins) - k
        secs = [resolve(app, r)[0] for r in ins[:k]]
        guides = []
        for r in ins[k:k + ng]:
            e, whole = resolve(app, r); guides.append(G.tangent_chain(e, whole.Edges()))
        f, rp = G.multisection(secs, guides, [[tuple(q) for q in c] for c in p.get("couplings", [])])
        app.gsd_ms[o["id"]] = rp
        t, lvl = G.ms_text(rp)
        return f, t + f" · 넓이 {f.Area():.1f} mm²", lvl
    if o["op"] in XF_OPS:
        return run_xf(app, o)
    if o["op"] == "split":
        (a, _), (t, _) = resolve(app, ins[0]), resolve(app, ins[1])
        pieces = G.split(a, t)
        return cq.Compound.makeCompound(pieces), f"{len(pieces)}조각"
    if o["op"] == "trim":
        (a, _), (b, _) = resolve(app, ins[0]), resolve(app, ins[1])
        sh = G.trim(a, b, p["keep_a"], p["keep_b"])
        return sh, f"면 {len(sh.Faces())}개로 자름"
    if o["op"] == "join":
        fs = [resolve(app, r)[0] for r in ins]
        s, info = G.join(fs, p.get("tol", 0.01), solid=bool(p.get("solid")))
        kind = "입체" if p.get("solid") else ("닫힌 껍질" if info["closed"] else "열린 껍질")
        return s, f"{kind} — 면 {info['faces']} · 열린 모서리 {info['free_edges']}" + (f" · 부피 {s.Volume():.1f} mm³" if p.get("solid") else "")
    if o["op"] in WIRE_OPS:
        return run_wire(app, o)
    if o["op"] == "fillet2":
        (f1, _), (f2, _) = resolve(app, ins[0]), resolve(app, ins[1])
        sh, rp = G.shape_fillet(f1, f2, float(p.get("R", 5.0)), trim=bool(p.get("trim", True)), R_end=p.get("R_end"))
        t, lvl = G.g1_text(rp)
        rt = f"R {rp['R']:g} → {rp['R_end']:g}" if abs(rp["R_end"] - rp["R"]) > 1e-9 else f"R {rp['R']:g}"
        return sh, f"{rt} · 길이 {rp['len']:.1f} mm · " + t.replace("이음 ", "닿는 선 ") + (" · 두 면 자름" if rp["trimmed"] else ""), lvl
    if o["op"] == "offset":
        fs = [resolve(app, r)[0] for r in ins]
        src = fs[0] if len(fs) == 1 else cq.Compound.makeCompound(fs)
        d = float(p.get("d", 1.0))
        res, rp = G.offset_surface(src, d)
        app.gsd_marks[o["id"]] = rp["pts"]
        if res is None:
            if rp["bad"]:
                return None, f"⚠ 못 띄움 — {d:+g} mm 쪽으로 굽은 반지름이 {abs(d):g} mm 보다 작은 곳 {rp['bad']}점(빨간 점) · 띄우기를 줄이거나 반대쪽으로", "bad"
            raise RuntimeError("띄우기 계산이 실패했습니다")
        return res, f"{d:+g} mm 띄움 · 넓이 {res.Area():.1f} mm² · 여유 {rp['worst']:.2f}(0 이하면 접힘)", ("ok" if rp["worst"] > 0.2 else "warn")
    if o["op"] == "split_edge":
        e, _ = resolve(app, ins[0])
        e1, e2 = G.split_edge(e, p["at"])
        return cq.Compound.makeCompound([e1, e2]), f"두 토막 {e1.Length():.1f} + {e2.Length():.1f} mm"
    if o["op"] == "freestyle":   # 제어점 고치기(FreeStyle) — hutia_freestyle_ui
        import hutia_freestyle_ui as FSU
        return FSU.run(app, o)
    if o["op"] == "import":
        import os
        import hutia_model as M
        path = p.get("path", "")
        if not os.path.exists(path):
            raise RuntimeError(f"STEP 파일이 없습니다: {path}")
        s = M.read_step(path)
        return s, f"면 {len(s.Faces())}개 · {os.path.basename(path)}"
    raise RuntimeError(f"모르는 곡면 작업: {o['op']}")


def run_wire(app, o):
    """3D 와이어프레임 · 투영 · 교차선 — 입력은 참조라 앞 것이 바뀌면 다시 계산될 때 따라 바뀐다."""
    p = o.get("params", {}); ins = o["inputs"]; op = o["op"]; md = p.get("mode", "")
    R = lambda r: resolve(app, r)[0]
    if op == "point":
        if md == "xyz":
            s = G.point_xyz(p.get("x", 0), p.get("y", 0), p.get("z", 0))
        elif md == "curve":
            s = G.point_on_curve(R(ins[0]), ratio=p.get("ratio"), near=p.get("at"))
        else:
            s = G.point_on_surface(R(ins[0]), p["at"])
        return s, f"({s.X:.2f}, {s.Y:.2f}, {s.Z:.2f})"
    if op == "line":
        if md == "2pt":
            s = G.line_2pt(R(ins[0]), R(ins[1]))
        elif md == "tangent":
            s = G.line_tangent(R(ins[0]), p["at"], p.get("length", 20.0), both=bool(p.get("both")))
        else:
            s = G.line_normal(R(ins[0]), p["at"], p.get("length", 20.0))
        return s, f"길이 {s.Length():.2f} mm"
    if op == "plane":
        size = p.get("size", 60.0)
        if md == "3pt":
            s = G.plane_3pt(R(ins[0]), R(ins[1]), R(ins[2]), size)
        elif md == "offset":
            s = G.plane_offset(R(ins[0]), p.get("d", 10.0), size)
        else:
            s = G.plane_angle(R(ins[0]), R(ins[1]), p.get("angle", 30.0), size)
        o_, n_ = G.plane_of(s)
        return s, f"원점 ({o_[0]:.1f}, {o_[1]:.1f}, {o_[2]:.1f}) · 법선 ({n_[0]:.2f}, {n_[1]:.2f}, {n_[2]:.2f})"
    if op == "spline":
        s = G.spline3d([R(r) for r in ins], closed=bool(p.get("closed")))
        return s, f"점 {len(ins)}개 지남 · 길이 {s.Length():.1f} mm" + (" · 닫힘" if p.get("closed") else "")
    if op == "helix":
        base, axis = (0, 0, 0), (0, 0, 1)
        for r in ins:
            x = R(r)
            if r["kind"] == "edge":
                a, b = x.startPoint(), x.endPoint(); base, axis = a.toTuple(), (b - a).toTuple()
            elif r["kind"] == "vertex":
                base = (x.X, x.Y, x.Z)
        s = G.helix(p.get("pitch", 5.0), p.get("height", 20.0), p.get("radius", 10.0), base, axis, left=bool(p.get("left")))
        return s, f"{p.get('height', 20.0) / p.get('pitch', 5.0):g}바퀴 · 길이 {s.Length():.1f} mm"
    if op == "project":
        cs = [R(r) for r in ins if r["kind"] == "edge"]; fc = [R(r) for r in ins if r["kind"] == "face"]
        if not cs or len(fc) != 1:
            raise RuntimeError("투영: 곡선(모서리) 하나 이상과 면 하나가 필요합니다")
        d = PROJ_DIRS.get(p.get("dir", "면에 수직"))
        s = G.project(cs, fc[0], d)
        return s, f"선 {len(s.Edges())}개 · 길이 {sum(e.Length() for e in s.Edges()):.1f} mm ({p.get('dir', '면에 수직')})"
    if op == "intersect":
        s = G.intersect(R(ins[0]), R(ins[1]))
        return s, f"선 {len(s.Edges())}개 · 길이 {sum(e.Length() for e in s.Edges()):.1f} mm"
    raise RuntimeError(f"모르는 작업: {op}")


def _objects(app, refs):
    """바꿀 대상 — 곡면 묶음 것은 그 작업 모양 통째로(원본이 바뀌면 사본도 바뀜), 부품 것은 고른 면 · 모서리만."""
    out, seen = [], set()
    for r in refs:
        if r["src"] == "gsd":
            if r["id"] in seen:
                continue
            seen.add(r["id"]); s = _src_shape(app, r)
            if s is None:
                raise RuntimeError("참조한 곡면이 없습니다(앞 작업이 실패했거나 지워짐)")
            out.append(s)
        else:
            out.append(resolve(app, r)[0])
    if not out:
        raise RuntimeError("바꿀 곡면 · 선을 고르세요")
    return out[0] if len(out) == 1 else cq.Compound.makeCompound(out)


def run_xf(app, o):
    """옮기기 · 돌리기 · 대칭 · 크기. 입력 앞 n_obj 개 = 대상, 뒤 = 기준(방향 · 축 선, 대칭 평면, 크기 중심 점)."""
    p = o.get("params", {}); ins = o["inputs"]; op = o["op"]; k = int(p.get("n_obj", len(ins)))
    obj = _objects(app, ins[:k]); ref = [resolve(app, r)[0] for r in ins[k:]]
    if op == "translate":
        if ref:
            e = ref[0]; d = np.array((e.endPoint() - e.startPoint()).toTuple()); d /= np.linalg.norm(d) + 1e-15
            vec = tuple(d * float(p.get("dist", 10.0))); how = f"고른 선 방향 {p.get('dist', 10.0):g} mm"
        else:
            vec = (p.get("dx", 0.0), p.get("dy", 0.0), p.get("dz", 0.0)); how = f"({vec[0]:g}, {vec[1]:g}, {vec[2]:g}) mm"
        s = G.transform(obj, "translate", vec=vec)
    elif op == "rotate":
        if ref:
            e = ref[0]; org = e.startPoint().toTuple(); ax = (e.endPoint() - e.startPoint()).toTuple(); how = "고른 선 축"
        else:
            org = (p.get("cx", 0.0), p.get("cy", 0.0), p.get("cz", 0.0)); ax = AXES[p.get("axis", "Z")]; how = f"{p.get('axis', 'Z')} 축"
        s = G.transform(obj, "rotate", origin=org, axis=ax, angle=p.get("angle", 90.0)); how += f" {p.get('angle', 90.0):g}°"
    elif op == "symmetry":
        if ref:
            o_, n_ = G.plane_of(ref[0]); how = "고른 평면"
        else:
            o_, n_ = (0, 0, 0), PLANES[p.get("plane", "YZ(X 법선)")]; how = p.get("plane", "YZ(X 법선)")
        s = G.transform(obj, "symmetry", origin=tuple(o_), normal=tuple(n_))
    else:
        if ref:
            v = ref[0]; org = (v.X, v.Y, v.Z); how = "고른 점 중심"
        else:
            org = (0, 0, 0); how = "원점 중심"
        s = G.transform(obj, "scale", origin=org, factor=p.get("factor", 1.0)); how += f" {p.get('factor', 1.0):g}배"
    area = s.Area() if s.Faces() else 0.0
    return s, how + (f" · 넓이 {area:.1f} mm²" if area else f" · 선 {len(s.Edges())}개")


def side_of_edge(face, edge):
    """면의 어느 매개변수 끝(umin · umax · vmin · vmax)에 그 모서리가 있나."""
    from OCP.BRepTools import BRepTools
    from OCP.BRep import BRep_Tool
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    from OCP.gp import gp_Pnt
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
    c = edge.Center(); pr = GeomAPI_ProjectPointOnSurf(gp_Pnt(c.x, c.y, c.z), BRep_Tool.Surface_s(face.wrapped))
    u, v = pr.LowerDistanceParameters()
    d = {"umin": abs(u - u0) / (u1 - u0 + 1e-12), "umax": abs(u - u1) / (u1 - u0 + 1e-12),
         "vmin": abs(v - v0) / (v1 - v0 + 1e-12), "vmax": abs(v - v1) / (v1 - v0 + 1e-12)}
    return min(d, key=d.get)


def rebuild(app):
    """doc["gsd"] 를 차례로 다시 계산. 실패한 작업은 오류 글을 남기고 넘어간다."""
    app.gsd_built, app.gsd_level, app.gsd_marks, app.gsd_ms = {}, {}, {}, {}
    rb = app.doc.get("gsd_rollback"); past = False
    for o in _gsd(app):
        if past:   # 「여기까지 보기」 뒤 작업은 아직 안 만든 것(트리에 회색)
            app.gsd_built[o["id"]] = (None, "여기까지 보기 뒤 — 아직 안 만듦"); app.gsd_level[o["id"]] = "off"; continue
        try:
            r = run_op(app, o)
            app.gsd_built[o["id"]] = (r[0], r[1]); app.gsd_level[o["id"]] = r[2] if len(r) > 2 else "ok"
        except Exception as e:
            app.gsd_built[o["id"]] = (None, f"⚠ {str(e) or type(e).__name__}"); app.gsd_level[o["id"]] = "bad"
        past = past or o["id"] == rb
    used = set()
    for o in _gsd(app):
        if o["op"] in ("extend", "split", "trim", "join") or (o["op"] == "fillet2" and o.get("params", {}).get("trim", True)):   # 카티아처럼 바꾼 곡면은 앞 곡면을 숨긴다
            used |= {r["id"] for r in o["inputs"] if r["src"] == "gsd"}
    for part in app.doc.get("parts", []):   # 부품으로 보낸 곡면 입체는 부품이 그리므로 곡면 쪽은 숨긴다(겹쳐 얼룩지지 않게)
        used |= {f["params"].get("gsd") for f in part.get("features", []) if f.get("type") == GSD_FEAT and not f.get("suppressed")}
    app.gsd_hidden = used


def _key(app):
    return (id(app.doc), json.dumps(_gsd(app), sort_keys=True, default=str), app.doc.get("gsd_rollback"), tuple(id(b[0]) for b in app.built))


# ───────── 그리기 · 고르기 ─────────
def draw(app):
    pk = getattr(app, "_gsd_pending_key", None); app._gsd_pending_key = None
    if pk is not None and pk == tuple(id(b[0]) for b in app.built):
        app._gsd_key = _key(app)
    if getattr(app, "_gsd_key", None) != _key(app):
        rebuild(app); app._gsd_key = _key(app)
    app.gsd_pick = {}
    for sid, pts in getattr(app, "gsd_marks", {}).items():   # 못 띄우는 자리 = 빨간 점
        if not pts:
            continue
        import hutia_vtk as vtk
        vp, vv = vtk.vtkPoints(), vtk.vtkCellArray()
        for q in pts:
            vv.InsertNextCell(1); vv.InsertCellPoint(vp.InsertNextPoint(*q))
        pd = vtk.vtkPolyData(); pd.SetPoints(vp); pd.SetVerts(vv)
        ma = app._actor(pd, (0.9, 0.05, 0.05), point=True); ma.GetProperty().SetPointSize(10)
        app.ren.AddActor(ma); app.actors.append(ma)
    for o in _gsd(app):
        s, _ = app.gsd_built.get(o["id"], (None, ""))
        if s is None or o["id"] in app.gsd_hidden or o.get("hidden"):
            continue
        w = cq.Workplane(obj=s)
        if s.Faces():
            pd, faces = app._poly_faces(w)
            a = app._actor(pd, PLANE_RGB if o["op"] == "plane" else SURF_RGB, 0.45 if o["op"] == "plane" else 0.85)
            a.GetProperty().BackfaceCullingOff()
            app.ren.AddActor(a); app.actors.append(a); app.gsd_pick[a] = (o["id"], "face", faces, pd)
        if s.Edges():
            try:
                ed, edges = app._poly_edges(w)
            except Exception:   # 길이 0 에 가까운 모서리(잘린 면 끝) 하나 때문에 그리기가 멈추지 않게 — 그 모서리만 곧은 선으로
                ed, edges = _safe_edges(w)
            only_e = not s.Faces()   # 경계 나누기 토막 · 선은 굵은 보라로
            ea = app._actor(ed, (0.55, 0.2, 0.75) if only_e else (0.05, 0.25, 0.55), line=True); ea.GetProperty().SetLineWidth(3.5 if only_e else 2.0)
            app.ren.AddActor(ea); app.actors.append(ea); app.gsd_pick[ea] = (o["id"], "edge", edges, ed)
        if not s.Faces():   # 점 · 선 끝점 — 점 고르기([점] 고르기 모드)로 선 · 평면 · 스플라인의 입력이 된다
            vd, vs = app._poly_verts(w)
            va = app._actor(vd, (0.85, 0.35, 0.05), point=True); va.GetProperty().SetPointSize(11 if o["op"] == "point" else 7)
            app.ren.AddActor(va); app.actors.append(va); app.gsd_pick[va] = (o["id"], "vertex", vs, vd)


def _safe_edges(w):
    import hutia_vtk as vtk
    pts, lines = vtk.vtkPoints(), vtk.vtkCellArray(); edges = w.val().Edges()
    for e in edges:
        try:
            P = [e.positionAt(k / 24).toTuple() for k in range(25)]
        except Exception:
            P = [e.startPoint().toTuple(), e.endPoint().toTuple()]
        ids = [pts.InsertNextPoint(*p) for p in P]
        lines.InsertNextCell(len(ids))
        for q in ids:
            lines.InsertCellPoint(q)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
    return pd, edges


def pick(app, orig, x, y, add=False):
    """곡면 세트를 먼저 보고, 없으면 부품 고르기(원래 함수). 누른 3D 자리는 「남길 쪽」으로 같이 기억."""
    import hutia_vtk as vtk
    want = app.pick_mode
    if want == "edge":
        return pick_edge(app, x, y, add)
    cands = [a for a, i in getattr(app, "gsd_pick", {}).items() if i[1] == want]
    hit = None
    if cands:
        pk = vtk.vtkCellPicker(); pk.SetTolerance(0.012 if want == "vertex" else 0.004); pk.PickFromListOn()
        for a in cands:
            pk.AddPickList(a)
        if pk.Pick(x, y, 0, app.ren):
            hit = (pk.GetActor(), pk.GetCellId(), pk.GetPickPosition())
    if not add:
        app.gsd_seq = {}   # 새로 고르기 — 앞 차례 번호를 버린다
    if hit is None:
        if not add:
            app.gsd_sel = []
        before = list(app.sel_items)
        orig(x, y, add=add)
        new = [tuple(k) for k in app.sel_items if k not in before]
        for k in new:   # 새로 고른 것만 자리 · 순서를 적는다
            app.gsd_pos[k] = tuple(app.picker.GetPickPosition()); _stamp(app, k)
        if not new and app.sel_items and tuple(app.sel_items[-1]) not in app.gsd_pos:
            app.gsd_pos[tuple(app.sel_items[-1])] = tuple(app.picker.GetPickPosition())
        return
    a, cid, pos = hit; sid, kind, items, pd = app.gsd_pick[a]
    idx = pd.GetCellData().GetArray("face").GetValue(cid) if kind == "face" else cid
    if not add:
        app.gsd_sel = []; app.sel_items = []; app._clear_highlight()
    key = (sid, kind, idx)
    if key in app.gsd_sel:
        app.gsd_sel.remove(key)
    else:
        app.gsd_sel.append(key); app.gsd_pos[("gsd",) + key] = tuple(pos); _stamp(app, ("gsd",) + key)
        app._highlight_shape(items[idx], kind, add=True)
    nm = next((o.get("name", o["id"]) for o in _gsd(app) if o["id"] == sid), sid)
    app.st_sel.setText(f"{nm} · {dict(face='면', edge='모서리', vertex='점')[kind]} {idx + 1}" + (f" · 고른 것 {len(selection(app))}개" if add else ""))


# ───────── 모서리 고르기: 화면에서 가까운 모서리(겹친 후보는 Alt+누르기로 돌려 고름) · 마우스 올리면 미리 밝힘 ─────────
EDGE_PX = 9   # 이 화면 거리(px) 안의 모서리가 후보


def _edge_sources(app):
    """(종류, 주인, 모서리 목록, vtk 선 데이터, 우선) — 곡면 세트(새 것 먼저) + 부품."""
    out = []
    order = {o["id"]: k for k, o in enumerate(_gsd(app))}
    for a, (sid, kind, items, pd) in getattr(app, "gsd_pick", {}).items():
        if kind == "edge":
            out.append(("gsd", sid, items, pd, -order.get(sid, 0) - 1000))
    for a, info in getattr(app, "pick_index", {}).items():
        if info[1] == "edge":
            out.append(("part", info[0], info[2], info[3], 0))
    return out


def edge_candidates(app, x, y, px=EDGE_PX):
    """화면 점 (x, y) 가까운 모서리 후보 — [(화면 거리, 깊이, 우선, 종류, 주인, 번호, 3D 점)] 가까운 순."""
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkCommonCore import vtkIdList
    ren = app.ren; cam = ren.GetActiveCamera()
    W, H = ren.GetSize()
    if W <= 0 or H <= 0:
        return []
    M = cam.GetCompositeProjectionTransformMatrix(ren.GetTiledAspectRatio(), -1, 1)
    Mn = np.array([[M.GetElement(i, j) for j in range(4)] for i in range(4)])
    ox, oy = ren.GetOrigin()
    res = []
    for src, owner, items, pd, pri in _edge_sources(app):
        P = vtk_to_numpy(pd.GetPoints().GetData()).astype(float) if pd.GetPoints() is not None else np.zeros((0, 3))
        if not len(P):
            continue
        hw = np.c_[P, np.ones(len(P))] @ Mn.T; Wc = hw[:, 3]; h = hw[:, :3] / hw[:, 3:4]
        D = np.c_[(h[:, 0] + 1) * 0.5 * W + ox, (h[:, 1] + 1) * 0.5 * H + oy, h[:, 2]]
        lines = pd.GetLines(); lines.InitTraversal()
        ids = vtkIdList(); cid = 0
        while lines.GetNextCell(ids):
            idx = [ids.GetId(k) for k in range(ids.GetNumberOfIds())]
            if len(idx) >= 2:
                A, B = D[idx[:-1]], D[idx[1:]]
                ab = B[:, :2] - A[:, :2]; L2 = (ab ** 2).sum(1) + 1e-12
                t = np.clip(((np.array([x, y]) - A[:, :2]) * ab).sum(1) / L2, 0, 1)
                Q = A[:, :2] + t[:, None] * ab; d = np.hypot(Q[:, 0] - x, Q[:, 1] - y)
                k = int(np.argmin(d))
                if d[k] <= px:
                    z = A[k, 2] + t[k] * (B[k, 2] - A[k, 2])
                    wa, wb_ = Wc[idx[k]], Wc[idx[k + 1]]   # 원근: 화면 비율 t → 3D 비율(동차 좌표 w 로 바로잡음)
                    s3 = t[k] * wa / ((1 - t[k]) * wb_ + t[k] * wa) if abs((1 - t[k]) * wb_ + t[k] * wa) > 1e-12 else t[k]
                    p3 = P[idx[k]] + s3 * (P[idx[k + 1]] - P[idx[k]])
                    res.append((float(d[k]), float(z), pri, src, owner, cid, tuple(map(float, p3))))
            cid += 1
    res.sort(key=lambda r: (round(r[0] / 3.0), round(r[1], 3), r[2]))   # 3px 안쪽 차이는 같다고 보고 앞(깊이, 겹친 선의 아주 작은 깊이 차는 같게) · 새 곡면 먼저
    return res


def _gsd_items(app, sid, kind):
    for a, (s_, k_, items, pd) in getattr(app, "gsd_pick", {}).items():
        if s_ == sid and k_ == kind:
            return items
    return None


def _part_items(app, pi, kind):
    for a, info in getattr(app, "pick_index", {}).items():
        if info[0] == pi and info[1] == kind:
            return info[2]
    return []


def _rehighlight(app):
    app._clear_highlight()
    for sid, kd, ix in app.gsd_sel:
        it = _gsd_items(app, sid, kd)
        if it is not None and ix < len(it):
            app._highlight_shape(it[ix], kd, add=True)
    for pi_, kd, ix in app.sel_items:
        it = _part_items(app, pi_, kd)
        if ix < len(it):
            app._highlight_shape(it[ix], kd, add=True)


def pick_edge(app, x, y, add=False):
    """모서리 고르기. 같은 자리를 Alt+누르면 방금 고른 것을 다음 후보로 바꾼다(겹친 모서리)."""
    cands = edge_candidates(app, x, y)
    alt = bool(getattr(app, "_gsd_alt", False)); app._gsd_alt = False
    last = getattr(app, "_gsd_cycle", None)
    if not cands:
        if not add and not alt:
            app.gsd_sel = []; app.sel_items = []; app._clear_highlight(); app.st_sel.setText(""); app.rw.Render()
        return None
    k = 0
    if alt and last and abs(last[0] - x) + abs(last[1] - y) <= 6 and last[3] == len(cands):
        k = (last[2] + 1) % len(cands)
        prev = last[4]
        if prev[0] == "gsd" and prev[1:] in app.gsd_sel:
            app.gsd_sel.remove(prev[1:])
        if prev[0] == "part" and prev[1:] in app.sel_items:
            app.sel_items.remove(prev[1:])
        add = True
    elif alt:
        add = True   # 처음 Alt+누르기는 Ctrl 처럼 더하기
    d, z, pri, src, owner, idx, p3 = cands[k]
    if not add:
        app.gsd_sel = []; app.sel_items = []; app.gsd_seq = {}
    key = (owner, "edge", idx)
    if src == "gsd":
        if key in app.gsd_sel:
            app.gsd_sel.remove(key)
        else:
            app.gsd_sel.append(key); app.gsd_pos[("gsd",) + key] = p3; _stamp(app, ("gsd",) + key)
        nm = next((o.get("name", o["id"]) for o in _gsd(app) if o["id"] == owner), owner)
    else:
        if app.sel_items and app.sel_items[0][0] != owner:
            app.sel_items = []
        if key in app.sel_items:
            app.sel_items.remove(key)
        else:
            app.sel_items.append(key); app.gsd_pos[key] = p3; _stamp(app, key)
        nm = app.doc["parts"][owner]["name"]
    _rehighlight(app)
    app._gsd_cycle = (x, y, k, len(cands), (src,) + key)
    more = f" · 후보 {len(cands)}개 중 {k + 1}번째 — Alt+누르기로 다음" if len(cands) > 1 else ""
    app.st_sel.setText(f"{nm} · 모서리 {idx + 1}{more}" + (f" · 고른 것 {len(selection(app))}개" if add else ""))
    app.statusBar().showMessage(f"모서리 고름: {nm} · 모서리 {idx + 1}{more}")
    app.rw.Render()
    return (src,) + key


def hover(app, x, y, force=False):
    """모서리 고르기일 때 마우스 아래 걸릴 모서리를 하늘색으로 미리 밝힌다."""
    import time
    if getattr(app, "pick_mode", "") != "edge":
        _hover_clear(app); return None
    now = time.time()
    if not force and now - getattr(app, "_gsd_hover_t", 0) < 0.03:
        return getattr(app, "_gsd_hover_key", None)
    app._gsd_hover_t = now
    cands = edge_candidates(app, x, y)
    if not cands:
        _hover_clear(app); app.rw.Render(); return None
    d, z, pri, src, owner, idx, p3 = cands[0]
    key = (src, owner, "edge", idx)
    if getattr(app, "_gsd_hover_key", None) == key:
        return key
    _hover_clear(app)
    e = (_gsd_items(app, owner, "edge") if src == "gsd" else _part_items(app, owner, "edge"))[idx]
    pd, _ = app._poly_edges(cq.Workplane(obj=e))
    a = app._actor(pd, (0.2, 0.95, 1.0), line=True); a.GetProperty().SetLineWidth(5)
    app.ren.AddActor(a); app._gsd_hover_actor = a; app._gsd_hover_key = key
    app.statusBar().showMessage(f"누르면 고를 모서리: {'곡면' if src == 'gsd' else '부품'} 모서리 {idx + 1}"
                                + (f" · 겹친 후보 {len(cands)}개 — Alt+누르기로 돌려 고름" if len(cands) > 1 else ""))
    app.rw.Render()
    return key


def _hover_clear(app):
    a = getattr(app, "_gsd_hover_actor", None)
    if a is not None:
        app.ren.RemoveActor(a)
    app._gsd_hover_actor = None; app._gsd_hover_key = None


def _stamp(app, key):
    """고른 차례 번호 — 부품 것과 곡면 것을 섞어 골라도 누른 순서를 지킨다(3D 스플라인 · 쓸기 · 나누기 순서)."""
    app._gsd_seqn = getattr(app, "_gsd_seqn", 0) + 1
    if not hasattr(app, "gsd_seq"):
        app.gsd_seq = {}
    app.gsd_seq[tuple(key)] = app._gsd_seqn


def selection(app):
    """지금 고른 것(부품 + 곡면 세트) → 참조 목록(누른 순서). 각 참조에 누른 자리 pos."""
    out = []
    for pi, kind, idx in app.sel_items:
        if kind in ("face", "edge", "vertex"):
            out.append(((pi, kind, idx), {"src": "part", "pi": pi, "kind": kind, "idx": idx, "pos": app.gsd_pos.get((pi, kind, idx))}))
    for sid, kind, idx in getattr(app, "gsd_sel", []):
        out.append((("gsd", sid, kind, idx), {"src": "gsd", "id": sid, "kind": kind, "idx": idx, "pos": app.gsd_pos.get(("gsd", sid, kind, idx))}))
    seq = getattr(app, "gsd_seq", {})
    out.sort(key=lambda kr: seq.get(kr[0], 0))   # 차례 번호가 없는 것(코드로 넣은 것)은 앞에 원래 순서대로
    return [r for _, r in out]


def add_op(app, op, inputs, params, name=None):
    app.push_undo()
    ids = {o["id"] for o in _gsd(app)}; k = 1
    while f"s{k}" in ids:
        k += 1
    o = {"id": f"s{k}", "op": op, "name": name or f"{OPS[op]}.{k}", "inputs": [{q: r[q] for q in r if q != "pos"} for r in inputs], "params": params}
    L = _gsd(app); rb = app.doc.get("gsd_rollback")
    at = next((i + 1 for i, x in enumerate(L) if x["id"] == rb), None)
    if at is None:
        L.append(o)
    else:   # 카티아처럼 「여기까지 보기」 자리 바로 뒤에 넣고 그 자리를 새 작업으로 옮긴다
        L.insert(at, o); app.doc["gsd_rollback"] = o["id"]
    app.gsd_sel = []; app.sel_items = []; app.gsd_seq = {}
    app.refresh_view()
    s, msg = app.gsd_built.get(o["id"], (None, "?"))
    lvl = getattr(app, "gsd_level", {}).get(o["id"], "ok")
    if getattr(app, "gsd_panel", None):
        app.gsd_panel.sync(); app.gsd_panel.report.setText(f"{o['name']}: {msg}")
        app.gsd_panel.report.setStyleSheet({"ok": "color:#1e7d32;", "warn": "color:#b26a00; font-weight:bold;", "bad": "color:#c0392b; font-weight:bold;"}[lvl])
    app.statusBar().showMessage(("" if lvl == "ok" else "⚠ ") + f"{o['name']}: {msg}")
    return o


def draw_sections(app, PA, PB, bad):
    """잇기 단면선 미리 보기 — 초록, 꼬인 자리(i · i+1)는 빨강."""
    import hutia_vtk as vtk
    clear_preview(app)
    badset = {i for i in set(bad) | {i + 1 for i in bad} if 0 <= i < len(PA)}
    for col, sel in (((0.1, 0.7, 0.2), [i for i in range(len(PA)) if i not in badset]), ((0.95, 0.1, 0.1), sorted(badset))):
        if not sel:
            continue
        pts, lines = vtk.vtkPoints(), vtk.vtkCellArray()
        for i in sel:
            a = pts.InsertNextPoint(*map(float, PA[i])); b = pts.InsertNextPoint(*map(float, PB[i]))
            lines.InsertNextCell(2); lines.InsertCellPoint(a); lines.InsertCellPoint(b)
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
        act = app._actor(pd, col, line=True); act.GetProperty().SetLineWidth(4 if col[0] > 0.5 else 2)
        app.ren.AddActor(act); app._gsd_prev.append(act)
    app.rw.Render()


def clear_preview(app):
    for a in getattr(app, "_gsd_prev", []):
        app.ren.RemoveActor(a)
    app._gsd_prev = []


# ───────── 보기: 줄무늬 · 곡률 색(곡면 세트 + 부품) ─────────
def zebra(app, stripes=14):
    import hutia_surface_ui as SU
    from vtkmodules.util.numpy_support import numpy_to_vtk
    if any(b[0] is not None for b in app.built):
        SU.zebra_colors(app, app.cur_part, stripes)
    cam = app.ren.GetActiveCamera(); view = np.array(cam.GetFocalPoint()) - np.array(cam.GetPosition())
    n = 0
    for a, (sid, kind, faces, pd) in getattr(app, "gsd_pick", {}).items():
        if kind != "face":
            continue
        pts, fids = SU._points_and_faces(pd)
        N = SF.normals_points(cq.Compound.makeCompound(faces), pts, fids)
        ph = SF.zebra_phase(N, view, stripes)
        arr = numpy_to_vtk(np.ascontiguousarray(ph, dtype=np.float64), deep=True); arr.SetName("zebra_t"); pd.GetPointData().AddArray(arr)
        m = a.GetMapper(); m.SetLookupTable(SU.vtk_lut(2 * stripes)); m.SetScalarRange(0, 2 * stripes); m.InterpolateScalarsBeforeMappingOn()
        m.SetScalarModeToUsePointFieldData(); m.SelectColorArray("zebra_t"); m.SetColorModeToMapScalars(); m.ScalarVisibilityOn(); m.Modified()
        a.GetProperty().SetOpacity(1.0); n += 1
    app.rw.Render()
    app.statusBar().showMessage(f"줄무늬(제브라): 곡면 {n}개 — 줄이 끊기면 틈, 꺾이면 접선 끊김, 굵기가 튀면 곡률 끊김. 화면을 돌린 뒤 다시 누르세요")
    return n


def curvature(app):
    import hutia_surface_ui as SU
    if any(b[0] is not None for b in app.built):
        SU.curvature_colors(app, app.cur_part)
    n = 0; lims = []
    for a, (sid, kind, faces, pd) in getattr(app, "gsd_pick", {}).items():
        if kind != "face":
            continue
        pts, fids = SU._points_and_faces(pd)
        k = SF.curvature_points(cq.Compound.makeCompound(faces), pts, fids)[:, 2]
        lim = float(np.percentile(np.abs(k), 98)) or 1e-6; lims.append(lim)
        SU._paint(a, pd, SU.diverging(-k, lim), "curv_rgb"); n += 1
    app.rw.Render()
    app.statusBar().showMessage(f"곡률 색(평균 곡률): 곡면 {n}개 — 빨강 볼록 · 파랑 오목 · 흰 평평" + (f", 색 끝 ±{max(lims):.4f} 1/mm" if lims else ""))
    return n


# ───────── 분석: 곡률 빗 · 이음선 색(곽두팔 2026-12-10 msg_b6b470a1 4) ─────────
SEAM_BY = ("등급", "틈", "꺾임", "곡률 차이")


def clear_analysis(app):
    for a in getattr(app, "_gsd_ana", []):
        app.ren.RemoveActor(a)
    app._gsd_ana = []


def _lines_actor(app, segs, col, width):
    import hutia_vtk as vtk
    pts, lines = vtk.vtkPoints(), vtk.vtkCellArray()
    for seg in segs:
        ids = [pts.InsertNextPoint(*map(float, q)) for q in seg]
        lines.InsertNextCell(len(ids))
        for i in ids:
            lines.InsertCellPoint(i)
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
    a = app._actor(pd, col, line=True); a.GetProperty().SetLineWidth(width)
    app.ren.AddActor(a); app._gsd_ana.append(a)
    return a, pd


def _say(app, text, lvl="ok"):
    p = getattr(app, "gsd_panel", None)
    if p is not None:
        p.report.setText(text)
        p.report.setStyleSheet({"ok": "color:#1e7d32;", "warn": "color:#b26a00; font-weight:bold;", "bad": "color:#c0392b; font-weight:bold;"}[lvl])
    app.statusBar().showMessage(("" if lvl == "ok" else "⚠ ") + text)


def comb(app, refs=None):
    """고른 곡선(모서리)마다 곡률 빗 — 가시 길이 = 곡률, 끝을 잇는 선이 매끈하면 곡률도 매끈(카티아 Porcupine)."""
    E = refs if refs is not None else [r for r in selection(app) if r["kind"] == "edge"]
    if not E:
        _say(app, "곡률 빗: 곡선(모서리)을 하나 이상 고르세요(고르기 [모서리], Ctrl)", "warn"); return None
    clear_analysis(app)
    res = [G.curvature_comb(resolve(app, r)[0]) for r in E]
    kmax = max(c["kmax"] for c in res); L = max(float(np.linalg.norm(c["pts"].max(0) - c["pts"].min(0))) for c in res)
    sc = 0.25 * L / kmax if kmax > 1e-9 else 0.0   # 여러 곡선을 같은 잣대로
    for c in res:
        c["tips"] = c["pts"] - c["nrm"] * (c["k"] * sc)[:, None]; c["scale"] = sc
        _lines_actor(app, [[p, q] for p, q in zip(c["pts"], c["tips"])], (0.75, 0.2, 0.55), 1.5)
        _lines_actor(app, [list(c["tips"])], (0.45, 0.05, 0.35), 2.5)
    app.gsd_analysis = {"comb": res}
    kmin = min(c["kmin"] for c in res); inf = sum(c["inflect"] for c in res)
    rmin = 1.0 / kmax if kmax > 1e-12 else float("inf")
    _say(app, f"곡률 빗 {len(res)}개 — 곡률 최대 {kmax:.4f} 1/mm(R {rmin:.1f}) · 최소 {kmin:.4f} · 굽는 쪽 바뀜 {inf}곳"
         + " — 가시 끝 선이 튀거나 꺾이면 곡률이 끊긴 자리", "warn" if inf else "ok")
    app.rw.Render()
    return res


def _ramp(t):
    """0 초록 → 0.5 노랑 → 1 빨강."""
    t = float(min(max(t, 0.0), 1.0))
    return (int(255 * min(1.0, 2 * t)), int(255 * min(1.0, 2 * (1 - t)) * 0.8 + 40 * (1 - t)), 30)


def seam(app, by=None, refs=None):
    """고른 두 면 사이 이음선을 따라 틈 · 꺾임 · 곡률 차이를 색으로(카티아 Connect Checker)."""
    F = refs if refs is not None else [r for r in selection(app) if r["kind"] == "face"]
    if len(F) != 2:
        _say(app, "이음 검사: 맞닿은 면 두 개를 고르세요(Ctrl) — 이음선이 초록 · 노랑 · 빨강으로 칠해집니다", "warn"); return None
    (f1, _), (f2, _) = resolve(app, F[0]), resolve(app, F[1])
    r = G.seam_check(f1, f2)
    by = by or (app.gsd_panel.seam_by.currentText() if getattr(app, "gsd_panel", None) else "등급")
    if by == "틈":
        rgb = [_ramp(v / 0.1) for v in r["gap"]]
    elif by == "꺾임":
        rgb = [_ramp(v / G.G1_BAD) for v in r["ang"]]
    elif by == "곡률 차이":
        ref = max(G.G2_ABS * 10, float(np.max(np.abs(np.r_[r["k1"], r["k2"]]))) or 1.0)
        rgb = [_ramp(v / ref) for v in r["dk"]]
    else:
        rgb = [{"ok": (25, 190, 50), "warn": (255, 190, 0), "bad": (230, 25, 25)}[x] for x in r["lvl"]]
    clear_analysis(app)
    import hutia_surface_ui as SU
    a, pd = _lines_actor(app, [list(r["pts"])], (1, 1, 1), 8)
    SU._paint(a, pd, np.array(rgb), "seam_rgb")
    r["rgb"] = rgb; r["by"] = by; app.gsd_analysis = {"seam": r}
    t, lvl = G.seam_text(r)
    _say(app, t + f" (색: {by})", lvl)
    app.rw.Render()
    return r


def analyze(app):
    """[이음 검사] 단추: 면 두 개면 이음선 색, 모서리면 곡률 빗, 아무것도 안 골랐으면 부품 이음 검사(옛 단추)."""
    sel = selection(app)
    if sum(1 for r in sel if r["kind"] == "face") == 2:
        return seam(app)
    if any(r["kind"] == "edge" for r in sel):
        return comb(app)
    if not sel and any(b[0] is not None for b in app.built):
        return app._surf("cont")
    return seam(app)


# ───────── 왼쪽 설계 트리 — 「곡면 묶음(Geometrical Set)」 층(곽두팔 2026-12-10 msg_b6b470a1 2) ─────────
GLYPH = {"point": "•", "line": "╱", "plane": "▱", "spline": "∿", "helix": "➰", "project": "⤓", "intersect": "✕", "split_edge": "⫶",
         "fill": "▦", "blend": "≈", "extend": "⇥", "extrude": "▤", "sweep": "↝", "split": "✂", "trim": "⌧", "join": "⊕", "import": "⇩",
         "fillet2": "◟", "offset": "⧈"}


APP_KINDS = ("doc", "part", "feat", "params", "mates", "mate")   # 앱(hutia_app.on_tree_click)이 아는 트리 줄


def tree_fill(app):
    """설계 트리에 「곡면 묶음.1」 줄과 그 아래 점 · 선 · 평면 · 곡면 작업을 만든 순서대로. 돌려주는 것: 묶음 줄(없으면 None)."""
    from PySide6.QtWidgets import QTreeWidgetItem
    tree = getattr(app, "tree", None); root = tree.topLevelItem(0) if tree is not None else None
    if root is None:
        return None
    for i in reversed(range(root.childCount())):
        d = root.child(i).data(0, Qt.UserRole)
        if d and d[0] == "gsdset":
            root.takeChild(i)
    ops = _gsd(app)
    if not ops and app.tabs.currentIndex() != getattr(app, "gsd_tab", -1):
        return None
    gs = QTreeWidgetItem(["곡면 묶음.1 (Geometrical Set)" + (f"  — {len(ops)}" if ops else "  — 비어 있음")])
    gs.setData(0, Qt.UserRole, ("gsdset", None, None)); f = gs.font(0); f.setBold(True); gs.setFont(0, f)
    gs.setToolTip(0, "곡면 설계 작업(점 · 선 · 평면 · 곡면)을 만든 순서대로 — 오른쪽 단추: 고치기 · 숨기기 · 지우기 · 여기까지 보기")
    at = next((i for i in range(root.childCount()) if (root.child(i).data(0, Qt.UserRole) or ("",))[0] in ("params", "mates")), root.childCount())
    root.insertChild(at, gs)
    rb = app.doc.get("gsd_rollback"); past = False
    built, level, hidden = getattr(app, "gsd_built", {}), getattr(app, "gsd_level", {}), getattr(app, "gsd_hidden", set())
    for o in ops:
        s, msg = built.get(o["id"], (None, ""))
        lvl = level.get(o["id"], "ok"); hid = bool(o.get("hidden")) or o["id"] in hidden
        txt = ("· " if past else "") + f"{GLYPH.get(o['op'], '◠')} {o['name']}" + ("  (숨김)" if hid else "")
        if o["id"] == rb:
            txt += "   ◀ 여기까지 보기"
        it = QTreeWidgetItem([txt]); it.setData(0, Qt.UserRole, ("gsd", None, o["id"]))
        it.setToolTip(0, f"{OPS.get(o['op'], o['op'])} — {msg}\n입력: " + (", ".join(_ref_label(app, r) for r in o["inputs"]) or "없음"))
        if lvl == "off":
            it.setForeground(0, QColor("#9e9e9e"))
        elif s is None or lvl == "bad":
            it.setForeground(0, QColor("#c62828"))
        elif lvl == "warn":
            it.setForeground(0, QColor("#e08a00"))
        elif hid:
            it.setForeground(0, QColor("#888888"))
        if o["id"] == rb:
            it.setForeground(0, QColor("#1565c0"))
        gs.addChild(it)
        past = past or o["id"] == rb
    gs.setExpanded(True)
    return gs


def tree_item(app, sid):
    """트리에서 그 곡면 작업 줄."""
    root = app.tree.topLevelItem(0)
    stack = [root] if root is not None else []
    while stack:
        it = stack.pop(); d = it.data(0, Qt.UserRole)
        if d and d[0] == "gsd" and d[2] == sid:
            return it
        stack += [it.child(i) for i in range(it.childCount())]
    return None


def _highlight_any(app, s):
    if s.Faces():
        app._highlight_shape(cq.Workplane(obj=s), "solid")
    elif s.Edges():
        app._clear_highlight()
        for e in s.Edges():
            app._highlight_shape(e, "edge", add=True)
    else:
        app._clear_highlight()
        for v in s.Vertices():
            app._highlight_shape(v, "vertex", add=True)


def _tree_click(app, item, orig):
    d = item.data(0, Qt.UserRole) if item is not None else None
    if not d or d[0] not in ("gsd", "gsdset"):
        return orig(item) if d and d[0] in APP_KINDS else None   # 「group」 같은 다른 작업대 줄은 그 작업대가 받는다
    app._clear_highlight()
    if d[0] == "gsd":
        sid = d[2]; s, msg = app.gsd_built.get(sid, (None, ""))
        o = next((x for x in _gsd(app) if x["id"] == sid), None)
        if s is not None:
            _highlight_any(app, s)
        app.st_sel.setText(f"{o['name'] if o else sid} — {msg}")
        p = getattr(app, "gsd_panel", None)
        if p is not None:
            for i in range(p.list.count()):
                if p.list.item(i).data(Qt.UserRole) == sid:
                    p.list.setCurrentRow(i)
    app.rw.Render()
    return d


def _tree_double(app, item, orig):
    d = item.data(0, Qt.UserRole) if item is not None else None
    if not d or d[0] not in ("gsd", "gsdset"):
        return orig(item) if d and d[0] in APP_KINDS else None
    if d[0] == "gsd" and getattr(app, "gsd_panel", None) is not None:
        show_panel(app); return app.gsd_panel.edit(d[2])


def gsd_menu(app, sid):
    """곡면 작업 오른쪽 단추 메뉴 — 파트 디자인 트리와 같은 줄(고치기 · 숨기기 · 지우기 · 이름 · 여기까지 보기 · 옮기기). sid=None 은 묶음 줄."""
    p = app.gsd_panel; m = QMenu(app)
    def act(text, fn):
        a = m.addAction(text); a.triggered.connect(lambda *_: fn()); return a
    if sid is None:
        if app.doc.get("gsd_rollback"):
            act("끝까지 보기", lambda: p.rollback(None))
        act("모두 보이기", p.show_all)
        return m
    o = next((x for x in _gsd(app) if x["id"] == sid), None)
    if o is None:
        return m
    act("고치기…", lambda: p.edit(sid))
    act("보이기" if o.get("hidden") else "숨기기", lambda: p.toggle(sid))
    act("지우기", lambda: p.delete(sid))
    act("이름 바꾸기…", lambda: p.rename(sid))
    m.addSeparator()
    act("여기까지 보기", lambda: p.rollback(sid))
    if app.doc.get("gsd_rollback"):
        act("끝까지 보기", lambda: p.rollback(None))
    m.addSeparator()
    act("위로 옮기기", lambda: p.move(sid, -1))
    act("아래로 옮기기", lambda: p.move(sid, +1))
    return m


def menu_texts(m):
    return [a.text() for a in m.actions() if not a.isSeparator()]


def menu_do(m, text):
    a = next(a for a in m.actions() if a.text() == text); a.trigger(); return a


def _tree_menu(app, pos, orig):
    it = app.tree.itemAt(pos); d = it.data(0, Qt.UserRole) if it is not None else None
    if not d or d[0] not in ("gsd", "gsdset"):
        return orig(pos)
    m = gsd_menu(app, d[2] if d[0] == "gsd" else None)
    m.exec(app.tree.viewport().mapToGlobal(pos))


# ───────── 패널 ─────────
# 단추는 네 묶음(+ 선 · 점 · 평면)으로 접고 펴고, 입력 칸은 지금 고른 단추에 필요한 것만 보인다(곽두팔 2026-12-10 msg_5a4de642).
# 단추를 누르면: 그 단추의 입력 칸이 뜨고, 3D 에서 이미 알맞게 골라 두었으면 바로 만든다. 아니면 무엇을 고를지 알려 주고
# 고른 뒤 [적용 ▶] 을 누른다. 만든 뒤 값은 목록에서 두 번 누르기(또는 오른쪽 단추 「값 고치기」)로 고치면 뒤 작업이 따라 바뀐다.
G_MAKE = ("multisec", "fill", "blend", "extend", "extrude", "sweep", "fillet2", "offset", "import")
G_EDIT = ("split", "trim", "join", "split_edge", "solid")
ARM_ONLY = ("point", "line", "plane", "project", "helix", "sweep", "multisec") + XF_OPS   # 쓸기도 단면 수 · 등뼈 칸에 따라 고른 것의 뜻이 바뀌므로 [적용 ▶] 을 기다린다
TIPS = {"multisec": "단면을 놓인 차례대로 고르세요(Ctrl, 3개 이상 가능) → 그 뒤에 고른 선은 길잡이. 맞춤점은 「다중 단면 도구」에서 단면마다 한 점씩. "
                    "[적용 ▶] 하면 꼬임 · 접힘을 단면 틈마다 알려 줍니다",
        "translate": "옮길 곡면 · 선을 고르세요 → dx · dy · dz 만큼 사본. 「방향」을 고른 선으로 하면 마지막에 고른 곧은 선 방향으로 「거리」만큼",
        "rotate": "돌릴 곡면 · 선을 고르세요 → 축 둘레 「각도」 사본. 축을 「고른 선」으로 하면 마지막에 고른 곧은 선이 축",
        "symmetry": "대칭할 곡면 · 선을 고르세요 → 평면 건너편 사본. 평면을 「고른 평면」으로 하면 마지막에 고른 평평한 면이 대칭면",
        "scale": "크기를 바꿀 곡면 · 선을 고르세요 → 「배율」 사본. 점을 하나 고르면 그 점이 중심(아니면 원점)",
        "fill": "닫힌 경계 모서리들을 Ctrl 로 모두 고르세요 → 그 안을 채운 면(이웃 면과 G1)",
        "blend": "모서리 두 개(각자 면 가장자리)를 고르세요 → 양쪽 면에 접하게 잇는 면. 맞춤점 · 등뼈 선은 「잇기 도구」",
        "extend": "면 하나 + 늘일 쪽 가장자리 모서리 하나를 고르세요 → 그쪽으로 늘이기",
        "extrude": "모서리 하나를 고르세요 → 방향 · 길이로 민 곡면",
        "sweep": "선을 누른 차례대로 고르세요(Ctrl): 단면 모서리(「단면 모서리 수」만큼) → 길잡이 1 → (길잡이 2) → (등뼈 선, 아래 칸을 켜면 마지막 것). "
                 "길잡이의 곧은 줄 하나만 눌러도 접선으로 이어진 굽이까지 한 줄로 따라갑니다(굽은 막대)",
        "split": "나눌 면, 그다음 자를 도구 면을 고르세요 → 조각들",
        "trim": "면 두 개 — 각 면에서 「남길 쪽」을 누르세요(Ctrl) → 서로 잘라 붙인 껍질",
        "join": "면 · 곡면을 두 개 이상 고르세요 → 꿰맨 한 껍질",
        "solid": "곡면 여러 개 → 닫혔으면 입체(부품으로 쓸 수 있게)",
        "fillet2": "곡면 두 장을 고르세요(Ctrl) → 반지름 R 공이 굴러 닿는 둥근 면(카티아 Shape Fillet). 「가변 R」 이면 시작 R → 끝 R",
        "offset": "띄울 면을 고르세요 → 법선 쪽으로 「띄우기 mm」(음수 = 반대쪽). 굽은 반지름보다 크게 띄우면 빨간 점",
        "split_edge": "나눌 모서리 위 한 자리를 누르세요 → 그 점에서 두 토막(잇기 · 채우기 경계를 나눌 때)",
        "import": "STEP 파일의 면(닫히지 않은 겉면도)을 곡면 세트로 넣기",
        "point": "좌표: 값만 넣고 [적용] · 곡선 위: 모서리를 고름(비율 또는 누른 자리) · 면 위: 면의 한 자리를 누름",
        "line": "두 점: 점 두 개(고르기 모드 [점]) · 접선: 곡선 위 한 자리 · 법선: 면 위 한 자리 → 「선 길이」 만큼",
        "plane": "세 점: 점 세 개 · 띄움: 평평한 면(만든 평면도) · 각도: 평면 + 축이 될 곧은 모서리",
        "spline": "지나갈 점들을 차례로 고르세요(고르기 모드 [점], Ctrl) → 3D 스플라인",
        "helix": "피치 · 높이 · 반지름만 넣으면 Z 축 둘레. 곧은 모서리를 고르면 그 선이 축, 점을 고르면 그 점에서 시작",
        "project": "투영할 곡선(모서리) 하나 이상 + 받을 면 하나 → 면 위 선. 「투영 방향」 = 면에 수직 또는 한 방향",
        "intersect": "만나는 두 면(곡면 · 평면 · 부품 면)을 고르세요 → 만나는 선"}
POINT_MODES = ("좌표", "곡선 위(비율)", "곡선 위(누른 자리)", "면 위(누른 자리)")
LINE_MODES = ("두 점", "곡선 접선", "면 법선")
PLANE_MODES = ("세 점", "띄움", "각도")


def _label(k):
    return OPS.get(k, "입체로")


class GsdPanel(QWidget):
    def __init__(self, app):
        super().__init__(app); self.app = app; self.cur = None; self._quiet = False
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6); lay.setSpacing(4)
        lay.addWidget(QLabel("<b>곡면 설계</b> — 3D 에서 고른 뒤(Ctrl = 더하기) 단추를 누르세요"))
        self.btn, self.groups = {}, {}
        # 입력 칸(모두 만들어 두고, 고른 단추에 필요한 줄만 보인다)
        self.cont = QComboBox(); self.cont.addItems(["G1", "G0"])
        self.tension = QDoubleSpinBox(); self.tension.setRange(0.1, 5); self.tension.setValue(1.0); self.tension.setSingleStep(0.1)
        self.length = QDoubleSpinBox(); self.length.setRange(-1000, 1000); self.length.setValue(10.0)
        self.dir = QComboBox(); self.dir.addItems(["Z", "X", "Y"])
        self.tol = QDoubleSpinBox(); self.tol.setDecimals(3); self.tol.setRange(0.001, 2); self.tol.setValue(0.01)
        self.radius = QDoubleSpinBox(); self.radius.setRange(0.1, 500); self.radius.setValue(5.0)
        self.var_r = QCheckBox("가변 R(시작 → 끝)")
        self.radius_end = QDoubleSpinBox(); self.radius_end.setRange(0.1, 500); self.radius_end.setValue(8.0)
        self.offd = QDoubleSpinBox(); self.offd.setRange(-500, 500); self.offd.setValue(2.0)
        self.trim = QCheckBox("필렛 두 면 자르기"); self.trim.setChecked(True)
        self.pmode = QComboBox(); self.pmode.addItems(POINT_MODES)
        self.px, self.py, self.pz = (QDoubleSpinBox() for _ in range(3))
        for w in (self.px, self.py, self.pz):
            w.setRange(-10000, 10000); w.setDecimals(3)
        self.ratio = QDoubleSpinBox(); self.ratio.setRange(0, 1); self.ratio.setDecimals(3); self.ratio.setSingleStep(0.05); self.ratio.setValue(0.5)
        self.lmode = QComboBox(); self.lmode.addItems(LINE_MODES)
        self.llen = QDoubleSpinBox(); self.llen.setRange(-10000, 10000); self.llen.setValue(20.0)
        self.plmode = QComboBox(); self.plmode.addItems(PLANE_MODES)
        self.pld = QDoubleSpinBox(); self.pld.setRange(-10000, 10000); self.pld.setValue(10.0)
        self.angle = QDoubleSpinBox(); self.angle.setRange(-360, 360); self.angle.setValue(30.0)
        self.psize = QDoubleSpinBox(); self.psize.setRange(1, 10000); self.psize.setValue(60.0)
        self.closed = QCheckBox("닫힌 곡선")
        self.pitch = QDoubleSpinBox(); self.pitch.setRange(0.01, 10000); self.pitch.setValue(5.0)
        self.height = QDoubleSpinBox(); self.height.setRange(0.01, 10000); self.height.setValue(20.0)
        self.hrad = QDoubleSpinBox(); self.hrad.setRange(0.01, 10000); self.hrad.setValue(10.0)
        self.left = QCheckBox("왼나사")
        self.prdir = QComboBox(); self.prdir.addItems(list(PROJ_DIRS))
        self.swprof = QDoubleSpinBox(); self.swprof.setDecimals(0); self.swprof.setRange(1, 50); self.swprof.setValue(1)
        self.swmode = QComboBox(); self.swmode.addItems(["길잡이 따라", "고정 방향"])
        self.swfix = QComboBox(); self.swfix.addItems(["Z", "X", "Y"])
        self.swspine = QCheckBox("마지막 고른 선 = 등뼈 선")
        self.msn = QDoubleSpinBox(); self.msn.setDecimals(0); self.msn.setRange(0, 50); self.msn.setValue(0)
        self.msn.setToolTip("0 = 고른 선이 모두 단면(길잡이 없음). 3 이면 처음 3개가 단면, 그 뒤는 길잡이")
        self.xmode = QComboBox(); self.xmode.addItems(["좌표 dx · dy · dz", "고른 선 방향"])
        self.xdx, self.xdy, self.xdz = (QDoubleSpinBox() for _ in range(3))
        for w in (self.xdx, self.xdy, self.xdz):
            w.setRange(-100000, 100000); w.setDecimals(3)
        self.xdx.setValue(50.0)
        self.xdist = QDoubleSpinBox(); self.xdist.setRange(-100000, 100000); self.xdist.setValue(10.0)
        self.xaxis = QComboBox(); self.xaxis.addItems(["Z", "X", "Y", "고른 선"])
        self.xangle = QDoubleSpinBox(); self.xangle.setRange(-360, 360); self.xangle.setValue(90.0)
        self.xplane = QComboBox(); self.xplane.addItems(list(PLANES) + ["고른 평면"])
        self.xfactor = QDoubleSpinBox(); self.xfactor.setRange(0.001, 1000); self.xfactor.setDecimals(3); self.xfactor.setValue(1.5)
        F = [("cont", "채우기 이음", self.cont), ("tension", "잇기 당김", self.tension), ("dir", "돌출 방향", self.dir), ("length", "길이 mm", self.length),
             ("radius", "필렛 R", self.radius), ("var_r", "", self.var_r), ("radius_end", "끝 R", self.radius_end), ("trim", "", self.trim),
             ("offd", "띄우기 mm", self.offd), ("tol", "붙이기 틈 mm", self.tol),
             ("pmode", "점 종류", self.pmode), ("px", "x", self.px), ("py", "y", self.py), ("pz", "z", self.pz), ("ratio", "비율 0~1", self.ratio),
             ("lmode", "선 종류", self.lmode), ("llen", "선 길이 mm", self.llen),
             ("plmode", "평면 종류", self.plmode), ("pld", "띄움 mm", self.pld), ("angle", "각도 °", self.angle), ("psize", "평면 크기 mm", self.psize),
             ("closed", "", self.closed), ("pitch", "피치 mm", self.pitch), ("height", "높이 mm", self.height), ("hrad", "반지름 mm", self.hrad), ("left", "", self.left),
             ("prdir", "투영 방향", self.prdir),
             ("swprof", "단면 모서리 수", self.swprof), ("swmode", "단면 돌림", self.swmode), ("swfix", "고정 방향", self.swfix), ("swspine", "", self.swspine),
             ("msn", "단면 수(0=모두)", self.msn),
             ("xmode", "옮길 방향", self.xmode), ("xdx", "dx mm", self.xdx), ("xdy", "dy mm", self.xdy), ("xdz", "dz mm", self.xdz), ("xdist", "거리 mm", self.xdist),
             ("xaxis", "돌림 축", self.xaxis), ("xangle", "각도 °", self.xangle), ("xplane", "대칭 평면", self.xplane), ("xfactor", "배율", self.xfactor)]
        self.rows = {}
        box = QWidget(); bl = QVBoxLayout(box); bl.setContentsMargins(6, 4, 6, 4); bl.setSpacing(2)
        box.setStyleSheet("QWidget#gsd_input{background:#f3f7fb; border:1px solid #c9d6e2; border-radius:4px;}"); box.setObjectName("gsd_input")
        self.in_title = QLabel(""); self.in_title.setStyleSheet("font-weight:bold;"); bl.addWidget(self.in_title)
        self.in_hint = QLabel(""); self.in_hint.setWordWrap(True); self.in_hint.setStyleSheet("color:#4a6572;"); bl.addWidget(self.in_hint)
        for key, lab, w in F:
            r = QWidget(); h = QHBoxLayout(r); h.setContentsMargins(0, 0, 0, 0)
            if lab:
                q = QLabel(lab); q.setMinimumWidth(80); h.addWidget(q)
            h.addWidget(w, 1); bl.addWidget(r); self.rows[key] = r
        self.apply_btn = QPushButton("적용 ▶"); self.apply_btn.setToolTip("고른 것과 위 값으로 만들기")
        self.apply_btn.clicked.connect(lambda: self.do(self.cur) if self.cur else None); bl.addWidget(self.apply_btn)
        self.input_box = box
        for w in (self.pmode, self.lmode, self.plmode, self.swmode, self.xmode):
            w.currentIndexChanged.connect(lambda *_: self._show_fields())
        self.var_r.toggled.connect(lambda *_: self._show_fields())
        # 단추 묶음
        self._group(lay, "make", "만들기", [(k, _label(k)) for k in G_MAKE], True)
        self._group(lay, "wire", "선 · 점 · 평면", [(k, _label(k)) for k in WIRE_OPS], True)
        self._group(lay, "edit", "고치기", [(k, _label(k)) for k in G_EDIT], True)
        self._group(lay, "xf", "옮기기 · 돌리기 · 대칭 · 크기", [(k, _label(k)) for k in XF_OPS], False)
        # 다중 단면 도구(카티아 Multi-sections 의 Coupling) — [적용 ▶] 전에 정한다
        self.couplings = []
        body = self._group(lay, "mstools", "다중 단면 도구", [], False)
        for i, (t, fn, tip) in enumerate((("단면 맞춤점", self.add_coupling, "단면마다 한 자리씩 누르세요(Ctrl) → 그 점끼리 이어진다"),
                                          ("꼬임 · 접힘 보기", self.ms_preview, "고른 단면(+길잡이)으로 짝 선을 미리 그린다 — 꼬이거나 접힌 틈은 빨강"),
                                          ("맞춤점 지우기", self.clear_couplings, "단면 맞춤점 · 미리 보기를 지운다"))):
            b = QPushButton(t); b.setToolTip(tip); b.clicked.connect(fn); body.layout().addWidget(b, i // 2, i % 2); self.btn[t] = b
        self.ms_info = QLabel("단면 맞춤점 0개"); body.layout().addWidget(self.ms_info, 2, 0, 1, 2)
        # 잇기 도구(카티아 Blend 의 Coupling · Spine) — [잇기]를 누르기 전에 정한다
        self.matches, self.spine = [], None
        body = self._group(lay, "blendtools", "잇기 도구", [], False)
        g = body.layout()
        for i, (t, fn, tip) in enumerate((("맞춤점 더하기", self.add_match, "경계 A 의 자리를 누르고 Ctrl+누르기로 경계 B 의 짝 자리 → 그 점끼리 이어진다"),
                                          ("등뼈 선", self.set_spine, "모서리 하나를 고르고 누르면, 그 선에 수직인 단면으로 잇는다"),
                                          ("꼬임 보기", self.preview, "고른 두 경계의 잇기 단면선을 미리 그린다 — 엇갈리면 빨강"),
                                          ("잇기 도구 지우기", self.clear_blend_tools, "맞춤점 · 등뼈 선 · 미리 보기를 지운다"))):
            b = QPushButton(t); b.setToolTip(tip); b.clicked.connect(fn); g.addWidget(b, i // 2, i % 2); self.btn[t] = b
        self.blend_info = QLabel("잇기 도구: 맞춤점 0쌍 · 등뼈 선 없음"); g.addWidget(self.blend_info, 2, 0, 1, 2)
        body = self._group(lay, "view", "보기 · 분석", [], False)
        for i, (t, fn, tip) in enumerate((("줄무늬", lambda: zebra(app), "반사 줄무늬 — 끊기면 틈, 꺾이면 접선 끊김"), ("곡률 색", lambda: curvature(app), "평균 곡률 색"),
                                          ("색 지우기", lambda: (clear_analysis(app), app.refresh_view()), "줄무늬 · 곡률 색 · 곡률 빗 · 이음선 색을 지운다"),
                                          ("곡률 빗", lambda: comb(app), "고른 곡선(모서리)에 곡률 가시 — 끝 선이 튀면 곡률이 끊긴 자리"),
                                          ("이음 검사", lambda: seam(app), "고른 두 면의 이음선을 따라 틈 · 꺾임 · 곡률 차이를 색으로"))):
            b = QPushButton(t); b.setToolTip(tip); b.clicked.connect(fn); body.layout().addWidget(b, i // 3, i % 3); self.btn[t] = b
        self.seam_by = QComboBox(); self.seam_by.addItems(list(SEAM_BY)); self.seam_by.setToolTip("이음선 색 기준 — 등급: 초록 G2 · 노랑 G1/살짝 틈 · 빨강 꺾임/틈")
        body.layout().addWidget(QLabel("이음선 색"), 1, 2); body.layout().addWidget(self.seam_by, 2, 0, 1, 3)
        lay.addWidget(box)
        lay.addWidget(QLabel("곡면 세트(왼쪽 설계 트리 「곡면 묶음」과 같음 · 두 번 누르기: 값 고치기)"))
        self.list = QListWidget(); self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu); lay.addWidget(self.list, 1)
        self.list.itemDoubleClicked.connect(lambda it: self.edit(it.data(Qt.UserRole)))
        self.report = QLabel(""); self.report.setWordWrap(True); lay.addWidget(self.report)
        self.arm(None)

    # ── 묶음 · 입력 칸 ──
    def _group(self, lay, key, title, items, open_):
        head = QToolButton(); head.setText(f"{title}" + (f"  ({len(items)})" if items else "")); head.setCheckable(True); head.setChecked(open_)
        head.setToolButtonStyle(Qt.ToolButtonTextBesideIcon); head.setArrowType(Qt.DownArrow if open_ else Qt.RightArrow)
        head.setStyleSheet("QToolButton{border:none; font-weight:bold; color:#22313f; padding:2px;}"); head.setSizePolicy(head.sizePolicy().horizontalPolicy(), head.sizePolicy().verticalPolicy())
        body = QWidget(); g = QGridLayout(body); g.setContentsMargins(8, 0, 0, 2); g.setSpacing(3)
        for i, (k, t) in enumerate(items):
            b = QPushButton(t); b.setToolTip(TIPS.get(k, "")); b.clicked.connect(lambda _=False, kk=k: self.press(kk))
            g.addWidget(b, i // 3, i % 3); self.btn[k] = b
        body.setVisible(open_)
        head.toggled.connect(lambda on, b_=body, h=head: (b_.setVisible(on), h.setArrowType(Qt.DownArrow if on else Qt.RightArrow)))
        lay.addWidget(head); lay.addWidget(body); self.groups[key] = (head, body)
        return body

    def open_group(self, key, on=True):
        self.groups[key][0].setChecked(on)

    def _fields_for(self, k):
        f = {"fill": ["cont"], "blend": ["tension"], "extend": ["length"], "extrude": ["dir", "length"],
             "fillet2": ["radius", "var_r"] + (["radius_end"] if self.var_r.isChecked() else []) + ["trim"],
             "offset": ["offd"], "join": ["tol"], "solid": ["tol"], "spline": ["closed"], "helix": ["pitch", "height", "hrad", "left"],
             "project": ["prdir"], "multisec": ["msn"],
             "translate": ["xmode"] + (["xdist"] if self.xmode.currentIndex() == 1 else ["xdx", "xdy", "xdz"]),
             "rotate": ["xaxis", "xangle"], "symmetry": ["xplane"], "scale": ["xfactor"], "sweep": ["swprof", "swmode"] + (["swfix"] if self.swmode.currentIndex() == 1 else []) + ["swspine"]}.get(k, [])
        if k == "point":
            f = ["pmode"] + {0: ["px", "py", "pz"], 1: ["ratio"]}.get(self.pmode.currentIndex(), [])
        if k == "line":
            f = ["lmode"] + ([] if self.lmode.currentIndex() == 0 else ["llen"])
        if k == "plane":
            f = ["plmode"] + {0: [], 1: ["pld"], 2: ["angle"]}[self.plmode.currentIndex()] + ["psize"]
        return f

    def _show_fields(self):
        want = set(self._fields_for(self.cur)) if self.cur else set()
        for key, r in self.rows.items():
            r.setVisible(key in want)
        self.apply_btn.setVisible(bool(self.cur) and self.cur != "import")

    def visible_fields(self):
        """지금 보이는 입력 칸 이름(시험 · 도움말용)."""
        return [k for k, r in self.rows.items() if not r.isHidden()]

    def arm(self, k):
        """단추 고름 — 그 단추의 입력 칸과 고를 것 안내만 보인다."""
        self.cur = k
        for kk, b in self.btn.items():
            if kk in OPS or kk == "solid":
                b.setStyleSheet("QPushButton{border:2px solid #1f6fb2; background:#dcebf8; font-weight:bold;}" if kk == k else "")
        if k is None:
            self.in_title.setText("입력"); self.in_hint.setText("위 단추를 고르면 필요한 입력 칸만 여기에 보입니다")
        else:
            self.in_title.setText(f"입력 — {_label(k)}"); self.in_hint.setText(TIPS.get(k, ""))
            if k == "blend":
                self.open_group("blendtools", True)
            if k == "multisec":
                self.open_group("mstools", True)
            for gk, items in (("make", G_MAKE), ("wire", WIRE_OPS), ("edit", G_EDIT), ("xf", XF_OPS)):
                if k in items:
                    self.open_group(gk, True)
        self._show_fields()

    def press(self, k):
        """단추 누르기: 입력 칸을 그 단추 것으로 바꾸고, 이미 알맞게 골라 두었으면 바로 만든다(아니면 무엇을 고를지 알림)."""
        self.arm(k)
        if k in ARM_ONLY:   # 종류 · 값을 먼저 정해야 하는 단추 — 칸만 펼치고 [적용 ▶] 을 기다린다(옛 종류로 바로 만들지 않게)
            self.report.setStyleSheet("color:#4a6572;"); self.report.setText(f"{_label(k)}: 종류 · 값을 정하고 고른 뒤 [적용 ▶]")
            return None
        self._quiet = True
        try:
            return self.do(k)
        finally:
            self._quiet = False

    # ── 값 고치기(만든 뒤) — 바꾸면 이 작업을 참조한 뒤 작업이 모두 다시 계산된다 ──
    def edit(self, sid, values=None):
        o = next((o for o in _gsd(self.app) if o["id"] == sid), None)
        if o is None:
            return None
        prm = o.setdefault("params", {})
        if values is None:
            from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox
            dlg = QDialog(self); dlg.setWindowTitle(f"값 고치기 — {o['name']}"); fl = QFormLayout(dlg); ws = {}
            for k, v in prm.items():
                if isinstance(v, bool):
                    w = QCheckBox(); w.setChecked(v)
                elif isinstance(v, (int, float)):
                    w = QDoubleSpinBox(); w.setRange(-100000, 100000); w.setDecimals(3); w.setValue(float(v))
                elif k == "dir" and o["op"] == "project":
                    w = QComboBox(); w.addItems(list(PROJ_DIRS)); w.setCurrentText(v)
                elif k == "axis" and o["op"] == "rotate":
                    w = QComboBox(); w.addItems(list(AXES)); w.setCurrentText(v)
                elif k == "plane" and o["op"] == "symmetry":
                    w = QComboBox(); w.addItems(list(PLANES)); w.setCurrentText(v)
                else:
                    continue
                fl.addRow(k, w); ws[k] = w
            if not ws:
                self.report.setText(f"{o['name']}: 고칠 숫자 값이 없습니다(입력을 바꾸려면 지우고 다시 만드세요)"); return None
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fl.addRow(bb)
            if dlg.exec() != QDialog.Accepted:
                return None
            values = {k: (w.isChecked() if isinstance(w, QCheckBox) else w.currentText() if isinstance(w, QComboBox) else w.value()) for k, w in ws.items()}
        self.app.push_undo(); prm.update(values)
        self.app.refresh_view(); self.sync()
        s, msg = self.app.gsd_built.get(sid, (None, "?"))
        users = [x["name"] for x in _gsd(self.app) if any(r.get("id") == sid for r in x["inputs"])]
        self.report.setStyleSheet("" if s is not None else "color:#c0392b; font-weight:bold;")
        self.report.setText(f"{o['name']} 고침: {msg}" + (f" — 따라 바뀜: {', '.join(users)}" if users else ""))
        return o

    # ── 잇기 도구 ──
    def _info(self):
        sp = _ref_label(self.app, self.spine) if self.spine else "없음"
        self.blend_info.setText(f"잇기 도구: 맞춤점 {len(self.matches)}쌍 · 등뼈 선 {sp}")

    def add_match(self):
        E = [r for r in selection(self.app) if r["kind"] == "edge"]
        if not self._need([], len(E) == 2 and all(r.get("pos") for r in E), "맞춤점: 경계 A 의 자리를 누르고, Ctrl+누르기로 경계 B 의 짝 자리를 누르세요"):
            return None
        self.matches.append([list(E[0]["pos"]), list(E[1]["pos"])]); self._info()
        self.report.setStyleSheet("")
        self.report.setText(f"맞춤점 {len(self.matches)}쌍 — A {tuple(round(v, 1) for v in E[0]['pos'])} ↔ B {tuple(round(v, 1) for v in E[1]['pos'])}")
        return self.matches[-1]

    def set_spine(self):
        E = [r for r in selection(self.app) if r["kind"] == "edge"]
        if not self._need([], len(E) == 1, "등뼈 선: 모서리 하나를 고르세요"):
            return None
        self.spine = {q: E[0][q] for q in E[0] if q != "pos"}; self._info()
        self.report.setStyleSheet(""); self.report.setText("등뼈 선을 정했습니다 — 이제 이을 두 경계를 고르고 [잇기]")
        self.app.gsd_sel = []; self.app.sel_items = []; self.app._clear_highlight(); self.app.rw.Render()
        return self.spine

    def _ms_inputs(self, sel=None):
        E = [r for r in (sel if sel is not None else selection(self.app)) if r["kind"] == "edge"]
        k = int(self.msn.value()) or len(E)
        return E, k

    def add_coupling(self):
        E = [r for r in selection(self.app) if r["kind"] == "edge" and r.get("pos")]
        if not self._need([], len(E) >= 2, "단면 맞춤점: 단면마다 한 자리씩 누르세요(Ctrl, 단면 차례대로)"):
            return None
        self.couplings.append([list(r["pos"]) for r in E])
        self.ms_info.setText(f"단면 맞춤점 {len(self.couplings)}개")
        self.report.setStyleSheet(""); self.report.setText(f"맞춤점 {len(self.couplings)} — 단면 {len(E)}곳을 잇습니다. 이제 단면(+길잡이)을 고르고 [적용 ▶]")
        self.app.gsd_sel = []; self.app.sel_items = []; self.app.gsd_seq = {}; self.app._clear_highlight(); self.app.rw.Render()
        return self.couplings[-1]

    def clear_couplings(self):
        self.couplings = []; self.ms_info.setText("단면 맞춤점 0개"); clear_preview(self.app); self.app.rw.Render()

    def ms_preview(self):
        E, k = self._ms_inputs()
        if not self._need([], len(E) >= 2 and k >= 2, "꼬임 · 접힘 보기: 단면을 차례대로 두 개 이상 고르세요(Ctrl)"):
            return None
        try:
            secs = [resolve(self.app, r)[0] for r in E[:k]]
            gds = [G.tangent_chain(*(lambda e, w: (e, w.Edges()))(*resolve(self.app, r))) for r in E[k:]]
            f, rp = G.multisection(secs, gds, [[tuple(q) for q in c] for c in self.couplings])
        except Exception as e:
            self.report.setStyleSheet("color:#c0392b; font-weight:bold;"); self.report.setText(f"⚠ {e}"); return None
        S = rp["pts"]; step = max(1, len(S[0]) // 24); PA, PB, bad = [], [], []
        for g in range(len(S) - 1):
            for j in range(0, len(S[0]), step):
                if g in rp["twist"] or g in rp["fold"]:
                    bad.append(len(PA))
                PA.append(S[g][j]); PB.append(S[g + 1][j])
        draw_sections(self.app, np.array(PA), np.array(PB), bad)
        t, lvl = G.ms_text(rp)
        self.report.setText(t + (" — 빨강 틈은 맞춤점으로 짝을 바로잡으세요" if lvl == "bad" else ""))
        self.report.setStyleSheet({"ok": "color:#1e7d32;", "warn": "color:#b26a00;", "bad": "color:#c0392b; font-weight:bold;"}[lvl])
        self.last_ms = rp
        return rp

    def clear_blend_tools(self):
        self.matches, self.spine = [], None; self._info(); clear_preview(self.app); self.app.rw.Render()

    def preview(self):
        E = [r for r in selection(self.app) if r["kind"] == "edge"]
        if not self._need([], len(E) == 2, "꼬임 보기: 이을 두 경계 모서리를 고르세요"):
            return None
        (ea, _), (eb, _) = resolve(self.app, E[0]), resolve(self.app, E[1])
        sp = resolve(self.app, self.spine)[0] if self.spine else None
        try:
            PA, TA, PB, TB = G.blend_sections(ea, eb, 41, [tuple(map(tuple, m)) for m in self.matches], sp)   # 잇기와 같은 단면 수
        except RuntimeError as e:
            self.report.setText(f"⚠ {e}"); return None
        tw = G.twist_check(PA, PB)
        fold = []
        fa, fb = edge_owner(self.app, E[0]), edge_owner(self.app, E[1])
        if fa is not None and fb is not None:   # 단면 사이에서 면이 말려 접히는지는 면을 만들어 봐야 안다
            try:
                _, rp = G.blend(fa, ea, fb, eb, tension=self.tension.value(), n=41, matches=[tuple(map(tuple, m)) for m in self.matches], spine=sp)
                fold = rp.get("fold_at", [])
            except Exception:
                fold = []
        bad = sorted(set(tw) | set(fold))
        draw_sections(self.app, PA, PB, bad)
        self.report.setText(f"단면선 {len(PA)}개 · 꼬임 {len(tw)}곳 · 접힘 {len(fold)}곳"
                            + (" — 빨강 자리를 맞춤점이나 등뼈 선으로 바로잡으세요" if bad else " — 꼬임 · 접힘 없음"))
        self.report.setStyleSheet("color:#c0392b; font-weight:bold;" if bad else "color:#1e7d32;")
        self.last_preview = {"twist": tw, "fold": fold, "n": len(PA)}
        return bad

    def sync(self):
        self.list.clear()
        for o in _gsd(self.app):
            s, msg = self.app.gsd_built.get(o["id"], (None, ""))
            tag = " (숨김)" if o["id"] in self.app.gsd_hidden or o.get("hidden") else ""
            it = QListWidgetItem(f"{o['name']}{tag} — {msg}")
            it.setData(Qt.UserRole, o["id"]); it.setToolTip("입력: " + (", ".join(_ref_label(self.app, r) for r in o["inputs"]) or "없음"))
            lvl = getattr(self.app, "gsd_level", {}).get(o["id"], "ok")
            if lvl == "off":
                it.setForeground(QColor("#9e9e9e"))
            elif s is None or lvl == "bad":
                it.setForeground(Qt.red)
            elif lvl == "warn":
                it.setForeground(QColor("#b26a00"))
            self.list.addItem(it)
        tree_fill(self.app)

    def _menu(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            return
        gsd_menu(self.app, it.data(Qt.UserRole)).exec(self.list.mapToGlobal(pos))

    def rollback(self, sid):
        """여기까지 보기(sid 까지만 만들고 뒤는 회색) · None 이면 끝까지 보기."""
        if sid is None:
            self.app.doc.pop("gsd_rollback", None)
        else:
            self.app.doc["gsd_rollback"] = sid
        self.app.refresh_view(); self.sync()
        self.app.statusBar().showMessage("여기까지 보기 — 회색 작업은 아직 안 만든 것, 새 작업은 이 자리 뒤에 들어갑니다(오른쪽 단추 → 끝까지 보기)" if sid else "끝까지 보기")

    def show_all(self):
        self.app.push_undo()
        for o in _gsd(self.app):
            o.pop("hidden", None)
        self.app.refresh_view(); self.sync()

    def rename(self, sid, name=None):
        o = next(o for o in _gsd(self.app) if o["id"] == sid)
        if name is None:
            from PySide6.QtWidgets import QInputDialog
            name, ok = QInputDialog.getText(self.app, "이름 바꾸기", "새 이름", text=o["name"])
            if not ok:
                return None
        if name:
            self.app.push_undo(); o["name"] = name; self.app.refresh_view(); self.sync()
        return o

    def move(self, sid, step):
        """위 · 아래로 옮기기 — 참조 순서(쓰는 작업은 쓰이는 작업 뒤)를 어기면 옮기지 않는다."""
        L = _gsd(self.app); i = next(k for k, o in enumerate(L) if o["id"] == sid); j = i + step
        if j < 0 or j >= len(L):
            return False
        a, b = (L[i], L[j]) if step < 0 else (L[j], L[i])   # a 가 위로 올라가려는 것, b 는 지금 a 바로 위
        if any(r.get("id") == b["id"] for r in a["inputs"]):
            _say(self.app, f"옮기지 못함 — 「{a['name']}」 은 「{b['name']}」 을 쓰므로 그 뒤에 있어야 합니다", "warn"); return False
        self.app.push_undo(); L[i], L[j] = L[j], L[i]
        self.app.refresh_view(); self.sync(); return True

    def toggle(self, sid):
        o = next(o for o in _gsd(self.app) if o["id"] == sid)
        self.app.push_undo(); o["hidden"] = not o.get("hidden"); self.app.refresh_view(); self.sync()

    def delete(self, sid):
        users = [o["name"] for o in _gsd(self.app) if any(r.get("id") == sid for r in o["inputs"])]
        if users and not getattr(self.app, "testing", False):
            if QMessageBox.question(self, "휴티아", f"이 곡면을 쓰는 작업({', '.join(users)})이 오류가 됩니다. 지울까요?") != QMessageBox.Yes:
                return
        self.app.push_undo(); self.app.doc["gsd"] = [o for o in _gsd(self.app) if o["id"] != sid]
        if self.app.doc.get("gsd_rollback") == sid:
            self.app.doc.pop("gsd_rollback", None)
        self.app.refresh_view(); self.sync()

    def _need(self, sel, cond, msg):
        if not cond:
            if not self._quiet and not getattr(self.app, "testing", False):
                QMessageBox.information(self.app, "휴티아", msg)
            self.report.setText("⚠ " + msg + (" — 고른 뒤 [적용 ▶]" if self._quiet else ""))
            self.report.setStyleSheet("color:#b26a00;")
            return False
        return True

    def _wire(self, op, sel):
        app = self.app
        E = [r for r in sel if r["kind"] == "edge"]; Fc = [r for r in sel if r["kind"] == "face"]; V = [r for r in sel if r["kind"] == "vertex"]
        if op == "point":
            m = self.pmode.currentIndex()
            if m == 0:
                return add_op(app, "point", [], {"mode": "xyz", "x": self.px.value(), "y": self.py.value(), "z": self.pz.value()})
            if m == 1 and self._need(sel, len(E) == 1, "곡선 위 점: 모서리 하나를 고르세요 — 자리는 「비율」"):
                return add_op(app, "point", E, {"mode": "curve", "ratio": self.ratio.value()})
            if m == 2 and self._need(sel, len(E) == 1 and bool(E[0].get("pos")), "곡선 위 점: 모서리 위 자리를 누르세요"):
                return add_op(app, "point", E, {"mode": "curve", "at": list(E[0]["pos"])})
            if m == 3 and self._need(sel, len(Fc) == 1 and bool(Fc[0].get("pos")), "면 위 점: 면의 한 자리를 누르세요"):
                return add_op(app, "point", Fc, {"mode": "surface", "at": list(Fc[0]["pos"])})
            return None
        if op == "line":
            m = self.lmode.currentIndex()
            if m == 0 and self._need(sel, len(V) == 2, "두 점 선: 점 두 개를 고르세요(위 [점] 고르기, Ctrl)"):
                return add_op(app, "line", V, {"mode": "2pt"})
            if m == 1 and self._need(sel, len(E) == 1 and bool(E[0].get("pos")), "접선: 곡선 위 한 자리를 누르세요"):
                return add_op(app, "line", E, {"mode": "tangent", "at": list(E[0]["pos"]), "length": self.llen.value()})
            if m == 2 and self._need(sel, len(Fc) == 1 and bool(Fc[0].get("pos")), "법선: 면 위 한 자리를 누르세요"):
                return add_op(app, "line", Fc, {"mode": "normal", "at": list(Fc[0]["pos"]), "length": self.llen.value()})
            return None
        if op == "plane":
            m = self.plmode.currentIndex(); size = self.psize.value()
            if m == 0 and self._need(sel, len(V) == 3, "세 점 평면: 점 세 개를 고르세요"):
                return add_op(app, "plane", V, {"mode": "3pt", "size": size})
            if m == 1 and self._need(sel, len(Fc) == 1, "띄운 평면: 평평한 면(또는 만든 평면) 하나를 고르세요"):
                return add_op(app, "plane", Fc, {"mode": "offset", "d": self.pld.value(), "size": size})
            if m == 2 and self._need(sel, len(Fc) == 1 and len(E) == 1, "각도 평면: 평면 하나 + 축이 될 곧은 모서리 하나를 고르세요"):
                return add_op(app, "plane", Fc + E, {"mode": "angle", "angle": self.angle.value(), "size": size})
            return None
        if op == "spline":
            if self._need(sel, len(V) >= 2, "3D 스플라인: 지나갈 점을 두 개 이상 차례로 고르세요(Ctrl)"):
                return add_op(app, "spline", V, {"closed": self.closed.isChecked()})
            return None
        if op == "helix":
            return add_op(app, "helix", E[:1] + V[:1], {"pitch": self.pitch.value(), "height": self.height.value(), "radius": self.hrad.value(), "left": self.left.isChecked()})
        if op == "project":
            if self._need(sel, len(E) >= 1 and len(Fc) == 1, "투영: 곡선(모서리) 하나 이상과 받을 면 하나를 고르세요(Ctrl)"):
                return add_op(app, "project", E + Fc, {"dir": self.prdir.currentText()})
            return None
        if op == "intersect":
            if self._need(sel, len(Fc) == 2, "교차선: 만나는 면 두 개를 고르세요(Ctrl)"):
                return add_op(app, "intersect", Fc, {})
            return None

    def _xf(self, op, sel):
        app = self.app
        E = [r for r in sel if r["kind"] == "edge"]; Fc = [r for r in sel if r["kind"] == "face"]; Vx = [r for r in sel if r["kind"] == "vertex"]
        objs = [r for r in sel if r["kind"] in ("face", "edge")]
        if op == "translate":
            if self.xmode.currentIndex() == 1:
                if self._need(sel, len(objs) >= 2 and objs[-1]["kind"] == "edge", "옮기기(선 방향): 옮길 것을 고르고 마지막에 방향이 될 곧은 선을 Ctrl+누르기"):
                    return add_op(app, "translate", objs, {"n_obj": len(objs) - 1, "dist": self.xdist.value()})
                return None
            if self._need(sel, len(objs) >= 1, "옮기기: 옮길 곡면 · 선을 고르세요"):
                return add_op(app, "translate", objs, {"n_obj": len(objs), "dx": self.xdx.value(), "dy": self.xdy.value(), "dz": self.xdz.value()})
            return None
        if op == "rotate":
            if self.xaxis.currentText() == "고른 선":
                if self._need(sel, len(objs) >= 2 and objs[-1]["kind"] == "edge", "돌리기(고른 선 축): 돌릴 것을 고르고 마지막에 축이 될 곧은 선을 Ctrl+누르기"):
                    return add_op(app, "rotate", objs, {"n_obj": len(objs) - 1, "angle": self.xangle.value()})
                return None
            if self._need(sel, len(objs) >= 1, "돌리기: 돌릴 곡면 · 선을 고르세요"):
                return add_op(app, "rotate", objs, {"n_obj": len(objs), "axis": self.xaxis.currentText(), "angle": self.xangle.value()})
            return None
        if op == "symmetry":
            if self.xplane.currentText() == "고른 평면":
                if self._need(sel, len(objs) >= 2 and objs[-1]["kind"] == "face", "대칭(고른 평면): 대칭할 것을 고르고 마지막에 평평한 면을 Ctrl+누르기"):
                    return add_op(app, "symmetry", objs, {"n_obj": len(objs) - 1})
                return None
            if self._need(sel, len(objs) >= 1, "대칭: 대칭할 곡면 · 선을 고르세요"):
                return add_op(app, "symmetry", objs, {"n_obj": len(objs), "plane": self.xplane.currentText()})
            return None
        if self._need(sel, len(objs) >= 1, "크기: 크기를 바꿀 곡면 · 선을 고르세요(점 하나를 더 고르면 그 점이 중심)"):
            return add_op(app, "scale", objs + Vx[:1], {"n_obj": len(objs), "factor": self.xfactor.value()})
        return None

    def do(self, op):
        app = self.app; sel = selection(app)
        E = [r for r in sel if r["kind"] == "edge"]; F = [r for r in sel if r["kind"] == "face"]
        if self.cur != op:
            self.arm(op)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if op in WIRE_OPS:
                return self._wire(op, sel)
            if op in XF_OPS:
                return self._xf(op, sel)
            if op == "multisec":
                E, k = self._ms_inputs(sel)
                if self._need(sel, len(E) >= 2 and 2 <= k <= len(E),
                              f"다중 단면: 단면을 놓인 차례대로 두 개 이상 고르세요(Ctrl) — 그 뒤 길잡이(지금 {len(E)}개, 단면 수 {k})"):
                    prm = {"n_sec": k}
                    if self.couplings:
                        prm["couplings"] = [list(c) for c in self.couplings]
                    o = add_op(app, "multisec", E, prm)
                    self.couplings = []; self.ms_info.setText("단면 맞춤점 0개"); clear_preview(app)
                    return o
                return None
            if op == "import":
                from PySide6.QtWidgets import QFileDialog
                path, _ = QFileDialog.getOpenFileName(app, "곡면 넣기(STEP)", "", "STEP (*.step *.stp)")
                if path:
                    return add_op(app, "import", [], {"path": path})
                return None
            if op == "fill":
                if self._need(sel, len(E) >= 1, "채우기: 닫힌 경계를 이루는 모서리들을 Ctrl 로 모두 고르세요"):
                    return add_op(app, "fill", E, {"cont": self.cont.currentText()})
            elif op == "blend":
                if self._need(sel, len(E) == 2, "잇기: 모서리 두 개를 고르세요(각자 어느 면의 가장자리)"):
                    prm = {"tension": self.tension.value()}
                    if self.matches:
                        prm["matches"] = [list(m) for m in self.matches]
                    if self.spine:
                        prm["spine"] = dict(self.spine)
                    o = add_op(app, "blend", E, prm)
                    self.matches, self.spine = [], None; self._info(); clear_preview(app)
                    return o
            elif op == "fillet2":
                if self._need(sel, len(F) == 2, "면 이음 필렛: 곡면 두 장을 고르세요(Ctrl) — 반지름은 「필렛 R」"):
                    prm = {"R": self.radius.value(), "trim": self.trim.isChecked()}
                    if self.var_r.isChecked():
                        prm["R_end"] = self.radius_end.value()
                    return add_op(app, "fillet2", F, prm)
            elif op == "offset":
                if self._need(sel, len(F) >= 1, "곡면 띄우기: 띄울 면을 고르세요 — 거리는 「띄우기 mm」(음수 = 반대쪽)"):
                    return add_op(app, "offset", F, {"d": self.offd.value()})
            elif op == "split_edge":
                if self._need(sel, len(E) == 1 and bool(E[0].get("pos")), "경계 나누기: 나눌 모서리 위의 자리를 누르세요(그 점에서 두 토막)"):
                    return add_op(app, "split_edge", E, {"at": list(E[0]["pos"])})
            elif op == "extend":
                if self._need(sel, len(F) == 1, "늘이기: 면 하나와(선택) 늘일 쪽 가장자리 모서리 하나를 고르세요"):
                    return add_op(app, "extend", F + E[:1], {"length": abs(self.length.value()), "cont": 2})
            elif op == "sweep":
                k = int(self.swprof.value()); sp = self.swspine.isChecked(); ng = len(E) - k - (1 if sp else 0)
                if self._need(sel, len(E) >= k + 1 and 0 <= ng <= 2,
                              f"쓸기: 단면 모서리 {k}개 → 길잡이 1~2개{' → 등뼈 선' if sp else ''} 차례로 고르세요(Ctrl, 지금 {len(E)}개)"):
                    return add_op(app, "sweep", E, {"n_prof": k, "n_guides": ng, "spine": sp,
                                                    "mode": "fixed" if self.swmode.currentIndex() == 1 else "guide", "fixed": self.swfix.currentText()})
            elif op == "extrude":
                if self._need(sel, len(E) == 1, "돌출 곡면: 모서리 하나를 고르세요"):
                    return add_op(app, "extrude", E, {"dir": self.dir.currentText(), "length": self.length.value()})
            elif op == "split":
                if self._need(sel, len(F) == 2, "나누기: 나눌 면, 그다음 도구 면을 고르세요"):
                    return add_op(app, "split", F, {})
            elif op == "trim":
                if self._need(sel, len(F) == 2 and all(r["pos"] for r in F), "자르기: 두 면에서 각각 남길 쪽을 누르세요(Ctrl)"):
                    return add_op(app, "trim", F, {"keep_a": list(F[0]["pos"]), "keep_b": list(F[1]["pos"])})
            elif op in ("join", "solid"):
                ins = list(F)
                if self._need(sel, len(ins) >= 2 or (len(ins) == 1 and ins[0]["src"] == "gsd"), "붙이기: 면 · 곡면을 두 개 이상 고르세요"):
                    ins = expand_gsd(app, ins)
                    return add_op(app, "join", ins, {"tol": self.tol.value(), "solid": op == "solid"})
        except Exception as e:
            self.report.setText(f"⚠ {e}"); self.report.setStyleSheet("color:#c0392b; font-weight:bold;")
            if not getattr(app, "testing", False):
                QMessageBox.warning(app, "휴티아", str(e))
        finally:
            QApplication.restoreOverrideCursor()


def expand_gsd(app, refs):
    """곡면 세트에서 면 하나를 고르면 그 곡면(조각 모두)을 통째로 넣는다 — 붙이기는 보통 곡면 단위."""
    out = []
    for r in refs:
        if r["src"] == "gsd":
            s = app.gsd_built.get(r["id"], (None,))[0]
            n = len(s.Faces()) if s is not None else 1
            out += [{"src": "gsd", "id": r["id"], "kind": "face", "idx": i} for i in range(n) if {"src": "gsd", "id": r["id"], "kind": "face", "idx": i} not in out]
        elif r not in out:
            out.append(r)
    return out


def _no_elide(app):
    """오른쪽 겹친 패널 탭 이름이 「곡면 …」으로 잘리지 않게(탭 막대는 겹칠 때 새로 생기므로 그때마다)."""
    from PySide6.QtWidgets import QTabBar
    for tb in app.findChildren(QTabBar):
        if tb is not app.tabs.tabBar():
            tb.setElideMode(Qt.ElideNone); tb.setUsesScrollButtons(True); tb.setExpanding(False)


def show_panel(app):
    """오른쪽 「곡면 설계」 패널을 앞으로 · 3D 고르기를 면으로 · 목록 맞추기."""
    app.dock_gsd.show(); app.dock_gsd.raise_(); _no_elide(app)
    if getattr(app, "gsd_panel", None) is not None:
        app.gsd_panel.sync()
    if getattr(app, "dock_tree", None) is not None:
        app.dock_tree.show()
    app.statusBar().showMessage("곡면 설계: 3D 에서 면 · 모서리를 고른 뒤(Ctrl = 더하기) 위 단추나 오른쪽 패널 단추를 누르세요")


# ───────── 곡면 → 부품 잇기(작업대 사이) ─────────
# 부품 첫 작업 「곡면 입체」(gsd_body, params gsd=곡면 묶음 작업 id) — 부품 설계 탭에서 그 위에 두께 · 구멍 · 필렛을 잇는다.
# 문서 다시 만들기 차례: ① 곡면 입체를 안 쓰는 부품 ② 곡면 묶음 ③ 곡면 입체 부품. 곡면 묶음을 고치면 ②③ 이 다시 돌아 부품이 따라 바뀐다.
# 앱(hutia_app) · 모델(hutia_model) 파일은 고치지 않고 여기서 감싼다(M.FEATURES 에 한 줄 · M._tool · M.rebuild_doc).
GSD_FEAT = "gsd_body"
_LINK = {}   # id(doc) → app


def _uses_gsd(part):
    return any(f.get("type") == GSD_FEAT and not f.get("suppressed") for f in part.get("features", []))


def _gsd_sig(app):
    return json.dumps(_gsd(app), sort_keys=True, default=str) + str(app.doc.get("gsd_rollback"))


def _need_part_rebuild(app):
    if not any(_uses_gsd(p) for p in app.doc.get("parts", [])):
        return False
    return getattr(app, "_gsd_part_sig", None) != (id(app.doc), _gsd_sig(app))


def link_parts(app):
    import hutia_model as M
    if GSD_FEAT not in M.FEATURES:
        M.FEATURES[GSD_FEAT] = ("곡면 입체", {"gsd": ""}, True)
    if not getattr(M, "_gsd_linked", False):
        orig_tool, orig_doc = M._tool, M.rebuild_doc

        def _tool(f, p, ctx, solid):
            if f["type"] != GSD_FEAT:
                return orig_tool(f, p, ctx, solid)
            a = getattr(M, "_gsd_cur", None) or getattr(M, "_gsd_last", None)
            if a is None:
                raise RuntimeError("곡면 입체: 곡면 묶음을 아직 계산하지 않았습니다")
            o = next((o for o in _gsd(a) if o["id"] == p.get("gsd")), None)
            if o is None:
                raise RuntimeError(f"곡면 입체: 곡면 묶음에 「{p.get('gsd')}」 가 없습니다(지워졌나요?)")
            sh, msg = a.gsd_built.get(o["id"], (None, "아직 안 만듦"))
            if sh is None:
                raise RuntimeError(f"곡면 입체: 「{o['name']}」 를 만들지 못했습니다 — {msg}")
            sols = sh.Solids()
            if not sols:
                raise RuntimeError(f"곡면 입체: 「{o['name']}」 는 입체가 아닙니다 — 곡면 설계에서 [입체로]로 닫으세요")
            return cq.Workplane(obj=sols[0] if len(sols) == 1 else cq.Compound.makeCompound(sols))

        def rebuild_doc(doc):
            a = _LINK.get(id(doc))
            if a is None or a.doc is not doc or not any(_uses_gsd(p) for p in doc.get("parts", [])):
                return orig_doc(doc)
            # ① 곡면 입체 부품은 잠시 빼고(끄고) 만든다
            off = [(f, f.get("suppressed")) for p in doc["parts"] if _uses_gsd(p) for f in p["features"]]
            for f, _ in off:
                f["suppressed"] = True
            try:
                built, env, perrs, merrs = orig_doc(doc)
            finally:
                for f, v in off:
                    f["suppressed"] = v
            # ② 곡면 묶음(앞 부품 면을 참조한 곡면도)
            old = a.built; a.built = built
            try:
                rebuild(a)
            finally:
                a.built = old
            # ③ 곡면 입체 부품
            base = __import__("os").path.dirname(doc["_path"]) if doc.get("_path") else None
            M._gsd_cur = a
            try:
                for i, p in enumerate(doc["parts"]):
                    if _uses_gsd(p):
                        built[i] = M.rebuild(p, env=env, base_dir=base)
            finally:
                M._gsd_cur = None
            try:
                import hutia_assembly as A
                merrs = A.solve(doc, built, env)
            except ImportError:
                merrs = M.solve_mates(doc, built, env)
            except Exception:
                pass
            try:
                import hutia_plm as P
                P.after_rebuild(doc, built, env)
            except Exception:
                pass
            a._gsd_part_sig = (id(doc), _gsd_sig(a))
            # 곡면이 곡면 입체 부품을 참조하지 않으면 지금 계산을 그대로 쓴다(그리기에서 두 번 계산하지 않게)
            refs_gsd_part = any(r.get("src") == "part" and r.get("pi", -1) < len(doc["parts"]) and _uses_gsd(doc["parts"][r["pi"]])
                                for o in _gsd(a) for r in o["inputs"])
            if not refs_gsd_part:
                a._gsd_pending_key = tuple(id(b[0]) for b in built)
            return built, env, perrs, merrs
        M._tool, M.rebuild_doc = _tool, rebuild_doc
        M._gsd_linked = True
    _LINK[id(app.doc)] = app; M._gsd_last = app
    orig_new = getattr(app, "_gsd_orig_doc_hook", None)
    if orig_new is None:   # 새 문서 · 열기로 doc 가 바뀌면 다시 이어 둔다(rebuild_all 앞에서)
        orig_rb = app.rebuild_all

        def rebuild_all(reset=False):
            _LINK[id(app.doc)] = app
            return orig_rb(reset=reset)
        app.rebuild_all = rebuild_all; app._gsd_orig_doc_hook = True


def to_part(app, sid=None, name=None):
    """곡면 묶음의 입체(입체로 만든 것) → 부품. 빈 부품이 있으면 그 부품에, 없으면 새 부품으로. 부품 설계 탭으로 넘어간다."""
    import hutia_model as M
    if sid is None:
        ids = [r["id"] for r in selection(app) if r["src"] == "gsd"]
        sols = [o for o in _gsd(app) if (app.gsd_built.get(o["id"], (None,))[0] is not None and app.gsd_built[o["id"]][0].Solids())]
        sid = ids[-1] if ids else (sols[-1]["id"] if sols else None)
    o = next((o for o in _gsd(app) if o["id"] == sid), None)
    if o is None:
        _say(app, "부품으로: 곡면 묶음에서 입체로 만든 것을 고르세요", "warn"); return None
    sh = app.gsd_built.get(sid, (None,))[0]
    if sh is None or not sh.Solids():
        _say(app, f"부품으로: 「{o['name']}」 는 입체가 아닙니다 — [입체로]로 닫은 것을 고르세요", "warn"); return None
    app.push_undo()
    parts = app.doc["parts"]
    pi = next((i for i, p in enumerate(parts) if not p.get("features") and not p.get("external") and not p.get("sheet")), None)
    if pi is None:
        parts.append(M.new_part(name or f"{o['name']} 부품")); pi = len(parts) - 1
    elif name:
        parts[pi]["name"] = name
    f = M.new_feature(parts[pi], GSD_FEAT, gsd=sid); f["name"] = f"곡면 입체 ({o['name']})"
    app.cur_part = pi
    app.rebuild_all()
    if "wb_part" in app.wb_keys:
        app.tabs.setCurrentIndex(app.wb_keys.index("wb_part"))
    err = app.built[pi][1].get(f["id"]) if pi < len(app.built) else "?"
    _say(app, f"⚠ 부품으로: {err}" if err else f"「{parts[pi]['name']}」 에 곡면 입체를 넣었습니다 — 부품 설계에서 두께 · 구멍 · 필렛을 이어 하세요. 곡면을 고치면 따라 바뀝니다",
         "bad" if err else "ok")
    return pi


# ───────── 앱에 붙이기 ─────────
def install(app):
    """곡면 설계 작업대(탭 + 오른쪽 패널) · 보기 메뉴(줄무늬 · 곡률 색)를 앱에 붙인다. 두 번 불러도 한 번만."""
    if getattr(app, "gsd_panel", None) is not None:
        return app.gsd_panel
    app.gsd_built, app.gsd_hidden, app.gsd_sel, app.gsd_pos, app.gsd_pick = {}, set(), [], {}, {}
    orig_refresh, orig_pick = app.refresh_view, app.pick

    link_parts(app)

    def refresh_view(reset=False):
        if _need_part_rebuild(app):   # 곡면 묶음이 바뀌었고 그 곡면으로 만든 부품이 있으면 부품까지 다시(두께 · 구멍 · 필렛이 따라 바뀜)
            app.rebuild_all(); return
        orig_refresh(reset=reset)
        draw(app); app.rw.Render()
        if getattr(app, "gsd_panel", None):
            app.gsd_panel.sync()
    app.refresh_view = refresh_view
    app.pick = lambda x, y, add=False: pick(app, orig_pick, x, y, add)
    app._gsd_prev = []
    app.iren.AddObserver("MouseMoveEvent", lambda o, e: hover(app, *o.GetEventPosition()) if app.tabs.currentIndex() == getattr(app, "gsd_tab", -1) else None, 0.5)
    from PySide6.QtCore import QObject, QEvent

    class _AltWatch(QObject):   # 놓을 때 Alt 가 눌려 있었는지 — 앱의 고르기는 다음 틈에 불리므로 먼저 적어 둔다
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.MouseButtonRelease:
                app._gsd_alt = bool(ev.modifiers() & Qt.AltModifier)
            return False
    app._gsd_altwatch = _AltWatch(app); app.vtkw.installEventFilter(app._gsd_altwatch)
    p = GsdPanel(app); app.gsd_panel = p
    app._gsd_ana = []
    # 왼쪽 설계 트리: 「곡면 묶음」 줄은 이 모듈이 받고, 나머지는 원래(파트 디자인) 처리로
    tree = app.tree
    orig_click, orig_double = app.on_tree_click, app.on_tree_double
    import warnings
    with warnings.catch_warnings():   # 조립 모듈이 먼저 연결을 바꿨으면 이미 끊겨 있다 — 「Failed to disconnect」 경고는 조용히
        warnings.simplefilter("ignore", RuntimeWarning)
        for sig, fn in ((tree.itemClicked, orig_click), (tree.itemDoubleClicked, orig_double)):
            try:
                sig.disconnect(fn)
            except Exception:
                pass
    tree.itemClicked.connect(lambda it, *_: _tree_click(app, it, orig_click))
    tree.itemDoubleClicked.connect(lambda it, *_: _tree_double(app, it, orig_double))
    menu_orig = app.pd_bench.on_menu if getattr(app, "pd_bench", None) is not None else app.on_tree_menu
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        try:
            tree.customContextMenuRequested.disconnect(menu_orig)
        except Exception:
            pass
    tree.customContextMenuRequested.connect(lambda pos: _tree_menu(app, pos, menu_orig))
    orig_fill = app.fill_tree

    def fill_tree():
        orig_fill(); tree_fill(app)
    app.fill_tree = fill_tree
    app.dock_gsd = QDockWidget("곡면 설계"); app.dock_gsd.setObjectName("dock_gsd"); app.dock_gsd.setWidget(p)
    app.addDockWidget(Qt.RightDockWidgetArea, app.dock_gsd)
    try:
        app.tabifyDockWidget(app.dock_prop, app.dock_gsd)
    except Exception:
        pass
    # 작업대 탭(도구 줄 단추) — 원래 「곡면」 탭(wb_surf)을 이 탭 하나로 합친다(곽두팔 2026-12-10 msg_986816a4)
    page = QWidget(); hl = QHBoxLayout(page); hl.setContentsMargins(4, 2, 4, 2); hl.setSpacing(2)
    # 도구 줄은 오른쪽 패널처럼 묶음으로 — 자주 쓰는 것만 밖에, 나머지는 묶음 펼침 메뉴(곽두팔 2026-12-10 msg_8a6d6681)
    app.gsd_tb_actions = {}   # 펼침 메뉴에 든 것(글 → QAction) — 시험 · 단축에서 이름으로 찾기
    keep = []   # 앱 번역표 키로 이름이 바뀌는 단추 · 메뉴 줄(옛 「곡면」 탭에서 옮겨 온 것)

    def op_fn(kk):
        return lambda *_: (show_panel(app), p.press(kk))

    def tool(text, glyph, fn, tip="", color=None, size=30):
        bt = QToolButton(); bt.setIcon(app._icon(glyph, color) if color else app._icon(glyph)); bt.setIconSize(QSize(size, size)); bt.setText(text)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); bt.setAutoRaise(True); bt.setMinimumWidth(62)
        if tip:
            bt.setToolTip(tip)
        bt.clicked.connect(lambda *_: fn()); hl.addWidget(bt); return bt

    def group_menu(text, glyph, items, color=None, size=30):
        """묶음 단추 — 누르면 펼침 메뉴. items = (글, 함수, 번역 키|None) · None 은 가름줄."""
        bt = QToolButton(); bt.setIcon(app._icon(glyph, color) if color else app._icon(glyph)); bt.setIconSize(QSize(size, size)); bt.setText(text)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); bt.setAutoRaise(True); bt.setMinimumWidth(70); bt.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(bt)
        for it in items:
            if it is None:
                m.addSeparator(); continue
            t, fn, tkey = it
            act = m.addAction(t); act.triggered.connect(lambda *_, f=fn: f()); app.gsd_tb_actions[t] = act
            if tkey:
                keep.append((act, tkey))
        bt.setMenu(m); hl.addWidget(bt); return bt, m

    def gap():
        ln = QFrame(); ln.setFrameShape(QFrame.VLine); ln.setStyleSheet("color:#c5ced6;"); hl.addSpacing(4); hl.addWidget(ln); hl.addSpacing(4)

    # ① 만들기 — 다중 단면 · 채우기 · 잇기 · 쓸기만 밖에
    for key, glyph in (("multisec", "◠"), ("fill", "▦"), ("blend", "≈"), ("sweep", "↝")):
        tool(OPS[key], glyph, op_fn(key))
    more = [(OPS[k], op_fn(k), None) for k in ("extend", "extrude", "fillet2", "offset", "import")]
    if getattr(app, "add_g2fillet", None) is not None:
        more.append((app.t("g2fillet"), app.add_g2fillet, "g2fillet"))
    if getattr(app, "load_cover", None) is not None:
        more += [None, (app.t("cover_demo"), app.load_cover, "cover_demo")]
    app.gsd_make_btn, app.gsd_make_menu = group_menu("만들기", "✚", more)
    gap()
    # ② 선 · 점 · 평면
    _, app.gsd_wire_menu = group_menu("선 · 점 · 평면", "∿", [(OPS[k], op_fn(k), None) for k in WIRE_OPS])
    gap()
    # ③ 고치기 — 자르기 · 붙이기 · 입체로만 밖에
    tool(OPS["trim"], "⌧", op_fn("trim")); tool(OPS["join"], "⊕", op_fn("join")); tool("입체로", "■", op_fn("solid"))
    app.gsd_edit_btn, app.gsd_edit_menu = group_menu("고치기", "✂", [(OPS[k], op_fn(k), None) for k in ("split", "split_edge")])
    gap()
    # ④ 옮기기 · 대칭 → 부품으로
    _, app.gsd_xf_menu = group_menu("옮기기 · 대칭", "⟲", [(OPS[k], op_fn(k), None) for k in XF_OPS])
    pb = tool("부품으로", "⇪", lambda: to_part(app), "고른 곡면 입체(입체로 만든 것)를 부품으로 — 부품 설계에서 두께 · 구멍 · 필렛을 이어 하고, 곡면을 고치면 따라 바뀝니다")
    app.gsd_topart_btn = pb
    gap()
    # ⑤ 보기 · 분석 — 이음 검사만 밖에
    cb = tool(app.t("cont"), "⌒", lambda: (show_panel(app), analyze(app))); keep.append((cb, "cont"))
    app.gsd_view_btn, app.gsd_view_menu = group_menu("보기 · 분석", "κ", [
        ("줄무늬", lambda: zebra(app), None), ("곡률 색", lambda: curvature(app), None), ("곡률 빗", lambda: (show_panel(app), comb(app)), None),
        None, ("색 끄기", lambda: (clear_analysis(app), app.refresh_view()), None)], "#4a6572")
    hl.addStretch()
    # 다른 탭과 같이 오른쪽에 보기 · 고르기 단추
    for key, glyph, fn in (("front", "F", app.view_front), ("top", "T", app.view_top), ("side", "R", app.view_side), ("iso", "3D", app.view_iso),
                           ("sel_face", "面", lambda: app.set_pick("face")), ("sel_edge", "╱", lambda: app.set_pick("edge")),
                           ("sel_vert", "•", lambda: app.set_pick("vertex"))):
        b = QToolButton(); b.setIcon(app._icon(glyph, "#4a6572")); b.setIconSize(QSize(24, 24)); b.setText(app.t(key))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn)
        hl.addWidget(b); keep.append((b, key))
    import sys
    tr = getattr(sys.modules.get(type(app).__module__), "TR", None)
    if isinstance(tr, dict):
        tr["wb_gsd"] = ("곡면 설계", "Surface Design", "曲面设计")
    if "wb_surf" in app.wb_keys:   # 옛 탭 자리에 넣는다(탭이 하나 줄어 번호가 그대로 맞음)
        i = app.wb_keys.index("wb_surf"); old = app.tabs.widget(i)
        if hasattr(app, "tool_btns"):
            app.tool_btns = [(bb, k) for bb, k in app.tool_btns if not old.isAncestorOf(bb)]
        app.tabs.blockSignals(True); app.tabs.removeTab(i); app.tabs.insertTab(i, page, "곡면 설계"); app.tabs.blockSignals(False)
        old.deleteLater(); app.wb_keys[i] = "wb_gsd"; app.gsd_tab = i
    else:
        app.gsd_tab = app.tabs.addTab(page, "곡면 설계")
        while len(app.wb_keys) < app.gsd_tab:
            app.wb_keys.append(f"wb_extra{len(app.wb_keys)}")
        app.wb_keys.insert(app.gsd_tab, "wb_gsd")
    if hasattr(app, "tool_btns"):
        app.tool_btns += keep
    app.tabs.setTabText(app.gsd_tab, app.t("wb_gsd"))
    # 위 「곡면 설계」 탭을 누르면 오른쪽 「곡면 설계」 패널이 앞으로
    app.tabs.currentChanged.connect(lambda i: show_panel(app) if 0 <= i < len(app.wb_keys) and app.wb_keys[i] == "wb_gsd" else None)
    _no_elide(app)
    # 보기 메뉴
    view = app.menus.get("view")
    if view is not None:
        view.addSeparator()
        a1 = QAction("줄무늬(제브라) 보기", app); a1.triggered.connect(lambda: zebra(app)); view.addAction(a1)
        a2 = QAction("곡률 색 보기", app); a2.triggered.connect(lambda: curvature(app)); view.addAction(a2)
        a3 = QAction("색 보기 끄기", app); a3.triggered.connect(lambda: app.refresh_view()); view.addAction(a3)
        app.gsd_view_actions = (a1, a2, a3)
    try:   # FreeStyle(제어점 고치기) · 살두께 분석(박철중 2026-12-10 곽두팔 msg_4722c64f)
        import hutia_freestyle_ui; hutia_freestyle_ui.install(app)
    except Exception:
        import traceback; traceback.print_exc()
    try:   # 두껍게 · 면-면 필렛 · 3접선 필렛(박철중 2026-12-11 곽두팔 msg_e560dc60)
        import hutia_thick_ui; hutia_thick_ui.install(app)
    except Exception:
        import traceback; traceback.print_exc()
    try:   # 역설계 곡면(STL → 평면 · 원통 · 원뿔 · 구 · 자유곡면)(박철중 2026-12-11 곽두팔 msg_0f698c0d)
        import hutia_reverse_dse_ui; hutia_reverse_dse_ui.install(app)
    except Exception:
        import traceback; traceback.print_exc()
    try:   # 메시 모델링(블렌더식 — 모디파이어 스택 · 스컬프트 붓)(박철중 2026-12-11 심준보 msg_a2d1850e)
        import hutia_blender_ui; hutia_blender_ui.install(app)
    except Exception:
        import traceback; traceback.print_exc()
    app.refresh_view()
    return p
