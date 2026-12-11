# 휴티아 자원순환 규정 — 재질 표기(ISO 11469 · ISO 1043) · 분리 · 재활용 쉬운 설계 · 표시(WEEE · 분리배출) 규정과 자동 검사
# 박철중 2026-12-11(심준보 msg_28cb303c 「규정에서 자원순환 — 재질표기 이런 거」). hutia_design_rules(곽두팔)와 같은 꼴, 그 파일은 안 고침.
#   RULES                              → 규정 목록(id · 분야 · 출처 · 내용 · 자동 검사 가능 여부) — design_rules.RULES 와 같은 튜플
#   mark(material, filler, pct, fr)    → 부품에 새길 재질 표기 글(예: ">PP-GF30<", ">PC+ABS-FR<")
#   mass_g(solid|volume, material)     → 무게(g, 재질 밀도 표)
#   check_part(...)                    → 한 부품: 표기 필요 여부 · 표기 글 · 표기 있는지 · 이종 재질/인서트/접착
#   check_assembly(parts)              → 제품: 부품별 + 플라스틱 종류 수 · 표기된 무게 비율 · 분리 어려운 결합
#   report(rows) · rules_md()          → 사람이 읽는 결과 · 문서(docs/자원순환규정.md)
# 무게 기준(기본 25g)·법 조항 값은 설계 단계 걸러내기용 — 인증 · 신고는 담당 부서 확인을 따른다(「확인 필요」 표시한 곳).
import os

# ───────── ISO 1043-1 기호 · 밀도(g/cm³, 대표값) ─────────
MATERIALS = {
    "ABS": ("ABS", 1.05), "PP": ("PP", 0.91), "PE": ("PE", 0.95), "HDPE": ("PE-HD", 0.96), "LDPE": ("PE-LD", 0.92),
    "PC": ("PC", 1.20), "PC+ABS": ("PC+ABS", 1.15), "PA6": ("PA6", 1.13), "PA66": ("PA66", 1.14), "POM": ("POM", 1.41),
    "PBT": ("PBT", 1.31), "PET": ("PET", 1.38), "PMMA": ("PMMA", 1.18), "PS": ("PS", 1.05), "HIPS": ("PS-HI", 1.04),
    "SAN": ("SAN", 1.08), "TRITAN": ("PCT", 1.18), "PCTG": ("PETG", 1.23), "PEI": ("PEI", 1.27), "PPS": ("PPS", 1.35),
    "PPSU": ("PPSU", 1.29), "PSU": ("PSU", 1.24), "TPE": ("TPE", 1.10), "TPU": ("TPU", 1.20), "SILICONE": ("VMQ", 1.15),
    "PVC": ("PVC", 1.38),
}
METALS = {"STS304": 7.93, "STS": 7.9, "STEEL": 7.85, "AL": 2.70, "ALDC": 2.70, "ZDC": 6.6, "BRASS": 8.5, "CU": 8.96}
FILLERS = {"GF": "유리섬유", "CF": "탄소섬유", "MD": "광물", "T": "탈크"}   # ISO 1043-2

MARK_G = 25.0      # 이 무게(g) 이상 플라스틱 부품은 재질 표기(업계 공통 · 확인 필요). EU 에코디자인 가전 규정은 50g
BAD_FOR_FOOD = {"PVC", "PS"}


def _key(material):
    return str(material or "").upper().replace(" ", "").replace("-", "") if material else ""


try:  # 공용 재질표(hutia_materials)의 플라스틱 · 탄성체를 보탠다(PPSU 등은 이미 있음 — 있는 값은 그대로)
    import hutia_materials as _HM
    for _n in _HM.names("plastic") + _HM.names("elastomer"):
        _k = _key(_n)
        if _k and _k not in MATERIALS and _HM.recycle_entry(_n):
            MATERIALS[_k] = _HM.recycle_entry(_n)
except Exception:
    pass


def is_plastic(material):
    k = _key(material)
    return k in {_key(m) for m in MATERIALS}


def mark(material, filler=None, pct=None, fr=False):
    """ISO 11469 재질 표기 글: >기호[-충전재 %]< · 난연제는 -FR. 모르는 재질은 None."""
    k = _key(material)
    sym = next((v[0] for m, v in MATERIALS.items() if _key(m) == k), None)
    if sym is None:
        return None
    s = sym
    if filler:
        s += f"-{filler.upper()}{int(pct) if pct else ''}"
    if fr:
        s += "-FR"
    return f">{s}<"


def density(material):
    k = _key(material)
    for m, v in MATERIALS.items():
        if _key(m) == k:
            return v[1]
    for m, d in METALS.items():
        if _key(m) == k:
            return d
    return None


def mass_g(solid=None, material="ABS", volume=None, filler_pct=0):
    """무게(g). volume 은 mm³. 유리섬유는 밀도 2.55 로 섞는다."""
    v = volume if volume is not None else solid.Volume()
    d = density(material) or 1.0
    if filler_pct:
        d = d * (1 - filler_pct / 100) + 2.55 * filler_pct / 100
    return v / 1000.0 * d


def _row(rule, ok, value, limit, msg, level=None):
    return {"rule": rule, "ok": bool(ok), "value": value, "limit": limit, "msg": msg,
            "level": level or ("정보" if ok else "경고")}


# ───────── 한 부품 ─────────
def check_part(solid=None, material="ABS", name="", volume=None, marked=None, filler=None, filler_pct=0, fr=False,
               insert_metal=False, glued=False, coated=False, mark_g=MARK_G):
    """marked: 부품에 새긴(또는 도면에 지시한) 재질 표기 글, 없으면 None.
    → [{rule, ok, value, limit, msg, level}]"""
    rows = []
    g = mass_g(solid, material, volume, filler_pct)
    if not is_plastic(material):
        rows.append(_row("REC-MAT", True, round(g, 1), None, f"{name} {material}: 금속 · 기타 — 재질 표기 규칙 대상 아님({g:.1f}g)", "정보"))
        return rows
    want = mark(material, filler, filler_pct, fr)
    need = g >= mark_g
    if need:
        same = marked is not None and marked.replace(" ", "") == want
        rows.append(_row("REC-MARK", same, marked, want,
                         f"{name} {g:.1f}g ≥ {mark_g:g}g → 재질 표기 {want} " + ("있음" if same else
                         (f"틀림(지금 {marked})" if marked else "없음 — 금형 안쪽 면에 새기기")), None if same else "오류"))
    else:
        rows.append(_row("REC-MARK", True, round(g, 1), mark_g, f"{name} {g:.1f}g < {mark_g:g}g → 표기 권장(필수 아님) {want}", "정보"))
    if fr:
        rows.append(_row("REC-FR", True, want, None, f"{name} 난연제 — 표기에 -FR, 브롬계면 따로 떼어 처리(WEEE 부속서 VII)", "정보"))
    if insert_metal:
        rows.append(_row("REC-INSERT", False, True, False, f"{name} 금속 인서트 — 녹여 넣은 인서트는 분리 어려움, 압입 · 나사로 빼낼 수 있게", "경고"))
    if glued:
        rows.append(_row("REC-GLUE", False, True, False, f"{name} 접착 — 다른 재질과 붙이면 재활용 안 됨, 스냅 · 나사로", "경고"))
    if coated:
        rows.append(_row("REC-COAT", False, True, False, f"{name} 도장 · 도금 — 재활용 품질 떨어짐, 원착색 · 시보 권장", "경고"))
    if _key(material) in {_key(m) for m in BAD_FOR_FOOD}:
        rows.append(_row("REC-PVC", False, material, None, f"{name} {material} — 할로겐 · 재활용 어려운 재질, 다른 재질 검토", "경고"))
    return rows


# ───────── 제품(조립) ─────────
def check_assembly(parts, max_plastics=5, mark_g=MARK_G):
    """parts: [{name, solid | volume, material, marked, filler, filler_pct, fr, insert_metal, glued, coated, screws}]
    → (rows, 요약 dict)"""
    rows, plast, tot, tot_p, marked_p = [], set(), 0.0, 0.0, 0.0
    for p in parts:
        r = check_part(p.get("solid"), p.get("material", "ABS"), p.get("name", ""), p.get("volume"), p.get("marked"),
                       p.get("filler"), p.get("filler_pct", 0), p.get("fr", False), p.get("insert_metal", False),
                       p.get("glued", False), p.get("coated", False), mark_g)
        rows += r
        g = mass_g(p.get("solid"), p.get("material", "ABS"), p.get("volume"), p.get("filler_pct", 0)); tot += g
        if is_plastic(p.get("material")):
            plast.add(mark(p.get("material"), p.get("filler"), p.get("filler_pct"), p.get("fr", False)))
            tot_p += g
            if p.get("marked") or g < mark_g:
                marked_p += g
    rows.append(_row("REC-KINDS", len(plast) <= max_plastics, len(plast), max_plastics,
                     f"플라스틱 종류 {len(plast)}가지 ({', '.join(sorted(p for p in plast if p))}) — 적을수록 선별 쉬움(권장 {max_plastics} 이하)"))
    share = marked_p / tot_p if tot_p else 1.0
    rows.append(_row("REC-SHARE", share >= 0.999, round(share, 3), 1.0,
                     f"표기 기준을 지킨 플라스틱 무게 {share * 100:.1f}% (전체 {tot:.0f}g 중 플라스틱 {tot_p:.0f}g)"))
    hard = [p["name"] for p in parts if p.get("glued") or p.get("insert_metal")]
    rows.append(_row("REC-DISASM", not hard, len(hard), 0, "분리 어려운 결합: " + (", ".join(hard) if hard else "없음")))
    summ = {"mass_g": round(tot, 1), "plastic_g": round(tot_p, 1), "kinds": sorted(p for p in plast if p),
            "marked_share": round(share, 3), "errors": sum(1 for r in rows if r["level"] == "오류"),
            "warnings": sum(1 for r in rows if r["level"] == "경고")}
    return rows, summ


# ───────── 규정 목록 ─────────
RULES = [
    ("REC-MARK", "자원순환", "ISO 11469 · ISO 1043-1~4 / KS M ISO 11469",
     f"플라스틱 부품에 재질 기호를 >  < 사이에 새김(예 >ABS<, >PP-GF30<, >PC+ABS-FR<). 기본 {MARK_G:g}g 이상 필수(사내 기준 · 확인 필요), 금형 안쪽 · 안 보이는 면", True),
    ("REC-ECO", "자원순환", "EU 에코디자인(예 2019/2023 세탁기 · 2019/2022 식기세척기) 부속서 II",
     "50g 넘는 플라스틱 부품은 ISO 11469 표기 + 난연제 표기, 분해 정보 제공(수출품 확인)", True),
    ("REC-KR", "자원순환", "전기 · 전자제품 및 자동차의 자원순환에 관한 법률(전자제품등자원순환법) · 시행령",
     "재활용 쉬운 재질 · 구조(재질 · 구조 개선), 유해물질 함유 기준(RoHS 와 같은 6종+), 재활용 의무 — 대상 품목 · 신고는 담당 부서 확인", False),
    ("REC-WEEE", "자원순환", "EU WEEE 2012/19/EU 제14조 · EN 50419",
     "제품 명판에 X 표시 쓰레기통 기호 + 출시일 표시(검은 띠) · 부속서 VII: 브롬계 난연 플라스틱 · 25g 넘는 회로기판은 따로 떼어 처리", False),
    ("REC-PACK", "자원순환", "자원의 절약과 재활용촉진에 관한 법률 · 분리배출 표시 지침 / 포장재 재질 · 구조 평가",
     "포장재(박스 · 완충재 · 비닐)에 분리배출 표시(종이 · 플라스틱 PP/PE 등), 재활용 어려운 재질(PVC 등) 쓰지 않기", False),
    ("REC-FR", "자원순환", "ISO 1043-4 · WEEE 부속서 VII", "난연제 넣은 재질은 표기에 -FR(가능하면 번호), 브롬계는 분리 대상", True),
    ("REC-INSERT", "분해 쉬운 설계", "IEC 62635 · 사내 설계 지침", "녹여 넣은 금속 인서트 · 다른 재질 이중 사출은 분리 어려움 — 압입 · 나사 · 스냅으로", True),
    ("REC-GLUE", "분해 쉬운 설계", "IEC 62635", "다른 재질끼리 접착 · 초음파 융착 피하기, 표준 나사(+ · 육각) · 스냅 결합", True),
    ("REC-COAT", "분해 쉬운 설계", "IEC 62635", "플라스틱 도장 · 도금 · 금속 증착은 재활용 품질을 떨어뜨림 — 원착색 · 시보", True),
    ("REC-KINDS", "분해 쉬운 설계", "IEC 62635 · 사내 설계 지침", "한 제품 안 플라스틱 종류를 줄임(권장 5가지 이하), 같은 재질은 같은 등급으로", True),
    ("REC-PVC", "자원순환", "전자제품등자원순환법 재질 개선 · 사내 기준", "PVC · PS 등 할로겐 · 재활용 어려운 재질은 다른 재질 검토(식품 닿는 곳 금지)", True),
]


def rule(id_):
    return next((r for r in RULES if r[0] == id_), None)


def report(rows, name=""):
    out = [f"자원순환 검사{(' — ' + name) if name else ''}"]
    for lv in ("오류", "경고", "정보"):
        for r in rows:
            if r["level"] == lv:
                out.append(f"[{lv}] {r['rule']}: {r['msg']}")
    return "\n".join(out)


def rules_md():
    L = ["# 휴티아 자원순환 규정(재질 표기 · 분리 · 재활용 쉬운 설계)", "",
         "설계 단계 걸러내기용입니다. 법 대상 품목 · 신고 · 인증 판정은 담당 부서 확인을 따릅니다. 「확인 필요」는 사내 기준을 정해야 하는 값입니다.", "",
         "| id | 분야 | 출처 | 내용 | 자동 |", "|---|---|---|---|---|"]
    L += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {'○' if r[4] else ''} |" for r in RULES]
    L += ["", "## 재질 표기 글(ISO 1043 기호)", "", "| 재질 | 표기 | 밀도 g/cm³ |", "|---|---|---|"]
    L += [f"| {m} | `{mark(m)}` | {d} |" for m, (_, d) in MATERIALS.items()]
    L += ["", "충전재: `>PP-GF30<`(유리섬유 30%) · `>PA66-GF30<` · `>PP-T20<`(탈크 20%), 난연: `>PC+ABS-FR<`. 표기는 금형 안쪽 면, 글자 높이 2~4mm 권장.", ""]
    return "\n".join(L)


def write_md(path=None):
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "자원순환규정.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(rules_md())
    return path
