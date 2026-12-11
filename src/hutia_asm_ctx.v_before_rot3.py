# 휴티아 조립 설계 보강(카티아 Assembly Design 쪽) — 담당: 김호철 2026-12-10. 새 파일(hutia_model · hutia_assembly 는 고치지 않음).
#   조립 안 설계  part["ctx"] = [연결 …] — 옆 부품의 면 · 빈 자리를 참조해 이 부품 치수 · 단면을 정한다. 옆 부품이 바뀌면 rebuild() 가 따라 고친다.
#       {"id": "s1", "kind": "face", "src": 부품 이름, "face": face_ref(옆 부품 자기 좌표)}
#            → 파라미터 표에 s1_cx · s1_cy · s1_cz(조립 좌표) · s1_nx · s1_ny · s1_nz · s1_off(법선·중심) · s1_xmin … s1_zmax 를 쓴다(피처는 「=s1_cz」 로 씀)
#       {"id": "s2", "kind": "fill", "src": 부품 이름, "z": 옆 부품 자기 좌표 높이, "win": [x0, y0, x1, y1](옆 부품 자기 좌표),
#        "z0": 이 부품 돌출 시작(값 · 「=식」), "depth": 길이, "gap": 틈(안쪽으로 줄임, 기본 0)}
#            → 옆 부품을 그 높이로 자른 단면에서 창(win) 안 빈 자리(= 창 − 옆 부품)를 그대로 단면으로 한 돌출(pad poly)을
#              이 부품에 만든다(피처 이름 「s2 빈자리 k」, f["ctx"] = "s2"). 옆 부품이 움직이거나 모양이 바뀌면 다시 만든다.
#       조립 안 설계 부품은 조립 좌표 그대로(placement 0) 둔다 — 구속으로 옮기지 않는다.
#   구속 + 간섭   mate_checked(doc, built, kind, base, move, …) → 구속을 걸고 다시 맞춘 뒤 움직인 부품의 겹침 · 맞닿음을 바로 돌려준다
#                (new = 구속 전에는 없던 겹침). strict=True 면 새 겹침이 생길 때 구속과 자리를 되돌린다.
#   분해도 · BOM → PLM   plm_pack(doc, built) → BOM 줄마다 분해 순서 · 방향 · 벌린 자리를 붙여 doc["plm"]["asm"] 에 두고
#                hutia_plm.commit 으로 변경 기록에 남긴다(조립 개정 · BOM 이 같은 기록을 본다).
import copy
import math
import time

import cadquery as cq
import numpy as np

import hutia_model as M
import hutia_assembly as A
import hutia_asm_ext as X

MAX_PASS = 4
PT_DEFL = 0.01  # 단면 선 → 점(mm)


def _pidx(doc, name):
    for i, p in enumerate(doc["parts"]):
        if p["name"] == name:
            return i
    raise RuntimeError(f"조립에 「{name}」 부품이 없습니다")


def _to_world(part, v):
    pl = part["placement"]
    if pl.get("rz"):
        a = math.radians(pl["rz"]); ca, sa = math.cos(a), math.sin(a)
        v = cq.Vector(v.x * ca - v.y * sa, v.x * sa + v.y * ca, v.z)
    return v + cq.Vector(pl["x"], pl["y"], pl["z"])


def _dir_world(part, v):
    return _to_world({"placement": {**part["placement"], "x": 0.0, "y": 0.0, "z": 0.0}}, v)


def _wire_pts(w, defl=PT_DEFL):
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    from OCP.TopAbs import TopAbs_REVERSED
    ex = BRepTools_WireExplorer(w.wrapped); pts = []
    while ex.More():
        c = BRepAdaptor_Curve(ex.Current()); d = GCPnts_QuasiUniformDeflection(c, defl)
        seg = [c.Value(d.Parameter(i)) for i in range(1, d.NbPoints() + 1)]
        if ex.Orientation() == TopAbs_REVERSED:
            seg = seg[::-1]
        pts += [[round(p.X(), 4), round(p.Y(), 4)] for p in seg[:-1]]
        ex.Next()
    return pts


# ───────── 연결 값 계산 ─────────
def _face_vals(doc, built, L):
    i = _pidx(doc, L["src"]); part = doc["parts"][i]; raw = built[i][0]
    if raw is None:
        raise RuntimeError(f"「{L['src']}」 모양이 없습니다")
    f = M.find_face(raw, L["face"])
    c = _to_world(part, f.Center())
    try:
        n = _dir_world(part, f.normalAt(f.Center()))
    except Exception:
        n = cq.Vector(0, 0, 0)
    bb = M.placed(part, cq.Workplane(obj=f)).val().BoundingBox()
    v = {"cx": c.x, "cy": c.y, "cz": c.z, "nx": n.x, "ny": n.y, "nz": n.z, "off": c.dot(n),
         "xmin": bb.xmin, "ymin": bb.ymin, "zmin": bb.zmin, "xmax": bb.xmax, "ymax": bb.ymax, "zmax": bb.zmax}
    return {k: round(float(x), 5) for k, x in v.items()}


def _fill_faces(doc, built, L):
    """옆 부품 단면(자기 좌표 높이 z)에서 창 안 빈 자리 면들(조립 좌표, 큰 것부터)."""
    i = _pidx(doc, L["src"]); part = doc["parts"][i]; raw = built[i][0]
    if part["placement"].get("rz") and abs(part["placement"]["rz"]) % 360 > 1e-9:
        pass  # 창 네 꼭짓점을 돌려 쓰므로 rz 도 된다
    s = A._placed(doc, i, built).val()
    z = float(L["z"]) + part["placement"]["z"]
    x0, y0, x1, y1 = L["win"]
    corners = [_to_world(part, cq.Vector(x, y, 0)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    win = cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(p.x, p.y, z) for p in corners], close=True))
    R = 2 * max(s.BoundingBox().DiagonalLength, 10)
    cut = s.intersect(cq.Solid.makeBox(R, R, 1e-3, cq.Vector(min(p.x for p in corners) - R / 2, min(p.y for p in corners) - R / 2, z - 5e-4)))
    sec = [f for f in cut.Faces() if abs(f.normalAt().z) > 0.99 and f.Center().z > z]
    sec = [f.translate(cq.Vector(0, 0, z - f.Center().z)) for f in sec]
    hole = win.cut(cq.Compound.makeCompound(sec)) if sec else win
    fs = [f for f in hole.Faces() if f.Area() > 1e-3]
    g = float(L.get("gap", 0) or 0)
    if g > 0:
        out = []
        for f in fs:
            try:
                ow = f.outerWire().offset2D(-g)[0]
                out.append(cq.Face.makeFromWires(ow, [w.offset2D(g)[0] for w in f.innerWires()]))
            except Exception:
                out.append(f)
        fs = out
    return sorted(fs, key=lambda f: -f.Area())


def _fill_feats(L, faces):
    feats = []
    for k, f in enumerate(faces):
        for kind, w in [("union", f.outerWire())] + [("cut", w) for w in f.innerWires()]:
            pts = _wire_pts(w)
            if len(pts) < 3:
                continue
            g = {"id": f"{L['id']}_{len(feats) + 1}", "type": "pad", "name": f"{L['id']} 빈자리 {k + 1}{' 구멍' if kind == 'cut' else ''}",
                 "params": {**M.FEATURES["pad"][1], "profile": "poly", "pts": pts, "z": L.get("z0", 0.0), "depth": L.get("depth", 10.0)},
                 "op": kind, "suppressed": False, "ctx": L["id"]}
            feats.append(g)
    return feats


def _set_param(doc, name, val):
    rows = doc.setdefault("params", [])
    e = repr(round(float(val), 5))
    for r in rows:
        if r["name"] == name:
            if r["expr"] == e:
                return False
            r["expr"] = e
            return True
    rows.append({"name": name, "expr": e, "ctx": True})
    return True


def update(doc, built):
    """연결 값을 다시 계산해 파라미터 · 빈자리 피처에 쓴다. 돌려줌: 바뀐 부품 번호 집합, 오류 {부품: 글}."""
    changed, errs = set(), {}
    for i, p in enumerate(doc["parts"]):
        for L in p.get("ctx") or []:
            try:
                if L["kind"] == "face":
                    for k, v in _face_vals(doc, built, L).items():
                        if _set_param(doc, f"{L['id']}_{k}", v):
                            changed |= {j for j, q in enumerate(doc["parts"]) if q.get("ctx")}  # 파라미터는 모든 부품이 볼 수 있다
                elif L["kind"] == "fill":
                    new = _fill_feats(L, _fill_faces(doc, built, L))
                    old = [f for f in p["features"] if f.get("ctx") == L["id"]]
                    if [(f["op"], f["params"]["pts"], f["params"]["z"], f["params"]["depth"]) for f in old] != \
                       [(f["op"], f["params"]["pts"], f["params"]["z"], f["params"]["depth"]) for f in new]:
                        at = next((k for k, f in enumerate(p["features"]) if f.get("ctx") == L["id"]), len(p["features"]))
                        rest = [f for f in p["features"] if f.get("ctx") != L["id"]]
                        at = min(at, len(rest))
                        p["features"] = rest[:at] + new + rest[at:]
                        _fix_first(p)
                        changed.add(i)
                else:
                    raise RuntimeError(f"모르는 연결: {L['kind']}")
            except Exception as e:
                errs.setdefault(p["name"], []).append(f"{L.get('id')}: {e}")
    return changed, errs


def _fix_first(part):
    """맨 앞 모양 피처는 새 입체(op 없음 · union), 그 뒤 빈자리 첫 피처는 union."""
    seen = False
    for f in part["features"]:
        if f.get("suppressed") or M.FEATURES.get(f["type"], (None, None, None))[2] is not True:
            continue
        if not seen:
            if f.get("op") in ("cut", "intersect"):
                f["op"] = "union"
            seen = True


def rebuild(doc):
    """문서 전체 다시 만들기 + 조립 안 설계 따라 고치기(바뀐 것이 없을 때까지, 최대 MAX_PASS 번).
    돌려줌 (built, env, log) — log = {"passes", "changed": [부품 이름], "errors": {…}}."""
    built, env, perrs, merrs = M.rebuild_doc(doc)
    log = {"passes": 0, "changed": [], "errors": {}}
    for k in range(MAX_PASS):
        ch, errs = update(doc, built)
        log["errors"] = errs
        if not ch:
            break
        log["passes"] = k + 1
        env, _ = M.eval_params(doc)
        for i in sorted(ch):
            built[i] = M.rebuild(doc["parts"][i], env=env)
            log["changed"].append(doc["parts"][i]["name"])
        A.solve(doc, built, env)
    return built, env, log


def link_face(doc, built, part, lid, src, face_idx):
    """옆 부품 src 의 face_idx 번 면(자기 좌표)을 참조로 건다 — 파라미터 lid_cx … 가 생긴다."""
    raw = built[_pidx(doc, src)][0]
    L = {"id": lid, "kind": "face", "src": src, "face": M.face_ref(raw, face_idx)}
    part.setdefault("ctx", []).append(L)
    return L


def link_fill(part, lid, src, z, win, z0, depth, gap=0.0):
    L = {"id": lid, "kind": "fill", "src": src, "z": z, "win": list(win), "z0": z0, "depth": depth, "gap": gap}
    part.setdefault("ctx", []).append(L)
    return L


def new_in_context(doc, name, material="미지정"):
    """조립 좌표 그대로 쓰는 새 부품(빈 피처)."""
    p = M.new_part(name); p["material"] = material; p["in_context"] = True
    doc["parts"].append(p)
    return p


# ───────── 구속 걸 때 간섭 바로 보기 ─────────
def _hits(doc, built, i, min_gap):
    S = X._solids(doc, built, True)
    if S[i] is None:
        return []
    bi = X._bb(S[i]); out = []
    for j, s in enumerate(S):
        if j == i or s is None:
            continue
        bj = X._bb(s)
        if X._box_gap(bi, bj) >= min_gap:
            continue
        r = X.pair_gap(S[i], s, min_gap, bi, bj)
        if r["kind"] in ("겹침", "맞닿음", "틈 부족"):
            out.append({"with": doc["parts"][j]["name"], "kind": r["kind"], "gap": r["gap"], "vol": r["vol"]})
    return sorted(out, key=lambda r: ({"겹침": 0, "틈 부족": 1, "맞닿음": 2}[r["kind"]], -r["vol"]))


def mate_checked(doc, built, kind, base, move, env=None, min_gap=0.3, strict=False, **kw):
    """구속 하나를 걸고 다시 맞춘 뒤, 움직인 부품의 겹침 · 틈 부족 · 맞닿음을 바로 돌려준다.
    돌려줌 {"mate", "errors", "hits", "new": 구속 전엔 없던 겹침, "undone": strict 로 되돌렸는지, "s"}."""
    t0 = time.time()
    env = env if env is not None else M.eval_params(doc)[0]
    i = A._idx(doc, move)
    before = {h["with"] for h in _hits(doc, built, i, min_gap) if h["kind"] == "겹침"}
    keep = [copy.deepcopy(p["placement"]) for p in doc["parts"]]
    m = A.add(doc, kind, base, move, **kw)
    errs = A.solve(doc, built, env)
    hits = _hits(doc, built, i, min_gap)
    new = [h for h in hits if h["kind"] == "겹침" and h["with"] not in before]
    undone = False
    if strict and new:
        doc["mates"].pop()
        for p, pl in zip(doc["parts"], keep):
            p["placement"] = pl
        undone = True
    return {"mate": m, "errors": errs, "hits": hits, "new": new, "undone": undone, "s": round(time.time() - t0, 2)}


# ───────── 분해도 · BOM → PLM ─────────
def plm_pack(doc, built, env=None, gap=5.0, seq=None, by="김호철"):
    """BOM 줄마다 분해 순서 · 빼는 방향 · 벌린 자리를 붙이고 doc["plm"]["asm"] 에 둔다 → hutia_plm.commit 기록.
    seq 를 주면 그 분해 순서를 쓴다(없으면 hutia_asm_ext.disassembly)."""
    import hutia_plm as P
    t0 = time.time()
    seq = seq if seq is not None else X.disassembly(doc, built)
    off = X.explode_seq(doc, built, seq, gap=gap)
    order = {o["part"]: (k + 1, o["dir"]) for k, o in enumerate(seq.get("order", []))}
    rows = P.bom(doc, built)
    for r in rows:
        nm = r.get("name")
        if nm in order:
            r["explode_order"], r["explode_dir"] = order[nm][0], [round(v, 3) for v in order[nm][1]]
        if nm in off:
            r["explode_at"] = [round(float(v), 3) for v in off[nm]]
    pack = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "by": by, "rows": rows,
            "explode": {k: [round(float(v), 3) for v in d] for k, d in off.items()},
            "order": [o["part"] for o in seq.get("order", [])], "stuck": seq.get("stuck", []), "s": None}
    doc.setdefault("plm", {})["asm"] = pack
    log = P.commit(doc, env, by=by)
    pack["s"] = round(time.time() - t0, 2)
    return pack, log


def exploded_solids(doc, built, pack):
    """plm_pack 의 벌린 자리대로 옮긴 부품 입체 목록(그림 · 내보내기용)."""
    out = []
    for i, p in enumerate(doc["parts"]):
        s = A._placed(doc, i, built) if built[i][0] is not None else None
        if s is None or p.get("hidden"):
            continue
        d = pack["explode"].get(p["name"], [0, 0, 0])
        out.append((p["name"], s.translate(cq.Vector(*d))))
    return out
