# 휴티아 믹서기(블렌더) 칼날 어셈블리 틀 — 조태산 2026-12-11. 주간 일정표 대기열 ①(hutia_appliance_schedule_1211.md).
# import 하면 hutia_library 에 틀 두 개가 붙는다(원본은 고치지 않음):
#   「믹서기 칼날 4날」 — 위로 굽힌 날 2 + 아래로 굽힌 날 2
#   「믹서기 칼날 6날」 — 위 2 + 평날 2 + 아래 2
# 부품(아래 → 위): 아래 커플링(PP, 이빨 n) · 베어링 하우징(알루미늄, 바깥 O-링 홈 · 위 보스 · 베어링 자리) · 베어링 2개 ·
#   패킹(실리콘 O-링, 홈 표준 깊이 0.75×굵기 · 폭 1.35×굵기) · 칼날(스테인리스 판, 허브 + 굽힌 날) · 칼날 축(스테인리스).
# 맞닿는 원통 면(축-베어링 · 베어링-하우징 · O-링-홈 바닥)은 0.01~0.02mm 띄운다 — 면이 겹치면 겹침 계산(불리언)이 멈춘다.
# 모든 치수는 문서 파라미터(식)라서 「칼날 지름 100」 · 「굽힘 각 25」 처럼 바꾸면 전부 따라온다.
# 부품은 처음부터 제자리(z: 하우징 바닥 = 0)에 만들어 조립 구속 없이도 맞는다. 같은 축 구속만 걸어 둔다(옮겨도 축이 맞게).
#   check(doc) → {"interference": [(부품, 부품, 겹친 부피)…], "tip_d": 칼날 끝 지름, "errors": {…}} — 시험 · 화면용.
# 칼날 회전 날은 좌표계 작업(hutia_axis_system)으로 돌린 평면 위 단면을 회전해 만든다.
import math

import hutia_model as M
import hutia_library as L
import hutia_axis_system  # noqa: F401 — 작업 종류 「axis」
from hutia_sketch import Sketch

_DEF = {"blade_d": 90.0, "blade_t": 1.5, "blade_w": 12.0, "bend": 20.0, "bend_at": 24.0, "hub_d": 24.0,
        "shaft_d": 8.0, "housing_d": 40.0, "housing_h": 22.0, "brg_od": 22.0, "brg_w": 7.0, "oring_cs": 2.5,
        "cpl_d": 30.0, "cpl_h": 10.0, "cpl_teeth": 6}


def _env():
    return dict(_DEF)


def _ev(e, env):
    return M.safe_eval(e, env) if isinstance(e, str) else float(e)


def _fixed_poly(pts, env):
    """점 좌표가 모두 식으로 묶인 닫힌 다각형 스케치(평면 x = 반지름, y = 높이)."""
    s = Sketch()
    ids = [s.point(_ev(x, env), _ev(y, env)) for x, y in pts]
    for i in range(len(ids)):
        s.line_pts(ids[i], ids[(i + 1) % len(ids)])
    for pid, (x, y) in zip(ids, pts):
        s.add("x", pid, x).add("y", pid, y)
    return s


# 자주 쓰는 식
HB = "=housing_h + 1"                      # 칼날 허브 바닥 높이(하우징 보스 위 1mm 와셔 틈)
RB = "=hub_d/2 + 2"                         # 하우징 위 보스 반지름
GD, GW = "=0.75*oring_cs", "=1.35*oring_cs"  # O-링 홈 깊이 · 폭(정적 실 표준 근사)
ZG = "=(housing_h - 6)/2"                   # 홈 가운데 높이


def _x(e):
    return e if isinstance(e, (int, float)) else "=" + e.lstrip("=")


def _housing(doc, env):
    p = M.new_part("베어링 하우징"); doc["parts"].append(p); p["material"] = "알루미늄"
    pts = [("=brg_od/2", 0), ("=housing_d/2", 0), ("=housing_d/2", "=(housing_h - 6)/2 - 0.675*oring_cs"),
           ("=housing_d/2 - 0.75*oring_cs", "=(housing_h - 6)/2 - 0.675*oring_cs"),
           ("=housing_d/2 - 0.75*oring_cs", "=(housing_h - 6)/2 + 0.675*oring_cs"),
           ("=housing_d/2", "=(housing_h - 6)/2 + 0.675*oring_cs"), ("=housing_d/2", "=housing_h - 6"),
           (RB, "=housing_h - 6"), (RB, "=housing_h"), ("=shaft_d/2 + 0.5", "=housing_h"),
           ("=shaft_d/2 + 0.5", "=housing_h - 2"), ("=brg_od/2", "=housing_h - 2")]
    sk = L._sketch(p, "XZ", _fixed_poly(pts, env), "하우징 단면")
    L._feat(p, "revolve", "몸통", "하우징", ["베어링 하우징", "하우징 몸통", "칼날 받침"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _bearings(doc, env):
    p = M.new_part("베어링"); doc["parts"].append(p); p["material"] = "스테인리스"
    for name, z0 in (("아래 베어링", 0), ("위 베어링", "=housing_h - 2 - brg_w")):
        z1 = "=brg_w" if z0 == 0 else "=housing_h - 2"
        sk = L._sketch(p, "XZ", _fixed_poly([("=shaft_d/2 + 0.01", z0), ("=brg_od/2 - 0.01", z0), ("=brg_od/2 - 0.01", z1), ("=shaft_d/2 + 0.01", z1)], env), name + " 단면")
        L._feat(p, "revolve", name, name, ["베어링"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _packing(doc, env):
    p = M.new_part("패킹"); doc["parts"].append(p); p["material"] = "실리콘"
    s = Sketch(); c = s.circle(_ev("=housing_d/2 - 0.25*oring_cs", env), _ev(ZG, env), _ev("=oring_cs/2", env))
    s.add("x", s.circles[c][0], "=housing_d/2 - 0.75*oring_cs + oring_cs/2 + 0.02").add("y", s.circles[c][0], ZG).add("diameter", c, "=oring_cs")
    sk = L._sketch(p, "XZ", s, "O-링 단면")
    L._feat(p, "revolve", "O-링", "패킹", ["오링", "O링", "실링", "고무 링"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _coupling(doc, env):
    p = M.new_part("커플링"); doc["parts"].append(p); p["material"] = "PP"
    pts = [("=shaft_d/2 + 0.01", "=-1 - cpl_h"), ("=cpl_d/2", "=-1 - cpl_h"), ("=cpl_d/2", -1), ("=shaft_d/2 + 0.01", -1)]
    sk = L._sketch(p, "XZ", _fixed_poly(pts, env), "커플링 단면")
    L._feat(p, "revolve", "몸통", "커플링", ["아래 커플링", "구동 커플링", "드라이브 커플링"], {}, sketch=sk["id"], angle=360, axis="V")
    t = L._feat(p, "pad", "이빨", "커플링 이빨", ["이빨", "톱니", "커플링 톱니"], {"depth": "이빨 높이"},
                profile="rect", w="=cpl_d/2 - shaft_d/2 - 2", h=4.0, x="=(cpl_d/2 + shaft_d/2 + 2)/2", y=0.0, z="=-5 - cpl_h", depth=4.0)
    L._feat(p, "cpattern", "이빨 배열", "커플링 이빨 배열", ["이빨 개수"], {"n": "이빨 수"}, feature=t["id"], n="=cpl_teeth", angle=360, axis="Z")
    return p


def _shaft(doc, env):
    p = M.new_part("칼날 축"); doc["parts"].append(p); p["material"] = "스테인리스"
    pts = [(0, "=-1 - cpl_h"), ("=shaft_d/2", "=-1 - cpl_h"), ("=shaft_d/2", "=housing_h + 1 + blade_t + 5"),
           (0, "=housing_h + 1 + blade_t + 5")]
    sk = L._sketch(p, "XZ", _fixed_poly(pts, env), "축 단면")
    L._feat(p, "revolve", "축", "칼날 축", ["축", "샤프트", "구동축"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _blade_profile(kind):
    """회전 날 단면(반지름, 높이) — kind: up · flat · down."""
    sgn = {"up": "", "flat": "0*", "down": "-"}[kind]
    rise = f"{sgn}(blade_d/2 - bend_at)*tan(radians(bend))"
    t2 = "blade_t/cos(radians(bend))" if kind != "flat" else "blade_t"
    return [("=hub_d/2 - 1", HB), ("=bend_at", HB), ("=blade_d/2", f"=housing_h + 1 + {rise}"),
            ("=blade_d/2", f"=housing_h + 1 + {rise} + {t2}"), ("=bend_at", "=housing_h + 1 + blade_t"), ("=hub_d/2 - 1", "=housing_h + 1 + blade_t")]


def _blade(doc, env, groups):
    """groups: [(kind, 시작각 식)…] — 묶음마다 날 2개(마주 보게)."""
    p = M.new_part("칼날"); doc["parts"].append(p); p["material"] = "스테인리스"
    L._feat(p, "pad", "허브", "칼날 허브", ["허브", "칼날 가운데"], {"d": "허브 지름"}, profile="circle", d="=hub_d", depth="=blade_t", z=HB)
    names = {"up": "위 날", "flat": "평날", "down": "아래 날"}
    for kind, start in groups:
        # 좌표계 YZ 평면의 가로 = 좌표계 Y 축(= 돌린 X + 90°) — 날이 시작각 자리에 오게 90° 덜 돌린다
        ax = M.new_feature(p, "axis", rz=start - 90); ax["name"] = f"{names[kind]} 좌표계"
        sk = L._sketch(p, f"{ax['id']}.YZ", _fixed_poly(_blade_profile(kind), env), f"{names[kind]} 단면")
        b = L._feat(p, "revolve", names[kind], names[kind], ["날", "칼날 날", "블레이드"], {"angle": "날 폭(각)"},
                    sketch=sk["id"], angle="=degrees(blade_w/(blade_d/2))", axis="V")
        L._feat(p, "cpattern", f"{names[kind]} 배열", f"{names[kind]} 배열", [], {}, feature=b["id"], n=2, angle=360, axis="Z")
    L._feat(p, "hole", "축 구멍", "칼날 축 구멍", ["축 구멍", "가운데 구멍"], {"d": "구멍 지름"}, d="=shaft_d + 0.02", x=0.0, y=0.0)
    return p


def _build(groups):
    def build(doc):
        env = _env()
        for q in doc["params"]:   # 스케치 처음 자리(구속 풀이 시작점)만 정하는 값 — 식이면 기본값을 쓴다
            try:
                env[q["name"]] = float(q["expr"])
            except (TypeError, ValueError):
                pass
        for f in (_coupling, _housing, _bearings, _packing):
            f(doc, env)
        _blade(doc, env, groups)
        _shaft(doc, env)
        base = "베어링 하우징"
        doc.setdefault("mates", []).extend({"type": "coaxial", "base": base, "move": n, "gap": 0.0}
                                           for n in ("커플링", "베어링", "패킹", "칼날", "칼날 축"))
    return build


_PARAMS = [L._P("blade_d", "칼날 지름", 90.0, 50.0, 120.0), L._P("blade_t", "칼날 두께", 1.5, 0.8, 3.0),
           L._P("blade_w", "날 폭", 12.0, 6.0, 20.0), L._P("bend", "굽힘 각", 20.0, 5.0, 45.0, "°"),
           L._P("bend_at", "굽힘 위치(반지름)", 24.0, 14.0, 40.0), L._P("hub_d", "허브 지름", 24.0, 16.0, 36.0),
           L._P("shaft_d", "축 지름", 8.0, 5.0, 12.0), L._P("housing_d", "하우징 지름", 40.0, 30.0, 60.0),
           L._P("housing_h", "하우징 높이", 22.0, 18.0, 40.0), L._P("brg_od", "베어링 바깥 지름", 22.0, 14.0, 32.0),
           L._P("brg_w", "베어링 폭", 7.0, 4.0, 10.0), L._P("oring_cs", "O-링 굵기", 2.5, 1.5, 3.5),
           L._P("cpl_d", "커플링 지름", 30.0, 20.0, 45.0), L._P("cpl_h", "커플링 높이", 10.0, 6.0, 16.0),
           L._P("cpl_teeth", "커플링 이빨 수", 6, 3, 8, "개")]
_T4 = {"name": "믹서기 칼날 4날", "desc": "믹서기 칼날 어셈블리 — 위로 굽힌 날 2 · 아래로 굽힌 날 2, 축 · 베어링 2 · 하우징(O-링 홈) · 패킹 · 아래 커플링",
       "build": _build([("up", 0), ("down", 90)]), "params": _PARAMS}
_T6 = {"name": "믹서기 칼날 6날", "desc": "믹서기 칼날 어셈블리 — 위 2 · 평날 2 · 아래 2, 축 · 베어링 2 · 하우징(O-링 홈) · 패킹 · 아래 커플링",
       "build": _build([("up", 0), ("flat", 60), ("down", 120)]), "params": _PARAMS}

if "믹서기 칼날 4날" not in L._BY:
    L.TEMPLATES.extend([_T4, _T6])
    L._BY.update({t["name"]: t for t in (_T4, _T6)})
    L._ALIAS.update({"믹서기 칼날": "믹서기 칼날 4날", "칼날 어셈블리": "믹서기 칼날 4날", "블렌더 칼날": "믹서기 칼날 4날",
                     "4날 칼날": "믹서기 칼날 4날", "6날 칼날": "믹서기 칼날 6날", "믹서기 6날": "믹서기 칼날 6날"})


def check(doc, tol=1e-3):
    """다시 만들어 부품끼리 겹친 부피 · 칼날 끝 지름 · 오류를 돌려준다."""
    built, env, perrs, merrs = M.rebuild_doc(doc)
    errs = {p["name"]: b[1] for p, b in zip(doc["parts"], built) if b[1]}
    if perrs:
        errs["파라미터"] = perrs
    if merrs:
        errs["조립"] = merrs
    shapes = [(p["name"], M.placed(p, b[0]).val() if b[0] is not None else None) for p, b in zip(doc["parts"], built)]
    inter = []
    for i in range(len(shapes)):
        for j in range(i + 1, len(shapes)):
            a, b = shapes[i][1], shapes[j][1]
            if a is None or b is None:
                continue
            bb1, bb2 = a.BoundingBox(), b.BoundingBox()
            if bb1.xmax < bb2.xmin or bb2.xmax < bb1.xmin or bb1.ymax < bb2.ymin or bb2.ymax < bb1.ymin or bb1.zmax < bb2.zmin or bb2.zmax < bb1.zmin:
                continue
            v = a.intersect(b).Volume()
            if v > tol:
                inter.append((shapes[i][0], shapes[j][0], round(v, 4)))
    blade = dict(shapes).get("칼날")
    tip = None
    if blade is not None:
        import numpy as np
        pts = np.array([v.toTuple() for v in blade.Vertices()])
        tip = 2 * float(np.hypot(pts[:, 0], pts[:, 1]).max())
    return {"interference": inter, "tip_d": tip, "errors": errs, "shapes": shapes}
