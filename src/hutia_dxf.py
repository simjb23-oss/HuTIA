# 휴티아 DXF / DWG 읽기 · 쓰기 (계산만, 화면 없음) — ezdxf(MIT) 사용, GPL 코드 없음
# import_dxf(path)          → 2D 요소 목록(dict). 단위($INSUNITS)는 mm 로 바꾼다. INSERT 블록은 풀어서(변환 적용) 넣는다.
# dxf_to_sketch(path, ...)  → hutia_sketch.Sketch. 끝점이 tol(0.001mm) 안이면 일치 구속.
# sketch_to_dxf(sk, path)   → 스케치를 DXF(또는 DWG)로 쓴다. 다시 읽으면 같은 요소가 나온다(왕복).
# DWG 는 ODA File Converter(ODAFileConverter.exe)가 있을 때만 된다(ezdxf.addons.odafc).
#
# 요소 dict 모양(좌표는 mm, 각도는 도, 호는 a0→a1 반시계):
#   {"type": "line",   "layer": L, "p0": (x, y), "p1": (x, y)}
#   {"type": "arc",    "layer": L, "c": (x, y), "r": r, "a0": 도, "a1": 도}
#   {"type": "circle", "layer": L, "c": (x, y), "r": r}
#   {"type": "spline", "layer": L, "pts": [(x, y)…], "closed": bool, "fit": bool}   # fit=False 면 제어점 곡선을 잘게 나눈 점(근사)
#   {"type": "point",  "layer": L, "p": (x, y)}
import glob
import math
import os
import shutil

from hutia_sketch import Sketch

DWG_MSG = "DWG는 ODA File Converter(무료) 설치가 필요합니다"
TOL = 0.001  # mm — 끝점 일치 판정


class DxfError(Exception):
    pass


# ── DWG(ODA File Converter) ──
def find_oda():
    """ODAFileConverter.exe 경로. PATH → C:\\Program Files\\ODA\\ 아래 순서로 찾는다. 없으면 None."""
    p = shutil.which("ODAFileConverter") or shutil.which("ODAFileConverter.exe")
    if p:
        return p
    for root in (r"C:\Program Files\ODA", r"C:\Program Files (x86)\ODA"):
        hits = sorted(glob.glob(os.path.join(root, "**", "ODAFileConverter.exe"), recursive=True))
        if hits:
            return hits[-1]  # 가장 새 판(이름순 끝)
    return None


def _odafc():
    exe = find_oda()
    if not exe:
        raise DxfError(DWG_MSG)
    import ezdxf
    from ezdxf.addons import odafc
    ezdxf.options.set("odafc-addon", "win_exec_path", exe)
    return odafc


def _is_dwg(path):
    return str(path).lower().endswith(".dwg")


def _read_doc(path):
    if not os.path.exists(path):
        raise DxfError(f"파일이 없습니다: {path}")
    if _is_dwg(path):
        return _odafc().readfile(path)
    import ezdxf
    try:
        return ezdxf.readfile(path)
    except IOError:
        raise
    except Exception:
        from ezdxf import recover  # 조금 깨진 DXF 도 살려 읽기
        doc, _ = recover.readfile(path)
        return doc


def _save_doc(doc, path):
    if _is_dwg(path):
        _odafc().export_dwg(doc, path, replace=True)
    else:
        doc.saveas(path)
    return path


# ── 읽기 ──
def unit_factor(doc):
    """$INSUNITS → mm 배율. 0(단위 없음)은 mm 로 본다."""
    from ezdxf import units
    u = doc.header.get("$INSUNITS", 0) or 0
    if u in (0, units.MM):
        return 1.0
    try:
        return float(units.conversion_factor(u, units.MM))
    except Exception:
        return 1.0


def _xy(v, k):
    return (float(v[0]) * k, float(v[1]) * k)


def _layer(e, parent):
    lay = e.dxf.get("layer", "0") or "0"
    return parent if (parent and lay == "0") else lay  # 블록 안 「0」 레이어는 INSERT 레이어를 따른다


def _arc_of(e, k, layer):
    """ARC(OCS 포함) → 반시계 호 dict."""
    ocs = e.ocs()
    c = ocs.to_wcs(e.dxf.center)
    s, t = e.start_point, e.end_point  # WCS
    if e.dxf.extrusion[2] < 0:  # 뒤집힌 OCS 면 XY 에서 돌아가는 방향이 반대
        s, t = t, s
    a0 = math.degrees(math.atan2(s[1] - c[1], s[0] - c[0]))
    a1 = math.degrees(math.atan2(t[1] - c[1], t[0] - c[0]))
    return {"type": "arc", "layer": layer, "c": _xy(c, k), "r": float(e.dxf.radius) * k, "a0": a0, "a1": a1}


def _spline_of(e, k, layer):
    fit = [_xy(p, k) for p in e.fit_points]
    closed = bool(e.closed)
    if len(fit) >= 2:
        if len(fit) > 2 and math.dist(fit[0], fit[-1]) < TOL * k:
            fit[-1] = fit[0]; closed = True
        elif closed and len(fit) > 2:
            fit.append(fit[0])
        return {"type": "spline", "layer": layer, "pts": fit, "closed": closed, "fit": True}
    bs = e.construction_tool()
    n = max(16, 4 * len(e.control_points))
    pts = [_xy(p, k) for p in bs.approximate(n)]
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < TOL * k:
        pts[-1] = pts[0]; closed = True
    return {"type": "spline", "layer": layer, "pts": pts, "closed": closed, "fit": False}


def _ellipse_of(e, k, layer, n=32):
    ratio = float(e.dxf.ratio)
    ct = e.construction_tool()
    full = abs((e.dxf.end_param - e.dxf.start_param) % (2 * math.pi)) < 1e-9 or abs(e.dxf.end_param - e.dxf.start_param - 2 * math.pi) < 1e-9
    if abs(ratio - 1) < 1e-9 and abs(e.dxf.extrusion[2]) > 0.999999:  # 사실은 원 · 호
        c = _xy(ct.center, k); r = ct.major_axis.magnitude * k
        if full:
            return {"type": "circle", "layer": layer, "c": c, "r": r}
        s, t = e.start_point, e.end_point
        if e.dxf.extrusion[2] < 0:
            s, t = t, s
        return {"type": "arc", "layer": layer, "c": c, "r": r,
                "a0": math.degrees(math.atan2(s[1] - ct.center[1], s[0] - ct.center[0])),
                "a1": math.degrees(math.atan2(t[1] - ct.center[1], t[0] - ct.center[0]))}
    p0 = float(e.dxf.start_param); p1 = float(e.dxf.end_param)
    if full:
        p1 = p0 + 2 * math.pi
    elif p1 <= p0:
        p1 += 2 * math.pi
    m = n if full else max(8, int(n * (p1 - p0) / (2 * math.pi)))
    pts = [_xy(v, k) for v in ct.vertices([p0 + (p1 - p0) * i / m for i in range(m + 1)])]
    if full:
        pts[-1] = pts[0]
    return {"type": "spline", "layer": layer, "pts": pts, "closed": full, "fit": False}


def _walk(ents, k, out, parent=None, depth=0):
    for e in ents:
        t = e.dxftype()
        lay = _layer(e, parent)
        try:
            if t == "LINE":
                out.append({"type": "line", "layer": lay, "p0": _xy(e.dxf.start, k), "p1": _xy(e.dxf.end, k)})
            elif t == "ARC":
                out.append(_arc_of(e, k, lay))
            elif t == "CIRCLE":
                c = e.ocs().to_wcs(e.dxf.center)
                out.append({"type": "circle", "layer": lay, "c": _xy(c, k), "r": float(e.dxf.radius) * k})
            elif t in ("LWPOLYLINE", "POLYLINE"):
                if t == "POLYLINE" and (e.is_poly_face_mesh or e.is_polygon_mesh):
                    continue
                sub = []
                _walk(e.virtual_entities(), k, sub, lay, depth + 1)  # bulge → ARC, 곧은 칸 → LINE
                for s in sub:
                    s["layer"] = lay
                out += sub
            elif t == "SPLINE":
                out.append(_spline_of(e, k, lay))
            elif t == "ELLIPSE":
                out.append(_ellipse_of(e, k, lay))
            elif t == "POINT":
                out.append({"type": "point", "layer": lay, "p": _xy(e.dxf.location, k)})
            elif t == "INSERT":
                if depth > 16:
                    continue
                _walk(e.virtual_entities(), k, out, lay, depth + 1)  # 위치 · 회전 · 배율 · 배열(MINSERT) 적용
        except Exception:
            continue  # 못 읽는 요소 하나 때문에 전체를 버리지 않는다
    return out


def import_dxf(path, layers=None):
    """DXF(또는 DWG) → 2D 요소 목록(mm). layers 를 주면 그 레이어만."""
    doc = _read_doc(path)
    k = unit_factor(doc)
    out = _walk(doc.modelspace(), k, [])
    if layers:
        keep = set(layers)
        out = [e for e in out if e["layer"] in keep]
    return out


def ent_length(e):
    """요소 길이(mm) — 왕복 검사용."""
    t = e["type"]
    if t == "line":
        return math.dist(e["p0"], e["p1"])
    if t == "circle":
        return 2 * math.pi * e["r"]
    if t == "arc":
        span = (e["a1"] - e["a0"]) % 360.0 or 360.0
        return math.radians(span) * e["r"]
    if t == "spline":
        p = e["pts"]
        return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
    return 0.0


def ent_ends(e):
    """열린 요소의 두 끝 좌표."""
    t = e["type"]
    if t == "line":
        return [e["p0"], e["p1"]]
    if t == "arc":
        c, r = e["c"], e["r"]
        return [(c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a))) for a in (e["a0"], e["a1"])]
    if t == "spline" and not e["closed"]:
        return [e["pts"][0], e["pts"][-1]]
    return []


# ── DXF → 스케치 ──
def elements_to_sketch(ents, tol=TOL, shift=(0.0, 0.0)):
    """요소 목록 → Sketch. 도형마다 제 점을 가지고, 끝점이 tol 안이면 「coincident」 구속(무리 하나에 n-1 개).
    sk.dxf_layers = {("l"|"c"|"s"|"p", 번호): 레이어} 를 덧붙인다(Sketch 저장 dict 에는 안 들어감)."""
    sk = Sketch()
    lay = {}
    ends = []  # 끝점 번호(일치 판정 대상)
    dx, dy = shift
    P = lambda p: (p[0] - dx, p[1] - dy)
    for e in ents:
        t = e["type"]
        if t == "line":
            a, b = P(e["p0"]), P(e["p1"])
            if math.dist(a, b) < 1e-12:
                continue
            i = sk.line(a[0], a[1], b[0], b[1]); lay[("l", i)] = e["layer"]; ends += list(sk.lines[i])
        elif t == "arc":
            (x0, y0), (x1, y1) = [P(q) for q in ent_ends(e)]
            c = P(e["c"])
            i = sk.arc(c[0], c[1], x0, y0, x1, y1)
            ci, pa, pb = sk.arcs[i]
            sk.circles[ci][1] = float(e["r"])
            lay[("c", ci)] = e["layer"]; ends += [pa, pb]
        elif t == "circle":
            c = P(e["c"])
            i = sk.circle(c[0], c[1], e["r"]); lay[("c", i)] = e["layer"]
        elif t == "spline":
            pts = [P(q) for q in e["pts"]]
            if e["closed"] and len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-9:
                pts = pts[:-1]
            ids = [sk.point(x, y) for x, y in pts]
            if len(ids) < 2:
                continue
            sk.splines.append(ids + [ids[0]] if (e["closed"] and len(ids) > 2) else ids)
            i = len(sk.splines) - 1; lay[("s", i)] = e["layer"]
            if not e["closed"]:
                ends += [ids[0], ids[-1]]
        elif t == "point":
            p = P(e["p"]); i = sk.point(p[0], p[1]); lay[("p", i)] = e["layer"]; ends.append(i)
    # 일치 구속: 격자 칸으로 가까운 끝점만 견준다, 무리(union-find)마다 첫 점에 잇기
    par = {p: p for p in ends}

    def root(p):
        while par[p] != p:
            par[p] = par[par[p]]; p = par[p]
        return p
    cell = {}
    g = max(tol, 1e-9)
    for p in ends:
        x, y = sk.pts[p]
        cx, cy = int(math.floor(x / g)), int(math.floor(y / g))
        for ix in (cx - 1, cx, cx + 1):
            for iy in (cy - 1, cy, cy + 1):
                for q in cell.get((ix, iy), ()):
                    if math.dist(sk.pts[p], sk.pts[q]) <= tol:
                        ra, rb = root(p), root(q)
                        if ra != rb:
                            par[max(ra, rb)] = min(ra, rb)
                            sk.add("coincident", q, p)
        cell.setdefault((cx, cy), []).append(p)
    sk.dxf_layers = lay
    return sk


def dxf_to_sketch(path, tol=TOL, layers=None, origin=None):
    """DXF(또는 DWG) → Sketch. origin=(x, y) 를 주면 그 점을 스케치 원점으로 옮긴다."""
    ents = import_dxf(path, layers=layers)
    return elements_to_sketch(ents, tol=tol, shift=origin or (0.0, 0.0))


# ── 스케치 → DXF ──
def sketch_elements(sk):
    """Sketch → 요소 목록(mm). 도형이 쓰지 않는 외톨이 점은 POINT 로."""
    lay = getattr(sk, "dxf_layers", {}) or {}
    out, used = [], set()
    for i, (a, b) in enumerate(sk.lines):
        out.append({"type": "line", "layer": lay.get(("l", i), "0"), "p0": tuple(sk.pts[a]), "p1": tuple(sk.pts[b])}); used |= {a, b}
    arc_c = set()
    for ci, a, b in sk.arcs:
        c = sk.pts[sk.circles[ci][0]]; A, B = sk.pts[a], sk.pts[b]
        out.append({"type": "arc", "layer": lay.get(("c", ci), "0"), "c": tuple(c), "r": float(sk.circles[ci][1]),
                    "a0": math.degrees(math.atan2(A[1] - c[1], A[0] - c[0])), "a1": math.degrees(math.atan2(B[1] - c[1], B[0] - c[0]))})
        arc_c.add(ci); used |= {a, b, sk.circles[ci][0]}
    for i, (c, r) in enumerate(sk.circles):
        used.add(c)
        if i not in arc_c:
            out.append({"type": "circle", "layer": lay.get(("c", i), "0"), "c": tuple(sk.pts[c]), "r": float(r)})
    for i, q in enumerate(sk.splines):
        closed = len(q) > 2 and q[0] == q[-1]
        out.append({"type": "spline", "layer": lay.get(("s", i), "0"), "pts": [tuple(sk.pts[k]) for k in q], "closed": closed, "fit": True})
        used |= set(q)
    for i, p in enumerate(sk.pts):
        if i not in used:
            out.append({"type": "point", "layer": lay.get(("p", i), "0"), "p": tuple(p)})
    return out


def export_elements(ents, path, version="R2010"):
    """요소 목록 → DXF/DWG 파일(mm, $INSUNITS=4)."""
    import ezdxf
    from ezdxf import units
    doc = ezdxf.new(version)
    doc.units = units.MM
    doc.header["$MEASUREMENT"] = 1
    msp = doc.modelspace()
    for e in ents:
        L = e.get("layer") or "0"
        if L not in doc.layers:
            doc.layers.add(L)
        a = {"layer": L}
        t = e["type"]
        if t == "line":
            msp.add_line(e["p0"], e["p1"], dxfattribs=a)
        elif t == "arc":
            msp.add_arc(e["c"], e["r"], e["a0"], e["a1"], dxfattribs=a)
        elif t == "circle":
            msp.add_circle(e["c"], e["r"], dxfattribs=a)
        elif t == "spline":
            pts = list(e["pts"])
            if len(pts) == 2:
                msp.add_line(pts[0], pts[1], dxfattribs=a)
            elif len(pts) > 2:
                if e.get("closed") and math.dist(pts[0], pts[-1]) > 1e-12:
                    pts.append(pts[0])
                msp.add_spline(fit_points=pts, dxfattribs=a)
        elif t == "point":
            msp.add_point(e["p"], dxfattribs=a)
    return _save_doc(doc, path)


def sketch_to_dxf(sk, path, version="R2010"):
    """Sketch → DXF(또는 .dwg 면 DWG). 돌려주는 값: 경로."""
    return export_elements(sketch_elements(sk), path, version)
