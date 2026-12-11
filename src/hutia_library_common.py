# 휴티아 가전 공통 부품 라이브러리(박철중 2026-12-11, 곽두팔 hutia_appliance_schedule_1211 ①) — 원액기 · 믹서기 틀이 같이 쓴다.
#   나사 보스 · 스냅핏 · O-링 홈 · 베어링 자리 · 스플라인 커플링 · 별(죠) 커플링 · 코드 부싱 · 고무발
# hutia_library 의 틀 표(TEMPLATES)에 더해진다 — L.make("나사 보스", boss_od=8) · L.insert(doc, "O-링 홈") · 라이브러리 패널 · AI 말 그대로.
# 치수는 모두 문서 파라미터 식(=boss_od/2 …)이라 값 하나 바꾸면 따라온다. 설계 규칙(살두께 · 변형률 · 압축률)은 rules(이름, 값) 로 바로 본다.
import math

import hutia_library as L
from hutia_library import _sk_poly, _sketch, _feat, _P
import hutia_model as M


def _poly(part, plane, name, pts):
    """식으로 된 꼭짓점 [(x식, y식)…] → 모든 점의 x · y 를 식으로 묶은 닫힌 스케치(값을 바꾸면 그대로 따라옴).
    처음 자리는 식의 기본값으로 — 식은 그 틀의 기본값으로 미리 계산해 둔 _D 로 푼다."""
    init = [(_num(x), _num(y)) for x, y in pts]
    s = _sk_poly(init)
    for i, (x, y) in enumerate(pts):
        s.add("x", i, x if isinstance(x, str) else float(x)).add("y", i, y if isinstance(y, str) else float(y))
    return _sketch(part, plane, s, name)


_D = {}   # 기본값(처음 자리 계산용)


def _num(e):
    if not isinstance(e, str):
        return float(e)
    env = dict(_D); env.update({k: getattr(math, k) for k in ("sin", "cos", "tan", "sqrt", "radians", "pi")})
    return float(eval(e.lstrip("="), {"__builtins__": {}}, env))   # 우리 틀 안의 고정 식만(사용자 글 아님)


# ───────── 부품 ─────────
def _boss(doc, name="나사 보스"):
    """나사 보스: 원통(태핑 나사 밑구멍) + 밑동 삼각 리브(원형 배열). 살두께 규칙: 보스 벽 ≤ 본체 살두께의 60%(싱크 마크)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "ABS"
    sk = _poly(p, "XZ", "보스 단면", [("=boss_pilot/2", 0), ("=boss_od/2", 0), ("=boss_od/2", "=boss_h"), ("=boss_pilot/2", "=boss_h")])
    _feat(p, "revolve", "보스", "보스", ["나사 보스", "보스 기둥", "스크류 보스"], {}, sketch=sk["id"], angle=360, axis="V")
    rs = _poly(p, "XZ", "리브 단면", [("=boss_od/2 - 0.3", 0), ("=boss_od/2 + boss_rib_l", 0), ("=boss_od/2 - 0.3", "=boss_h*0.7")])
    rib = _feat(p, "pad", "보강 리브", "보강 리브", ["리브", "거싯", "삼각 리브"], {}, sketch=rs["id"], depth="=boss_rib_t", mid=True)
    _feat(p, "cpattern", "리브 배열", "리브 배열", ["리브 개수", "리브들"], {"n": "리브 개수"}, feature=rib["id"], n="=boss_rib_n", angle=360)
    return p


def _snap(doc, name="스냅핏"):
    """외팔보 스냅 훅: 팔(두께 t · 길이 L) 끝에 걸림 턱(깊이 y) — 들어가는 쪽은 경사, 빠지는 쪽은 직각. 밑판 포함."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "PP"
    pts = [(0, 0), ("=snap_t", 0), ("=snap_t", "=snap_l - snap_hook_l"), ("=snap_t + snap_y", "=snap_l - snap_hook_l"),
           ("=snap_t", "=snap_l"), (0, "=snap_l")]
    sk = _poly(p, "XZ", "훅 단면", pts)
    _feat(p, "pad", "훅", "스냅 훅", ["스냅", "걸림 턱", "훅", "스냅핏"], {"depth": "폭"}, sketch=sk["id"], depth="=snap_w", mid=True)
    bs = _poly(p, "XZ", "밑판 단면", [("=-snap_t*2", "=-snap_t*1.5"), ("=snap_t*3", "=-snap_t*1.5"), ("=snap_t*3", 0), ("=-snap_t*2", 0)])
    _feat(p, "pad", "밑판", "밑판", ["뿌리", "바탕"], {}, sketch=bs["id"], depth="=snap_w + 4", mid=True)
    return p


def _oring(doc, name="O-링 홈"):
    """O-링 홈(바깥 지름 쪽 피스톤 홈): 링 몸통 + 홈. 홈 깊이 = 단면 × (1 − 압축률), 홈 폭 = 단면 × 1.35(부풀 자리)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "POM"
    gd, gw = "oring_cs*(1 - oring_sq/100)", "oring_cs*1.35"
    pts = [("=oring_id/2", 0), ("=oring_od/2", 0), ("=oring_od/2", f"=oring_h/2 - {gw}/2"), (f"=oring_od/2 - {gd}", f"=oring_h/2 - {gw}/2"),
           (f"=oring_od/2 - {gd}", f"=oring_h/2 + {gw}/2"), ("=oring_od/2", f"=oring_h/2 + {gw}/2"), ("=oring_od/2", "=oring_h"),
           ("=oring_id/2", "=oring_h")]
    sk = _poly(p, "XZ", "링 단면", pts)
    _feat(p, "revolve", "O-링 홈 링", "O-링 홈", ["오링 홈", "패킹 홈", "실링 홈", "O링 홈"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _bearing(doc, name="베어링 자리"):
    """베어링 하우징: 베어링 바깥 지름 구멍(깊이 = 베어링 폭) + 받침 턱(shoulder). 기본은 608(22 × 7)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "PA66-GF30"
    pts = [("=brg_od/2 - brg_sh", 0), ("=brg_hod/2", 0), ("=brg_hod/2", "=brg_hh"), ("=brg_od/2", "=brg_hh"),
           ("=brg_od/2", "=brg_hh - brg_w"), ("=brg_od/2 - brg_sh", "=brg_hh - brg_w")]
    sk = _poly(p, "XZ", "하우징 단면", pts)
    _feat(p, "revolve", "베어링 하우징", "베어링 자리", ["베어링 하우징", "베어링 구멍", "베어링 시트"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _spline(doc, name="스플라인 커플링"):
    """스플라인 축(수): 뿌리 원통 + 이(사각) n 개 원형 배열. 원액기 스크류-축 · 믹서 칼날 축에 쓴다."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "스테인리스"
    sk = _poly(p, "XZ", "축 단면", [(0, 0), ("=spl_root/2", 0), ("=spl_root/2", "=spl_len"), (0, "=spl_len")])
    _feat(p, "revolve", "축 몸통", "축", ["스플라인 축", "샤프트", "축 몸통"], {}, sketch=sk["id"], angle=360, axis="V")
    ts = _poly(p, "XY", "이 단면", [("=spl_root/2 - 0.3", "=-spl_tw/2"), ("=spl_tip/2", "=-spl_tw/2"), ("=spl_tip/2", "=spl_tw/2"),
                                   ("=spl_root/2 - 0.3", "=spl_tw/2")])
    tooth = _feat(p, "pad", "스플라인 이", "스플라인 이", ["이", "톱니", "스플라인"], {}, sketch=ts["id"], depth="=spl_len")
    _feat(p, "cpattern", "이 배열", "이 배열", ["이 개수", "홈 수", "스플라인 수"], {"n": "이 개수"}, feature=tooth["id"], n="=spl_n", angle=360)
    return p


def _jaw(doc, name="별 커플링"):
    """죠(별) 커플링 한 짝: 허브(축 구멍) 위로 죠 n 개 — 두 짝 사이에 우레탄 별(스파이더)이 끼어 충격을 받는다."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "PA66"
    sk = _poly(p, "XZ", "허브 단면", [(0, "=-jaw_hub_h"), ("=jaw_od/2", "=-jaw_hub_h"), ("=jaw_od/2", 0), (0, 0)])
    _feat(p, "revolve", "허브", "허브", ["커플링 허브", "몸통"], {}, sketch=sk["id"], angle=360, axis="V")
    # 죠 한 개 = 부채꼴(안 지름 ~ 바깥 지름, 각 = 360/(2n) − 틈) — 꼭짓점 넷을 각도 식으로
    a = "(180/jaw_n - jaw_gap)/2"
    pts = [(f"=jaw_id/2*cos(radians({a}))", f"=-jaw_id/2*sin(radians({a}))"), (f"=jaw_od/2*cos(radians({a}))", f"=-jaw_od/2*sin(radians({a}))"),
           (f"=jaw_od/2*cos(radians({a}))", f"=jaw_od/2*sin(radians({a}))"), (f"=jaw_id/2*cos(radians({a}))", f"=jaw_id/2*sin(radians({a}))")]
    js = _poly(p, "XY", "죠 단면", pts)
    jaw = _feat(p, "pad", "죠", "죠", ["발톱", "커플링 이", "죠 날"], {"depth": "죠 높이"}, sketch=js["id"], depth="=jaw_h")
    _feat(p, "cpattern", "죠 배열", "죠 배열", ["죠 개수"], {"n": "죠 개수"}, feature=jaw["id"], n="=jaw_n", angle=360)
    _feat(p, "hole", "축 구멍", "축 구멍", ["보어", "가운데 구멍"], {"d": "구멍 지름"}, d="=jaw_bore", x=0.0, y=0.0)
    return p


def _bushing(doc, name="코드 부싱"):
    """전원 코드 부싱(스트레인 릴리프): 플랜지 + 판 두께만큼 목(판 구멍에 낌) + 걸림 턱 + 점점 가늘어지는 꼬리. 가운데 코드 구멍."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "TPE"
    c, F, N = "=cord_d/2", "=cord_hole/2 + 2.5", "=cord_hole/2"
    pts = [(c, 0), (F, 0), (F, "=cord_ft"), (N, "=cord_ft"), (N, "=cord_ft + cord_panel"), ("=cord_hole/2 + 0.6", "=cord_ft + cord_panel"),
           ("=cord_hole/2 + 0.6", "=cord_ft + cord_panel + 1.5"), ("=cord_d/2 + 1.2", "=cord_ft + cord_panel + cord_tail"), (c, "=cord_ft + cord_panel + cord_tail")]
    sk = _poly(p, "XZ", "부싱 단면", pts)
    _feat(p, "revolve", "부싱", "코드 부싱", ["부싱", "케이블 부싱", "스트레인 릴리프", "전선 부싱"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _foot(doc, name="고무발"):
    """고무발: 원뿔대(바닥 넓고 위 좁음) + 나사 구멍 + 나사 머리 묻힘 자리(카운터보어)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "실리콘"
    pts = [("=foot_hole/2", 0), ("=foot_d/2", 0), ("=foot_d/2*0.85", "=foot_h"), ("=foot_cb/2", "=foot_h"), ("=foot_cb/2", "=foot_h - foot_cbd"),
           ("=foot_hole/2", "=foot_h - foot_cbd")]
    sk = _poly(p, "XZ", "발 단면", pts)
    _feat(p, "revolve", "고무발", "고무발", ["발", "받침 고무", "미끄럼 방지 발"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


# ───────── 설계 규칙(바로 보는 계산) ─────────
def rules(name, **vals):
    """틀 값 → [(규칙, 값, 기준, 통과)]. 라이브러리 패널 · AI 가 「스냅 변형률 괜찮아?」 에 바로 답한다."""
    t = L.get(name); v = L.values(t["name"], **vals); out = []
    if t["name"] == "나사 보스":
        wall = (v["boss_od"] - v["boss_pilot"]) / 2
        out.append(("보스 벽 두께 ≤ 본체 살 60%(싱크 마크)", wall, 0.6 * v["boss_body_t"], wall <= 0.6 * v["boss_body_t"] + 1e-9))
        out.append(("바깥 지름 ≈ 밑구멍 × 2~2.5", v["boss_od"] / v["boss_pilot"], 2.0, 2.0 - 1e-9 <= v["boss_od"] / v["boss_pilot"] <= 2.6))
    elif t["name"] == "스냅핏":
        eps = 1.5 * v["snap_t"] * v["snap_y"] / v["snap_l"] ** 2 * 100
        lim = {"PP": 6.9, "ABS": 2.5, "PC": 4.0, "POM": 6.0, "PA66": 8.0}.get(v.get("snap_mat", "PP"), 6.9)
        out.append(("뿌리 변형률 ε = 1.5·t·y/L² (%)", eps, lim * 0.6, eps <= lim * 0.6))
    elif t["name"] == "O-링 홈":
        out.append(("압축률(%) 15~30(고정 실)", v["oring_sq"], 15.0, 15 <= v["oring_sq"] <= 30))
        fill = math.pi / 4 * v["oring_cs"] ** 2 / (v["oring_cs"] * (1 - v["oring_sq"] / 100) * v["oring_cs"] * 1.35) * 100
        out.append(("홈 채움률(%) ≤ 85", fill, 85.0, fill <= 85))
    elif t["name"] == "베어링 자리":
        out.append(("하우징 벽 ≥ 2 mm", (v["brg_hod"] - v["brg_od"]) / 2, 2.0, (v["brg_hod"] - v["brg_od"]) / 2 >= 2))
        out.append(("받침 턱 ≤ 바깥 링 두께(안쪽 링에 안 닿게)", v["brg_sh"], (v["brg_od"] - v["brg_id"]) / 4, v["brg_sh"] <= (v["brg_od"] - v["brg_id"]) / 4))
    elif t["name"] == "스플라인 커플링":
        pitch = math.pi * v["spl_root"] / v["spl_n"]
        out.append(("이 폭 < 둘레 간격(이끼리 안 겹침)", v["spl_tw"], pitch * 0.9, v["spl_tw"] < pitch * 0.9))
    elif t["name"] == "별 커플링":
        out.append(("축 구멍 < 죠 안 지름", v["jaw_bore"], v["jaw_id"], v["jaw_bore"] < v["jaw_id"]))
    elif t["name"] == "코드 부싱":
        out.append(("코드 조임(구멍 < 코드)", v["cord_d"], v["cord_hole"], v["cord_d"] < v["cord_hole"]))
    elif t["name"] == "고무발":
        out.append(("나사 머리 묻힘 깊이 < 높이 − 1", v["foot_cbd"], v["foot_h"] - 1, v["foot_cbd"] < v["foot_h"] - 1))
    return out


# ───────── 틀 표 ─────────
COMMON = [
    {"name": "나사 보스", "desc": "공통 · 태핑 나사 보스 — 원통 + 밑동 삼각 리브(원형 배열) · 싱크 마크 규칙", "build": _boss,
     "params": [_P("boss_od", "보스 바깥 지름", 6.0, 3.0, 20.0), _P("boss_pilot", "나사 밑구멍 지름", 2.5, 1.5, 8.0),
                _P("boss_h", "보스 높이", 12.0, 3.0, 60.0), _P("boss_rib_n", "리브 개수", 4, 1, 8, "개"),
                _P("boss_rib_l", "리브 길이", 3.0, 1.0, 10.0), _P("boss_rib_t", "리브 두께", 1.0, 0.6, 3.0),
                _P("boss_body_t", "본체 살두께(규칙용)", 2.5, 1.0, 5.0)]},
    {"name": "스냅핏", "desc": "공통 · 외팔보 스냅 훅 — 팔 두께 · 길이 · 걸림 깊이, 뿌리 변형률 규칙", "build": _snap,
     "params": [_P("snap_t", "팔 두께", 1.5, 0.6, 4.0), _P("snap_l", "팔 길이", 12.0, 4.0, 40.0), _P("snap_w", "팔 폭", 6.0, 2.0, 20.0),
                _P("snap_y", "걸림 깊이", 0.8, 0.2, 3.0), _P("snap_hook_l", "훅 길이", 3.0, 1.0, 8.0)]},
    {"name": "O-링 홈", "desc": "공통 · O-링/패킹 홈 링 — 단면 지름과 압축률에서 홈 깊이 · 폭이 따라온다", "build": _oring,
     "params": [_P("oring_cs", "O-링 단면 지름", 2.0, 1.0, 6.0), _P("oring_sq", "압축률", 22.0, 10.0, 35.0, "%"),
                _P("oring_od", "링 바깥 지름", 30.0, 8.0, 200.0), _P("oring_id", "링 안 지름", 20.0, 2.0, 190.0),
                _P("oring_h", "링 높이", 8.0, 3.0, 40.0)]},
    {"name": "베어링 자리", "desc": "공통 · 베어링 하우징 — 베어링 바깥 지름 구멍 + 받침 턱(기본 608: 22×7, 안 8)", "build": _bearing,
     "params": [_P("brg_od", "베어링 바깥 지름", 22.0, 8.0, 100.0), _P("brg_id", "베어링 안 지름", 8.0, 3.0, 60.0),
                _P("brg_w", "베어링 폭", 7.0, 3.0, 30.0), _P("brg_hod", "하우징 바깥 지름", 30.0, 12.0, 140.0),
                _P("brg_hh", "하우징 높이", 10.0, 4.0, 50.0), _P("brg_sh", "받침 턱", 1.5, 0.5, 8.0)]},
    {"name": "스플라인 커플링", "desc": "공통 · 스플라인 축 — 이 개수 · 뿌리/이끝 지름 · 이 폭(원액기 스크류-축 · 믹서 칼날 축)", "build": _spline,
     "params": [_P("spl_n", "이 개수", 12, 4, 60, "개"), _P("spl_root", "뿌리 지름", 10.0, 4.0, 40.0),
                _P("spl_tip", "이끝 지름", 12.0, 5.0, 44.0), _P("spl_tw", "이 폭", 1.2, 0.4, 2.0), _P("spl_len", "길이", 15.0, 5.0, 80.0)]},
    {"name": "별 커플링", "desc": "공통 · 죠(별) 커플링 한 짝 — 허브 + 부채꼴 죠 n 개 + 축 구멍(모터-칼날 사이 충격 흡수)", "build": _jaw,
     "params": [_P("jaw_od", "바깥 지름", 30.0, 12.0, 80.0), _P("jaw_id", "죠 안 지름", 12.0, 4.0, 40.0),
                _P("jaw_hub_h", "허브 높이", 10.0, 4.0, 40.0), _P("jaw_h", "죠 높이", 8.0, 3.0, 25.0),
                _P("jaw_n", "죠 개수", 3, 2, 6, "개"), _P("jaw_gap", "죠 사이 틈(각)", 20.0, 5.0, 40.0, "°"),
                _P("jaw_bore", "축 구멍 지름", 8.0, 3.0, 30.0)]},
    {"name": "코드 부싱", "desc": "공통 · 전원 코드 부싱 — 플랜지 · 판 구멍에 끼는 목 · 걸림 턱 · 가늘어지는 꼬리", "build": _bushing,
     "params": [_P("cord_d", "코드 지름", 6.0, 3.0, 12.0), _P("cord_hole", "판 구멍 지름", 10.0, 5.0, 20.0),
                _P("cord_ft", "플랜지 두께", 2.0, 1.0, 5.0), _P("cord_panel", "판 두께", 2.5, 1.0, 5.0),
                _P("cord_tail", "꼬리 길이", 20.0, 8.0, 60.0)]},
    {"name": "고무발", "desc": "공통 · 고무발 — 원뿔대 · 나사 구멍 · 나사 머리 묻힘 자리", "build": _foot,
     "params": [_P("foot_d", "발 지름", 20.0, 8.0, 50.0), _P("foot_h", "발 높이", 8.0, 3.0, 25.0), _P("foot_hole", "나사 구멍 지름", 3.5, 2.0, 8.0),
                _P("foot_cb", "머리 자리 지름", 7.0, 4.0, 16.0), _P("foot_cbd", "머리 자리 깊이", 3.0, 1.0, 15.0)]},
]
ALIAS = {"보스": "나사 보스", "스크류 보스": "나사 보스", "스냅": "스냅핏", "스냅 훅": "스냅핏", "오링 홈": "O-링 홈", "O링 홈": "O-링 홈",
         "패킹 홈": "O-링 홈", "베어링": "베어링 자리", "베어링 하우징": "베어링 자리", "스플라인": "스플라인 커플링", "스플라인 축": "스플라인 커플링",
         "죠 커플링": "별 커플링", "조 커플링": "별 커플링", "부싱": "코드 부싱", "케이블 부싱": "코드 부싱", "발": "고무발", "고무 발": "고무발"}


def register():
    for t in COMMON:
        if t["name"] not in L._BY:
            L.TEMPLATES.append(t); L._BY[t["name"]] = t
        for r in t["params"]:
            _D.setdefault(r["name"], r["default"])
    for k, v in ALIAS.items():
        L._ALIAS.setdefault(k, v)
    for t in COMMON:
        L.FIT.setdefault(t["name"], "separate")


register()
