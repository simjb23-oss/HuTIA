# 휴티아 3D 공차 · 주석(FTA, 카티아 Functional Tolerancing & Annotation) + 공차 쌓임 분석 (주철민)
# 부품의 3D 면에 치수 · 기하공차 · 데이텀을 붙여 part["fta"] 에 적는다 → .hutia 에 그대로 저장된다.
# 2D 도면(hutia_drawing_auto.auto_part_sheet)은 DA.use_fta(part) 로 이 공차를 읽어 같은 글이 나온다(글 만드는 함수도 같은 DA.tol_text).
#   auto_annotate(doc, 부품)      → 면을 찾아 주석 목록을 만든다(높이 · 바깥 Ø · 안지름 Ø · 속 깊이 · 벽 · 바닥 + 평면도 · 평행도 ·
#                                   흔들림 · 직각도 · 동심도 · 위치도 + 데이텀 A 바닥면 · B 바깥 지름 축). 값은 도면과 같은 규칙(2768-m/K).
#   set_tol(doc, 부품, 열쇠, 공차)  → 치수 공차 바꾸기(숫자 = ±, (위, 아래) = 비대칭, None = 일반 공차)
#   set_gdt(doc, 부품, 열쇠, 값)    → 기하공차 값 바꾸기
#   refresh(doc, 부품)             → 모양이 바뀐 뒤 면을 다시 찾아 값 · 글을 고침(못 찾으면 status="끊김")
#   tols(part)                     → DA 가 읽는 {열쇠: 공차, "gdt:종류": 값}
#   stackup(doc, "드럼", "스트레이너") → 드럼 안지름 ↔ 스트레이너 바깥 지름 틈(반경) 최악값 · RSS, 0 이하 가능하면 경고
#   stack_lines(st) · export_csv(st, 경로)
# 주석 한 줄 = {"id": "FTA.3", "kind": "dim"|"gdt"|"datum", "key", "text", "value", "tol", "datums", "dia",
#               "face": {"type": "cyl"|"plane", …}, "anchor": [x, y, z](부품 좌표), "status": "ok"|"끊김"}
import csv
import math

import hutia_drawing as D
import hutia_drawing_auto as DA
import hutia_model as M

DIMS = [("height", "높이 "), ("outer_d", "바깥 Ø"), ("bore_d", "안지름 Ø"), ("depth", "속 깊이 "), ("wall", "벽 t"), ("floor", "바닥 t")]
DIM_LABEL = dict(DIMS)
ASM_ECC = 0.05   # 조립 중심 어긋남(반경, mm) — 축 구멍 끼움 틈 + 놓임. 기본은 가정값, stackup(asm_ecc=) 로 바꾼다


# ───────── 면 찾기 ─────────
def _part(doc, part):
    if isinstance(part, dict):
        return part
    if isinstance(part, int):
        return doc["parts"][part]
    return next(p for p in doc["parts"] if p["name"] == part)


def _solid(doc, part):
    env, _ = M.eval_params(doc)
    s, errs, _ = M.rebuild(part, env=env)
    part.pop("_ctx", None)
    if s is None:
        raise ValueError(f"{part['name']} 을 만들지 못했습니다: {next(iter(errs.values()), '')}")
    return s


def faces(solid):
    """축이 Z 인 원통 면 · Z 방향 평면을 골라 정리. 돌려줌 = {"bb", "cx", "cy", "cyl": [(지름, 바깥?, z0, z1, 번호)…], "plane": [(z, 법선 z, 번호, 넓이)…]}."""
    v = solid.val(); bb = v.BoundingBox()
    cx, cy = bb.center.x, bb.center.y
    cyl, pln = [], []
    for i, f in enumerate(v.Faces()):
        t = f.geomType()
        if t == "CYLINDER":
            c = f._geomAdaptor().Cylinder(); ax = c.Axis(); d = ax.Direction()
            if abs(abs(d.Z()) - 1) > 1e-6:
                continue
            loc = ax.Location()
            on = abs(loc.X() - cx) < 1e-3 and abs(loc.Y() - cy) < 1e-3
            p = f.Vertices()[0].Center()
            n = f.normalAt(p)
            rx, ry = p.x - loc.X(), p.y - loc.Y()
            outer = (n.x * rx + n.y * ry) > 0
            fb = f.BoundingBox()
            cyl.append((round(2 * c.Radius(), 6), outer, fb.zmin, fb.zmax, i, on, (loc.X(), loc.Y())))
        elif t == "PLANE":
            n = f.normalAt(f.Center())
            if abs(abs(n.z) - 1) < 1e-6:
                pln.append((round(f.Center().z, 6), 1 if n.z > 0 else -1, i, f.Area()))
    return {"bb": bb, "cx": cx, "cy": cy, "cyl": cyl, "plane": pln}


def measure(solid):
    """도면과 같은 기준의 명목값 + 면 — {"height", "outer_d", "bore_d", "depth", "wall", "floor"} 와 면 고르개."""
    F = faces(solid); bb = F["bb"]
    out = {"height": (round(bb.zlen, 6), {"type": "plane", "normal": -1, "z": round(bb.zmin, 6), "pair": round(bb.zmax, 6)},
                      [F["cx"] + bb.xlen / 2, F["cy"], bb.zmin + bb.zlen / 2])}
    ft = D.features(solid)
    axisym = bool(ft["outer"]) and abs(bb.xlen - bb.ylen) < 1e-3 * max(bb.xlen, 1)
    oc = [c for c in F["cyl"] if c[1] and c[5]]
    d_out = max(ft["outer"], key=lambda o: o[0])[0] if axisym else None
    if d_out:
        z = max((c for c in oc if abs(c[0] - d_out) < 1e-3), key=lambda c: c[3] - c[2], default=None)
        out["outer_d"] = (round(d_out, 6), {"type": "cyl", "outer": True, "d": round(d_out, 6)},
                          [F["cx"] + d_out / 2, F["cy"], (z[2] + z[3]) / 2 if z else bb.center.z])
    ic = sorted([c for c in F["cyl"] if not c[1] and c[5] and d_out and c[0] >= 0.5 * d_out], key=lambda c: -c[0])
    if ic:
        bore = ic[0][0]
        out["bore_d"] = (bore, {"type": "cyl", "outer": False, "d": bore}, [F["cx"] - bore / 2, F["cy"], ic[0][3] - 0.12 * (ic[0][3] - ic[0][2])])
        out["wall"] = (round((d_out - bore) / 2, 6), {"type": "cyl_pair", "d": [d_out, bore]}, [F["cx"] + (d_out + bore) / 4, F["cy"], bb.zmax])
        fl = [p for p in F["plane"] if p[1] == 1 and bb.zmin + 1e-6 < p[0] < bb.zmax - 1e-6]
        if fl:
            zf = max(fl, key=lambda p: p[3])[0]
            out["depth"] = (round(bb.zmax - zf, 6), {"type": "plane", "normal": 1, "z": zf, "pair": round(bb.zmax, 6)},
                            [F["cx"], F["cy"], (zf + bb.zmax) / 2])
            out["floor"] = (round(zf - bb.zmin, 6), {"type": "plane", "normal": 1, "z": zf, "pair": round(bb.zmin, 6)},
                            [F["cx"] + bore / 4, F["cy"], (zf + bb.zmin) / 2])
    holes = D._group_holes(ft["holes"])
    return out, F, ft, axisym, d_out, holes


def _gdt_text(kind, tol, datums=(), dia=False):
    t = ("Ø" if dia else "") + DA._n(tol)
    return f"{DA.SYM_NAMES[kind]} {t}" + (" | " + " | ".join(datums) if datums else "")


def _dim_text(a):
    return DIM_LABEL[a["key"]] + DA.tol_text(a["value"], a.get("tol"))


def _text(a):
    if a["kind"] == "dim":
        return _dim_text(a)
    if a["kind"] == "gdt":
        return _gdt_text(a["key"], a["value"], a.get("datums", ()), a.get("dia", False))
    return f"{a['letter']} {a['name']}"


# ───────── 주석 만들기 · 고치기 ─────────
def auto_annotate(doc, part, keep_user=True):
    """면을 찾아 주석을 붙인다. keep_user=True 면 사람이 바꾼 공차(user=True)는 그대로 둔다. 돌려줌 = 주석 목록."""
    part = _part(doc, part)
    solid = _solid(doc, part)
    meas, F, ft, axisym, d_out, holes = measure(solid)
    bb = F["bb"]; L = max(bb.xlen, bb.ylen)
    old = {(a["kind"], a["key"]): a for a in part.get("fta", [])}
    anns = []

    def put(kind, key, **kw):
        a = {"id": f"FTA.{len(anns) + 1}", "kind": kind, "key": key, "status": "ok"}
        a.update(kw)
        o = old.get((kind, key))
        if keep_user and o and o.get("user"):
            for k in ("tol", "value" if kind == "gdt" else None):
                if k:
                    a[k] = o.get(k)
            a["user"] = True
        a["text"] = _text(a)
        anns.append(a)

    # 데이텀
    put("datum", "A", letter="A", name="바닥면", face={"type": "plane", "normal": -1, "z": round(bb.zmin, 6)},
        anchor=[F["cx"] + 0.2 * bb.xlen, F["cy"], bb.zmin])
    if axisym:
        put("datum", "B", letter="B", name="바깥 지름 축", face={"type": "cyl", "outer": True, "d": round(d_out, 6)},
            anchor=list(meas["outer_d"][2]))
    # 치수
    for key, _ in DIMS:
        if key in meas:
            v, face, anc = meas[key]
            put("dim", key, value=v, tol=None, face=face, anchor=[round(x, 4) for x in anc])
    # 기하공차(도면과 같은 기본값)
    put("gdt", "flatness", value=DA.flat_tol(L), datums=[], dia=False, face={"type": "plane", "normal": -1, "z": round(bb.zmin, 6)},
        anchor=[F["cx"] - 0.3 * bb.xlen, F["cy"], bb.zmin])
    put("gdt", "parallelism", value=2 * DA.flat_tol(L), datums=["A"], dia=False, face={"type": "plane", "normal": 1, "z": round(bb.zmax, 6)},
        anchor=[F["cx"] + 0.45 * bb.xlen, F["cy"], bb.zmax])
    if axisym:
        put("gdt", "runout", value=DA.RUNOUT_K, datums=["B"], dia=False, face={"type": "cyl", "outer": True, "d": round(d_out, 6)},
            anchor=[F["cx"] - d_out / 2, F["cy"], bb.zmin + 0.5 * bb.zlen])
        put("gdt", "perpendicularity", value=DA.perp_tol(bb.zlen), datums=["A"], dia=True, face={"type": "cyl", "outer": True, "d": round(d_out, 6)},
            anchor=[F["cx"], F["cy"] + d_out / 2, bb.zmax])
    conc = pos = False
    for dia, pts, z0, z1 in holes[:5]:
        center = len(pts) == 1 and abs(pts[0][0] - F["cx"]) < 1e-3 and abs(pts[0][1] - F["cy"]) < 1e-3
        if center and d_out and dia >= 0.5 * d_out:
            continue   # 안지름(속) — 치수 bore_d 가 맡음
        if center and axisym and not conc:
            conc = True
            put("gdt", "concentricity", value=0.05, datums=["B"], dia=True, face={"type": "cyl", "outer": False, "d": round(dia, 6), "at": "center"},
                anchor=[F["cx"] + dia / 2, F["cy"], z0])
        elif len(pts) > 1 and not pos:
            pos = True
            put("gdt", "position", value=0.2, datums=["A", "B"] if axisym else ["A"], dia=True,
                face={"type": "cyl", "outer": False, "d": round(dia, 6), "n": len(pts)}, anchor=[pts[0][0], pts[0][1], z0])
    part["fta"] = anns
    return anns


def _find(part, key, kind=None):
    a = next((a for a in part.get("fta", []) if a["key"] == key and (kind is None or a["kind"] == kind)), None)
    if a is None:
        raise KeyError(f"{part['name']} 에 3D 주석 「{key}」 가 없습니다 — auto_annotate 먼저")
    return a


def set_tol(doc, part, key, tol):
    """치수 공차 — 숫자 = ±, (위, 아래) = 비대칭(예: (0.2, 0)), None = 일반 공차(2768-m)."""
    part = _part(doc, part)
    a = _find(part, key, "dim")
    if isinstance(tol, (tuple, list)):
        up, lo = float(tol[0]), float(tol[1])
        if up < lo:
            raise ValueError("위 공차가 아래 공차보다 작습니다")
        tol = [up, lo]
    elif tol is not None:
        tol = abs(float(tol))
    a["tol"] = tol; a["user"] = tol is not None; a["text"] = _text(a)
    return a


def set_gdt(doc, part, key, value):
    part = _part(doc, part)
    a = _find(part, key, "gdt")
    if float(value) <= 0:
        raise ValueError("기하공차 값은 0 보다 커야 합니다")
    a["value"] = float(value); a["user"] = True; a["text"] = _text(a)
    return a


def refresh(doc, part):
    """모양이 바뀐 뒤 면을 다시 찾아 값을 고친다(사람이 정한 공차는 유지). 사라진 면의 주석은 status="끊김" 으로 남긴다."""
    part = _part(doc, part)
    before = {(a["kind"], a["key"]): a for a in part.get("fta", [])}
    now = auto_annotate(doc, part, keep_user=True)
    have = {(a["kind"], a["key"]) for a in now}
    for k, a in before.items():
        if k not in have:
            a = dict(a, status="끊김", id=f"FTA.{len(now) + 1}")
            now.append(a)
    part["fta"] = now
    return now


def tols(part):
    """DA 가 읽는 값 — {치수 열쇠: 공차(사람이 정한 것만)} + {"gdt:종류": 값}."""
    out = {}
    for a in part.get("fta", []):
        if a.get("status") != "ok":
            continue
        if a["kind"] == "dim" and a.get("tol") is not None:
            out[a["key"]] = tuple(a["tol"]) if isinstance(a["tol"], list) else a["tol"]
        elif a["kind"] == "gdt":
            out["gdt:" + a["key"]] = a["value"]
    return out


def texts(part):
    """도면과 견줄 글 — (치수 글들, 기하공차 글들, 데이텀 글들)."""
    an = [a for a in part.get("fta", []) if a.get("status") == "ok"]
    return ([a["text"] for a in an if a["kind"] == "dim"], [a["text"] for a in an if a["kind"] == "gdt"],
            [a["text"] for a in an if a["kind"] == "datum"])


def limits(a):
    """치수 주석 → (아래 한계, 위 한계)."""
    t = a.get("tol")
    if t is None:
        t = DA.lin_tol(a["value"])
    if isinstance(t, (list, tuple)):
        return a["value"] + t[1], a["value"] + t[0]
    return a["value"] - t, a["value"] + t


# ───────── 공차 쌓임 ─────────
def stackup(doc, outer="드럼", inner="스트레이너", asm_ecc=ASM_ECC):
    """outer 안지름 ↔ inner 바깥 지름 사이 반경 틈. 기여 요소마다 (평균 반경 기여, ± 반쪽 폭).
    최악값 = 평균 - Σ반쪽, RSS = 평균 - √Σ반쪽². 동축 어긋남은 각 부품 원주 흔들림의 반(편심)과 조립 어긋남."""
    po, pi = _part(doc, outer), _part(doc, inner)
    for p in (po, pi):
        if not p.get("fta"):
            auto_annotate(doc, p)
    a_in = _find(po, "bore_d", "dim"); a_out = _find(pi, "outer_d", "dim")
    rows = []
    lo, hi = limits(a_in)
    rows.append({"no": 1, "name": f"{po['name']} 안지름", "part": po["name"], "fta": a_in["id"], "nominal": a_in["value"],
                 "tol": _tol_str(a_in), "sign": "+", "mean": (lo + hi) / 4, "half": (hi - lo) / 4})
    lo, hi = limits(a_out)
    rows.append({"no": 2, "name": f"{pi['name']} 바깥 지름", "part": pi["name"], "fta": a_out["id"], "nominal": a_out["value"],
                 "tol": _tol_str(a_out), "sign": "−", "mean": -(lo + hi) / 4, "half": (hi - lo) / 4})
    for p in (po, pi):
        r = next((a for a in p.get("fta", []) if a["kind"] == "gdt" and a["key"] == "runout" and a.get("status") == "ok"), None)
        if r:
            rows.append({"no": len(rows) + 1, "name": f"{p['name']} 원주 흔들림(편심 = 값/2)", "part": p["name"], "fta": r["id"],
                         "nominal": 0.0, "tol": f"{DA._n(r['value'])} (데이텀 B)", "sign": "±", "mean": 0.0, "half": r["value"] / 2})
    off = math.hypot((po.get("placement", {}).get("x", 0) or 0) - (pi.get("placement", {}).get("x", 0) or 0),
                     (po.get("placement", {}).get("y", 0) or 0) - (pi.get("placement", {}).get("y", 0) or 0))
    rows.append({"no": len(rows) + 1, "name": "조립 중심 어긋남(가정)" + (f" + 배치 {off:g}" if off else ""), "part": "조립",
                 "fta": "", "nominal": 0.0, "tol": f"±{DA._n(asm_ecc)}", "sign": "±", "mean": -off if off else 0.0, "half": float(asm_ecc)})
    mean = sum(r["mean"] for r in rows)
    wsum = sum(r["half"] for r in rows)
    rss = math.sqrt(sum(r["half"] ** 2 for r in rows))
    st = {"outer": po["name"], "inner": pi["name"], "rows": rows, "nominal_gap": round((a_in["value"] - a_out["value"]) / 2 - off, 6),
          "mean_gap": round(mean, 6), "worst_min": round(mean - wsum, 6), "worst_max": round(mean + wsum, 6),
          "rss_min": round(mean - rss, 6), "rss_max": round(mean + rss, 6), "warnings": []}
    if st["worst_min"] <= 0:
        st["warnings"].append(f"최악값으로 틈이 {st['worst_min']:+.3f} mm — 0 이하(닿거나 끼임)로 떨어질 수 있습니다")
    if st["rss_min"] <= 0:
        st["warnings"].append(f"RSS 로도 틈이 {st['rss_min']:+.3f} mm — 양산에서 닿는 것이 꽤 나옵니다")
    st["ok"] = not st["warnings"]
    return st


def _tol_str(a):
    t = a.get("tol")
    if t is None:
        return f"±{DA._n(DA.lin_tol(a['value']))} (2768-m)"
    if isinstance(t, (list, tuple)):
        f = lambda x: ("+" if x > 0 else "") + (DA._n(x) if x else "0")
        return f"{f(t[0])}/{f(t[1])}"
    return f"±{DA._n(t)}"


def stack_lines(st):
    out = [f"공차 쌓임 — {st['outer']} 안지름 ↔ {st['inner']} 바깥 지름 (반경 틈, mm)",
           "번호 | 기여 요소 | 명목 | 공차 | 부호 | 평균 기여 | ± 반쪽 | 주석"]
    for r in st["rows"]:
        out.append(f"{r['no']} | {r['name']} | {DA._n(r['nominal'])} | {r['tol']} | {r['sign']} | {r['mean']:+.4f} | ±{r['half']:.4f} | {r['fta']}")
    out.append(f"명목 틈 {st['nominal_gap']:.4f} · 평균 {st['mean_gap']:.4f}")
    out.append(f"최악값 {st['worst_min']:+.4f} ~ {st['worst_max']:+.4f} · RSS {st['rss_min']:+.4f} ~ {st['rss_max']:+.4f}")
    out.append("판정: " + ("통과" if st["ok"] else "경고 — " + " / ".join(st["warnings"])))
    return out


def export_csv(st, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["번호", "기여 요소", "부품", "명목", "공차", "부호", "평균 기여(mm)", "± 반쪽(mm)", "3D 주석"])
        for r in st["rows"]:
            w.writerow([r["no"], r["name"], r["part"], DA._n(r["nominal"]), r["tol"], r["sign"], f"{r['mean']:.4f}", f"{r['half']:.4f}", r["fta"]])
        w.writerow([])
        for k, t in (("nominal_gap", "명목 틈"), ("worst_min", "최악 최소"), ("worst_max", "최악 최대"), ("rss_min", "RSS 최소"), ("rss_max", "RSS 최대")):
            w.writerow(["", t, "", f"{st[k]:.4f}"])
        w.writerow(["", "판정", "", "통과" if st["ok"] else "경고", " / ".join(st["warnings"])])
    return path
