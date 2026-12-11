# 휴티아 스케치 보조선(카티아 Construction/Standard Element) — 조태산 2026-12-11, 곽두팔 배분 ④
# 보조선 = 중심선 · 기준선 · 기준 원처럼 구속(대칭 · 치수 · 일치 · 접함 …)에는 그대로 쓰지만 입체(돌출 · 포켓 · 회전 · 스윕 단면)에는 안 들어가는 도형.
# 선 · 원 · 호 · 스플라인 모두 보조선이 될 수 있다. 스케치 dict 에 "construct": [["l", 선 번호] · ["c", 원(호) 번호] · ["s", 스플라인 번호]…] 칸.
# 남의 파일은 고치지 않는다: import 하면 hutia_model._apply 를 감싸 스케치 작업을 만들 때 보조선을 윤곽에서 뺀다(김춘배 축선 hutia_sketch_axis 와 같은 방식 —
# 둘 다 붙으면 축선 · 보조선이 함께 빠진다). Sketch.to_dict · from_dict 에도 칸을 더한다.
#   construct_of(sk)              보조선 표 집합 {("l", i), …}
#   set_construct(sk, refs, on)   도형 표 목록을 보조선으로(또는 보통 선으로)
#   add_construct_line(sk, x0, y0, x1, y1)  보조선 선을 그린다 → 선 번호
#   profile_refs(sk)              윤곽에 들어가는 도형 표(보조선 뺀 것)
#   hide(sk)                      sk.curves 가 보조선을 빼고 주게(스케치 작업 계산 때 자동)
#   remap(construct, …)           선 · 원 · 스플라인을 지워 번호가 당겨질 때 보조선 번호 맞추기(화면 모듈이 쓴다)
# 붙이는 줄(hutia_app, hutia_sketch_axis_ui 다음): import hutia_sketch_construct, hutia_sketch_construct_ui
import hutia_model as M
from hutia_sketch import Sketch

KINDS = ("l", "c", "s")


def _norm(refs, sk=None):
    out = set()
    for r in refs or []:
        k, i = r[0], int(r[1])
        if k not in KINDS:
            raise ValueError(f"보조선이 될 수 없는 도형: {r} (선 l · 원 c · 스플라인 s)")
        if sk is not None:
            n = {"l": len(sk.lines), "c": len(sk.circles), "s": len(sk.splines)}[k]
            if not 0 <= i < n:
                continue
        out.add((k, i))
    return out


def construct_of(sk):
    return set(getattr(sk, "construct", ()) or ())


def set_construct(sk, refs, on=True):
    refs = _norm(refs)
    for k, i in refs:
        n = {"l": len(sk.lines), "c": len(sk.circles), "s": len(sk.splines)}[k]
        if not 0 <= i < n:
            raise ValueError(f"{k}{i} 이(가) 없습니다")
    cur = construct_of(sk)
    sk.construct = (cur | refs) if on else (cur - refs)
    return sk


def add_construct_line(sk, x0, y0, x1, y1):
    if abs(x1 - x0) + abs(y1 - y0) < 1e-12:
        raise ValueError("보조선의 두 점이 같습니다")
    i = sk.line(x0, y0, x1, y1)
    sk.construct = construct_of(sk) | {("l", i)}
    return i


def add_construct_circle(sk, cx, cy, r):
    i = sk.circle(cx, cy, r)
    sk.construct = construct_of(sk) | {("c", i)}
    return i


def profile_refs(sk):
    cs = construct_of(sk)
    return [r for r in sk.refs() if r not in cs]


def hide(sk):
    """sk.curves 가 보조선을 빼고 주게 한다. only 를 준 곳(스윕 길 · 단면 고르기)은 고른 것 중 보조선만 뺀다.
    이미 다른 모듈(축선)이 sk.curves 를 감쌌으면 그 위에 감싼다."""
    cs = construct_of(sk)
    if not cs or getattr(sk, "_construct_hidden", False):
        return sk
    prev = sk.curves   # 인스턴스(축선이 감싼 것) 또는 클래스 메서드
    keep = profile_refs(sk)

    def curves(splines=False, only=None):
        if only:
            only = [r for r in only if (r[0], int(r[1])) not in cs]
        else:
            only = keep
        if not only:
            return []
        return prev(splines=splines, only=only)

    sk.curves = curves
    sk._construct_hidden = True
    return sk


def remap(construct, n_lines, n_circles, n_splines, dl=(), dc=(), ds=()):
    """지운 선 dl · 원 dc · 스플라인 ds 를 빼고 당겨진 번호로 보조선 표를 다시 맞춘다(지운 보조선은 뺀다)."""
    maps = {"l": {o: k for k, o in enumerate(i for i in range(n_lines) if i not in dl)},
            "c": {o: k for k, o in enumerate(i for i in range(n_circles) if i not in dc)},
            "s": {o: k for k, o in enumerate(i for i in range(n_splines) if i not in ds)}}
    return {(k, maps[k][i]) for k, i in construct if i in maps[k]}


# ───────── 저장 칸 ─────────
if "construct" not in Sketch().to_dict():
    _o_to, _o_from = Sketch.to_dict, Sketch.from_dict.__func__

    def _to_dict(self):
        d = _o_to(self)
        cs = construct_of(self)
        if cs:
            d["construct"] = [list(r) for r in sorted(cs)]
        return d

    def _from_dict(cls, d, env=None):
        s = _o_from(cls, d, env=env)
        s.construct = _norm(d.get("construct"), s)
        return s

    Sketch.to_dict = _to_dict
    Sketch.from_dict = classmethod(_from_dict)


# ───────── hutia_model 에 끼우기 ─────────
_orig_apply = M._apply


def _apply(solid, f, ctx):
    out = _orig_apply(solid, f, ctx)
    if f["type"] == "sketch" and f["id"] in ctx.get("sketches", {}):
        sk, _plane = ctx["sketches"][f["id"]]
        sk.construct = _norm(f["params"].get("sk", {}).get("construct"), sk)
        hide(sk)
    return out


if not getattr(M, "_sketch_construct_installed", False):
    M._apply = _apply
    M._sketch_construct_installed = True
