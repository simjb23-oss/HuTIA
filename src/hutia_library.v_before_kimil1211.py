# 휴티아 0.9 휴롬 부품 라이브러리 — 틀(템플릿) 이름 + 값 → 휴티아 문서(작업 기록) (주철민)
#   L.list()                  틀 목록 [{"name", "desc", "params": [{"name", "label", "unit", "default", "min", "max"}…], "parts"}…]
#   L.make(이름, **값)         새 문서 dict. 값은 파라미터 이름(drum_d) 또는 표의 말(「드럼 지름」)로. 범위 밖 · 모르는 이름은 ValueError
#   L.insert(doc, 이름, **값)  지금 문서에 부품을 더한다. 부품 이름이 겹치면 「드럼 2」, 파라미터 이름이 겹치면 「drum_d_b」 로 바꾸고 식도 같이 고친다
# 바탕은 juicer_parts.py(착즙기 4부품)와 hutia_sheetmetal(판금). 부위 태그는 처음부터 사람 말(「배수 구멍」 · 「투입구」 · 「스크류 날」)로
# 달아 두어(user=True — auto_tag 가 덮지 않음) AI 가 「드럼 지름 130으로」 · 「배수 구멍 8개」 를 바로 알아듣는다.
# 네트워크 · 파일 쓰기 없음.
import re, copy

import hutia_model as M
import hutia_tags as T
from hutia_sketch import Sketch


# ───────── 작은 도구 ─────────
def _sk_poly(pts):
    s = Sketch(); ids = [s.point(*q) for q in pts]
    for i in range(len(ids)):
        s.line_pts(ids[i], ids[(i + 1) % len(ids)])
    return s


def _sketch(part, plane, s, name):
    f = M.new_feature(part, "sketch", plane=plane, sk=s.to_dict()); f["name"] = name
    return f


def _feat(part, ftype, name, tag, aliases=(), dims=None, **params):
    """작업 하나 + 사람 말 태그. dims = {치수 키: 사람 말}(주소 목록에 낼 것만)."""
    f = M.new_feature(part, ftype, **params); f["name"] = name
    f["tag"] = {"key": tag, "aliases": [*aliases], "dims": dict(dims or {}), "user": True}
    return f


# ───────── 부품 만들기(파라미터 이름으로만 — 값은 문서 파라미터 표에) ─────────
def _drum(doc, name="드럼"):
    """드럼: 원 돌출 → 속 비우기 → 안쪽 리브(원형 배열) → 바닥 배수 구멍(원 배치) → 가운데 축 구멍."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "PP"   # 재질은 이 한 곳(part["material"]) — 도면 · PLM 무게 · 해석이 같이 읽는다
    _feat(p, "pad", "몸통", "몸통", ["드럼 몸통", "외통", "본체"], {"d": "지름", "depth": "높이"},
          profile="circle", d="=drum_d", depth="=drum_h")
    _feat(p, "shell", "벽", "벽", ["살두께", "드럼 벽"], {"t": "두께"}, t="=wall", open=">Z")
    s = _sk_poly([(0, -1.2), (6, -1.2), (6, 1.2), (0, 1.2)])
    rs = _sketch(p, "XY", s, "리브 단면")
    rs["params"]["sk"]["cons"] = [["x", 0, "=drum_d/2 - wall - 6"], ["y", 0, -1.2], ["horizontal", 0], ["vertical", 1],
                                  ["horizontal", 2], ["vertical", 3], ["length", 0, 6.5], ["length", 1, 2.4]]
    rib = _feat(p, "pad", "리브", "리브", ["안쪽 리브", "날개벽"], {}, sketch=rs["id"], depth="=drum_h - 15")
    _feat(p, "cpattern", "리브 배열", "리브 배열", ["리브", "리브들"], {"n": "리브 개수"}, feature=rib["id"], n="=rib_n", angle=360)
    _feat(p, "pattern", "배수 구멍", "배수 구멍", ["즙 구멍", "바닥 구멍", "구멍들"], {"d": "구멍 지름", "n": "개수"},
          d="=drain_d", r="=drum_d/2 - wall - 9.5", n="=drain_n")
    _feat(p, "hole", "축 구멍", "축 구멍", ["가운데 구멍", "축구멍"], {"d": "구멍 지름"}, d="=axle_d", x=0.0, y=0.0)
    return p


def _strainer(doc, name="스트레이너"):
    """스트레이너: 원 돌출 → 속 비우기 → 옆벽 거름 구멍(YZ 스케치 관통) → 둘레 배열 → 높이 단 배열."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "PEI"   # 재질 한 곳(섞인 부품은 몸체 재질)
    _feat(p, "pad", "몸통", "몸통", ["거름망", "망", "본체"], {"d": "지름", "depth": "높이"},
          profile="circle", d="=strainer_d", depth="=strainer_h")
    _feat(p, "shell", "벽", "벽", ["살두께", "망 두께"], {"t": "두께"}, t="=wall", open=">Z")
    s = Sketch(); c = s.circle(0, 12, 1)
    s.add("x", s.circles[c][0], 0).add("y", s.circles[c][0], 12).add("diameter", c, "=mesh_d")
    sk = _sketch(p, "YZ", s, "거름 구멍 단면")
    pk = _feat(p, "pad", "거름 구멍", "거름 구멍", ["망 구멍", "거름망 구멍"], {}, sketch=sk["id"], depth="=strainer_d + 10", mid=1.0)
    pk["op"] = "cut"
    cp = _feat(p, "cpattern", "거름 구멍 둘레", "거름 구멍 둘레", ["둘레 구멍"], {"n": "둘레 개수"}, feature=pk["id"], n="=mesh_n", angle=180)
    _feat(p, "lpattern", "거름 구멍 단", "거름 구멍 단", ["구멍 단", "단"], {"n": "단 수"}, feature=cp["id"], n="=mesh_rows",
          dx=0, dy=0, dz="=(strainer_h - 20) / max(mesh_rows - 1, 1)")
    return p


def _screw(doc, name="스크류"):
    """스크류: 축(회전) + 나선 날(스윕, 피치=파라미터) + 윗 모서리 필렛 · 아래 모서리 모따기."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "PEI"   # 재질 한 곳(섞인 부품은 몸체 재질)
    s = _sk_poly([(0, 0), (14, 0), (14, 4), (9, 8), (9, 70), (0, 70)])
    s.add("y", 4, "=screw_h").add("y", 5, "=screw_h")
    sa = _sketch(p, "XZ", s, "축 단면")
    _feat(p, "revolve", "축", "축", ["스크류 축", "심", "샤프트"], {}, sketch=sa["id"], angle=360, axis="V")
    s = Sketch()
    q = [s.point(8.8, -2.6), s.point(20, -1.2), s.point(20, 1.2), s.point(8.8, 2.6)]
    for i in range(4):
        s.line_pts(q[i], q[(i + 1) % 4])
    s.add("x", q[1], "=screw_d/2").add("x", q[2], "=screw_d/2")
    sb = _sketch(p, "XZ", s, "날 단면")
    _feat(p, "sweep", "스크류 날", "스크류 날", ["날", "나선 날", "날개", "나선"], {"pitch": "피치"},
          profile=sb["id"], helix=1.0, pitch="=pitch", height="=screw_h - 22", radius=8.8, z=10.0)
    _feat(p, "fillet", "윗 모서리 필렛", "필렛", ["라운드", "모서리 둥글기"], {"r": "반지름"}, r=0.6, sel=">Z")
    _feat(p, "chamfer", "아래 모따기", "모따기", ["C면", "챔퍼"], {"d": "크기"}, d=0.8, sel="<Z")
    return p


def _lid(doc, name="뚜껑"):
    """뚜껑: 돔(회전) → 속 비우기(아래 열림) → 윗면 투입구."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "트라이탄"   # 재질 한 곳(섞인 부품은 몸체 재질)
    s = _sk_poly([(0, 0), (50, 0), (50, 12), (36, 22), (0, 22)])
    s.add("x", 1, "=drum_d/2 + 2").add("x", 2, "=drum_d/2 + 2").add("x", 3, "=drum_d/2 - 3")
    sa = _sketch(p, "XZ", s, "뚜껑 단면")
    _feat(p, "revolve", "몸통", "몸통", ["뚜껑 몸통", "돔", "커버"], {}, sketch=sa["id"], angle=360, axis="V")
    _feat(p, "shell", "벽", "벽", ["살두께", "뚜껑 벽"], {"t": "두께"}, t="=wall", open="<Z")
    _feat(p, "hole", "투입구", "투입구", ["투입 구멍", "입구", "재료 넣는 곳"], {"d": "지름", "x": "위치"}, d="=feed_d", x="=feed_x", y=0.0)
    return p


def _tray(doc, name="받침 트레이"):
    """판금 받침 트레이: 바닥판 · 네 변 플랜지 · 가운데 물 빠짐 구멍 — 모두 식(김호철 hutia_sheetmetal, 계산은 M.resolve_sheet)."""
    import hutia_sheetmetal as SM
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "스테인리스"   # 재질 한 곳(섞인 부품은 몸체 재질)
    sm = SM.new_sheet(1.0, 1.0, 1.0, 1.0)
    sm["base"] = [["=-tray_w/2", "=-tray_l/2"], ["=tray_w/2", "=-tray_l/2"], ["=tray_w/2", "=tray_l/2"], ["=-tray_w/2", "=tray_l/2"]]
    sm["t"] = "=tray_t"; sm["r"] = "=tray_t"
    for e in range(4):
        SM.add_flange(sm, e, 1.0)["h"] = "=tray_h"
    sm["holes"] = [{"d": "=tray_hole", "x": 0.0, "y": 0.0}]   # 0 이면 구멍 없음(resolve_sheet 가 뺀다)
    p["sheet"] = sm
    return p


def _plus(a, b):
    """식 · 수 더하기 → 식("=…")."""
    f = lambda v: f"({v[1:]})" if isinstance(v, str) and v.startswith("=") else f"({v})"
    return f"={f(a)} + {f(b)}"


def _rect_cons(x0, y0, length, width):
    """원점 근처 사각 스케치 구속(드럼 리브와 같은 꼴) — 값은 식도 된다.
    맞은편 꼭짓점(1번 x · 2번 y)도 고정한다: 길이 구속만 두면 풀이가 사각형을 반대쪽(-x)으로 뒤집기도 했다
    (회전솔 솔이 바깥 x0 에서 안쪽으로 뻗어 스트레이너를 2mm 파고들었음 — 박철중 기구 운동에서 찾음)."""
    return [["x", 0, x0], ["y", 0, y0], ["horizontal", 0], ["vertical", 1], ["horizontal", 2], ["vertical", 3],
            ["x", 1, _plus(x0, length)], ["y", 2, _plus(y0, width)]]


def _brush(doc, name="회전솔"):
    """회전솔(브러시): 아래 · 위 고리 → 안쪽 비우기 → 솔대(원형 배열) → 안쪽으로 난 실리콘 솔(원형 배열)."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "PP"   # 재질 한 곳(섞인 부품은 몸체 재질)
    _feat(p, "pad", "아래 고리", "고리", ["아래 고리", "링", "테"], {"d": "지름", "depth": "고리 높이"},
          profile="circle", d="=brush_d", depth="=ring_h")
    _feat(p, "pad", "위 고리", "위 고리", ["윗 고리", "위 링"], {}, profile="circle", d="=brush_d", depth="=ring_h", z="=brush_h - ring_h")
    _feat(p, "hole", "안쪽", "안쪽", ["안 구멍", "속"], {"d": "안 지름"}, d="=brush_d - 2*ring_w", x=0.0, y=0.0)
    s = _sk_poly([(0, -3), (4, -3), (4, 3), (0, 3)])
    sa = _sketch(p, "XY", s, "솔대 단면")
    sa["params"]["sk"]["cons"] = _rect_cons("=brush_d/2 - ring_w", -3.0, "=ring_w", 6.0)
    arm = _feat(p, "pad", "솔대", "솔대", ["팔", "기둥", "날개"], {}, sketch=sa["id"], depth="=brush_h")
    _feat(p, "cpattern", "솔대 배열", "솔대 배열", ["솔대들"], {"n": "솔대 개수"}, feature=arm["id"], n="=arm_n", angle=360)
    s = _sk_poly([(0, -0.6), (5, -0.6), (5, 0.6), (0, 0.6)])
    sb = _sketch(p, "XY", s, "솔 단면")
    sb["params"]["sk"]["cons"] = _rect_cons("=brush_d/2 - ring_w - wiper_l", "=-wiper_t/2", "=wiper_l + 0.5", "=wiper_t")
    wp = _feat(p, "pad", "솔", "솔", ["실리콘 솔", "와이퍼", "브러시", "닦개"], {}, sketch=sb["id"], depth="=brush_h - ring_h")
    _feat(p, "cpattern", "솔 배열", "솔 배열", ["솔들"], {}, feature=wp["id"], n="=arm_n", angle=360)
    return p


def _bowl_base(doc, name="착즙통 받침"):
    """착즙통 받침: 얕은 접시(원 돌출 → 속 비우기) → 가운데 축 구멍 → 가장자리 주스 출구."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "PP"   # 재질 한 곳(섞인 부품은 몸체 재질)
    _feat(p, "pad", "몸통", "몸통", ["받침", "베이스", "본체", "접시"], {"d": "지름", "depth": "높이"},
          profile="circle", d="=base_d", depth="=base_h")
    _feat(p, "shell", "벽", "벽", ["살두께", "받침 벽"], {"t": "두께"}, t="=wall", open=">Z")
    _feat(p, "hole", "축 구멍", "축 구멍", ["가운데 구멍", "축구멍"], {"d": "구멍 지름"}, d="=axle_d", x=0.0, y=0.0)
    _feat(p, "hole", "주스 출구", "주스 출구", ["출구", "주스 나오는 구멍", "배출구"], {"d": "출구 지름"},
          d="=out_d", x="=base_d/2 - wall - out_d/2 - 4", y=0.0)
    return p


def _cup(doc, name="주스 컵"):
    """주스 컵: 원통(원 돌출) → 속 비우기(위 열림) → 옆 손잡이(XZ 스케치 「ㄷ」 모양, 가운데 기준 돌출)."""
    p = M.new_part(name); doc["parts"].append(p)
    p["material"] = "트라이탄"   # 재질 한 곳(섞인 부품은 몸체 재질)
    _feat(p, "pad", "몸통", "몸통", ["컵", "컵 몸통", "본체"], {"d": "지름", "depth": "높이"},
          profile="circle", d="=cup_d", depth="=cup_h")
    _feat(p, "shell", "벽", "벽", ["살두께", "컵 벽"], {"t": "두께"}, t="=wall", open=">Z")
    s = _sk_poly([(39, 25), (62, 25), (62, 90), (39, 90), (39, 84), (56, 84), (56, 31), (39, 31)])
    xin, xout, xmid = "=cup_d/2 - wall/2", "=cup_d/2 + handle_w", "=cup_d/2 + handle_w - handle_t"
    for i, x in ((0, xin), (1, xout), (2, xout), (3, xin), (4, xin), (5, xmid), (6, xmid), (7, xin)):
        s.add("x", i, x)
    for i, z in ((0, "=cup_h*0.2"), (1, "=cup_h*0.2"), (2, "=cup_h*0.8"), (3, "=cup_h*0.8"),
                 (4, "=cup_h*0.8 - handle_t"), (5, "=cup_h*0.8 - handle_t"), (6, "=cup_h*0.2 + handle_t"), (7, "=cup_h*0.2 + handle_t")):
        s.add("y", i, z)
    sk = _sketch(p, "XZ", s, "손잡이 단면")
    _feat(p, "pad", "손잡이", "손잡이", ["핸들", "잡이", "컵 손잡이"], {}, sketch=sk["id"], depth="=handle_t", mid=1.0)
    return p


def _mates(doc, names):
    """착즙기 조립 구속(juicer_parts.add_mates 와 같음) — 부품 이름으로."""
    d, s, c, l = names["드럼"], names["스트레이너"], names["스크류"], names["뚜껑"]
    doc.setdefault("mates", []).extend([
        {"type": "coaxial", "base": d, "move": s, "gap": 0.0},
        {"type": "offset", "base": d, "move": s, "gap": "=-(drum_h - wall)"},
        {"type": "coaxial", "base": d, "move": c, "gap": 0.0},
        {"type": "offset", "base": d, "move": c, "gap": "=-(drum_h - wall) + wall"},
        {"type": "coaxial", "base": d, "move": l, "gap": 0.0},
        {"type": "stack", "base": d, "move": l, "gap": 0.0},
    ])


def _set(doc):
    for f in (_drum, _strainer, _screw, _lid):
        f(doc)
    _mates(doc, {n: n for n in ("드럼", "스트레이너", "스크류", "뚜껑")})


# ───────── 틀 표 ─────────
def _P(name, label, default, lo, hi, unit="mm"):
    return {"name": name, "label": label, "unit": unit, "default": default, "min": lo, "max": hi}


_WALL = _P("wall", "벽 두께", 2.5, 1.5, 4.0)
TEMPLATES = [
    {"name": "드럼", "desc": "착즙 드럼 — 원통 컵 · 안쪽 리브 · 바닥 배수 구멍 · 축 구멍", "build": _drum,
     "params": [_P("drum_d", "드럼 지름", 78.0, 60.0, 160.0), _P("drum_h", "드럼 높이", 90.0, 50.0, 200.0), _WALL,
                _P("rib_n", "리브 개수", 8, 3, 16, "개"), _P("drain_n", "배수 구멍 개수", 12, 4, 24, "개"),
                _P("drain_d", "배수 구멍 지름", 4.0, 2.0, 6.0), _P("axle_d", "축 구멍 지름", 12.0, 6.0, 20.0)]},
    {"name": "스크류", "desc": "착즙 스크류 — 축 + 나선 날(피치 파라미터) · 필렛 · 모따기", "build": _screw,
     "params": [_P("pitch", "날 피치", 14.0, 8.0, 30.0), _P("screw_d", "날 바깥 지름", 40.0, 24.0, 80.0),
                _P("screw_h", "스크류 높이", 70.0, 40.0, 160.0)]},
    {"name": "스트레이너", "desc": "거름망 — 원통 컵 옆벽에 거름 구멍(둘레 × 단)", "build": _strainer,
     "params": [_P("strainer_d", "스트레이너 지름", 48.0, 30.0, 110.0), _P("strainer_h", "스트레이너 높이", 70.0, 40.0, 160.0),
                _P("wall", "벽 두께", 2.5, 1.0, 4.0), _P("mesh_d", "거름 구멍 지름", 2.0, 1.0, 4.0),
                _P("mesh_n", "둘레 구멍 수(반 바퀴)", 12, 4, 24, "개"), _P("mesh_rows", "구멍 단 수", 5, 1, 10, "단")]},
    {"name": "뚜껑", "desc": "돔 뚜껑 — 회전체 · 아래 열린 속 비우기 · 윗면 투입구", "build": _lid,
     "params": [_P("drum_d", "맞물릴 드럼 지름", 78.0, 60.0, 160.0), _WALL,
                _P("feed_d", "투입구 지름", 22.0, 10.0, 30.0), _P("feed_x", "투입구 위치(중심에서)", 15.0, 0.0, 20.0)]},
    {"name": "착즙기 4종 세트", "desc": "드럼 · 스트레이너 · 스크류 · 뚜껑 + 조립 구속 — 스크류 치수에서 나머지가 따라온다", "build": _set,
     "params": [_P("pitch", "날 피치", 14.0, 8.0, 30.0), _P("screw_d", "스크류 날 바깥 지름", 40.0, 24.0, 70.0),
                _P("screw_h", "스크류 높이", 70.0, 40.0, 140.0), _P("gap", "날 ~ 스트레이너 틈", 1.5, 0.5, 5.0), _WALL,
                _P("rib_n", "드럼 리브 개수", 8, 3, 16, "개"), _P("drain_n", "배수 구멍 개수", 12, 4, 24, "개"),
                _P("drain_d", "배수 구멍 지름", 4.0, 2.0, 6.0), _P("axle_d", "축 구멍 지름", 12.0, 6.0, 20.0),
                _P("mesh_d", "거름 구멍 지름", 2.0, 1.0, 4.0), _P("mesh_n", "거름 구멍 둘레 수(반 바퀴)", 12, 4, 24, "개"),
                _P("mesh_rows", "거름 구멍 단 수", 5, 1, 10, "단"),
                _P("feed_d", "투입구 지름", 22.0, 10.0, 30.0), _P("feed_x", "투입구 위치(중심에서)", 15.0, 0.0, 20.0)],
     "derived": [("strainer_d", "screw_d + 2*gap + 2*wall", "스트레이너 지름"), ("strainer_h", "screw_h", "스트레이너 높이"),
                 ("drum_d", "strainer_d + 30", "드럼 지름"), ("drum_h", "screw_h + 20", "드럼 높이")]},
    {"name": "받침 트레이", "desc": "판금 받침 트레이 — 사각 바닥판 · 네 변 플랜지 · 가운데 물 빠짐 구멍(스테인리스)", "build": _tray,
     "params": [_P("tray_w", "트레이 가로", 160.0, 80.0, 400.0), _P("tray_l", "트레이 세로", 120.0, 60.0, 300.0),
                _P("tray_t", "판 두께", 1.0, 0.5, 3.0), _P("tray_h", "테두리 높이", 15.0, 5.0, 50.0),
                _P("tray_hole", "물 빠짐 구멍 지름(0 = 없음)", 10.0, 0.0, 40.0)]},
    {"name": "회전솔", "desc": "회전솔(브러시) — 위 · 아래 고리와 솔대, 안쪽으로 난 실리콘 솔이 드럼 안벽을 닦는다", "build": _brush,
     "params": [_P("brush_d", "회전솔 지름", 72.0, 50.0, 160.0), _P("brush_h", "회전솔 높이", 80.0, 40.0, 200.0),
                _P("ring_w", "고리 폭", 4.0, 2.0, 8.0), _P("ring_h", "고리 높이", 6.0, 3.0, 12.0),
                _P("arm_n", "솔대 개수", 2, 2, 6, "개"), _P("wiper_l", "솔 길이(안쪽으로)", 5.0, 2.0, 10.0),
                _P("wiper_t", "솔 두께", 1.2, 0.6, 3.0)]},
    {"name": "착즙통 받침", "desc": "착즙통 받침 — 얕은 접시 · 가운데 축 구멍 · 가장자리 주스 출구", "build": _bowl_base,
     "params": [_P("base_d", "받침 지름", 110.0, 80.0, 200.0), _P("base_h", "받침 높이", 25.0, 12.0, 50.0), _WALL,
                _P("axle_d", "축 구멍 지름", 14.0, 8.0, 24.0), _P("out_d", "주스 출구 지름", 10.0, 5.0, 20.0)]},
    {"name": "주스 컵", "desc": "주스 컵 — 위가 열린 원통 · 옆 「ㄷ」 손잡이", "build": _cup,
     "params": [_P("cup_d", "컵 지름", 80.0, 60.0, 120.0), _P("cup_h", "컵 높이", 110.0, 60.0, 180.0),
                _P("wall", "벽 두께", 2.0, 1.2, 4.0), _P("handle_w", "손잡이 폭(컵 밖으로)", 22.0, 12.0, 35.0),
                _P("handle_t", "손잡이 굵기", 8.0, 5.0, 12.0)]},
]
_BY = {t["name"]: t for t in TEMPLATES}
_ALIAS = {"세트": "착즙기 4종 세트", "착즙기": "착즙기 4종 세트", "착즙기 세트": "착즙기 4종 세트", "트레이": "받침 트레이",
          "판금 트레이": "받침 트레이", "판금 받침 트레이": "받침 트레이", "거름망": "스트레이너",
          "브러시": "회전솔", "회전 브러시": "회전솔", "솔": "회전솔", "받침": "착즙통 받침", "착즙통받침": "착즙통 받침",
          "컵": "주스 컵", "주스컵": "주스 컵"}


def list():   # noqa: A001 — 곽두팔 님이 정한 이름(L.list())
    """틀 목록(빌드 함수는 빼고). 화면 · AI 가 그대로 보여 준다."""
    return [{"name": t["name"], "desc": t["desc"], "params": copy.deepcopy(t["params"]),
             "derived": [{"name": n, "expr": e, "label": lb} for n, e, lb in t.get("derived", [])]} for t in TEMPLATES]


def get(name):
    t = _BY.get(name) or _BY.get(_ALIAS.get(str(name).strip(), ""))
    if t is None:
        raise ValueError(f"없는 틀: {name} (있는 것: {', '.join(_BY)})")
    return t


def values(name, **vals):
    """기본값 + 넣은 값 → {파라미터 이름: 값}. 이름은 drum_d · 「드럼 지름」 · 「드럼지름」 다 받는다. 범위 밖 · 모르는 이름 · 숫자 아님은 ValueError."""
    t = get(name)
    rows = {r["name"]: r for r in t["params"]}
    by_label = {T._norm(r["label"]): r["name"] for r in t["params"]}
    out = {r["name"]: r["default"] for r in t["params"]}
    for k, v in vals.items():
        key = k if k in rows else by_label.get(T._norm(k))
        if key is None:
            raise ValueError(f"{t['name']} 에 없는 값: {k} (있는 것: {', '.join(r['label'] for r in t['params'])})")
        r = rows[key]
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{r['label']} 값이 숫자가 아닙니다: {v}") from None
        if not (r["min"] - 1e-9 <= x <= r["max"] + 1e-9):
            raise ValueError(f"{r['label']} {x:g}{r['unit']} 은 범위 밖입니다({r['min']:g} ~ {r['max']:g}{r['unit']})")
        if r["unit"] in ("개", "단") and x != int(x):
            raise ValueError(f"{r['label']} 은 정수여야 합니다: {x:g}")
        out[key] = int(x) if r["unit"] in ("개", "단") else x
    return out


def make(name, **vals):
    """틀 → 새 문서. 파라미터 표에 값(+ 세트는 따라오는 식)이 들어가고, 부품은 그 이름만 쓴다."""
    t = get(name)
    v = values(t["name"], **vals)
    doc = M.new_doc(); doc["parts"] = []
    for r in t["params"]:
        doc["params"].append({"name": r["name"], "expr": f"{v[r['name']]:g}", "label": r["label"], "unit": r["unit"],
                              "min": r["min"], "max": r["max"]})
    for n, e, lb in t.get("derived", []):
        doc["params"].append({"name": n, "expr": e, "label": lb, "unit": "mm"})
    t["build"](doc)
    check_materials(doc)
    T.auto_tag(doc)
    doc["library"] = [{"template": t["name"], "values": v, "parts": [p["name"] for p in doc["parts"]]}]
    return doc


def check_materials(doc):
    """부품 재질이 PLM 밀도 표(hutia_plm.density)에 없으면 ValueError — 무게 · 해석이 기본값으로 몰래 바뀌지 않게."""
    import hutia_plm as P
    for p in doc["parts"]:
        m = p.get("material")
        if P.density(m) is None:
            raise ValueError(f"{p['name']} 재질 「{m}」 이 PLM 밀도 표에 없습니다")


# 세트에 넣을 때 자리: "fit" = 세트 안에 조립 구속으로, "separate" = 따로 놓이는 부품(조립도엔 안 그리고 부품 표에만)
FIT = {"회전솔": "fit", "주스 컵": "separate", "착즙통 받침": "separate", "받침 트레이": "separate"}


def _find_set(doc):
    """드럼이 든 세트(library 항목, 부품 2개 이상) — 없으면 None."""
    names = {p["name"] for p in doc["parts"]}
    for e in doc.get("library", []):
        ps = [n for n in e.get("parts", []) if n in names]
        if len(ps) > 1 and any(n.startswith("드럼") for n in ps):
            return e
    return None


def _fit_into_set(doc, e, tname, parts, ren):
    """넣은 부품을 세트 아래로(BOM 들여쓰기 · 세트 무게 합) + 회전솔은 드럼 안 자리에 조립 구속."""
    how = FIT.get(tname)
    if not how:
        return None
    e["parts"].extend(n for n in parts if n not in e["parts"])
    byname = {p["name"]: p for p in doc["parts"]}
    if how == "separate":
        for n in parts:
            byname[n]["separate"] = True
        return how
    drum = next(n for n in e["parts"] if n.startswith("드럼"))
    sr = e.get("renamed", {})
    g = lambda k: sr.get(k, k)
    for n in parts:
        byname[n]["placement"]["x"] = 0.0
        doc.setdefault("mates", []).extend([
            {"type": "coaxial", "base": drum, "move": n, "gap": 0.0},
            {"type": "offset", "base": drum, "move": n, "gap": f"=-({g('drum_h')} - {g('wall')})"}])
    if tname == "회전솔":   # 드럼 안 리브 안쪽 ~ 스트레이너 바깥 사이에 맞춘 지름 · 높이 · 솔 길이(양쪽 0.5mm 틈)
        q = lambda k: ren.get(k, k)
        sd = g("strainer_d") if any(r["name"] == g("strainer_d") for r in doc["params"]) else None
        want = {q("brush_d"): f"{g('drum_d')} - 2*{g('wall')} - 2*6 - 1",          # 드럼 리브(안벽에서 6mm) 안쪽
                q("brush_h"): f"{g('drum_h')} - {g('wall')} - 4"}
        if sd:
            want[q("wiper_l")] = f"({q('brush_d')})/2 - {q('ring_w')} - {sd}/2 - 0.5"   # 솔 끝이 스트레이너에 0.5mm 앞까지
        for r in doc["params"]:
            if r["name"] in want:
                r["expr"] = want[r["name"]]
    return how


# ───────── 지금 문서에 넣기 ─────────
_IDENT = r"(?<![\w가-힣]){}(?![\w가-힣])"


def _rename_exprs(x, ren, top=False):
    """안의 「=식」 글(top=True 면 맨 글도)에서 파라미터 이름 바꾸기."""
    if isinstance(x, dict):
        return {k: _rename_exprs(v, ren) for k, v in x.items()}
    if isinstance(x, (tuple, type([]))):
        return [_rename_exprs(v, ren) for v in x]
    if isinstance(x, str) and (top or x.strip().startswith("=")):
        for a, b in ren.items():
            x = re.sub(_IDENT.format(re.escape(a)), b, x)
    return x


def _free(name, used, sep):
    """겹치지 않는 이름 — 부품은 「드럼 2」, 파라미터는 「drum_d_b」(숫자를 붙이면 「drum_d_2 100으로」 를 말 명령이 2 로 읽는다)."""
    if name not in used:
        return name
    if sep == "_":
        for c in "bcdefghijklmnopqrstuvwxyz":
            if f"{name}_{c}" not in used:
                return f"{name}_{c}"
    i = 2
    while f"{name}{sep}{i}" in used:
        i += 1
    return f"{name}{sep}{i}"


def insert(doc, name, into_set=False, **vals):
    """지금 문서에 틀의 부품을 더한다. 부품 이름이 겹치면 「드럼 2」, 파라미터 이름이 겹치면 「drum_d_b」 로(식도 같이).
    문서가 빈 부품 하나뿐이면 그 자리를 쓴다. 새 부품은 기존 부품 옆(x 방향)에 놓는다. 반환 {"parts", "params": {옛: 새}, "template", "fit"}.
    문서에 드럼 세트가 있고 into_set=True 면(기본 False — 따로 넣는 단품은 세트 밖) FIT 대로 세트 아래에 넣는다(회전솔 = 드럼 안 조립 구속, 주스 컵 = 별도 부품)."""
    new = make(name, **vals)
    used_p = {r["name"] for r in doc.get("params", [])}
    ren = {}
    for r in new["params"]:
        nn = _free(r["name"], used_p | set(ren.values()), "_")
        if nn != r["name"]:
            ren[r["name"]] = nn
    if len(doc["parts"]) == 1 and not doc["parts"][0]["features"] and not doc["parts"][0].get("sheet"):
        doc["parts"] = []
    used_n = {p["name"] for p in doc["parts"]}
    pren = {}
    for p in new["parts"]:
        nn = _free(p["name"], used_n | set(pren.values()), " ")
        pren[p["name"]] = nn
    shift = 0.0
    if doc["parts"]:
        shift = max(p["placement"].get("x", 0.0) for p in doc["parts"]) + 200.0
    for r in new["params"]:
        r = dict(r, name=ren.get(r["name"], r["name"]), expr=_rename_exprs(r["expr"], ren, top=True))
        doc.setdefault("params", []).append(r)
    for p in new["parts"]:
        p = _rename_exprs(p, ren); p["name"] = pren[p["name"]]
        p["placement"]["x"] = p["placement"].get("x", 0.0) + shift
        doc["parts"].append(p)
    for m in new.get("mates", []):
        m = _rename_exprs(m, ren); m["base"] = pren.get(m["base"], m["base"]); m["move"] = pren.get(m["move"], m["move"])
        doc.setdefault("mates", []).append(m)
    ent = dict(new["library"][0], parts=[pren[n] for n in new["library"][0]["parts"]], renamed=ren)
    st = _find_set(doc) if into_set else None
    doc.setdefault("library", []).append(ent)
    fit = _fit_into_set(doc, st, ent["template"], ent["parts"], ren) if st is not None else None
    if fit:
        ent["in_set"] = st.get("template")
    T.auto_tag(doc)
    return {"parts": ent["parts"], "params": ren, "template": ent["template"], "fit": fit}


# ───────── 미리 보기(선 그림 — VTK 없이) ─────────
def preview_lines(doc, direction=(1.0, -1.0, 0.8), xdir=(1.0, 1.0, 0.0)):
    """문서를 다시 만들어 비스듬히 본 선 목록 [[(x, y)…]…]과 오류 목록. 화면 · 시험에서 그림으로 그린다."""
    import cadquery as cq
    d2 = copy.deepcopy(doc)
    built, env, perrs, merrs = M.rebuild_doc(d2)   # d2 의 자리 = 조립 구속으로 맞춘 자리
    errs = [str(e) for e in (perrs or {}).values()] + [str(e) for b in built for e in b[1].values()] + [str(e) for e in (merrs or {}).values()]
    shapes = [M.placed(p, b[0]).val() for p, b in zip(d2["parts"], built) if b[0] is not None]
    if not shapes:
        return [], errs or ["만든 입체가 없습니다"]
    comp = cq.Compound.makeCompound(shapes)
    return M._project(comp.wrapped, direction, xdir), errs


# 가전 공통 부품(나사 보스 · 스냅핏 · O-링 홈 · 베어링 자리 · 커플링 · 코드 부싱 · 고무발) — 박철중 2026-12-11
try:
    import hutia_library_common  # noqa: F401,E402 — 틀 표에 더한다
except Exception:
    import traceback; traceback.print_exc()

# 원액기 몸통 틀(원액기 세트 · 하우징 · 착즙통 · 호퍼 · 뚜껑) — 주철민 2026-12-11
try:
    import hutia_library_juicer  # noqa: F401,E402 — 틀 표에 더한다
except Exception:
    import traceback; traceback.print_exc()

# 원액기 회전부 틀(스크류 · 스트레이너 · 회전솔 · 원액기 회전부) — 김일 2026-12-11
try:
    import hutia_juicer_rotor  # noqa: F401,E402 — 원액기 회전부 틀(김일)
except Exception:
    import traceback; traceback.print_exc()

# 원액기 회전부 틀(스크류 · 스트레이너 · 회전솔 · 원액기 회전부) — 김일 2026-12-11
try:
    import hutia_juicer_rotor  # noqa: F401,E402 — 원액기 회전부 틀(김일)
except Exception:
    import traceback; traceback.print_exc()
