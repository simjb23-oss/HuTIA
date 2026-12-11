# 믹서기 칼날 세트 · 베이스 틀 · 칼날-용기 틈 검사 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_model 을 찾는다
import itertools, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_model.py")):
        sys.path.insert(1, cand); break   # 이 폴더(새 판)가 원본 src 의 옛 판보다 먼저
import numpy as np  # noqa: E402
import cadquery as cq  # noqa: E402
import hutia_model as M  # noqa: E402
import hutia_library as L  # noqa: E402
import hutia_blender_parts as B  # noqa: E402

res = []


def ok(n, c, m=""):
    res.append(bool(c)); print(("[PASS] " if c else "[FAIL] ") + n, m, flush=True)


def build(name, **v):
    d = L.make(name, **v)
    built, env, pe, me = M.rebuild_doc(d)
    errs = {p["name"]: b[1] for p, b in zip(d["parts"], built) if b[1]}
    return d, {p["name"]: b[0].val() for p, b in zip(d["parts"], built) if b[0] is not None}, env, errs or pe or me


def rz(s):
    vs, _ = s.tessellate(0.05)
    P = np.array([v.toTuple() for v in vs])
    return np.hypot(P[:, 0], P[:, 1]), P[:, 2]


def inter(a, b):
    try:
        return a.intersect(b).Volume()
    except Exception:
        return 0.0


names = [t["name"] for t in L.list()]
ok("틀 표에 「믹서기 칼날 세트」 · 「믹서기 베이스」", "믹서기 칼날 세트" in names and "믹서기 베이스" in names)
ok("별명(칼날 · 블렌더 베이스)으로도 찾음", L.get("칼날")["name"] == "믹서기 칼날 세트" and L.get("블렌더 베이스")["name"] == "믹서기 베이스")

# 1. 칼날 세트
d4, S4, env4, e4 = build("믹서기 칼날 세트")
ok("칼날 세트: 7부품 모두 오류 없이 만들어짐", not e4 and len(S4) == 7 and all(s.Volume() > 0 for s in S4.values()), (e4, list(S4)))
r, z = rz(S4["칼날"])
R0 = next(float(p["default"]) for p in B.BLADE_PARAMS if p["name"] == "blade_r")
ok("칼날 끝 반지름 = blade_r(기본 39) ±0.6", abs(r.max() - R0) < 0.6, r.max())
bz = env4["blade_z"]
ok("위 날은 위로 · 아래 날은 아래로 꺾임", z.max() > bz + 1.5 + 5 and z.min() < bz - 5, (z.min(), bz, z.max()))
rr_in = r <= 44 / 2 + 0.5
ok("하우징 위(반지름 22 안)에서 칼날이 하우징 윗면보다 1mm 넘게 뜸", z[rr_in].min() > env4["house_h"] + 1.0, (z[rr_in].min(), env4["house_h"]))
d6, S6, _, e6 = build("믹서기 칼날 세트", blade_n=6)
arm = (S4["칼날"].Volume() - S4["칼날"].Volume() * 0) / 1
v4, v6 = S4["칼날"].Volume(), S6["칼날"].Volume()
hub = math.pi * (22 / 2) ** 2 * 1.5 - math.pi * (6 / 2) ** 2 * 1.5
ok("6날: 날 2개만큼 부피가 늘어남(±12%)", not e6 and abs((v6 - v4) - (v4 - hub) / 2) < 0.12 * (v4 - hub) / 2, (v4, v6, hub))
try:
    L.make("믹서기 칼날 세트", blade_n=5); odd = False
except ValueError:
    odd = True
ok("홀수 날 수는 오류", odd)
try:
    L.make("믹서기 칼날 세트", blade_r=90); rng = False
except ValueError:
    rng = True
ok("범위 밖 값(날 반지름 90)은 오류", rng)
bad = [(a, b, round(inter(S4[a], S4[b]), 4)) for a, b in itertools.combinations(S4, 2) if inter(S4[a], S4[b]) > 1e-3]
ok("칼날 세트: 부품끼리 간섭 0", not bad, bad)
ro, zo = rz(S4["O-링"])
ok("O-링: 홈에 앉고 겉으로 0.2·굵기 튀어나옴", abs(ro.max() - (44 / 2 + 0.2 * 2.4)) < 0.1 and abs(ro.min() - (44 / 2 - 0.8 * 2.4)) < 0.1, (ro.min(), ro.max()))
rc, zc = rz(S4["아래 커플링"])
ok("커플링 이가 아래로(몸통 밑으로 높이 절반)", abs(zc.min() - (-(10 + 1) - 5)) < 1e-3, zc.min())
d40, S40, env40, _ = build("믹서기 칼날 세트", house_h=40)
ok("하우징 높이 30→40: 칼날이 10 올라감", abs((rz(S40["칼날"])[1].min() - z.min()) - 10) < 1e-3)
rs, zs = rz(S4["칼날 축"])
ok("칼날 축이 커플링 밑에서 칼날 위까지", zs.min() <= zc.min() + 6 and zs.max() > z.max() - 10 + 0 and zs.max() >= bz + 1.5 + 4 - 1e-6, (zs.min(), zs.max()))

# 2. 베이스
db, SB, envb, eb = build("믹서기 베이스")
ok("베이스: 4부품 오류 없음", not eb and set(SB) == {"베이스 몸통", "모터", "구동 커플링", "고무발"}, eb)
body = SB["베이스 몸통"]
ok("몸통은 속이 비었음(상자 부피의 15% 안)", body.Volume() < 0.15 * 180 * 200 * 110, body.Volume())
ok("앞면 다이얼 구멍이 뚫림", not body.isInside(cq.Vector(0, -100 + 1.25, 110 * 0.45)) and body.isInside(cq.Vector(0 + 30 / 2 + 3, -100 + 1.25, 110 * 0.45 + 12)))
ok("버튼 구멍 2개 뚫림", all(not body.isInside(cq.Vector(sx * (15 + 18), -100 + 1.25, 49.5)) for sx in (-1, 1)))
ok("인터록 구멍이 안착 링에 뚫림", not body.isInside(cq.Vector(60 - 6, 0, 110 + 6)) and body.isInside(cq.Vector(60 - 6 - 8, 0, 110 + 6)))
ok("구동 구멍(커플링 + 6)", not body.isInside(cq.Vector(17.5, 0, 110 - 1)))
rf, zf = rz(SB["고무발"])
ok("고무발 4개 · 바닥 밑 6mm", len(SB["고무발"].Solids()) == 4 and abs(zf.min() + 6) < 1e-6 and abs(zf.max()) < 1e-6)
badb = [(a, b) for a, b in itertools.combinations(SB, 2) if inter(SB[a], SB[b]) > 1e-3]
ok("베이스: 부품끼리 간섭 0", not badb, badb)
_, rzc = rz(SB["구동 커플링"])
ok("구동 커플링 이 끝이 베이스 윗면 아래(손이 안 닿게)", rzc.max() < 110, rzc.max())

# 3. 칼날-용기 틈
def jar(ri, floor_z, h=160.0, t=3.0, hole_r=23.0):
    prof = [(hole_r, floor_z - t), (ri + t, floor_z - t), (ri + t, floor_z + h), (ri, floor_z + h), (ri, floor_z), (hole_r, floor_z)]
    return cq.Workplane("XZ").polyline(prof).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()


blade = S4["칼날"]; hz = env4["house_h"]; fl = z.min() - 4.0   # 용기 바닥: 날 맨 아래보다 4mm 아래
c = B.clearance(blade, jar(46.0, fl))
ok("틈 검사: 안지름 92 용기 → 옆 틈 6.6 · 바닥 틈 4 · 통과", c["ok"] and abs(c["side"] - (46 - r.max())) < 0.3 and abs(c["bottom"] - 4) < 0.2, c)
c = B.clearance(blade, jar(r.max() + 2.5, fl))
ok("새 규정 3mm: 옆 틈 2.5 는 이제 불통과(예전 2mm 규정이면 통과)", not c["ok"] and c["where"] == "옆" and "규정 3mm" in c["msg"]
   and B.clearance(blade, jar(r.max() + 2.5, fl), min_side=2.0)["ok"], c["msg"])
ok("규정 상수 MIN_SIDE = 3 · MIN_BOTTOM = 1.5", B.MIN_SIDE == 3.0 and B.MIN_BOTTOM == 1.5)
c = B.clearance(blade, jar(41.5, fl))
ok("틈 검사: 안지름 83 → 옆 틈 2.1 < 3 · 불통과 글", not c["ok"] and c["where"] == "옆" and "옆 틈" in c["msg"], c["msg"])
c = B.clearance(blade, jar(46.0, z.min() - 1.0))
ok("틈 검사: 바닥이 날 1mm 아래 → 바닥 틈 불통과", not c["ok"] and c["where"] == "바닥" and abs(c["gap"] - 1.0) < 0.2, c["msg"])
c = B.clearance(blade, jar(38.0, fl))
ok("틈 검사: 용기가 날보다 좁으면 겹침 · 불통과", not c["ok"] and c["gap"] < 0 and "겹칩니다" in c["msg"], c["msg"])
jd = M.new_doc(); jd["parts"] = []
jp = M.new_part("용기"); jp["material"] = "트라이탄"; jd["parts"].append(jp)
M.new_feature(jp, "revolve", pts=[[23, -3], [49, -3], [49, 160], [46, 160], [46, 0], [23, 0]], angle=360.0)
c = B.check_docs(d4, jd, jar_part="용기", jar_z=fl)
ok("check_docs: 두 문서(칼날 세트 · 용기 문서)를 바로 검사", c["ok"] and abs(c["side"] - (46 - r.max())) < 0.3, c)

# 4. 옛 hutia_blender_blade(4날 · 6날 틀)를 합친 것
import hutia_blender_blade  # noqa: F401 — 옛 틀이 먼저 붙어 있어도
B.install()
names = [t["name"] for t in L.list()]
ok("칼날 틀은 「믹서기 칼날 세트」 하나 — 옛 4날 · 6날 이름은 별칭", "믹서기 칼날 4날" not in names and "믹서기 칼날 6날" not in names
   and all(L.get(a)["name"] == "믹서기 칼날 세트" for a in ("믹서기 칼날 4날", "믹서기 칼날 6날", "6날 칼날", "칼날 어셈블리", "블렌더 칼날")))
ok("값 15개 이상 · 옛 값 이름 모두 받음", len(B.NEW[0]["params"]) >= 15 and set(B.OLD_KEYS) <= {"blade_d", "bend", "housing_d", "housing_h", "cpl_d", "cpl_h", "cpl_teeth"})
kinds6 = [k[1] for k in B.blade_kinds(6, 1)]
ok("6날 = 위 2 · 평날 2 · 아래 2(평날 섞임), 평날 끄면 위 3 · 아래 3", kinds6 == ["위 날", "평날", "아래 날"]
   and [k[1] for k in B.blade_kinds(6, 0)] == ["위 날", "아래 날"] and [k[1] for k in B.blade_kinds(4, 1)] == ["위 날", "아래 날"])
P6 = B._pts(S6["칼날"]); r6 = np.hypot(P6[:, 0], P6[:, 1]); z6 = P6[:, 2]; bz6 = build("믹서기 칼날 세트", blade_n=6)[2]["blade_z"]
tip = r6 > 38
flat_hits = np.sum(np.abs(z6[tip] - (bz6 + 0.75)) < 0.9)
ok("6날 평날 끝이 허브 높이에 있음", flat_hits > 4 and z6[tip].max() > bz6 + 5 and z6[tip].min() < bz6 - 5, (flat_hits, bz6))
dold = B.make_blade_set(blade_d=90, bend=25, housing_h=26, blade_n=6)
cc = B.check(dold)
ok("옛 이름으로 만들기(지름 90 · 굽힘 25 · 하우징 26) + check(): 간섭 0 · 끝 지름 90±1.2", not cc["errors"] and not cc["interference"]
   and abs(cc["tip_d"] - 90) < 1.2, (cc["errors"], cc["interference"], cc["tip_d"]))
ok("면 띄우기: 베어링 안 · 밖이 축 · 하우징에서 0.01 떨어짐", abs(rz(S4["베어링 아래"])[0].min() - (4 + B.GAP)) < 1e-3
   and abs(rz(S4["베어링 아래"])[0].max() - (11 - B.GAP)) < 1e-3)
r8, z8 = rz(build("믹서기 칼날 세트", bend_at=14)[1]["칼날"])
ok("굽힘 위치 8→14: 끝 반지름은 그대로 · 끝 높이 차가 줄어듦", abs(r8.max() - R0) < 0.6 and (z8.max() - z8.min()) < (z.max() - z.min()), (z8.max() - z8.min(), z.max() - z.min()))
try:
    import hutia_blender_jar as J
    J.install(); jd15 = L.make("믹서기 용기", 용량=1.5)
    jz = B.jar_z_for(d4, jd15)
    c = B.check_docs(d4, jd15, jar_part="용기")
    ok("김춘배 1.5L 용기 · 하우징 6mm 솟음(자동 높이) · 기본 날 → 옆 3 · 바닥 1.5 통과", abs(jz - (30 - 6 - 4)) < 1e-6 and c["ok"], (jz, c["msg"], c.get("side"), c.get("bottom")))
    # 날 반지름 식 = 바닥 반폭 − 벽 − 4 → 모든 용량에서 옆 틈 ≥ 3
    for cap in (0.6, 1.0, 2.0):
        jdc = L.make("믹서기 용기", 용량=cap); rr = B.blade_r_for(jdc)
        bd = L.make("믹서기 칼날 세트", blade_r=rr)
        c = B.check_docs(bd, jdc, jar_part="용기")
        ok(f"{cap}L 용기: 날 r = 바닥 반폭 − 벽 − 4 = {rr} → 옆 틈 ≥ 3 · 통과", c["ok"] and c["side"] >= 3.0, (c["msg"], round(c["side"] or -1, 2)))
except ImportError:
    print("[건너뜀] hutia_blender_jar 없음")


print(f"\n{sum(res)}/{len(res)} 통과")
sys.exit(0 if all(res) else 1)
