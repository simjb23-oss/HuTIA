# 휴티아 메시 모델 → 라이브러리 틀 (박철중 2026-12-11, 곽두팔 기능 채우기 2 · 가전 대기열 ④)
#   블렌더식 메시 모델링(hutia_blender_mod)으로 만든 손잡이 · 커버를 입체로 넘겨, 라이브러리 틀처럼 꺼내 쓰고 다른 틀 부품에 붙인다.
#   · save_model(이름, 점, 삼각형, desc, material) → 메시 파일(.npz + .json)을 틀 폴더에 두고 틀 표(hutia_library.TEMPLATES)에 올린다.
#       틀 폴더: 환경 변수 HUTIA_MESH_LIB, 없으면 %LOCALAPPDATA%\hutia_lib\mesh. 앱을 다시 켜도 install() 이 폴더를 읽어 다시 올린다.
#   · 새 피처 "meshmodel"(메시 모델): {mesh: 파일, sx · sy · sz: 바깥 크기 mm(0 = 원래 크기), x · y · z · rz: 자리, smooth: 매끈 단계 0~2}
#       값은 「=식」 도 된다 — 틀로 넣으면 sx = "=handle_w" 처럼 문서 파라미터를 따라 크기가 바뀐다. 결과는 꿰맨 입체(op: union/cut/intersect).
#       자리 기준은 메시 바닥 가운데(경계 상자 x · y 가운데, z 맨 아래).
#   · L.make("손잡이 A") · L.insert(doc, "손잡이 A") 로 단품, attach(doc, "주스 컵", "손잡이 A", x=…, z=…) 로 다른 틀 부품에 붙이기(union).
#   · from_blend(app 문서의 blendmesh 기록) 대신 화면에서는 [라이브러리 틀로 저장] 단추(블렌더식 창) — install(app) 이 붙인다.
#   끼우기: import hutia_mesh_template; hutia_mesh_template.install(self)
import json
import os
import re

import numpy as np
import hutia_model as M

FTYPE = "meshmodel"
DEFAULTS = {"mesh": "", "sx": 0.0, "sy": 0.0, "sz": 0.0, "x": 0.0, "y": 0.0, "z": 0.0, "rz": 0.0, "smooth": 0.0}
MAX_TRIS = 12000          # 꿰매기는 삼각형 수에 비례해 느리다 — 넘으면 줄여서 꿰맨다
_MEM = {}                 # (파일, 고친 때, 값) → cq.Solid
_REG = set()              # 이 모듈이 틀 표에 올린 이름


def lib_dir():
    d = os.environ.get("HUTIA_MESH_LIB") or os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hutia_lib", "mesh")
    os.makedirs(d, exist_ok=True)
    return d


def _safe(name):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_") or "mesh"


# ───────── 메시 → 입체 ─────────
def load_mesh(path):
    z = np.load(path)
    return np.asarray(z["pts"], float), np.asarray(z["tris"], np.int64)


def _find(path, base_dir=None):
    if os.path.isabs(path) and os.path.exists(path):
        return path
    for d in (base_dir, lib_dir()):
        if d and os.path.exists(os.path.join(d, path)):
            return os.path.join(d, path)
    raise RuntimeError(f"메시 파일을 찾지 못했습니다: {path}")


def shaped_mesh(pts, tris, sx=0.0, sy=0.0, sz=0.0, x=0.0, y=0.0, z=0.0, rz=0.0, smooth=0):
    """메시를 매끈하게(선택) → 바닥 가운데를 원점으로 → 바깥 크기 (sx, sy, sz) 로 늘리기(0 은 그대로) → rz 돌리기 → (x, y, z) 로."""
    import hutia_blender_mod as B
    p, t = np.asarray(pts, float), np.asarray(tris, np.int64)
    if int(smooth) > 0:
        p, t = B.subdivide(p, t, levels=int(smooth), kind="loop")
    lo, hi = p.min(0), p.max(0)
    p = p - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]]
    ext = np.maximum(hi - lo, 1e-9)
    k = np.array([float(s) / e if float(s) > 0 else 1.0 for s, e in zip((sx, sy, sz), ext)])
    if np.any(k <= 0):
        raise RuntimeError("크기는 0 보다 커야 합니다")
    p = p * k
    a = np.radians(float(rz))
    if abs(a) > 1e-12:
        c, s = np.cos(a), np.sin(a)
        p = p @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    return p + [float(x), float(y), float(z)], t


def to_solid(pts, tris):
    import hutia_blender_mod as B
    p, t = pts, tris
    if len(t) > MAX_TRIS:
        p, t = B.decimate(p, t, ratio=MAX_TRIS / len(t))
    if len(B.boundary_edges(t)):
        raise RuntimeError("메시가 닫혀 있지 않습니다(열린 가장자리) — 블렌더식 창에서 두께(solidify)를 주거나 구멍을 막으세요")
    return B.to_solid(p, t)


def build(params, base_dir=None):
    """meshmodel 피처 값(풀린 숫자) → cq.Workplane."""
    import cadquery as cq
    path = _find(params.get("mesh", ""), base_dir)
    key = (os.path.abspath(path), os.path.getmtime(path)) + tuple(round(float(params.get(k, 0) or 0), 6) for k in ("sx", "sy", "sz", "x", "y", "z", "rz", "smooth"))
    s = _MEM.get(key)
    if s is None:
        pts, tris = load_mesh(path)
        p, t = shaped_mesh(pts, tris, **{k: float(params.get(k, 0) or 0) for k in ("sx", "sy", "sz", "x", "y", "z", "rz", "smooth")})
        s = to_solid(p, t)
        if len(_MEM) > 64:
            _MEM.pop(next(iter(_MEM)))
        _MEM[key] = s
    return cq.Workplane(obj=s)


# ───────── 틀 폴더 · 틀 표 ─────────
def save_model(name, pts, tris, desc="", material="ABS", kind="메시 모델", folder=None):
    """메시를 틀 폴더에 저장하고 틀 표에 올린다. 닫힌 메시만(입체로 넘길 수 있어야 함). → npz 경로"""
    import hutia_blender_mod as B
    pts, tris = np.asarray(pts, float), np.asarray(tris, np.int64)
    if len(tris) == 0:
        raise ValueError("빈 메시입니다")
    if len(B.boundary_edges(tris)):
        raise ValueError("닫힌 메시만 틀로 저장할 수 있습니다(열린 가장자리 있음)")
    if B.volume(pts, tris) < 0:
        tris = tris[:, ::-1].copy()
    d = folder or lib_dir()
    fn = os.path.join(d, _safe(name) + ".npz")
    np.savez_compressed(fn, pts=pts, tris=tris)
    ext = (pts.max(0) - pts.min(0)).tolist()
    meta = {"name": str(name), "desc": desc or f"{kind} — 블렌더식 메시 모델링으로 만든 모양", "material": material, "kind": kind,
            "size": ext, "tris": int(len(tris)), "volume": float(B.volume(pts, tris))}
    with open(fn[:-4] + ".json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    register(fn)
    return fn


def _tpl(fn, meta):
    import hutia_library as L
    sx, sy, sz = [float(v) for v in meta["size"]]
    pre = "m_" + re.sub(r"\W", "", _safe(meta["name"]).lower(), flags=re.ASCII)[:12] + "_"
    P = lambda n, lb, v: L._P(pre + n, lb, round(v, 3), round(max(0.1, v * 0.25), 3), round(v * 4, 3))

    def build_doc(doc, _fn=fn, _meta=meta, _pre=pre):
        p = M.new_part(_meta["name"]); doc["parts"].append(p); p["material"] = _meta.get("material", "ABS")
        f = M.new_feature(p, FTYPE) if FTYPE in M.FEATURES else {"id": "f1", "type": FTYPE, "params": dict(DEFAULTS), "op": "union", "suppressed": False}
        f["name"] = _meta["name"]
        f["params"].update({"mesh": _fn, "sx": f"={_pre}sx", "sy": f"={_pre}sy", "sz": f"={_pre}sz", "smooth": f"={_pre}smooth"})
        if f not in p["features"]:
            p["features"].append(f)
    return {"name": meta["name"], "desc": meta.get("desc", ""), "build": build_doc, "mesh": fn,
            "params": [P("sx", "가로(x)", sx), P("sy", "세로(y)", sy), P("sz", "높이(z)", sz),
                       L._P(pre + "smooth", "매끈 단계", 0, 0, 2, "단")]}


def register(fn):
    """npz(+ 옆 .json) 하나를 틀 표에 올린다(같은 이름이면 바꿈)."""
    import hutia_library as L
    jf = fn[:-4] + ".json"
    meta = json.load(open(jf, encoding="utf-8")) if os.path.exists(jf) else {"name": os.path.basename(fn)[:-4], "size": None}
    if not meta.get("size"):
        p, _ = load_mesh(fn); meta["size"] = (p.max(0) - p.min(0)).tolist()
    t = _tpl(fn, meta)
    L.TEMPLATES[:] = [x for x in L.TEMPLATES if x["name"] != t["name"]] + [t]
    L._BY[t["name"]] = t
    _REG.add(t["name"])
    return t["name"]


def unregister(name):
    import hutia_library as L
    L.TEMPLATES[:] = [x for x in L.TEMPLATES if x["name"] != name]
    L._BY.pop(name, None); _REG.discard(name)


def load_all(folder=None):
    d = folder or lib_dir()
    return [register(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(".npz")]


def models():
    return sorted(_REG)


# ───────── 다른 틀 부품에 붙이기 ─────────
def attach(doc, part_name, model, x=0.0, y=0.0, z=0.0, rz=0.0, op="union", sx=0.0, sy=0.0, sz=0.0, smooth=0):
    """문서의 부품(예: 「주스 컵」 · 믹서기 용기)에 메시 모델 피처를 더한다 — 그 부품과 합쳐진다(op). 값은 숫자 또는 「=식」. → 피처 dict"""
    import hutia_library as L
    part = next((p for p in doc["parts"] if p["name"] == part_name), None)
    if part is None:
        raise ValueError(f"문서에 「{part_name}」 부품이 없습니다")
    t = L.get(model) if model in L._BY or model in getattr(L, "_ALIAS", {}) else None
    path = t["mesh"] if t and t.get("mesh") else model
    _find(path, os.path.dirname(doc["_path"]) if doc.get("_path") else None)
    f = M.new_feature(part, FTYPE)
    f["name"] = f"{t['name'] if t else os.path.basename(path)} 붙이기"
    f["op"] = op
    f["params"].update({"mesh": path, "x": x, "y": y, "z": z, "rz": rz, "sx": sx, "sy": sy, "sz": sz, "smooth": smooth})
    if f not in part["features"]:
        part["features"].append(f)
    return f


# ───────── 끼우기 ─────────
_prev = [None]


def install(app=None):
    if _prev[0] is None:
        M.FEATURES[FTYPE] = ("메시 모델", dict(DEFAULTS), True)
        _prev[0] = M._tool

        def _tool(f, p, ctx, solid):
            if f["type"] == FTYPE:
                return build(p, ctx.get("base_dir"))
            return _prev[0](f, p, ctx, solid)
        M._tool = _tool
        try:
            import hutia_tags as T
            T.DEFAULT.setdefault(FTYPE, ("메시 모델", ["메시", "손잡이", "커버", "블렌더 모양"], {"sx": "가로", "sy": "세로", "sz": "높이"}))
        except Exception:
            pass
        try:
            load_all()
        except Exception as e:
            print("메시 틀 폴더를 못 읽음:", e)
    if app is not None:
        _install_ui(app)
        refresh_library_panel(app)
    return True


def uninstall():
    if _prev[0] is not None:
        M._tool = _prev[0]; _prev[0] = None
        M.FEATURES.pop(FTYPE, None)
        for n in list(_REG):
            unregister(n)


def _install_ui(app):
    """블렌더식 창(app.blend_panel)에 [라이브러리 틀로 저장] 단추 — 지금 만든 메시를 이름을 받아 틀로 올린다."""
    bp = getattr(app, "blend_panel", None)
    if bp is None or getattr(bp, "_btn_tpl", None) is not None:
        return
    from PySide6.QtWidgets import QPushButton
    b = QPushButton("라이브러리 틀로 저장")
    b.setToolTip("지금 메시를 닫힌 입체로 넘겨 라이브러리 틀로 올립니다 — 라이브러리에서 꺼내거나 다른 틀 부품에 붙일 수 있어요")
    b.clicked.connect(lambda *_: _save_ui(bp))
    bp.layout().addWidget(b); bp._btn_tpl = b


def refresh_library_panel(app, select=None):
    """라이브러리 창 목록을 틀 표와 맞춘다(창은 처음 열 때 한 번 채우므로 새로 올린 틀이 안 보임)."""
    lp = getattr(app, "lib_panel", None)
    lw = getattr(lp, "list_w", None)
    if lw is None:
        return
    import hutia_library as L
    have = [lw.item(i).text() for i in range(lw.count())]
    for t in L.list():
        if t["name"] not in have:
            lw.addItem(t["name"])
    names = {t["name"] for t in L.list()}
    for i in range(lw.count() - 1, -1, -1):
        if lw.item(i).text() not in names:
            lw.takeItem(i)
    if select:
        it = lw.findItems(select, __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.MatchExactly)
        if it:
            lw.setCurrentItem(it[0])


def _save_ui(dock):
    try:
        save_from_dock(dock)
    except Exception as e:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(dock, "라이브러리 틀로 저장", f"저장하지 못했습니다: {e}")


def save_from_dock(dock, name=None):
    import hutia_blender_ui as BU
    if name is None:
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(dock, "라이브러리 틀로 저장", "틀 이름(예: 컵 손잡이 A)")
        if not ok or not name.strip():
            return None
    pts, tris = BU.build_mesh(dock.app, dock.values())
    fn = save_model(name.strip(), pts, tris)
    try:
        dock.app.statusBar().showMessage(f"라이브러리 틀 「{name.strip()}」 저장 — 라이브러리에서 꺼내거나 다른 부품에 붙일 수 있어요")
        refresh_library_panel(dock.app, select=name.strip())
    except Exception:
        pass
    return fn
