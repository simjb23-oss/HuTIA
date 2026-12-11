# 휴티아 회전체 — 원액기 스크류 같은 나선 날 · 원뿔 몸통 (담당: 주철민)
# hutia_model 에 작업 종류 「helix_blade(나선 날)」 · 「spline(스플라인 · 잔 이)」을 더한다(맨 끝 import 한 줄로 등록, 모델 파일은 그 한 줄만).
#   나선 날 = 축 단면(안쪽 두께 t_root · 바깥 두께 t_tip 사다리꼴)을 나선을 따라 여러 장 세우고 로프트.
#   아래→위로 바뀌는 것: 심 반지름 core_r0→core_r1 · 날 바깥 반지름 outer_r0→outer_r1 · 피치 pitch0→pitch1(곧게 바뀜).
#   starts = 날 줄 수(2줄이면 180° 돌린 날 하나 더), hand = 1 오른나사 / -1 왼나사, phase = 시작 각도(°).
# 모든 값은 파라미터 식("=pitch*2")을 받는다 — 치수를 고치면 피처 트리가 다시 만든다.
import math
import cadquery as cq

DEFAULTS = {"z": 0.0, "height": 60.0, "core_r0": 10.0, "core_r1": 10.0, "outer_r0": 20.0, "outer_r1": 20.0,
            "pitch0": 14.0, "pitch1": 14.0, "t_root": 4.0, "t_tip": 2.0, "starts": 1.0, "hand": 1.0, "phase": 0.0,
            "overlap": 0.5, "per_turn": 12.0}
TAG = ("나선 날", ["스크류 날", "나선 리브", "날개 나선", "날개", "나선"],
       {"z": "시작 높이", "height": "높이", "pitch0": "아래 피치", "pitch1": "위 피치", "outer_r0": "아래 날 반지름", "outer_r1": "위 날 반지름",
        "core_r0": "아래 심 반지름", "core_r1": "위 심 반지름", "starts": "날 수", "hand": "나선 방향",
        "t_root": "뿌리 두께", "t_tip": "끝 두께", "phase": "시작각"})


def turns(height, pitch0, pitch1):
    """높이 동안 감기는 바퀴 수(피치가 곧게 바뀔 때 dθ/dz = 2π/p(z) 를 적분)."""
    if abs(pitch1 - pitch0) < 1e-9:
        return height / pitch0
    return height / (pitch1 - pitch0) * math.log(pitch1 / pitch0)


def theta(zl, height, pitch0, pitch1):
    """아래에서 zl 만큼 올라갔을 때 돈 각도(라디안)."""
    if abs(pitch1 - pitch0) < 1e-9:
        return 2 * math.pi * zl / pitch0
    p = pitch0 + (pitch1 - pitch0) * zl / height
    return 2 * math.pi * height / (pitch1 - pitch0) * math.log(p / pitch0)


def _lerp(a, b, s):
    return a + (b - a) * s


def check(p):
    """값이 말이 되는지 — 틀리면 사람 말 한 줄로 RuntimeError."""
    if p["height"] <= 0:
        raise RuntimeError("나선 날 높이는 0보다 커야 합니다")
    if min(p["pitch0"], p["pitch1"]) <= 0:
        raise RuntimeError("피치는 0보다 커야 합니다")
    for e in ("0", "1"):
        if p["outer_r" + e] <= p["core_r" + e]:
            raise RuntimeError("날 바깥 반지름이 심 반지름보다 커야 합니다")
        if p["core_r" + e] < 0:
            raise RuntimeError("심 반지름은 0 이상이어야 합니다")
    if not (0 < p["t_tip"] and 0 < p["t_root"]):
        raise RuntimeError("날 두께는 0보다 커야 합니다")
    n = int(round(p["starts"]))
    if not 1 <= n <= 12:
        raise RuntimeError("날 수는 1~12 줄입니다")
    pmin = min(p["pitch0"], p["pitch1"])
    if p["t_root"] * n >= pmin:
        raise RuntimeError(f"날 뿌리 두께×날 수({p['t_root'] * n:g})가 피치({pmin:g})보다 커서 날끼리 겹칩니다")
    if turns(p["height"], p["pitch0"], p["pitch1"]) > 60:
        raise RuntimeError("바퀴 수가 60 을 넘습니다(피치를 키우세요)")


def blade(**kw):
    """나선 날 입체(cq.Solid) 하나 — 첫 날(start 0)."""
    p = dict(DEFAULTS); p.update(kw)
    check(p)
    return _blades(p)[0]


def _section(p, zl, ang):
    """zl 높이 · ang 각도에서 축을 품은 면에 세운 날 단면(닫힌 사다리꼴)."""
    s = zl / p["height"]
    ri = max(_lerp(p["core_r0"], p["core_r1"], s) - p["overlap"], 0.05)
    ro = _lerp(p["outer_r0"], p["outer_r1"], s)
    tr, tt = p["t_root"] / 2, p["t_tip"] / 2
    z = p["z"] + zl
    c, sn = math.cos(ang), math.sin(ang)
    pts = [(ri, z - tr), (ro, z - tt), (ro, z + tt), (ri, z + tr)]
    vs = [cq.Vector(r * c, r * sn, zz) for r, zz in pts]
    return cq.Wire.makePolygon(vs, close=True)


def _blades(p):
    h, p0, p1 = p["height"], p["pitch0"], p["pitch1"]
    hand = -1.0 if p.get("hand", 1) < 0 else 1.0
    n = int(round(p["starts"]))
    tr = turns(h, p0, p1)
    m = max(4, int(math.ceil(tr * max(p["per_turn"], 6))))
    out = []
    for k in range(n):
        a0 = math.radians(p["phase"]) + 2 * math.pi * k / n
        ws = []
        for i in range(m + 1):
            zl = h * i / m
            ws.append(_section(p, zl, a0 + hand * theta(zl, h, p0, p1)))
        out.append(cq.Solid.makeLoft(ws, False))
    return out


def blade_tool(p):
    """hutia_model 작업 「helix_blade」의 도구 입체(날 여러 줄을 합친 것)."""
    q = dict(DEFAULTS); q.update(p)
    check(q)
    bs = _blades(q)
    s = cq.Workplane(obj=bs[0])
    for b in bs[1:]:
        s = s.union(cq.Workplane(obj=b))
    return s


def screw_body(core_r0, core_r1, height, z=0.0, bottom=None, top=None):
    """원뿔 심(아래 core_r0 → 위 core_r1)을 회전으로. bottom/top 은 (반지름, 높이) 더 붙일 축 토막."""
    pts = [(0, z), (core_r0, z), (core_r1, z + height), (0, z + height)]
    w = cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))
    if bottom:
        w = w.union(cq.Workplane("XY").workplane(offset=z - bottom[1]).circle(bottom[0]).extrude(bottom[1]))
    if top:
        w = w.union(cq.Workplane("XY").workplane(offset=z + height).circle(top[0]).extrude(top[1]))
    return w


# ───────── 원본과 견주기(내 점검용 — 공식 채점기는 곽두팔) ─────────
def _points(shape, tol=0.2, step=0.4):
    """겉면 위 점들 — 삼각형마다 step 간격으로 고르게(긴 원통 면도 꼭짓점만 남지 않게)."""
    import numpy as np
    vs, tris = shape.tessellate(tol, 0.2)
    V = np.array([(v.x, v.y, v.z) for v in vs]); out = [V]
    for a, b, c in tris:
        A, B, C = V[a], V[b], V[c]
        n = int(max(np.linalg.norm(B - A), np.linalg.norm(C - A), np.linalg.norm(C - B)) / step)
        if n < 1:
            continue
        n = min(n, 200)
        i, j = np.mgrid[0:n + 1, 0:n + 1]; m = i + j <= n
        u, w = i[m] / n, j[m] / n
        out.append(A + np.outer(u, B - A) + np.outer(w, C - A))
    return np.vstack(out)


def compare(mine, ref, tol=0.2):
    """부피 차(%)와 겉면 최대 어긋남(mm, 양쪽 겉면에 고르게 뿌린 점끼리 — 오차는 step/2 안쪽). mine · ref 는 cq.Shape."""
    import numpy as np
    from scipy.spatial import cKDTree
    a, b = _points(mine, tol), _points(ref, tol)
    da = cKDTree(b).query(a)[0]; db = cKDTree(a).query(b)[0]
    va, vb = mine.Volume(), ref.Volume()
    return {"vol_mine": va, "vol_ref": vb, "vol_diff_pct": (va - vb) / vb * 100,
            "max_dev": float(max(da.max(), db.max())), "p95_dev": float(np.percentile(np.r_[da, db], 95))}


# ───────── 스플라인 · 잔 이 · 홈(원형으로 n개 되풀이한 사다리꼴 기둥) ─────────
# 안쪽 반지름 r_in 에서 폭 w_in(°), 바깥 r_out 에서 폭 w_out(°)인 사다리꼴을 z 부터 h 만큼 세워 n 개 돌려 놓는다.
# 축 바깥 홈(널링 · 스플라인 골)은 op=cut 로 r_in=골 밑, r_out=바깥보다 조금 크게. 구멍 안쪽 이는 op=union 로.
SPLINE = {"n": 24.0, "r_in": 8.0, "r_out": 9.0, "w_in": 6.0, "w_out": 6.0, "z": 0.0, "h": 10.0, "phase": 0.0, "cx": 0.0, "cy": 0.0}
SPLINE_TAG = ("스플라인", ["잔 이", "널링", "이", "홈"], {"n": "이 수", "r_in": "안 반지름", "r_out": "바깥 반지름",
              "w_in": "안쪽 폭", "w_out": "바깥 폭", "h": "길이", "phase": "시작각"})


def spline_tool(p):
    q = dict(SPLINE); q.update(p)
    n = int(round(q["n"]))
    if not 1 <= n <= 360:
        raise RuntimeError("이 수는 1~360 입니다")
    if not 0 <= q["r_in"] < q["r_out"]:
        raise RuntimeError("스플라인 안 반지름이 바깥 반지름보다 작아야 합니다")
    if q["h"] <= 0 or q["w_in"] <= 0 or q["w_out"] <= 0:
        raise RuntimeError("스플라인 길이 · 폭은 0보다 커야 합니다")
    if max(q["w_in"], q["w_out"]) * n >= 360:
        raise RuntimeError("이 폭×이 수가 360° 를 넘어 이끼리 겹칩니다")
    sols = []
    for k in range(n):
        a = math.radians(q["phase"] + 360.0 * k / n)
        pts = []
        for r, w in ((q["r_in"], -q["w_in"]), (q["r_out"], -q["w_out"]), (q["r_out"], q["w_out"]), (q["r_in"], q["w_in"])):
            t = a + math.radians(w / 2)
            pts.append(cq.Vector(q["cx"] + r * math.cos(t), q["cy"] + r * math.sin(t), q["z"]))
        f = cq.Face.makeFromWires(cq.Wire.makePolygon(pts, close=True))
        sols.append(cq.Solid.extrudeLinear(f, cq.Vector(0, 0, q["h"])))
    return cq.Workplane(obj=cq.Compound.makeCompound(sols))


# ───────── hutia_model 에 등록 ─────────
def register(M):
    if "helix_blade" in M.FEATURES:
        return
    M.FEATURES["helix_blade"] = ("나선 날", dict(DEFAULTS), True)
    M.FEATURES["spline"] = ("스플라인", dict(SPLINE), True)
    old = M._tool

    def _tool(f, p, ctx, solid):
        if f["type"] == "helix_blade":
            return blade_tool(p)
        if f["type"] == "spline":
            return spline_tool(p)
        return old(f, p, ctx, solid)
    M._tool = _tool
    try:
        import hutia_tags as T
        T.DEFAULT.setdefault("helix_blade", TAG)
        T.DEFAULT.setdefault("spline", SPLINE_TAG)
    except Exception:
        pass
