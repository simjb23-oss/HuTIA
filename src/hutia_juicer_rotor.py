# 휴티아 라이브러리 「원액기 회전부」 틀 — 스크류 몸통 · 스트레이너(망 + 안쪽 리브) · 회전솔 + 한 바퀴 틈 검사 (김일 2026-12-11, 곽두팔 기능 채우기 ①②③)
#   원액기 스크류    : 받침판 → 원뿔 심(위 축 토막) → 나선 날(날 수 · 피치 아래→위 · 날 반지름 아래→위) → 아래 사각 구동 소켓
#   원액기 스트레이너 : 원뿔 통(바닥 막힘) → 속 빼기 → 바닥 축 구멍 → 안쪽 세로 리브(원형 배열) → 거름 구멍(둘레 × 단)
#   원액기 회전부    : 위 둘 + 회전솔. 스크류 날 지름 · 틈 · 바닥 틈에서 스트레이너 · 회전솔 치수가 식으로 따라온다.
# 좌표: 축 = Z, z 0 = 스트레이너 바닥 윗면. 스크류는 bot_gap 만큼 떠 있다(바닥 틈 — 주철민 「스크류 끝 틈 0」 과 같은 값 이름).
# 틈 식: 스트레이너 리브 안 반지름 r(z) = 날 바깥 반지름(z) + gap. 날 바깥은 아래 screw_d/2 → 위 screw_d/2 − taper(곧게).
#   그래서 스크류를 고치면 스트레이너 · 회전솔이 따라오고, 틈은 늘 gap(날 높이) · bot_gap(바닥) 이다.
# 기본값 = 시판 원액기(H 계열 급) 추정 치수: 날 지름 82 · 높이 119 · 2줄 날 · 아래 피치 20 → 위 34(아래로 갈수록 촘촘 = 압축).
#   실물 STEP 이 오면 hutia_rotary / h410 대본 방식으로 재서 기본값을 바꾼다. 아직 실측 아님.
# 붙이는 줄(hutia_library.py 맨 끝, 원액기 몸통 틀 다음):
#   try:
#       import hutia_juicer_rotor  # noqa: F401,E402 — 원액기 회전부 틀(김일)
#   except Exception:
#       import traceback; traceback.print_exc()
# 네트워크 · 파일 쓰기 없음. vtk 안 씀.
import math

import hutia_library as L
from hutia_library import _sketch, _feat, _P
import hutia_model as M
from hutia_sketch import Sketch


# ───────── 부품 ─────────
def _screw(doc, name="스크류"):
    """스크류: 받침판 → 원뿔 심 + 위 축 → 나선 날 → 아래 사각 구동 소켓."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "PEI"
    _feat(p, "cone_body", "받침판", "받침판", ["스크류 받침", "아래 판", "바닥 판"], {"height": "받침판 두께"},
          z="=bot_gap", height="=base_h", r0="=screw_d/2", r1="=screw_d/2")
    _feat(p, "cone_body", "심", "심", ["스크류 심", "원뿔 심", "몸통", "스크류 몸통", "축"],
          {"r0": "아래 심 반지름", "r1": "위 심 반지름", "top_r": "위 축 반지름", "top_h": "위 축 길이"},
          z="=bot_gap + base_h - 0.01", height="=blade_h + 0.01", r0="=core_r0", r1="=core_r1", top_r="=shaft_r", top_h="=shaft_h")
    _feat(p, "helix_blade", "스크류 날", "스크류 날", ["나선 날", "날", "날개", "나선"],
          {"pitch0": "아래 피치", "pitch1": "위 피치", "starts": "날 수", "outer_r0": "아래 날 반지름", "outer_r1": "위 날 반지름"},
          z="=bot_gap + base_h", height="=blade_h", core_r0="=core_r0", core_r1="=core_r1",
          outer_r0="=screw_d/2", outer_r1="=screw_d/2 - taper", pitch0="=pitch0", pitch1="=pitch1",
          t_root="=t_root", t_tip="=t_tip", starts="=starts", hand="=hand", phase=0.0)
    h = "(cpl_sq/2 + 0.2)"
    so = _feat(p, "pad", "구동 소켓", "구동 소켓", ["사각 구멍", "구동 홈", "커플링 자리"], {"depth": "소켓 깊이"},
               profile="poly", pts=[[f"=-{h}", f"=-{h}"], [f"={h}", f"=-{h}"], [f"={h}", f"={h}"], [f"=-{h}", f"={h}"]],
               z="=bot_gap - 1", depth="=drive_d + 1")
    so["op"] = "cut"
    return p


def _strainer(doc, name="스트레이너"):
    """스트레이너: 원뿔 통 → 속 빼기(바닥 남김) → 바닥 축 구멍 → 안쪽 세로 리브 → 거름 구멍(YZ 관통 × 둘레 × 단)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "PEI"
    _feat(p, "cone_body", "통", "통", ["망", "거름망", "몸통", "스트레이너 통"], {"height": "높이"},
          z="=-floor_t", height="=st_h", r0="=rin(-floor_t) + wall", r1="=rin(st_h - floor_t) + wall")
    c = _feat(p, "cone_body", "속", "속", ["안쪽", "속 빼기"], {}, z=0.0, height="=st_h - floor_t + 1",
              r0="=rin(0)", r1="=rin(st_h - floor_t + 1)")
    c["op"] = "cut"
    _feat(p, "hole", "바닥 축 구멍", "바닥 축 구멍", ["축 구멍", "가운데 구멍"], {"d": "구멍 지름"}, d="=axle_hole", x=0.0, y=0.0)
    # 리브: 리브 안 끝 = 틈 식(날 + gap). 바깥 끝은 벽 속 wall/2. 반 칸 돌려(거름 구멍 사이) 세운다.
    a = "(90/mesh_n)"
    ri, ro, t = "(rr_min)", "(rin_max + wall/2)", "(rib_t/2)"
    pts = [[f"={r}*cos(radians({a})) - {s}*{t}*sin(radians({a}))", f"={r}*sin(radians({a})) + {s}*{t}*cos(radians({a}))"]
           for r, s in ((ri, -1), (ro, -1), (ro, 1), (ri, 1))]
    rib = _feat(p, "pad", "리브", "리브", ["안쪽 리브", "세로 리브", "칼날 리브"], {"depth": "리브 높이"},
                profile="poly", pts=pts, z=0.0, depth="=st_h - floor_t")
    _feat(p, "cpattern", "리브 배열", "리브 배열", ["리브들"], {"n": "리브 개수"}, feature=rib["id"], n="=rib_n", angle=360)
    # 리브 안 끝이 원뿔(위로 좁아짐)을 따르도록, 날 쪽으로 나온 살을 틈 원뿔로 깎는다
    k = _feat(p, "cone_body", "리브 안 끝 깎기", "리브 안 끝", ["리브 끝"], {}, z=0.0, height="=st_h - floor_t + 1",
              r0="=rr(0)", r1="=rr(st_h - floor_t + 1)")
    k["op"] = "cut"
    s = Sketch(); ci = s.circle(0, 12, 1)
    s.add("x", s.circles[ci][0], 0).add("y", s.circles[ci][0], "=bot_gap + base_h + 4").add("diameter", ci, "=mesh_d")
    sk = _sketch(p, "YZ", s, "거름 구멍 단면")
    hole = _feat(p, "pad", "거름 구멍", "거름 구멍", ["망 구멍", "거름망 구멍"], {"d": "구멍 지름"},
                 sketch=sk["id"], depth="=2*rin_max + 2*wall + 10", mid=1.0)
    hole["op"] = "cut"
    cp = _feat(p, "cpattern", "거름 구멍 둘레", "거름 구멍 둘레", ["둘레 구멍"], {"n": "둘레 개수(반 바퀴)"},
               feature=hole["id"], n="=mesh_n", angle=180)
    _feat(p, "lpattern", "거름 구멍 단", "거름 구멍 단", ["구멍 단", "단"], {"n": "단 수"}, feature=cp["id"], n="=mesh_rows",
          dx=0, dy=0, dz="=(blade_h - 8) / max(mesh_rows - 1, 1)")
    return p


def _brush(doc, name="회전솔"):
    p = L._brush(doc, name)
    p["placement"]["z"] = 0.0
    return p


def _set(doc):
    _screw(doc); _strainer(doc); _brush(doc)


# ───────── 식(파라미터 표의 derived) ─────────
# rin(z) · rr(z) 은 이 모듈이 safe_eval 함수 표에 더하는 대신, 값으로 풀어 쓴 식을 derived 로 둔다(아래 _expand).
_K = "(taper/blade_h)"
_RR = f"(screw_d/2 + gap - {_K}*(Z - bot_gap - base_h))"   # 리브 안 반지름(z) = 날 바깥 + gap
_RIN = f"({_RR} + rib_h)"                                   # 망 안 반지름(z)


def _expand(e):
    """'rin(...)' · 'rr(...)' 을 z 식으로 풀어 쓴다."""
    import re
    for fn, body in (("rin", _RIN), ("rr", _RR)):
        e = re.sub(fn + r"\(([^()]*(?:\([^()]*\)[^()]*)*)\)", lambda m: body.replace("Z", "(" + m.group(1) + ")"), e)
    return e


def _fix_exprs(doc):
    """부품 작업 칸의 rin()/rr() 을 풀어 쓴다(파라미터 표 식은 함수를 모르므로)."""
    def walk(x):
        if isinstance(x, str) and x.startswith("=") and ("rin(" in x or "rr(" in x):
            return "=" + _expand(x[1:])
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x
    for p in doc["parts"]:
        for f in p["features"]:
            f["params"] = walk(f["params"])
    return doc


def _wrap(build):
    def b(doc):
        n0 = len(doc["parts"])
        build(doc)
        sub = {"parts": doc["parts"][n0:]}
        _fix_exprs(sub)
        return doc
    return b


_DERIVED = [
    ("blade_h", "screw_h - base_h - shaft_h", "날 높이(따라옴)"),
    ("st_h", "floor_t + bot_gap + base_h + blade_h + top_extra", "스트레이너 높이(따라옴 — 바닥 포함)"),
    ("rr_min", f"screw_d/2 + gap - taper*(blade_h + top_extra)/blade_h", "리브 안 반지름 가장 작은 곳(위 끝, 따라옴)"),
    ("rin_max", f"screw_d/2 + gap + rib_h + taper*(bot_gap + base_h + floor_t)/blade_h", "망 안 반지름 가장 큰 곳(바닥, 따라옴)"),
    ("strainer_d", "2*(rin_max + wall)", "스트레이너 바깥 지름(바닥, 따라옴)"),
    ("brush_d", "strainer_d + 2*(ring_w + wiper_l) + 2*brush_gap", "회전솔 지름(따라옴)"),
    ("brush_h", "st_h - floor_t", "회전솔 높이(따라옴)"),
]

# ───────── 틀 표 ─────────
_SCREW = [
    _P("screw_d", "스크류 날 지름", 82.0, 50.0, 110.0), _P("screw_h", "스크류 높이", 119.0, 70.0, 160.0),
    _P("base_h", "받침판 두께", 5.0, 2.0, 12.0), _P("shaft_r", "위 축 반지름", 8.0, 4.0, 15.0), _P("shaft_h", "위 축 길이", 14.0, 5.0, 30.0),
    _P("core_r0", "아래 심 반지름", 30.0, 8.0, 45.0), _P("core_r1", "위 심 반지름", 13.0, 6.0, 30.0),
    _P("taper", "날 바깥 줄어듦(아래→위, 반지름)", 2.0, 0.0, 15.0),
    _P("pitch0", "아래 피치", 20.0, 8.0, 60.0), _P("pitch1", "위 피치", 34.0, 8.0, 80.0),
    _P("starts", "날 수", 2, 1, 4, "개"), _P("hand", "나선 방향(1 오른 · -1 왼)", 1, -1, 1, "개"),
    _P("t_root", "날 뿌리 두께", 5.0, 1.5, 12.0), _P("t_tip", "날 끝 두께", 2.5, 1.0, 8.0),
    _P("cpl_sq", "구동 사각 크기", 12.0, 6.0, 24.0), _P("drive_d", "구동 소켓 깊이", 18.0, 6.0, 40.0),
    _P("bot_gap", "스크류 바닥 ~ 스트레이너 바닥 틈", 1.5, 0.3, 5.0),
]
_STRAINER = [
    _P("gap", "날 ~ 스트레이너 리브 틈", 2.0, 0.3, 5.0), _P("wall", "벽 두께", 2.5, 1.0, 4.0),
    _P("floor_t", "바닥 두께", 3.0, 1.5, 6.0), _P("top_extra", "날 위 여유 높이", 6.0, 0.0, 30.0),
    _P("rib_h", "리브 높이(안쪽으로)", 1.5, 0.5, 4.0), _P("rib_t", "리브 두께", 2.0, 0.8, 4.0), _P("rib_n", "리브 개수", 8, 1, 24, "개"),
    _P("axle_hole", "바닥 축 구멍 지름", 24.0, 10.0, 40.0),
    _P("mesh_d", "거름 구멍 지름", 1.5, 0.5, 4.0), _P("mesh_n", "둘레 구멍 수(반 바퀴)", 12, 4, 48, "개"),
    _P("mesh_rows", "구멍 단 수", 5, 1, 20, "단"),
]
_BRUSH = [
    _P("brush_gap", "솔 끝 ~ 스트레이너 틈", 0.5, 0.0, 3.0), _P("ring_w", "솔 고리 폭", 2.5, 2.0, 8.0), _P("ring_h", "솔 고리 높이", 6.0, 3.0, 12.0),
    _P("arm_n", "솔대 개수", 2, 2, 6, "개"), _P("wiper_l", "솔 길이(안쪽으로)", 2.0, 1.0, 10.0), _P("wiper_t", "솔 두께", 1.2, 0.6, 3.0),
]
ROTOR = [
    {"name": "원액기 회전부", "desc": "원액기 회전부 — 스크류(원뿔 심 · 나선 날 · 구동 소켓) + 스트레이너(망 · 리브) + 회전솔. "
     "스크류 날 지름 · 틈에서 스트레이너 · 솔이 식으로 따라온다", "build": _wrap(_set), "params": _SCREW + _STRAINER + _BRUSH, "derived": _DERIVED},
    {"name": "원액기 스크류", "desc": "원액기 스크류 몸통 — 받침판 · 원뿔 심 · 위 축 · 나선 날(날 수 · 피치 · 날 반지름 아래→위) · 사각 구동 소켓",
     "build": _wrap(_screw), "params": _SCREW, "derived": _DERIVED[:1]},
    {"name": "원액기 스트레이너", "desc": "원액기 스트레이너 — 원뿔 망 통 · 안쪽 세로 리브 · 거름 구멍. 리브 안 끝 = 스크류 날 + 틈(식)",
     "build": _wrap(lambda d: (_strainer(d), _brush(d))), "params": _SCREW + _STRAINER + _BRUSH, "derived": _DERIVED},
]
ALIAS = {"스크류 몸통": "원액기 스크류", "원액기 스크류 몸통": "원액기 스크류", "나선 스크류": "원액기 스크류",
         "원액기 망": "원액기 스트레이너", "원액기 거름망": "원액기 스트레이너", "스트레이너 솔": "원액기 스트레이너",
         "회전부": "원액기 회전부", "원액기 회전부 세트": "원액기 회전부", "스크류 스트레이너": "원액기 회전부"}


def register():
    for t in ROTOR:
        if t["name"] not in L._BY:
            L.TEMPLATES.append(t); L._BY[t["name"]] = t
    for k, v in ALIAS.items():
        L._ALIAS.setdefault(k, v)
    L.FIT.setdefault("원액기 스크류", "separate")
    L.FIT.setdefault("원액기 스트레이너", "separate")
    L.FIT.setdefault("원액기 회전부", "juicer")   # 라이브러리 창 [넣기]가 into_set=True 로 부르게
    if not getattr(L, "_juicer_fit", False):
        o_insert = L.insert

        def insert(doc, name, into_set=False, **vals):
            t = L.get(name)["name"]
            st = _juicer_set(doc) if t in ROTOR_NAMES else None
            if st is None:
                return o_insert(doc, name, into_set=into_set, **vals)
            res = o_insert(doc, name, into_set=False, **vals)   # 드럼 세트 끼우기(FIT)는 원액기 세트와 상관없다
            res["fit"] = fit_juicer_set(doc, st, t, res)
            res["params"] = {k: v for k, v in res["params"].items() if v not in res["fit"]["unified"]}   # 세트 값에 묶인 것은 「이름 바뀜」 안내에서 뺀다
            return res
        L.insert = insert
        L._juicer_fit = True


# ───────── 원액기 세트에 넣기(곽두팔 ③, 2026-12-11) ─────────
# 원액기 세트(주철민 hutia_library_juicer)에 회전부를 넣으면 전에는 screw_d → screw_d_b · gap → gap_b 처럼 따로 서고,
# 회전부가 하우징 옆(+200mm)에 따로 섰다. 이제는
#   · 같은 뜻의 값 넷(SHARE)은 세트 값 하나로 묶는다 — 스크류 지름을 바꾸면 착즙통 · 스트레이너 · 회전솔이 같이 따라온다.
#     이름만 같고 뜻이 다른 값(wall = 착즙통 벽 ↔ 스트레이너 벽, rib_h · rib_t = 하우징 리브 ↔ 망 리브)은 따로 둔다(_b).
#   · 세트의 strainer_d(착즙통 지름을 정하는 따라오는 값)는 실제 스트레이너 지름(회전부 식)을 따라간다.
#   · 스트레이너 바닥 구멍은 착즙통 가운데 둑(축 구멍 + 벽)보다 크게, 둑 높이는 스크류 바닥보다 0.5 낮게 — 식으로 묶는다.
#   · 자리: 착즙통 축(착즙통 x · y)에 세우고, 스트레이너 바닥을 착즙통 안 바닥(z = 벽)에 앉힌다(높이 구속 offset, 식).
ROTOR_NAMES = ("원액기 회전부", "원액기 스크류", "원액기 스트레이너")
SHARE = ("screw_d", "screw_h", "gap", "cpl_sq")
ZMIN = {"스크류": "bot_gap", "스트레이너": "-floor_t", "회전솔": "0"}   # 회전부 좌표(z 0 = 스트레이너 바닥 윗면)에서 부품 맨 아래


def _juicer_set(doc):
    names = {p["name"] for p in doc["parts"]}
    for e in doc.get("library", []):
        if e.get("template") == "원액기 세트" and any(n in names for n in e.get("parts", [])):
            return e
    return None


def fit_juicer_set(doc, st, tname, res):
    ren = dict(res["params"])                      # 회전부 옛 이름 → 문서 이름
    sr = st.get("renamed", {})
    g = lambda k: sr.get(k, k)                     # 세트 쪽 이름
    unify = {ren[k]: g(k) for k in SHARE if k in ren}
    doc["params"] = [r for r in doc["params"] if r["name"] not in unify]
    for r in doc["params"]:
        r["expr"] = L._rename_exprs(r["expr"], unify, top=True)
    for p in doc["parts"]:
        if p["name"] in res["parts"]:
            p["features"] = L._rename_exprs(p["features"], unify)
            if "sketches" in p:
                p["sketches"] = L._rename_exprs(p["sketches"], unify)
    have = {r["name"] for r in doc["params"]}
    defaults = {r["name"]: r["default"] for t in ROTOR for r in t["params"]}
    q = lambda k: (unify.get(ren.get(k, k), ren.get(k, k)) if ren.get(k, k) in have or k in SHARE else f"{defaults.get(k, 0):g}")
    set_row = lambda n, e: next((r.__setitem__("expr", e) for r in doc["params"] if r["name"] == n), None)
    links = []
    if any(r["name"] == ren.get("strainer_d", "") for r in doc["params"]) and any(r["name"] == g("strainer_d") for r in doc["params"]):
        set_row(g("strainer_d"), ren["strainer_d"]); links.append(f"{g('strainer_d')} = {ren['strainer_d']}")
    if "axle_hole" in ren or any(r["name"] == "axle_hole" for r in doc["params"]):
        e = f"{g('cpl_d')} + 2 + 2*{g('wall')} + 2"
        set_row(q("axle_hole"), e); links.append(f"{q('axle_hole')} = {e}")
    if any(r["name"] == g("dam_h") for r in doc["params"]):
        e = f"{g('wall')} + {q('floor_t')} + {q('bot_gap')} - 0.5"
        set_row(g("dam_h"), e); links.append(f"{g('dam_h')} = {e}")
    bowl = next((n for n in st["parts"] if n.startswith("착즙통")), None)
    byname = {p["name"]: p for p in doc["parts"]}
    orig = [p["name"] for p in L.make(tname)["parts"]]
    placed = []
    if bowl is not None:
        bp = byname[bowl]["placement"]
        for o, n in zip(orig, res["parts"]):
            pl = byname[n]["placement"]
            pl["x"], pl["y"] = bp.get("x", 0.0), bp.get("y", 0.0)
            z = ZMIN.get(o, "0")
            z = z.replace("bot_gap", q("bot_gap")).replace("floor_t", q("floor_t"))
            doc.setdefault("mates", []).append(
                {"type": "offset", "base": bowl, "move": n, "gap": f"={g('wall')} + {q('floor_t')} + ({z}) - {g('bowl_h')}"})
            placed.append(n)
    st["parts"].extend(n for n in res["parts"] if n not in st["parts"])
    for e in doc.get("library", []):
        if e.get("template") == tname and e.get("parts") == res["parts"]:
            e["in_set"] = "원액기 세트"
    return {"how": "juicer", "unified": unify, "links": links, "placed": placed, "bowl": bowl}


# ───────── 설계 규칙(바로 보는 계산) ─────────
def _env(name="원액기 회전부", **vals):
    t = L.get(name); env = dict(L.values(t["name"], **vals))
    for n, e, _ in t.get("derived", []):
        env[n] = M.safe_eval(e, env)   # eval 대신(주철민 안전 읽기 2026-12-11)
    return env


def rules(name="원액기 회전부", **vals):
    """값 → [(규칙, 값, 기준, 통과)]. 모양을 안 만들고 식으로 본다."""
    import hutia_rotary as R
    g = _env(name, **vals)
    out = []
    pmin = min(g["pitch0"], g["pitch1"])
    out.append(("날 뿌리 두께 × 날 수 < 가장 작은 피치(날끼리 안 겹침)", g["t_root"] * g["starts"], pmin, g["t_root"] * g["starts"] < pmin))
    out.append(("아래 피치 ≤ 위 피치(아래로 갈수록 압축)", g["pitch0"], g["pitch1"], g["pitch0"] <= g["pitch1"]))
    out.append(("날 바깥 > 심(아래)", g["screw_d"] / 2, g["core_r0"], g["screw_d"] / 2 > g["core_r0"] + 2))
    out.append(("날 바깥 > 심(위)", g["screw_d"] / 2 - g["taper"], g["core_r1"], g["screw_d"] / 2 - g["taper"] > g["core_r1"] + 2))
    out.append(("구동 소켓이 심 안(대각 반 + 살 2 ≤ 아래 심)", (g["cpl_sq"] / 2 + 0.2) * math.sqrt(2) + 2, g["core_r0"],
                (g["cpl_sq"] / 2 + 0.2) * math.sqrt(2) + 2 <= g["core_r0"]))
    out.append(("바퀴 수 ≤ 12", R.turns(g["blade_h"], g["pitch0"], g["pitch1"]), 12, R.turns(g["blade_h"], g["pitch0"], g["pitch1"]) <= 12))
    if "gap" in g:
        out.append(("날 ~ 리브 틈 ≥ 0.3(닿지 않음)", g["gap"], 0.3, g["gap"] >= 0.3))
        out.append(("바닥 틈 ≥ 0.3(스크류 끝 틈 0 아님)", g["bot_gap"], 0.3, g["bot_gap"] >= 0.3))
        out.append(("바닥 축 구멍 > 구동 사각 대각", g["axle_hole"], g["cpl_sq"] * math.sqrt(2), g["axle_hole"] > g["cpl_sq"] * math.sqrt(2)))
        web = math.pi * 2 * (g["rin_max"] - g["taper"]) / (2 * g["mesh_n"]) - g["mesh_d"]
        out.append(("거름 구멍 사이 살 ≥ 0.3", web, 0.3, web >= 0.3))
        rib_gap = math.pi * 2 * g["rr_min"] / max(g["rib_n"], 1) - g["rib_t"]
        out.append(("리브 사이 ≥ 리브 두께 2배", rib_gap, 2 * g["rib_t"], g["rib_n"] == 0 or rib_gap >= 2 * g["rib_t"]))
        st = 360.0 / max(g["rib_n"], 1); hs = 180.0 / g["mesh_n"]
        clash = g["rib_n"] > 0 and any(abs(((90.0 / g["mesh_n"] + k * st) % hs + hs / 2) % hs - hs / 2) <
                                       math.degrees((g["rib_t"] / 2 + g["mesh_d"] / 2) / g["rr_min"]) for k in range(int(g["rib_n"])))
        out.append(("거름 구멍이 리브와 안 겹침", 0 if clash else 1, 1, not clash))
        out.append(("거름 구멍 단이 날 높이 안", g["bot_gap"] + g["base_h"] + 4 + (g["blade_h"] - 8), g["st_h"] - g["floor_t"],
                    g["bot_gap"] + g["base_h"] + 4 + (g["blade_h"] - 8) < g["st_h"] - g["floor_t"]))
    return out


def gaps(name="원액기 회전부", n=40, **vals):
    """높이마다 날 바깥 · 리브 안 · 틈(mm) 표 — 식으로 본 값(모양 없이). [(z, 날, 리브, 틈)]."""
    g = _env(name, **vals)
    z0 = g["bot_gap"] + g["base_h"]
    rows = []
    for i in range(n + 1):
        z = z0 + g["blade_h"] * i / n
        blade = g["screw_d"] / 2 - g["taper"] * (z - z0) / g["blade_h"]
        rib = g["screw_d"] / 2 + g["gap"] - g["taper"] * (z - z0) / g["blade_h"]
        rows.append((round(z, 3), round(blade, 3), round(rib, 3), round(rib - blade, 3)))
    return rows


# ───────── ③ 회전 운동 · 한 바퀴 틈 검사 ─────────
DRIVERS = [{"part": "스크류", "ratio": 1.0}, {"part": "회전솔", "ratio": -1.0}]


def spin_check(doc=None, steps=24, reach=6.0, progress=None, **vals):
    """회전부 문서(없으면 틀 기본값으로 만듦)를 모터 한 바퀴 돌리며 간섭 · 가장 좁은 틈을 잰다(박철중 hutia_motion.study).
    돌려줌 = (study 결과, 사람 말 몇 줄, 통과). 통과 = 간섭 0 · 스크류↔스트레이너 가장 좁은 틈 ≥ min(gap, bot_gap) − 0.1."""
    import hutia_motion as MO
    if doc is None:
        doc = L.make("원액기 회전부", **vals)
    built, env, perrs, merrs = M.rebuild_doc(doc)
    errs = [e for b in built for e in (b[1] or {}).values()]
    if errs:
        raise RuntimeError("만들기 오류: " + "; ".join(map(str, errs[:3])))
    names = [p["name"] for p in doc["parts"]]
    drv = [d for d in DRIVERS if d["part"] in names]
    res = MO.study(doc, built, drv, steps=steps, reach=reach, progress=progress)
    need = {("스크류", "스트레이너"): min(env["gap"], env["bot_gap"]) - 0.1,
            ("스트레이너", "회전솔"): env["brush_gap"] - 0.1 if "brush_gap" in env else 0.0}
    worst = pair_min(res)
    checks = []
    for (a, b), want in need.items():
        w = worst.get((a, b)) or worst.get((b, a))
        if w is not None:
            checks.append((f"{a}↔{b} 가장 좁은 틈 ≥ {want:g}", w["gap"], want, w["gap"] >= want - 1e-9 and w["interf"] <= 0, w["angle"]))
    ok = res["max_interf"] <= 0 and all(c[3] for c in checks)
    lines = MO.summary(res) + [("✓ " if c[3] else "✗ ") + f"{c[0]} — 잰 값 {c[1]:g} mm(모터 {c[4]:g}°)" for c in checks]
    return res, lines, ok


def pair_min(res):
    """study 결과 → {(a, b): {"gap", "angle", "interf"}} 짝마다 한 바퀴 중 가장 좁은 곳 · 가장 큰 간섭."""
    out = {}
    for fr in res.get("frames", []):
        for q in fr["pairs"]:
            k = (q["a"], q["b"])
            o = out.setdefault(k, {"gap": float("inf"), "angle": fr["angle"], "interf": 0.0})
            if q["gap"] is not None and q["gap"] < o["gap"]:
                o["gap"], o["angle"] = q["gap"], fr["angle"]
            o["interf"] = max(o["interf"], q.get("interf") or 0.0)
    return out


def spin_table(res):
    """각도마다 짝별 틈 표(마크다운) — 한 바퀴 돌리는 동안 틈이 어떻게 바뀌는지."""
    keys = sorted({(q["a"], q["b"]) for fr in res.get("frames", []) for q in fr["pairs"]})
    L_ = ["| 모터 ° | " + " | ".join(f"{a}↔{b} 틈 mm" for a, b in keys) + " |", "|---|" + "---|" * len(keys)]
    for fr in res.get("frames", []):
        g = {(q["a"], q["b"]): q for q in fr["pairs"]}
        L_.append(f"| {fr['angle']:g} | " + " | ".join(
            ("✗ 간섭 " + f"{g[k]['interf']:g}" if g.get(k) and g[k].get("interf") else f"{g[k]['gap']:g}") if g.get(k) else "-" for k in keys) + " |")
    return "\n".join(L_)


register()
