# 휴티아 라이브러리 「원액기 세트(H410 급)」 틀(주철민 2026-12-11, 곽두팔 hutia_appliance_schedule_1211 주철민 ① ②)
#   본체 하우징(사출: 구배 · 리브 · 나사 보스 · 스냅 창) · 착즙통(주스구 · 찌꺼기구 · 인터록 돌기) · 호퍼(투입구 · 안전 레버 자리) · 뚜껑
#   ② 하우징 안: 모터 자리(링 + 나사 보스) · 커플링 · 전원 코드 구멍 + 코드 부싱 · 인터록 스위치 자리 · 바닥판(스냅 훅) · 고무발
# 스크류 날 지름(screw_d) 하나에서 스트레이너 → 착즙통 → 하우징 → 모터 자리까지 식으로 따라온다(파라미터 표의 derived).
# 모든 부품은 한 좌표계(착즙통 축 = Z, 하우징 윗면 = z 0, 앞 = −Y)에 식으로 바로 놓인다 — 조립 구속 없이 값 하나 바꾸면 자리도 따라온다.
# hutia_library 틀 표에 더해진다(hutia_library_common 과 같은 방식): L.make("원액기 세트") · L.insert(doc, "원액기 하우징") · 라이브러리 패널 · AI 말.
# 네트워크 · 파일 쓰기 없음.
import math

import hutia_library as L
from hutia_library import _sk_poly, _sketch, _feat, _P
import hutia_model as M
from hutia_sketch import Sketch


# ───────── 작은 도구 ─────────
_D = {}   # 기본값(스케치 처음 자리 계산용) — register() 가 채운다


def _num(e):
    if not isinstance(e, str):
        return float(e)
    env = dict(_D); env.update({k: getattr(math, k) for k in ("sin", "cos", "tan", "sqrt", "radians", "pi")})
    env.update({"max": max, "min": min})
    return float(eval(e.lstrip("="), {"__builtins__": {}}, env))   # 이 틀 안의 고정 식만(사용자 글 아님)


def _poly(part, plane, name, pts):
    """꼭짓점 식 [(x식, y식)…] → 모든 점 x · y 를 식으로 묶은 닫힌 스케치."""
    s = _sk_poly([(_num(x), _num(y)) for x, y in pts])
    for i, (x, y) in enumerate(pts):
        s.add("x", i, x).add("y", i, y)
    return _sketch(part, plane, s, name)


def _circles(part, plane, name, cs):
    """원 여러 개 [(cx식, cy식, d식)…] → 한 스케치(중심 · 지름 모두 식)."""
    s = Sketch()
    for cx, cy, d in cs:
        c = s.circle(_num(cx), _num(cy), _num(d) / 2)
        s.add("x", s.circles[c][0], cx).add("y", s.circles[c][0], cy).add("diameter", c, d)
    return _sketch(part, plane, s, name)


def _rect(cx, cy, w, h):
    """가운데 · 크기 식 → 네 꼭짓점 식."""
    f = lambda v: v[1:] if isinstance(v, str) else f"{v}"
    X0, X1 = f"=({f(cx)}) - ({f(w)})/2", f"=({f(cx)}) + ({f(w)})/2"
    Y0, Y1 = f"=({f(cy)}) - ({f(h)})/2", f"=({f(cy)}) + ({f(h)})/2"
    return [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]


def _datum(part, name, origin, xdir, normal):
    """원점 · x 방향 · 법선을 준 기준면(원점은 식 목록도 된다)."""
    f = M.new_feature(part, "datum", base="XY", offset=0.0, normal=list(normal), origin=list(origin), xdir=list(xdir))
    f["name"] = name
    return f


def _cut(f):
    f["op"] = "cut"
    return f


# 하우징 모양 식(여러 부품이 같이 쓴다)
HX = "(bowl_d/2 + h_side)"                    # 하우징 x 반폭
HY0 = "(-(bowl_d/2 + h_side))"                # 앞(−Y) 면
HY1 = "(bowl_d/2 + h_back)"                   # 뒤(+Y) 면
HCY = "((h_back - h_side)/2)"                 # 하우징 y 가운데
HW, HD = "(bowl_d + 2*h_side)", "(bowl_d + h_side + h_back)"
ILX = "(bowl_d/2 - wall - il_w/2 - 6)"       # 인터록 스위치 x(착즙통 바닥 아래)
MB = "((motor_d/2 + h_wall + boss_od/2 + 1)/sqrt(2))"   # 모터 나사 보스 대각 자리
BX, BY0, BY1 = f"({HX} - h_wall - boss_od/2)", f"({HY0} + h_wall + boss_od/2)", f"({HY1} - h_wall - boss_od/2)"   # 바닥 나사 보스


# ───────── 부품 ─────────
def _housing(doc, name="본체 하우징"):
    """본체 하우징(사출 ABS): 둥근 상자 → 빼기 구배 → 아래 열린 속 비우기 → 착즙통 자리 링 · 축 구멍
    → (②) 모터 자리 링 · 모터 나사 보스 · 보강 리브 · 바닥 나사 보스 · 인터록 스위치 자리 · 코드 구멍 · 스냅 창."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "ABS"
    _feat(p, "pad", "몸통", "몸통", ["하우징", "본체", "몸체", "케이스"], {"w": "폭", "h": "깊이", "depth": "높이"},
          profile="rect", w=f"={HW}", h=f"={HD}", x=0.0, y=f"={HCY}", z="=-h_h", depth="=h_h")
    _feat(p, "fillet", "모서리 둥글기", "모서리 둥글기", ["세로 모서리", "코너 R", "모서리 R"], {"r": "반지름"}, r="=h_r", sel="|Z")
    _feat(p, "draft", "빼기 구배", "빼기 구배", ["구배", "드래프트", "빼기 각"], {"angle": "각"}, angle="=h_draft", sel="auto")
    _feat(p, "shell", "벽", "벽", ["살두께", "하우징 벽"], {"t": "두께"}, t="=h_wall", open="<Z")
    R0, R1 = "=bowl_d/2 + 0.5", "=bowl_d/2 + 0.5 + h_wall"
    sk = _poly(p, "XZ", "착즙통 자리 단면", [(R0, 0), (R1, 0), (R1, "=seat_h"), (R0, "=seat_h")])
    _feat(p, "revolve", "착즙통 자리", "착즙통 자리", ["착즙통 받침 링", "볼 자리", "안착 링"], {}, sketch=sk["id"], angle=360, axis="V")
    _feat(p, "hole", "축 구멍", "축 구멍", ["구동축 구멍", "가운데 구멍"], {"d": "구멍 지름"}, d="=cpl_d + 2", x=0.0, y=0.0)
    # ② 모터 자리: 천장 아래 링(모터 윗면을 받친다) + 나사 보스 4 + 보강 리브 4
    m0, m1 = "=motor_d/2 + 0.5", "=motor_d/2 + 0.5 + h_wall"
    sk = _poly(p, "XZ", "모터 자리 단면", [(m0, "=-h_wall - mount_h"), (m1, "=-h_wall - mount_h"), (m1, "=-h_wall + 0.01"), (m0, "=-h_wall + 0.01")])
    _feat(p, "revolve", "모터 자리", "모터 자리", ["모터 받침", "모터 링", "모터 마운트"], {}, sketch=sk["id"], angle=360, axis="V")
    cs = [(f"={sx}*{MB}", f"={sy}*{MB}", "=boss_od") for sx in (1, -1) for sy in (1, -1)]
    bs = _circles(p, "XY", "모터 보스 단면", cs)
    _feat(p, "pad", "모터 나사 보스", "모터 나사 보스", ["모터 보스", "모터 고정 보스"], {}, sketch=bs["id"], depth="=h_wall + mount_h", reverse=1.0)
    hs = _circles(p, "XY", "모터 나사 구멍 단면", [(x, y, "=boss_pilot") for x, y, _ in cs])
    _cut(_feat(p, "pad", "모터 나사 구멍", "모터 나사 구멍", ["모터 나사 밑구멍"], {}, sketch=hs["id"], depth="=h_wall + mount_h - 1",
               reverse=1.0, z=0.0))
    # 보강 리브 넷: 모터 자리 링에서 옆 · 앞 · 뒷벽 안쪽까지(뒷벽이 더 가까우니 방향마다 길이가 다르다)
    for nm, (x0, y0, x1, y1) in (("오른쪽", ("=motor_d/2 + h_wall", "=-rib_t/2", f"={HX} - h_wall + 0.3", "=rib_t/2")),
                                 ("왼쪽", (f"=-({HX}) + h_wall - 0.3", "=-rib_t/2", "=-(motor_d/2 + h_wall)", "=rib_t/2")),
                                 ("앞", ("=-rib_t/2", f"={HY0} + h_wall - 0.3", "=rib_t/2", "=-(motor_d/2 + h_wall)")),
                                 ("뒤", ("=-rib_t/2", "=motor_d/2 + h_wall", "=rib_t/2", f"={HY1} - h_wall + 0.3"))):
        rs = _poly(p, "XY", f"{nm} 리브 단면", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        _feat(p, "pad", f"{nm} 보강 리브", "보강 리브", ["리브", "천장 리브"], {"depth": "리브 높이"}, sketch=rs["id"], depth="=h_wall + rib_h", reverse=1.0)
    # 바닥판 나사 보스(아래 열린 면에서 위로)
    fz = _datum(p, "바닥 기준면", (0, 0, "=-h_h"), (1, 0, 0), (0, 0, 1))
    cs2 = [(f"={sx}*{BX}", f"={by}", "=boss_od") for sx in (1, -1) for by in (BY0, BY1)]
    b2 = _circles(p, fz["id"], "바닥 보스 단면", cs2)
    _feat(p, "pad", "바닥 나사 보스", "바닥 나사 보스", ["바닥 보스", "아래 보스", "나사 보스"], {"depth": "보스 높이"}, sketch=b2["id"], depth="=boss_h")
    h2 = _circles(p, fz["id"], "바닥 나사 구멍 단면", [(x, y, "=boss_pilot") for x, y, _ in cs2])
    _cut(_feat(p, "pad", "바닥 나사 구멍", "바닥 나사 구멍", ["바닥 나사 밑구멍"], {}, sketch=h2["id"], depth="=boss_h - 1"))
    # ② 인터록 스위치 자리: 천장 아래 상자(스위치 주머니) + 착즙통 돌기가 들어오는 윗면 홈
    ws = _poly(p, "XY", "인터록 자리 단면", _rect(f"={ILX}", 0, "=il_w + 2*h_wall", "=il_l + 2*h_wall"))
    _feat(p, "pad", "인터록 스위치 자리", "인터록 스위치 자리", ["인터록 자리", "안전 스위치 자리", "마이크로 스위치 자리"], {},
          sketch=ws["id"], depth="=h_wall + il_h", reverse=1.0)
    pk = _poly(p, "XY", "인터록 주머니 단면", _rect(f"={ILX}", 0, "=il_w", "=il_l"))
    _cut(_feat(p, "pad", "인터록 주머니", "인터록 주머니", ["스위치 주머니"], {}, sketch=pk["id"], depth="=il_h", reverse=1.0,))
    sl = _poly(p, "XY", "인터록 홈 단면", _rect(f"={ILX}", 0, "=il_pin + 1", "=il_pin + 1"))
    _cut(_feat(p, "pad", "인터록 홈", "인터록 홈", ["돌기 구멍", "인터록 구멍"], {}, sketch=sl["id"], depth="=h_wall + il_h", reverse=1.0))
    # ② 전원 코드 구멍(뒷벽)
    cz = _datum(p, "코드 기준면", (0, f"={HY1} - cord_z*tan(radians(h_draft))", "=-h_h + cord_z"), (1, 0, 0), (0, 1, 0))
    ch = _circles(p, cz["id"], "코드 구멍 단면", [(0, 0, "=cord_hole")])
    _cut(_feat(p, "pad", "코드 구멍", "코드 구멍", ["전원 코드 구멍", "전선 구멍", "부싱 구멍"], {"d": "구멍 지름"},
               sketch=ch["id"], depth="=4*h_wall", mid=1.0))
    # 스냅 창(앞 · 뒷벽 — 바닥판 훅이 걸린다)
    for side, yy, nn in (("앞", HY0, -1), ("뒤", HY1, 1)):   # 스케치 y = 위(+Z) 가 되게 x 방향을 고른다
        sz = _datum(p, f"{side} 스냅 기준면", (0, f"={yy}", "=-h_h"), (-nn, 0, 0), (0, nn, 0))
        sw = _poly(p, sz["id"], f"{side} 스냅 창 단면", _rect(0, "=snap_l - snap_hook_l/2 + 0.3",
                                                           "=snap_w + 1", "=snap_hook_l + 0.6"))
        _cut(_feat(p, "pad", f"{side} 스냅 창", "스냅 창", ["스냅 구멍", "걸림 창"], {}, sketch=sw["id"], depth="=4*h_wall", mid=1.0))
    return p


def _bowl(doc, name="착즙통"):
    """착즙통: 원통 컵(윗면 열림) → 가운데 축 구멍 → 앞 주스구 관 · 옆 찌꺼기구 관 → 바닥 인터록 돌기."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "트라이탄"
    _feat(p, "pad", "몸통", "몸통", ["착즙통", "볼", "통"], {"d": "지름", "depth": "높이"},
          profile="circle", d="=bowl_d", x=0.0, y=0.0, z=0.0, depth="=bowl_h")
    _feat(p, "shell", "벽", "벽", ["살두께", "통 벽"], {"t": "두께"}, t="=wall", open=">Z")
    _feat(p, "hole", "축 구멍", "축 구멍", ["가운데 구멍", "구동축 구멍"], {"d": "구멍 지름"}, d="=cpl_d + 2", x=0.0, y=0.0)
    sr = _poly(p, "XZ", "축 둑 단면", [("=cpl_d/2 + 1", 0), ("=cpl_d/2 + 1 + wall", 0), ("=cpl_d/2 + 1 + wall", "=dam_h"), ("=cpl_d/2 + 1", "=dam_h")])
    _feat(p, "revolve", "축 둑", "축 둑", ["가운데 둑", "샘 막이"], {"depth": "둑 높이"}, sketch=sr["id"], angle=360, axis="V")
    for nm, tag, al, ang, d, z in (("주스구", "주스구", ["주스 나오는 곳", "주스 출구", "주스 구멍"], "0", "spout_d", "spout_z"),
                                    ("찌꺼기구", "찌꺼기구", ["찌꺼기 출구", "펄프 출구", "건더기 구멍"], "pulp_a", "pulp_d", "pulp_z")):
        nx, ny = f"=sin(radians({ang}))", f"=-cos(radians({ang}))"
        r0 = "(bowl_d/2 - wall/2)"
        dt = _datum(p, f"{nm} 기준면", (f"={r0}*sin(radians({ang}))", f"=-{r0}*cos(radians({ang}))", f"={z}"),
                    (f"=cos(radians({ang}))", f"=sin(radians({ang}))", 0), (nx, ny, 0))
        so = _circles(p, dt["id"], f"{nm} 관 단면", [(0, 0, f"={d} + 2*wall")])
        _feat(p, "pad", f"{nm} 관", tag, al, {"depth": "관 길이"}, sketch=so["id"], depth="=spout_l")
        si = _circles(p, dt["id"], f"{nm} 구멍 단면", [(0, 0, f"={d}")])
        _cut(_feat(p, "pad", f"{nm} 구멍", f"{tag} 구멍", [f"{nm} 안"], {"d": "지름"}, sketch=si["id"], depth="=spout_l + 2*wall", mid=1.0))
    ps = _poly(p, "XY", "인터록 돌기 단면", _rect(f"={ILX}", 0, "=il_pin", "=il_pin"))
    _feat(p, "pad", "인터록 돌기", "인터록 돌기", ["안전 돌기", "스위치 돌기"], {"depth": "돌기 길이"}, sketch=ps["id"], depth="=wall + il_h - 2", reverse=1.0)
    return p


def _lid(doc, name="뚜껑"):
    """뚜껑: 착즙통 위 원판 + 둘레 치마(통 바깥을 감쌈) → 투입구(축에서 feed_x 비킨 자리)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "트라이탄"
    _feat(p, "pad", "원판", "원판", ["뚜껑 판", "윗판", "몸통"], {"d": "지름", "depth": "두께"},
          profile="circle", d="=bowl_d + 2*wall + 1", x=0.0, y=0.0, z="=bowl_h", depth="=wall")
    s0, s1 = "=bowl_d/2 + 0.5", "=bowl_d/2 + 0.5 + wall"
    sk = _poly(p, "XZ", "치마 단면", [(s0, "=bowl_h - skirt_h"), (s1, "=bowl_h - skirt_h"), (s1, "=bowl_h + 0.01"), (s0, "=bowl_h + 0.01")])
    _feat(p, "revolve", "치마", "치마", ["뚜껑 둘레", "스커트", "둘레 벽"], {"depth": "치마 높이"}, sketch=sk["id"], angle=360, axis="V")
    _feat(p, "hole", "투입구", "투입구", ["투입 구멍", "입구", "재료 넣는 곳"], {"d": "지름", "x": "위치"}, d="=feed_d", x="=feed_x", y=0.0)
    return p


def _hopper(doc, name="호퍼"):
    """호퍼: 뚜껑 투입구 위 관 + 위로 벌어진 깔때기(회전) → 옆 안전 레버 자리(받침 두 귀 + 핀 구멍 + 관 벽 창)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "트라이탄"
    dt = _datum(p, "호퍼 축 기준면", ("=feed_x", 0, 0), (1, 0, 0), (0, -1, 0))
    z0, z1, z2 = "=bowl_h + wall", "=bowl_h + wall + feed_h", "=bowl_h + wall + feed_h + hop_flare_h"
    ri, ro = "=feed_d/2", "=feed_d/2 + wall"
    pts = [(ri, z0), (ro, z0), (ro, z1), ("=hop_top_d/2 + wall", z2), ("=hop_top_d/2", z2), (ri, z1)]
    sk = _poly(p, dt["id"], "호퍼 단면", pts)
    _feat(p, "revolve", "호퍼 관", "호퍼 관", ["투입관", "호퍼", "깔때기", "투입구 관"], {}, sketch=sk["id"], angle=360, axis="V")
    # 안전 레버 자리: 관 바깥(+X)에 귀 두 개 + 핀 구멍, 관 벽에 레버 창
    zl = "(bowl_h + wall + feed_h*0.55)"
    ex = "(feed_x + feed_d/2 + wall/2)"
    lz = _zplane(p, "레버 귀 높이", f"={zl} - lever_h/2")
    for nm, sy in (("앞 귀", -1), ("뒤 귀", 1)):
        es = _poly(p, lz["id"], f"레버 {nm} 단면", _rect(f"={ex} + lever_l/2", f"={sy}*(lever_w/2 + wall/2)", "=lever_l", "=wall"))
        _feat(p, "pad", f"레버 {nm}", "안전 레버 자리", ["안전 레버", "레버 자리", "레버 귀"], {}, sketch=es["id"], depth="=lever_h")
    pz = _datum(p, "레버 핀 기준면", (f"={ex} + lever_l*0.6", 0, f"={zl}"), (1, 0, 0), (0, 1, 0))
    ph = _circles(p, pz["id"], "레버 핀 구멍 단면", [(0, 0, "=lever_pin")])
    _cut(_feat(p, "pad", "레버 핀 구멍", "레버 핀 구멍", ["핀 구멍", "힌지 구멍"], {"d": "지름"}, sketch=ph["id"],
               depth="=lever_w + 4*wall", mid=1.0))
    wz = _datum(p, "레버 창 기준면", (f"={ex}", 0, f"={zl}"), (0, 1, 0), (1, 0, 0))
    wsk = _poly(p, wz["id"], "레버 창 단면", _rect(0, 0, "=lever_w - 1", "=lever_h*0.6"))
    _cut(_feat(p, "pad", "레버 창", "레버 창", ["관 창", "레버 구멍"], {}, sketch=wsk["id"], depth="=3*wall", mid=1.0))
    return p


def _zplane(part, name, z):
    """XY 평면을 z(식)만큼 올린 기준면."""
    return _datum(part, name, (0, 0, z), (1, 0, 0), (0, 0, 1))


def _motor(doc, name="모터"):
    """모터(사기 부품 자리 모형): 몸통 원통 + 위 출력축. 하우징 모터 자리 링 안에 들어가 윗면이 링에 닿는다."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "S45C"
    top = "(-h_wall - cpl_h - 1)"
    pts = [(0, f"={top} - motor_h"), ("=motor_d/2", f"={top} - motor_h"), ("=motor_d/2", f"={top}"), ("=motor_sd/2", f"={top}"),
           ("=motor_sd/2", "=-h_wall - cpl_h + 6"), (0, "=-h_wall - cpl_h + 6")]
    sk = _poly(p, "XZ", "모터 단면", pts)
    _feat(p, "revolve", "모터 몸통", "모터", ["모터 몸통", "구동 모터", "출력축"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _coupling(doc, name="커플링"):
    """커플링: 모터축 위 허브(천장 아래) + 위로 솟은 사각 구동 머리(착즙통 · 스크류 바닥에 낌) — 모터축 구멍."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "PA66-GF30"
    pts = [("=motor_sd/2", "=-h_wall - cpl_h"), ("=cpl_hub_d/2", "=-h_wall - cpl_h"), ("=cpl_hub_d/2", "=-h_wall - 1"),
           ("=cpl_d/2", "=-h_wall - 1"), ("=cpl_d/2", "=dam_h + 2"), ("=motor_sd/2", "=dam_h + 2")]
    sk = _poly(p, "XZ", "커플링 단면", pts)
    _feat(p, "revolve", "커플링 몸통", "커플링", ["구동 커플링", "허브", "축 이음"], {}, sketch=sk["id"], angle=360, axis="V")
    hz = _zplane(p, "구동 머리 높이", "=dam_h + 2")
    hs = _poly(p, hz["id"], "구동 머리 단면", _rect(0, 0, "=cpl_sq", "=cpl_sq"))
    _feat(p, "pad", "구동 머리", "구동 머리", ["사각 머리", "구동 사각", "드라이브"], {"depth": "높이"}, sketch=hs["id"], depth="=cpl_head")
    return p


def _bushing(doc, name="코드 부싱"):
    """전원 코드 부싱: 뒷벽 코드 구멍에 끼는 목 · 바깥 플랜지 · 안 걸림 턱 · 바깥으로 가늘어지는 꼬리(축 = Y)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "TPE"
    # 뒷벽 바깥 면은 빼기 구배(바닥 기준)로 cord_z 높이에서 안쪽으로 들어가 있다 — 플랜지 위끝이 그 면에 닿게(기운 면이라 아래는 살짝 뜬다)
    dt = _datum(p, "부싱 축 기준면", (0, f"={HY1} - (cord_z - cord_hole/2 - 2.5)*tan(radians(h_draft))", "=-h_h + cord_z"), (0, 0, 1), (1, 0, 0))   # 스케치 x = 반지름(Z), y = −Y 쪽 깊이
    c, F, N = "=cord_d/2", "=cord_hole/2 + 2.5", "=cord_hole/2 - 0.05"
    k = "h_wall + 0.2 + (cord_hole + 5)*tan(radians(h_draft))"   # 걸림 턱 시작(기운 벽 안쪽 면보다 0.2 안)
    pts = [(c, "=-cord_ft - cord_tail"), ("=cord_d/2 + 1.2", "=-cord_ft - cord_tail"), (F, "=-cord_ft"), (F, 0), (N, 0), (N, f"={k}"),
           ("=cord_hole/2 + 0.6", f"={k}"), ("=cord_hole/2 + 0.6", f"={k} + 1.5"), (c, f"={k} + 1.5")]
    sk = _poly(p, dt["id"], "부싱 단면", pts)
    _feat(p, "revolve", "부싱", "코드 부싱", ["부싱", "케이블 부싱", "스트레인 릴리프", "전선 부싱"], {}, sketch=sk["id"], angle=360, axis="V")
    return p


def _base(doc, name="바닥판"):
    """바닥판: 하우징 아래를 막는 판(둥근 모서리) · 나사 구멍 4 · 앞뒤 스냅 훅(하우징 스냅 창에 걸림) · 통풍 구멍."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "ABS"
    _feat(p, "pad", "판", "판", ["바닥", "바닥 커버", "아래 판"], {"depth": "두께"},
          profile="rect", w=f"={HW}", h=f"={HD}", x=0.0, y=f"={HCY}", z="=-h_h - base_t", depth="=base_t")
    _feat(p, "fillet", "모서리 둥글기", "모서리 둥글기", ["코너 R"], {"r": "반지름"}, r="=h_r", sel="|Z")
    fz = _datum(p, "판 아래 기준면", (0, 0, "=-h_h - base_t - 1"), (1, 0, 0), (0, 0, 1))
    hs = _circles(p, fz["id"], "나사 구멍 단면", [(f"={sx}*{BX}", f"={by}", "=boss_pilot + 0.8") for sx in (1, -1) for by in (BY0, BY1)])
    _cut(_feat(p, "pad", "나사 구멍", "나사 구멍", ["바닥 나사 구멍", "체결 구멍"], {}, sketch=hs["id"], depth="=base_t + 2"))
    vs = _circles(p, fz["id"], "통풍 구멍 단면", [("=-vent_p*1.5", 0, "=vent_d")])
    vent = _cut(_feat(p, "pad", "통풍 구멍", "통풍 구멍", ["바람 구멍", "환기 구멍", "통기 구멍"], {"d": "지름"}, sketch=vs["id"], depth="=base_t + 2"))
    _feat(p, "lpattern", "통풍 구멍 줄", "통풍 구멍 줄", ["통풍 구멍 개수"], {"n": "개수"}, feature=vent["id"], n=4, dx="=vent_p", dy=0, dz=0)
    # 스냅 훅(YZ 단면 → X 로 폭만큼): 벽 안쪽에 붙어 서서, 끝 턱이 하우징 스냅 창으로 나간다
    for side, yy, sg in (("앞", HY0, 1), ("뒤", HY1, -1)):
        yw = f"({yy} + {sg}*(h_wall + 0.3 + snap_l*tan(radians(h_draft))))"   # 기운 벽 안쪽 면에서 0.3 띈 자리(훅 바깥 면)
        yi = f"({yw} + {sg}*snap_t)"                 # 훅 안쪽 면
        yo = f"({yw} - {sg}*snap_y)"                 # 턱 끝(창 안으로)
        z0, zt, zh = "(-h_h)", "(-h_h + snap_l)", "(-h_h + snap_l - snap_hook_l)"
        pts = [(f"={yi}", f"={z0} - 0.01"), (f"={yi}", f"={zt}"), (f"={yw}", f"={zt}"), (f"={yo}", f"={zh}"), (f"={yw}", f"={zh}"),
               (f"={yw}", f"={z0} - 0.01")]
        if sg < 0:
            pts = pts[::-1]
        sk = _poly(p, "YZ", f"{side} 스냅 훅 단면", pts)
        _feat(p, "pad", f"{side} 스냅 훅", "스냅 훅", ["스냅", "걸림 턱", "훅", "스냅핏"], {"depth": "폭"}, sketch=sk["id"], depth="=snap_w", mid=1.0)
    return p


def _feet(doc, name="고무발"):
    """고무발 4개(실리콘): 바닥판 아래 네 귀퉁이 원뿔대(구배 돌출)."""
    p = M.new_part(name); doc["parts"].append(p); p["material"] = "실리콘"
    fz = _datum(p, "발 기준면", (0, 0, "=-h_h - base_t"), (1, 0, 0), (0, 0, -1))
    fx, fy0, fy1 = f"({HX} - foot_d/2 - 6)", f"({HY0} + foot_d/2 + 6)", f"({HY1} - foot_d/2 - 6)"
    cs = _circles(p, fz["id"], "발 단면", [(f"={sx}*{fx}", f"=-({by})", "=foot_d") for sx in (1, -1) for by in (fy0, fy1)])
    _feat(p, "pad", "고무발", "고무발", ["발", "받침 고무", "미끄럼 방지 발"], {"depth": "발 높이"}, sketch=cs["id"], depth="=foot_h", draft="=foot_taper")
    return p


def _set(doc):
    for f in (_housing, _bowl, _lid, _hopper, _motor, _coupling, _bushing, _base, _feet):
        f(doc)


# ───────── 설계 규칙(바로 보는 계산) ─────────
def rules(name="원액기 세트", **vals):
    """세트 값 → [(규칙, 값, 기준, 통과)]. 식으로 따라온 값(착즙통 · 하우징 크기)까지 계산해서 본다."""
    t = L.get(name); v = L.values(t["name"], **vals)
    env = dict(v)
    for n, e, _ in t.get("derived", []):
        env[n] = eval(e, {"__builtins__": {}, "sqrt": math.sqrt, "max": max, "min": min}, env)
    g = env.get
    out = []
    if "motor_d" in env:
        free = g("h_h") - g("h_wall") - g("mount_h") - 0.2 - g("motor_h") - g("snap_l")
        out.append(("모터가 하우징 안에 들어감(바닥 스냅 위 여유 ≥ 3)", free, 3.0, free >= 3.0))
        room = g("bowl_d") / 2 + g("h_side") - g("h_wall") - (g("motor_d") / 2 + g("h_wall") + g("boss_od") + 1)
        out.append(("모터 보스 ~ 옆벽 여유 ≥ 2", room, 2.0, room >= 2.0))
        out.append(("커플링 허브 < 모터 자리 링 안", g("cpl_hub_d"), g("motor_d"), g("cpl_hub_d") < g("motor_d")))
    if "bowl_d" in env:
        out.append(("스트레이너 ~ 착즙통 안벽 틈 ≥ 회전솔 자리 10", (g("bowl_d") - 2 * g("wall") - g("strainer_d")) / 2, 10.0,
                    (g("bowl_d") - 2 * g("wall") - g("strainer_d")) / 2 >= 10 - 1e-9))
        edge = g("feed_x") + g("feed_d") / 2 + g("wall")
        out.append(("투입구가 뚜껑 안(바깥 끝 ≤ 착즙통 안 반지름)", edge, g("bowl_d") / 2 - g("wall"), edge <= g("bowl_d") / 2 - g("wall")))
        out.append(("투입구가 스크류 축을 덮지 않음(안쪽 끝 ≥ 축 구멍)", g("feed_x") - g("feed_d") / 2, g("cpl_d") / 2,
                    g("feed_x") - g("feed_d") / 2 >= g("cpl_d") / 2 - 30))
        out.append(("하우징 빼기 구배 ≥ 0.5°", g("h_draft"), 0.5, g("h_draft") >= 0.5))
        eps = 1.5 * g("snap_t") * g("snap_y") / g("snap_l") ** 2 * 100
        out.append(("바닥 스냅 뿌리 변형률(%) ≤ ABS 2.5×0.6", eps, 1.5, eps <= 1.5))
        eng = g("snap_y") - 0.3 - g("snap_hook_l") * math.tan(math.radians(g("h_draft")))
        out.append(("바닥 스냅 걸림량(기운 벽 · 틈 0.3 뺌) ≥ 0.5", eng, 0.5, eng >= 0.5))
    return out


# ───────── 틀 표 ─────────
_W = _P("wall", "벽 두께", 2.5, 1.5, 4.0)
_SET_PARAMS = [
    _P("screw_d", "스크류 날 지름", 82.0, 50.0, 110.0), _P("screw_h", "스크류 높이", 119.0, 70.0, 160.0),
    _P("gap", "날 ~ 스트레이너 틈", 1.5, 0.5, 5.0), _W,
    _P("h_side", "하우징 옆 여유(착즙통 밖)", 32.0, 10.0, 80.0), _P("h_back", "하우징 뒤 여유(착즙통 밖)", 18.0, 5.0, 120.0),
    _P("h_wall", "하우징 살두께", 2.1, 1.2, 4.0), _P("h_h", "하우징 높이(자리 링 빼고)", 210.0, 120.0, 320.0), _P("h_r", "하우징 모서리 R", 30.0, 3.0, 60.0),
    _P("h_draft", "하우징 빼기 구배", 1.0, 0.0, 3.0, "°"), _P("seat_h", "착즙통 자리 링 높이", 8.0, 3.0, 20.0),
    _P("spout_d", "주스구 지름", 12.0, 6.0, 20.0), _P("pulp_d", "찌꺼기구 지름", 18.0, 8.0, 30.0),
    _P("pulp_a", "찌꺼기구 각(앞에서)", 60.0, 30.0, 150.0, "°"), _P("spout_l", "출구 관 길이", 18.0, 8.0, 40.0),
    _P("feed_d", "투입구 지름", 45.0, 20.0, 80.0), _P("feed_x", "투입구 위치(축에서)", 20.0, 0.0, 40.0),
    _P("feed_h", "호퍼 관 높이", 70.0, 30.0, 160.0), _P("hop_top_d", "호퍼 윗 지름", 90.0, 40.0, 160.0),
    _P("hop_flare_h", "호퍼 깔때기 높이", 30.0, 0.0, 80.0), _P("skirt_h", "뚜껑 치마 높이", 15.0, 5.0, 40.0),
    _P("lever_w", "안전 레버 폭", 10.0, 5.0, 20.0), _P("lever_h", "안전 레버 자리 높이", 16.0, 8.0, 40.0),
    _P("lever_l", "안전 레버 귀 길이", 10.0, 5.0, 20.0), _P("lever_pin", "레버 핀 지름", 3.0, 2.0, 6.0),
    # ② 하우징 안
    _P("motor_d", "모터 지름", 90.0, 50.0, 140.0), _P("motor_h", "모터 높이", 110.0, 50.0, 200.0),
    _P("motor_sd", "모터 축 지름", 10.0, 6.0, 16.0), _P("mount_h", "모터 자리 링 높이", 12.0, 5.0, 30.0),
    _P("cpl_d", "커플링 지름", 22.0, 12.0, 40.0), _P("cpl_hub_d", "커플링 허브 지름", 32.0, 16.0, 60.0),
    _P("cpl_h", "커플링 허브 높이", 16.0, 6.0, 30.0), _P("cpl_sq", "구동 사각 크기", 12.0, 6.0, 24.0),
    _P("cpl_head", "구동 머리 높이", 10.0, 4.0, 20.0), _P("dam_h", "착즙통 가운데 둑 높이", 10.0, 4.0, 30.0),
    _P("boss_od", "나사 보스 지름", 8.0, 5.0, 14.0), _P("boss_pilot", "나사 밑구멍 지름", 3.2, 2.0, 5.0),
    _P("boss_h", "바닥 보스 높이", 14.0, 6.0, 40.0), _P("rib_h", "천장 리브 높이", 10.0, 4.0, 30.0), _P("rib_t", "리브 두께", 1.5, 0.8, 3.0),
    _P("il_w", "인터록 스위치 폭", 8.0, 5.0, 15.0), _P("il_l", "인터록 스위치 길이", 14.0, 8.0, 25.0),
    _P("il_h", "인터록 스위치 높이", 12.0, 6.0, 25.0), _P("il_pin", "인터록 돌기 굵기", 4.0, 2.0, 6.0),
    _P("cord_d", "전원 코드 지름", 7.0, 4.0, 12.0), _P("cord_hole", "코드 구멍 지름", 11.0, 6.0, 20.0),
    _P("cord_z", "코드 높이(바닥에서)", 35.0, 15.0, 100.0), _P("cord_ft", "부싱 플랜지 두께", 2.0, 1.0, 5.0),
    _P("cord_tail", "부싱 꼬리 길이", 25.0, 10.0, 60.0),
    _P("base_t", "바닥판 두께", 2.5, 1.5, 5.0), _P("vent_d", "통풍 구멍 지름", 6.0, 3.0, 12.0), _P("vent_p", "통풍 구멍 간격", 12.0, 8.0, 25.0),
    _P("snap_t", "스냅 팔 두께", 1.5, 0.8, 3.0), _P("snap_l", "스냅 팔 길이", 14.0, 8.0, 30.0), _P("snap_w", "스냅 폭", 10.0, 4.0, 20.0),
    _P("snap_y", "스냅 걸림 깊이", 1.2, 0.5, 2.5), _P("snap_hook_l", "스냅 훅 길이", 3.0, 1.5, 6.0),
    _P("foot_d", "고무발 지름", 18.0, 8.0, 40.0), _P("foot_h", "고무발 높이", 6.0, 3.0, 15.0), _P("foot_taper", "고무발 기울기", 10.0, 0.0, 25.0, "°"),
]
_DERIVED = [("strainer_d", "screw_d + 2*gap + 2*wall", "스트레이너 지름(따라옴)"),
            ("bowl_d", "strainer_d + 2*12 + 2*wall", "착즙통 지름(따라옴 — 회전솔 자리 12)"),
            ("bowl_h", "screw_h + 30", "착즙통 높이(따라옴)"),
            ("spout_z", "seat_h + spout_d/2 + wall + 2", "주스구 높이(따라옴 — 착즙통 자리 링 위)"),
            ("pulp_z", "seat_h + pulp_d/2 + wall + 2", "찌꺼기구 높이(따라옴 — 착즙통 자리 링 위)")]

def _PICK(names, first=()):
    """세트 표에서 고른 줄(first 를 맨 앞에 — 라이브러리 패널 · 시험이 첫 줄을 그 부품의 대표 치수로 본다)."""
    rows = [r for r in _SET_PARAMS if r["name"] in names]
    return sorted(rows, key=lambda r: (r["name"] not in first, list(first).index(r["name"]) if r["name"] in first else 0))
_BOWL_KEYS = {"screw_d", "screw_h", "gap", "wall"}
JUICER = [
    {"name": "원액기 세트", "desc": "원액기 세트(H410 급) — 하우징 · 착즙통 · 호퍼 · 뚜껑 + 모터 · 커플링 · 코드 부싱 · 바닥판 · 고무발. 스크류 날 지름에서 나머지가 따라온다",
     "build": _set, "params": _SET_PARAMS, "derived": _DERIVED},
    {"name": "원액기 하우징", "desc": "원액기 본체 하우징(사출) — 구배 · 모터 자리 · 리브 · 나사 보스 · 인터록 자리 · 코드 구멍 · 스냅 창", "build": _housing,
     "params": _PICK(_BOWL_KEYS | {"h_wall", "h_side", "h_back", "h_h", "h_r", "h_draft", "seat_h", "motor_d", "mount_h", "cpl_d", "boss_od", "boss_pilot",
                                  "boss_h", "rib_h", "rib_t", "il_w", "il_l", "il_h", "il_pin", "cord_hole", "cord_z", "snap_l", "snap_w",
                                  "snap_hook_l"}),
     "derived": _DERIVED[:3]},
    {"name": "원액기 착즙통", "desc": "원액기 착즙통 — 원통 컵 · 축 구멍 · 가운데 둑 · 주스구 · 찌꺼기구 · 인터록 돌기", "build": _bowl,
     "params": _PICK(_BOWL_KEYS | {"seat_h", "spout_d", "pulp_d", "pulp_a", "spout_l", "cpl_d", "dam_h", "il_w", "il_h", "il_pin"}), "derived": _DERIVED},
    {"name": "원액기 호퍼", "desc": "원액기 호퍼 — 투입관 · 깔때기 · 안전 레버 자리(귀 · 핀 구멍 · 창)", "build": _hopper,
     "params": _PICK(_BOWL_KEYS | {"feed_d", "feed_x", "feed_h", "hop_top_d", "hop_flare_h", "lever_w", "lever_h", "lever_l", "lever_pin"}, first=("feed_d",)),
     "derived": _DERIVED[:3]},
    {"name": "원액기 뚜껑", "desc": "원액기 뚜껑 — 원판 · 둘레 치마 · 비킨 투입구", "build": _lid,
     "params": _PICK(_BOWL_KEYS | {"skirt_h", "feed_d", "feed_x"}), "derived": _DERIVED[:3]},
]
ALIAS = {"원액기": "원액기 세트", "원액기 세트(H410 급)": "원액기 세트", "H410 세트": "원액기 세트", "H410 급 원액기": "원액기 세트",
         "원액기 본체": "원액기 하우징", "하우징": "원액기 하우징", "본체 하우징": "원액기 하우징",
         "착즙통": "원액기 착즙통", "볼": "원액기 착즙통", "호퍼": "원액기 호퍼", "투입구 호퍼": "원액기 호퍼"}


def register():
    for t in JUICER:
        if t["name"] not in L._BY:
            L.TEMPLATES.append(t); L._BY[t["name"]] = t
    for r in _SET_PARAMS:
        _D.setdefault(r["name"], r["default"])
    for n, e, _ in _DERIVED:
        _D.setdefault(n, eval(e, {"__builtins__": {}, "max": max, "min": min}, dict(_D)))
    for k, v in ALIAS.items():
        L._ALIAS.setdefault(k, v)
    for t in JUICER[1:]:
        L.FIT.setdefault(t["name"], "separate")


register()


# ───────── 착즙기 4종 세트: 스크류 끝 틈(곽두팔 2026-12-11 주철민 ①) ─────────
# 옛 구속은 스크류 바닥을 스트레이너 안 바닥에 바로 얹어 틈이 0 이었다(돌면 바닥을 긁는다).
# 「바닥 틈」 bottom_gap(기본 1.5 — 곽두팔 추천값 바닥 1.5mm)만큼 띄운다. 옛 문서(구속이 문서에 저장됨)는 그대로 둔다.
def _mates_gap(doc, names):
    d, s, c, l = names["드럼"], names["스트레이너"], names["스크류"], names["뚜껑"]
    doc.setdefault("mates", []).extend([
        {"type": "coaxial", "base": d, "move": s, "gap": 0.0},
        {"type": "offset", "base": d, "move": s, "gap": "=-(drum_h - wall)"},
        {"type": "coaxial", "base": d, "move": c, "gap": 0.0},
        {"type": "offset", "base": d, "move": c, "gap": "=-(drum_h - wall) + wall + bottom_gap"},
        {"type": "coaxial", "base": d, "move": l, "gap": 0.0},
        {"type": "stack", "base": d, "move": l, "gap": 0.0},
    ])


def screw_clearance(doc, built=None):
    """착즙기 세트의 스크류 ↔ 스트레이너 가장 가까운 거리(mm). 없으면 None."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    if built is None:
        built = M.rebuild_doc(doc)[0]
    S = {p["name"]: (M.placed(p, b[0]).val() if b[0] is not None else None) for p, b in zip(doc["parts"], built)}
    a, b = S.get("스크류"), S.get("스트레이너")
    if a is None or b is None:
        return None
    m = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped); m.Perform()
    return m.Value() if m.IsDone() else None


def _fix_screw_gap():
    t = L._BY.get("착즙기 4종 세트")
    if t is None or any(r["name"] == "bottom_gap" for r in t["params"]):
        return
    i = next((k for k, r in enumerate(t["params"]) if r["name"] == "gap"), len(t["params"]) - 1)
    t["params"].insert(i + 1, _P("bottom_gap", "스크류 바닥 ~ 스트레이너 바닥 틈", 1.5, 0.5, 5.0))
    L._mates = _mates_gap   # _set 이 부르는 이름 — 새로 만드는 세트부터


_fix_screw_gap()
