# 휴티아 스케치 구속 계산기 — 직접 만든 것(GPL 코드 없음, numpy · scipy 는 BSD)
# 점 · 선 · 원에 구속(일치 · 수평 · 수직 · 같은 길이 · 평행 · 직각 · 동심 · 거리 · 반지름 · 각도 · 고정 · 점-선 위)을 걸고
# 비선형 최소제곱(Levenberg-Marquardt / trust-region)으로 푼다. 처음 그린 모양에서 가장 덜 움직이는 답을 고른다.
import math
import numpy as np
from scipy.optimize import least_squares


class Sketch:
    def __init__(self):
        self.pts = []        # [x, y]
        self.lines = []      # (p0, p1)
        self.circles = []    # (center, r)
        self.arcs = []       # (원 번호, 시작점, 끝점) — 원 위의 두 점, 시작→끝 반시계. 원 구속(반지름·동심·접함)이 그대로 걸린다
        self.splines = []    # [점 번호…] — 이 점들을 지나는 곡선. 첫 점 = 끝 점이면 닫힌 곡선. 점이라 일치 · 고정 · 끌기가 그대로 된다
        self.cons = []       # (종류, 인자...)
        self.fixed = set()   # 고정 점 번호
        self._drag = []      # 끄는 중: (점, x, y)

    # ── 도형 ──
    def point(self, x, y):
        self.pts.append([float(x), float(y)]); return len(self.pts) - 1

    def line(self, x0, y0, x1, y1):
        a, b = self.point(x0, y0), self.point(x1, y1)
        self.lines.append((a, b)); return len(self.lines) - 1

    def line_pts(self, a, b):
        self.lines.append((a, b)); return len(self.lines) - 1

    def circle(self, cx, cy, r):
        c = self.point(cx, cy)
        self.circles.append([c, float(r)]); return len(self.circles) - 1

    def arc(self, cx, cy, x0, y0, x1, y1):
        c = self.circle(cx, cy, math.hypot(x0 - cx, y0 - cy))
        a, b = self.point(x0, y0), self.point(x1, y1)
        self.arcs.append([c, a, b]); return len(self.arcs) - 1

    # ── 구속 ──
    def add(self, kind, *args):
        self.cons.append((kind,) + args); return self

    def fix(self, p):
        self.fixed.add(p); return self

    # ── 풀기 ──
    def _pack(self):
        free = [i for i in range(len(self.pts)) if i not in self.fixed]
        x = [c for i in free for c in self.pts[i]] + [c[1] for c in self.circles]
        return free, np.array(x, float)

    def _unpack(self, x, free):
        P = np.array(self.pts, float)
        for k, i in enumerate(free):
            P[i] = x[2 * k:2 * k + 2]
        R = x[2 * len(free):]
        return P, R

    def _residuals(self, x, free):
        P, R = self._unpack(x, free)
        L = lambda l: (P[self.lines[l][0]], P[self.lines[l][1]])
        out = []
        for c in self.cons:
            k = c[0]
            if k == "coincident":
                out += list(P[c[1]] - P[c[2]])
            elif k == "horizontal":
                a, b = L(c[1]); out.append(b[1] - a[1])
            elif k == "vertical":
                a, b = L(c[1]); out.append(b[0] - a[0])
            elif k == "length":
                a, b = L(c[1]); out.append(np.linalg.norm(b - a) - c[2])
            elif k == "distance":  # 두 점 사이 거리
                out.append(np.linalg.norm(P[c[2]] - P[c[1]]) - c[3])
            elif k == "equal":
                a, b = L(c[1]); p, q = L(c[2]); out.append(np.linalg.norm(b - a) - np.linalg.norm(q - p))
            elif k in ("parallel", "perpendicular"):
                a, b = L(c[1]); p, q = L(c[2])
                u, v = (b - a), (q - p)
                nu, nv = np.linalg.norm(u) or 1, np.linalg.norm(v) or 1
                out.append((u[0] * v[1] - u[1] * v[0]) / (nu * nv) if k == "parallel" else (u @ v) / (nu * nv))
            elif k == "angle":  # 두 선 사이 각(도)
                a, b = L(c[1]); p, q = L(c[2]); u, v = b - a, q - p
                ang = math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)
                out.append(ang - math.radians(c[3]))
            elif k == "concentric":
                out += list(P[self.circles[c[1]][0]] - P[self.circles[c[2]][0]])
            elif k == "radius":
                out.append(R[c[1]] - c[2])
            elif k == "diameter":
                out.append(2 * R[c[1]] - c[2])
            elif k == "equal_radius":
                out.append(R[c[1]] - R[c[2]])
            elif k == "on_line":  # 점이 선(무한 연장) 위에
                a, b = L(c[2]); u = b - a; n = np.linalg.norm(u) or 1
                d = P[c[1]] - a; out.append((u[0] * d[1] - u[1] * d[0]) / n)
            elif k == "on_circle":
                ci = self.circles[c[2]]; out.append(np.linalg.norm(P[c[1]] - P[ci[0]]) - R[c[2]])
            elif k == "tangent":  # 선-원 접함
                a, b = L(c[1]); ci = self.circles[c[2]]; u = b - a; n = np.linalg.norm(u) or 1
                d = P[ci[0]] - a; out.append(abs(u[0] * d[1] - u[1] * d[0]) / n - R[c[2]])
            elif k == "x":
                out.append(P[c[1]][0] - c[2])
            elif k == "y":
                out.append(P[c[1]][1] - c[2])
            elif k == "midpoint":  # 점이 선의 가운데
                a, b = L(c[2]); out += list(P[c[1]] - (a + b) / 2)
            elif k == "line_dist":  # 두 선(평행) 사이 거리 — 둘째 선 가운데가 첫째 선에서 v 만큼
                a, b = L(c[1]); p, q = L(c[2]); u = b - a; n = np.linalg.norm(u) or 1
                d = (p + q) / 2 - a; out.append(abs(u[0] * d[1] - u[1] * d[0]) / n - c[3])
            elif k == "radius_offset":  # 둘째 원 반지름 = 첫째 + v (오프셋한 원)
                out.append(R[c[2]] - R[c[1]] - c[3])
            elif k == "symmetric":  # 두 점이 선(축)에 대해 대칭
                a, b = L(c[3]); u = b - a; n = np.linalg.norm(u) or 1; u = u / n
                p, q = P[c[1]], P[c[2]]; m = (p + q) / 2; d = q - p
                out.append(u[0] * (m - a)[1] - u[1] * (m - a)[0]); out.append(d @ u)
            elif k == "offset":  # 둘째 점 = 첫째 점 + (dx, dy) — 직선 패턴
                out += list(P[c[2]] - P[c[1]] - np.array([c[3], c[4]], float))
            elif k == "rotated":  # 둘째 점 = 첫째 점을 중심 점 둘레로 v° 돌린 것 — 원형 패턴
                a = math.radians(c[4]); cc = P[c[3]]; d = P[c[1]] - cc
                out += list(P[c[2]] - cc - np.array([d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a)]))
            else:
                raise ValueError(f"모르는 구속: {k}")
        for ci, a, b in self.arcs:  # 호 끝점은 늘 그 원 위
            cc = P[self.circles[ci][0]]
            out.append(np.linalg.norm(P[a] - cc) - R[ci]); out.append(np.linalg.norm(P[b] - cc) - R[ci])
        for i, (cc, x, y) in enumerate(self._drag):  # 끄는 중인 점(약하게 마우스 쪽으로)
            out += list((P[cc] - np.array([x, y])) * 0.05)
        return np.array(out, float)

    def dof(self):
        """남은 자유도 = 변수 수 - 야코비안 계수(겹치는 구속은 한 번만 센다). 0 이면 완전 구속."""
        free, x = self._pack()
        if len(x) == 0:
            return 0
        drag, self._drag = self._drag, []
        try:
            r0 = self._residuals(x, free)
            if len(r0) == 0:
                return len(x)
            J = np.zeros((len(r0), len(x))); h = 1e-6
            for j in range(len(x)):
                xp = x.copy(); xp[j] += h
                J[:, j] = (self._residuals(xp, free) - r0) / h
            return int(len(x) - np.linalg.matrix_rank(J, tol=1e-6))
        finally:
            self._drag = drag

    ARGS = {  # 구속 인자 종류(p 점 · l 선 · c 원 · v 값) — 넘친 구속이 건드리는 도형을 찾을 때
        "coincident": "pp", "horizontal": "l", "vertical": "l", "length": "lv", "distance": "ppv", "equal": "ll",
        "parallel": "ll", "perpendicular": "ll", "angle": "llv", "concentric": "cc", "radius": "cv", "diameter": "cv",
        "equal_radius": "cc", "on_line": "pl", "on_circle": "pc", "tangent": "lc", "x": "pv", "y": "pv",
        "midpoint": "pl", "symmetric": "ppl", "line_dist": "llv", "radius_offset": "ccv", "offset": "ppvv", "rotated": "pppv"}

    def analyze(self, tol=1e-6):
        """구속 상태를 도형마다. 돌려주는 것:
        {"dof": 남은 자유도, "state": "under"|"full"|"over",
         "free_pts": {덜 묶인 점}, "free_circles": {반지름이 덜 묶인 원},
         "redundant": [겹치는(다른 구속으로 이미 정해진) 구속 번호], "conflict": [맞춰지지 않는(서로 어긋나는) 구속 번호],
         "over_pts" · "over_lines" · "over_circles": 넘친 구속이 걸린 도형}"""
        free, x = self._pack()
        drag, self._drag = self._drag, []
        try:
            owner = []
            for k, c in enumerate(self.cons):   # 구속마다 몇 줄인지(일치는 2줄 …)
                keep, arcs = self.cons, self.arcs
                self.cons, self.arcs = [c], []
                try:
                    n = len(self._residuals(x, free))
                finally:
                    self.cons, self.arcs = keep, arcs
                owner += [k] * n
            r0 = self._residuals(x, free)
            owner += [-1] * (len(r0) - len(owner))   # 호 끝점 줄
            out = {"free_pts": set(), "free_circles": set(), "redundant": [], "conflict": [],
                   "over_pts": set(), "over_lines": set(), "over_circles": set()}
            if len(x) == 0:
                out.update(dof=0, state="full")
                return out
            J = np.zeros((max(len(r0), 1), len(x))); h = 1e-6
            if len(r0):
                for j in range(len(x)):
                    xp = x.copy(); xp[j] += h
                    J[:, j] = (self._residuals(xp, free) - r0) / h
            rank = int(np.linalg.matrix_rank(J, tol=1e-6)) if len(r0) else 0
            dof = int(len(x) - rank)
            if dof:   # 영공간 방향으로 움직이는 변수 = 덜 묶인 것
                _, _, vt = np.linalg.svd(J)
                N = vt[rank:].T
                mov = np.linalg.norm(N, axis=1) > 1e-6
                for k, i in enumerate(free):
                    if mov[2 * k] or mov[2 * k + 1]:
                        out["free_pts"].add(i)
                for ci in range(len(self.circles)):
                    if mov[2 * len(free) + ci]:
                        out["free_circles"].add(ci)
            for k in range(len(self.cons)):
                idx = [i for i, o in enumerate(owner) if o == k]
                if not idx:
                    continue
                rest = np.delete(J, idx, axis=0)
                rr = int(np.linalg.matrix_rank(rest, tol=1e-6)) if len(rest) else 0
                if rr > rank - len(idx):   # 이 구속의 줄 중 하나라도 다른 구속으로 이미 정해짐
                    out["redundant"].append(k)
                if np.max(np.abs(r0[idx])) > tol:
                    out["conflict"].append(k)
            for k in set(out["redundant"]) | set(out["conflict"]):
                c = self.cons[k]
                for t, a in zip(self.ARGS.get(c[0], ""), c[1:]):
                    if t == "p":
                        out["over_pts"].add(a)
                    elif t == "l":
                        out["over_lines"].add(a); out["over_pts"].update(self.lines[a])
                    elif t == "c":
                        out["over_circles"].add(a); out["over_pts"].add(self.circles[a][0])
            out["dof"] = dof
            out["state"] = "over" if (out["redundant"] or out["conflict"]) else ("full" if dof == 0 else "under")
            return out
        finally:
            self._drag = drag

    def solve(self, tol=1e-9):
        free, x0 = self._pack()
        if (not self.cons and not self.arcs and not self._drag) or len(x0) == 0:
            return True, 0.0
        n_res = len(self._residuals(x0, free))
        # 덜 움직이게: 원래 값에서 멀어지는 것에 아주 작은 벌점
        w = 1e-4

        def f(x):
            return np.concatenate([self._residuals(x, free), w * (x - x0)])
        r = least_squares(f, x0, method="trf", xtol=1e-14, ftol=1e-14, gtol=1e-14, max_nfev=2000)
        err = self._err(r.x, free) if n_res else 0.0
        if err > 1e-6:  # 벌점 없이 한 번 더(구속을 우선)
            r = least_squares(lambda x: self._residuals(x, free), r.x, method="lm" if n_res >= len(x0) else "trf",
                              xtol=1e-15, ftol=1e-15, gtol=1e-15, max_nfev=4000)
            err = self._err(r.x, free)
        P, R = self._unpack(r.x, free)
        self.pts = P.tolist()
        for i, c in enumerate(self.circles):
            c[1] = float(R[i])
        return err < 1e-6, err

    def _err(self, x, free):
        drag, self._drag = self._drag, []
        try:
            r = self._residuals(x, free)
            return float(np.max(np.abs(r))) if len(r) else 0.0
        finally:
            self._drag = drag

    def drag(self, p, x, y):
        """점 p 를 (x, y) 로 끌며 풀기(화면 실시간). 구속은 지키고 마우스는 최대한 따라간다."""
        self._drag = [(p, float(x), float(y))]
        if p in self.fixed:
            self._drag = []
            return False, 0.0
        self.pts[p] = [float(x), float(y)]
        try:
            return self.solve()
        finally:
            self._drag = []

    # ── 저장(JSON) ──
    # ── 미러 · 패턴(복사본은 구속으로 원본을 따라간다 — 원본 치수를 고치면 같이 바뀐다) ──
    def _copy(self, ents, place, link, keep=lambda i: False, flip=False):
        """ents=[("l"|"c"|"a", 번호)…] 를 한 벌 복사. place(x, y)=새 자리, link(옛 점, 새 점)=구속, keep(점)=복사 안 하고 같이 씀.
        돌려주는 것 [("l"|"c"|"a", 새 번호)…]."""
        pm, cm, out = {}, {}, []
        def P(i):
            if keep(i):
                return i
            if i not in pm:
                pm[i] = self.point(*place(*self.pts[i])); link(i, pm[i])
            return pm[i]
        def Cc(ci):
            if ci not in cm:
                c, r = self.circles[ci]
                self.circles.append([P(c), r]); cm[ci] = len(self.circles) - 1
                self.cons.append(("equal_radius", ci, cm[ci]))
            return cm[ci]
        for kind, i in ents:
            if kind == "l":
                a, b = self.lines[i]; out.append(("l", self.line_pts(P(a), P(b))))
            elif kind == "c":
                out.append(("c", Cc(i)))
            elif kind == "a":
                ci, a, b = self.arcs[i]
                na, nb = (P(b), P(a)) if flip else (P(a), P(b))   # 미러는 돌아가는 방향이 뒤집힌다
                self.arcs.append([Cc(ci), na, nb]); out.append(("a", len(self.arcs) - 1))
            else:
                raise ValueError(f"미러 · 패턴은 선 · 원 · 호만: {kind}")
        return out

    def mirror(self, ents, axis, tol=1e-6):
        """선 axis 에 대해 대칭 복사(symmetric 구속). 축 위에 있는 점은 새로 만들지 않고 같이 쓴다(닫힌 윤곽이 이어지게)."""
        a, b = (np.array(self.pts[k], float) for k in self.lines[axis])
        u = b - a; n = np.linalg.norm(u)
        if n < 1e-12:
            raise ValueError("대칭 축 선의 길이가 0 입니다")
        u = u / n
        def place(x, y):
            d = np.array([x, y]) - a; q = a + 2 * (d @ u) * u - d
            return float(q[0]), float(q[1])
        on = lambda i: abs(np.cross(u, np.array(self.pts[i], float) - a)) < tol or i in self.lines[axis]
        return self._copy(ents, place, lambda p, q: self.cons.append(("symmetric", p, q, axis)), keep=on, flip=True)

    def pattern_linear(self, ents, dx, dy, n):
        """(dx, dy) 간격으로 n 개(원본 포함). 돌려주는 것: 복사본마다 [(종류, 번호)…] 목록."""
        n = int(n)
        if n < 2:
            raise ValueError("패턴 개수는 2 이상입니다")
        out, cur = [], list(ents)
        for k in range(1, n):
            cur = self._copy(cur, lambda x, y: (x + dx, y + dy), lambda p, q: self.cons.append(("offset", p, q, float(dx), float(dy))))
            out.append(cur)
        return out

    def pattern_circular(self, ents, center, n, total=360.0):
        """중심 점 center 둘레로 n 개(원본 포함), total° 안에 고르게(360 이면 끝이 처음과 겹치지 않게 n 등분)."""
        n = int(n)
        if n < 2:
            raise ValueError("패턴 개수는 2 이상입니다")
        step = total / n if abs(total - 360.0) < 1e-9 else total / (n - 1)
        cx, cy = self.pts[center]; a = math.radians(step)
        def place(x, y):
            d = (x - cx, y - cy)
            return cx + d[0] * math.cos(a) - d[1] * math.sin(a), cy + d[0] * math.sin(a) + d[1] * math.cos(a)
        out, cur = [], list(ents)
        for k in range(1, n):
            cur = self._copy(cur, place, lambda p, q: self.cons.append(("rotated", p, q, center, float(step))), keep=lambda i: i == center)
            out.append(cur)
        return out

    def to_dict(self):
        return {"pts": [list(map(float, p)) for p in self.pts], "lines": [list(l) for l in self.lines],
                "circles": [[c, float(r)] for c, r in self.circles], "arcs": [list(a) for a in self.arcs],
                "splines": [list(s) for s in self.splines], "cons": [list(c) for c in self.cons], "fixed": sorted(self.fixed),
                **({"axes": list(self.axes)} if getattr(self, "axes", None) else {})}  # 축선(김춘배 hutia_sketch_axis 2026-12-11)

    @classmethod
    def from_dict(cls, d, env=None):
        """env 가 있으면 치수 값의 「=식」을 그 값으로 바꿔 넣는다."""
        s = cls()
        s.pts = [list(map(float, p)) for p in d.get("pts", [])]
        s.lines = [tuple(l) for l in d.get("lines", [])]
        s.circles = [[c, float(r)] for c, r in d.get("circles", [])]
        s.arcs = [list(a) for a in d.get("arcs", [])]
        s.splines = [list(q) for q in d.get("splines", [])]
        s.fixed = set(d.get("fixed", []))
        s.axes = [int(i) for i in d.get("axes", []) if 0 <= int(i) < len(s.lines)]  # 축선 — 회전 · 그루브 축, 윤곽엔 안 들어감
        for c in d.get("cons", []):
            c = list(c)
            if env is not None and c[0] in VALUE_CONS and isinstance(c[-1], str):
                c[-1] = env(c[-1])
            s.cons.append(tuple(c))
        return s

    # ── 윤곽 만들기 ──
    def curves(self, splines=False, only=None):
        """그릴 선 목록: ("line", p0, p1) · ("arc", 중심, 시작, 끝, r) · ("circle", 중심, r).
        스플라인은 기본으로 잘게 나눈 ("line", …) 들로 준다(곡선을 모르는 쪽도 그대로 돌출된다).
        splines=True 면 ("spline", [지나는 점…], 닫힘) 하나로 준다 — cq.Edge.makeSpline(점, periodic=닫힘) 으로 매끈하게.
        only 에 도형 표 목록(["l", 0] · ["c", 2] · ["s", 1] — 스윕 길 · 단면 고르기 결과)을 주면 그것만."""
        keep = None if not only else {(k, int(i)) for k, i in only}
        want = lambda ref: keep is None or ref in keep
        out, arc_c = [], {a[0] for a in self.arcs}
        for i, q in enumerate(self.splines):
            if not want(("s", i)):
                continue
            closed = len(q) > 2 and q[0] == q[-1]
            if splines:
                out.append(("spline", [tuple(self.pts[k]) for k in (q[:-1] if closed else q)], closed))
            else:
                sm = self.spline_samples(i)
                out += [("line", tuple(sm[k]), tuple(sm[k + 1])) for k in range(len(sm) - 1)]
        for i, (a, b) in enumerate(self.lines):
            if want(("l", i)):
                out.append(("line", tuple(self.pts[a]), tuple(self.pts[b])))
        for ci, a, b in self.arcs:
            if want(("c", ci)):
                out.append(("arc", tuple(self.pts[self.circles[ci][0]]), tuple(self.pts[a]), tuple(self.pts[b]), self.circles[ci][1]))
        for i, (c, r) in enumerate(self.circles):
            if i not in arc_c and want(("c", i)):
                out.append(("circle", tuple(self.pts[c]), r))
        return out

    # ── 도형 표(ref): ("l", 선 번호) · ("c", 원 번호 — 호도 그 원 번호) · ("s", 스플라인 번호) ──
    def refs(self):
        return [("l", i) for i in range(len(self.lines))] + [("c", i) for i in range(len(self.circles))] + [("s", i) for i in range(len(self.splines))]

    def ends(self, ref):
        """도형의 두 끝 좌표(닫힌 것 · 원은 없음)."""
        k, i = ref
        if k == "l":
            return [tuple(self.pts[p]) for p in self.lines[i]]
        if k == "c":
            a = next((x for x in self.arcs if x[0] == i), None)
            return [tuple(self.pts[a[1]]), tuple(self.pts[a[2]])] if a else []
        q = self.splines[i]
        return [] if (len(q) > 2 and q[0] == q[-1]) else [tuple(self.pts[q[0]]), tuple(self.pts[q[-1]])]

    def chain_of(self, ref, tol=1e-6):
        """ref 와 끝이 맞닿아 이어진 도형 전부(한 줄 · 한 고리). 스윕 길이나 단면을 한 번 눌러 고를 때."""
        out, todo = [ref], [ref]
        while todo:
            r = todo.pop()
            for e in self.ends(r):
                for o in self.refs():
                    if o not in out and any(math.dist(e, f) < tol for f in self.ends(o)):
                        out.append(o); todo.append(o)
        return out

    def samples(self, ref, n=24):
        """도형 위의 점 목록(그리기 · 누르기 판정용)."""
        k, i = ref
        if k == "l":
            return [tuple(self.pts[p]) for p in self.lines[i]]
        if k == "s":
            return self.spline_samples(i)
        c, r = self.circles[i]; C = self.pts[c]
        a = next((x for x in self.arcs if x[0] == i), None)
        if a:
            a0 = math.atan2(self.pts[a[1]][1] - C[1], self.pts[a[1]][0] - C[0]); a1 = math.atan2(self.pts[a[2]][1] - C[1], self.pts[a[2]][0] - C[0])
            span = ((a1 - a0) % (2 * math.pi)) or 2 * math.pi
        else:
            a0, span = 0.0, 2 * math.pi
        m = max(8, int(n * span / math.pi))
        return [(C[0] + r * math.cos(a0 + span * t / m), C[1] + r * math.sin(a0 + span * t / m)) for t in range(m + 1)]

    def spline_samples(self, i, n=16):
        q = self.splines[i]
        return spline_points([self.pts[k] for k in q], len(q) > 2 and q[0] == q[-1], n)

    # ── 닫힌 윤곽 점 목록(돌출용) ──
    def loop(self, line_ids):
        return [tuple(self.pts[self.lines[l][0]]) for l in line_ids]


VALUE_CONS = {"length", "distance", "angle", "radius", "diameter", "x", "y", "line_dist", "radius_offset"}


# ── 치수 이름(부위 태그) ──
# 스케치 dict 의 "names" 는 cons 와 같은 길이의 목록(이름 없으면 None). 이름 붙은 값 구속은 작업 params 에도 「dim:이름」 으로 두고
# f["tag"]["dims"] 에 {"dim:이름": "이름"} 을 단다 — hutia_tags.index 가 「부품/스케치.이름」 으로 읽고, command 가 params 쪽을 고친다.
# 두 쪽 중 어느 쪽이 바뀌었는지는 지난번 맞춘 값(sk["named_last"])과 견주어 안다: params 가 바뀌었으면 params → 구속, 아니면 구속 → params.
NAME_KEY = "dim:"
BAD_NAME = "./\\"


def check_name(name, others=()):
    """치수 이름 검사 — 고친 이름(앞뒤 공백 뺌) 또는 ValueError. 빈 이름은 None(이름 지우기)."""
    n = (name or "").strip()
    if not n:
        return None
    if any(ch in n for ch in BAD_NAME):
        raise ValueError("이름에 . / \\ 는 쓸 수 없습니다(주소 「부품/스케치.이름」 의 구분 글자)")
    if n in others:
        raise ValueError(f"이 스케치에 「{n}」 이름이 이미 있습니다")
    return n


def named_dims(sk):
    """{이름: 구속 번호} — 값 구속에 붙은 이름만."""
    names = sk.get("names") or []
    return {n: i for i, (c, n) in enumerate(zip(sk.get("cons", []), names)) if n and c[0] in VALUE_CONS}


def sync_named(f):
    """스케치 작업 하나의 이름 붙은 치수를 params · 태그와 맞춘다. 바뀐 것이 있으면 True."""
    if f.get("type") != "sketch":
        return False
    P = f["params"]; sk = P.get("sk") or {}
    last = sk.get("named_last") or {}
    live, new_last, changed = {}, {}, False
    for n, i in named_dims(sk).items():
        c = sk["cons"][i]; k = NAME_KEY + n; live[k] = n
        if k in P and P[k] != last.get(k):      # 바깥(말 명령 · 속성 칸)에서 고침 → 구속으로
            if c[-1] != P[k]:
                c[-1] = P[k]; changed = True
        elif P.get(k) != c[-1]:                  # 스케치 화면에서 고침(또는 처음) → params 로
            P[k] = c[-1]; changed = True
        new_last[k] = P[k]
    for k in [k for k in P if k.startswith(NAME_KEY) and k not in live]:
        del P[k]; changed = True                 # 지우거나 이름을 바꾼 치수
    if new_last or "named_last" in sk:
        if sk.get("named_last") != new_last:
            changed = True
        sk["named_last"] = new_last
    if live or f.get("tag"):
        t = dict(f.get("tag") or {})
        t.setdefault("key", f.get("name") or f["id"]); t.setdefault("aliases", [])
        if t.get("dims") != live:
            changed = True
        t["dims"] = live
        f["tag"] = t
    return changed


def sync_doc(doc):
    """문서의 모든 스케치 작업을 sync_named. 바뀐 작업 수."""
    return sum(1 for p in doc.get("parts", []) for f in p.get("features", []) if sync_named(f))


def spline_points(P, closed=False, n=16):
    """점들을 지나는 매끈한 곡선(구심 캣멀롬) 위의 점 목록. 닫힘이면 끝에 첫 점이 다시 온다."""
    P = [np.array(p, float) for p in P]
    if closed and len(P) > 1 and np.allclose(P[0], P[-1]):
        P = P[:-1]
    m = len(P)
    if m < 2:
        return [tuple(p) for p in P]
    if m == 2 and not closed:
        return [tuple(P[0]), tuple(P[1])]

    def get(i):
        if closed:
            return P[i % m]
        if i < 0:
            return 2 * P[0] - P[1]
        if i >= m:
            return 2 * P[-1] - P[-2]
        return P[i]
    out = []
    for i in range(m if closed else m - 1):
        p0, p1, p2, p3 = get(i - 1), get(i), get(i + 1), get(i + 2)
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0) ** 0.5, 1e-9)
        t2 = t1 + max(np.linalg.norm(p2 - p1) ** 0.5, 1e-9)
        t3 = t2 + max(np.linalg.norm(p3 - p2) ** 0.5, 1e-9)
        for k in range(n):
            t = t1 + (t2 - t1) * k / n
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append(tuple(float(v) for v in (t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2))
    out.append(tuple(float(v) for v in (P[0] if closed else P[-1])))
    return out


def arc_mid(c, a, b):
    """호(중심 c, a→b 반시계)의 가운데 점."""
    a0 = math.atan2(a[1] - c[1], a[0] - c[0]); a1 = math.atan2(b[1] - c[1], b[0] - c[0])
    if a1 <= a0:
        a1 += 2 * math.pi
    r = math.hypot(a[0] - c[0], a[1] - c[1]); m = (a0 + a1) / 2
    return (c[0] + r * math.cos(m), c[1] + r * math.sin(m))


def rect_sketch(w, h):
    """사각형: 꼭짓점 일치 + 수평·수직 + 가로·세로 치수 + 왼쪽 아래 원점 고정."""
    s = Sketch()
    p = [s.point(0, 0), s.point(w * 0.9, 0.3), s.point(w * 1.1, h * 0.8), s.point(-0.4, h * 1.2)]
    l = [s.line_pts(p[i], p[(i + 1) % 4]) for i in range(4)]
    s.fix(p[0])
    s.add("horizontal", l[0]).add("horizontal", l[2]).add("vertical", l[1]).add("vertical", l[3])
    s.add("length", l[0], w).add("length", l[1], h)
    return s, l
