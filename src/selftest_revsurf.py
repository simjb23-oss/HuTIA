# 회전 곡면 자체 시험(조태산 2026-12-11) — HUTIA_SRC 에서 원본 src 를 찾는다
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand); break
import cadquery as cq  # noqa: E402
import hutia_revsurf as RS  # noqa: E402
V = cq.Vector
res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


# 1) 곧은 선 r=20, z 0~50 을 Z 축 360° → 원통 옆면 2π·20·50
ln = cq.Edge.makeLine(V(20, 0, 0), V(20, 0, 50))
s, rep = RS.make(RS.chain([ln]), ((0, 0, 0), (0, 0, 1)))
ok("곧은 선 360° → 원통 옆면 넓이 6283.19", abs(rep["area"] - 2 * math.pi * 20 * 50) < 1e-3, rep)
ok("열린 단면 → 닫힘 아님", rep["closed"] is False)
# 2) 두 각: 앞 90 + 뒤 30 = 120°
s, rep = RS.make(RS.chain([ln]), ((0, 0, 0), (0, 0, 1)), 90, 30)
ok("두 각 90 + 30 → 120° 넓이 = 1/3", abs(rep["area"] - 2 * math.pi * 20 * 50 / 3) < 1e-3 and rep["angle"] == 120, rep)
ang = sorted(round(math.degrees(math.atan2(v.Y, v.X))) for v in s.Vertices())
ok("뒤 각 30 → 시작이 −30°, 끝이 +90°", min(ang) == -30 and max(ang) == 90, ang)
# 3) 컵 단면(꺾인 선 3토막, 양 끝이 축에 닿음) → 닫힌 껍질 → 입체
pts = [V(0, 0, 0), V(30, 0, 0), V(25, 0, 60), V(0, 0, 60)]
es = [cq.Edge.makeLine(pts[i], pts[i + 1]) for i in range(3)]
w = RS.chain(es)
s, rep = RS.make(w, ((0, 0, 0), (0, 0, 1)), solid=True)
vol = math.pi * 60 / 3 * (30 ** 2 + 30 * 25 + 25 ** 2)
ok("양 끝이 축에 닿는 꺾인 단면 360° → 입체(원뿔대 부피)", abs(rep["volume"] - vol) < 1e-2 and rep["closed"], (rep["volume"], round(vol, 2)))
ok("입체로 닫은 것은 유효한 Solid", isinstance(s, cq.Solid) and s.isValid())
# 4) 한 선만 골라도 이어진 선까지(chain + whole)
whole = cq.Wire.assembleEdges(es)
w1 = RS.chain([es[1]], whole)
ok("한 토막만 골라도 이어진 3토막 한 줄", len(w1.Edges()) == 3 and abs(w1.Length() - whole.Length()) < 1e-9, len(w1.Edges()))
# 5) 축을 곧은 선(Edge)으로
axe = cq.Edge.makeLine(V(0, 0, 0), V(0, 0, 10))
s, rep = RS.make(RS.chain([ln]), axe, 180)
ok("축 = 고른 곧은 선 · 180° → 넓이 반", abs(rep["area"] - math.pi * 20 * 50) < 1e-3, rep["area"])
# 6) 오류들
try:
    RS.make(RS.chain([cq.Edge.makeLine(V(-10, 0, 0), V(10, 0, 20))]), ((0, 0, 0), (0, 0, 1))); bad = None
except RuntimeError as e:
    bad = str(e)
ok("축을 가로지르는 단면 → 거절", bad and "가로지" in bad, bad)
try:
    RS.make(RS.chain([ln]), ((0, 0, 0), (0, 0, 1)), 300, 100); bad = None
except RuntimeError as e:
    bad = str(e)
ok("두 각 합 > 360 → 거절", bad and "360" in bad, bad)
try:
    RS.make(RS.chain([ln]), ((0, 0, 0), (0, 0, 1)), solid=True); bad = None
except RuntimeError as e:
    bad = str(e)
ok("열린 단면을 입체로 → 까닭 있는 거절", bad and "입체" in bad, bad)
try:
    RS.chain([es[0], es[2]]); bad = None
except RuntimeError as e:
    bad = str(e)
ok("떨어진 두 선 → 한 줄로 안 이어짐 안내", bad and "토막" in bad, bad)
# 7) 스플라인(용기 돔 곡선) 단면
sp = cq.Edge.makeSpline([V(0, 0, 80), V(20, 0, 76), V(35, 0, 60), V(40, 0, 40)])
s, rep = RS.make(RS.chain([sp]), ((0, 0, 0), (0, 0, 1)))
ok("스플라인 돔 단면 → 곡면 1면, 넓이 > 0", rep["faces"] == 1 and rep["area"] > 1000 and rep["closed"] is False, rep)
print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
