# 휴티아 구조 해석 2차 — Netgen 2차 사면체(10절점) 요소. 담당: 김호철(0.8). hutia_fem.run(method="tet") 이 부른다.
#   격자: 입체 → BREP 파일(STEP 은 입체가 사라져 3D 요소 0개) → netgen.occ.OCCGeometry → GenerateMesh(maxh) → SecondOrder()
#   요소: 10절점 사면체, 4점 가우스 적분. 절점 순서(Netgen) = 꼭짓점 0~3, 모서리 중간 01 · 02 · 03 · 12 · 13 · 23.
#   면: Netgen 면 번호 k(1부터) = 휴티아 입체 Faces()[k-1] (둘 다 OCC TopExp 순서). 처음에 면 위 절점이 그 면에 붙는지 확인한다.
#   하중: 면의 6절점 삼각형마다 6점 적분으로 일관 절점력(압력 = -p·n dA, 힘 = F/면적 × 방향 dA).
#   응력: 꼭짓점에서 구해 절점마다 평균(매끈한 값) — 최대 응력 · 99% 는 이 절점 값. 요소 값(_vm)은 꼭짓점 평균(화면 색 · ecen 과 짝).
import math
import os
import tempfile
import time
import numpy as np
import cadquery as cq
import scipy.sparse as sp

import hutia_fem as F

_PAIRS = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
_GA, _GB = 0.5854101966249685, 0.1381966011250105
_GP4 = np.array([[_GB, _GB, _GB], [_GA, _GB, _GB], [_GB, _GA, _GB], [_GB, _GB, _GA]])  # (ξ, η, ζ), 무게 1/24
# 삼각형 6점(차수 4) — (L2, L3), 무게(넓이 1/2 기준으로 곱할 것)
_a, _b = 0.445948490915965, 0.091576213509771
_TP = np.array([[_a, _a], [1 - 2 * _a, _a], [_a, 1 - 2 * _a], [_b, _b], [1 - 2 * _b, _b], [_b, 1 - 2 * _b]])
_TW = np.array([0.223381589678011] * 3 + [0.109951743655322] * 3) / 2


def _dN10(xi):
    """10절점 사면체 형상함수의 (ξ, η, ζ) 미분 (10, 3). L1 = 1-ξ-η-ζ, L2 = ξ, L3 = η, L4 = ζ."""
    x, y, z = xi
    L = np.array([1 - x - y - z, x, y, z])
    dL = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
    d = np.zeros((10, 3))
    for i in range(4):
        d[i] = (4 * L[i] - 1) * dL[i]
    for k, (a, b) in enumerate(_PAIRS):
        d[4 + k] = 4 * (L[a] * dL[b] + L[b] * dL[a])
    return d


def _N6(l2, l3, order):
    """6절점 삼각형 형상함수 값(꼭짓점 0~2, 중간 절점 3~5 은 order[k] = (a, b) 꼭짓점 쌍)."""
    L = np.array([1 - l2 - l3, l2, l3])
    N = np.empty(6)
    N[:3] = L * (2 * L - 1)
    for k, (a, b) in enumerate(order):
        N[3 + k] = 4 * L[a] * L[b]
    return N


def _dN6(l2, l3, order):
    L = np.array([1 - l2 - l3, l2, l3])
    dL = np.array([[-1, -1], [1, 0], [0, 1]], float)
    d = np.zeros((6, 2))
    for i in range(3):
        d[i] = (4 * L[i] - 1) * dL[i]
    for k, (a, b) in enumerate(order):
        d[3 + k] = 4 * (L[a] * dL[b] + L[b] * dL[a])
    return d


class TetMesh:
    kind = "tet"

    def __init__(self, xyz, conn, tris, tri_face, h):
        self.xyz, self.conn, self.tris, self.tri_face, self.h = xyz, conn, tris, tri_face, float(h)
        self.ecen = xyz[conn[:, :4]].mean(1)


def auto_h(solid):
    """기본 maxh = 상자 짧은 변의 1/4(2차 요소라 굵어도 정확). 얇은 벽이면 벽 두께(2V/A) — 두께 방향 2차 요소 1층(절점 3개).
    (벽 안 2층 = maxh t/2 는 드럼 D110 t3 에서 요소 15만 · 자유도 90만이라 2분 안에 못 푼다 — h 를 직접 주면 된다)"""
    lo, L = F._bbox(solid)
    v = solid.val() if hasattr(solid, "val") else solid
    h, why = float(L.min()) / 4.0, "짧은 변/4"
    t = 2 * v.Volume() / v.Area()
    if t < h:
        h, why = t, f"얇은 벽(평균 두께 {t:.2f})"
    return h, why


def mesh(solid, h, **mp_kw):
    """Netgen 2차 사면체 격자 → TetMesh. BREP 로 넘긴다."""
    from netgen.occ import OCCGeometry
    import netgen.meshing as ngm
    fd, path = tempfile.mkstemp(suffix=".brep", prefix="hutia_fem_")
    os.close(fd)
    try:
        (solid.val() if hasattr(solid, "val") else solid).exportBrep(path)
        geo = OCCGeometry(path)
        mp = ngm.MeshingParameters(maxh=float(h), **mp_kw)
        m = geo.GenerateMesh(mp)
        m.SecondOrder()
    finally:
        try: os.remove(path)
        except OSError: pass
    xyz = np.array(m.Coordinates(), float)
    E = m.Elements3D().NumPy()
    conn = E["nodes"].astype(np.int64) - 1
    if not len(conn):
        raise RuntimeError("Netgen 이 3D 요소를 하나도 만들지 못했습니다(닫힌 입체가 아님)")
    S = m.Elements2D().NumPy()
    tris = S["nodes"].astype(np.int64) - 1
    return TetMesh(xyz, conn, tris, S["index"].astype(np.int64) - 1, h)


def small_faces(solid, h):
    """격자 크기 절반(h/2)보다 작은 모양 — 작은 필렛 · 구멍 · 글자 새김 · 짧은 띠 면 — 의 면 번호.
    원통 · 원환 · 구는 반지름 < h/4(구멍 지름 < h/2), 그 밖 곡면은 폭(2·넓이/둘레) < h/4, 통째로 h/2 보다 작은 면.
    평면 · 큰 곡면은 남긴다."""
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Torus, GeomAbs_Sphere
    v = solid.val() if hasattr(solid, "val") else solid
    out = []
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    for k, f in enumerate(v.Faces()):
        b = Bnd_Box(); BRepBndLib.Add_s(f.wrapped, b, False); x0, y0, z0, x1, y1, z1 = b.Get()
        diag = ((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2) ** 0.5
        if diag < h / 2:  # 통째로 작은 면(글자 · 작은 구멍 바닥)
            out.append(k); continue
        ad = BRepAdaptor_Surface(f.wrapped); ty = ad.GetType()
        if ty == GeomAbs_Plane:
            continue
        r = (ad.Cylinder().Radius() if ty == GeomAbs_Cylinder else ad.Torus().MinorRadius() if ty == GeomAbs_Torus
             else ad.Sphere().Radius() if ty == GeomAbs_Sphere else None)
        if r is not None:
            if r < h / 4:  # 구멍 · 축 지름 < h/2, 필렛 R < h/4(띠 폭 ≈ R·각도)
                out.append(k)
            continue
        if diag > 40 * h:
            continue
        g = GProp_GProps(); BRepGProp.LinearProperties_s(f.wrapped, g); per = g.Mass()
        if per > 0 and 2 * f.Area() / per < h / 4:  # 좁은 곡면 띠(필렛 · 구멍 벽)
            out.append(k)
    return out


def defeature(solid, h, max_dv=0.03):
    """격자 전에 작은 모양을 잠깐 지운다(BRepAlgoAPI_Defeaturing). 지운 뒤 부피가 max_dv(3%) 넘게 바뀌거나
    입체가 깨지면 반씩 줄여 다시, 그래도 안 되면 원래 모양. 돌려줌 = (입체, 기록, 새 면 → 원래 면 번호 list).
    원래 모델은 그대로 — 해석 격자에만 쓴다(하중 · 고정 면은 면 대응표로 원래 번호를 찾는다)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_FACE
    v = solid.val() if hasattr(solid, "val") else solid
    faces = v.Faces(); ks = small_faces(v, h)
    info = {"small": len(ks), "removed": 0, "dv": 0.0}
    if not ks:
        return solid, info, None
    V0 = abs(v.Volume())
    for part in (ks, ks[: len(ks) // 2]):
        if not part:
            continue
        try:
            d = BRepAlgoAPI_Defeaturing(); d.SetShape(v.wrapped); d.SetRunParallel(True)
            for k in part:
                d.AddFaceToRemove(faces[k].wrapped)
            d.Build()
            if not d.IsDone():
                continue
            r = cq.Shape.cast(d.Shape())
            if not BRepCheck_Analyzer(r.wrapped).IsValid() or not r.Solids():
                continue
            dv = abs(abs(r.Volume()) - V0) / V0
            if dv > max_dv:
                continue
            # 새 면 → 원래 면: 그대로 남은 면은 같은 면, 바뀐 면은 Modified 기록
            M_ = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(r.wrapped, TopAbs_FACE, M_)
            new2old = [-1] * M_.Extent()
            for k, f in enumerate(faces):
                if d.IsDeleted(f.wrapped):
                    continue
                j = M_.FindIndex(f.wrapped)
                if j:
                    new2old[j - 1] = k
                for g in d.Modified(f.wrapped):
                    j = M_.FindIndex(g)
                    if j and new2old[j - 1] < 0:
                        new2old[j - 1] = k
            rf = r.Faces()
            for j, k in enumerate(new2old):  # 기록에 없는 면은 가운데에서 가장 가까운 원래 면
                if k < 0:
                    c = cq.Vertex.makeVertex(*rf[j].Center().toTuple())
                    new2old[j] = min(range(len(faces)), key=lambda q: faces[q].distance(c))
            info.update(removed=len(part), dv=round(dv, 5))
            return cq.Workplane(obj=r), info, new2old
        except Exception as e:
            info["err"] = str(e)[:80]
    return solid, info, None


_MESH_CHILD = r"""
import sys, numpy as np
from netgen.occ import OCCGeometry
import netgen.meshing as ngm
src, out, h = sys.argv[1], sys.argv[2], float(sys.argv[3]); kw = eval(sys.argv[4])
m = OCCGeometry(src).GenerateMesh(ngm.MeshingParameters(maxh=h, **kw)); m.SecondOrder()
E = m.Elements3D().NumPy(); S = m.Elements2D().NumPy()
np.savez(out, xyz=np.array(m.Coordinates(), float), conn=E["nodes"].astype(np.int64) - 1,
         tris=S["nodes"].astype(np.int64) - 1, tf=S["index"].astype(np.int64) - 1)
"""


def _run_child(args, limit):
    """따로 띄운 파이썬을 limit 초까지만. 넘으면 자식까지 통째로 끈다(가상환경 python.exe 는 진짜 파이썬을 또 띄움).
    돌려줌 = (끝 코드, 마지막 오류 줄) — 시간 넘으면 None."""
    import subprocess, sys
    p = subprocess.Popen([sys.executable, "-I", "-c", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        so, se = p.communicate(timeout=max(1.0, limit))
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            p.kill()
        p.communicate()
        return None
    lines = (se or so).decode("utf-8", "replace").strip().splitlines()
    return p.returncode, (lines[-1][:120] if lines else "")


def mesh_timed(solid, h, limit, **mp_kw):
    """mesh() 와 같은데 따로 띄운 파이썬에서 돌려 limit 초가 넘으면 끊는다(Netgen 은 중간에 못 멈춤)."""
    fd, src = tempfile.mkstemp(suffix=".brep", prefix="hutia_fem_"); os.close(fd)
    out = src[:-5] + ".npz"
    try:
        (solid.val() if hasattr(solid, "val") else solid).exportBrep(src)
        r = _run_child([_MESH_CHILD, src, out, repr(float(h)), repr(mp_kw)], limit)
        if r is None:
            raise RuntimeError(f"격자 시간 넘음({limit:.0f}초)")
        if r[0] != 0 or not os.path.exists(out):
            raise RuntimeError(r[1] or "Meshing failed")
        z = np.load(out)
        if not len(z["conn"]):
            raise RuntimeError("Netgen 이 3D 요소를 하나도 만들지 못했습니다(닫힌 입체가 아님)")
        return TetMesh(z["xyz"], z["conn"], z["tris"], z["tf"], h)
    finally:
        for q in (src, out):
            try: os.remove(q)
            except OSError: pass


_DEFEAT_CHILD = r"""
import sys, os, json
sys.path.insert(0, os.path.dirname(sys.argv[4]))
import cadquery as cq, hutia_fem_tet as T
src, out, h = sys.argv[1], sys.argv[2], float(sys.argv[3])
r, info, n2o = T.defeature(cq.Workplane(obj=cq.Shape.importBrep(src)), h)
if n2o is not None:
    (r.val() if hasattr(r, "val") else r).exportBrep(out)
json.dump({"info": info, "new2old": n2o}, open(out + ".json", "w"))
"""


def defeature_timed(solid, h, limit):
    """defeature() 를 따로 띄운 파이썬에서 limit 초 안에만(큰 부품은 지우기만 1분 넘게 걸림). 넘으면 원래 모양."""
    import json
    fd, src = tempfile.mkstemp(suffix=".brep", prefix="hutia_fem_"); os.close(fd)
    out = src[:-5] + "_d.brep"
    try:
        (solid.val() if hasattr(solid, "val") else solid).exportBrep(src)
        r = _run_child([_DEFEAT_CHILD, src, out, repr(float(h)), os.path.abspath(__file__)], limit)
        if r is None:
            return solid, {"skipped": f"지우기 {limit:.0f}초 넘음 — 원래 모양으로"}, None
        if not os.path.exists(out + ".json"):
            return solid, {"skipped": "지우기 실패 " + r[1]}, None
        d = json.load(open(out + ".json"))
        if d["new2old"] is None:
            return solid, d["info"], None
        return cq.Workplane(obj=cq.Shape.importBrep(out)), d["info"], d["new2old"]
    finally:
        for q in (src, out, out + ".json"):
            try: os.remove(q)
            except OSError: pass


def _remap_faces(solid, m, new2old):
    """지운 모양 면 번호 → 원래 면 번호. 대응표(기록)를 면마다 절점 하나로 확인하고, 안 맞으면 가장 가까운 원래 면."""
    faces = (solid.val() if hasattr(solid, "val") else solid).Faces()
    lo, L = F._bbox(solid); tol = 1e-3 * float(L.max()) + 1e-6
    tf = np.asarray(m.tri_face, np.int64); out = np.empty_like(tf)
    for j in np.unique(tf):
        sel = tf == j
        v = cq.Vertex.makeVertex(*m.xyz[m.tris[sel][0, 0]])
        k = new2old[j] if j < len(new2old) else -1
        if k < 0 or faces[k].distance(v) > tol:
            k = min(range(len(faces)), key=lambda q: faces[q].distance(v))
        out[sel] = k
    return out


DEFEAT_MAX_FACES = 250  # 이보다 면이 많으면 시간 제한 자동 격자에서 지우기를 건너뜀
AUTO_TIME_LIMIT = 30.0  # 자동 격자(지우기 + 사면체 시도) 시간 상한(초) — 남은 시간에 복셀로 풀어 부품당 1분 안
MAX_AUTO_ELEM = 60000  # 자동 격자 요소 상한(2차 사면체 · 2분 안에 풀리는 크기)
# 다시 시도 때 Netgen 설정: 곡률 · 모서리 따라 잘게 쪼개는 것을 줄이고 빨리 굵어지게(사출 부품 작은 R · 글자 새김에서 막힘 · 폭증 줄임)
COARSE = {"curvaturesafety": 1.0, "segmentsperedge": 0.5, "grading": 0.6}


def _est_elems(v, h):
    """maxh=h 정사면체로 채울 때 요소 수 어림(부피 / 정사면체 부피 × 4.5).
    4.5 = Netgen 기본 설정이 곡률 · 짧은 모서리에서 더 잘게 쪼개는 몫(H410 부품 실측: 부피로 셈한 것의 약 3배 × 여유 1.5)."""
    return 4.5 * v / (h ** 3 / (6 * 2 ** 0.5))


def _heal(solid):
    """작은 틈 · 뒤집힌 면 고치기(ShapeFix). 면 번호가 바뀔 수 있어 실패했을 때만 쓴다."""
    from OCP.ShapeFix import ShapeFix_Shape
    v = solid.val() if hasattr(solid, "val") else solid
    fx = ShapeFix_Shape(v.wrapped); fx.SetPrecision(1e-4); fx.SetMaxTolerance(0.05); fx.Perform()
    return cq.Shape.cast(fx.Shape())


def auto_mesh(solid, h=None, max_elem=MAX_AUTO_ELEM, tries=4, defeat=None, time_limit=None):
    """해석 격자 자동: h 를 안 주면 auto_h(짧은 변/4 · 얇은 벽 두께). 요소가 max_elem 을 넘을 것 같으면 미리 굵게,
    Netgen 이 실패하면 1.4배씩 굵게 → 그래도 안 되면 모양 고치기(ShapeFix) 뒤 다시. 돌려줌 = (TetMesh, 기록 dict).
    기록: {"h", "why", "tries": [(h, 결과)], "healed", "n_elem", "s", "defeat"} — 다 실패하면 RuntimeError(마지막 까닭).
    defeat: 격자 전에 h/2 보다 작은 필렛 · 구멍 · 글자를 지운 모양으로 격자(면 번호는 원래 번호로 되돌려 둠).
    time_limit(초): 시도마다 따로 띄운 파이썬에서 남은 시간만큼만 기다림 — 넘으면 「자동 격자 실패: … 시간 넘음」.
    (김호철 2026-12-10 · H410 65개 부품으로 시험)"""
    import time
    t0 = time.time()
    v = solid.val() if hasattr(solid, "val") else solid
    if h is None:
        h, why = auto_h(solid)
    else:
        why = "정해 줌"
    vol = abs(v.Volume())
    if vol > 0 and _est_elems(vol, h) > max_elem:
        h2 = (4.5 * vol * 6 * 2 ** 0.5 / max_elem) ** (1 / 3)
        why += f" → 요소 상한 {max_elem:,} 맞춰 {h:.3g}→{h2:.3g}"
        h = h2
    area = abs(v.Area())
    h3 = (area / (0.433 * max_elem / 3)) ** 0.5  # 겉 삼각형이 요소 상한의 1/3 을 넘지 않게(얇은 스티커 · 커버는 겉이 먼저 폭증)
    if h3 > h:
        why += f" → 겉넓이 {area:,.0f} mm² 맞춰 {h:.3g}→{h3:.3g}"
        h = h3
    log = {"h": h, "why": why, "tries": [], "healed": False, "coarse": False}
    shape, new2old = solid, None
    if defeat is None:  # 시간 제한을 줄 때만 기본으로 지움(지우기 자체가 큰 부품은 1분 넘게 걸려 따로 띄워 끊어야 함)
        defeat = bool(time_limit)
    if defeat:
        try:
            nf = len(v.Faces())
            if time_limit and nf > DEFEAT_MAX_FACES:  # 면이 많은 큰 부품은 지우기만 1분 넘게 걸려(H410 1번 313면 70초) 건너뜀
                log["defeat"] = {"skipped": f"면 {nf}개 — 지우기 건너뜀"}
            elif time_limit:
                shape, log["defeat"], new2old = defeature_timed(solid, h, min(12.0, 0.25 * time_limit))
            else:
                shape, log["defeat"], new2old = defeature(solid, h)
        except Exception as e:
            log["defeat"] = {"err": str(e)[:80]}
    last = "알 수 없음"
    for k in range(tries):
        kw = COARSE if k >= 1 else {}
        log["coarse"] = bool(kw)
        try:
            if time_limit:
                left = time_limit - (time.time() - t0)
                if left < 3:
                    last = f"{last} · 시간 넘음({time_limit:.0f}초)" if "시간 넘음" not in last else last
                    break
                m = mesh_timed(shape, h, left, **kw)
            else:
                m = mesh(shape, h, **kw)
            if len(m.conn) > 3 * max_elem and k < tries - 1:
                log["tries"].append((round(h, 4), f"요소 {len(m.conn):,} 너무 많음"))
                h *= 1.4; continue
            if new2old is not None and not log["healed"]:  # 지운 모양의 면 번호 → 원래 면 번호
                m.tri_face = _remap_faces(solid, m, new2old)
            log.update(h=h, n_elem=int(len(m.conn)), s=round(time.time() - t0, 2))
            log["tries"].append((round(h, 4), "OK"))
            return m, log
        except Exception as e:
            last = str(e) or type(e).__name__
            log["tries"].append((round(h, 4), last[:80]))
            if "시간 넘음" in last and time_limit and time_limit - (time.time() - t0) < 3:
                break
            if k == 1 and not log["healed"]:  # 두 번째(거친 설정)도 실패하면 모양을 고쳐 같은 h 로
                try:
                    shape = cq.Workplane(obj=_heal(shape)); log["healed"] = True; continue
                except Exception:
                    pass
            h *= 1.4
    raise RuntimeError(f"자동 격자 실패: {last}")


def _tri_order(mesh):
    """6절점 삼각형 중간 절점이 어느 꼭짓점 쌍인지(곧은 면에서 가운데 점과 비교해 정한다)."""
    X = mesh.xyz[mesh.tris]
    cand = [(0, 1), (1, 2), (0, 2)]
    order = []
    for k in range(3, 6):
        err = [np.median(np.linalg.norm(X[:, k] - (X[:, a] + X[:, b]) / 2, axis=1)) for a, b in cand]
        order.append(cand[int(np.argmin(err))])
    return order


def _face_index(solid, face):
    faces = (solid.val() if hasattr(solid, "val") else solid).Faces()
    for i, f in enumerate(faces):
        if f.isSame(face):
            return i
    raise RuntimeError("고른 면이 이 입체에 없습니다")


def _check_faces(solid, mesh):
    """Netgen 면 번호 = 휴티아 면 순서인지 몇 면만 확인(면 위 절점이 그 면에 붙는지)."""
    import cadquery as cq
    faces = (solid.val() if hasattr(solid, "val") else solid).Faces()
    lo, L = F._bbox(solid)
    tol = 1e-3 * float(L.max()) + 1e-6
    for k in np.unique(mesh.tri_face)[:6]:
        n = mesh.tris[mesh.tri_face == k][0, 0]
        v = cq.Vertex.makeVertex(*mesh.xyz[n])
        if faces[k].distance(v) > tol:
            raise RuntimeError("Netgen 면 번호와 휴티아 면 순서가 맞지 않습니다")


def _face_loads(mesh, fidx, order, face, ld, sign):
    """면 하나의 일관 절점력. 돌려줌 = (절점 번호 (m,6), 힘 (m,6,3), 넓이)."""
    T = mesh.tris[mesh.tri_face == fidx]
    X = mesh.xyz[T]  # (m, 6, 3)
    Ns = np.array([_N6(a, b, order) for a, b in _TP])  # (6gp, 6)
    dNs = np.array([_dN6(a, b, order) for a, b in _TP])  # (6gp, 6, 2)
    t1 = np.einsum("gk,mkc->mgc", dNs[:, :, 0], X); t2 = np.einsum("gk,mkc->mgc", dNs[:, :, 1], X)
    nA = sign * np.cross(t1, t2)  # (m, gp, 3) 바깥 법선 × 넓이 배율
    dA = np.linalg.norm(nA, axis=2)
    area = float((dA * _TW).sum())
    if "pressure" in ld:
        q = -float(ld["pressure"]) * nA  # 면을 미는 쪽
    else:
        d = np.asarray(ld.get("dir") or (-(nA * _TW[None, :, None]).sum((0, 1))), float)
        if np.linalg.norm(d) < 1e-9 * max(area, 1e-12):
            raise RuntimeError("하중 방향(dir)을 정해 주세요 — 면 법선 평균이 0 입니다(원통 둘레 등)")
        d = d / np.linalg.norm(d)
        q = float(ld["force"]) / area * dA[:, :, None] * d[None, None, :]
    f = np.einsum("gk,mgc,g->mkc", Ns, q, _TW)
    return T, f, area


def _face_sign(solid, face, mesh, fidx, order):
    """Netgen 삼각형 법선 방향이 면의 바깥 법선과 같으면 +1."""
    import cadquery as cq
    T = mesh.tris[mesh.tri_face == fidx]
    j = len(T) // 2
    X = mesh.xyz[T[j]]
    d = _dN6(1 / 3, 1 / 3, order)
    n = np.cross(d[:, 0] @ X, d[:, 1] @ X)
    c = _N6(1 / 3, 1 / 3, order) @ X
    nf = face.normalAt(cq.Vector(*c))
    return 1.0 if n @ np.array(nf.toTuple()) >= 0 else -1.0


def _stiffness(mesh, E, nu):
    """조립된 K(csr). 4점 가우스, 요소 묶음씩."""
    D = F._D(nu) * E
    ne = len(mesh.conn); ndof = 3 * len(mesh.xyz)
    dNg = np.array([_dN10(g) for g in _GP4])  # (4, 10, 3)
    K = None
    step = 8000
    neg = pos = 0
    for s in range(0, ne, step):
        C = mesh.conn[s:s + step]; X = mesh.xyz[C]  # (m, 10, 3)
        Ke = np.zeros((len(C), 30, 30))
        for g in range(4):
            J = np.einsum("mki,kj->mij", X, dNg[g])  # (m,3,3) dx_i/dξ_j
            det = np.linalg.det(J)
            neg += int((det < 0).sum()); pos += int((det > 0).sum())
            dN = np.einsum("kj,mji->mki", dNg[g], np.linalg.inv(J))  # (m,10,3) dN/dx
            B = np.zeros((len(C), 6, 30))
            B[:, 0, 0::3] = dN[:, :, 0]; B[:, 1, 1::3] = dN[:, :, 1]; B[:, 2, 2::3] = dN[:, :, 2]
            B[:, 3, 0::3] = dN[:, :, 1]; B[:, 3, 1::3] = dN[:, :, 0]
            B[:, 4, 1::3] = dN[:, :, 2]; B[:, 4, 2::3] = dN[:, :, 1]
            B[:, 5, 2::3] = dN[:, :, 0]; B[:, 5, 0::3] = dN[:, :, 2]
            Ke += np.einsum("mai,ab,mbj,m->mij", B, D, B, np.abs(det) / 24.0, optimize=True)
        dofs = (3 * C[:, :, None] + np.arange(3)).reshape(len(C), 30)
        r = np.repeat(dofs, 30, axis=1).ravel(); c = np.tile(dofs, (1, 30)).ravel()
        part = sp.coo_matrix((Ke.ravel(), (r, c)), shape=(ndof, ndof)).tocsr()
        K = part if K is None else K + part
    return K, min(neg, pos)  # Netgen 은 방향이 모두 음수 — 섞여 있을 때만 뒤집힌 요소


def _stress(mesh, U, E, nu):
    """꼭짓점 응력 → 절점 평균 von Mises(꼭짓점 절점만), 요소 값 = 꼭짓점 평균."""
    D = F._D(nu) * E
    corners = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    X = mesh.xyz[mesh.conn]
    Ue = U.reshape(-1, 3)[mesh.conn]  # (ne,10,3)
    vm_c = np.zeros((len(mesh.conn), 4))
    for c, xi in enumerate(corners):
        dNr = _dN10(xi)
        J = np.einsum("mki,kj->mij", X, dNr)
        dN = np.einsum("kj,mji->mki", dNr, np.linalg.inv(J))
        eps = np.zeros((len(X), 6))
        eps[:, 0] = np.einsum("mk,mk->m", dN[:, :, 0], Ue[:, :, 0]); eps[:, 1] = np.einsum("mk,mk->m", dN[:, :, 1], Ue[:, :, 1])
        eps[:, 2] = np.einsum("mk,mk->m", dN[:, :, 2], Ue[:, :, 2])
        eps[:, 3] = np.einsum("mk,mk->m", dN[:, :, 1], Ue[:, :, 0]) + np.einsum("mk,mk->m", dN[:, :, 0], Ue[:, :, 1])
        eps[:, 4] = np.einsum("mk,mk->m", dN[:, :, 2], Ue[:, :, 1]) + np.einsum("mk,mk->m", dN[:, :, 1], Ue[:, :, 2])
        eps[:, 5] = np.einsum("mk,mk->m", dN[:, :, 0], Ue[:, :, 2]) + np.einsum("mk,mk->m", dN[:, :, 2], Ue[:, :, 0])
        vm_c[:, c] = F.von_mises(eps @ D.T)
    n = len(mesh.xyz)
    cn = mesh.conn[:, :4].ravel()
    s = np.bincount(cn, vm_c.ravel(), n); k = np.bincount(cn, minlength=n)
    vm_node = np.where(k > 0, s / np.maximum(k, 1), np.nan)
    return vm_c.mean(1), vm_node, vm_c


PMG_MIN = 40000  # 자유도가 이보다 많으면 p 다중 격자 PCG(직접 풀이는 자유도 20만에서 1분 넘음)


def run_tet(solid, material, fixed, loads, h=None, png=None, title="휴티아 구조 해석", solver="auto"):
    t0 = time.time()
    mat = F.MATERIALS[material] if isinstance(material, str) else material
    warn = []
    why = "지정"
    alog = None
    if not h:  # 자동 격자: 요소 상한 · 실패하면 굵게 다시
        msh, alog = auto_mesh(solid, time_limit=AUTO_TIME_LIMIT)  # 넘으면 「자동 격자 실패」 → hutia_fem.run 이 복셀로 푼다
        h, why = alog["h"], alog["why"]
        if len(alog["tries"]) > 1:
            warn.append("자동 격자 다시 시도: " + " · ".join(f"h {a} {b}" for a, b in alog["tries"]))
    else:
        msh = mesh(solid, h)
    t_mesh = time.time() - t0
    try:
        _check_faces(solid, msh)
    except RuntimeError as e:
        if alog is None:
            raise
        raise RuntimeError(f"자동 격자 실패: {e}")  # 고친 모양(ShapeFix)으로 격자를 만들면 면 번호가 바뀜 → 복셀로
    order = _tri_order(msh)
    v = solid.val() if hasattr(solid, "val") else solid
    V = v.Volume()
    tw = 2 * V / v.Area()
    if h > 1.5 * tw:
        warn.append(f"격자 {h:.3g} 가 벽 두께(약 {tw:.1f})보다 굵음 — 정밀도가 낮을 수 있음(h {tw:.2g} 이하 권장)")
    n = len(msh.xyz); ndof = 3 * n
    # 고정
    fixn = set()
    for f in fixed:
        k = _face_index(solid, f)
        fixn.update(np.unique(msh.tris[msh.tri_face == k]).tolist())
    if not fixn:
        raise RuntimeError("고정 면이 없습니다 — 한 면 이상 고정해 주세요")
    fixed_arr = np.array(sorted(fixn))
    # 하중
    Fv = np.zeros(ndof); total = np.zeros(3)
    for ld in loads:
        k = _face_index(solid, ld["face"])
        sign = _face_sign(solid, ld["face"], msh, k, order)
        T, f, _ = _face_loads(msh, k, order, ld["face"], ld, sign)
        for a in range(3):
            np.add.at(Fv, 3 * T.ravel() + a, f[:, :, a].ravel())
        total += f.sum((0, 1))
    K, bad = _stiffness(msh, mat["E"], mat["nu"])
    if bad:
        warn.append(f"뒤집힌 요소 {bad}개(가우스 점 기준) — h 를 바꿔 보세요")
    used = np.zeros(n, bool); used[msh.conn.ravel()] = True  # 요소에 안 쓰인 점(겉면만의 점 등)은 뺀다
    fixd = np.concatenate([(3 * fixed_arr[:, None] + np.arange(3)).ravel(),
                           (3 * np.flatnonzero(~used)[:, None] + np.arange(3)).ravel()])
    free = np.setdiff1d(np.arange(ndof), fixd)
    U = np.zeros(ndof)
    t1 = time.time()
    Kff = K[free][:, free].tocsr()
    how = "직접(LU)"
    if solver == "pmg" or (solver == "auto" and len(free) > PMG_MIN):
        try:
            U[free], nit = solve_pmg(Kff, Fv[free], msh, free)
            how = f"p 다중 격자 PCG {nit}회"
        except Exception as e:  # 수렴 못 하면 직접 풀이로
            warn.append(f"반복 풀이 실패 → 직접 풀이({e})")
            U[free] = F.solve(Kff, Fv[free])
    else:
        U[free] = F.solve(Kff, Fv[free])
    t_solve = time.time() - t1
    vm_e, vm_n, _ = _stress(msh, U, mat["E"], mat["nu"])
    vn = vm_n[~np.isnan(vm_n)]
    disp = np.linalg.norm(U.reshape(-1, 3), axis=1)
    mx_vm = float(vn.max()); mx_d = float(disp.max())
    res = {
        "method": "tet", "material": material if isinstance(material, str) else mat.get("note", "사용자"),
        "E": mat["E"], "nu": mat["nu"], "yield": mat["yield"],
        "h": round(float(h), 4), "h_why": why, "n_elem": int(len(msh.conn)), "n_node": int(n), "n_dof": int(len(free)),
        "max_disp": mx_d, "max_disp_at": msh.xyz[int(disp.argmax())].round(3).tolist(),
        "max_vm": mx_vm, "max_vm_at": msh.xyz[int(np.nanargmax(vm_n))].round(3).tolist(),
        "vm_p99": float(np.percentile(vn, 99)),
        "safety": float(mat["yield"] / mx_vm) if mx_vm > 0 else float("inf"),
        "mass_g": float(V * mat["rho"] / 1000.0), "vox_vol_err": 0.0,
        "load_total_N": total.round(4).tolist(), "fixed_nodes": int(len(fixed_arr)),
        "time_s": round(time.time() - t0, 2), "mesh_s": round(t_mesh, 2), "solve_s": round(t_solve, 2), "solver": how, "warnings": warn,
    }
    res["_mesh"], res["_U"], res["_vm"], res["_vm_node"] = msh, U, vm_e, vm_n
    if png:
        res["png"] = plot(res, png, title)
    return res


def _boundary_tris(mesh):
    """6절점 겉 삼각형 → 1차 삼각형 4개씩 (m*4, 3)."""
    order = _tri_order(mesh)
    T = mesh.tris
    mid = {tuple(sorted(p)): 3 + k for k, p in enumerate(order)}
    m01, m12, m02 = mid[(0, 1)], mid[(1, 2)], mid[(0, 2)]
    sub = [(0, m01, m02), (m01, 1, m12), (m02, m12, 2), (m01, m12, m02)]
    return np.concatenate([T[:, list(s)] for s in sub]), np.tile(np.arange(len(T)), 4)


def surface(res, deform=0.0):
    """겉 삼각형 — VTK 에 그대로. 돌려줌 {"points" (N,3), "tris" (M,3), "vm" (M,) 삼각형 응력(꼭짓점 절점 평균),
    "vm_node" (N,) 절점 응력(꼭짓점 아닌 점은 이웃 평균), "disp" (N,), "scale", "range"}."""
    mesh, U = res["_mesh"], res["_U"]
    Uv = U.reshape(-1, 3)
    if deform is None:
        dmax = np.abs(Uv).max()
        deform = 0.08 * np.ptp(mesh.xyz, 0).max() / dmax if dmax > 0 else 0.0
    tris, _ = _boundary_tris(mesh)
    vn = res["_vm_node"].copy()
    nanm = np.isnan(vn)
    if nanm.any():  # 중간 절점: 그 모서리 두 꼭짓점 평균
        C = mesh.conn
        for k, (a, b) in enumerate(_PAIRS):
            vn[C[:, 4 + k]] = (res["_vm_node"][C[:, a]] + res["_vm_node"][C[:, b]]) / 2
        vn = np.where(np.isnan(vn), np.nanmean(vn), vn)
    return {"points": mesh.xyz + deform * Uv, "tris": tris, "vm": vn[tris].mean(1), "vm_node": vn,
            "disp": np.linalg.norm(Uv, axis=1), "scale": float(deform), "range": (0.0, float(np.nanmax(res["_vm_node"])))}


def plot(res, path, title, view=(25, -55)):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    s = surface(res, deform=None)
    P, T, vm = s["points"], s["tris"], s["vm"]
    el, az = np.radians(view[0]), np.radians(view[1])
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    nrm = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    # 보이는 쪽만(겉 삼각형 방향이 들쭉날쭉할 수 있어 깊이 정렬로 그린다)
    depth = (P[T].mean(1) @ eye)
    o = np.argsort(depth)
    fig = plt.figure(figsize=(8, 6.4), dpi=120)
    ax = fig.add_subplot(111, projection="3d")
    cmap = plt.get_cmap("jet"); norm = matplotlib.colors.Normalize(0, max(s["range"][1], 1e-12))
    pc = Poly3DCollection(P[T[o]], facecolors=cmap(norm(vm[o])), edgecolors="none", linewidths=0)
    ax.add_collection3d(pc)
    lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; r = (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.view_init(*view); ax.set_box_aspect((1, 1, 1))
    ax.set_xlabel("x"); ax.set_ylabel("y"); ax.set_zlabel("z")
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap); sm.set_array([])
    fig.colorbar(sm, ax=ax, shrink=0.6, label="von Mises (MPa)")
    ax.set_title(f"{title}\n{res['material']} · 최대 변위 {res['max_disp']:.4g} mm · 최대 응력 {res['max_vm']:.4g} MPa · "
                 f"안전율 {res['safety']:.2f}\n변형 {s['scale']:.3g}배 확대 · 2차 사면체 maxh {res['h']:.3g} mm · 요소 {res['n_elem']:,}", fontsize=9)
    fig.tight_layout()
    fig.savefig(path); plt.close(fig)
    return path


# ───────── p 다중 격자 PCG(2차 → 1차 사면체를 성긴 격자로) ─────────
def _p1_prolong(mesh):
    """꼭짓점 절점은 그대로, 모서리 중간 절점은 양 끝 꼭짓점의 평균 — 같은 격자의 1차 사면체 공간."""
    n = len(mesh.xyz)
    verts = np.unique(mesh.conn[:, :4])
    vid = -np.ones(n, np.int64); vid[verts] = np.arange(len(verts))
    rows = [verts]; cols = [np.arange(len(verts))]; vals = [np.ones(len(verts))]
    mids = {}
    for k, (a, b) in enumerate(_PAIRS):
        m = mesh.conn[:, 4 + k]
        mids_k = np.stack([m, mesh.conn[:, a], mesh.conn[:, b]], 1)
        mids[k] = mids_k
    M3 = np.unique(np.concatenate(list(mids.values())), axis=0)
    M3 = M3[np.unique(M3[:, 0], return_index=True)[1]]
    rows += [M3[:, 0], M3[:, 0]]; cols += [vid[M3[:, 1]], vid[M3[:, 2]]]; vals += [np.full(len(M3), .5)] * 2
    return sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, len(verts)))


def solve_pmg(K, f, mesh, free, rtol=1e-11, maxiter=400):
    """K u = f — 선행조건: 대칭 가우스-자이델 + 같은 격자 1차 사면체(꼭짓점만) 성긴 격자 직접 풀이. 돌려줌 (u, 반복 수).
    드럼 D110 t3(자유도 13만)에서 41회 · 22초(직접 LU 38초) — 답은 직접 풀이와 1e-13 안에서 같음."""
    import scipy.sparse.linalg as spla
    P = sp.kron(_p1_prolong(mesh), sp.identity(3), format="csr")[free]
    P = P[:, np.flatnonzero(np.diff(P.tocsc().indptr))].tocsr(); PT = P.T.tocsr()
    Kc = (PT @ K @ P).tocsc()
    lu = spla.splu(Kc, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
    L = sp.tril(K, format="csr"); U = sp.triu(K, format="csr")

    def sgs(x, r):  # 대칭 가우스-자이델 한 번(앞 → 뒤)
        x = x + spla.spsolve_triangular(L, r - K @ x, lower=True)
        return x + spla.spsolve_triangular(U, r - K @ x, lower=False)

    def prec(r):
        x = sgs(np.zeros_like(r), r)
        x = x + P @ lu.solve(PT @ (r - K @ x))
        return sgs(x, r)
    it = [0]
    u, info = spla.cg(K, f, rtol=rtol, maxiter=maxiter, M=spla.LinearOperator(K.shape, matvec=prec),
                      callback=lambda _: it.__setitem__(0, it[0] + 1))
    if info != 0:
        raise RuntimeError(f"반복 풀이가 수렴하지 않음({it[0]}회)")
    return u, it[0]
