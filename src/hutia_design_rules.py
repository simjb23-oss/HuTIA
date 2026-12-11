# 휴티아 설계 규정집 — ISO 일반 규격 + 가전 안전 규격(IEC/KC 60335-1 · IEC 60664-1) + 사출 설계 규칙을 한곳에 모으고 자동 검사
#   RULES                         → 규정 목록(id · 분야 · 출처 규격/조항 · 내용 · 값 · 자동 검사 가능 여부)
#   iso2768_lin(v, cls)           → ISO 2768-1 길이 일반 공차 ±(f · m · c · v)
#   iso2768_geo(L, cls, kind)     → ISO 2768-2 기하 일반 공차(H · K · L, 진직/평면 · 직각 · 대칭 · 흔들림)
#   clearance(...) · creepage(...) → IEC 60335-1 표 16 · 17 공간거리 · 연면거리(기초 · 부가 · 강화 절연)
#   stability(com, base_pts, tilt) → IEC 60335-1 20.1 넘어짐(10° 기울여도 안 넘어지나)
#   probe_opening(w)              → IEC 60335-1 8.1 시험 손가락(지름 12mm) 들어가나
#   molding_rules(material) · check_wall · check_rib · check_boss · check_draft
#   check_part(solid, material, ...) → 모양에서 잴 수 있는 규칙을 모두 돌려 [{rule, ok, value, limit, msg}]
#   report(rows) · rules_md() → 사람이 읽는 결과 · 규정집 문서(docs/설계규정집.md)
# 값은 규격 원문 표를 옮긴 것(KS 부합 규격은 같은 값). 인증 판정 대신 설계 단계 걸러내기용이며, 최종은 시험 기관 판정을 따른다.
import math
import os

import numpy as np

# ───────── ISO 2768-1 길이 일반 공차(±mm) ─────────
_LIN_RANGES = [(0.5, 3), (3, 6), (6, 30), (30, 120), (120, 400), (400, 1000), (1000, 2000), (2000, 4000)]
_LIN = {
    "f": [0.05, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, None],
    "m": [0.1, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2, 2.0],
    "c": [0.2, 0.3, 0.5, 0.8, 1.2, 2.0, 3.0, 4.0],
    "v": [None, 0.5, 1.0, 1.5, 2.5, 4.0, 6.0, 8.0],
}
# 모서리 R · 모따기(ISO 2768-1 표 2): 0.5~3 · 3~6 · 6 초과
_RCH = {"f": [0.2, 0.5, 1.0], "m": [0.2, 0.5, 1.0], "c": [0.4, 1.0, 2.0], "v": [0.4, 1.0, 2.0]}

# ───────── ISO 2768-2 기하 일반 공차(mm) ─────────
_STR_RANGES = [10, 30, 100, 300, 1000, 3000]          # 진직 · 평면도: 길이 상한
_STR = {"H": [0.02, 0.05, 0.1, 0.2, 0.3, 0.4], "K": [0.05, 0.1, 0.2, 0.4, 0.6, 0.8], "L": [0.1, 0.2, 0.4, 0.8, 1.2, 1.6]}
_PERP_RANGES = [100, 300, 1000, 3000]                 # 직각도: 짧은 변 길이 상한
_PERP = {"H": [0.2, 0.3, 0.4, 0.5], "K": [0.4, 0.6, 0.8, 1.0], "L": [0.6, 1.0, 1.5, 2.0]}
_SYM = {"H": [0.5, 0.5, 0.5, 0.5], "K": [0.6, 0.6, 0.8, 1.0], "L": [0.6, 1.0, 1.5, 2.0]}
_RUNOUT = {"H": 0.1, "K": 0.2, "L": 0.5}


def iso2768_lin(v, cls="m"):
    """ISO 2768-1 길이 치수 일반 공차 ±값. 0.5mm 미만은 공차를 따로 적어야 하므로 None."""
    cls = cls.lower()
    if cls not in _LIN:
        raise ValueError("등급은 f · m · c · v")
    v = abs(float(v))
    for (a, b), t in zip(_LIN_RANGES, _LIN[cls]):
        if a <= v <= b:
            return t
    return None


def iso2768_radius(v, cls="m"):
    """ISO 2768-1 모서리 R · 모따기 일반 공차 ±값."""
    v = abs(float(v)); t = _RCH[cls.lower()]
    if v < 0.5:
        return None
    return t[0] if v <= 3 else (t[1] if v <= 6 else t[2])


def iso2768_geo(L, cls="K", kind="flat"):
    """ISO 2768-2 기하 일반 공차. kind = flat(진직 · 평면도) · perp(직각도) · sym(대칭도) · runout(원주 흔들림)."""
    cls = cls.upper(); L = abs(float(L))
    if cls not in _STR:
        raise ValueError("등급은 H · K · L")
    if kind == "runout":
        return _RUNOUT[cls]
    rng, tab = {"flat": (_STR_RANGES, _STR), "perp": (_PERP_RANGES, _PERP), "sym": (_PERP_RANGES, _SYM)}[kind]
    for top, t in zip(rng, tab[cls]):
        if L <= top:
            return t
    return tab[cls][-1]


# ───────── IEC 60335-1 표 16 공간거리 · 표 17 연면거리 ─────────
# 정격 임펄스 전압(V) → 최소 공간거리(mm, 오염도 2 기준). 220~240V 과전압 범주 II = 2500V.
_IMPULSE = [(330, 0.5), (500, 0.5), (800, 0.5), (1500, 0.5), (2500, 1.5), (4000, 3.0), (6000, 5.5), (8000, 8.0), (10000, 11.0)]
# 작동 전압 상한(V) → 오염도 1 · 2(재료군 I, II, IIIa/b) · 3(I, II, IIIa/b) 기초 절연 연면거리(mm)
_CREEP = [
    (50, 0.2, (0.6, 0.85, 1.2), (1.5, 1.7, 1.9)),
    (125, 0.3, (0.8, 1.1, 1.5), (1.9, 2.1, 2.4)),
    (250, 0.6, (1.3, 1.8, 2.5), (3.2, 3.6, 4.0)),
    (400, 1.0, (2.0, 2.8, 4.0), (5.0, 5.6, 6.3)),
    (500, 1.3, (2.5, 3.6, 5.0), (6.3, 7.1, 8.0)),
]
_GROUP = {"I": 0, "II": 1, "IIIa": 2, "IIIb": 2, "III": 2}
# 재료군(CTI): I ≥ 600 · II 400~600 · IIIa 175~400 · IIIb 100~175
CTI_GROUP = {"PA66": "II", "PBT": "IIIa", "PC": "IIIa", "ABS": "IIIa", "PP": "I", "POM": "II", "PPS": "IIIa", "Tritan": "IIIa", "PE": "I"}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(CTI_GROUP, "cti")
except Exception:
    pass


def impulse_voltage(rated_v=230, ovc="II"):
    """정격 전압 · 과전압 범주 → 정격 임펄스 전압(IEC 60335-1 표 15)."""
    tab = {"I": 1500, "II": 2500, "III": 4000} if rated_v > 150 else {"I": 800, "II": 1500, "III": 2500}
    return tab[ovc]


def _step_up(u):
    for i, (vi, _) in enumerate(_IMPULSE):
        if vi >= u:
            return _IMPULSE[min(i + 1, len(_IMPULSE) - 1)][0]
    return _IMPULSE[-1][0]


def clearance(rated_v=230, ovc="II", insulation="basic", pollution=2):
    """최소 공간거리(mm). 기초 · 부가 = 표 16, 강화 = 한 단계 높은 임펄스 전압 값(29.1.3). 오염도 3은 최소 0.8mm."""
    u = impulse_voltage(rated_v, ovc)
    if insulation == "reinforced":
        u = _step_up(u)
    d = next(c for v, c in _IMPULSE if v >= u)
    if pollution >= 3:
        d = max(d, 0.8)
    return d


def creepage(working_v=250, pollution=2, group="IIIa", insulation="basic"):
    """최소 연면거리(mm). 부가 절연 = 기초와 같음, 강화 = 기초의 2배(29.2)."""
    g = _GROUP[group]
    for top, p1, p2, p3 in _CREEP:
        if working_v <= top:
            d = {1: p1, 2: p2[g], 3: p3[g]}[pollution]
            break
    else:
        raise ValueError("500V 넘는 작동 전압은 원문 표로 확인")
    return round(d * (2 if insulation == "reinforced" else 1), 2)


# ───────── IEC 60335-1 20.1 넘어짐 ─────────
def _hull(pts):
    pts = sorted(set(map(tuple, np.round(np.asarray(pts, float)[:, :2], 6))))
    if len(pts) < 3:
        return np.array(pts)
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return np.array(lo[:-1] + hi[:-1])


def stability(com, base_pts, tilt_deg=10.0, z0=0.0):
    """무게중심 com(x, y, z)과 바닥 닿는 점들 → 어느 쪽으로 tilt_deg 기울여도 안 넘어지나.
    모서리마다 넘어지는 각 = atan(무게중심 투영~모서리 거리 / 높이). 최소 각이 tilt 보다 커야 합격."""
    h = float(com[2]) - z0
    H = _hull(base_pts); c = np.asarray(com[:2], float)
    if len(H) < 3 or h <= 0:
        return {"ok": False, "min_angle": 0.0, "msg": "바닥 점이 3개 미만이거나 무게중심이 바닥 아래"}
    angs = []
    for i in range(len(H)):
        a, b = H[i], H[(i + 1) % len(H)]
        e = b - a; n = np.array([e[1], -e[0]]) / np.linalg.norm(e)
        d = float(np.dot(a - c, n))           # 반시계 껍질 → 바깥 법선, 안쪽이면 d > 0
        angs.append(math.degrees(math.atan2(d, h)))
    m = min(angs)
    return {"ok": m > tilt_deg, "min_angle": round(m, 2), "limit": tilt_deg,
            "msg": f"넘어지는 각 {m:.1f}° (기준 {tilt_deg:.0f}° 초과)"}


# ───────── IEC 60335-1 8.1 시험 손가락 ─────────
PROBE_B_D, PROBE_B_L = 12.0, 80.0      # 시험 프로브 B(IEC 61032) 지름 · 길이
PROBE_13_D = 4.0                       # 시험 프로브 13(작은 구멍 쇠막대) 지름


def probe_opening(width, depth_to_hazard=None):
    """구멍 폭(mm)으로 시험 손가락이 들어가나. 들어가면 안쪽 위험부(충전부 · 날)까지 깊이가 80mm 넘어야 안전."""
    if width < PROBE_13_D:
        return {"ok": True, "msg": f"구멍 {width}mm < {PROBE_13_D}mm — 프로브 13도 못 들어감"}
    if width < PROBE_B_D:
        return {"ok": True, "msg": f"구멍 {width}mm < {PROBE_B_D}mm — 손가락 못 들어감(프로브 13 은 확인)"}
    if depth_to_hazard is not None and depth_to_hazard > PROBE_B_L:
        return {"ok": True, "msg": f"손가락 들어가나 위험부까지 {depth_to_hazard}mm > {PROBE_B_L}mm"}
    return {"ok": False, "msg": f"구멍 {width}mm ≥ {PROBE_B_D}mm — 손가락이 들어감, 막거나 위험부를 {PROBE_B_L}mm 넘게 떨어뜨릴 것"}


# ───────── 사출 설계 규칙(업계 지침 · 재질 공급사 설계 가이드 평균) ─────────
_MOLD = {
    #        살두께 최소~최대 · 리브 비 · 구배 최소(°) · 안쪽 R 비 · 보스 바깥/구멍
    "ABS":    (1.2, 3.5, 0.6, 0.5, 0.5, 2.0),
    "PP":     (0.8, 3.0, 0.6, 1.0, 0.5, 2.0),
    "PC":     (1.0, 3.8, 0.6, 1.0, 0.5, 2.2),
    "PA66":   (0.8, 3.0, 0.5, 0.5, 0.5, 2.0),
    "POM":    (0.8, 3.0, 0.5, 0.5, 0.5, 2.0),
    "PBT":    (0.8, 3.0, 0.5, 0.5, 0.5, 2.0),
    "Tritan": (1.0, 3.5, 0.6, 1.0, 0.5, 2.2),
}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(_MOLD, "mold")
except Exception:
    pass


def molding_rules(material="ABS"):
    t0, t1, rib, dr, rr, boss = _MOLD.get(material, _MOLD["ABS"])
    return {"wall_min": t0, "wall_max": t1, "wall_var": 0.25, "rib_ratio": rib, "rib_h": 3.0,
            "draft_min": dr, "draft_texture_per_0.025": 1.0, "inner_r_ratio": rr, "boss_ratio": boss}


def _row(rule, ok, value, limit, msg):
    return {"rule": rule, "ok": bool(ok), "value": value, "limit": limit, "msg": msg}


def check_wall(walls, material="ABS"):
    r = molding_rules(material); w = np.asarray(walls, float)
    out = [_row("MOLD-WALL", r["wall_min"] <= w.min() and w.max() <= r["wall_max"], (round(w.min(), 2), round(w.max(), 2)),
                (r["wall_min"], r["wall_max"]), f"살두께 {w.min():.2f}~{w.max():.2f}mm (권장 {r['wall_min']}~{r['wall_max']})")]
    var = (w.max() - w.min()) / w.mean() if len(w) > 1 else 0.0
    out.append(_row("MOLD-WALL-VAR", var <= r["wall_var"] + 1e-9, round(var, 3), r["wall_var"],
                    f"살두께 차이 {var * 100:.0f}% (권장 ±{r['wall_var'] * 100:.0f}% 안 — 넘으면 수축 · 휨)"))
    return out


def check_rib(rib_t, rib_h, wall, material="ABS"):
    r = molding_rules(material)
    return [_row("MOLD-RIB-T", rib_t <= r["rib_ratio"] * wall + 1e-9, rib_t, round(r["rib_ratio"] * wall, 2),
                 f"리브 두께 {rib_t} ≤ 살두께의 {r['rib_ratio']}배(싱크 마크)"),
            _row("MOLD-RIB-H", rib_h <= r["rib_h"] * wall + 1e-9, rib_h, r["rib_h"] * wall,
                 f"리브 높이 {rib_h} ≤ 살두께의 {r['rib_h']:.0f}배(채움 · 이형)")]


def check_boss(od, hole, wall, material="ABS"):
    r = molding_rules(material)
    return [_row("MOLD-BOSS-OD", od >= r["boss_ratio"] * hole - 1e-9, od, r["boss_ratio"] * hole, f"보스 바깥지름 {od} ≥ 구멍의 {r['boss_ratio']}배(갈라짐)"),
            _row("MOLD-BOSS-T", (od - hole) / 2 <= 0.7 * wall + 1e-9 or wall <= 0, round((od - hole) / 2, 2), round(0.7 * wall, 2),
                 "보스 벽 ≤ 살두께의 0.7배(싱크 마크)")]


def check_draft(solid, material="ABS", pull=(0, 0, 1), textured=0.0):
    """textured = 시보 깊이(mm). 0.025mm 마다 1° 더."""
    import hutia_molding as MO
    lim = molding_rules(material)["draft_min"] + textured / 0.025
    d = MO.draft_check(solid, angle_min=lim, pull=pull)
    return [_row("MOLD-DRAFT", d["faces"] == 0, d["faces"], 0, f"구배 {lim:.1f}° 미만 옆벽 {d['faces']}면 · {d['area']}mm²")]


# ───────── 규정 목록 ─────────
RULES = [
    # id, 분야, 출처, 내용, 자동
    ("ISO-LIN", "일반 공차", "ISO 2768-1 / KS B ISO 2768-1", "지시 없는 길이 치수는 m(보통)급. 정밀 맞물림 부품은 f급", True),
    ("ISO-RCH", "일반 공차", "ISO 2768-1 표 2", "모서리 R · 모따기 일반 공차", True),
    ("ISO-GEO", "일반 공차", "ISO 2768-2 / KS B ISO 2768-2", "지시 없는 기하 공차는 K급(진직 · 평면 · 직각 · 대칭 · 흔들림)", True),
    ("ISO-FIT", "끼워맞춤", "ISO 286-1 · 286-2", "축·구멍 끼워맞춤 기본은 H7/g6(헐거움) · H7/p6(억지). 회전축은 H7/f7", False),
    ("ISO-GPS", "기하 공차 표기", "ISO 1101 · ISO 5459", "기하 공차 틀 · 데이텀(A 바닥 · B 축 · C 방향) 표기", False),
    ("ISO-DRW", "도면", "ISO 128 · ISO 5455 · ISO 7200", "선 · 척도(1:1, 1:2, 2:1 …) · 표제란 항목", False),
    ("ISO-SURF", "표면 거칠기", "ISO 21920(구 ISO 1302)", "식품 닿는 면 Ra 0.8 이하 권장, 사출 외관면은 시보 표기", False),
    ("ISO-THR", "나사", "ISO 261 · ISO 965-1", "미터 보통 나사 6H/6g, 플라스틱 자기 탭은 보스 규칙 따름", False),
    ("IEC-CLR", "전기 안전", "IEC 60335-1 29.1 표 16 / KC 60335-1", "공간거리: 230V 과전압 범주 II → 기초 1.5mm · 강화 3.0mm", True),
    ("IEC-CRP", "전기 안전", "IEC 60335-1 29.2 표 17 / IEC 60664-1", "연면거리: 250V 오염도 2 재료군 IIIa → 기초 2.5mm · 강화 5.0mm(물 닿는 곳 오염도 3)", True),
    ("IEC-DTI", "전기 안전", "IEC 60335-1 29.3", "부가 절연 두께 1mm 이상 · 강화 절연 2mm 이상(얇으면 층 수 · 내전압 시험)", False),
    ("IEC-PROBE", "감전 · 끼임", "IEC 60335-1 8.1 · IEC 61032 프로브 B · 13", "손가락(지름 12mm · 80mm)이 충전부 · 날에 닿지 않을 것", True),
    ("IEC-STAB", "기계 안전", "IEC 60335-1 20.1", "10° 기운 면에서 넘어지지 않을 것(물 채운 상태 포함 가장 나쁜 조건)", True),
    ("IEC-MOVE", "기계 안전", "IEC 60335-1 20.2 · IEC 60335-2-14 20.2", "움직이는 부품(스크류 · 날) 덮개 · 연동 스위치, 투입구는 손가락 닿지 않게", False),
    ("IEC-HEAT", "온도", "IEC 60335-1 11 표 3", "손잡이 · 겉면 온도 상승 한도(금속 < 유리 · 세라믹 < 플라스틱 순으로 높음) — 시험으로 확인", False),
    ("IEC-MECH", "기계 강도", "IEC 60335-1 21.1", "겉면 충격 0.5J × 3회 후 위험 없을 것", False),
    ("IEC-FIRE", "내열 · 내화", "IEC 60335-1 30.1 · 30.2", "볼 프레셔 75°C(충전부 받치는 부분 125°C), 글로와이어 GWFI 850°C / GWIT 775°C(무인 운전) 또는 550°C", False),
    ("IEC-IP", "방수", "IEC 60335-1 15 · IEC 60529", "물 쏟김(15.2) 시험 후 절연 유지, 세척 부품은 IPX4 이상 권장", False),
    ("IEC-CORD", "전원선", "IEC 60335-1 25 · 25.15", "코드 고정(당김 · 비틀림), 굽힘 보호, 전원선 단면 0.75mm² 이상(10A)", False),
    ("IEC-EMF", "전자파", "IEC 62233 · CISPR 14-1 · KN 14", "전자파 장해 · 인체 노출", False),
    ("FOOD-MAT", "식품 접촉", "식품위생법 「기구 및 용기 · 포장 기준」 · EU 10/2011 · FDA 21 CFR 177", "식품 닿는 재질 표 · 용출 시험, BPA 없는 재질(Tritan · PP · PEI) 권장", False),
    ("ENV-RoHS", "환경", "EU RoHS 2011/65 · KC 전기전자제품 재활용법", "납 · 카드뮴 · 수은 · 6가크롬 · PBB · PBDE · 프탈레이트 4종 제한", False),
    ("MOLD-WALL", "사출", "재질 공급사 설계 지침", "살두께 재질별 권장 범위 안, 두께 차이 ±25% 안", True),
    ("MOLD-RIB", "사출", "재질 공급사 설계 지침", "리브 두께 ≤ 살두께 0.5~0.6배, 높이 ≤ 3배, 뿌리 R 0.25~0.5t", True),
    ("MOLD-BOSS", "사출", "재질 공급사 설계 지침", "보스 바깥지름 ≥ 구멍 2배, 보스 벽 ≤ 0.7t, 거싯으로 받침", True),
    ("MOLD-DRAFT", "사출", "재질 공급사 설계 지침", "구배 0.5~1° 이상, 시보 0.025mm 마다 +1°", True),
    ("MOLD-R", "사출", "재질 공급사 설계 지침", "안쪽 R ≥ 0.5t, 바깥 R = 안쪽 R + t(살두께 일정)", False),
]


def rule(id_):
    for r in RULES:
        if r[0] == id_:
            return {"id": r[0], "area": r[1], "source": r[2], "text": r[3], "auto": r[4]}
    raise KeyError(id_)


def check_part(solid=None, material="ABS", walls=None, ribs=(), bosses=(), openings=(), com=None, base_pts=None,
               gaps=(), rated_v=230, pollution=2, pull=(0, 0, 1), textured=0.0):
    """잴 수 있는 규칙을 모두 돌린다.
    ribs = [(두께, 높이)] · bosses = [(바깥지름, 구멍)] · openings = [(폭, 위험부까지 깊이 | None)]
    gaps = [(이름, 공간거리, 연면거리, "basic"|"reinforced")] — 충전부 사이 잰 값."""
    rows = []
    wall = float(np.mean(walls)) if walls is not None and len(walls) else 0.0
    if walls is not None and len(walls):
        rows += check_wall(walls, material)
    for t, h in ribs:
        rows += check_rib(t, h, wall, material)
    for od, hole in bosses:
        rows += check_boss(od, hole, wall, material)
    if solid is not None:
        rows += check_draft(solid, material, pull, textured)
    for w, d in openings:
        p = probe_opening(w, d); rows.append(_row("IEC-PROBE", p["ok"], w, PROBE_B_D, p["msg"]))
    if com is not None and base_pts is not None:
        s = stability(com, base_pts); rows.append(_row("IEC-STAB", s["ok"], s["min_angle"], 10.0, s["msg"]))
    grp = CTI_GROUP.get(material, "IIIb")
    for name, clr, crp, ins in gaps:
        c0 = clearance(rated_v, "II", ins, pollution); k0 = creepage(250, pollution, grp, ins)
        rows.append(_row("IEC-CLR", clr >= c0, clr, c0, f"{name} 공간거리 {clr}mm (최소 {c0}, {ins})"))
        rows.append(_row("IEC-CRP", crp >= k0, crp, k0, f"{name} 연면거리 {crp}mm (최소 {k0}, 오염도 {pollution} · 재료군 {grp})"))
    return rows


def report(rows, name=""):
    bad = [r for r in rows if not r["ok"]]
    out = [f"[설계 규정 검사] {name} — {len(rows) - len(bad)}/{len(rows)} 합격"]
    for r in rows:
        out.append(("  OK  " if r["ok"] else "  NG  ") + f"{r['rule']:<12} {r['msg']}")
    return "\n".join(out)


def rules_md():
    L = ["# 휴티아 설계 규정집", "", "ISO 일반 규격 · 가전 안전 규격(IEC/KC 60335) · 사출 설계 규칙. 「자동」 = `hutia_design_rules.check_part` 가 모양에서 재서 검사.",
         "인증 판정이 아니라 설계 단계 걸러내기용입니다. 최종은 시험 기관 판정을 따릅니다.", "",
         "| id | 분야 | 출처 | 내용 | 자동 |", "|---|---|---|---|---|"]
    for r in RULES:
        L.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {'○' if r[4] else ''} |")
    L += ["", "## ISO 2768-1 길이 일반 공차(±mm)", "", "| 등급 | " + " | ".join(f"{a}~{b}" for a, b in _LIN_RANGES) + " |",
          "|---|" + "---|" * len(_LIN_RANGES)]
    for k, v in _LIN.items():
        L.append(f"| {k} | " + " | ".join("-" if t is None else str(t) for t in v) + " |")
    L += ["", "## ISO 2768-2 진직 · 평면도(mm)", "", "| 등급 | " + " | ".join(f"~{t}" for t in _STR_RANGES) + " |", "|---|" + "---|" * len(_STR_RANGES)]
    for k, v in _STR.items():
        L.append(f"| {k} | " + " | ".join(map(str, v)) + " |")
    L += ["", "## IEC 60335-1 공간 · 연면거리(230V · 과전압 범주 II)", "",
          f"- 공간거리: 기초 {clearance()}mm · 강화 {clearance(insulation='reinforced')}mm",
          f"- 연면거리(오염도 2): 재료군 I {creepage(group='I')} · II {creepage(group='II')} · IIIa {creepage(group='IIIa')}mm (강화는 2배)",
          f"- 연면거리(오염도 3, 물 닿는 곳): I {creepage(pollution=3, group='I')} · II {creepage(pollution=3, group='II')} · IIIa {creepage(pollution=3, group='IIIa')}mm", "",
          "## 사출 재질별 권장", "", "| 재질 | 살두께 | 리브/살 | 구배 최소 | 보스 바깥/구멍 |", "|---|---|---|---|---|"]
    for m in _MOLD:
        r = molding_rules(m)
        L.append(f"| {m} | {r['wall_min']}~{r['wall_max']} | {r['rib_ratio']} | {r['draft_min']}° | {r['boss_ratio']} |")
    return "\n".join(L) + "\n"


def write_docs(path=None):
    path = path or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "설계규정집.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(rules_md())
    return path

