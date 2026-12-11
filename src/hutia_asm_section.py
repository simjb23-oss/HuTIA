# 휴티아 조립 단면 더(Sectioning) — 아무 방향 평면 · 두께 단면 · 단면 저장 · DXF 내보내기 (박철중 2026-12-11)
#   조립 작업대의 [단면](X · Y · Z 축 평면 하나, 화살표 끌기, 겹침 빨강)은 그대로 두고, 카티아 Sectioning 에서 비어 있던 것을 채운다.
#   - 고른 면으로: 3D 에서 고른 평면(부품 면)을 단면 평면으로 — 기운 면이면 기운 단면. 「옮김」 칸만큼 법선 방향으로 평행 이동.
#   - 두께 단면(Section Slice/Box): 두께 t > 0 이면 평면 앞뒤 t/2 사이만 남기고 양쪽 다 자른다(자른 면도 양쪽에).
#   - 반대쪽: 남기는 쪽을 뒤집는다.
#   - 단면 저장: doc["sections"] = [{"name", "o": [x,y,z], "n": [nx,ny,nz], "t": 두께, "flip": bool}] — 문서와 같이 저장되고 다시 불러 그 자리로.
#   - DXF 내보내기: 자른 면 윤곽을 평면 좌표(평면 위 u · v, mm)로 — 도면 · 금형 검토용. 부품마다 층(layer) 이름 = 부품 이름.
#   계산(cut · plane_of_face · to_dxf)은 창 없이도 된다. 화면은 hutia_asm_section_ui.
#   붙이기: hutia_app 의 조립 패널(asm_panel) 뒤에
#       try: import hutia_asm_section; hutia_asm_section.install(self)
#       except Exception as e: print("조립 단면 더를 못 붙임:", e)
import math

import cadquery as cq

import hutia_model as M

SEC_KEY = "sections"


def _unit(n):
    L = math.sqrt(sum(x * x for x in n))
    if L < 1e-12:
        raise ValueError("평면 법선이 0 입니다")
    return [x / L for x in n]


def plane_of_face(doc, built, pi, fidx):
    """놓인 부품 pi 의 면 fidx(평면) → (o, n) 조립 좌표. 평면이 아니면 오류."""
    s = M.placed(doc["parts"][pi], built[pi][0]).val()
    f = s.Faces()[fidx]
    if f.geomType() != "PLANE":
        raise ValueError("평면을 고르세요(곡면은 단면 평면이 될 수 없습니다)")
    c = f.Center(); n = f.normalAt(c)
    return [c.x, c.y, c.z], _unit([n.x, n.y, n.z])


def axis_plane(axis, at):
    return list(at), {"X": [1.0, 0.0, 0.0], "Y": [0.0, 1.0, 0.0], "Z": [0.0, 0.0, 1.0]}[axis.upper()]


def planes(o, n, t=0.0):
    """자르는 평면들 [(점, 법선)] — 두께 0 이면 하나, 아니면 앞뒤 둘."""
    n = _unit(n)
    if t and t > 0:
        h = t / 2.0
        return [([o[k] - n[k] * h for k in range(3)], n), ([o[k] + n[k] * h for k in range(3)], n)]
    return [(list(o), n)]


def _world_box(p, raw):
    try:
        import hutia_asm_perf as PF
        lo, hi = PF.world_box(p, raw)
        return lo, hi
    except Exception:
        bb = M.placed(p, raw).val().BoundingBox()
        return [bb.xmin, bb.ymin, bb.zmin], [bb.xmax, bb.ymax, bb.zmax]


def _crosses(lo, hi, o, n):
    """상자 꼭짓점이 평면 양쪽에 다 있나(닿기만 해도 참)."""
    d = [sum((c[k] - o[k]) * n[k] for k in range(3)) for c in
         [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]]
    return min(d) <= 1e-9 and max(d) >= -1e-9


def cut(doc, built, o, n, parts=None, overlap=True):
    """평면(o, n)으로 조립을 자른 결과 {"parts": [{"name", "faces", "area"}], "over": [{"a", "b", "area", "faces"}]}.
    parts = 자를 부품 이름들(없으면 보이는 부품 모두). faces 는 조립 좌표 cq.Face 목록."""
    n = _unit(n); on = cq.Vector(*o); nv = cq.Vector(*n)
    out = {"parts": [], "over": []}; got = []
    for i, p in enumerate(doc["parts"]):
        if i >= len(built) or built[i] is None or built[i][0] is None or p.get("hidden"):
            continue
        if parts is not None and p["name"] not in parts:
            continue
        raw = built[i][0]; lo, hi = _world_box(p, raw)
        if not _crosses(lo, hi, o, n):
            continue
        s = M.placed(p, raw).val()
        c = cq.Vector(*[(lo[k] + hi[k]) / 2 for k in range(3)]); q = c - nv * ((c - on).dot(nv))
        L = 2 * math.dist(lo, hi) + 10
        try:
            fs = [f for f in s.intersect(cq.Face.makePlane(L, L, basePnt=q, dir=nv)).Faces() if f.Area() > 1e-6]
        except Exception:
            fs = []
        if fs:
            out["parts"].append({"name": p["name"], "faces": fs, "area": round(sum(f.Area() for f in fs), 4)})
            got.append((p["name"], fs, cq.Compound.makeCompound(fs).BoundingBox()))
    if overlap:
        for u in range(len(got)):
            for v in range(u + 1, len(got)):
                A, B = got[u][2], got[v][2]
                if A.xmin > B.xmax + 1e-6 or B.xmin > A.xmax + 1e-6 or A.ymin > B.ymax + 1e-6 or B.ymin > A.ymax + 1e-6 \
                        or A.zmin > B.zmax + 1e-6 or B.zmin > A.zmax + 1e-6:
                    continue
                try:
                    com = [f for f in cq.Compound.makeCompound(got[u][1]).intersect(cq.Compound.makeCompound(got[v][1])).Faces() if f.Area() > 1e-4]
                except Exception:
                    com = []
                if com:
                    out["over"].append({"a": got[u][0], "b": got[v][0], "area": round(sum(f.Area() for f in com), 4), "faces": com})
    return out


def cut_slab(doc, built, o, n, t, parts=None):
    """두께 단면: 앞뒤 두 평면 결과 목록."""
    return [cut(doc, built, po, pn, parts) for po, pn in planes(o, n, t)]


def summary(res):
    """화면 · 기록용(면 없이)."""
    return {"parts": [{"name": r["name"], "area": r["area"]} for r in res["parts"]],
            "over": [{"a": r["a"], "b": r["b"], "area": r["area"]} for r in res["over"]]}


# ───────── 평면 좌표 · DXF ─────────
def frame(o, n):
    """평면 위 (u, v) 축 — n 에 가장 덜 나란한 세계축에서."""
    n = _unit(n)
    a = min(range(3), key=lambda k: abs(n[k])); e = [0.0, 0.0, 0.0]; e[a] = 1.0
    u = _unit([e[1] * n[2] - e[2] * n[1], e[2] * n[0] - e[0] * n[2], e[0] * n[1] - e[1] * n[0]])
    v = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]]
    return list(o), u, v, n


def to_plane(shape, o, n):
    """조립 좌표 모양 → 평면 좌표(평면 = XY, o = 원점)."""
    from OCP.gp import gp_Ax3, gp_Pnt, gp_Dir, gp_Trsf
    o, u, _v, n = frame(o, n)
    tr = gp_Trsf(); tr.SetTransformation(gp_Ax3(gp_Pnt(*o), gp_Dir(*n), gp_Dir(*u)))
    return shape.transformShape(cq.Matrix(tr)) if hasattr(shape, "transformShape") else shape.moved(cq.Location(tr))


def to_dxf(res, path, o, n):
    """자른 면 윤곽을 DXF 로(부품마다 층). 쓴 부품 수."""
    import ezdxf
    from ezdxf import units
    dx = ezdxf.new("R2010"); dx.units = units.MM; msp = dx.modelspace(); k = 0
    for r in res["parts"]:
        lay = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in r["name"]) or f"P{k}"
        if lay not in dx.layers:
            dx.layers.add(lay)
        for f in r["faces"]:
            g = to_plane(f, o, n)
            for e in g.Edges():
                pts = [e.positionAt(t / 24.0) for t in range(25)] if e.geomType() != "LINE" else [e.startPoint(), e.endPoint()]
                msp.add_lwpolyline([(p.x, p.y) for p in pts], dxfattribs={"layer": lay})
        k += 1
    over = [r for r in res.get("over", []) if r.get("faces")]
    if over:
        dx.layers.add("OVERLAP", color=1)
        for r in over:
            for f in r["faces"]:
                for e in to_plane(f, o, n).Edges():
                    pts = [e.positionAt(t / 24.0) for t in range(25)] if e.geomType() != "LINE" else [e.startPoint(), e.endPoint()]
                    msp.add_lwpolyline([(p.x, p.y) for p in pts], dxfattribs={"layer": "OVERLAP"})
    dx.saveas(path)
    return k


# ───────── 저장한 단면 ─────────
def saved(doc):
    return doc.setdefault(SEC_KEY, [])


def save_section(doc, o, n, t=0.0, flip=False, name=None):
    have = {s["name"] for s in doc.get(SEC_KEY, [])}
    if not name:
        k = 1
        while f"단면.{k}" in have:
            k += 1
        name = f"단면.{k}"
    s = {"name": name, "o": [round(float(x), 6) for x in o], "n": [round(float(x), 9) for x in _unit(n)], "t": float(t or 0.0), "flip": bool(flip)}
    old = next((x for x in doc.get(SEC_KEY, []) if x["name"] == name), None)
    if old is not None:
        old.update(s)
        return old
    saved(doc).append(s)
    return s


def get_section(doc, name):
    return next((s for s in doc.get(SEC_KEY, []) if s["name"] == name), None)


def drop_section(doc, name):
    s = get_section(doc, name)
    if s is not None:
        doc[SEC_KEY].remove(s)
    return s


def install(app=None):
    if app is None or getattr(app, "asm_panel", None) is None:
        return None
    import hutia_asm_section_ui as SU
    return SU.install(app.asm_panel)
