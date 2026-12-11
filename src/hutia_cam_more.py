# 휴티아 가공(CAM) 보강 — 카티아 Prismatic Machining 쪽. hutia_cam(1차)는 그대로 두고 그 위에 얹는다.
#   들어 있는 것
#     1) 공구 표 TOOLS(평엔드밀 · 볼 · 드릴 · 챔퍼) · 재질 표 MATERIALS(AL6061 · SUS304 · POM · ABS) · cutting(tool, mat) 절삭 조건 추천
#     2) pocket()   2.5D 포켓 — 닫힌 윤곽(+섬) 안 지그재그 / 윤곽 평행 오프셋, 단차 깊이 나눔, 진입 나선(helix) · 경사(ramp)
#     3) profile()  윤곽 — 바깥 / 안쪽, 공구 반경 보정(CAM 계산 · 기계 G41), 탭 남기기
#     4) facing()   면 가공
#     5) find_holes() · drilling()  구멍 자동 인식(Z축 원통) · G81 / G83(펙) · 스폿(챔퍼 공구)
#     6) Stock      소재 블록 높이맵(0.5mm) 시뮬레이션 — 제거 부피 · 남은 소재 · 과삭(설계 높이맵 비교) · 급속 이송 충돌
#        cycle_time() 가공 시간 추정(절삭 / 급속 / 공구 교환)
#     7) post()     G코드 후처리(Fanuc: N 번호, T M06, G43 H, S M03, M08, 안전 높이, G28 복귀)
#   좌표: 부품 좌표(mm), 경로 = 공구 끝 중심점. 움직임 = (g, x, y, z, f) — g 0 급속 / 1 절삭, f mm/min.
#   한계: 3축 2.5D 만 · 원호도 짧은 직선(G01) · 포켓 오프셋은 거리장(격자 0.05mm 안팎) 등고선이라 ±0.05mm.
import math
import numpy as np
import cadquery as cq
import hutia_cam as C0

RAPID = 5000.0       # 급속 이송 어림 (mm/min)
TOOL_CHANGE_S = 6.0  # 공구 교환 한 번 (초)
MAX_RPM = 24000

# ───────────────────────── 1) 공구 · 재질 표 ─────────────────────────
# kind: flat 평엔드밀 · ball 볼엔드밀 · drill 드릴(날끝 118°) · chamfer 챔퍼(90°)
TOOLS = {
    "EM3":   {"id": 1,  "name": "평엔드밀 D3 2날",   "kind": "flat",    "d": 3.0,  "flutes": 2, "angle": 0},
    "EM6":   {"id": 2,  "name": "평엔드밀 D6 3날",   "kind": "flat",    "d": 6.0,  "flutes": 3, "angle": 0},
    "EM10":  {"id": 3,  "name": "평엔드밀 D10 3날",  "kind": "flat",    "d": 10.0, "flutes": 3, "angle": 0},
    "EM12":  {"id": 4,  "name": "평엔드밀 D12 4날",  "kind": "flat",    "d": 12.0, "flutes": 4, "angle": 0},
    "FM50":  {"id": 5,  "name": "페이스밀 D50 5날",  "kind": "flat",    "d": 50.0, "flutes": 5, "angle": 0},
    "BM6":   {"id": 6,  "name": "볼엔드밀 R3 2날",   "kind": "ball",    "d": 6.0,  "flutes": 2, "angle": 0},
    "BM10":  {"id": 7,  "name": "볼엔드밀 R5 2날",   "kind": "ball",    "d": 10.0, "flutes": 2, "angle": 0},
    "DR3.3": {"id": 8,  "name": "드릴 D3.3(M4 탭)",  "kind": "drill",   "d": 3.3,  "flutes": 2, "angle": 118},
    "DR5":   {"id": 9,  "name": "드릴 D5",           "kind": "drill",   "d": 5.0,  "flutes": 2, "angle": 118},
    "DR6":   {"id": 10, "name": "드릴 D6",           "kind": "drill",   "d": 6.0,  "flutes": 2, "angle": 118},
    "DR6.6": {"id": 11, "name": "드릴 D6.6(M6 통과)", "kind": "drill",  "d": 6.6,  "flutes": 2, "angle": 118},
    "DR8":   {"id": 12, "name": "드릴 D8",           "kind": "drill",   "d": 8.0,  "flutes": 2, "angle": 118},
    "DR10":  {"id": 13, "name": "드릴 D10",          "kind": "drill",   "d": 10.0, "flutes": 2, "angle": 118},
    "CH10":  {"id": 14, "name": "챔퍼 D10 90°",      "kind": "chamfer", "d": 10.0, "flutes": 2, "angle": 90},
}

# 초경 공구 기준 어림. vc 절삭 속도(m/min) · fz_k 날당 이송 = fz_k × D (mm/날, 밀링) ·
# drill_vc / frev_k 드릴 회전당 이송 = frev_k × D · ap_k 절입 깊이 = ap_k × D · ae 옆 절입(stepover, ×D)
MATERIALS = {
    "AL6061": {"name": "알루미늄 6061", "vc": 300, "fz_k": 0.010, "drill_vc": 120, "frev_k": 0.020, "ap_k": 0.5,  "ae": 0.45, "coolant": True},
    "SUS304": {"name": "스테인리스 SUS304", "vc": 80, "fz_k": 0.004, "drill_vc": 45, "frev_k": 0.012, "ap_k": 0.2, "ae": 0.30, "coolant": True},
    "POM":    {"name": "POM(아세탈)", "vc": 250, "fz_k": 0.012, "drill_vc": 100, "frev_k": 0.025, "ap_k": 0.75, "ae": 0.50, "coolant": False},
    "ABS":    {"name": "ABS", "vc": 200, "fz_k": 0.012, "drill_vc": 80, "frev_k": 0.025, "ap_k": 0.5, "ae": 0.50, "coolant": False},
}

try:  # 공용 재질표(hutia_materials)의 나머지 재질(PPSU · PSU · PEEK · SAN · PCTG · STS316 …)을 보탠다 — 위 값은 그대로 둔다
    import hutia_materials as _HM; _HM.fill(MATERIALS, "cam")
except Exception:
    pass


def tool(key_or_d, kind="flat", flutes=None):
    """표에서 공구를 꺼낸다. 'EM6' 같은 이름 또는 지름(숫자)+종류. 표에 없는 지름이면 새로 만든다(id 50+)."""
    if isinstance(key_or_d, dict):
        return key_or_d
    if isinstance(key_or_d, str):
        return dict(TOOLS[key_or_d], key=key_or_d)
    d = float(key_or_d)
    for k, t in TOOLS.items():
        if t["kind"] == kind and abs(t["d"] - d) < 1e-6:
            return dict(t, key=k)
    ang = {"drill": 118, "chamfer": 90}.get(kind, 0)
    return {"id": 50 + int(round(d * 10)) % 49, "name": f"{kind} D{d:g}", "kind": kind, "d": d,
            "flutes": flutes or (2 if kind != "flat" else 3), "angle": ang, "key": f"{kind}{d:g}"}


def cutting(t, mat="AL6061"):
    """추천 절삭 조건: rpm · feed(mm/min) · plunge · ap(절입 깊이) · ae(stepover 비) · coolant.
    밀링 n = 1000·vc/(π·D), F = n·z·fz.  드릴 F = n·f_rev.  챔퍼는 유효 지름 D/2 로 회전수."""
    t = tool(t); m = MATERIALS[mat]; d = t["d"]
    if t["kind"] == "drill":
        rpm = min(MAX_RPM, 1000 * m["drill_vc"] / (math.pi * d))
        feed = rpm * m["frev_k"] * d
        return {"rpm": int(round(rpm)), "feed": round(feed), "plunge": round(feed), "ap": None, "ae": None,
                "coolant": m["coolant"], "peck": d if mat == "SUS304" else 1.5 * d}
    deff = d / 2 if t["kind"] == "chamfer" else d
    rpm = min(MAX_RPM, 1000 * m["vc"] / (math.pi * deff))
    fz = min(m["fz_k"] * d, 0.15)
    feed = rpm * t["flutes"] * fz
    return {"rpm": int(round(rpm)), "feed": round(feed), "plunge": round(feed * 0.3), "ap": round(m["ap_k"] * d, 2),
            "ae": m["ae"], "coolant": m["coolant"]}


def cutting_table(mats=None, keys=None):
    """재질 × 공구 추천 표(사람이 읽는 글)."""
    mats = mats or list(MATERIALS); keys = keys or list(TOOLS)
    L = [f"{'공구':<20}" + "".join(f"{MATERIALS[m]['name'][:10]:>22}" for m in mats)]
    for k in keys:
        row = f"{TOOLS[k]['name']:<20}"
        for m in mats:
            c = cutting(k, m)
            row += f"{('S%d F%d' % (c['rpm'], c['feed'])):>22}"
        L.append(row)
    return "\n".join(L)


# ───────────────────────── 기하 도우미 ─────────────────────────
def _poly(region, step=0.25):
    """cq.Wire · cq Workplane · 점 목록 → (N,2) 닫힌 다각형(첫 점 반복 없음)."""
    if isinstance(region, cq.Workplane):
        region = region.val()
    if isinstance(region, (cq.Wire, cq.Edge)):
        w = region if isinstance(region, cq.Wire) else cq.Wire.assembleEdges([region])
        P = np.asarray([(x, y) for x, y, _ in C0._pts(w, 0, step)])
        return P[:-1] if np.allclose(P[0], P[-1]) else P
    P = np.asarray(region, float)[:, :2]
    return P[:-1] if np.allclose(P[0], P[-1]) else P


def _wire(region):
    if isinstance(region, cq.Workplane):
        region = region.val()
    if isinstance(region, cq.Wire):
        return region
    P = _poly(region)
    return cq.Wire.makePolygon([cq.Vector(x, y, 0) for x, y in P], close=True)


def _signed_area(P):
    x, y = P[:, 0], P[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _orient(P, ccw):
    return P if (_signed_area(P) > 0) == ccw else P[::-1].copy()


def rounded_rect(w, h, r=0.0, cx=0.0, cy=0.0, n=16):
    """모서리 R 직사각형 다각형(반시계)."""
    if r <= 0:
        return np.asarray([(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)])
    pts = []
    for (sx, sy, a0) in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        ox, oy = cx + sx * (w / 2 - r), cy + sy * (h / 2 - r)
        for a in np.linspace(math.radians(a0), math.radians(a0 + 90), n + 1):
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return np.asarray(pts)


def circle(d, cx=0.0, cy=0.0, n=72):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.c_[cx + d / 2 * np.cos(a), cy + d / 2 * np.sin(a)]


class _Field:
    """영역(바깥 윤곽 − 섬) 안쪽 거리장. dist(p) = 가장 가까운 경계까지 거리(바깥은 0)."""

    def __init__(self, outer, islands=(), res=None):
        from matplotlib.path import Path
        from scipy.ndimage import distance_transform_edt
        self.outer = _poly(outer); self.islands = [_poly(i) for i in islands]
        lo = self.outer.min(0) - 1; hi = self.outer.max(0) + 1
        span = hi - lo
        self.res = res or max(0.04, float(np.sqrt(span[0] * span[1] / 2.5e6)))
        self.xs = np.arange(lo[0], hi[0] + self.res, self.res); self.ys = np.arange(lo[1], hi[1] + self.res, self.res)
        X, Y = np.meshgrid(self.xs, self.ys)
        q = np.c_[X.ravel(), Y.ravel()]
        m = Path(self.outer).contains_points(q)
        for isl in self.islands:
            m &= ~Path(isl).contains_points(q)
        self.mask = m.reshape(X.shape)
        # 화소 중심 거리 → 실제 경계까지: 반 칸 빼기
        self.D = np.maximum(distance_transform_edt(self.mask) * self.res - self.res / 2, 0) * self.mask
        self.area = float(self.mask.sum()) * self.res ** 2

    def dist(self, p):
        p = np.atleast_2d(p)
        i = np.clip(np.round((p[:, 1] - self.ys[0]) / self.res).astype(int), 0, len(self.ys) - 1)
        j = np.clip(np.round((p[:, 0] - self.xs[0]) / self.res).astype(int), 0, len(self.xs) - 1)
        return self.D[i, j]

    def level(self, d):
        """거리 d 등고선 → 닫힌 다각형 목록."""
        import contourpy
        gen = contourpy.contour_generator(self.xs, self.ys, self.D, line_type="Separate")
        out = []
        for L in gen.lines(d):
            if len(L) >= 4:
                P = L[:-1] if np.allclose(L[0], L[-1]) else L
                if abs(_signed_area(P)) > (self.res * 2) ** 2:
                    out.append(_simplify(P))
        return out

    def seg_ok(self, a, b, r, tol=0.06):
        n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (self.res * 2)) + 2)
        t = np.linspace(0, 1, n)[:, None]
        return bool((self.dist(np.asarray(a)[None, :2] * (1 - t) + np.asarray(b)[None, :2] * t) >= r - tol).all())


def _simplify(P, tol=0.005, closed=True):
    """직선에 가까운 점을 뺀다(편차 ≤ tol). 앞에서부터 욕심껏 늘리는 방식."""
    P = np.asarray(P)
    if len(P) < 4:
        return P
    keep = [0]; a = 0; n = len(P)
    j = a + 2
    while j < n:
        A = P[a]; Bp = P[j]; seg = Bp - A; L = math.hypot(*seg)
        mid = P[a + 1:j]
        dev = np.abs((mid[:, 0] - A[0]) * seg[1] - (mid[:, 1] - A[1]) * seg[0]) / L if L > 1e-12 else np.hypot(*(mid - A).T)
        if dev.max() > tol or j - a > 400:
            keep.append(j - 1); a = j - 1; j = a + 2
        else:
            j += 1
    keep.append(n - 1)
    return P[keep]


def _levels(z_top, z_bottom, step_down):
    return C0._levels(z_top, z_bottom, step_down)


def _plen(P, closed=True):
    Q = np.vstack([P, P[:1]]) if closed else P
    return float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum())


# ───────────────────────── 진입(나선 · 경사) ─────────────────────────
def _helix(c, rh, z_from, z_to, feed, ramp_deg=3.0, seg=24):
    """중심 c, 반지름 rh 나선으로 z_from → z_to. 경사 ramp_deg 이하. 다 내려가서 한 바퀴 더(바닥 평평하게) → 중심."""
    pitch = 2 * math.pi * rh * math.tan(math.radians(ramp_deg))
    turns = max(1.0, (z_from - z_to) / max(pitch, 1e-6))
    n = int(math.ceil(turns * seg))
    mv = [(1, c[0] + rh, c[1], z_from, feed)]
    for k in range(1, n + 1):
        a = 2 * math.pi * turns * k / n
        mv.append((1, c[0] + rh * math.cos(a), c[1] + rh * math.sin(a), z_from - (z_from - z_to) * k / n, feed))
    a_end = 2 * math.pi * turns
    for k in range(1, seg + 1):
        a = a_end + 2 * math.pi * k / seg
        mv.append((1, c[0] + rh * math.cos(a), c[1] + rh * math.sin(a), z_to, feed))
    mv.append((1, c[0], c[1], z_to, feed))
    return mv


def _ramp(P, z_from, z_to, feed, ramp_deg=3.0, closed=False):
    """경로 P 를 따라 경사 ramp_deg 로 내려가고, 바닥 높이에서 시작점으로 되돌아온다(그 사이도 깎음)."""
    need = (z_from - z_to) / math.tan(math.radians(ramp_deg))
    Q = np.vstack([P, P[:1]]) if closed else np.asarray(P)
    if len(Q) < 2 or _plen(Q, False) < 1e-6:
        return [(1, P[0][0], P[0][1], z_to, feed)]
    fwd = []; s = 0.0; i = 0; cur = Q[0]; zz = z_from
    mv = [(1, cur[0], cur[1], z_from, feed)]
    back = [cur]
    direction = 1; idx = 0; path = Q
    while s < need - 1e-9:
        nxt_i = idx + direction
        if nxt_i < 0 or nxt_i >= len(path):   # 끝에 닿으면 왔던 길로 되돌아(지그재그 경사)
            direction = -direction; nxt_i = idx + direction
        nxt = path[nxt_i]
        L = float(np.linalg.norm(nxt - cur))
        if s + L >= need:
            t = (need - s) / L; p = cur + (nxt - cur) * t
            mv.append((1, p[0], p[1], z_to, feed)); back.append(p); cur = p; s = need
            break
        s += L; zz = z_from - (z_from - z_to) * s / need
        mv.append((1, nxt[0], nxt[1], zz, feed)); back.append(nxt); cur = nxt; idx = nxt_i
        if len(mv) > 5000:
            break
    for p in back[::-1][1:]:
        mv.append((1, p[0], p[1], z_to, feed))
    return mv


def _enter(field, r, start, z_from, z_to, feed, entry, path, closed, ramp_deg=3.0):
    """start 지점(깊이 z_to)으로 들어가는 움직임. 나선이 안 들어가면 경사로."""
    if entry == "helix" and field is not None:
        rh = max(0.25 * 2 * r, 0.5)
        need = r + rh + 0.1
        if field.dist(start)[0] >= need:
            c = start
        else:  # 가장 넓은 곳 중 start 와 직선으로 이어지는 곳
            ok = field.D >= need
            c = None
            if ok.any():
                ii, jj = np.nonzero(ok)
                pts = np.c_[field.xs[jj], field.ys[ii]]
                order = np.argsort(np.hypot(pts[:, 0] - start[0], pts[:, 1] - start[1]))
                for k in order[:400:4]:
                    if field.seg_ok(pts[k], start, r):
                        c = pts[k]; break
        if c is not None:
            mv = [(0, c[0] + rh, c[1], z_from + 1.0, 0)] + _helix(c, rh, z_from, z_to, feed, ramp_deg)
            if math.hypot(c[0] - start[0], c[1] - start[1]) > 1e-6:
                mv.append((1, start[0], start[1], z_to, feed))
            return mv
    if entry == "plunge":
        return [(0, start[0], start[1], z_from + 1.0, 0), (1, start[0], start[1], z_to, feed)]
    return [(0, start[0], start[1], z_from + 1.0, 0)] + _ramp(np.asarray(path), z_from, z_to, feed, ramp_deg, closed)


def _op(kind, t, mat, moves, **kw):
    c = cutting(t, mat)
    d = {"type": kind, "tool": tool(t), "mat": mat, "rpm": kw.pop("rpm", c["rpm"]), "feed": kw.pop("feed", c["feed"]),
         "coolant": c["coolant"], "moves": moves}
    d.update(kw)
    return d


# ───────────────────────── 2) 포켓 ─────────────────────────
def pocket(outer, z_top, z_bottom, t="EM6", islands=(), mat="AL6061", strategy="zigzag", stepover=None, step_down=None,
           entry="helix", finish=True, angle=0.0, ramp_deg=3.0, feed=None):
    """2.5D 포켓. outer = 닫힌 윤곽(점 목록 · cq.Wire), islands = 남길 섬들.
    strategy 'zigzag'(지그재그, angle 도 방향) / 'offset'(윤곽 평행, 안에서 밖으로).
    step_down 기본 = 재질 추천 ap. entry 'helix' / 'ramp' / 'plunge'. finish = 마지막에 벽 따라 한 바퀴."""
    t = tool(t); c = cutting(t, mat); r = t["d"] / 2
    so = (stepover or c["ae"]) * t["d"]; sd = step_down or c["ap"]; F = feed or c["feed"]; Fr = round(F * 0.5)
    field = _Field(outer, islands)
    bounds = field.level(r)                      # 공구 중심이 갈 수 있는 경계(벽에서 r)
    if not bounds:
        return _op("pocket", t, mat, [], z_top=z_top, z_bottom=z_bottom, levels=[], note="공구가 안 들어감")
    clear = z_top + 2.0
    chains = _zigzag(field, bounds, r, so, angle) if strategy == "zigzag" else _offset_loops(field, r, so)
    levels = _levels(z_top, z_bottom, sd)
    mv = []; zprev = z_top
    for z in levels:
        for k, (P, closed) in enumerate(chains):
            mv += _enter(field, r, P[0], zprev, z, Fr, entry, P, closed, ramp_deg)
            Q = np.vstack([P, P[:1]]) if closed else P
            mv += [(1, x, y, z, F) for x, y in Q[1:]]
            mv.append((0, Q[-1][0], Q[-1][1], clear, 0))
        if finish:
            for B in bounds:
                B = _orient(B, ccw=True)  # 벽 안쪽 하향 절삭(climb): 반시계
                mv += [(0, B[0][0], B[0][1], clear, 0), (0, B[0][0], B[0][1], zprev + 1.0, 0), (1, B[0][0], B[0][1], z, Fr)]
                mv += [(1, x, y, z, F) for x, y in np.vstack([B[1:], B[:1]])]
                mv.append((0, B[0][0], B[0][1], clear, 0))
        zprev = z
    return _op("pocket", t, mat, mv, z_top=z_top, z_bottom=z_bottom, levels=levels, strategy=strategy, feed=F,
               _field=field, bounds=bounds, chains=len(chains), stepover=so, step_down=sd)


def _zigzag(field, bounds, r, so, angle=0.0):
    """경계 다각형들 안쪽을 가로줄로 채우고, 이웃 줄끼리 안쪽 직선으로 이어지면 잇는다. 돌려줌 [(점(N,2), closed)]."""
    th = math.radians(angle); ca, sa = math.cos(th), math.sin(th)
    rot = lambda P: np.c_[P[:, 0] * ca + P[:, 1] * sa, -P[:, 0] * sa + P[:, 1] * ca]
    unrot = lambda P: np.c_[P[:, 0] * ca - P[:, 1] * sa, P[:, 0] * sa + P[:, 1] * ca]
    B = [rot(b) for b in bounds]
    ymin = min(b[:, 1].min() for b in B); ymax = max(b[:, 1].max() for b in B)
    n = max(1, int(math.ceil((ymax - ymin) / so)))
    rows = []
    for k in range(n + 1):
        y = ymin + (ymax - ymin) * k / n
        y = min(max(y, ymin + 0.02), ymax - 0.02)
        xs = []
        for b in B:
            a = b; c = np.roll(b, -1, axis=0)
            m = ((a[:, 1] <= y) & (c[:, 1] > y)) | ((c[:, 1] <= y) & (a[:, 1] > y))
            t = (y - a[m, 1]) / (c[m, 1] - a[m, 1])
            xs += list(a[m, 0] + t * (c[m, 0] - a[m, 0]))
        xs.sort()
        rows.append([(xs[i], xs[i + 1], y) for i in range(0, len(xs) - 1, 2) if xs[i + 1] - xs[i] > 1e-3])
    used = [[False] * len(rw) for rw in rows]
    chains = []
    for k0 in range(len(rows)):
        for s0 in range(len(rows[k0])):
            if used[k0][s0]:
                continue
            pts = []; k, s, fwd = k0, s0, True
            while True:
                used[k][s] = True
                x0, x1, y = rows[k][s]
                seg = [(x0, y), (x1, y)] if fwd else [(x1, y), (x0, y)]
                pts += seg
                nxt = None
                if k + 1 < len(rows):
                    cand = sorted((j for j in range(len(rows[k + 1])) if not used[k + 1][j]),
                                  key=lambda j: abs((rows[k + 1][j][1] if fwd else rows[k + 1][j][0]) - seg[1][0]))
                    for j in cand:
                        e = rows[k + 1][j]
                        p2 = (e[1], e[2]) if fwd else (e[0], e[2])
                        if field.seg_ok(unrot(np.asarray([seg[1]]))[0], unrot(np.asarray([p2]))[0], r):
                            nxt = j; break
                if nxt is None:
                    break
                k, s, fwd = k + 1, nxt, not fwd
            chains.append((unrot(np.asarray(pts)), False))
    return chains


def _offset_loops(field, r, so):
    """윤곽 평행: 벽에서 r, r+so, r+2so … 등고선. 안쪽 고리부터(가운데서 시작) 바깥으로, 이어지면 이어서 한 사슬로."""
    loops = []; d = r
    while True:
        L = field.level(d)
        if not L:
            break
        loops.append([_orient(P, ccw=False) for P in L])  # 안쪽 → 시계(공구 오른쪽이 벽 쪽 = 하향)
        d += so
        if len(loops) > 2000:
            break
    flat = [P for lv in loops[::-1] for P in lv]
    chains = []; cur = None
    for P in flat:
        if cur is None:
            cur = list(P) + [P[0]]; continue
        end = np.asarray(cur[-1])
        j = int(np.argmin(np.hypot(P[:, 0] - end[0], P[:, 1] - end[1])))
        if field.seg_ok(end, P[j], r):
            R = np.vstack([P[j:], P[:j], P[j:j + 1]])
            cur += list(R)
        else:
            chains.append((np.asarray(cur), False)); cur = list(P) + [P[0]]
    if cur is not None:
        chains.append((np.asarray(cur), False))
    return chains


# ───────────────────────── 3) 윤곽 ─────────────────────────
def profile(region, z_top, z_bottom, t="EM6", side="outside", mat="AL6061", step_down=None, comp="cam",
            tabs=0, tab_w=4.0, tab_h=1.5, lead=None, stock_to_leave=0.0, feed=None):
    """윤곽 가공. side 'outside'(바깥으로 r) / 'inside'(안으로 r). 하향 절삭(바깥 시계 · 안 반시계).
    comp 'cam' = 경로를 오프셋해서 냄 / 'control' = 도면 윤곽 + G41 D(기계가 보정, 리드인 직선 포함).
    tabs = 남길 탭 수(맨 아래 tab_h 높이 · 폭 tab_w, 둘레에 고르게)."""
    t = tool(t); c = cutting(t, mat); r = t["d"] / 2
    sd = step_down or c["ap"]; F = feed or c["feed"]
    w = _wire(region)
    offs = C0._offset(w, r + stock_to_leave, grow=(side == "outside"))
    if not offs:
        return _op("profile", t, mat, [], z_top=z_top, z_bottom=z_bottom, levels=[], note="오프셋 실패(공구가 너무 큼)")
    ow = max(offs, key=C0._area)
    P = _simplify(_orient(_poly(ow, 0.25), ccw=(side == "inside")), 0.002)
    N = _simplify(_orient(_poly(w, 0.25), ccw=(side == "inside")), 0.002)
    # 시작점을 맞춤: 도면 윤곽 N 에서 P[0] 에 가장 가까운 점
    jn = int(np.argmin(np.hypot(N[:, 0] - P[0, 0], N[:, 1] - P[0, 1]))); N = np.vstack([N[jn:], N[:jn]])
    lead = lead if lead is not None else r + 2.0
    # 리드인: 시작점에서 경로 밖(공구 쪽)으로 lead 떨어진 점
    tan = P[1] - P[0]; tan /= np.linalg.norm(tan) + 1e-12
    # 바깥: 시계 진행에서 왼쪽이 바깥 / 안쪽: 반시계 진행에서 왼쪽이 안쪽(구멍 가운데) — 둘 다 '왼쪽'
    nrm = np.array([-tan[1], tan[0]])
    Q = np.vstack([P, P[:1]])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    perim = s[-1]
    tab_c = [perim * (k + 0.5) / tabs for k in range(tabs)] if tabs else []
    half = (tab_w + t["d"]) / 2
    levels = _levels(z_top, z_bottom, sd)
    clear = z_top + 2.0
    z_tab = z_bottom + tab_h
    mv = []; zprev = z_top
    for z in levels:
        L0 = P[0] + nrm * lead
        mv += [(0, L0[0], L0[1], clear, 0), (0, L0[0], L0[1], zprev + 1.0, 0), (1, L0[0], L0[1], z, round(F * 0.3)),
               (1, P[0][0], P[0][1], z, F)]
        if tabs and z < z_tab - 1e-9:
            # 탭 구간은 z_tab 으로 올림(경계에 점을 넣어 수직으로 오르내림)
            cuts = sorted([c0 - half for c0 in tab_c] + [c0 + half for c0 in tab_c])
            ss = np.unique(np.r_[s, [x for x in cuts if 0 < x < perim]])
            X = np.interp(ss, s, Q[:, 0]); Y = np.interp(ss, s, Q[:, 1])
            in_tab = lambda u: any(abs(u - c0) < half - 1e-9 for c0 in tab_c)
            prev_t = in_tab(0.0)
            for u, x, y in zip(ss[1:], X[1:], Y[1:]):
                mid_t = in_tab(u - 1e-6)
                zz = z_tab if mid_t else z
                mv.append((1, x, y, zz, F))
                nxt_t = in_tab(u + 1e-6)
                if nxt_t != mid_t:
                    mv.append((1, x, y, z_tab if nxt_t else z, F))
        else:
            mv += [(1, x, y, z, F) for x, y in Q[1:]]
        L1 = P[0] + nrm * lead
        mv += [(1, L1[0], L1[1], z, F), (0, L1[0], L1[1], clear, 0)]
        zprev = z
    return _op("profile", t, mat, mv, z_top=z_top, z_bottom=z_bottom, levels=levels, side=side, comp=comp, feed=F,
               tabs=tabs, tab_h=tab_h, path=P, nominal=N, lead=lead)


# ───────────────────────── 4) 면 가공 ─────────────────────────
def facing(xmin, xmax, ymin, ymax, z_top, z_final, t="FM50", mat="AL6061", stepover=0.7, step_down=None, feed=None):
    """면 가공: X 방향 지그재그, 소재 밖에서 시작 · 밖에서 끝(오버런 r+2). 줄 간격 ≤ stepover×D."""
    t = tool(t); c = cutting(t, mat); r = t["d"] / 2; F = feed or c["feed"]
    sd = step_down or max(c["ap"], 0.1)
    W = stepover * t["d"]
    n = max(1, int(math.ceil((ymax - ymin) / W)))
    ys = [ymin + (ymax - ymin) * k / n for k in range(n + 1)]
    x0, x1 = xmin - r - 2, xmax + r + 2
    mv = []
    clear = z_top + 2.0
    levels = _levels(z_top, z_final, sd) if z_top > z_final else [z_final]
    for z in levels:
        mv += [(0, x0, ys[0], clear, 0), (0, x0, ys[0], z + 1, 0), (1, x0, ys[0], z, round(F * 0.3))]
        for k, y in enumerate(ys):
            a, b = (x0, x1) if k % 2 == 0 else (x1, x0)
            if k:
                mv.append((1, a, y, z, F))
            mv.append((1, b, y, z, F))
        mv.append((0, mv[-1][1], mv[-1][2], clear, 0))
    return _op("facing", t, mat, mv, z_top=z_top, z_bottom=z_final, levels=levels, feed=F, rows=len(ys))


# ───────────────────────── 5) 구멍 · 드릴 ─────────────────────────
def find_holes(solid, min_d=0.5, max_d=30.0):
    """입체의 Z축 원통 구멍(한 바퀴 다 도는 안쪽 원통면) → [{x, y, d, z_top, z_bottom, depth, through}]."""
    v, bb = C0._bb(solid)
    hs = C0.drill(v, min_d, max_d)["holes"]
    for h in hs:
        h["depth"] = round(h["z_top"] - h["z_bottom"], 4)
        h["through"] = abs(h["z_bottom"] - bb.zmin) < 1e-4
    return hs


def drilling(holes, t=None, mat="AL6061", cycle="auto", peck=None, retract=1.0, depth=None, breakthrough=None, order="nearest"):
    """드릴 사이클. cycle 'G81' / 'G83'(펙) / 'auto'(깊이 > 3D 면 G83). 챔퍼 공구면 스폿(depth = 챔퍼 깊이).
    관통 구멍은 날끝(0.3D)+0.5 만큼 더 내려감. 돌려줌 op(moves 는 시뮬용으로 펼친 것, cyc 는 G코드용)."""
    if not holes:
        return None
    d0 = holes[0]["d"]
    t = tool(t if t is not None else d0, kind="drill")
    c = cutting(t, mat)
    F = c["feed"]
    pts = [(h["x"], h["y"]) for h in holes]
    if order == "nearest":  # 가까운 순
        rest = list(range(len(pts))); seq = [rest.pop(0)]
        while rest:
            p = pts[seq[-1]]; j = min(rest, key=lambda i: math.hypot(pts[i][0] - p[0], pts[i][1] - p[1])); rest.remove(j); seq.append(j)
        holes = [holes[i] for i in seq]
    cyc = []
    for h in holes:
        R = h["z_top"] + retract
        if t["kind"] == "chamfer":
            zb = h["z_top"] - (depth if depth is not None else 0.45 * h["d"])  # 스폿: 90° 공구 깊이 0.45d → 지름 0.9d 자리(구멍 안)
        elif depth is not None:
            zb = h["z_top"] - depth
        else:
            bt = breakthrough if breakthrough is not None else (0.3 * t["d"] + 0.5 if h.get("through", True) else 0.0)
            zb = h["z_bottom"] - bt
        cyc.append({"x": h["x"], "y": h["y"], "z": zb, "r": R, "z_top": h["z_top"]})
    deep = max(cc["r"] - cc["z"] for cc in cyc)
    if cycle == "auto":
        cycle = "G83" if (t["kind"] == "drill" and deep > 3 * t["d"]) else "G81"
    q = peck or c.get("peck") or t["d"]
    return _op("drill", t, mat, [], cycle=cycle, peck=q if cycle == "G83" else None, cyc=cyc, feed=F, holes=holes)


def _expand_drill(op, init_z):
    """G98 사이클을 실제 움직임으로 펼침(시뮬 · 시간). G83: 펙마다 R 로 빠지고 앞 깊이 0.5 위까지 급속."""
    mv = []; F = op["feed"]
    for cc in op["cyc"]:
        x, y, R, Z = cc["x"], cc["y"], cc["r"], cc["z"]
        mv += [(0, x, y, init_z, 0), (0, x, y, R, 0)]
        if op["cycle"] == "G83":
            q = op["peck"]; cur = R
            while cur > Z + 1e-9:
                nxt = max(Z, cur - q)
                if cur != R:
                    mv.append((0, x, y, cur + 0.5, 0)); mv.append((1, x, y, cur + 0.5, F))
                mv.append((1, x, y, nxt, F))
                mv.append((0, x, y, R, 0))
                cur = nxt
        else:
            mv += [(1, x, y, Z, F)]
        mv.append((0, x, y, init_z, 0))
    return mv


# ───────────────────────── 하나로 묶기 ─────────────────────────
def _safe_rapids(mv, z0):
    """급속(G0)이 XY 와 Z 를 함께 움직이면 나눈다: 올라갈 땐 먼저 올라가고, 내려갈 땐 XY 먼저(위에서) 그다음 내려감."""
    out = []; cz = z0; cx = cy = None
    for m in mv:
        g, x, y, z, f = m
        if g == 0 and cx is not None and (abs(x - cx) > 1e-9 or abs(y - cy) > 1e-9) and abs(z - cz) > 1e-9:
            if z > cz:
                out.append((0, cx, cy, z, 0))
            else:
                out.append((0, x, y, cz, 0))
        out.append(m); cx, cy, cz = x, y, z
    return out


def program(ops, safe):
    """여러 op 에 안전 높이 · 드릴 펼침 · 급속 나눔을 붙여 [(op, moves)] 로."""
    out = []
    for op in ops:
        if op is None:
            continue
        mv = _expand_drill(op, safe) if op["type"] == "drill" else op["moves"]
        out.append((op, _safe_rapids(mv, safe)))
    return out


def cycle_time(ops, safe, rapid=RAPID, tool_change_s=TOOL_CHANGE_S):
    """가공 시간 어림(분): Σ 절삭 길이/이송 + Σ 급속 길이/rapid + 공구 교환. 안전 높이 오르내림 포함."""
    cut = rap = 0.0; tmin = 0.0; tc = 0; cur = None; last_tool = None
    for op, mv in program(ops, safe):
        if op["tool"]["id"] != last_tool:
            tc += 1; last_tool = op["tool"]["id"]
            if cur is not None:
                cur = (cur[0], cur[1], safe)
        for g, x, y, z, f in mv:
            if cur is None:
                cur = (x, y, safe)
            L = math.dist(cur, (x, y, z))
            if g == 0:
                rap += L; tmin += L / rapid
            else:
                cut += L; tmin += L / f
            cur = (x, y, z)
        rap += abs(safe - cur[2]); tmin += abs(safe - cur[2]) / rapid; cur = (cur[0], cur[1], safe)
    tmin += tc * tool_change_s / 60
    return {"min": round(tmin, 4), "cut_mm": round(cut, 1), "rapid_mm": round(rap, 1), "tool_changes": tc}


# ───────────────────────── 6) 높이맵 시뮬레이션 ─────────────────────────
class Stock:
    """소재 블록 높이맵. cell 마다 남은 소재 윗면 높이. 공구 모양: 평 · 볼 · 드릴(118°) · 챔퍼(90°)."""

    def __init__(self, xmin, xmax, ymin, ymax, zmin, zmax, cell=0.5):
        self.cell = cell; self.zmin = zmin; self.zmax = zmax
        self.xs = np.arange(xmin + cell / 2, xmax, cell); self.ys = np.arange(ymin + cell / 2, ymax, cell)
        self.h = np.full((len(self.ys), len(self.xs)), float(zmax))
        self.rapid_hits = 0; self.rapid_hit_at = []; self.plunge_hits = 0

    @classmethod
    def around(cls, solid, margin=0.0, top=0.0, cell=0.5):
        _, bb = C0._bb(solid)
        return cls(bb.xmin - margin, bb.xmax + margin, bb.ymin - margin, bb.ymax + margin, bb.zmin, bb.zmax + top, cell)

    def _profile(self, t):
        r = t["d"] / 2
        if t["kind"] == "ball":
            return lambda rho: r - np.sqrt(np.maximum(r * r - rho ** 2, 0))
        if t["kind"] in ("drill", "chamfer"):
            k = 1 / math.tan(math.radians((t.get("angle") or 118) / 2))
            return lambda rho: rho * k
        return lambda rho: 0.0 * rho

    def cut(self, op, moves, start=None):
        """op 의 움직임대로 깎는다(셀 중심이 공구 원 안이면 공구 모양 높이까지). 급속(G0)이 소재를 건드리면 rapid_hits.
        수직으로 내려가는 G1 이 공구 가운데(r/2 안) 소재를 먹으면 plunge_hits(나선 · 경사 진입 점검용, 드릴 제외)."""
        t = op["tool"]; r = t["d"] / 2; prof = self._profile(t)
        c = self.cell; ny, nx = self.h.shape
        n = int(math.ceil(r / c)) + 1
        di, dj = np.mgrid[-n:n + 1, -n:n + 1]; di = di.ravel(); dj = dj.ravel()
        cur = start
        for g, x, y, z, f in moves:
            if cur is None:
                cur = (x, y, z); continue
            L = math.dist(cur[:2], (x, y))
            vertical = L < 1e-9 and z < cur[2] - 1e-9
            ts = [1.0] if L < 1e-9 else np.linspace(0, 1, max(1, int(math.ceil(L / (c * 0.5)))) + 1)[1:]
            for tt in ts:
                px = cur[0] + (x - cur[0]) * tt; py = cur[1] + (y - cur[1]) * tt; pz = cur[2] + (z - cur[2]) * tt
                j0 = int(round((px - self.xs[0]) / c)); i0 = int(round((py - self.ys[0]) / c))
                I = i0 + di; J = j0 + dj
                m = (I >= 0) & (I < ny) & (J >= 0) & (J < nx)
                if not m.any():
                    continue
                I, J = I[m], J[m]
                rho = np.hypot(self.xs[J] - px, self.ys[I] - py)
                k = rho <= r + 1e-9
                I, J, rho = I[k], J[k], rho[k]
                zt = pz + prof(rho)
                old = self.h[I, J]
                hit = zt < old - 1e-6
                if hit.any():
                    if g == 0:
                        self.rapid_hits += 1
                        if len(self.rapid_hit_at) < 20:
                            self.rapid_hit_at.append((round(px, 2), round(py, 2), round(pz, 2)))
                    elif vertical and op["type"] != "drill" and ((old - zt) * (rho <= r / 2)).max() > 0.05:
                        self.plunge_hits += 1
                    self.h[I[hit], J[hit]] = np.maximum(zt[hit], self.zmin)
            cur = (x, y, z)
        return self

    def run(self, ops, safe):
        for op, mv in program(ops, safe):
            self.cut(op, [(0, mv[0][1], mv[0][2], safe, 0)] + list(mv) if mv else [])
        return self

    def removed(self):
        return float((self.zmax - self.h).sum()) * self.cell ** 2

    def design(self, solid):
        """설계 입체의 높이맵(셀 중심 위에서 아래로 쏜 광선의 가장 높은 교점). 입체 없는 곳 = -inf."""
        from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
        from OCP.gp import gp_Lin, gp_Pnt, gp_Dir
        v, bb = C0._bb(solid)
        I = IntCurvesFace_ShapeIntersector(); I.Load(v.wrapped, 1e-6)
        T = np.full(self.h.shape, -np.inf)
        top = bb.zmax + 10
        for i, y in enumerate(self.ys):
            for j, x in enumerate(self.xs):
                I.Perform(gp_Lin(gp_Pnt(float(x), float(y), top), gp_Dir(0, 0, -1)), -1e9, 1e9)
                if I.NbPnt():
                    T[i, j] = max(I.Pnt(k).Z() for k in range(1, I.NbPnt() + 1))
        return T

    def check(self, target, tol=0.05, edge=None):
        """target 높이맵과 비교. 과삭(gouge) = target − h 최대 · 남은 소재 = h − target(>tol) 부피.
        edge: 설계 벽 가장자리 셀(한 칸) 은 격자 어림 때문에 빼고 셈(기본 = 셀 크기 만큼 벽에서 먼 곳만)."""
        T = target
        valid = np.isfinite(T)
        if edge is None:
            from scipy.ndimage import minimum_filter, maximum_filter
            Tf = np.where(valid, T, self.zmin - 1e3)
            flat = (maximum_filter(Tf, size=3) - minimum_filter(Tf, size=3)) < 1e-6
        else:
            flat = edge
        g = np.where(valid & flat, T - self.h, 0.0)
        Tl = np.where(valid, T, self.zmin)
        rem = np.maximum(self.h - Tl, 0.0)
        remm = np.where(rem > tol, rem, 0.0)
        return {"gouge_max": round(float(max(g.max(), 0.0)), 4), "gouge_cells": int((g > tol).sum()),
                "remain_vol": round(float(remm.sum()) * self.cell ** 2, 1), "remain_max": round(float(remm.max()), 3),
                "remain_cells": int((remm > 0).sum()), "rapid_hits": self.rapid_hits,
                "plunge_hits": self.plunge_hits}


# ───────────────────────── 7) G코드 후처리(Fanuc) ─────────────────────────
def post(ops, safe, name="HUTIA", prog_no=1000, n_step=10):
    """Fanuc 꼴 G코드. N 번호 · T M06 · G43 H · S M03 · M08 · G0 안전 높이 · 드릴 G98 G81/G83 · 윤곽 control 보정 G41 D."""
    L = []; N = [0]

    def emit(s):
        N[0] += n_step; L.append(f"N{N[0]} {s}")

    f3 = lambda v: f"{v:.3f}"
    head = ["%", f"O{prog_no:04d} ({name.upper()[:30]})"]
    emit("G21 G17 G40 G49 G80 G90 G94")
    last_tool = None
    for op, mv in program(ops, safe):
        t = op["tool"]
        if t["id"] != last_tool:
            if last_tool is not None:
                emit("M09"); emit("M05"); emit("G91 G28 Z0."); emit("G90")
            emit(f"({op['type'].upper()} {t.get('key', '')} D{t['d']:g} {t['kind'].upper()})")
            emit(f"T{t['id']:02d} M06")
            emit(f"G54 G90 G00 X{f3(mv[0][1]) if mv else '0.'} Y{f3(mv[0][2]) if mv else '0.'}")
            emit(f"G43 H{t['id']:02d} Z{f3(safe)} S{op['rpm']} M03")
            if op.get("coolant", True):
                emit("M08")
            last_tool = t["id"]
        else:
            emit(f"({op['type'].upper()})")
        if op["type"] == "drill":
            F = op["feed"]
            for k, cc in enumerate(op["cyc"]):
                if k == 0:
                    q = f" Q{f3(op['peck'])}" if op["cycle"] == "G83" else ""
                    emit(f"G98 {op['cycle']} X{f3(cc['x'])} Y{f3(cc['y'])} Z{f3(cc['z'])} R{f3(cc['r'])}{q} F{int(F)}")
                else:
                    zr = "" if (abs(cc["z"] - op["cyc"][k - 1]["z"]) < 1e-9 and abs(cc["r"] - op["cyc"][k - 1]["r"]) < 1e-9) \
                        else f" Z{f3(cc['z'])} R{f3(cc['r'])}"
                    emit(f"X{f3(cc['x'])} Y{f3(cc['y'])}{zr}")
            emit("G80"); emit(f"G00 Z{f3(safe)}")
            continue
        control = op["type"] == "profile" and op.get("comp") == "control"
        if control:  # 경로 대신 도면 윤곽(nominal) + G41
            mv = _control_moves(op)
        st = {"g": None, "x": None, "y": None, "z": None, "f": None}
        for g, x, y, z, f in mv:
            words = []
            if g == "G41" or g == "G40":
                words.append(g); g = 1
            gg = "G00" if g == 0 else "G01"
            if st["g"] != gg:
                words.insert(0, gg)
            for k, v in (("x", x), ("y", y), ("z", z)):
                if st[k] is None or abs(st[k] - v) > 5e-4:
                    words.append(f"{k.upper()}{f3(v)}")
            if g != 0 and st["f"] != f:
                words.append(f"F{int(round(f))}"); st["f"] = f
            if g == 1 and "G41" in words:
                words.append(f"D{t['id']:02d}")
            if len([w for w in words if w[0] in "XYZ"]) == 0 and not any(w in ("G41", "G40") for w in words):
                continue
            emit(" ".join(words))
            st.update(g=gg, x=x, y=y, z=z)
        emit(f"G00 Z{f3(safe)}")
    emit("M09"); emit("M05"); emit("G91 G28 Z0."); emit("G28 X0. Y0."); emit("G90"); emit("M30")
    return "\n".join(head + L + ["%"]) + "\n"


def _control_moves(op):
    """G41 공구 보정용: 리드인 점 → (G41) 도면 윤곽 → (G40) 리드아웃."""
    N = op["nominal"]; lead = op["lead"]; P = op["path"]
    nrm_pt = P[0]
    tan = N[1] - N[0]; tan /= np.linalg.norm(tan) + 1e-12
    nrm = np.array([-tan[1], tan[0]])
    clear = op["z_top"] + 2.0; F = op["feed"]
    mv = []; zprev = op["z_top"]
    Q = np.vstack([N, N[:1]])
    for z in op["levels"]:
        L0 = N[0] + nrm * (lead + op["tool"]["d"] / 2)
        mv += [(0, L0[0], L0[1], clear, 0), (0, L0[0], L0[1], zprev + 1, 0), (1, L0[0], L0[1], z, round(F * 0.3)),
               ("G41", N[0][0], N[0][1], z, F)]
        mv += [(1, x, y, z, F) for x, y in Q[1:]]
        mv += [("G40", L0[0], L0[1], z, F), (0, L0[0], L0[1], clear, 0)]
        zprev = z
    return mv


_GLINE = None


def check_gcode(txt, box=None):
    """문법 점검: 줄마다 N번호 + 단어(글자+수). box=(xmin,xmax,ymin,ymax,zmin,zmax) 를 주면 좌표 범위도.
    돌려줌 {ok, errors[], n_lines, tools[], x/y/z 범위}."""
    import re
    word = re.compile(r"^[A-Z]-?\d+(\.\d*)?$")
    errs = []; lastN = 0; tools = []; X = []; Y = []; Z = []
    lines = txt.strip().splitlines()
    if lines[0] != "%" or lines[-1] != "%":
        errs.append("처음 · 끝이 % 가 아님")
    if not re.match(r"^O\d{4} \(.*\)$", lines[1]):
        errs.append("프로그램 번호 O 줄")
    for ln in lines[2:-1]:
        m = re.match(r"^N(\d+) (.*)$", ln)
        if not m:
            errs.append(f"N 없음: {ln}"); continue
        n = int(m.group(1))
        if n <= lastN:
            errs.append(f"N 순서: {ln}")
        lastN = n
        body = m.group(2)
        if body.startswith("(") and body.endswith(")"):
            continue
        for w in body.split():
            if not word.match(w):
                errs.append(f"단어 '{w}': {ln}")
            elif w[0] in "XYZ" and "." not in w:
                errs.append(f"소수점 없음(Fanuc 은 mm 단위면 . 필요) '{w}'")
            elif w[0] == "T":
                tools.append(int(w[1:]))
            if w[0] == "X": X.append(float(w[1:]))
            if w[0] == "Y": Y.append(float(w[1:]))
            if w[0] == "Z" and "G28" not in body: Z.append(float(w[1:]))
        if "M06" in body and not re.search(r"T\d+", body):
            errs.append(f"M06 에 T 없음: {ln}")
    if any(ord(c) > 127 for c in txt):
        errs.append("ASCII 아닌 글자")
    rep = {"n_lines": len(lines), "tools": tools,
           "x": (min(X), max(X)) if X else None, "y": (min(Y), max(Y)) if Y else None, "z": (min(Z), max(Z)) if Z else None}
    if box and X:
        xs = [x for x in X if x != 0.0] or X
        if not (box[0] <= min(X) and max(X) <= box[1] and box[2] <= min(Y) and max(Y) <= box[3] and box[4] <= min(Z) and max(Z) <= box[5]):
            errs.append(f"좌표 범위 밖 {rep}")
    rep["errors"] = errs; rep["ok"] = not errs
    return rep


# ───────────────────────── 그림 ─────────────────────────
def plot(ops, safe, path, stock=None, outline=None, title="tool path"):
    """위에서 본 경로(G0 점선 · G1 op 별 색) + (stock 있으면) 남은 높이맵."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ncol = 2 if stock is not None else 1
    fig, axs = plt.subplots(1, ncol, figsize=(8 * ncol, 6.5), dpi=110)
    axs = np.atleast_1d(axs)
    ax = axs[0]
    cols = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2", "#9D755D"]
    for k, (op, mv) in enumerate(program(ops, safe)):
        col = cols[k % len(cols)]
        A = np.asarray([(m[1], m[2]) for m in mv]); G = [m[0] for m in mv]
        lab = f"{op['type']} {op['tool'].get('key', '')}"
        first = True
        for i in range(1, len(mv)):
            if G[i] == 0:
                ax.plot(A[i - 1:i + 1, 0], A[i - 1:i + 1, 1], ":", color="#bbbbbb", lw=0.5)
            else:
                ax.plot(A[i - 1:i + 1, 0], A[i - 1:i + 1, 1], "-", color=col, lw=0.6, label=lab if first else None); first = False
        if op["type"] == "drill":
            ax.scatter(A[:, 0], A[:, 1], s=30, color=col, marker="x", label=lab, zorder=5)
    if outline is not None:
        for P in outline:
            P = np.asarray(P); ax.plot(np.r_[P[:, 0], P[0, 0]], np.r_[P[:, 1], P[0, 1]], "k-", lw=1.0)
    ax.set_aspect("equal"); ax.set_title(title); ax.legend(fontsize=7, loc="upper right"); ax.grid(alpha=0.2)
    if stock is not None:
        ax2 = axs[1]
        im = ax2.imshow(stock.h, origin="lower", extent=(stock.xs[0], stock.xs[-1], stock.ys[0], stock.ys[-1]), cmap="viridis")
        fig.colorbar(im, ax=ax2, label="Z (mm)"); ax2.set_title(f"stock heightmap {stock.cell} mm"); ax2.set_aspect("equal")
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path
