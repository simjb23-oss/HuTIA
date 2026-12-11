# 휴티아 금형 베이스 · 밀핀 배치(카티아 Mold Tooling Design 「Mold Base」 · 「Ejector Pin」) — 주철민 2026-12-11 (곽두팔 「파트 · 금형」 ③)
# 곽두팔 hutia_mold.split_mold(코어 · 캐비티 나누기)를 그대로 쓰고, 그 둘레에 2판 표준 몰드베이스를 쌓고 밀핀을 놓는다.
# 빼는 방향은 +Z(다른 방향은 hutia_mold_ui.to_z 로 돌려서 부른다). 남의 파일은 고치지 않는다.
#
#   build(shape, parting_z=None, margin=20, pin_d=4.0, pin_pitch=None, pin_clear=1.0, max_pins=24, size=None)
#     → {"parts": {이름: cq.Shape}, "pins": [{x, y, z, d, len}], "stack": [(이름, z 아래, z 위, 가로, 세로)],
#        "size": (W, L), "stroke": 밀어내기 거리, "parting_z", "warn": [글]}
#   판(아래→위): 하고정판 · 스페이서 블록(좌우) · 밀판 · 밀판 고정판 · 받침판 · B판(코어 인서트 포켓) · A판(캐비티 인서트 포켓) · 상고정판
#   + 코어 · 캐비티 인서트, 가이드 핀 4 · 리턴 핀 4 · 스프루 부시 · 로케이트 링, 밀핀(코어 인서트 · B판 · 받침판에 구멍).
#   크기 표는 일반 2판 금형(SA 형) 어림값 — 금형 업체 카탈로그 값이 오면 PLATES · SIZES 만 고친다.
#   place_pins(shape, parting_z, d, pitch, clear, max_pins) — 밀핀 자리만(코어 쪽 · 아래를 보는 평평한 면 · 벽에서 d/2+clear 띄움).
#   report_md(result, name) — 판 쌓기 · 밀핀 표 · 경고.
#   install(app) — 금형 점검 창에 [금형 베이스 · 밀핀 …] 단추와 편집 메뉴. 누르면 지금 부품으로 만들어 문서에 부품들로 넣는다(STEP 으로 저장 후 넣기).
# 네트워크 없음. 파일 쓰기는 install 의 단추(사용자 %TEMP%/hutia_moldbase/) 뿐.
import math
import os

import cadquery as cq
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.gp import gp_Pnt

import hutia_mold as HM
import hutia_model as M

SIZES = (150, 180, 200, 230, 250, 270, 300, 350, 400, 450, 500, 550, 600)   # 판 가로 · 세로 표준값
CLAMP_OVER = 25.0          # 고정판이 좌우로 더 나온 길이(클램프 자리)


def _std(v):
    return next((s for s in SIZES if s >= v - 1e-9), int(math.ceil(v / 50.0) * 50))


def _up10(v):
    return float(math.ceil(v / 10.0 - 1e-9) * 10)


def plates_for(W):
    """판 가로 W 에 따른 두께 · 핀 지름 어림표."""
    big = W > 300
    return {"clamp": 30.0 if big else 25.0, "support": 40.0 if big else 30.0, "ej_ret": 15.0 if big else 13.0,
            "ej": 20.0 if big else 15.0, "rail_w": 0.0 + (50.0 if big else 35.0 if W > 200 else 28.0),
            "guide_d": 30.0 if W > 400 else 25.0 if big else 20.0 if W > 200 else 16.0,
            "return_d": 20.0 if big else 15.0 if W > 200 else 12.0}


def _box(x0, y0, z0, x1, y1, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def _cyl(x, y, z0, z1, d):
    return cq.Solid.makeCylinder(d / 2.0, z1 - z0, cq.Vector(x, y, z0))


def _solid(shape):
    s = shape.val() if hasattr(shape, "val") else shape
    return s


# ───────── 밀핀 자리 ─────────
def _dist_to_edges(face, x, y, z):
    v = BRepBuilderAPI_MakeVertex(gp_Pnt(x, y, z)).Vertex()
    best = 1e18
    for w in face.Wires():
        d = BRepExtrema_DistShapeShape(v, w.wrapped)
        if d.IsDone():
            best = min(best, d.Value())
    return best


def pin_faces(shape, parting_z, tol_deg=1.0):
    """밀핀이 밀 수 있는 면: 평면 · 법선이 −Z(±tol) · 파팅면 아래(코어 쪽)."""
    s = _solid(shape)
    out = []
    c = math.cos(math.radians(tol_deg))
    for f in s.Faces():
        if f.geomType() != "PLANE":
            continue
        n = f.normalAt(f.Center())
        if n.z < -c and f.Center().z <= parting_z + 1e-6:
            out.append(f)
    return out


def place_pins(shape, parting_z, d=4.0, pitch=None, clear=1.0, max_pins=24):
    """밀핀 자리 [(x, y, z)] — 아래를 보는 평평한 면 위, 면 둘레(바깥 · 구멍)에서 d/2+clear 이상 띄우고 서로 pitch 이상 떨어지게.
    많으면 서로 가장 멀리 떨어진 것부터 max_pins 개(먼 점 고르기)."""
    s = _solid(shape)
    bb = s.BoundingBox()
    pitch = pitch or max(4 * d, min(bb.xlen, bb.ylen) / 4.0)
    need = d / 2.0 + clear
    cand = []
    for f in pin_faces(s, parting_z):
        fb = f.BoundingBox()
        z = f.Center().z
        # 성긴 격자부터 — 그 면에 한 점도 안 나오면(좁은 벽 끝 등) 촘촘하게 다시
        for step in (pitch / 2, pitch / 4, max(need / 1.5, 0.5)):
            nx, ny = max(1, int(round(fb.xlen / step))), max(1, int(round(fb.ylen / step)))
            got = []
            for i in range(nx + 1):
                for j in range(ny + 1):
                    x = fb.xmin + fb.xlen * i / nx
                    y = fb.ymin + fb.ylen * j / ny
                    if not M._inside(f, cq.Vector(x, y, z)):
                        continue
                    if _dist_to_edges(f, x, y, z) < need - 1e-9:
                        continue
                    got.append((round(x, 3), round(y, 3), round(z, 3), f.Area()))
            if got:
                cand += got
                break
    if not cand:
        return []
    # 먼 점 고르기: 넓은 면 가운데에서 시작해 이미 고른 것과 가장 먼 점을 차례로(서로 pitch 이상)
    cx, cy = (bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2
    first = min(cand, key=lambda c: (-(c[3]), (c[0] - cx) ** 2 + (c[1] - cy) ** 2))
    picked = [first]
    rest = [c for c in cand if c is not first]
    while rest and len(picked) < max_pins:
        dist = lambda c: min(math.hypot(c[0] - p[0], c[1] - p[1]) for p in picked)
        c = max(rest, key=dist)
        if dist(c) < pitch - 1e-9:
            break
        picked.append(c); rest.remove(c)
    return [(x, y, z) for x, y, z, _ in picked]


# ───────── 몰드베이스 ─────────
def build(shape, parting_z=None, margin=20.0, pin_d=4.0, pin_pitch=None, pin_clear=1.0, max_pins=24, size=None):
    part = _solid(shape)
    warn = []
    pb = part.BoundingBox()
    mold = HM.split_mold(part, parting_z, margin)
    pz = float(mold["parting_z"])
    core, cav = _solid(mold["core"]), _solid(mold["cavity"])
    ix, iy, _ = mold["block"]
    x0, y0 = pb.xmin - margin, pb.ymin - margin
    cxm, cym = x0 + ix / 2, y0 + iy / 2              # 금형 가운데(부품 상자 가운데)
    hc, hk = pz - (pb.zmin - margin), (pb.zmax + margin) - pz   # 코어 · 캐비티 인서트 높이

    side = lambda v: max(40.0, 0.25 * v)
    W, L = size or (_std(ix + 2 * side(ix)), _std(iy + 2 * side(iy)))
    t = plates_for(W)
    while size is None and ix / 2 + t["return_d"] + 5 + 3 > W / 2 - t["rail_w"] - 2:   # 리턴 핀이 밀판 안에 들게 판을 키운다
        W = _std(W + 1); t = plates_for(W)
    A, B = _up10(hk + 20), _up10(hc + 20)
    stroke = _up10(pb.zlen + 5)
    C = _up10(stroke + t["ej_ret"] + t["ej"] + 10)
    X0, X1, Y0, Y1 = cxm - W / 2, cxm + W / 2, cym - L / 2, cym + L / 2
    ix0, ix1, iy0, iy1 = x0, x0 + ix, y0, y0 + iy

    z_b0 = pz - B
    z_s0 = z_b0 - t["support"]
    z_r0 = z_s0 - C
    z_c0 = z_r0 - t["clamp"]
    z_a1 = pz + A
    z_t1 = z_a1 + t["clamp"]
    rw = t["rail_w"]
    parts, stack = {}, []

    def put(name, solid, z0, z1, w, l):
        parts[name] = solid; stack.append((name, round(z0, 3), round(z1, 3), round(w, 3), round(l, 3)))

    put("하고정판", _box(X0 - CLAMP_OVER, Y0, z_c0, X1 + CLAMP_OVER, Y1, z_r0), z_c0, z_r0, W + 2 * CLAMP_OVER, L)
    put("스페이서 블록 좌", _box(X0, Y0, z_r0, X0 + rw, Y1, z_s0), z_r0, z_s0, rw, L)
    put("스페이서 블록 우", _box(X1 - rw, Y0, z_r0, X1, Y1, z_s0), z_r0, z_s0, rw, L)
    ex0, ex1, ey0, ey1 = X0 + rw + 2, X1 - rw - 2, Y0 + 5, Y1 - 5
    z_e1 = z_r0 + t["ej"]
    z_er1 = z_e1 + t["ej_ret"]
    put("밀판", _box(ex0, ey0, z_r0, ex1, ey1, z_e1), z_r0, z_e1, ex1 - ex0, ey1 - ey0)
    put("밀판 고정판", _box(ex0, ey0, z_e1, ex1, ey1, z_er1), z_e1, z_er1, ex1 - ex0, ey1 - ey0)
    sup = _box(X0, Y0, z_s0, X1, Y1, z_b0)
    bpl = _box(X0, Y0, z_b0, X1, Y1, pz).cut(_box(ix0, iy0, pz - hc, ix1, iy1, pz + 1))
    apl = _box(X0, Y0, pz, X1, Y1, z_a1).cut(_box(ix0, iy0, pz - 1, ix1, iy1, pz + hk))
    top = _box(X0 - CLAMP_OVER, Y0, z_a1, X1 + CLAMP_OVER, Y1, z_t1)

    # 가이드 핀(A판에 박혀 B판으로) · 리턴 핀(밀판 고정판 → 파팅면)
    g, r = t["guide_d"], t["return_d"]
    gx, gy = W / 2 - max(g * 1.5, rw / 2 + g), L / 2 - g * 1.5
    guides = [_cyl(cxm + sx * gx, cym + sy * gy, z_b0 + 5, z_a1, g) for sx in (-1, 1) for sy in (-1, 1)]
    rx = (ix1 - ix0) / 2 + r / 2 + 5          # 인서트 포켓 바로 바깥
    ry = max((iy1 - iy0) / 2 - r, r)
    returns = [_cyl(cxm + sx * rx, cym + sy * ry, z_er1, pz, r) for sx in (-1, 1) for sy in (-1, 1)]
    if rx + r / 2 > (ex1 - ex0) / 2:
        warn.append("리턴 핀이 밀판 밖으로 나감 — 판 크기(size)를 키우세요")
    for c in guides:
        apl = apl.cut(c); bpl = bpl.cut(c)
    for c in returns:
        bpl = bpl.cut(c); sup = sup.cut(c)

    # 스프루 부시 · 로케이트 링
    top_ins = pz + hk
    sprue = _cyl(cxm, cym, top_ins, z_t1, 12.0)
    ring = _cyl(cxm, cym, z_t1, z_t1 + 10, 100.0 if W <= 400 else 120.0)
    top = top.cut(sprue); apl = apl.cut(_cyl(cxm, cym, top_ins, z_a1 + 1, 12.0))

    # 밀핀
    pts = place_pins(part, pz, pin_d, pin_pitch, pin_clear, max_pins)
    if not pts:
        warn.append("밀핀을 놓을 평평한 아랫면이 없습니다 — 슬리브 핀 · 판 밀기(스트리퍼) · 블레이드 핀을 검토하세요")
    pins, pin_rows = [], []
    for x, y, z in pts:
        if not (ex0 + pin_d < x < ex1 - pin_d and ey0 + pin_d < y < ey1 - pin_d):
            warn.append(f"밀핀 ({x:g}, {y:g}) 이 밀판 밖 — 건너뜀"); continue
        c = _cyl(x, y, z_er1 - t["ej_ret"] + 3, z, pin_d)    # 머리는 밀판 고정판 안
        pins.append(c); pin_rows.append({"x": x, "y": y, "z": z, "d": pin_d, "len": round(z - (z_er1 - t["ej_ret"] + 3), 2)})
    for c in pins:
        core = core.cut(c); bpl = bpl.cut(c); sup = sup.cut(c)

    put("받침판", sup, z_s0, z_b0, W, L)
    put("B판(코어)", bpl, z_b0, pz, W, L)
    put("코어 인서트", core, pz - hc, pz, ix, iy)
    put("캐비티 인서트", cav, pz, pz + hk, ix, iy)
    put("A판(캐비티)", apl, pz, z_a1, W, L)
    put("상고정판", top, z_a1, z_t1, W + 2 * CLAMP_OVER, L)
    put("로케이트 링", ring, z_t1, z_t1 + 10, 100.0, 100.0)
    put("스프루 부시", sprue, top_ins, z_t1, 12.0, 12.0)
    parts["가이드 핀"] = cq.Compound.makeCompound(guides)
    parts["리턴 핀"] = cq.Compound.makeCompound(returns)
    if pins:
        parts[f"밀핀 {len(pins)}개"] = cq.Compound.makeCompound(pins)
    return {"parts": parts, "pins": pin_rows, "stack": stack, "size": (W, L), "stroke": stroke, "parting_z": pz,
            "height": round(z_t1 - z_c0, 3), "plates": t, "warn": warn}


def report_md(res, name="부품"):
    W, L = res["size"]
    out = [f"# {name} 금형 베이스 · 밀핀", "",
           f"- 판 크기 {W:g} × {L:g} mm · 전체 높이 {res['height']:g} mm · 파팅면 z = {res['parting_z']:.2f}",
           f"- 밀어내기 거리 {res['stroke']:g} mm · 밀핀 {len(res['pins'])}개", "", "## 판 쌓기(아래 → 위)", "",
           "| 판 | z 아래 | z 위 | 두께 | 가로 × 세로 |", "|---|---|---|---|---|"]
    for n, z0, z1, w, l in sorted(res["stack"], key=lambda r: (r[1], r[2])):
        out.append(f"| {n} | {z0:g} | {z1:g} | {z1 - z0:g} | {w:g} × {l:g} |")
    out += ["", "## 밀핀", "", "| # | x | y | 미는 면 z | 지름 | 길이 |", "|---|---|---|---|---|---|"]
    for i, p in enumerate(res["pins"], 1):
        out.append(f"| {i} | {p['x']:g} | {p['y']:g} | {p['z']:g} | {p['d']:g} | {p['len']:g} |")
    if res["warn"]:
        out += ["", "## 확인할 것", ""] + [f"- {w}" for w in res["warn"]]
    return "\n".join(out) + "\n"


# ───────── 화면 ─────────
def make_for_app(app, pin_d=4.0, folder=None, pull=None):
    """지금 부품으로 금형 베이스를 만들어 STEP 으로 저장하고 문서에 부품들로 넣는다. → (결과, 폴더)"""
    import hutia_mold_ui as MU
    pi = app.cur_part
    part = app.doc["parts"][pi]
    sol = app.built[pi][0]
    if sol is None:
        raise RuntimeError("금형 베이스: 고른 부품에 입체가 없습니다")
    shape = M.placed(part, sol)
    pull = pull or (app.mold_panel.pull.currentData() if getattr(app, "mold_panel", None) else (0, 0, 1))
    zs, back = MU.to_z(shape, pull)
    res = build(zs, pin_d=pin_d)
    folder = folder or os.path.join(os.environ.get("TEMP") or os.path.expanduser("~"), "hutia_moldbase", part["name"].replace("/", "_"))
    os.makedirs(folder, exist_ok=True)
    app.push_undo()
    for n, s in res["parts"].items():
        fn = os.path.join(folder, f"{n}.step")
        cq.exporters.export(back(cq.Workplane().add(s)), fn)
        np_ = M.new_part(f"금형/{n}")
        M.new_feature(np_, "step", path=fn)
        np_["mold_base_of"] = part["name"]
        app.doc["parts"].append(np_)
    with open(os.path.join(folder, "금형베이스.md"), "w", encoding="utf-8") as fp:
        fp.write(report_md(res, part["name"]))
    app.rebuild_all()
    app.statusBar().showMessage(f"금형 베이스 {res['size'][0]:g}×{res['size'][1]:g} · 밀핀 {len(res['pins'])}개 — {folder}"
                                + (f" · 확인: {res['warn'][0]}" if res["warn"] else ""))
    return res, folder


def install(app):
    if getattr(app, "_moldbase_ui", False):
        return
    app._moldbase_ui = True
    app.make_mold_base = lambda **k: make_for_app(app, **k)

    def run(*_):
        from PySide6.QtWidgets import QMessageBox
        try:
            res, folder = make_for_app(app)
            QMessageBox.information(app, "휴티아", f"금형 베이스 {res['size'][0]:g} × {res['size'][1]:g} mm, 밀핀 {len(res['pins'])}개를 넣었습니다.\n"
                                    f"STEP · 보고서: {folder}" + ("\n\n확인할 것:\n- " + "\n- ".join(res["warn"]) if res["warn"] else ""))
        except Exception as e:
            QMessageBox.warning(app, "휴티아", f"금형 베이스를 못 만듦: {e}")
    mp = getattr(app, "mold_panel", None)
    if mp is not None:
        try:
            from PySide6.QtWidgets import QPushButton
            b = QPushButton("금형 베이스 · 밀핀 …"); b.setObjectName("mold_base")
            b.setToolTip("지금 부품으로 2판 표준 몰드베이스(판 · 가이드/리턴 핀 · 스프루)와 밀핀을 만들어 문서에 넣습니다")
            b.clicked.connect(run)
            lay = mp.layout()
            at = lay.indexOf(mp.b_export) + 1 if getattr(mp, "b_export", None) is not None else lay.count()
            lay.insertWidget(at, b); app.mold_base_btn = b
        except Exception as e:
            print("금형 베이스 단추를 못 붙임:", e)
    m = getattr(app, "menus", {}).get("edit")
    if m is not None:
        a = m.addAction("금형 베이스 · 밀핀…"); a.triggered.connect(run); app.acts["mold_base"] = a
