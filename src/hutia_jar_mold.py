# 믹서기 용기 금형 검사 — 김춘배 2026-12-11, 곽두팔 주간 일정 「김춘배 ②」(msg_9967c862)
# 용기(손잡이 · 주둥이가 붙은 통)는 한 방향으로 빠지지 않는다. 휴롬 · 시판 용기처럼 4 쪽 금형으로 본다:
#   위 코어(안쪽 · +Z 로 빠짐) · 옆 두 쪽(손잡이 · 주둥이를 지나는 XZ 면에서 갈라져 ±Y 로) · 바닥 인서트(-Z).
#   check(doc 또는 (body, env))  → {"wall": 두께, "core": 코어 구배 · 언더컷, "side": 옆 금형 언더컷, "parting": 분할선, "issues": [...]}
# 두께는 바깥 로프트 면에서 안쪽 로프트까지 법선으로 잰다(손잡이 · 고리 · 눈금 홈은 빼고).
import math

import cadquery as cq
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.gp import gp_Lin, gp_Pnt, gp_Dir

import hutia_mold as HM
import hutia_blender_jar as J

TINY = 0.5        # 이보다 가까이서 다시 만나는 걸림은 「미세 걸림」(경고) — 손잡이 굽은 안쪽 곡면 수치 오차 수준
MIN_DRAFT = 0.5   # 코어 쪽 구배 최소(°) — 투명 광택 면 기준 업계 지침 0.5~1°


def _isec(solid):
    i = IntCurvesFace_ShapeIntersector(); i.Load(solid.wrapped, 1e-6)
    return i


def _ray(isec, p, d, skip=1e-2, far=1e4):
    isec.Perform(gp_Lin(gp_Pnt(*p), gp_Dir(*d)), skip, far)
    ws = [isec.WParameter(k) for k in range(1, isec.NbPnt() + 1) if isec.WParameter(k) > skip]
    return min(ws) if ws else None


def _params(env):
    p = dict(J.DEF_BODY)
    p.update({k: float(env[k]) for k in env if k in J.DEF_BODY})
    return p


def wall_thickness(H, p, nz=12, nth=24):
    """축에서 바깥으로 쏜 선이 안 · 바깥 로프트를 지나는 거리 × 바깥 면 법선과의 각 = 벽 두께. 바닥 · 주둥이 띠는 뺀다."""
    outer = J._loft(J._body_rows(H, p))
    inner = J._loft(J._body_rows(H, p, inset=p["wall"], z0=p["floor_t"], z1=H + 5.0))
    io, ii = _isec(outer), _isec(inner)
    side = max(outer.Faces(), key=lambda f: f.Area())
    ts = []; low = None
    zs = [p["floor_t"] + 3 + (H - p.get("spout_h", 30) - p["floor_t"] - 6) * k / (nz - 1) for k in range(nz)]
    for z in zs:
        for j in range(nth):
            th = 2 * math.pi * j / nth; d = (math.cos(th), math.sin(th), 0.0)
            ro = _ray(io, (0, 0, z), d, skip=0.0); ri = _ray(ii, (0, 0, z), d, skip=0.0)
            if ro is None or ri is None:
                continue
            q = cq.Vector(ro * d[0], ro * d[1], z)
            nv = side.normalAt(q)
            t = (ro - ri) * abs(nv.x * d[0] + nv.y * d[1] + nv.z * d[2])
            ts.append(t)
            if low is None or t < low[0]:
                low = (t, (round(q.x, 1), round(q.y, 1), round(z, 1)))
    return {"min": min(ts), "max": max(ts), "mean": sum(ts) / len(ts), "n": len(ts), "low_at": low[1] if low else None}


def _samples(face, n=4):
    return HM._samples(face, n)


def side_undercuts(filled, H, n=4, hole_r=0.0):
    """옆 두 쪽(±Y) · 바닥 인서트(-Z) · 위(+Z)로 바깥 면이 막힘 없이 빠지는지. 돌려줌: 막힌 면 목록."""
    isec = _isec(filled); out = []; tot = 0; tiny = []
    for i, f in enumerate(filled.Faces()):
        bad = cnt = 0
        for p, nv in _samples(f, n):
            if (p[2] <= 0.5 or math.hypot(p[0], p[1]) < hole_r + 1.0) and nv[2] < -0.7 or p[2] < -0.01:
                d = (0, 0, -1)
            elif p[2] >= H - 0.05 and nv[2] > 0.7:
                d = (0, 0, 1)
            elif abs(p[1]) < 0.3:
                continue   # 분할선 위
            else:
                d = (0, 1 if p[1] > 0 else -1, 0)
            if sum(a * b for a, b in zip(nv, d)) < -1e-3:
                continue   # 빼는 쪽을 등진 면(다른 쪽 금형 · 코어 몫)
            cnt += 1
            q = [p[k] + nv[k] * 1e-2 for k in range(3)]
            h = _ray(isec, q, d)
            if h is not None:
                if h < TINY:   # 손잡이 굽은 안쪽처럼 0.5mm 안에서 바로 다시 만나는 것 — 따로 적는다
                    tiny.append({"face": i, "at": [round(x, 1) for x in p], "gap": round(h, 2)})
                else:
                    bad += 1
        tot += cnt
        if bad:
            c = f.Center(); out.append({"i": i, "area": f.Area(), "blocked": bad, "of": cnt, "center": [round(c.x, 1), round(c.y, 1), round(c.z, 1)]})
    side_undercuts.tiny = tiny
    return out, tot


def core_undercuts(cavity, n=4, min_draft=MIN_DRAFT):
    """코어(속 모양)를 +Z 로 뺄 때 걸리는 면. 면 바로 안쪽에서 위로 쏜 선이 코어 맨 위(입구)가 아닌 곳에서 먼저 나가면
    그 위에 몸통이 있다(오므린 벽 · 위를 보는 턱)."""
    isec = _isec(cavity); out = []
    top = cavity.BoundingBox().zmax
    sz = math.sin(math.radians(min_draft))
    for i, f in enumerate(cavity.Faces()):
        bad = cnt = 0
        for p, nv in _samples(f, n):
            if abs(nv[2]) < sz or p[2] > top - 0.05:
                continue   # 곧은 벽은 구배 부족에서 · 입구 면은 빼기
            q = [p[k] - nv[k] * 1e-2 for k in range(3)]
            isec.Perform(gp_Lin(gp_Pnt(*q), gp_Dir(0, 0, 1)), 1e-4, 1e4)
            hs = sorted(isec.WParameter(k) for k in range(1, isec.NbPnt() + 1) if isec.WParameter(k) > 1e-4)
            cnt += 1
            if hs and q[2] + hs[0] < top - 0.05:
                bad += 1
        if bad:
            c = f.Center(); out.append({"i": i, "area": f.Area(), "blocked": bad, "of": cnt, "center": [c.x, c.y, c.z]})
    return out


def check(body, env, min_draft=MIN_DRAFT):
    """body = 용기 몸통 입체(cq), env = 문서 파라미터 값(eval_params). 돌려줌: 보고 dict."""
    b = body.val() if hasattr(body, "val") else body
    p = _params(env); H = float(env.get("jar_hh") or J._H(p))
    full = J._loft(J._body_rows(H, p))
    inner = J._loft(J._body_rows(H, p, inset=p["wall"], z0=p["floor_t"], z1=H + 5.0))
    cavity = inner.intersect(full).cut(b)  # 코어 모양(속 · 리브 홈 포함, 바깥 눈금 홈은 뺀다)
    filled = b.fuse(cavity).clean()        # 바깥 모양(속 채움)
    issues = []
    # 두께
    wt = wall_thickness(H, p)
    var = (wt["max"] - wt["min"]) / wt["mean"]
    if var > 0.25:
        issues.append(f"두께 편차 {100 * var:.0f}% > 25% — {wt['min']:.2f}~{wt['max']:.2f}mm, 가장 얇은 곳 {wt['low_at']}")
    try:
        import hutia_design_rules as DR
        r = DR.molding_rules("Tritan")
        if not (r["wall_min"] <= wt["min"] and wt["max"] <= r["wall_max"]):
            issues.append(f"벽 두께 {wt['min']:.2f}~{wt['max']:.2f}mm 가 트라이탄 권장 {r['wall_min']}~{r['wall_max']}mm 밖")
    except Exception:
        pass
    # 코어(+Z): 구배 · 언더컷
    fa = HM.draft_analysis(cavity, (0, 0, 1), min_draft)
    straight = [f for f in fa if f["side"] in ("straight", "mixed") and f["center"][2] > p["floor_t"] + 0.5 and f["center"][2] < H - 0.5]
    uc = core_undercuts(cavity, min_draft=min_draft)
    for f in straight:
        issues.append(f"코어 구배 부족: 면 {f['i']}({f['area']:.0f}㎟) {f['draft_min']:.2f}°~{f['draft_max']:.2f}° @ {[round(x, 1) for x in f['center']]}")
    for u in uc:
        issues.append(f"코어 언더컷: 면 {u['i']}({u['area']:.0f}㎟) {u['blocked']}/{u['of']}점 @ {[round(x, 1) for x in u['center']]}")
    taper = math.degrees(math.atan((p["top_a"] - p["bot_a"]) / H))
    # 옆 금형(±Y) · 바닥 · 위
    su, tot = side_undercuts(filled, H, hole_r=p["blade_d"] / 2)
    for u in su:
        issues.append(f"옆 금형 언더컷: 면 {u['i']}({u['area']:.0f}㎟) {u['blocked']}/{u['of']}점 @ {u['center']}")
    # 분할선 = XZ 면(y=0)으로 자른 바깥 윤곽
    # 분할선 = XZ 면(y=0)과 바깥 모양이 만나는 선(바닥 칼날 구멍 둘레는 빼고 바깥 테두리만)
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.gp import gp_Pln, gp_Dir as _D
    try:
        sc = BRepAlgoAPI_Section(filled.wrapped, gp_Pln(gp_Pnt(0, 0, 0), _D(0, 1, 0)), True)
        es = cq.Shape.cast(sc.Shape()).Edges()
        hr = p["blade_d"] / 2 + 0.5
        pl = sum(e.Length() for e in es if not (abs(e.Center().x) < hr and e.Center().z < p["floor_t"] + 0.5 and e.Center().z > -p["ring_h"] - 0.5 and abs(e.Center().x) > hr - 1.5))
    except Exception:
        pl = 0.0
    if pl <= 0:
        issues.append("분할면(y=0)으로 자르지 못했습니다 — 바깥 모양이 올바른 입체인지 보세요")
    if not filled.isValid() or not b.isValid():
        issues.append("몸통 또는 바깥 모양이 올바른 입체가 아닙니다")
    tiny = getattr(side_undercuts, "tiny", [])
    return {"wall": wt, "taper_deg": taper, "tiny": tiny, "core": {"faces": len(fa), "straight": len(straight), "undercut": len(uc)},
            "side": {"undercut": len(su), "points": tot}, "parting": {"plane": "XZ(y=0) — 손잡이 · 주둥이를 지남", "length": pl,
                                                                      "core_pull": "+Z", "side_pull": "±Y", "bottom": "-Z 인서트"},
            "issues": issues, "ok": not issues}


def report_md(name, rep):
    w = rep["wall"]
    L = [f"# {name} 금형 검사", "",
         f"- 금형: 위 코어(+Z) · 옆 두 쪽({rep['parting']['side_pull']}, 분할면 {rep['parting']['plane']}) · 바닥 인서트(-Z)",
         f"- 분할선 길이 약 {rep['parting']['length']:.0f}mm",
         f"- 벽 두께 {w['min']:.2f}~{w['max']:.2f}mm(평균 {w['mean']:.2f}, {w['n']}점)",
         f"- 몸통 기울기(코어 구배) {rep['taper_deg']:.1f}°",
         f"- 코어 면 {rep['core']['faces']}개 중 구배 부족 {rep['core']['straight']} · 언더컷 {rep['core']['undercut']}",
         f"- 옆 금형 언더컷 {rep['side']['undercut']}(본 점 {rep['side']['points']})",
         f"- 미세 걸림(0.5mm 안, 경고) {len(rep.get('tiny', []))}점" + (f" — {rep['tiny'][:2]}" if rep.get('tiny') else ""), ""]
    L += ["## 고칠 것"] + ([f"- {x}" for x in rep["issues"]] or ["- 없음"])
    return "\n".join(L)
