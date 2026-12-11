# 휴티아 사출 부품 기능 — 빼기 구배 · 구배 리브 · 보스(거싯) · 스냅핏 · 두께 다른 쉘 · 실패에 강한 필렛
# 모두 앞 입체(cq.Workplane)를 받아 새 입체를 돌려준다. 실패해도 멈추지 않고 report(list)에 까닭을 적는다.
# 빼기 방향(pull)은 +Z 가 기본 — 금형이 위로 열린다고 본다. 각도는 도(°).
import math
import cadquery as cq
from OCP.BRepOffsetAPI import BRepOffsetAPI_DraftAngle
from OCP.BRepOffset import BRepOffset_MakeOffset, BRepOffset_Skin
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.GeomAbs import GeomAbs_Intersection, GeomAbs_Arc
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
from OCP.TopTools import TopTools_ListOfShape
from OCP.BRepCheck import BRepCheck_Analyzer


def _wp(s):
    return s if isinstance(s, cq.Workplane) else cq.Workplane(obj=s)


def _ok(shape):
    try:
        return shape is not None and BRepCheck_Analyzer(shape).IsValid() and cq.Shape.cast(shape).Volume() > 1e-6
    except Exception:
        return False


def _faces(solid, sel):
    """면 고르기: "auto"=빼기 방향과 거의 나란한 옆벽 전부, cadquery 선택자 문자열, 또는 cq.Face 목록."""
    if isinstance(sel, (list, tuple)):
        return list(sel)
    return list(solid.faces(sel).vals()) if sel not in ("auto", "", None) else None


def side_faces(solid, pull=(0, 0, 1), tol_deg=3.0):
    """빼기 방향과 (tol_deg 안으로) 나란한 옆벽 — 구배가 없으면 금형에서 안 빠지는 면들."""
    d = cq.Vector(*pull).normalized()
    out = []
    for f in solid.faces().vals():
        try:
            n = f.normalAt()
        except Exception:
            continue
        if abs(n.dot(d)) < math.sin(math.radians(tol_deg)):
            out.append(f)
    return out


# ───────── 빼기 구배 ─────────
def draft(solid, angle=1.0, faces="auto", pull=(0, 0, 1), neutral=None, report=None):
    """옆벽에 빼기 구배. neutral = 기준(파팅) 높이(빼기 방향 좌표, 안 주면 바닥). 면마다 따로 걸고 안 되는 면은 건너뛰고 적는다."""
    report = report if report is not None else []
    s = _wp(solid)
    fs = _faces(s, faces)
    if fs is None:
        fs = side_faces(s, pull)
    d = cq.Vector(*pull).normalized()
    bb = s.val().BoundingBox()
    if neutral is None:  # 빼기 방향으로 가장 낮은 곳
        neutral = min(d.dot(cq.Vector(x, y, z)) for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax))
    o = d * neutral
    pln = gp_Pln(gp_Pnt(o.x, o.y, o.z), gp_Dir(d.x, d.y, d.z))
    gd = gp_Dir(d.x, d.y, d.z)
    a = math.radians(angle)
    mk = BRepOffsetAPI_DraftAngle(s.val().wrapped)
    done = 0
    for f in fs:
        mk.Add(f.wrapped, gd, a, pln, True)
        if not mk.AddDone():  # 이 면은 못 기울임(빼기 방향과 수직 등) — 빼고 계속
            mk.Remove(f.wrapped)
            report.append(f"구배 건너뜀: 면 {fs.index(f)}")
            continue
        done += 1
    if not done:
        report.append("구배를 걸 면이 없습니다")
        return s
    mk.Build()
    if not mk.IsDone() or not _ok(mk.Shape()):
        report.append("구배 실패 — 면을 하나씩 다시")
        out = s
        for f in fs:  # 하나씩: 앞 결과에서 같은 자리 면을 다시 찾는다
            c = f.Center()
            try:
                g = min(side_faces(out, pull), key=lambda q: (q.Center() - c).Length)
                one = BRepOffsetAPI_DraftAngle(out.val().wrapped); one.Add(g.wrapped, gd, a, pln, True)
                if one.AddDone():
                    one.Build()
                    if one.IsDone() and _ok(one.Shape()):
                        out = _wp(cq.Shape.cast(one.Shape()))
            except Exception:
                pass
        return out
    return _wp(cq.Shape.cast(mk.Shape()).clean())


def draft_check(solid, angle_min=0.5, pull=(0, 0, 1), n=12):
    """구배 검사: 빼기 방향 대비 기운 각이 angle_min 보다 작은 옆벽(수직에 가까운 면) 넓이 합 · 개수."""
    d = cq.Vector(*pull).normalized()
    bad, area = 0, 0.0
    lim = math.sin(math.radians(angle_min))
    for f in _wp(solid).faces().vals():
        try:
            n_ = f.normalAt()
        except Exception:
            continue
        if f.geomType() == "PLANE" and abs(n_.dot(d)) < lim:
            bad += 1; area += f.Area()
    return {"faces": bad, "area": round(area, 1)}


# ───────── 실패에 강한 필렛 ─────────
def _fillet_try(shape, edges, r):
    try:  # OCC 는 실패를 예외(Standard_Failure)로도 낸다 — 실패로 본다
        mk = BRepFilletAPI_MakeFillet(shape)
        for e in edges:
            mk.Add(r, e.wrapped)
        mk.Build()
        if mk.IsDone() and _ok(mk.Shape()):
            return mk.Shape()
    except Exception:
        pass
    return None


def _edge_info(shape, e):
    """모서리 설명: 가운데 점 · 길이 · 양옆 면 종류와 그 면의 가장 짧은 변(반지름 한계 어림)."""
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, m)
    kinds, lim = [], None
    k = m.FindIndex(e.wrapped)
    if k:
        for f in m.FindFromIndex(k):
            ff = cq.Face(f); kinds.append(ff.geomType())
            bb = ff.BoundingBox(); dims = sorted([bb.xlen, bb.ylen, bb.zlen])[1:]  # 평면이면 0 인 한 방향 빼기
            lim = min(lim, dims[0]) if lim is not None else dims[0]
    c = e.Center()
    return {"c": [round(c.x, 2), round(c.y, 2), round(c.z, 2)], "len": round(e.Length(), 2), "faces": kinds,
            "face_min": round(lim, 2) if lim is not None else None}


def safe_fillet(solid, edges, r, report=None, shrink=(1.0, 0.75, 0.5, 0.3, 0.15), detail=None, strict=False):
    """필렛을 한꺼번에 → 안 되면 모서리 하나씩(안 되는 모서리만 반지름을 줄여 다시) → 그래도 안 되면 그 모서리만 건너뛴다.
    report 에는 글로, detail 에는 모서리마다 {"i": 고른 모서리 순번, "c", "len", "faces", "face_min", "r", "status", "why"} 를 적는다.
    (카티아처럼 작업 하나 때문에 전체가 멈추지 않게 — 어느 모서리 때문인지는 detail 로 화면이 짚어 준다)
    모서리가 많으면(60개 넘게) 하나씩은 느려서 먼저 전부를 같이 줄여 본다."""
    report = report if report is not None else []
    detail = detail if detail is not None else []
    if strict:  # 엄격: 반지름을 줄이지 않고, 한 모서리라도 안 걸리면 작업 실패
        shrink = (1.0,)
    s = _wp(solid)
    edges = list(edges)
    if not edges:
        return s
    sh = s.val().wrapped
    tries = shrink if len(edges) > 60 else shrink[:1]
    for k in tries:  # 1) 전부 한 번에
        out = _fillet_try(sh, edges, r * k)
        if out is not None:
            if k < 1:
                report.append(f"필렛 반지름 {r}→{r*k:.2f} 로 줄여 걸었습니다(모서리 {len(edges)}개 모두)")
            return _wp(cq.Shape.cast(out))
    # 2) 하나씩: 앞 결과에서 같은 자리 모서리를 중심점으로 다시 찾는다(위상이 바뀌므로)
    info = [_edge_info(sh, e) for e in edges]
    cur = sh; reduced = []; skipped = []
    for n in sorted(range(len(edges)), key=lambda q: (info[q]["c"][2], info[q]["c"][0], info[q]["c"][1])):
        c = cq.Vector(*info[n]["c"])
        cs = cq.Shape.cast(cur)
        cand = min(cs.Edges(), key=lambda e: (e.Center() - c).Length)
        rec = dict(info[n], i=n)
        if (cand.Center() - c).Length > max(r, 0.5):
            rec.update(r=None, status="건너뜀", why="앞 필렛이 이 모서리를 먹어 없어짐")
            skipped.append(rec); detail.append(rec); continue
        for k in shrink:
            out = _fillet_try(cur, [cand], r * k)
            if out is not None:
                cur = out
                rec.update(r=round(r * k, 3), status="그대로" if k == 1 else "줄임")
                if k < 1:
                    rec["why"] = f"반지름 {r} 이 안 맞아 {r*k:.2f} 로"
                    reduced.append(rec)
                break
        else:
            fm = rec.get("face_min")
            why = (f"옆 면 폭 {fm} 이 필렛 지름 {2 * r:g} 보다 좁음(R {fm / 2:.2f} 아래로 줄여 보세요)" if fm is not None and fm < 2 * r
                   else "옆 면 모양(곡면 만남 · 접선 이음)이 필렛을 못 받음")
            rec.update(r=None, status="건너뜀", why=f"{why} — 옆 면 {'/'.join(rec['faces']) or '?'}, 가장 좁은 폭 {fm}")
            skipped.append(rec)
        detail.append(rec)
    def where(q):
        return f"#{q['i'] + 1}({q['c'][0]}, {q['c'][1]}, {q['c'][2]}) 길이 {q['len']}"
    if strict and skipped:
        raise RuntimeError(f"필렛 R{r} 을 줄이지 않고는 걸 수 없는 모서리 {len(skipped)}개(엄격 모드): "
                           + ", ".join(f"{where(q)} {q['why']}" for q in skipped[:3]) + (" …" if len(skipped) > 3 else ""))
    if reduced:
        report.append(f"필렛 {len(reduced)}개는 반지름을 줄여 걸었습니다: " + ", ".join(f"{where(q)} → R{q['r']}" for q in reduced[:5]) + (" …" if len(reduced) > 5 else ""))
    if skipped:
        report.append(f"필렛 {len(edges)}개 중 {len(skipped)}개는 걸 수 없어 건너뜀: " + ", ".join(f"{where(q)} {q['why']}" for q in skipped[:5]) + (" …" if len(skipped) > 5 else ""))
    return _wp(cq.Shape.cast(cur))


# ───────── 두께 다른 쉘 ─────────
SEVERE = ("줄여", "건너뜀")  # 이 낱말이 든 경고는 화면에 빨강(모양이 말한 값과 다름)


def severe(msgs):
    return any(k in m for m in msgs for k in SEVERE)


def remember_hollow(ctx, before, after, open_faces, t, name=""):
    """속 비우기가 된 자리를 기억한다(빈 속 = 앞 입체 - 뒤 입체, 계산은 다시 비울 때만). 뒤에 또 비우면 이 속을 채운 뒤 한 번에 비운다."""
    if before is None or after is None:
        return
    old = ctx.get("hollow") or {}
    ctx["hollow"] = {"pairs": list(old.get("pairs") or []) + [(before, after)],
                     "open": list(old.get("open") or []) + [open_faces], "t": t, "name": name}


def vshell_again(solid, prior, t=2.0, open_faces=">Z", thick=(), report=None):
    """이미 속을 비운 몸통에 또 쉘: 비운 속을 다시 채우고(합집합) 앞 쉘의 열린 면 + 이번 열린 면을 함께 열어 한 번에 비운다.
    (그냥 비우면 앞 쉘 벽이 한 번 더 안으로 밀려 두께 0 → 실패. 카티아도 쉘은 끝에 한 번이 원칙)"""
    report = report if report is not None else []
    filled = _wp(solid)
    for before, after in prior["pairs"]:
        filled = filled.union(_wp(before).cut(_wp(after)))
    opens = []
    for o in list(prior.get("open") or []) + [open_faces]:
        for f in (_faces(filled, o) or []):
            if all(not f.isSame(g) for g in opens):
                opens.append(f)
    out = vshell(filled, t, opens, thick, report, _again=False)
    if prior.get("t") is not None and abs(float(prior["t"]) - abs(t)) > 1e-6:
        report.append(f"앞 쉘 두께 {prior['t']} 대신 이번 두께 {abs(t)} 로 전체를 비움")
    report.insert(0, f"앞에서 이미 속을 비운 몸통이라 「{prior.get('name') or '앞 쉘'}」 과 합쳐 한 번에 비웠습니다")
    return out


def vshell(solid, t=2.0, open_faces=">Z", thick=(), report=None, prior=None, _again=True):
    """속 비우기(안쪽으로). thick = [(면 선택자 또는 면 목록, 두께), ...] 로 그 면만 두께를 다르게(예: 바닥 3mm, 옆 2mm).
    prior = 앞 쉘이 남긴 빈 속(remember_hollow). 그냥 비우기가 안 되면 그 속을 채워 다시 비운다."""
    report = report if report is not None else []
    if prior and _again:
        try:
            return vshell(solid, t, open_faces, thick, report, _again=False)
        except RuntimeError:
            del report[:]
            return vshell_again(solid, prior, t, open_faces, thick, report)
    s = _wp(solid)
    mk = BRepOffset_MakeOffset()
    mk.Initialize(s.val().wrapped, -abs(t), 1e-3, BRepOffset_Skin, True, False, GeomAbs_Intersection, False, False)
    for f in (_faces(s, open_faces) or []):
        mk.AddFace(f.wrapped)
    for sel, tt in thick:
        for f in (_faces(s, sel) or []):
            mk.SetOffsetOnFace(f.wrapped, -abs(tt))
    mk.MakeThickSolid()
    if mk.IsDone() and _ok(mk.Shape()):
        return _wp(cq.Shape.cast(mk.Shape()))
    report.append("두께 다른 쉘 실패 — 같은 두께로 다시")
    try:
        if isinstance(open_faces, (list, tuple)):
            return s.newObject(list(open_faces)).shell(-abs(t))
        return s.faces(open_faces).shell(-abs(t))
    except Exception:
        try:  # 모서리가 둥근(곡면) 몸통은 Arc 이음으로
            mk = BRepOffset_MakeOffset()
            mk.Initialize(s.val().wrapped, -abs(t), 1e-3, BRepOffset_Skin, False, False, GeomAbs_Arc, False, False)
            for f in (_faces(s, open_faces) or []):
                mk.AddFace(f.wrapped)
            mk.MakeThickSolid()
            if mk.IsDone() and _ok(mk.Shape()):
                return _wp(cq.Shape.cast(mk.Shape()))
        except Exception:
            pass
    if not _again:
        raise RuntimeError("속 비우기 실패(두께가 곡률 반지름보다 큰 곳이 있을 수 있음)")
    raise RuntimeError("속 비우기 실패 — 두께가 곡률 반지름보다 큰 곳이 있거나, 이미 속을 비운 몸통일 수 있음"
                       "(쉘은 끝에 한 번: 앞 쉘을 끄고 이 작업의 thick 로 면마다 두께를 주세요)")


# ───────── 리브 ─────────
def _bb(solid):
    """빠른 외곽 상자(삼각형 없이 — cq BoundingBox 는 「최적」이라 큰 몸통에서 0.2초)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.Add_s(_wp(solid).val().wrapped, b, False)
    x0, y0, z0, x1, y1, z1 = b.Get()
    return x0, y0, z0, x1, y1, z1


class _Rays:
    """한 몸통에 광선 여러 번(아래로) — 교점 계산기를 한 번만 싣는다."""
    def __init__(self, solid):
        from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
        self.sh = _wp(solid).val().wrapped
        b = _bb(solid)
        self.zmin, self.zmax = b[2], b[5]
        self.it = IntCurvesFace_ShapeIntersector()
        self.it.Load(self.sh, 1e-6)

    def _hits(self, x, y):
        """몸통 위 밖에서 아래로 쏜 광선의 교점 높이(위→아래). 홀짝으로 안/밖: 첫 교점 아래가 살."""
        from OCP.gp import gp_Lin
        top = self.zmax + 1.0
        self.it.Perform(gp_Lin(gp_Pnt(x, y, top), gp_Dir(0, 0, -1)), 0.0, top - self.zmin + 1.0)
        zs = sorted({round(self.it.Pnt(i).Z(), 6) for i in range(1, self.it.NbPnt() + 1)}, reverse=True)
        out = []
        for z in zs:  # 맞닿음(같은 높이 두 번)은 위 set 으로 합쳐짐
            if not out or out[-1] - z > 1e-5:
                out.append(z)
        return out

    def floor(self, x, y, z_top, depth=0.0):
        """z_top 아래 첫 「살 윗면」 높이(그 아래 살 두께 > depth). 못 찾으면 None."""
        zs = self._hits(x, y)
        for i in range(0, len(zs) - 1, 2):  # i 번째 = 살 시작(윗면), i+1 = 살 끝(아랫면)
            if zs[i] <= z_top + 1e-6:
                return zs[i] if zs[i] - zs[i + 1] > depth else None
        return None

    def flat(self, pts, z0, z_top, depth=0.3):
        """pts 모두에서 바닥이 z0 이고 그 아래 depth 넘게 살이 있나 — 조각 방식을 써도 되나."""
        for x, y in pts:  # z_top 아래 첫 살 덩어리가 z0 에서 시작하거나(바닥), z0 위에서 시작해 z0-depth 아래까지 이어지면(앞 리브 · 보스) 통과
            zs = self._hits(x, y)
            seg = next(((zs[i], zs[i + 1]) for i in range(0, len(zs) - 1, 2) if zs[i] <= z_top + 1e-6), None)
            if seg is None or seg[0] < z0 - 1e-3 or seg[1] > z0 - depth:
                return False
        return True


def _floor_z(solid, x, y, z_top, rays=None):
    """(x,y) 에서 z_top 아래로 내려가며 만나는 첫 재료 윗면 높이 — 컵 안쪽 바닥을 찾는다.
    (옛 판은 입체∩선 결과가 늘 비어 바닥 바깥면 zmin 에 세웠다 — 보스 · 리브가 바닥 아래로 0.3 삐져나옴)"""
    rays = rays or _Rays(solid)
    z = rays.floor(x, y, z_top)
    return rays.zmin if z is None else z


def _rib_pts(x0, y0, x1, y1, d):
    """리브 선 양옆 d 거리 점 10개(바닥이 평평한지 볼 자리)."""
    L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L
    return [(x0 + (x1 - x0) * k - s_ * uy * d, y0 + (y1 - y0) * k + s_ * ux * d) for k in (0.02, 0.25, 0.5, 0.75, 0.98) for s_ in (1, -1)]


def _rib_flared(x0, y0, x1, y1, t, tt, h, z0, rr):
    """뿌리 R 이 든 리브 단면(사다리꼴 + 양쪽 오목 호)을 선 방향으로 민 입체. 끝은 0.3 씩 더 길게(벽에 묻힘)."""
    L = math.hypot(x1 - x0, y1 - y0)
    xs = t / 2 - (t - tt) / 2 / h * rr  # 높이 rr 에서 옆선 x
    sec = (cq.Workplane("XZ").moveTo(-(t / 2 + rr), -0.3).lineTo(t / 2 + rr, -0.3).lineTo(t / 2 + rr, 0)
           .radiusArc((xs, rr), rr).lineTo(tt / 2, h).lineTo(-tt / 2, h).lineTo(-xs, rr).radiusArc((-(t / 2 + rr), 0), rr).close())
    r_ = sec.extrude(-(L + 0.6)).translate((0, -0.3, 0))
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0)) - 90
    return r_.rotate((0, 0, 0), (0, 0, 1), ang).translate((x0, y0, z0))


_BOSS_MEMO = {}


def _boss_flared(x, y, z0, r0, r1, h, rr, hole, hd, n, gt, gh, gw):
    """같은 치수 보스는 원점 조각을 한 번만 만들고 옮겨 쓴다(한 부품의 보스 여럿 · 다시 만들기)."""
    key = tuple(round(float(v), 6) for v in (r0, r1, h, rr, hole, hd, n, gt, gh, gw))
    if key not in _BOSS_MEMO:
        if len(_BOSS_MEMO) > 64:
            _BOSS_MEMO.clear()
        _BOSS_MEMO[key] = _boss_flared0(r0, r1, h, rr, hole, hd, n, gt, gh, gw)
    p = _BOSS_MEMO[key]
    return None if p is None else cq.Workplane(obj=p.translate(cq.Vector(x, y, z0)))


def _boss_flared0(r0, r1, h, rr, hole, hd, n, gt, gh, gw):
    """뿌리 R 이 든 보스(회전 단면, 구멍 포함) + 거싯 n 개(오목 호 단면 막대 ∩ 삼각 옆모양)를 한 입체로.
    OCC 합치기가 이 모양에서 가끔 부피를 틀리게 내서, 부피 범위를 검사해 틀리면 None(부르는 쪽이 옛 방식으로)."""
    xs = r0 - (r0 - r1) / h * rr
    inner = hole / 2 if hole else 0.0
    zb = h - hd if hole else 0.0
    blind = bool(hole) and zb > 1e-9
    w = cq.Workplane("XZ").moveTo(0 if (blind or not hole) else inner, -0.3).lineTo(r0 + rr, -0.3).lineTo(r0 + rr, 0)
    w = w.radiusArc((xs, rr), rr).lineTo(r1, h).lineTo(inner, h)
    if blind:  # 막힌 구멍
        w = w.lineTo(inner, zb).lineTo(0, zb)
    b = w.close().revolve(360, (0, 0, 0), (0, 1, 0)).val()
    out = b
    if n:
        sec = (cq.Workplane("YZ").moveTo(-gt / 2 - rr, -0.3).lineTo(gt / 2 + rr, -0.3).lineTo(gt / 2 + rr, 0).radiusArc((gt / 2, rr), -rr)
               .lineTo(gt / 2, gh + 1).lineTo(-gt / 2, gh + 1).lineTo(-gt / 2, rr).radiusArc((-gt / 2 - rr, 0), -rr).close())
        bar = sec.extrude(gw + 0.3).translate((r0 - 0.3, 0, 0))
        tri = (cq.Workplane("XZ").polyline([(r0 - 0.3, -0.3), (r0 + gw, -0.3), (r0 + gw, 0.0), (r0 - 0.3, gh)])
               .close().extrude(gt / 2 + rr + 1, both=True))
        g0 = bar.intersect(tri).val().Solids()[0]
        gs = [g0.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 360.0 * i / n) for i in range(n)]
        out = b.fuse(*gs, tol=1e-4).clean()
        vb, vo = b.Volume(), out.Volume()
        if not (out.isValid() and vb < vo <= vb + n * g0.Volume() + 1e-6):
            return None
    return out


def rib(solid, x0, y0, x1, y1, t=1.5, h=10.0, z0=None, draft=1.0, root_r=0.5, top_r=0.0, report=None, h1=None, strict=False):
    """구배 리브: 뿌리 두께 t, 위로 갈수록 양쪽 draft° 씩 얇아짐. z0 를 안 주면 선 가운데 아래 바닥을 찾아 세운다.
    끝은 몸통 안으로 조금 묻어(0.3mm) 옆벽에 붙어도 틈이 없다. 뿌리 필렛 root_r(권장 t 의 25~50%)."""
    report = report if report is not None else []
    s = _wp(solid)
    rays = _Rays(s); ztop = _bb(s)[5] - 1e-3
    if z0 is None:
        zs = [rays.floor(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, ztop) for k in (0.1, 0.3, 0.5, 0.7, 0.9)]
        zs = [z for z in zs if z is not None]
        z0 = min(zs) if zs else _floor_z(s, (x0 + x1) / 2, (y0 + y1) / 2, ztop, rays)
    L = math.hypot(x1 - x0, y1 - y0)
    if L < 1e-6:
        raise RuntimeError("리브 길이가 0 입니다")
    tt = max(t - 2 * h * math.tan(math.radians(draft)), 0.3 * t)  # 끝 두께(너무 얇으면 못 채움)
    if t - 2 * h * math.tan(math.radians(draft)) < 0.3 * t:
        report.append("리브가 너무 높아 끝 두께를 뿌리의 30% 로 맞춤")
    if h1 is not None and abs(h1 - h) > 1e-6:  # 거싯(삼각 리브): 시작 높이 h → 끝 높이 h1, 두께는 t 그대로(구배는 끝 두께로 근사)
        tm = (t + tt) / 2
        side = cq.Workplane("YZ").polyline([(-0.3, -0.3), (L + 0.3, -0.3), (L + 0.3, max(h1, 0.05)), (-0.3, h)]).close()
        r_ = side.extrude(tm / 2, both=True)
    else:
        prof = cq.Workplane("XZ").polyline([(-t / 2, -0.3), (t / 2, -0.3), (tt / 2, h), (-tt / 2, h)]).close()
        r_ = prof.extrude(-(L + 0.6)).translate((0, -0.3, 0))  # XZ 평면의 -방향 = +Y
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0)) - 90
    r_ = r_.rotate((0, 0, 0), (0, 0, 1), ang).translate((x0, y0, z0))
    # 빠른 길: 바닥이 평평하면 뿌리 R 을 단면에 넣어(오목 호) 밀어 만든다 — 필렛 계산 없이 한 번 합침
    if root_r > 0 and h1 is None and root_r <= 0.5 * h and rays.flat(_rib_pts(x0, y0, x1, y1, t / 2 + root_r + 0.5), z0, ztop):
        try:
            piece = _rib_flared(x0, y0, x1, y1, t, tt, h, z0, root_r)
            out = s.union(piece)
            if out.vals() and 0.3 * piece.val().Volume() < out.val().Volume() - s.val().Volume() <= piece.val().Volume() + 1e-3:
                return out
        except Exception:
            pass
    out = s.union(r_)
    if root_r > 0:
        # 뿌리 모서리: 새로 생긴 모서리 중 z≈z0 인 것
        old = {e.hashCode() for e in s.edges().vals()}
        es = [e for e in out.edges().vals() if abs(e.Center().z - z0) < 1e-3 and e.hashCode() not in old
              and _near_seg(e.Center(), x0, y0, x1, y1, t + 1)]
        out = safe_fillet(out, es, root_r, report, strict=strict)
    return out


def _near_seg(p, x0, y0, x1, y1, d):
    vx, vy = x1 - x0, y1 - y0
    L2 = vx * vx + vy * vy or 1.0
    u = max(0.0, min(1.0, ((p.x - x0) * vx + (p.y - y0) * vy) / L2))
    return math.hypot(p.x - (x0 + u * vx), p.y - (y0 + u * vy)) <= d


# ───────── 보스 ─────────
def boss(solid, x, y, od=8.0, hole=3.0, h=10.0, z0=None, draft=0.5, hole_depth=None, gussets=0, gusset_t=1.2,
         gusset_h=None, gusset_w=None, root_r=0.4, report=None, strict=False):
    """나사 보스: 바깥 od(뿌리), 구배 draft°, 속 구멍 hole(셀프태핑 기준 od≈2.2~2.5×hole), 거싯 gussets 개(보강 삼각 리브).
    z0 를 안 주면 (x,y) 아래 바닥을 찾아 그 위에 세운다."""
    report = report if report is not None else []
    s = _wp(solid)
    rays = _Rays(s); ztop = _bb(s)[5] - 1e-3
    if z0 is None:
        z0 = _floor_z(s, x, y, ztop, rays)
    if hole and od < 2.0 * hole:
        report.append(f"보스 두께가 얇습니다(바깥 {od} < 구멍×2 {2*hole}) — 나사가 벽을 깰 수 있음")
    r0 = od / 2; r1 = max(r0 - h * math.tan(math.radians(draft)), hole / 2 + 0.5 if hole else 0.3)
    base = cq.Vector(x, y, z0 - 0.3)
    b = cq.Workplane(obj=cq.Solid.makeCylinder(r0, h + 0.3, base, cq.Vector(0, 0, 1)) if abs(r0 - r1) < 1e-6  # 구배 0° = 원기둥
                     else cq.Solid.makeCone(r0, r1, h + 0.3, base, cq.Vector(0, 0, 1)))
    parts = [b]
    if gussets:
        gh = gusset_h if gusset_h is not None else h * 0.7
        gw = gusset_w if gusset_w is not None else od * 0.6
        for i in range(int(gussets)):
            a = 360.0 * i / int(gussets)
            g = (cq.Workplane("XZ").polyline([(r0 - 0.3, -0.3), (r0 + gw, -0.3), (r0 + gw, 0.0), (r0 - 0.3, gh)]).close()
                 .extrude(gusset_t / 2, both=True).rotate((0, 0, 0), (0, 0, 1), a).translate((x, y, z0)))
            parts.append(g)
    # 빠른 길: 바닥이 평평하면 뿌리 R 을 단면에 넣어(보스는 회전 단면, 거싯은 오목 호 단면 ∩ 삼각) 만든다 — 필렛 계산 없이 한 번 합침
    hd = hole_depth if hole_depth is not None else h
    gh_ = gusset_h if gusset_h is not None else h * 0.7
    gw_ = gusset_w if gusset_w is not None else od * 0.6
    reach = r0 + (gw_ if gussets else 0) + root_r + 0.5
    if (root_r > 0 and root_r <= 0.5 * h and (not gussets or (root_r <= 0.5 * gh_ and gw_ > 2 * root_r))
            and rays.flat([(x + reach * math.cos(math.radians(a)), y + reach * math.sin(math.radians(a))) for a in range(0, 360, 45)]
                          + [(x + r0 + 0.2, y)], z0, ztop)):
        try:
            piece = _boss_flared(x, y, z0, r0, r1, h, root_r, hole if hole and hd <= h + 1e-9 else 0, hd,
                                 int(gussets or 0), gusset_t, gh_, gw_)
            out = s.union(piece) if piece is not None else None
            if out is not None and out.vals() and 0.5 * piece.val().Volume() < out.val().Volume() - s.val().Volume() <= piece.val().Volume() + 1e-3:
                if hole and hd > h + 1e-9:
                    out = out.cut(cq.Workplane(obj=cq.Solid.makeCylinder(hole / 2, hd + 1, cq.Vector(x, y, z0 + h - hd), cq.Vector(0, 0, 1))))
                return out
        except Exception:
            pass
    out = s
    for p_ in parts:
        out = out.union(p_)
    if root_r > 0:
        old = {e.hashCode() for e in s.edges().vals()}
        es = [e for e in out.edges().vals() if abs(e.Center().z - z0) < 1e-3 and e.hashCode() not in old
              and math.hypot(e.Center().x - x, e.Center().y - y) < r0 + (gusset_w or od) + 1]
        out = safe_fillet(out, es, root_r, report, strict=strict)
    if hole:
        hd = hole_depth if hole_depth is not None else h
        cut = cq.Workplane(obj=cq.Solid.makeCylinder(hole / 2, hd + 1, cq.Vector(x, y, z0 + h - hd), cq.Vector(0, 0, 1)))
        out = out.cut(cut)
    return out


# ───────── 스냅핏(외팔보 고리) ─────────
def snap_strain(t, L, y):
    """외팔보 스냅핏 뿌리 변형률(일정 단면): ε = 1.5·t·y / L²  (t 두께, L 길이, y 걸림 깊이)."""
    return 1.5 * t * y / (L * L)


ALLOW_STRAIN = {"PP": 0.06, "ABS": 0.025, "PC": 0.04, "PC/ABS": 0.03, "POM": 0.06, "트라이탄": 0.04}  # 한 번 끼우는 기준(대략)

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(ALLOW_STRAIN, "strain")
except Exception:
    pass


def snap_hook(solid, x, y, z0, L=12.0, t=1.6, w=6.0, overhang=1.0, angle=0.0, lead=30.0, ret=90.0, material="ABS",
              root_r=0.4, report=None, strict=False):
    """외팔보 스냅핏: (x,y,z0) 뿌리에서 위로 L 만큼 선 보, 끝에 바깥(angle 방향)으로 overhang 만큼 걸림 턱.
    lead = 들어가는 쪽 경사(°), ret = 빠지는 쪽 각(90=안 빠짐). 변형률이 재질 허용보다 크면 report 에 적는다."""
    report = report if report is not None else []
    s = _wp(solid)
    eps = snap_strain(t, L, overhang)
    lim = ALLOW_STRAIN.get(material, 0.025)
    if eps > lim:
        report.append(f"스냅핏 변형률 {eps*100:.1f}% > {material} 허용 {lim*100:.1f}% — 길이를 늘리거나 걸림을 줄이세요")
    hl = overhang / math.tan(math.radians(lead)) if lead < 89 else 0.0  # 들어가는 경사 길이
    hr = overhang / math.tan(math.radians(ret)) if ret < 89 else 0.0
    hook_h = hl + hr + 0.6
    # XZ 단면(X=바깥 방향): 보 + 끝 턱
    pts = [(0, -0.3), (t, -0.3), (t, L - hook_h), (t + overhang, L - hook_h + hr), (t + overhang, L - hl - 0.0), (t, L), (0, L)]
    pts = [(px - t, pz) for px, pz in pts]  # 바깥면이 x=0 에 오게
    if hl < 1e-6:
        pts = [p for p in pts if p != (0.0, L)]
    beam = cq.Workplane("XZ").polyline(pts).close().extrude(w / 2, both=True)
    beam = beam.rotate((0, 0, 0), (0, 0, 1), angle).translate((x, y, z0))
    out = s.union(beam)
    if root_r > 0:
        old = {e.hashCode() for e in s.edges().vals()}
        es = [e for e in out.edges().vals() if abs(e.Center().z - z0) < 1e-3 and e.hashCode() not in old
              and math.hypot(e.Center().x - x, e.Center().y - y) < w + t]
        out = safe_fillet(out, es, root_r, report, strict=strict)
    return out


def snap_slot(solid, x, y, z, w=6.6, h=2.0, depth=5.0, angle=0.0):
    """스냅핏 상대편 걸림 구멍(창): (x,y,z) 를 가운데로 angle 방향 벽을 뚫는다."""
    s = _wp(solid)
    cut = cq.Workplane("XY").box(depth, w, h).translate((0, 0, 0)).rotate((0, 0, 0), (0, 0, 1), angle).translate((x, y, z))
    return s.cut(cut)


# ───────── 비교 채점(원본 대비) ─────────
def _mesh(shape, tol=0.05):
    import numpy as np
    vs, tris = shape.tessellate(tol, 0.2)
    V = np.array([(v.x, v.y, v.z) for v in vs], float); T = np.array(tris, int)
    return V[T]  # (n,3,3) 삼각형


def _sample(tri, n, seed=1):
    """삼각형 넓이 비례로 겉면 점 n 개."""
    import numpy as np
    rng = np.random.default_rng(seed)
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    idx = rng.choice(len(tri), n, p=a / a.sum())
    u, v = rng.random(n), rng.random(n)
    m = u + v > 1; u[m], v[m] = 1 - u[m], 1 - v[m]
    t = tri[idx]
    return t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0])


def _pt_tri(P, A, B, C):
    """점 P(n,3) 에서 삼각형(n,3) 까지 정확한 거리(Ericson 식, 벡터화)."""
    import numpy as np
    ab, ac, ap = B - A, C - A, P - A
    d1 = (ab * ap).sum(1); d2 = (ac * ap).sum(1)
    bp = P - B; d3 = (ab * bp).sum(1); d4 = (ac * bp).sum(1)
    cp = P - C; d5 = (ab * cp).sum(1); d6 = (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    den = va + vb + vc; den[den == 0] = 1e-30
    v = vb / den; w = vc / den
    Q = A + ab * v[:, None] + ac * w[:, None]
    # 모서리 · 꼭짓점 경우
    def seg(X, Y):
        d = Y - X; t = np.clip(((P - X) * d).sum(1) / np.maximum((d * d).sum(1), 1e-30), 0, 1)
        return X + d * t[:, None]
    out = (va >= 0) & (vb >= 0) & (vc >= 0)
    cand = [seg(A, B), seg(B, C), seg(C, A)]
    dist = np.min([np.linalg.norm(P - c, axis=1) for c in cand], axis=0)
    dist[out] = np.linalg.norm(P[out] - Q[out], axis=1)
    return dist


def _split_long(tri, L=1.0):
    """긴 삼각형(기둥 옆면처럼 길쭉한 띠)을 가장 긴 변의 가운데로 반씩 나눠 모든 변을 L 이하로 — 무게중심 이웃 찾기가 빗나가지 않게."""
    import numpy as np
    done = []
    while len(tri):
        e = np.stack([np.linalg.norm(tri[:, 1] - tri[:, 0], axis=1), np.linalg.norm(tri[:, 2] - tri[:, 1], axis=1),
                      np.linalg.norm(tri[:, 0] - tri[:, 2], axis=1)], 1)
        big = e.max(1) > L
        done.append(tri[~big])
        t = tri[big]
        if not len(t):
            break
        k = e[big].argmax(1)  # 가장 긴 변이 0번 변(0→1)이 되게 꼭짓점을 돌린다
        t = np.stack([np.roll(t[i], -k[i], axis=0) for i in range(len(t))]) if len(t) < 2000 else             np.where((k == 0)[:, None, None], t, np.where((k == 1)[:, None, None], t[:, [1, 2, 0]], t[:, [2, 0, 1]]))
        m = (t[:, 0] + t[:, 1]) / 2
        tri = np.concatenate([np.stack([t[:, 0], m, t[:, 2]], 1), np.stack([m, t[:, 1], t[:, 2]], 1)])
    return np.concatenate(done)


def _dist_to_mesh(P, tri, k=16):
    import numpy as np
    from scipy.spatial import cKDTree
    tri = _split_long(tri)
    cen = tri.mean(1)
    tree = cKDTree(cen)
    _, nb = tree.query(P, k=min(k, len(tri)))
    best = np.full(len(P), np.inf)
    for j in range(nb.shape[1]):
        t = tri[nb[:, j]]
        best = np.minimum(best, _pt_tri(P, t[:, 0], t[:, 1], t[:, 2]))
    return best


def compare(a, b, n=60000, tol=0.05, within=1.0):
    """원본 대비 채점: 부피 차(%) · 겉면 최대 어긋남(양방향 하우스도르프, mm) · 평균 · within mm 안에 든 겉면 비율.
    a=만든 것, b=원본. 겉면을 넓이 비례로 n 점씩 뽑아 상대 삼각망까지 정확한 거리를 잰다(모양 오차 = 망 오차 tol)."""
    import numpy as np
    A = _wp(a).val() if not isinstance(a, cq.Shape) else a
    B = _wp(b).val() if not isinstance(b, cq.Shape) else b
    va, vb = A.Volume(), B.Volume()
    ta, tb = _mesh(A, tol), _mesh(B, tol)
    pa, pb = _sample(ta, n // 2), _sample(tb, n // 2, 2)
    da, db = _dist_to_mesh(pa, tb), _dist_to_mesh(pb, ta)
    ia, ib = int(da.argmax()), int(db.argmax())
    worst = (pa[ia], "만든 것") if da[ia] >= db[ib] else (pb[ib], "원본")
    return {"vol": round(va, 1), "vol_ref": round(vb, 1), "vol_diff_pct": round((va - vb) / vb * 100, 2),
            "max_dev": round(float(max(da.max(), db.max())), 3), "mean_dev": round(float((da.mean() + db.mean()) / 2), 3),
            "p95_dev": round(float(np.percentile(np.r_[da, db], 95)), 3),
            "within_pct": round(float((np.r_[da, db] <= within).mean() * 100), 1),
            "worst_at": tuple(round(float(x), 2) for x in worst[0]), "worst_side": worst[1],
            "_da": da, "_db": db, "_pa": pa, "_pb": pb}
