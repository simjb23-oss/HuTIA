# 휴티아 믹서기(블렌더) 칼날 어셈블리 · 베이스 틀 + 칼날-용기 틈 검사(조태산 2026-12-11)
# hutia_library 의 틀 표(TEMPLATES)에 「믹서기 칼날 세트」 · 「믹서기 베이스」 를 더한다(원본은 고치지 않음 — import 한 줄).
#   L.make("믹서기 칼날 세트", blade_n=6, blade_r=42) · L.make("믹서기 베이스", base_w=190)
#   모든 치수는 문서 파라미터 표의 이름(=식)으로만 들어가므로, 표에서 값을 바꾸면 다시 만들기로 그대로 따라온다
#   (날 수도 원형 배열 n = blade_n/2 라 바뀐다 — 짝수만).
# 부품은 한 좌표계에 「제자리」로 만든다(하우징 바닥 z=0, 축은 Z). 조립 구속 없이 위치가 맞고, 베이스 위에 올릴 때만 옮긴다.
#
# 칼날 세트(아래→위): 아래 커플링(별 모양 이) · 칼날 축 · 베어링 아래/위 · 베어링 하우징(O-링 홈) · O-링 · 칼날(위로 꺾인 날 + 아래로 꺾인 날 번갈아)
# 베이스: 몸통(속 비움, 아래 열림) · 용기 안착 링 · 구동 구멍 · 인터록 구멍 · 앞면 다이얼 · 버튼 구멍 · 모터 · 구동 커플링 · 고무발 4
# O-링 홈은 굵기 cs 에서 폭 1.4·cs, 깊이 0.8·cs(정적 실 · 눌림 약 20% — JIS B 2406 / Parker 실무값).
#
# 틈 검사: clearance(blade_solid, jar_solid, min_side=2.0, min_bottom=1.5)
#   칼날을 Z 축으로 돌린 자취(높이마다 가장 먼 반지름을 돌린 회전체 = 기구 운동 한 바퀴와 같은 공간)와 용기 사이 가장 좁은 틈.
#   그 자리가 옆벽이면 옆 규정, 바닥이면 바닥 규정으로 본다. 겹치면 gap < 0. 돌려줌 {"gap", "where", "at", "ok", "msg"}.
#   check_docs(blade_doc, jar_doc, jar_part=None, jar_z=0) — 두 문서를 다시 만들어 바로 검사(용기는 김춘배 용기 틀이나 아무 문서).
import math

import numpy as np
import cadquery as cq

import hutia_model as M
import hutia_library as L
import hutia_axis_system  # noqa: F401 — 작업 「axis」(날 꺾임 평면) 를 쓴다
from hutia_sketch import Sketch

_P, _feat, _sketch = L._P, L._feat, L._sketch


def _poly_sk(pts_expr):
    """꼭짓점 (x식, y식) 목록 → 닫힌 스케치. 모든 점을 x · y 구속으로 묶어 파라미터를 따라오게."""
    s = Sketch(); ids = [s.point(float(i), float(i % 2)) for i in range(len(pts_expr))]
    for i in range(len(ids)):
        s.line_pts(ids[i], ids[(i + 1) % len(ids)])
    d = s.to_dict()
    d["cons"] = [c for i, (x, y) in enumerate(pts_expr) for c in (["x", ids[i], x], ["y", ids[i], y])]
    return d


def _circles_sk(items):
    """[(x식, y식, 반지름식)…] → 원 여러 개 스케치."""
    s = Sketch(); cons = []
    for k, (x, y, r) in enumerate(items):
        ci = s.circle(10.0 * k, 0.0, 1.0); c = s.circles[ci][0]
        cons += [["x", c, x], ["y", c, y], ["radius", ci, r]]
    d = s.to_dict(); d["cons"] = cons
    return d


def _part(doc, name, material):
    p = M.new_part(name); p["material"] = material; doc["parts"].append(p)
    return p


def _sk(p, plane, d, name):
    f = M.new_feature(p, "sketch", plane=plane, sk=d); f["name"] = name
    return f


# ───────── 칼날 세트 ─────────
def _blade(doc, name="칼날"):
    n = next((float(q["expr"]) for q in doc.get("params", []) if q["name"] == "blade_n"), 4)
    if int(n) % 2:
        raise ValueError(f"날 수는 짝수여야 합니다(위 · 아래 날을 번갈아 둡니다): {n:g}")
    p = _part(doc, name, "스테인리스")
    z = "blade_z"   # 아래 날 끝이 하우징 위로 1mm 넘게 뜨는 높이(파생 파라미터)
    _feat(p, "pad", "가운데 판", "가운데 판", ["허브", "칼날 판"], {"d": "지름"}, profile="circle", d="=hub_d", depth="=blade_t", z=f"={z}")
    for k, (bend, lab) in enumerate((("bend_up", "위 날"), ("bend_down", "아래 날"))):
        a0 = M.new_feature(p, "axis", rz=f"={k} * 360 / blade_n", oz=f"={z} + blade_t / 2"); a0["name"] = f"{lab} 방향"
        sign = "-" if k == 0 else ""
        a1 = M.new_feature(p, "axis", base=a0["id"], ox="=hub_d * 0.35", ry=f"={sign}{bend}"); a1["name"] = f"{lab} 꺾임"
        Lx = f"=(blade_r - hub_d * 0.35) / cos(radians({bend}))"
        sk = _sk(p, a1["id"], _poly_sk([("=0", "=-blade_w / 2"), (Lx, "=-blade_w * 0.18"), (Lx, "=blade_w * 0.32"), ("=0", "=blade_w / 2")]),
                 f"{lab} 모양")
        arm = _feat(p, "pad", lab, lab, [f"{lab}개", "날"], {"depth": "두께"}, sketch=sk["id"], depth="=blade_t", mid=1.0)
        _feat(p, "cpattern", f"{lab} 배열", f"{lab} 배열", ["날 수", "날 개수"], {"n": "날 수(반)"},
              feature=arm["id"], n="=blade_n / 2", angle=360.0, axis="Z")
    _feat(p, "hole", "축 구멍", "칼날 축 구멍", ["가운데 구멍"], {"d": "구멍 지름"}, d="=shaft_d * 0.75", x=0.0, y=0.0)
    return p


def _housing(doc, name="베어링 하우징"):
    p = _part(doc, name, "알루미늄")
    Ro, rb, rs = "house_d / 2", "brg_od / 2", "shaft_d / 2 + 0.5"
    g0, gw, gd = "house_h * 0.55", "oring_cs * 1.4", "oring_cs * 0.8"
    pts = [[f"={rb}", 0], [f"={Ro}", 0], [f"={Ro}", f"={g0}"], [f"={Ro} - {gd}", f"={g0}"], [f"={Ro} - {gd}", f"={g0} + {gw}"],
           [f"={Ro}", f"={g0} + {gw}"], [f"={Ro}", "=house_h"], [f"={rb}", "=house_h"], [f"={rb}", "=house_h - brg_w"],
           [f"={rs}", "=house_h - brg_w"], [f"={rs}", "=brg_w"], [f"={rb}", "=brg_w"]]
    _feat(p, "revolve", "하우징 몸통", "하우징", ["베어링 하우징", "축 통"], {}, pts=pts, angle=360.0)
    return p


def _bearing(doc, name, z):
    p = _part(doc, name, "스테인리스")
    pts = [["=shaft_d / 2", f"={z}"], ["=brg_od / 2", f"={z}"], ["=brg_od / 2", f"={z} + brg_w"], ["=shaft_d / 2", f"={z} + brg_w"]]
    _feat(p, "revolve", "베어링", "베어링", ["볼베어링"], {}, pts=pts, angle=360.0)
    return p


def _oring(doc, name="O-링"):
    p = _part(doc, name, "실리콘")
    rc, zc = "house_d / 2 - oring_cs * 0.8 + oring_cs / 2", "house_h * 0.55 + oring_cs * 0.7"
    pts = [[f"={rc} + oring_cs / 2 * {math.cos(2 * math.pi * i / 16):.6f}", f"={zc} + oring_cs / 2 * {math.sin(2 * math.pi * i / 16):.6f}"]
           for i in range(16)]
    _feat(p, "revolve", "O-링", "O-링", ["패킹", "오링"], {}, pts=pts, angle=360.0)
    return p


def _shaft(doc, name="칼날 축"):
    p = _part(doc, name, "스테인리스")
    z0, z1 = "-(coup_h + 1)", "blade_z + blade_t + 4"
    # 커플링 · 칼날에 끼는 두 끝은 가는 축(지름 0.75배), 베어링 사이는 굵은 축
    pts = [[0, f"={z0}"], ["=shaft_d * 0.375", f"={z0}"], ["=shaft_d * 0.375", 0], ["=shaft_d / 2", 0], ["=shaft_d / 2", "=house_h + 1"],
           ["=shaft_d * 0.375", "=house_h + 1"], ["=shaft_d * 0.375", f"={z1}"], [0, f"={z1}"]]
    _feat(p, "revolve", "축", "축", ["칼날 축", "샤프트"], {}, pts=pts, angle=360.0)
    return p


def _coupling(doc, name="아래 커플링", top=False):
    """칼날 쪽(아래로 이) 또는 베이스 쪽(위로 이) 별 모양 커플링."""
    p = _part(doc, name, "POM")
    if top:   # 베이스 모터 쪽: 몸통 위에 이가 위로
        zb, zt = "base_h - coup_h - 6", "base_h - 6"
    else:     # 칼날 쪽: 몸통 아래로 이
        zb, zt = "-(coup_h + 1)", "-(coup_h + 1) - coup_h * 0.5"
    _feat(p, "pad", "커플링 몸통", "커플링", ["커플러", "구동 커플링"], {"d": "지름"}, profile="circle", d="=coup_d",
          depth="=coup_h", z=f"={zb}")
    tz = zt if top else zt
    tooth = _feat(p, "pad", "커플링 이", "커플링 이", ["이", "톱니"], {"depth": "이 높이"}, profile="poly",
                  pts=[["=coup_d * 0.18", -1.5], ["=coup_d / 2", -1.5], ["=coup_d / 2", 1.5], ["=coup_d * 0.18", 1.5]],
                  depth="=coup_h * 0.5", z=f"={tz}")
    _feat(p, "cpattern", "이 배열", "이 배열", ["이 수"], {"n": "이 수"}, feature=tooth["id"], n="=coup_teeth", angle=360.0, axis="Z")
    if not top:
        _feat(p, "hole", "축 구멍", "커플링 축 구멍", [], {"d": "구멍 지름"}, d="=shaft_d * 0.75", x=0.0, y=0.0)
    return p


def _blade_set(doc):
    _coupling(doc); _shaft(doc); _bearing(doc, "베어링 아래", "0"); _bearing(doc, "베어링 위", "house_h - brg_w")
    _housing(doc); _oring(doc); _blade(doc)


# ───────── 베이스 ─────────
def _base_body(doc, name="베이스 몸통"):
    p = _part(doc, name, "ABS")
    _feat(p, "pad", "몸통", "베이스 몸통", ["본체", "하우징"], {"w": "가로", "h": "세로", "depth": "높이"},
          profile="rect", w="=base_w", h="=base_d", depth="=base_h")
    _feat(p, "shell", "벽", "베이스 벽", ["살두께"], {"t": "두께"}, t="=wall", open="<Z")
    _feat(p, "pad", "용기 안착 링", "용기 안착", ["안착 링", "용기 자리"], {"d": "지름", "depth": "높이"},
          profile="circle", d="=seat_d", depth="=seat_h", z="=base_h")
    _feat(p, "hole", "구동 구멍", "구동 구멍", ["커플링 구멍"], {"d": "구멍 지름"}, d="=coup_d + 6", x=0.0, y=0.0)
    _feat(p, "hole", "인터록 구멍", "인터록", ["안전 스위치", "잠금 구멍"], {"d": "구멍 지름"}, d="=interlock_d",
          x="=seat_d / 2 - interlock_d", y=0.0)
    ax = M.new_feature(p, "axis", ox=0.0, oy="=-base_d / 2", oz="=base_h * 0.45", xx=1.0, xy=0.0, xz=0.0, yx=0.0, yy=0.0, yz=1.0)
    ax["name"] = "앞면 좌표계"
    sk = _sk(p, ax["id"], _circles_sk([("=0", "=0", "=dial_d / 2"), ("=-(dial_d / 2 + btn_gap)", "=0", "=btn_d / 2"),
                                       ("=dial_d / 2 + btn_gap", "=0", "=btn_d / 2")]), "조작부 구멍")
    cut = _feat(p, "pad", "조작부", "조작부", ["다이얼 구멍", "버튼 구멍", "조작 패널"], {}, sketch=sk["id"], depth="=wall * 3",
                mid=1.0)
    cut["op"] = "cut"
    return p


def _motor(doc, name="모터"):
    p = _part(doc, name, "구리")
    pts = [[0, "=wall + foot_h * 0"], ["=motor_d / 2", "=wall"], ["=motor_d / 2", "=base_h - coup_h - 10"],
           ["=4", "=base_h - coup_h - 10"], ["=4", "=base_h - coup_h - 6"], [0, "=base_h - coup_h - 6"]]
    _feat(p, "revolve", "모터", "모터", ["모터 몸통"], {}, pts=pts, angle=360.0)
    return p


def _feet(doc, name="고무발"):
    p = _part(doc, name, "실리콘")
    for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        _feat(p, "pad", f"발 {i + 1}", "고무발", ["발", "미끄럼 방지"], {"d": "지름", "depth": "높이"}, profile="circle",
              d="=foot_d", depth="=foot_h", x=f"={sx} * (base_w / 2 - foot_d)", y=f"={sy} * (base_d / 2 - foot_d)", z="=-foot_h")
    return p


def _base(doc):
    _base_body(doc); _motor(doc); _coupling(doc, "구동 커플링", top=True); _feet(doc)


# ───────── 틀 표에 더하기 ─────────
BLADE_PARAMS = [_P("blade_n", "날 수", 4, 2, 8, "개"), _P("blade_r", "날 끝 반지름", 40.0, 25.0, 70.0),
                _P("blade_w", "날 폭", 10.0, 6.0, 16.0), _P("blade_t", "날 두께", 1.5, 0.8, 3.0),
                _P("bend_up", "위 날 꺾임 각", 20.0, 0.0, 45.0, "°"), _P("bend_down", "아래 날 꺾임 각", 15.0, 0.0, 45.0, "°"),
                _P("hub_d", "가운데 판 지름", 22.0, 14.0, 40.0), _P("shaft_d", "축 지름", 8.0, 6.0, 12.0),
                _P("brg_od", "베어링 바깥 지름", 22.0, 14.0, 32.0), _P("brg_w", "베어링 폭", 7.0, 4.0, 10.0),
                _P("house_d", "하우징 지름", 44.0, 30.0, 70.0), _P("house_h", "하우징 높이", 30.0, 20.0, 50.0),
                _P("oring_cs", "O-링 굵기", 2.4, 1.5, 3.5), _P("coup_d", "커플링 지름", 30.0, 20.0, 45.0),
                _P("coup_h", "커플링 높이", 10.0, 6.0, 16.0), _P("coup_teeth", "커플링 이 수", 6, 4, 12, "개")]
BASE_PARAMS = [_P("base_w", "베이스 가로", 180.0, 120.0, 260.0), _P("base_d", "베이스 세로", 200.0, 120.0, 280.0),
               _P("base_h", "베이스 높이", 110.0, 70.0, 180.0), _P("wall", "벽 두께", 2.5, 1.5, 4.0),
               _P("seat_d", "용기 안착 지름", 120.0, 80.0, 180.0), _P("seat_h", "안착 링 높이", 12.0, 5.0, 25.0),
               _P("coup_d", "커플링 지름", 30.0, 20.0, 45.0), _P("coup_h", "커플링 높이", 10.0, 6.0, 16.0),
               _P("coup_teeth", "커플링 이 수", 6, 4, 12, "개"), _P("motor_d", "모터 지름", 80.0, 50.0, 110.0),
               _P("dial_d", "다이얼 지름", 30.0, 15.0, 50.0), _P("btn_d", "버튼 지름", 10.0, 6.0, 18.0),
               _P("btn_gap", "다이얼~버튼 거리", 18.0, 10.0, 40.0), _P("interlock_d", "인터록 구멍 지름", 6.0, 3.0, 10.0),
               _P("foot_d", "고무발 지름", 14.0, 8.0, 25.0), _P("foot_h", "고무발 높이", 6.0, 3.0, 12.0)]

NEW = [
    {"name": "믹서기 칼날 세트", "desc": "믹서기 칼날 어셈블리 — 꺾인 판금 날(위 · 아래 번갈아, 4 · 6날) · 칼날 축 · 베어링 2 · "
     "베어링 하우징(O-링 홈) · O-링 · 아래 별 커플링", "build": _blade_set, "params": BLADE_PARAMS,
     "derived": [("blade_z", "house_h + 2 + house_d / 2 * tan(radians(bend_down))", "칼날 높이(하우징 바닥에서)")]},
    {"name": "믹서기 베이스", "desc": "믹서기 베이스 — 속 빈 몸통 · 용기 안착 링 · 구동 · 인터록 구멍 · 앞면 다이얼 · 버튼 · 모터 · "
     "구동 커플링 · 고무발 4", "build": _base, "params": BASE_PARAMS},
]
_ALIASES = {"칼날": "믹서기 칼날 세트", "믹서기 칼날": "믹서기 칼날 세트", "블렌더 칼날": "믹서기 칼날 세트", "칼날 세트": "믹서기 칼날 세트",
            "믹서기 받침": "믹서기 베이스", "블렌더 베이스": "믹서기 베이스", "믹서 베이스": "믹서기 베이스"}


def install():
    for t in NEW:
        if t["name"] not in L._BY:
            L.TEMPLATES.append(t); L._BY[t["name"]] = t
    for a, n in _ALIASES.items():
        L._ALIAS.setdefault(a, n)
    try:
        L.FIT.setdefault("믹서기 칼날 세트", "separate"); L.FIT.setdefault("믹서기 베이스", "separate")
    except Exception:
        pass


install()


# ───────── 칼날-용기 틈 검사 ─────────
def _pts(solid, tol=0.05):
    """입체 겉면 점(모서리를 촘촘히 + 면 격자 꼭짓점)."""
    P = []
    for e in solid.Edges():
        L_ = e.Length()
        n = max(4, int(L_ / 0.5))
        P += [e.positionAt(t).toTuple() for t in np.linspace(0, 1, n)]
    vs, _ = solid.tessellate(tol)
    P += [v.toTuple() for v in vs]
    return np.array(P)


def envelope(blade, dz=0.25):
    """칼날을 Z 축으로 한 바퀴 돌린 자취(높이마다 가장 먼 반지름을 돌린 회전체)."""
    blade = blade.val() if hasattr(blade, "val") else blade
    P = _pts(blade); r = np.hypot(P[:, 0], P[:, 1]); z = P[:, 2]
    zs = np.arange(z.min(), z.max() + dz, dz); prof = [(0.0, float(z.min()))]
    for z0 in zs:
        m = np.abs(z - z0) <= dz * 0.75
        if m.any():
            prof.append((float(r[m].max()), float(min(max(z0, z.min()), z.max()))))
    prof.append((0.0, float(z.max())))
    return cq.Workplane("XZ").polyline(prof).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()


def clearance(blade, jar, min_side=2.0, min_bottom=1.5):
    """칼날 회전 자취 vs 용기 사이 가장 좁은 틈(mm)과 그 자리(옆 · 바닥). blade · jar 는 cq 입체(Workplane 도 됨), 같은 좌표계 · 회전축 = Z.
    돌려줌 {"gap"(가장 좁은 틈), "where": "옆"|"바닥", "at": (반지름, 높이), "side", "bottom", "ok", "msg"}
    — 옆벽 · 바닥을 따로 재서 각 규정과 견준다. 자취가 용기와 겹치면 gap < 0(겹친 부피로 어림)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    jar = jar.val() if hasattr(jar, "val") else jar
    env = envelope(blade)
    try:
        ov = env.intersect(jar).Volume()
    except Exception:
        ov = 0.0
    if ov > 1e-3:
        return {"gap": -ov, "where": "겹침", "at": None, "side": None, "bottom": None, "ok": False,
                "msg": f"칼날 자취가 용기와 겹칩니다(겹친 부피 {ov:.1f}mm³) — 날 반지름을 줄이거나 용기를 넓히세요"}
    best = {"옆": None, "바닥": None}
    for f in jar.Faces():   # 면마다 가장 가까운 거리 — 틈 방향으로 옆 · 바닥을 가른다
        ds = BRepExtrema_DistShapeShape(env.wrapped, f.wrapped)
        if not ds.IsDone() or ds.NbSolution() < 1:
            continue
        a, b = ds.PointOnShape1(1), ds.PointOnShape2(1)
        dr = math.hypot(b.X(), b.Y()) - math.hypot(a.X(), a.Y())
        w = "바닥" if abs(b.Z() - a.Z()) > abs(dr) else "옆"   # 틈이 위아래로 벌어졌으면 바닥(축 구멍 테두리 포함), 옆으로면 옆벽
        g = float(ds.Value())
        if best[w] is None or g < best[w][0]:
            best[w] = (g, (math.hypot(a.X(), a.Y()), a.Z()))
    if best["옆"] is None and best["바닥"] is None:
        return {"gap": None, "where": None, "at": None, "ok": False, "msg": "틈을 재지 못했습니다"}
    side = best["옆"][0] if best["옆"] else None
    bottom = best["바닥"][0] if best["바닥"] else None
    where = min((w for w in best if best[w]), key=lambda w: best[w][0])
    msg = []
    if side is not None and side < min_side:
        msg.append(f"옆 틈 {side:.2f}mm < 규정 {min_side:g}mm (반지름 {best['옆'][1][0]:.1f} · 높이 {best['옆'][1][1]:.1f})")
    if bottom is not None and bottom < min_bottom:
        msg.append(f"바닥 틈 {bottom:.2f}mm < 규정 {min_bottom:g}mm (반지름 {best['바닥'][1][0]:.1f} · 높이 {best['바닥'][1][1]:.1f})")
    return {"gap": best[where][0], "where": where, "at": best[where][1], "side": side, "bottom": bottom,
            "ok": not msg, "msg": "통과" if not msg else " · ".join(msg)}


def _doc_solid(doc, only=None, dz=0.0):
    built = M.rebuild_doc(doc)[0]
    sols = []
    for p, b in zip(doc["parts"], built):
        if only and p["name"] not in only:
            continue
        s = b[0] if isinstance(b, (tuple, list)) else b
        if s is not None:
            sols.append(s.val())
    if not sols:
        raise RuntimeError("검사할 입체가 없습니다")
    sh = sols[0] if len(sols) == 1 else cq.Compound.makeCompound(sols)
    return sh.translate(cq.Vector(0, 0, dz))


def check_docs(blade_doc, jar_doc, jar_part=None, jar_z=0.0, blade_part="칼날", **kw):
    """칼날 세트 문서의 「칼날」 부품과 용기 문서(jar_part 이름 또는 전체)를 jar_z 만큼 올려 검사."""
    b = _doc_solid(blade_doc, [blade_part])
    j = _doc_solid(jar_doc, [jar_part] if jar_part else None, jar_z)
    return clearance(b, j, **kw)
