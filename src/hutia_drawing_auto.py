# 휴티아 자동 도면 — 사람 손 없이 공차 · 치수까지 나오는 부품 도면 한 장 (주철민, 카티아 따라잡기)
#   auto_part_sheet(doc, 부품)       정면도 · 평면도 · 단면 A-A · 상세도 B · (기운 면이 있으면) 보조 투상도 C
#                                    + 자동 치수(일반 공차 KS B ISO 2768-m, 끼워맞춤 구멍 H7) + 기하공차(GD&T, 데이텀 A · B)
#                                    + 휴롬 표제란(품번 · 개정 · 작성/검토/승인) + 개정 표 + 주기(노트)
#                                    + 나사 구멍(구멍 피처 params["thread"]="M4" → 「M4×0.7 관통 / 드릴 Ø3.3」 + 나사 그림 3/4 원)
#                                    + 표면 거칠기(일반 Ra 3.2 · 바닥(데이텀 A) · 끼워맞춤 구멍 Ra 1.6)
#   auto_assembly_sheet(doc)         조립도: 평면도(자른 선 A-A) + 정면도 + 단면 A-A(부품마다 빗금 방향 다르게) + 풍선 + 부품 표 + 표제란
#   export_auto(doc, 부품, 경로)      .pdf · .png · .svg · .dxf
# 그리기 · 투영은 김호철 hutia_drawing(Sheet · project_both · features · render)을 그대로 빌려 쓴다(그 파일은 고치지 않음).
import math
import datetime
import cadquery as cq

import hutia_drawing as D
import hutia_model as M

MARGIN = D.MARGIN
TB_W, TB_H = 170.0, 52.0       # 휴롬 표제란
REV_H = 6.0                    # 개정 표 한 줄
GDT_H = 7.0                    # 기하공차 틀 높이
RED, BLUE = "#c0392b", "#1b4f9c"

# ───────── 공차 표 ─────────
# KS B ISO 2768-1 보통급(m) — 길이 치수 허용차(±)
LIN_M = [(0.5, 3, 0.1), (3, 6, 0.1), (6, 30, 0.2), (30, 120, 0.3), (120, 400, 0.5), (400, 1000, 0.8), (1000, 2000, 1.2)]
# KS B ISO 286 기본 공차(µm) IT7 · IT8 — 지름 구간
IT = [(3, 6, 12, 18), (6, 10, 15, 22), (10, 18, 18, 27), (18, 30, 21, 33), (30, 50, 25, 39), (50, 80, 30, 46),
      (80, 120, 35, 54), (120, 180, 40, 63), (180, 250, 46, 72), (250, 315, 52, 81)]
# KS B ISO 2768-2 K 급 — 기하 공차(진직 · 평면도 / 직각도 / 흔들림)
FLAT_K = [(10, 0.05), (30, 0.1), (100, 0.2), (300, 0.4), (1000, 0.6)]
PERP_K = [(100, 0.4), (300, 0.6), (1000, 0.8)]
RUNOUT_K = 0.1


def lin_tol(v):
    """일반 공차(2768-m) ± 값."""
    for a, b, t in LIN_M:
        if a <= v <= b:
            return t
    return 0.1 if v < 0.5 else 2.0


def fit(d, kind="H7"):
    """끼워맞춤 공차(mm): H7 구멍 (+IT7, 0) · h8 축 (0, -IT8)."""
    for a, b, i7, i8 in IT:
        if a < d <= b or (d <= 3 and a == 3):
            if kind == "H7":
                return (i7 / 1000.0, 0.0)
            return (0.0, -i8 / 1000.0)
    return (0.03, 0.0) if kind == "H7" else (0.0, -0.05)


def flat_tol(L):
    for top, t in FLAT_K:
        if L <= top:
            return t
    return FLAT_K[-1][1]


def perp_tol(L):
    for top, t in PERP_K:
        if L <= top:
            return t
    return PERP_K[-1][1]


def _n(v):
    return D._n(v)


def tol_text(v, t=None):
    """「78 ±0.3」 — t 없으면 일반 공차. t 가 (위, 아래) 면 「73 +0.2/0」."""
    if isinstance(t, (tuple, list)):
        f = lambda x: ("+" if x > 0 else "") + (_n(x) if x else "0")
        return f"{_n(v)} {f(t[0])}/{f(t[1])}"
    return f"{_n(v)} ±{_n(lin_tol(v) if t is None else t)}"


# ───────── 3D 주석(FTA) 값 덮어쓰기 — 부품에 part["fta"] 가 있으면 그 공차로 2D 도면을 그린다(hutia_fta) ─────────
FTA_CUR = {}


def use_fta(part):
    """이 부품의 3D 주석 공차를 쓰기 시작(없으면 비움). 돌려줌 = {열쇠: 공차}."""
    global FTA_CUR
    FTA_CUR = {}
    if part and part.get("fta"):
        import hutia_fta as F
        FTA_CUR = F.tols(part)
    return FTA_CUR


def ftt(key, v):
    """치수 글 — 3D 주석에 그 열쇠가 있으면 그 공차, 없으면 일반 공차."""
    return tol_text(v, FTA_CUR.get(key))


def fgv(key, default):
    """기하공차 값 — 3D 주석에 있으면 그 값."""
    return FTA_CUR.get("gdt:" + key, default)


def fit_text(d, kind="H7"):
    up, lo = fit(d, kind)
    f = lambda x: ("+" if x > 0 else "") + (f"{x:.3f}".rstrip("0").rstrip(".") if x else "0")
    return f"Ø{_n(d)} {kind} ({f(up)}/{f(lo)})"


# ───────── 기하공차(GD&T) 기호 · 틀 · 데이텀 ─────────
SYM_NAMES = {"flatness": "평면도", "parallelism": "평행도", "perpendicularity": "직각도", "position": "위치도",
             "concentricity": "동심도", "runout": "원주 흔들림", "circularity": "진원도", "cylindricity": "원통도"}


def _circ(cx, cy, r, n=28):
    return [(cx + r * math.cos(t / n * 2 * math.pi), cy + r * math.sin(t / n * 2 * math.pi)) for t in range(n + 1)]


def gdt_symbol(sh, kind, cx, cy, s=2.4, color="black"):
    """기호를 선으로 그린다(글꼴에 없는 기호도 같은 모양)."""
    L = lambda pts, lw=0.25: sh.line(pts, lw, color=color, layer="DIM")
    if kind == "flatness":
        L([(cx - s, cy - s * 0.45), (cx + s * 0.55, cy - s * 0.45), (cx + s, cy + s * 0.45), (cx - s * 0.55, cy + s * 0.45), (cx - s, cy - s * 0.45)])
    elif kind == "parallelism":
        L([(cx - s * 0.9, cy - s * 0.8), (cx - s * 0.1, cy + s * 0.8)]); L([(cx + s * 0.1, cy - s * 0.8), (cx + s * 0.9, cy + s * 0.8)])
    elif kind == "perpendicularity":
        L([(cx - s, cy - s * 0.8), (cx + s, cy - s * 0.8)]); L([(cx, cy - s * 0.8), (cx, cy + s * 0.9)])
    elif kind == "position":
        L(_circ(cx, cy, s * 0.6)); L([(cx - s, cy), (cx + s, cy)]); L([(cx, cy - s), (cx, cy + s)])
    elif kind == "concentricity":
        L(_circ(cx, cy, s * 0.85)); L(_circ(cx, cy, s * 0.4))
    elif kind == "runout":
        L([(cx - s * 0.7, cy - s * 0.8), (cx + s * 0.6, cy + s * 0.7)])
        sh.fill([(cx + s * 0.85, cy + s * 0.95), (cx + s * 0.15, cy + s * 0.75), (cx + s * 0.65, cy + s * 0.2)], color)
    elif kind == "circularity":
        L(_circ(cx, cy, s * 0.8))
    elif kind == "cylindricity":
        L(_circ(cx, cy, s * 0.6)); L([(cx - s, cy - s * 0.7), (cx - s * 0.1, cy + s)]); L([(cx + s * 0.1, cy - s), (cx + s, cy + s * 0.7)])
    else:
        raise ValueError(f"모르는 기하공차: {kind}")


def gdt_frame(sh, x, y, kind, tol, datums=(), dia=False, color="black"):
    """기하공차 틀(왼쪽 아래 = x, y): [기호 | (Ø)공차 | 데이텀…]. 돌려주는 것: (오른쪽 x, 틀 글)."""
    h = GDT_H
    t = ("Ø" if dia else "") + _n(tol)
    widths = [8.0, max(9.0, 2.1 * len(t) + 3.0)] + [7.0] * len(datums)
    xx = x
    for w in widths:
        sh.rect(xx, y, xx + w, y + h, 0.3, layer="DIM")
        xx += w
    gdt_symbol(sh, kind, x + 4.0, y + h / 2, 2.3, color)
    sh.text(x + 8 + widths[1] / 2, y + 2.0, t, 3.0, "center", color=color, layer="DIM")
    cx = x + widths[0] + widths[1]
    for d in datums:
        sh.text(cx + 3.5, y + 2.0, d, 3.0, "center", color=color, layer="DIM"); cx += 7.0
    return xx, f"{SYM_NAMES[kind]} {t}" + (" | " + " | ".join(datums) if datums else "")


def datum_symbol(sh, foot, letter, direction=(0, -1), length=7.0):
    """데이텀 기호: 면 위 검은 삼각형(foot) → 선 → 네모 안 글자."""
    dx, dy = direction
    px, py = -dy, dx
    tri = [(foot[0] + px * 1.6, foot[1] + py * 1.6), (foot[0] - px * 1.6, foot[1] - py * 1.6), (foot[0] + dx * 2.6, foot[1] + dy * 2.6)]
    sh.fill(tri, "black")
    end = (foot[0] + dx * length, foot[1] + dy * length)
    sh.line([(foot[0] + dx * 2.6, foot[1] + dy * 2.6), end], 0.25, layer="DIM")
    bx, by = end[0] + dx * 3.2, end[1] + dy * 3.2
    sh.rect(bx - 3.2, by - 3.2, bx + 3.2, by + 3.2, 0.3, layer="DIM")
    sh.text(bx, by - 1.3, letter, 3.2, "center", layer="DIM")


def gdt_leader(sh, tip, frame_xy, kind, tol, datums=(), dia=False):
    """틀 + 지시선(틀 왼쪽 가운데 → tip)."""
    x, y = frame_xy
    right, label = gdt_frame(sh, x, y, kind, tol, datums, dia)
    a = (x, y + GDT_H / 2)
    sh.line([a, (a[0] - 3, a[1]), tip], 0.18, color="black", layer="DIM")
    sh.arrow(tip, (a[0] - 3, a[1]), 2.2, "black")
    return label


# ───────── 흰 바탕 글 · 작은 치수 · 빗금 · 표면 거칠기 · 나사 ─────────
def text_w(t, size=3.0):
    """글 폭 어림(mm): 한글은 글자 높이만큼, 나머지는 0.62 배."""
    return sum(size * (1.12 if ord(c) > 0x2E7F else 0.7) for c in str(t))


def boxed_text(sh, x, y, t, size=3.0, ha="left", color=D.GREEN):
    """글 뒤에 흰 바탕을 깔아 빗금 · 선과 겹쳐도 읽히게."""
    w = text_w(t, size); x0 = x - (w if ha == "right" else w / 2 if ha == "center" else 0)
    sh.fill([(x0 - 0.8, y - 0.9), (x0 + w + 0.8, y - 0.9), (x0 + w + 0.8, y + size + 0.5), (x0 - 0.8, y + size + 0.5)], "white", "DIM")
    sh.text(x, y, t, size, ha, "baseline", 0, color, "DIM")


def dim_small(sh, p1, p2, label, out=10.0, color=D.GREEN):
    """좁은 곳 치수: 화살표는 바깥에서 안쪽으로, 치수선은 p1 쪽(부품 밖)으로 out 만큼 빼서 그 끝에 흰 바탕 글."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]; L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    e1 = (p1[0] - ux * out, p1[1] - uy * out); e2 = (p2[0] + ux * 4, p2[1] + uy * 4)
    sh.line([e1, e2], 0.18, color=color, layer="DIM")
    sh.arrow(p1, (p1[0] - ux * 3, p1[1] - uy * 3)); sh.arrow(p2, (p2[0] + ux * 3, p2[1] + uy * 3))
    if abs(ux) >= abs(uy):   # 가로 치수: 글은 바깥 끝 위
        boxed_text(sh, e1[0], e1[1] + 0.8, label, 3.0, "right" if ux > 0 else "left", color)
    else:                    # 세로 치수: 글은 바깥 끝 옆
        boxed_text(sh, e1[0] + 1.2, e1[1] - (3.0 if uy > 0 else -0.6), label, 3.0, "left", color)


def _past_circle(p1, p2, c, R, pad=2.0, least=7.0):
    """p2→p1 방향으로 p1 에서 얼마나 빼야 원(중심 c, 반지름 R) 밖으로 pad 만큼 나가는가(mm). 상세도 치수 글을 원 밖에 두려고."""
    dx, dy = p1[0] - p2[0], p1[1] - p2[1]; L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    fx, fy = p1[0] - c[0], p1[1] - c[1]
    b = fx * ux + fy * uy; cc = fx * fx + fy * fy - (R + pad) ** 2
    disc = b * b - cc
    t = -b + math.sqrt(disc) if disc > 0 else 0.0
    return max(least, t)


def hatch_lines(sh, loops, angle=45.0, gap=2.0, lw=0.13, color="#333333"):
    """빗금을 선으로 직접 긋는다(고리들 안쪽 = 홀짝 규칙). 부품마다 각도 · 간격을 달리할 때 쓴다."""
    a = math.radians(angle); c, s_ = math.cos(a), math.sin(a)
    rot = [[(x * c + y * s_, -x * s_ + y * c) for x, y in l] for l in loops if len(l) >= 3]
    if not rot:
        return 0
    vs = [q[1] for l in rot for q in l]
    n = 0
    v = math.floor(min(vs) / gap) * gap + gap / 2
    while v < max(vs):
        xs = []
        for l in rot:
            for (x0, y0), (x1, y1) in zip(l, l[1:] + l[:1]):
                if (y0 <= v < y1) or (y1 <= v < y0):
                    xs.append(x0 + (v - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for u0, u1 in zip(xs[0::2], xs[1::2]):
            sh.line([(u0 * c - v * s_, u0 * s_ + v * c), (u1 * c - v * s_, u1 * s_ + v * c)], lw, color=color, layer="HATCH"); n += 1
        v += gap
    return n


def roughness_symbol(sh, x, y, ra=None, h=3.2, removal=True, color="black"):
    """면 거칠기 기호(KS B ISO 1302): (x, y) 를 꼭짓점으로 선 √ + 위 가로줄 + Ra 값. 돌려주는 것: 오른쪽 끝 x."""
    t = h / math.tan(math.radians(60))
    left = (x - t, y + h); right = (x + 2 * t, y + 2 * h)
    sh.line([left, (x, y), right], 0.25, color=color, layer="DIM")
    if removal:   # 제거 가공(삼각형 닫기)
        sh.line([left, (x + t, y + h)], 0.25, color=color, layer="DIM")
    end = right[0] + (text_w(f"Ra {_n(ra)}", 2.5) + 1.5 if ra is not None else 0)
    if ra is not None:
        sh.line([right, (end, right[1])], 0.25, color=color, layer="DIM")
        sh.text(right[0] + 0.7, right[1] + 0.6, f"Ra {_n(ra)}", 2.5, "left", "baseline", 0, color, "DIM")
    return end


def roughness_leader(sh, tip, at, ra):
    """지시선 끝 선반 위에 선 거칠기 기호(면에 바로 세울 자리가 없을 때)."""
    right = at[0] >= tip[0]
    sh.line([tip, at], 0.18, color="black", layer="DIM"); sh.arrow(tip, at, 2.2, "black")
    x = at[0] + (4 if right else -4 - 3 * 3.2 / math.tan(math.radians(60)) - text_w(f"Ra {_n(ra)}", 2.5))
    end = roughness_symbol(sh, x + 3.2 / math.tan(math.radians(60)), at[1], ra)
    sh.line([at, (end if right else x, at[1])], 0.18, color="black", layer="DIM")
    return f"Ra {_n(ra)}"


# 미터 보통 나사(KS B 0201): 이름 → (피치, 탭 드릴 지름)
THREADS = {"M2": (0.4, 1.6), "M2.5": (0.45, 2.05), "M3": (0.5, 2.5), "M4": (0.7, 3.3), "M5": (0.8, 4.2), "M6": (1.0, 5.0),
           "M8": (1.25, 6.8), "M10": (1.5, 8.5), "M12": (1.75, 10.2), "M16": (2.0, 14.0), "M20": (2.5, 17.5)}


def thread_spec(name):
    """「M4」 → (호칭 지름 4.0, 피치 0.7, 탭 드릴 3.3). 모르는 이름은 ValueError."""
    k = str(name).strip().upper().split("X")[0].replace(" ", "")
    if k not in THREADS:
        raise ValueError(f"모르는 나사: {name} (쓸 수 있는 것: {', '.join(THREADS)})")
    return float(k[1:]), THREADS[k][0], THREADS[k][1]


def part_threads(part):
    """구멍 피처 중 params["thread"] 가 있는 것: [(나사 이름, 탭 드릴 지름)]. 구멍 지름은 탭 드릴로 둔다(카티아 「나사 구멍」과 같다)."""
    out = []
    for f in part.get("features", []):
        th = (f.get("params") or {}).get("thread")
        if f.get("type") == "hole" and th and not f.get("suppressed"):
            out.append((str(th).upper(), thread_spec(th)[2]))
    return out


# ───────── 휴롬 표제란 · 개정 표 · 주기 ─────────
def hurom_title_block(sh, info):
    """휴롬 표제란(오른쪽 아래, 180×52): 회사 · 도면명 / 품번 · 품명 · 개정 / 재질 · 표면처리 · 무게 / 척도 · 투상 · 단위 · 일반공차 / 작성 · 검토 · 승인."""
    x1, y0 = sh.w - MARGIN, MARGIN
    x0, y1 = x1 - TB_W, y0 + TB_H
    sh.rect(x0, y0, x1, y1, 0.7)
    rows = [y0, y0 + 9, y0 + 18, y0 + 27, y0 + 38, y1]
    for y in rows[1:-1]:
        sh.line([(x0, y), (x1, y)], 0.35, layer="FRAME")

    def cell(cx, ry, label, val, w=None, size=3.0):
        sh.text(cx + 1.4, rows[ry] + 5.9, label, 2.0, color="#666666")
        sh.text(cx + 1.4, rows[ry] + 1.6, val, size)

    def vlines(ry, xs):
        for x in xs:
            sh.line([(x, rows[ry]), (x, rows[ry + 1])], 0.35, layer="FRAME")
    # 맨 위: 회사 로고 · 도면명
    sh.line([(x0 + 44, rows[4]), (x0 + 44, y1)], 0.35, layer="FRAME")
    sh.text(x0 + 22, rows[4] + 4.2, "HUROM", 6.0, "center", color="#7a1d1d")
    sh.text(x0 + 22, rows[4] + 1.2, "휴롬", 2.4, "center", color="#7a1d1d")
    sh.text(x0 + 47, rows[4] + 8.2, "도면명", 2.0, color="#666666")
    sh.text(x0 + 47, rows[4] + 2.4, info["title"], 4.4)
    # 품번 · 품명 · 개정
    vlines(3, [x0 + 60, x0 + 140]); cell(x0, 3, "품번", info["pn"], size=3.4); cell(x0 + 60, 3, "품명", info["part"], size=3.4)
    cell(x0 + 140, 3, "개정", info["rev"], size=3.4)
    # 재질 · 표면처리 · 무게
    vlines(2, [x0 + 60, x0 + 115]); cell(x0, 2, "재질", info["material"]); cell(x0 + 60, 2, "표면처리", info["finish"])
    cell(x0 + 115, 2, "무게", info["mass"])
    # 척도 · 투상 · 단위 · 일반 공차
    vlines(1, [x0 + 30, x0 + 60, x0 + 85]); cell(x0, 1, "척도", info["scale"]); cell(x0 + 30, 1, "투상", "3각법")
    cell(x0 + 60, 1, "단위", "mm"); cell(x0 + 85, 1, "일반 공차", "KS B ISO 2768-mK")
    # 작성 · 검토 · 승인
    vlines(0, [x0 + 57, x0 + 114])
    for k, (lab, key) in enumerate((("작성", "author"), ("검토", "checker"), ("승인", "approver"))):
        who, day = info.get(key) or ("", "")
        cell(x0 + 57 * k, 0, lab, f"{who}  {day}".strip() or "—")
    if info.get("unapproved"):   # PLM 승인 전 도면 — 도면명 칸 오른쪽에 붉은 도장
        RED = "#c0161b"
        bx0, bx1, by0, by1 = x1 - 34, x1 - 3, rows[4] + 2.0, y1 - 2.0
        sh.line([(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1), (bx0, by0)], 0.5, color=RED, layer="FRAME")
        sh.text((bx0 + bx1) / 2, by0 + 4.2, "미승인", 4.6, "center", color=RED)
        sh.text((bx0 + bx1) / 2, by0 + 1.0, f"개정 {info.get('rev', '')} · {info.get('state', '작성')}", 2.0, "center", color=RED)
    # 3각법 기호(투상 칸 오른쪽)
    sx, sy = x0 + 50, rows[1] + 4.0
    sh.line([(sx, sy - 1.5), (sx, sy + 1.5), (sx + 3.5, sy + 2.2), (sx + 3.5, sy - 2.2), (sx, sy - 1.5)], 0.2, layer="FRAME")
    for r in (2.2, 1.4):
        sh.line(_circ(sx + 7.5, sy, r, 20), 0.2, layer="FRAME")
    return y1


def revision_table(sh, revs, y0):
    """개정 표(표제란 바로 위): 판 · 날짜 · 내용 · 작성. 아래에서 위로."""
    x1 = sh.w - MARGIN; x0 = x1 - TB_W
    widths = [14, 26, 100, 30]
    rows = [["판", "날짜", "개정 내용", "작성"]] + [[r.get("rev", ""), r.get("date", ""), r.get("what", ""), r.get("by", "")] for r in revs]
    for i, vals in enumerate(reversed(rows)):
        yy = y0 + i * REV_H
        sh.rect(x0, yy, x1, yy + REV_H, 0.3)
        x = x0
        for w, v in zip(widths, vals):
            sh.line([(x, yy), (x, yy + REV_H)], 0.3, layer="FRAME")
            sh.text(x + 1.2, yy + 1.7, str(v)[:60], 2.6)
            x += w
    return y0 + len(rows) * REV_H


def mass_g(solid, material):
    """무게(g) — 밀도는 hutia_plm.rho(해석 재질 표와 같은 값, 모르는 재질은 ValueError)."""
    import hutia_plm as P
    return solid.val().Volume() / 1000.0 * P.rho(material)


def plm_bom_rows(doc, built=None):
    """부품 표 줄 = hutia_plm.bom 의 줄(문서 줄 0 레벨은 빼고 엑셀 「BOM」 시트와 같은 차례). 부품 줄에만 번호 1, 2 …(풍선 번호),
    세트 줄은 번호 없이. 줄 = {"no", "level", "pn", "rev", "name", "material", "qty", "unit_g", "mass_g"(= 무게 합), "parts": [부품 이름…]}."""
    import hutia_plm as P
    allr = P.bom(doc, built)
    names = {q["name"] for q in doc["parts"]}
    rows, k = [], 0
    for r in allr[1:]:
        is_set = r["level"] == 1 and str(r.get("note", "")).startswith("세트")
        parts = [] if is_set else [n for n in str(r["name"]).split(", ") if n in names]
        if not is_set:
            k += 1
        rows.append({"no": "" if is_set else k, "level": r["level"], "pn": r.get("pn") or "-", "rev": r.get("rev", "A"),
                     "name": r["name"], "material": r.get("material") or "—", "qty": r["qty"], "unit_g": r.get("unit_g"),
                     "mass_g": r.get("total_g"), "parts": parts, "set": is_set})
    return rows, allr[0]


def bom_table(sh, rows, y0):
    """부품 표(BOM 표): 번호 · 품번 · 품명 · 재질 · 수량 · 무게. 아래에서 위로(KS: 1 번이 아래). 세트 아래 부품은 품명을 들여 쓴다."""
    x1 = sh.w - MARGIN; x0 = x1 - TB_W
    widths = [11, 30, 45, 42, 14, 28]
    heads = ["번호", "품번", "품명", "재질", "수량", "무게(g)"]
    allr = [[str(r["no"]), r.get("pn", "-"), str(r["name"]), r["material"], str(r["qty"]),
             "-" if r.get("mass_g") is None else _n(r["mass_g"])] for r in rows] + [heads]
    rh = 6.5
    for i, vals in enumerate(allr):
        yy = y0 + i * rh
        sh.rect(x0, yy, x1, yy + rh, 0.3)
        x = x0
        sub = i < len(rows) and rows[i].get("level", 1) > 1   # 세트 아래 부품은 품명을 안쪽으로
        for ci, (w, v) in enumerate(zip(widths, vals)):
            sh.line([(x, yy), (x, yy + rh)], 0.3, layer="FRAME")
            sh.text(x + 1.2 + (3.0 if sub and ci == 2 else 0.0), yy + 1.9, str(v)[:24], 2.7)
            x += w
    return y0 + len(allr) * rh


def notes_block(sh, lines, x, y):
    sh.text(x, y, "주기", 3.5)
    for i, s in enumerate(lines):
        sh.text(x, y - 5.5 * (i + 1), f"{i + 1}. {s}", 2.8)
    return y - 5.5 * (len(lines) + 1)


# ───────── 형상 도우미 ─────────
def _cut_loops(shape, cy):
    """y = cy 평면에 놓인 잘린 면(법선 -Y)의 고리들(실물 x · z). hutia_drawing._section 의 고리 잇기와 같은 셈."""
    loops = []
    for f in shape.Faces():
        if f.geomType() != "PLANE":
            continue
        c = f.Center(); n = f.normalAt(c)
        if abs(c.y - cy) < 1e-4 and n.y < -0.999:
            for w in [f.outerWire()] + list(f.innerWires()):
                pts = []
                for e in w.Edges():
                    k = 1 if e.geomType() == "LINE" else 24
                    seg = [(q.x, q.z) for q in (e.positionAt(i / k) for i in range(k + 1))]
                    if pts and math.dist(pts[-1], seg[-1]) < math.dist(pts[-1], seg[0]):
                        seg.reverse()
                    pts += seg
                loops.append(pts)
    return loops


def _pcd(pts):
    """구멍 중심들이 한 원 위에 있으면 (cx, cy, 지름), 아니면 None."""
    if len(pts) < 3:
        return None
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    rs = [math.hypot(p[0] - cx, p[1] - cy) for p in pts]
    if max(rs) - min(rs) < 1e-3 and rs[0] > 1e-3:
        return (cx, cy, 2 * rs[0])
    return None


def aux_face(solid):
    """축에 나란하지 않은(기운) 평면 중 가장 큰 것: (면 중심, 바깥 법선) — 없으면 None."""
    best = None
    faces = [f for f in solid.val().Faces() if f.geomType() == "PLANE"]
    areas = [f.Area() for f in faces]
    for f, a in zip(faces, areas):
        c = f.Center(); n = f.normalAt(c)
        if max(abs(n.x), abs(n.y), abs(n.z)) > 0.999:
            continue
        if sum(1 for q in areas if abs(q - a) <= 0.005 * a) >= 3:   # 배열(리브 옆면 등) 조각 — 보조 투상할 면이 아니다
            continue
        if best is None or f.Area() > best[0]:
            best = (f.Area(), (c.x, c.y, c.z), (n.x, n.y, n.z))
    return None if best is None else (best[1], best[2])


def _flow_day(plm, what):
    """승인 흐름 기록(plm["flow"])에서 그 일(검토 완료 · 승인 …)의 마지막 날짜."""
    for e in reversed(plm.get("flow") or []):
        if str(e.get("what", "")).startswith(what):
            return str(e.get("t", ""))[:10]
    return ""


AUTO = "휴티아 자동"   # PLM 에 작성자가 없을 때 표제란 · 개정 표 작성 칸


def plm_revs(doc, part, plm, today=None):
    """개정 표 줄 — hutia_plm 변경 기록(kind 「개정」)에서. 승인된 개정은 「· 승인 누구」를 붙인다."""
    today = today or datetime.date.today().isoformat()
    log = [e for e in doc.get("plm_log", []) if e.get("part") == part["name"]]
    revl = [e for e in log if e.get("kind") == "개정" and e.get("new")]
    first = (revl[0].get("old") if revl else plm.get("rev")) or "A"
    rows = [{"rev": first, "date": str(log[0]["t"])[:10] if log else today, "what": "최초 작성", "by": (log[0].get("by") if log else "") or AUTO}]
    for e in revl:
        what = str(e.get("what") or "개정")
        rows.append({"rev": e["new"], "date": str(e.get("t", ""))[:10], "what": what, "by": e.get("by") or AUTO})
    rel = plm.get("released") or {}
    for r in rows:
        if r["rev"] in rel:
            r["what"] += f" · 승인 {rel[r['rev']].get('by', '')}".rstrip()
    return rows


def _info(doc, part, scale, mass_g, extra=None):
    """표제란 · 개정 표 내용. PLM 기록(part["plm"]: 품번 · 개정 · 상태)이 있으면 그것으로 — 없으면 예전처럼 「HT-이름」 · A."""
    plm = part.get("plm") or {}
    today = datetime.date.today().isoformat()
    has = bool(plm.get("pn"))
    info = {"title": f"{part['name']} 부품도", "pn": plm.get("pn") or f"HT-{part['name']}", "part": part["name"],
            "rev": plm.get("rev") or "A", "material": part.get("material") or "미정", "finish": "—",
            "mass": f"{mass_g:.1f} g" if mass_g is not None else "—", "scale": D.scale_label(scale), "author": ("휴티아 자동", today),
            "checker": None, "approver": None,
            "revs": [{"rev": plm.get("rev") or "A", "date": today, "what": "최초 작성(자동 도면)", "by": AUTO}]}
    if has:
        st = plm.get("state", "작성")
        info["state"] = st
        info["unapproved"] = st != "승인"
        info["revs"] = plm_revs(doc, part, plm, today)
        cur = next((r for r in reversed(info["revs"]) if r["rev"] == info["rev"]), info["revs"][-1])
        info["author"] = (cur["by"], cur["date"])   # 표제란 작성 = 개정 표의 지금 판 작성자(PLM)
        if plm.get("reviewed_by"):
            info["checker"] = (plm["reviewed_by"], _flow_day(plm, "검토 완료"))
        rel = (plm.get("released") or {}).get(info["rev"])
        if st == "승인" and rel:
            info["approver"] = (rel.get("by", ""), str(rel.get("t", ""))[:10])
    info.update(extra or {})
    return info


# ───────── 부품 도면 ─────────
def _best_section(solid, want_t=None):
    """단면 A-A 자를 각도 고르기 — 돌림 부품은 리브 · 구멍을 피해 벽 두께가 제대로 보이는 각도(0 · 11.25 · 15 · 22.5 · 30 · 45°)."""
    bb = solid.val().BoundingBox()
    best = None
    for th in (0.0, 22.5, 15.0, 11.25, 30.0, 45.0, 7.5):
        rs = solid.rotate((0, 0, 0), (0, 0, 1), -th) if th else solid
        try:
            half, loops, cy = D._section(rs)
        except Exception:
            continue
        thk = D.thickness(loops, bb) if loops else {}
        t = (thk["wall"][1] - thk["wall"][0]) if "wall" in thk else None
        cand = (th, rs, half, loops, cy, thk)
        if want_t is None or (t is not None and abs(t - want_t) < 0.05):
            return cand
        if best is None or (t is not None and (best[5].get("wall") is None or t < best[5]["wall"][1] - best[5]["wall"][0])):
            best = cand
    if best is None:
        raise RuntimeError("단면을 만들지 못했습니다")
    return best


# ───────── 뷰 이름 빈 곳 찾기 — 치수 · 공차 틀 · 데이텀이 다 놓인 뒤 이름이 겹치면 한 칸씩 비켜 둔다 ─────────
def text_box(it):
    """sh.items 의 ("text", x, y, s, size, ha, va, rot, …) → 대략 글 상자 (x0, y0, x1, y1). 한글 한 자 ≈ 0.95 h, 영숫자 ≈ 0.6 h."""
    _, x, y, s, h, ha, va = it[:7]
    w = sum(0.95 * h if ord(c) > 0x2E7F else 0.6 * h for c in str(s))
    x0 = x - w / 2 if ha == "center" else (x - w if ha == "right" else x)
    y0 = y - h / 2 if va == "center" else (y - h if va == "top" else y - 0.25 * h)
    return (x0, y0, x0 + w, y0 + 1.25 * h)


def _seg_hits(a, b, r):
    """선분 a-b 가 상자 r 에 닿는가(리앙-바스키 자르기)."""
    x0, y0, x1, y1 = r
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return True


def _box_hits(sh, r, skip):
    for i, it in enumerate(sh.items):
        if i in skip:
            continue
        k = it[0]
        if k == "text":
            q = text_box(it)
            if q[0] < r[2] and r[0] < q[2] and q[1] < r[3] and r[1] < q[3]:
                return True
        elif k in ("line", "fill"):
            pts = it[1]
            if k == "fill":
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                if min(xs) < r[2] and r[0] < max(xs) and min(ys) < r[3] and r[1] < max(ys):
                    return True
            elif any(_seg_hits(pts[j], pts[j + 1], r) for j in range(len(pts) - 1)):
                return True
    return False


def settle_labels(sh, idxs, step=1.5, tries=30, pad=0.8):
    """sh.items 의 글(번호 idxs: {번호: 뷰 바깥 방향 -1 아래 | +1 위})을 다른 것과 안 겹치는 가장 가까운 자리로 옮긴다(위아래 번갈아).
    돌려줌 = {번호: 옮긴 mm}. 끝까지 자리가 없으면 그대로 둔다."""
    moved = {}
    skip = set(idxs)
    for i, sgn in idxs.items():
        it = list(sh.items[i])
        for dy in [0.0] + [d for n in range(1, tries + 1) for d in (-sgn * step * n, sgn * step * n)]:   # 가까운 곳부터, 같으면 제 뷰 쪽 먼저
            x0, y0, x1, y1 = text_box(tuple(it[:2]) + (it[2] + dy,) + tuple(it[3:]))
            if not _box_hits(sh, (x0 - pad, y0 - pad, x1 + pad, y1 + pad), skip - {i} | {i}):
                it[2] += dy; sh.items[i] = tuple(it); moved[i] = dy
                skip.discard(i)   # 자리 잡은 이름은 다음 이름이 피해야 할 것
                break
    return moved


def outer_only(solid, outer, cx, cy):
    """features() 의 「바깥」 중 진짜 겉면만 — 원뿔(모따기)은 구멍 안쪽 것도 바깥으로 잡혀서, 반지름 조금 밖이 비었는지로 거른다."""
    v = solid.val(); keep = []
    for d, z0, z1 in outer:
        zm = (z0 + z1) / 2
        if not any(v.isInside(cq.Vector(cx + (d / 2 + 0.05) * math.cos(a), cy + (d / 2 + 0.05) * math.sin(a), zm)) for a in (0.3, 2.4, 4.5)):
            keep.append((d, z0, z1))
    return keep


def turned_steps(ft, d_out, bb, most=6, least_len=1.5):
    """회전체 바깥 단(지름 · 그 단의 가운데 높이 · 글): 가장 큰 지름(따로 잼)과 짧은 조각은 빼고, 지름이 같은 단은 하나만, 긴 단부터 most 개."""
    seen, out = [], []
    for d, z0, z1 in sorted(ft["outer"], key=lambda o: -(o[2] - o[1])):
        if z1 - z0 < least_len or abs(d - d_out) < 0.02 or any(abs(d - q) < 0.02 for q in seen):
            continue
        seen.append(d); out.append((d, (z0 + z1) / 2, "Ø" + tol_text(d)))
        if len(out) >= most:
            break
    return sorted(out, key=lambda o: o[1])


def step_heights(ft, bb, most=5, least=1.0):
    """바닥에서 잰 단 경계 높이(바깥 원통의 위 · 아래 끝) — 맨 위 · 맨 아래와 서로 least 안쪽은 빼고, 고르게 most 개."""
    zs = sorted({round(z, 2) for _, z0, z1 in ft["outer"] for z in (z0, z1)})
    zs = [z for z in zs if bb.zmin + least < z < bb.zmax - least]
    keep = []
    for z in zs:
        if not keep or z - keep[-1] >= least:
            keep.append(z)
    if len(keep) > most:
        keep = [keep[round(i * (len(keep) - 1) / (most - 1))] for i in range(most)]
    return keep


SCALES_AUTO = [5.0, 3.0, 2.0, 1.0, 0.5, 0.2, 0.1, 0.05]   # 3:1 더함(작은 부품이 종이를 덜 비우게)


def pick_scale(need_w, need_h, avail_w, avail_h):
    for s in SCALES_AUTO:
        if need_w * s <= avail_w and need_h * s <= avail_h:
            return s
    return SCALES_AUTO[-1]


def _hole_end(v, x, y, r, z, toward):
    """구멍 끝 높이를 0.005 mm 까지 — 벽 바로 밖(r+0.08)이 살인 구간의 끝을 둘로 나눠 찾는다. toward=-1 아래 끝, +1 위 끝."""
    ring = lambda rr, zz: any(v.isInside(cq.Vector(x + rr * math.cos(a), y + rr * math.sin(a), zz)) for a in (0.4, 2.5, 4.6))
    wall = lambda zz: ring(r + 0.08, zz) and not ring(r - 0.08, zz)   # 이 지름의 벽이 있는 높이(더 좁은 단 · 바닥이면 r-0.08 이 살)
    a_in = z - toward * 0.6   # 구멍 안쪽(벽이 있는) 끝
    if not wall(a_in):
        return z
    inner, outer = a_in, z + toward * 0.6
    if wall(outer):
        return z
    for _ in range(18):
        m = (inner + outer) / 2
        if wall(m):
            inner = m
        else:
            outer = m
    return round((inner + outer) / 2, 2)


def hole_entries(solid, groups):
    """구멍 묶음 → [(지름, 자리들, z0, z1, 단 구멍 목록 또는 None)]. 끝 높이를 다시 재고, 같은 축에 선 한 자리 구멍들은 하나로 묶는다."""
    v = solid.val()
    gs = []
    for dia, pts, z0, z1 in groups:
        x, y = pts[0]
        gs.append([dia, pts, _hole_end(v, x, y, dia / 2, z0, -1), _hole_end(v, x, y, dia / 2, z1, 1)])
    out, used = [], set()
    for i, g in enumerate(gs):
        if i in used:
            continue
        same = [j for j, h in enumerate(gs) if j not in used and len(h[1]) == 1 and len(g[1]) == 1
                and abs(h[1][0][0] - g[1][0][0]) < 1e-3 and abs(h[1][0][1] - g[1][0][1]) < 1e-3]
        if len(same) > 1:
            st = sorted((gs[j] for j in same), key=lambda h: h[2])
            used.update(same)
            big = max(st, key=lambda h: h[0])
            out.append((big[0], big[1], st[0][2], st[-1][3], st))
        else:
            used.add(i); out.append(tuple(g) + (None,))
    return out


def stack_label(v, st, center):
    """단 구멍 한 줄: 큰 지름부터 「ØD 깊이 L(아래|위)」, 전체가 뚫렸으면 가장 작은 구멍은 「관통」."""
    x, y = st[0][1][0]
    zlo, zhi = st[0][2], st[-1][3]
    thru = not v.isInside(cq.Vector(x, y, zlo - 0.05)) and not v.isInside(cq.Vector(x, y, zhi + 0.05))
    small = min(st, key=lambda h: h[0])
    parts = []
    for dia, _, z0, z1 in sorted(st, key=lambda h: -h[0]):
        body = (f"Ø{_n(dia)}H7" if center else "Ø" + _n(dia))
        if thru and dia == small[0]:
            parts.append(body + " 관통")
        else:
            side = "아래" if abs(z0 - zlo) < 0.05 else ("위" if abs(z1 - zhi) < 0.05 else "")
            parts.append(f"{body} 깊이 {_n(round(z1 - z0, 1))}" + (f"({side})" if side else ""))
    return " / ".join(parts)


def text_rbox(it):
    """회전(0 · ±90°)까지 따진 글 상자 — 그리기는 rotation_mode="anchor"(맞춘 뒤 닻을 두고 돌림)."""
    x0, y0, x1, y1 = text_box(it)
    rot = (it[7] if len(it) > 7 else 0) or 0
    x, y = it[1], it[2]
    if abs(rot - 90) < 1:
        return (x - (y1 - y), y + (x0 - x), x - (y0 - y), y + (x1 - x))
    if abs(rot + 90) < 1 or abs(rot - 270) < 1:
        return (x + (y0 - y), y - (x1 - x), x + (y1 - y), y - (x0 - x))
    return (x0, y0, x1, y1)


def _hits(sh, r, skip):
    """상자 r 에 닿는 것(글 · 선 · 채움) 번호들."""
    out = []
    for i, it in enumerate(sh.items):
        if i in skip:
            continue
        k = it[0]
        if k == "text":
            q = text_rbox(it)
            if q[0] < r[2] and r[0] < q[2] and q[1] < r[3] and r[1] < q[3]:
                out.append(i)
        elif k == "fill":
            xs = [p[0] for p in it[1]]; ys = [p[1] for p in it[1]]
            if min(xs) < r[2] and r[0] < max(xs) and min(ys) < r[3] and r[1] < max(ys):
                out.append(i)
        elif k == "line":
            pts = it[1]
            if any(_seg_hits(pts[j], pts[j + 1], r) for j in range(len(pts) - 1)):
                out.append(i)
    return out


def overlaps(sh, x_max=None, pad=-0.3):
    """도면 칸(x < x_max) 글 가운데 다른 글 · 선 · 채움에 닿는 글 번호들. 글 상자는 어림값이라 안쪽 0.3 mm 만 본다(pad<0) —
    기하공차 틀 · 제 치수선처럼 글을 감싸거나 바로 밑에 붙은 선은 겹침이 아니다."""
    bad = []
    for i, it in enumerate(sh.items):
        if it[0] != "text" or (x_max is not None and it[1] > x_max):
            continue
        b = text_rbox(it)
        if _hits(sh, (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad), {i}):
            bad.append(i)
    return bad


def declutter(sh, x_max=None, step=0.8, most=40, pad=-0.3):
    """겹친 글을 제 글줄 방향(치수 글은 치수선을 따라)으로, 안 되면 줄과 직각으로 조금씩 옮겨 빈 곳을 찾는다.
    돌려줌 = ({번호: (dx, dy)}, 끝내 못 비킨 글 [(번호, 글)])."""
    moved = {}
    for _ in range(3):
        bad = overlaps(sh, x_max, pad)
        if not bad:
            break
        for i in bad:
            it = list(sh.items[i])
            rot = math.radians((it[7] if len(it) > 7 else 0) or 0)
            u = (math.cos(rot), math.sin(rot)); n = (-u[1], u[0])
            cands = [(u[0] * step * k * sg, u[1] * step * k * sg) for k in range(1, most + 1) for sg in (1, -1)]
            cands += [(u[0] * step * k * sg + n[0] * step * m, u[1] * step * k * sg + n[1] * step * m)
                      for m in (1, 2, 3, -1, -2, 4, 6, 8, -3, -4, -6) for k in range(0, most + 1) for sg in (1, -1)]
            for dx, dy in cands:
                q = tuple(it[:1]) + (it[1] + dx, it[2] + dy) + tuple(it[3:])
                b = text_rbox(q)
                if not _hits(sh, (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad), {i}):
                    sh.items[i] = q; moved[i] = (round(dx, 2), round(dy, 2)); break
    left = [(i, sh.items[i][3]) for i in overlaps(sh, x_max, pad)]
    return moved, left


def auto_part_sheet(doc, part, size="A3", info=None, bom=False):
    """부품 하나의 도면 한 장 — 사람 손 없이 치수 · 공차 · 기하공차까지. part = 이름 · 번호 · 부품 dict.
    sheet.meta = {"scale", "dims": [글…], "gdt": [글…], "datums", "views", "detail_scale", "aux", "section_angle"}"""
    if isinstance(part, int):
        part = doc["parts"][part]
    elif isinstance(part, str):
        part = next(p for p in doc["parts"] if p["name"] == part)
    env, perrs = M.eval_params(doc)
    solid, errs, _ = M.rebuild(part, env=env)
    part.pop("_ctx", None)
    use_fta(part)   # 3D 주석(FTA)이 있으면 그 공차로
    if solid is None:
        raise ValueError(f"{part['name']} 을 만들지 못했습니다: {next(iter(errs.values()), '')}")
    sh = D.Sheet(size); W, H = sh.w, sh.h
    sh.rect(MARGIN, MARGIN, W - MARGIN, H - MARGIN, 0.7)
    dims, gdts, rough = [], [], []
    s3 = solid.val().wrapped
    poly = D.needs_poly(s3)
    bb = solid.val().BoundingBox()
    cx3 = bb.center.x
    ft = D.features(solid)
    axisym = bool(ft["outer"]) and abs(bb.xlen - bb.ylen) < 1e-3 * max(bb.xlen, 1)
    d_out = max(ft["outer"], key=lambda o: o[0])[0] if axisym else None
    groups = D._group_holes(ft["holes"])
    bore = None   # 컵 속(가운데 큰 원통) — 구멍이 아니라 안지름
    if axisym:
        for g in groups:
            if len(g[1]) == 1 and abs(g[1][0][0] - cx3) < 1e-3 and abs(g[1][0][1] - bb.center.y) < 1e-3 and g[0] >= 0.5 * d_out:
                bore = g[0]; groups.remove(g); break
    want_t = (d_out - bore) / 2 if bore else None
    sec_ang, rs, half, loops, cy, thk = _best_section(solid, want_t)
    vf, hf = D.project_both(s3, *D.VIEW_DIRS["정면도"], poly)
    vt, ht = D.project_both(s3, *D.VIEW_DIRS["평면도"], poly)
    vs = D.project_both(half.val().wrapped, *D.VIEW_DIRS["정면도"], poly)[0]
    b = {"정면도": D._bounds(vf), "평면도": D._bounds(vt), "단면 A-A": D._bounds(vs)}
    fw, fh = b["정면도"][2] - b["정면도"][0], b["정면도"][3] - b["정면도"][1]
    th_ = b["평면도"][3] - b["평면도"][1]
    RX = W - MARGIN - TB_W - 4        # 오른쪽 칸(주기 · 상세도 · 표제란) 왼쪽 끝
    LX = MARGIN + 16
    gap_x, gap_y = 30.0, 50.0
    y0 = MARGIN + 34
    avail_w = RX - LX - gap_x - 20
    avail_h = H - MARGIN - 12 - y0 - gap_y
    s = pick_scale(2 * fw, fh + th_, avail_w, avail_h)
    x0 = LX + max(0.0, (avail_w - 2 * fw * s) / 2)
    org = {"정면도": (x0, y0), "평면도": (x0, y0 + fh * s + gap_y), "단면 A-A": (x0 + fw * s + gap_x, y0)}

    def P(view, x, y):
        ox, oy = org[view]
        return (ox + (x - b[view][0]) * s, oy + (y - b[view][1]) * s)

    for k, (vis, hid) in (("정면도", (vf, hf)), ("평면도", (vt, ht)), ("단면 A-A", (vs, []))):
        for l in vis:   # 단면도의 뒤쪽(잘리지 않은) 선은 가늘게 — 잘린 면 테두리만 아래에서 굵게
            sh.line([P(k, x, y) for x, y in l], 0.18 if k == "단면 A-A" else 0.5, color="#555555" if k == "단면 A-A" else "black")
        for l in hid:
            sh.line([P(k, x, y) for x, y in l], 0.25, "--", "#555555", "HIDDEN")
    if loops:
        sh.hatch([[P("단면 A-A", x, y) for x, y in l] for l in loops])
        for l in loops:
            sh.line([P("단면 A-A", x, y) for x, y in l + l[:1]], 0.6)
    LBL = {}   # 뷰 이름 글 번호 → 비킬 방향(맨 끝에 settle_labels)
    for k in ("정면도", "단면 A-A"):
        X0, Y0, X1, _ = b[k]
        LBL[len(sh.items)] = -1
        sh.text((P(k, X0, Y0)[0] + P(k, X1, Y0)[0]) / 2, P(k, X0, Y0)[1] - 27, k, D.TXT, "center")
    T0, U0, T1, U1 = b["평면도"]
    LBL[len(sh.items)] = 1
    sh.text((P("평면도", T0, U1)[0] + P("평면도", T1, U1)[0]) / 2, P("평면도", T0, U1)[1] + 7, "평면도", D.TXT, "center")
    if axisym or ft["holes"]:   # 중심선
        for k in ("정면도", "단면 A-A"):
            sh.line([P(k, cx3, b[k][1] - 4 / s), P(k, cx3, b[k][3] + 4 / s)], 0.18, "-.", RED, "CENTER")
        c = P("평면도", bb.center.x, bb.center.y); r = max(bb.xlen, bb.ylen) / 2 * s + 4
        sh.line([(c[0] - r, c[1]), (c[0] + r, c[1])], 0.18, "-.", RED, "CENTER")
        sh.line([(c[0], c[1] - r), (c[0], c[1] + r)], 0.18, "-.", RED, "CENTER")
    # 평면도에 자른 선 A-A(고른 각도로) + 보는 방향 화살표
    c = P("평면도", bb.center.x, bb.center.y); R = (max(bb.xlen, bb.ylen) / 2 * s + 8) if axisym else (bb.xlen / 2 * s + 6)
    u = (math.cos(math.radians(sec_ang)), math.sin(math.radians(sec_ang))); v = (-u[1], u[0])
    e0 = (c[0] - u[0] * R, c[1] - u[1] * R); e1 = (c[0] + u[0] * R, c[1] + u[1] * R)
    sh.line([e0, e1], 0.25, "-.", RED, "CENTER")
    for e, sg in ((e0, -1), (e1, 1)):
        sh.line([(e[0] - u[0] * 3 * sg, e[1] - u[1] * 3 * sg), e], 0.6, layer="CENTER")
        q = (e[0] + v[0] * 5, e[1] + v[1] * 5)
        sh.line([e, q], 0.35, layer="CENTER"); sh.arrow(q, e, 2.4, "black")
        sh.text(e[0] + u[0] * 2 * sg, e[1] + u[1] * 2 * sg - 1.5, "A", 4.0, "left" if sg > 0 else "right")

    # ── 치수(일반 공차 ±) ──
    X0, Y0, X1, Y1 = b["정면도"]
    sh.dim(P("정면도", X1, Y0), P("정면도", X1, Y1), (10, 0), ftt("height", bb.zlen)); dims.append("높이 " + ftt("height", bb.zlen))
    if axisym:
        sh.dim(P("정면도", cx3 - d_out / 2, Y1), P("정면도", cx3 + d_out / 2, Y1), (0, 8), "Ø" + ftt("outer_d", d_out))
        dims.append("바깥 Ø" + ftt("outer_d", d_out))
    else:
        sh.dim(P("정면도", X0, Y1), P("정면도", X1, Y1), (0, 8), tol_text(bb.xlen)); dims.append("가로 " + tol_text(bb.xlen))
        sh.dim(P("평면도", T0, U1), P("평면도", T0, U0), (-16, 0), tol_text(bb.ylen)); dims.append("세로 " + tol_text(bb.ylen))
    if axisym:   # 축 · 회전체: 단마다 지름(그 높이에서 가로로) + 바닥 기준 단 높이(왼쪽에 겹쳐 쌓기)
        ft = dict(ft, outer=outer_only(solid, ft["outer"], cx3, bb.center.y))
        for d, zt, lbl in turned_steps(ft, d_out, bb):
            sh.dim(P("정면도", cx3 - d / 2, zt), P("정면도", cx3 + d / 2, zt), (0, 0), lbl); dims.append("단 " + lbl)
        for i, zz in enumerate(step_heights(ft, bb)):
            sh.dim(P("정면도", X0, bb.zmin), P("정면도", X0, zz), (-9 - 7 * i, 0), tol_text(zz - bb.zmin)); dims.append("단 높이 " + tol_text(zz - bb.zmin))
    SX0, SY0, SX1, SY1 = b["단면 A-A"]
    if bore:
        sh.dim(P("단면 A-A", cx3 - bore / 2, SY1), P("단면 A-A", cx3 + bore / 2, SY1), (0, 8), "Ø" + ftt("bore_d", bore))
        dims.append("안지름 Ø" + ftt("bore_d", bore))
    corner = None
    if "bottom" in thk:
        bx, bz0, bz1 = thk["bottom"]
        depth = bb.zmax - bz1
        sh.dim(P("단면 A-A", SX1, bz1), P("단면 A-A", SX1, bb.zmax), (10, 0), ftt("depth", depth)); dims.append("속 깊이 " + ftt("depth", depth))
    if "wall" in thk:
        wx0, wx1, wz = thk["wall"]
        t = want_t or (wx1 - wx0)
        left = (wx0 + wx1) / 2 < cx3
        tip = P("단면 A-A", (wx0 + wx1) / 2, wz)
        at_y = P("단면 A-A", cx3, bb.zmax - 0.07 * bb.zlen)[1] if bore else tip[1] + 10   # 컵이면 속 위쪽 빈 곳에 글자
        sh.leader(tip, (tip[0] + (12 if left else -12), at_y), "벽 t" + ftt("wall", t)); dims.append("벽 t" + ftt("wall", t))
        if "bottom" in thk:
            corner = ((wx1 if left else wx0), thk["bottom"][2], left)
    if "bottom" in thk:
        bx, bz0, bz1 = thk["bottom"]
        tip = P("단면 A-A", bx, (bz0 + bz1) / 2)
        sh.leader(tip, (tip[0] + 14, tip[1] - 15), "바닥 t" + ftt("floor", bz1 - bz0)); dims.append("바닥 t" + ftt("floor", bz1 - bz0))
    # 평면도: 구멍(가운데 축 구멍은 끼워맞춤 H7 · 나머지 일반 공차) · PCD
    hole_frames = []
    threads = part_threads(part)
    thread_lbl = []
    entries = hole_entries(solid, groups)
    for i, (dia, pts, z0, z1, stack) in enumerate(entries[:5]):
        x, y = pts[0]
        tip = P("평면도", x + dia / 2 * 0.7071, y + dia / 2 * 0.7071)
        at = (P("평면도", T1, U1)[0] + 12, P("평면도", T1, U1)[1] - 2 - i * 21)
        vv = solid.val()
        thru = not vv.isInside(cq.Vector(x, y, z0 - 0.05)) and not vv.isInside(cq.Vector(x, y, z1 + 0.05))
        wr = x + dia * 0.45   # 단 구멍: 끝 너머 벽 가까이가 살이면(더 좁은 구멍으로 이어짐) 관통이 아니다
        thru = thru and not vv.isInside(cq.Vector(wr, y, z0 - 0.05)) and not vv.isInside(cq.Vector(wr, y, z1 + 0.05))
        center = len(pts) == 1 and abs(x - bb.center.x) < 1e-3 and abs(y - bb.center.y) < 1e-3
        body = fit_text(dia, "H7") if center else "Ø" + tol_text(dia)
        th = next((t for t, dd in threads if abs(dd - dia) < 0.02), None)
        if th:   # 나사 구멍: 「M4×0.7 관통 / 드릴 Ø3.3」 + 나사 그림(호칭 지름 3/4 원, 가는 선)
            nd, pitch, _ = thread_spec(th)
            body = f"{th}×{_n(pitch)}"
            for (hx, hy) in pts:
                cc = P("평면도", hx, hy); R = nd / 2 * s
                sh.line([(cc[0] + R * math.cos(math.radians(a)), cc[1] + R * math.sin(math.radians(a))) for a in range(0, 271, 10)], 0.18)
        label = (f"{len(pts)}-" if len(pts) > 1 else "") + body + (" 관통" if thru else f" 깊이 {_n(z1 - z0)}")
        if stack:   # 단 구멍: 「Ø9.5H7 깊이 5.1(아래) / Ø8H7 깊이 4.9(위) / Ø5.2H7 관통」
            label = stack_label(vv, stack, center); th = None
        if th:
            label += f" / 드릴 Ø{_n(dia)}"; thread_lbl.append(label)
        pc = _pcd(pts)
        if pc:
            cc = P("평면도", pc[0], pc[1])
            sh.line(_circ(cc[0], cc[1], pc[2] / 2 * s, 72), 0.13, "-.", RED, "CENTER")
            label += f" · PCD Ø{_n(pc[2])}"; dims.append(f"PCD Ø{_n(pc[2])}")
        sh.leader(tip, at, label); dims.append(label.split(" · PCD")[0])
        hole_frames.append((at, center, len(pts)))
        if center and not th:   # 끼워맞춤(H7) 구멍 면은 Ra 1.6
            ex = at[0] + 1 + text_w(label, 3.0) + 3.0
            sh.line([(at[0] + 8, at[1]), (ex, at[1])], 0.18, color=D.GREEN, layer="DIM")
            roughness_symbol(sh, ex + 2.2, at[1], 1.6); rough.append("축 구멍 Ra 1.6")
        for (hx, hy) in pts:
            cc = P("평면도", hx, hy); r = max(dia / 2 * s + 1.5, 2.5)
            sh.line([(cc[0] - r, cc[1]), (cc[0] + r, cc[1])], 0.13, "-.", RED, "CENTER")
            sh.line([(cc[0], cc[1] - r), (cc[0], cc[1] + r)], 0.13, "-.", RED, "CENTER")
    for (x, y, r) in ft["radii"][:3]:
        tip = P("평면도", x + r * 0.7071, y - r * 0.7071)
        sh.leader(tip, (tip[0] + 6, tip[1] - 6), "R" + _n(r)); dims.append("R" + _n(r))

    # ── 기하공차 · 데이텀 ──
    datums = []
    fbx0, fby0 = P("정면도", X0, Y0); fbx1, fby1 = P("정면도", X1, Y1); fwp = fbx1 - fbx0
    L = max(bb.xlen, bb.ylen)
    datum_symbol(sh, (fbx0 + fwp * 0.45, fby0), "A", (0, -1)); datums.append("A 바닥면")
    roughness_leader(sh, (fbx0 + fwp * 0.22, fby0), (fbx0 + fwp * 0.12, fby0 - 9), 1.6); rough.append("바닥(데이텀 A) Ra 1.6")
    gdts.append(gdt_leader(sh, (fbx0 + fwp * 0.85, fby0), (fbx0 + fwp * 0.6 + 3, fby0 - 19), "flatness", fgv("flatness", flat_tol(L))))
    gdts.append(gdt_leader(sh, (fbx0 + fwp * 0.85, fby1), (fbx1 + 6, fby1 + 14), "parallelism", fgv("parallelism", 2 * flat_tol(L)), ("A",)))
    if axisym:
        dl = P("정면도", cx3 + d_out / 2, Y1)
        datum_symbol(sh, (dl[0] + 1.5, dl[1] + 8), "B", (1, 0), 4.0); datums.append("B 바깥 지름 축")
        gdts.append(gdt_leader(sh, (fbx0, fby0 + (fby1 - fby0) * 0.5), (fbx0 - 9, fby0 - 19), "runout", fgv("runout", RUNOUT_K), ("B",)))
        gx, gy = fbx0 + fwp * 0.5 - 13, fby1 + 15
        gdt_frame(sh, gx, gy, "perpendicularity", fgv("perpendicularity", perp_tol(bb.zlen)), ("A",), dia=True)
        sh.line([(gx + 13, gy), (gx + 13, fby1 + 9.5)], 0.18, layer="DIM")
        gdts.append(f"{SYM_NAMES['perpendicularity']} Ø{_n(fgv('perpendicularity', perp_tol(bb.zlen)))} | A")
    for at, center, n in hole_frames:
        fx, fy = at[0] + 1, at[1] - 9.5
        if center and axisym:
            gdts.append(gdt_frame(sh, fx, fy, "concentricity", fgv("concentricity", 0.05), ("B",), dia=True)[1])
        elif n > 1:
            gdts.append(gdt_frame(sh, fx, fy, "position", fgv("position", 0.2), ("A", "B") if axisym else ("A",), dia=True)[1])

    # ── 오른쪽 칸: 표제란 · 개정 표 · (부품 표) · 주기 · 상세도 · 보조 투상도 ──
    try:
        mass = mass_g(solid, part.get("material") or "미정")
    except ValueError:
        mass = None   # 재질 미정 · 밀도 모름 — 짐작으로 무게를 적지 않는다
    inf = _info(doc, part, s, (part.get("plm") or {}).get("mass_g") or mass, info)
    top = hurom_title_block(sh, inf)
    top = revision_table(sh, inf["revs"], top)
    # 일반 표면 거칠기(지시 없는 면): 큰 기호 Ra 3.2 ( √ )
    gx = RX + 6; gy = top + 3
    e_ = roughness_symbol(sh, gx + 2, gy, 3.2, h=4.0)
    sh.text(e_ + 2, gy + 1.5, "(", 6.0); roughness_symbol(sh, e_ + 6.5, gy + 2.0, None, h=2.4); sh.text(e_ + 11.5, gy + 1.5, ")", 6.0)
    sh.text(e_ + 15, gy + 2.5, "지시 없는 면", 2.8)
    rough.insert(0, "일반 Ra 3.2"); top = gy + 12
    if bom:
        import hutia_assembly as A
        built = [M.rebuild(p, env=env) for p in doc["parts"]]
        for p in doc["parts"]:
            p.pop("_ctx", None)
        rows, _ = plm_bom_rows(doc, built)
        top = bom_table(sh, rows, top + 2)
    notes = ["지시 없는 치수 공차: KS B ISO 2768-m", "지시 없는 기하 공차: KS B ISO 2768-K",
             "지시 없는 모서리: C0.3 ~ C0.5 모따기", "지시 없는 면 거칠기: Ra 3.2 (KS B ISO 1302)",
             f"재질: {inf['material']} · 표면처리: {inf['finish']}",
             "데이텀 A: 바닥면" + (" · 데이텀 B: 바깥 지름 축" if axisym else "")]
    if thread_lbl:
        notes.append("나사: 미터 보통 나사(KS B 0201) 6H")
    ny = notes_block(sh, notes, RX + 4, H - MARGIN - 8)
    view_names = ["정면도", "평면도", "단면 A-A"]
    det_scale = None
    region_top, region_bot = ny - 4, top + 6
    aux = aux_face(solid)
    det_room = (region_top - region_bot) * (0.55 if aux else 1.0)
    if corner:   # 상세도 B: 벽과 바닥이 만나는 안쪽 모서리를 크게
        wt = want_t or (thk["wall"][1] - thk["wall"][0]); bt = thk["bottom"][2] - thk["bottom"][1]
        rr = max(2.6 * max(wt, bt), 5.0)
        ccx, ccz, left = corner
        cyl = cq.Workplane("XY").add(cq.Solid.makeCylinder(rr, bb.ylen + 40, cq.Vector(ccx, bb.ymin - 20, ccz), cq.Vector(0, 1, 0)))
        det = half.intersect(cyl)
        if det.vals() and det.val().Volume() > 1e-6:
            room = min(det_room - 22, TB_W - 40)
            det_scale = next((ds for ds in (10.0, 5.0, 2.0) if 2 * rr * ds <= min(room, 90.0) and ds > s), None) or max(2 * s, 1.0)
            dl_ = D.project_both(det.val().wrapped, *D.VIEW_DIRS["정면도"], poly)[0]
            dloops = _cut_loops(det.val(), cy)
            dc = (RX + TB_W / 2, region_top - det_room / 2 + 6)
            Q = lambda x, z: (dc[0] + (x - ccx) * det_scale, dc[1] + (z - ccz) * det_scale)
            for l in dl_:
                sh.line([Q(x, z) for x, z in l], 0.18, color="#555555")
            if dloops:
                sh.hatch([[Q(x, z) for x, z in l] for l in dloops])
                for l in dloops:
                    sh.line([Q(x, z) for x, z in l + l[:1]], 0.6)
            sh.line(_circ(dc[0], dc[1], rr * det_scale, 72), 0.25, "-", "#555555", "DIM")
            sh.text(dc[0], dc[1] - rr * det_scale - 8, f"상세도 B ({D.scale_label(det_scale)})", D.TXT, "center")
            cp = P("단면 A-A", ccx, ccz)
            sh.line(_circ(cp[0], cp[1], rr * s, 48), 0.25, "-", "#555555", "DIM")
            sh.text(cp[0] + (-rr * s - 1 if left else rr * s + 1), cp[1] + rr * s * 0.7, "B", 4.0, "right" if left else "left")
            # 상세도 안 치수 — 크게 보이니 치수선으로
            sgn = 1 if left else -1
            out_x = ccx - sgn * wt
            zz = ccz + rr * 0.55
            Rr = rr * det_scale
            sh.detail_circle = (dc, Rr)
            p1, p2 = Q(out_x, zz), Q(ccx, zz)
            dim_small(sh, p1, p2, tol_text(wt), out=_past_circle(p1, p2, dc, Rr))   # 글은 벽 바깥 · 상세 원 밖(빗금 · 원 선과 안 겹침)
            xx = ccx + sgn * rr * 0.5
            p1, p2 = Q(xx, ccz - bt), Q(xx, ccz)
            dim_small(sh, p1, p2, tol_text(bt), out=_past_circle(p1, p2, dc, Rr, pad=1.5))   # 글은 바닥 아래 · 상세 원 밖
            view_names.append("상세도 B")
    if aux:   # 보조 투상도 C: 기운 면을 정면으로 본다
        (fcx, fcy, fcz), n = aux
        dvec = (-n[0], -n[1], -n[2])
        xd = (n[1], -n[0], 0.0) if math.hypot(n[0], n[1]) > 1e-6 else (1.0, 0.0, 0.0)
        av = D.project_both(s3, dvec, xd, poly)[0]
        ab = D._bounds(av)
        room_h = (region_top - region_bot) - (det_room if det_scale else 0) - 16
        as_ = D._pick_scale(ab[2] - ab[0], ab[3] - ab[1], TB_W - 20, room_h)
        ox = RX + 10 + (TB_W - 20 - (ab[2] - ab[0]) * as_) / 2
        oy = region_bot + 10
        for l in av:
            sh.line([(ox + (x - ab[0]) * as_, oy + (y - ab[1]) * as_) for x, y in l], 0.5)
        sh.text(ox + (ab[2] - ab[0]) * as_ / 2, oy + (ab[3] - ab[1]) * as_ + 4, f"보조 투상도 C ({D.scale_label(as_)})", D.TXT, "center")
        tip = P("정면도", fcx, fcz); frm = (tip[0] + n[0] * 14, tip[1] + n[2] * 14)
        sh.line([frm, tip], 0.35, layer="DIM"); sh.arrow(tip, frm, 3.0, "black")
        sh.text(frm[0] + 1, frm[1] + 1, "C", 4.0)
        view_names.append("보조 투상도 C")
    sh.label_moves = settle_labels(sh, LBL)
    sh.text_moves, left = declutter(sh, x_max=RX)
    sh.meta = {"scale": s, "dims": dims, "gdt": gdts, "overlaps": left, "datums": datums, "views": view_names, "section_angle": sec_ang,
               "roughness": rough, "threads": thread_lbl,
               "detail_scale": det_scale, "aux": bool(aux), "info": {k: v for k, v in inf.items() if k != "revs"}}
    return sh


# ───────── 조립도 ─────────
def auto_assembly_sheet(doc, size="A3", info=None):
    """조립도: 평면도(자른 선 A-A) + 정면도 + 단면 A-A(부품마다 빗금 방향을 달리) + 풍선 번호 + 부품 표(품번까지) + 휴롬 표제란."""
    import hutia_assembly as A
    built, env, perrs, merrs = M.rebuild_doc(doc)
    rows, head = plm_bom_rows(doc, built)   # 부품 표 = PLM BOM(엑셀과 같은 줄)
    sh = D.Sheet(size); W, H = sh.w, sh.h
    sh.rect(MARGIN, MARGIN, W - MARGIN, H - MARGIN, 0.7)
    placed, apart = [], []   # 따로 놓이는 부품(part["separate"], 예: 주스 컵)은 뷰에 안 그리고 부품 표에만
    for i, p in enumerate(doc["parts"]):
        sp = M.placed(p, built[i][0])
        if sp is not None and not p.get("hidden"):
            (apart if p.get("separate") else placed).append((p, sp))
    if not placed:
        raise RuntimeError("조립도에 그릴 부품이 없습니다")
    comp = cq.Workplane("XY").newObject([cq.Compound.makeCompound([sp.val() for _, sp in placed])])
    cbb = comp.val().BoundingBox(); cy = cbb.center.y
    vf = D.project(comp.val().wrapped, *D.VIEW_DIRS["정면도"])
    vt = D.project(comp.val().wrapped, *D.VIEW_DIRS["평면도"])
    # 단면 A-A: 가운데 XZ 평면으로 잘라 앞쪽 반을 덜어 낸 부품들
    big = cq.Solid.makeBox(cbb.xlen + 40, cbb.ylen + 40, cbb.zlen + 40, cq.Vector(cbb.xmin - 20, cy, cbb.zmin - 20))
    halves = []
    for p, sp in placed:
        try:
            hv = sp.val().intersect(big)
        except Exception:
            continue
        if hv.Volume() > 1e-6:
            halves.append((p, hv, _cut_loops(hv, cy)))
    vs = D.project(cq.Compound.makeCompound([h for _, h, _ in halves]).wrapped, *D.VIEW_DIRS["정면도"]) if halves else []
    bf = D._bounds(vf); bt = D._bounds(vt); bs = D._bounds(vs) if vs else bf
    fw, fh = bf[2] - bf[0], bf[3] - bf[1]; th_ = bt[3] - bt[1]
    RX = W - MARGIN - TB_W - 6
    gap_x, gap_y = 30.0, 30.0
    LB = MARGIN + 34                    # 풍선 칸(왼쪽) 다음부터 뷰
    avail_w, avail_h = RX - LB - 16, H - 2 * MARGIN - 36 - gap_y
    s = D._pick_scale(fw, fh + th_, avail_w, avail_h)
    show_front = LB + (2 * fw) * s + gap_x + 16 <= RX   # 바깥 모습 정면도는 같은 척도로 자리가 남을 때만
    if not show_front and LB + (2 * fw) * s + 16 + 2 <= RX:   # 틈을 16(치수 글 자리)으로 줄여 들어가면 그렇게 — 작은 조립도가 종이 한쪽에 몰리지 않게
        gap_x, show_front = 16.0, True
    y_s = MARGIN + 26
    org = {"s": (LB, y_s), "t": (LB, y_s + fh * s + gap_y), "f": (LB + fw * s + gap_x, y_s)}
    bnd = {"f": bf, "t": bt, "s": bs}
    PV = lambda k, x, y: (org[k][0] + (x - bnd[k][0]) * s, org[k][1] + (y - bnd[k][1]) * s)
    PF = lambda x, y: PV("f", x, y)
    for k, vv in (("f", vf if show_front else []), ("t", vt)):
        for l in vv:
            sh.line([PV(k, x, y) for x, y in l], 0.5)
    for l in vs:   # 단면의 뒤쪽 선은 가늘게 — 잘린 면 테두리만 굵게
        sh.line([PV("s", x, y) for x, y in l], 0.18, color="#555555")
    angles = [45.0, 135.0, 30.0, 120.0, 60.0, 150.0]
    sec_parts = []
    for j, (p, hv, lps) in enumerate(halves):
        if not lps:
            continue
        pl = [[PV("s", x, z) for x, z in l] for l in lps]
        hatch_lines(sh, pl, angles[j % len(angles)], 1.6 + 0.6 * ((j // len(angles)) % 2))
        for l in pl:
            sh.line(l + l[:1], 0.6)
        sec_parts.append(p["name"])
    LBL = {}
    LBL[len(sh.items)] = 1
    sh.text((PV("t", bt[0], 0)[0] + PV("t", bt[2], 0)[0]) / 2, PV("t", 0, bt[3])[1] + 5, "평면도", D.TXT, "center")
    LBL[len(sh.items)] = -1
    sh.text((PV("s", bs[0], 0)[0] + PV("s", bs[2], 0)[0]) / 2, PV("s", 0, bs[1])[1] - 15, "정면도(단면 A-A)", D.TXT, "center")
    if show_front:
        LBL[len(sh.items)] = -1
        sh.text((PF(bf[0], 0)[0] + PF(bf[2], 0)[0]) / 2, PF(0, bf[1])[1] - 15, "정면도(바깥)", D.TXT, "center")
    # 평면도에 자른 선 A-A + 보는 방향(앞쪽 반을 덜어 냄 → 뒤쪽을 봄)
    yl = PV("t", 0, cy)[1]; xa, xb = PV("t", bt[0], 0)[0] - 8, PV("t", bt[2], 0)[0] + 8
    sh.line([(xa, yl), (xb, yl)], 0.25, "-.", RED, "CENTER")
    for e, sg in (((xa, yl), -1), ((xb, yl), 1)):
        sh.line([(e[0] - 3 * sg, e[1]), e], 0.6, layer="CENTER")
        q = (e[0], e[1] - 5); sh.line([e, q], 0.35, layer="CENTER"); sh.arrow(e, q, 2.4, "black")
        sh.text(e[0] + 2 * sg, e[1] + 1.5, "A", 4.0, "left" if sg > 0 else "right")
    # 전체 치수는 단면 정면도에
    sh.dim(PV("s", bs[0], bs[1]), PV("s", bs[2], bs[1]), (0, -8), _n(fw)); sh.dim(PV("s", bs[2], bs[1]), PV("s", bs[2], bs[3]), (8, 0), _n(fh))
    no = {n: r["no"] for r in rows for n in r["parts"]}   # 풍선 번호 = 부품 표 번호
    tips = []
    for p, hv, lps in halves:   # 풍선은 단면의 잘린 면 안쪽 점을 가리킨다(속 부품도 보이게)
        if lps:
            big_l = max(lps, key=len); cx_ = sum(q[0] for q in big_l) / len(big_l); cz_ = sum(q[1] for q in big_l) / len(big_l)
            tip = PV("s", *min(big_l, key=lambda q: (q[0] - cx_) ** 2 + (q[1] - cz_) ** 2))
        else:
            c = hv.BoundingBox().center; tip = PV("s", c.x, c.z)
        tips.append((tip, p))
    tips.sort(key=lambda t: -t[0][1])
    balloons = []
    top_y = PV("s", 0, bs[3])[1]
    y_first = min(H - MARGIN - 10, max(top_y - 4, MARGIN + 10 + (len(tips) - 1) * 13))   # 풍선이 종이 밖으로 나가지 않게 위로 올림
    for k, (tip, p) in enumerate(tips):
        bx = MARGIN + 13; by = y_first - k * 13
        sh.line([tip, (bx + 5, by)], 0.25, layer="DIM")
        sh.fill(_circ(tip[0], tip[1], 0.8, 8), "black")
        sh.line(_circ(bx, by, 5, 36), 0.35, layer="DIM")
        sh.text(bx, by - 1.3, str(no.get(p["name"], "?")), 3.5, "center")
        balloons.append((no.get(p["name"]), p["name"]))
    total = head.get("total_g") or sum(r["mass_g"] or 0 for r in rows if r["level"] == 1)
    plm = doc.get("plm") or {}
    today = datetime.date.today().isoformat()
    inf = {"title": "조립도", "pn": plm.get("pn") or "HT-ASM", "part": f"조립 · 부품 {sum(r['qty'] for r in rows if not r['set'])}개",
           "rev": plm.get("rev") or "A", "material": "부품 표 참조", "finish": "—", "mass": f"{total:.1f} g",
           "scale": D.scale_label(s), "author": ("휴티아 자동", today), "checker": None, "approver": None,
           "revs": [{"rev": plm.get("rev") or "A", "date": today, "what": "최초 작성(자동 조립도)", "by": AUTO}]}
    inf.update(info or {})
    top = hurom_title_block(sh, inf)
    top = revision_table(sh, inf["revs"], top)
    tb_top = bom_table(sh, rows, top + 2)
    if apart:
        sep = [f"{no.get(p['name'], '?')}번 {p['name']}" for p, _ in apart]
        sh.text(W - MARGIN - TB_W, tb_top + 2, "※ 별도 부품(조립도에 안 그림): " + ", ".join(sep), 2.7)
    errs = A.interference(doc, built)
    if errs:
        sh.text(RX - 4, H - MARGIN - 6, "간섭: " + ", ".join(f"{a}↔{b} {v}mm³" for a, b, v in errs[:4]), 3.0, "right", color=RED)
    sh.label_moves = settle_labels(sh, LBL)
    sh.meta = {"scale": s, "bom": rows, "balloons": balloons, "interference": errs, "views": ["평면도", "정면도(단면 A-A)"] + (["정면도(바깥)"] if show_front else []), "section_parts": sec_parts,
               "separate": [p["name"] for p, _ in apart], "view_box": _view_box(sh, LB, RX)}
    return sh


def _view_box(sh, x0, x1):
    """뷰가 쓴 자리(선의 바깥 상자 — 풍선 칸 x0 오른쪽 · 표제란 칸 x1 왼쪽)와 그 넓이가 그릴 칸에서 차지하는 비율."""
    xs, ys = [], []
    for it in sh.items:
        if it[0] == "line":
            for q in it[1]:
                if x0 - 1 <= q[0] <= x1 and MARGIN < q[1] < sh.h - MARGIN:
                    xs.append(q[0]); ys.append(q[1])
    if not xs:
        return {"box": None, "frac": 0.0}
    box = (min(xs), min(ys), max(xs), max(ys))
    area = (x1 - x0) * (sh.h - 2 * MARGIN)
    return {"box": box, "frac": (box[2] - box[0]) * (box[3] - box[1]) / area}


def export_auto(doc, part, path, **kw):
    """자동 부품 도면 → .pdf · .png · .svg · .dxf (part=None 이면 조립도)."""
    sh = auto_assembly_sheet(doc, **kw) if part is None else auto_part_sheet(doc, part, **kw)
    D.render(sh, path)
    return sh
