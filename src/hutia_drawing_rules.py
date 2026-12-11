# 휴티아 도면 · 재질 표기 검사 — 회사에서 자주 빠지는 두 가지(준보 님 2026-12-11 「사이즈 표기 누락 · 재질 표기 안 함」)
#   DW-01 전체 크기 3방향 · DW-02 모든 지름 · DW-03 표제란 재질 · DW-04 25g 넘는 플라스틱 재질 각인 지시(KS B ISO 11469 · 자원순환법)
#   drawing_check(solid, 치수 글자들, 재질, 주기 글자들) · check_sheet(hutia_drafting 시트, solid) · marking_text("PA66","GF",30) → ">PA66-GF30<"
#   일반 규격 · 60335 · 사출 규정은 hutia_design_rules 에 있다(이 파일은 도면 · 자원순환만).
import re
from dataclasses import dataclass


@dataclass
class Issue:
    rule: str
    level: str     # 오류 · 정보
    msg: str
    value: object = None


RULES = [
    ("DW-01", "도면", "KS B ISO 129-1", "전체 크기 세 방향(가로 · 세로 · 높이)을 적는다"),
    ("DW-02", "도면", "KS B ISO 129-1", "모든 지름(구멍 · 축 · 보스)을 적는다 — 같은 지름 여러 개는 「n-Øx」 하나로"),
    ("DW-03", "도면", "KS B ISO 7200", "표제란에 재질(등급 · 색)과 표면처리를 적는다 — 「미정」 · 빈칸 금지"),
    ("DW-04", "자원순환", "KS B ISO 11469 · ISO 1043 · 전기전자제품 자원순환법(재활용 용이성)", "25g 넘는 플라스틱 부품은 재질 각인(>PP< 등)을 도면 주기에 지시"),
    ("RC-01", "자원순환", "전기전자제품 자원순환법 · 재활용 용이성 평가", "서로 다른 재질은 쉽게 뜯기게(스냅 · 나사), 한 부품 한 재질, 도장 · 도금 최소"),
    ("RC-02", "자원순환", "자원재활용법 · 분리배출 표시 고시", "포장재(박스 · 완충재 · 비닐)에 분리배출 표시"),
    ("RC-03", "자원순환", "EU WEEE 2012/19/EU · EN 50419 · EU 2023/1542", "수출품은 쓰레기통(X) 표시 · 배터리는 쉽게 뺄 수 있게"),
]

DENSITY = {"ABS": 1.05, "PP": 0.91, "PC": 1.20, "PCT": 1.20, "TRITAN": 1.18, "PA66": 1.14, "POM": 1.41, "PBT": 1.31,
           "STS304": 7.93, "AL": 2.70}
_FILL = ("GF", "CF", "MD", "TD")


def marking_text(material, filler=None, pct=None, blend=None, fr=None):
    """ISO 11469 재질 각인 글자. marking_text("PC", blend="ABS") → '>PC+ABS<' · fr=52 → '-FR(52)'."""
    t = material.upper() + ("+" + blend.upper() if blend else "")
    if filler:
        if filler.upper() not in _FILL:
            raise ValueError(f"충전재 코드는 {_FILL} 중 하나")
        t += f"-{filler.upper()}{int(pct) if pct else ''}"
    if fr is not None:
        t += f"-FR({fr})"
    return f">{t}<"


def needs_marking(mass_g, limit=25.0):
    return mass_g > limit



_NUM = re.compile(r"(Ø|⌀|R)?\s*(\d+(?:\.\d+)?)")


def required_sizes(solid, min_d=0.5):
    """형상에서 도면에 꼭 있어야 할 치수: 전체 크기(x · y · z)와 서로 다른 지름(원통 면)."""
    bb = solid.BoundingBox()
    overall = [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)]
    dias = set()
    for f in solid.Faces():
        if f.geomType() == "CYLINDER":
            try:
                r = f._geomAdaptor().Cylinder().Radius()
            except Exception:
                continue
            if 2 * r >= min_d:
                dias.add(round(2 * r, 2))
    return {"overall": overall, "diameters": sorted(dias)}


def dim_values(texts):
    """도면 치수 글자들 → (지름 값들, 길이 값들). 「바깥 Ø30 ±0.2」 「4-Ø3.2」 「높이 50」 「PCD Ø40」 모두."""
    dia, lin = [], []
    for t in texts:
        t = str(t).replace("±", " ± ")
        t = re.sub(r"±\s*\d+(?:\.\d+)?", "", t)          # 공차 값은 빼고
        t = re.sub(r"\d+\s*[-xX×]\s*(?=[Ø⌀M])", "", t)   # 「4-Ø3」 개수 빼고
        t = re.sub(r"\bM(?=\d)", "Ø", t)                  # 나사 M6 → 지름 6
        t = re.sub(r"(?<![\d.])\b[A-LN-Za-z]{1,2}\d{1,2}\b", "", t)  # 끼워맞춤 H7 · g6 빼고
        for m in _NUM.finditer(t):
            v = float(m.group(2))
            (dia if m.group(1) in ("Ø", "⌀") else lin).append(v)
    return dia, lin


def _has(v, vals, tol):
    return any(abs(v - x) <= tol for x in vals)


def drawing_check(solid, dim_texts, material=None, notes=(), density=None, tol=0.05):
    """도면 검사: DW-01 전체 크기 · DW-02 지름 · DW-03 재질 · DW-04 재질 각인 지시. Issue 목록."""
    req = required_sizes(solid)
    dia, lin = dim_values(dim_texts)
    issues = []
    axes = "가로 세로 높이".split()
    miss = [f"{a} {v:g}" for a, v in zip(axes, req["overall"]) if not _has(v, lin + dia, tol)]
    issues.append(Issue("DW-01", "오류" if miss else "정보",
                        ("전체 크기 누락: " + ", ".join(miss)) if miss else "전체 크기 3방향 있음", miss))
    md = [d for d in req["diameters"] if not _has(d, dia, tol)]
    issues.append(Issue("DW-02", "오류" if md else "정보",
                        ("지름 누락: " + ", ".join(f"Ø{d:g}" for d in md)) if md else f"지름 {len(req['diameters'])}종 모두 있음", md))
    mat = (material or "").strip()
    bad_mat = mat in ("", "미정", "-", "TBD", "tbd", "None")
    issues.append(Issue("DW-03", "오류" if bad_mat else "정보", "재질 표기 없음(표제란)" if bad_mat else f"재질 {mat}", mat))
    key = mat.split()[0].upper() if not bad_mat else ""
    rho = density or DENSITY.get(key)
    if rho and key not in ("STS304", "AL"):
        m = solid.Volume() / 1000.0 * rho
        marked = any(re.search(r">[A-Z0-9+\-()]+<", str(n)) for n in notes)
        if needs_marking(m):
            issues.append(Issue("DW-04", "정보" if marked else "오류",
                                f"질량 {m:.0f}g — 재질 각인 지시 " + ("있음" if marked else f"없음 → 주기에 「재질 각인 {marking_text(key)}」 추가"), m))
    return issues


def check_sheet(sh, solid):
    """휴티아 도면(hutia_drafting.render_sheet 결과)을 바로 검사."""
    meta = getattr(sh, "meta", {}) or {}
    info = meta.get("info") or {}
    notes = [t for t in getattr(sh, "texts", [])] if hasattr(sh, "texts") else []
    notes = [str(getattr(t, "text", t)) for t in notes]
    return drawing_check(solid, meta.get("dims", []), info.get("material"), notes)
