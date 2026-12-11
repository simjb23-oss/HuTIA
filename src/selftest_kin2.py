# 기구학 2차 계산 시험(김호철 2026-12-10) — 구속→조인트 · 한계 · 법칙 구동 · 센서 그래프 · 쓸고 간 부피 · 영상
import math, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import numpy as np
import hutia_model as M
import hutia_assembly as A
import hutia_kin as K
import hutia_kin2 as K2

ok = 0; bad = 0; TMP = tempfile.mkdtemp(prefix="kin2_")


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if str(info) else ""), flush=True)
    ok += bool(cond); bad += (not cond)


def face(wp, kind, n=None, r=None):
    for k, f in enumerate(wp.val().Faces()):
        if f.geomType() != kind:
            continue
        if n is not None and f.normalAt(f.Center()).dot(cq.Vector(*n)) < 0.99:
            continue
        if r is not None and kind == "CYLINDER":
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            if abs(BRepAdaptor_Surface(f.wrapped).Cylinder().Radius() - r) > 1e-6:
                continue
        return k
    raise RuntimeError("면 없음")


# 바닥: 판 + 핀(반지름 5, 가운데 (0,0)) + 레일(옆면 +Y 가 y=40)
base = cq.Workplane("XY").box(200, 200, 10).translate((0, 0, -5)).union(cq.Workplane("XY").circle(5).extrude(30)) \
    .union(cq.Workplane("XY").box(200, 10, 10).translate((0, 35, 5)))
plate = cq.Workplane("XY").box(60, 20, 4).translate((20, 0, 2)).faces(">Z").workplane(centerOption="CenterOfBoundBox").center(-20, 0).hole(10.0)   # 핀에 끼우는 팔(구멍 가운데 0,0)
grip = cq.Workplane("XY").box(6, 6, 10).translate((0, 0, 5))
slider = cq.Workplane("XY").box(20, 20, 10).translate((0, 0, 5))
pin2 = cq.Workplane("XY").circle(3).extrude(20)
flat = cq.Workplane("XY").box(10, 10, 4).translate((0, 0, 2))
doc = {"parts": [], "mates": [], "params": [{"name": "rpm", "expr": "60"}]}; built = []
for name, wp, (x, y, z) in (("바닥", base, (0, 0, 0)), ("팔", plate, (0, 0, 0)), ("손잡이", grip, (40, 0, 4)),
                            ("슬라이더", slider, (-50, 50, 0)), ("핀2", pin2, (60, -60, 0)), ("판", flat, (-60, -60, 0))):
    p = M.new_part(name); p["placement"].update(x=x, y=y, z=z); doc["parts"].append(p); built.append((wp, None))
FR = lambda wp, *a, **k: M.face_ref(wp, face(wp, *a, **k))
A.add(doc, "fix", None, "바닥")
A.add(doc, "coaxial", "바닥", "팔", base_ref=FR(base, "CYLINDER", r=5), move_ref=FR(plate, "CYLINDER", r=5))
A.add(doc, "contact", "바닥", "팔", base_ref=FR(base, "PLANE", (0, 0, 1)), move_ref=FR(plate, "PLANE", (0, 0, -1)))
A.add(doc, "center", "팔", "손잡이")
A.add(doc, "contact", "바닥", "슬라이더", base_ref=FR(base, "PLANE", (0, 0, 1)), move_ref=FR(slider, "PLANE", (0, 0, -1)))
# 레일 옆면(+Y 쪽을 보는 면은 y=40) — 슬라이더의 -Y 면이 닿음
k_rail = next(k for k, f in enumerate(base.val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).dot(cq.Vector(0, 1, 0)) > 0.99 and abs(f.Center().y - 40) < 1e-6)
A.add(doc, "contact", "바닥", "슬라이더", base_ref=M.face_ref(base, k_rail), move_ref=FR(slider, "PLANE", (0, -1, 0)))
k_pin2hole = FR(base, "CYLINDER", r=5)
A.add(doc, "coaxial", "바닥", "핀2", base_ref=k_pin2hole, move_ref=FR(pin2, "CYLINDER", r=3))
A.add(doc, "contact", "바닥", "판", base_ref=FR(base, "PLANE", (0, 0, 1)), move_ref=FR(flat, "PLANE", (0, 0, -1)))

# H410 처럼 자동 추정이 단 구속: 방향만 준 가운데 맞춤(axes) · 틈 두고 마주본 곡면 점
for name, wp, xyz in (("축2", cq.Workplane("XY").circle(5).extrude(20), (0, 0, 40)), ("판2", flat, (60, 60, 0))):
    p = M.new_part(name); p["placement"].update(x=xyz[0], y=xyz[1], z=xyz[2]); doc["parts"].append(p); built.append((wp, None))
A.add(doc, "coaxial", "바닥", "축2", base_ref=FR(base, "CYLINDER", r=5), move_ref=FR(built[-2][0], "CYLINDER", r=5))
A.add(doc, "center", "바닥", "축2", off=[0, 0, 40], axes=[[0.0, 0.0, 1.0]])
A.add(doc, "contact", "바닥", "판2", base_ref=FR(base, "PLANE", (0, 0, 1)), move_ref=FR(flat, "PLANE", (0, 0, -1)))
A.add(doc, "surface", "바닥", "판2", pts=[[0, 0, 0, 0, 0, 0, 1, 0, 0, 2.0], [0, 0, 0, 0, 0, 0, 0, 1, 0, 2.0]])

# ① 구속 → 조인트
props = K2.convert(doc, built)
by = {p["move"]: p for p in props}
for p in props:
    print("   ", K2.describe_prop(p))
r = by.get("팔")
check("같은 축 + 축 방향 맞닿음 → 회전(팔), 축 = 핀(0,0) 세로", r and r["type"] == "revolute" and abs(abs(r["d"][2]) - 1) < 1e-9 and np.hypot(r["o"][0], r["o"][1]) < 1e-6, r)
check("붙은 부품(가운데 맞춤) 손잡이는 팔을 따라감(follow)", r and r.get("follow") == ["손잡이"], r and r.get("follow"))
s = by.get("슬라이더")
check("서로 다른 방향 면 둘 → 미끄럼(슬라이더), 방향 = X", s and s["type"] == "prismatic" and abs(abs(s["d"][0]) - 1) < 1e-9, s)
check("같은 축만 → 원통(핀2)", by.get("핀2", {}).get("type") == "cylindrical", by.get("핀2"))
check("한 방향 면만(판) → 평면 — 건너뜀 · 까닭", by.get("판", {}).get("type") is None and "평면" in by["판"]["why"], by.get("판"))
check("같은 축 + 축 방향만 준 가운데 맞춤 → 회전(축2)", by.get("축2", {}).get("type") == "revolute", by.get("축2"))
check("틈 2 mm 두고 마주본 곡면 점은 안 막음 → 판2 는 평면(건너뜀)", by.get("판2", {}).get("type") is None and "평면" in by["판2"]["why"], by.get("판2"))
props = [p for p in props if p["move"] not in ("축2", "판2")]
check("손잡이는 조인트 제안 아님(붙음) · 바닥(고정)은 없음", by.get("손잡이", {}).get("type") is None and "바닥" not in by)
js = K2.apply(doc, props)
check("제안 넣기 → 조인트 3개(회전 · 미끄럼 · 원통)", sorted(j["type"] for j in js) == ["cylindrical", "prismatic", "revolute"], [j["type"] for j in js])
check("다시 변환하면 이미 움직이는 부품은 빠짐", not [p for p in K2.convert(doc, built) if p["type"] and p["move"] != "축2"])
JR = next(j["id"] for j in js if j["type"] == "revolute"); JP = next(j["id"] for j in js if j["type"] == "prismatic"); JC = next(j["id"] for j in js if j["type"] == "cylindrical")
pl = K.pose(doc, {JR: 90.0}); gi = 2
q = np.array(M.to_world(pl[gi], (0, 0, 0)))
check("팔 90° → 손잡이도 핀 둘레로 90°(40,0 → 0,40)", np.allclose(q[:2], [0, 40], atol=1e-6), q)

# ② 한계
K2.set_limit(doc, JR, -30, 90); K2.set_limit(doc, JC, 0, 15, second=True)
h = K2.limit_hit(doc, K.values(doc, {JR: 120.0}))
check("회전 120° > 최대 90° → 한계 넘음 알림", h and h[0][3] == "최대" and "한계 넘음" in K2.limit_text(h[0]), h and K2.limit_text(h[0]))
check("한계 안(−30°) 은 통과 · 원통 거리 쪽 16 mm 는 걸림", not K2.limit_hit(doc, K.values(doc, {JR: -30.0})) and K2.limit_hit(doc, K.values(doc, {JC: (0.0, 16.0)})))
try:
    K2.set_limit(doc, JR, 10, 5); e = None
except ValueError as ex:
    e = ex
check("최소 > 최대 는 막음", e is not None)

# ③ 법칙 구동(한계에서 멈춤)
K2.set_law(doc, JR, "360*t")
fr, stop = K2.run_law(doc, built, 0.0, 1.0, 12)
check("법칙 θ=360·t 를 0~1 s 12칸 → 90° 칸(t=0.25)까지 가고 멈춤", len(fr) == 4 and stop and stop[0][0] == JR and abs(fr[-1]["vals"][JR][0] - 90) < 1e-9, (len(fr), stop))
try:
    K2.set_law(doc, JR, "360*tt"); e = None
except Exception as ex:
    e = ex
check("틀린 식(모르는 이름)은 넣을 때 막음", e is not None, e)
K2.set_limit(doc, JR, None, None)
K2.set_law(doc, JR, "rpm*6*t")   # 파라미터 표 rpm=60 → 360°/s
fr, stop = K2.run_law(doc, built, 0.0, 1.0, 72, check=False)
check("파라미터 식 rpm*6*t(rpm=60) → 1 s 에 360°, 멈춤 없음", stop is None and abs(fr[-1]["vals"][JR][0] - 360) < 1e-9)
K2.set_law(doc, JP, "50*t")
fr2, _ = K2.run_law(doc, built, 0.0, 1.0, 10, check=False)
check("법칙 둘(회전 + 미끄럼 50·t) 같이", abs(fr2[-1]["vals"][JP][1] - 50) < 1e-9 and abs(fr2[-1]["vals"][JR][0] - 360) < 1e-9)

# ④ 센서 · 그래프 · 쓸고 간 부피
sen = K2.add_sensor(doc, "팔", (20.0, 0.0, 4.0))
t, P = K2.track(fr, sen); V, Ac = K2.derivs(t, P)
w = 2 * math.pi; sp = np.linalg.norm(V, axis=1)[5:-5]; ac = np.linalg.norm(Ac, axis=1)[5:-5]
check("센서(반지름 20) 속력 = ω·r = 125.66 mm/s (1% 안)", abs(sp.mean() - w * 20) / (w * 20) < 0.01, round(sp.mean(), 2))
check("가속도 = ω²·r = 789.6 mm/s² (2% 안, 구심)", abs(ac.mean() - w * w * 20) / (w * w * 20) < 0.02, round(ac.mean(), 1))
check("궤적은 반지름 20 원(점 오차 < 1e-6)", np.allclose(np.hypot(P[:, 0], P[:, 1]), 20, atol=1e-6))
png = K2.plot(t, P, V, Ac, os.path.join(TMP, "g.png"), "점1"); cs = K2.save_csv(t, P, V, Ac, os.path.join(TMP, "g.csv"))
check("그래프 PNG · CSV(73줄 + 머리)", os.path.getsize(png) > 10000 and len(open(cs, encoding="utf-8-sig").read().splitlines()) == 74)
K.kin(doc)["laws"] = {}; K2.set_law(doc, JP, "50*t")
fr3, _ = K2.run_law(doc, built, 0.0, 1.0, 10, check=False)
sw = K2.swept(doc, built, fr3, names=["슬라이더"], path=os.path.join(TMP, "sw.step"))
want = (20 + 50) * 20 * 10
check("쓸고 간 부피(슬라이더 50 mm) = (20+50)×20×10 = 14000 mm³ (0.5% 안) · STEP", abs(sw["vol"] - want) / want < 0.005 and os.path.getsize(sw["path"]) > 1000, (round(sw["vol"], 1), sw["n"], sw["method"]))
rd = cq.importers.importStep(sw["path"]).val()
check("STEP 다시 읽어도 같은 부피", abs(rd.Volume() - sw["vol"]) < 1.0, round(rd.Volume(), 1))
swm = K2.swept(doc, built, fr3, names=["슬라이더"], path=os.path.join(TMP, "swm.step"), method="mesh")
rdm = cq.importers.importStep(swm["path"]).val()
check("삼각망 길(복셀 → 겉면 → 삼각형 STEP)도 14000 mm³ 의 3% 안 · STEP 이 입체", abs(swm["vol"] - want) / want < 0.03 and rdm.isValid() and abs(rdm.Volume() - swm["vol"]) / want < 0.03, (round(swm["vol"]), swm["method"], round(rdm.Volume()), swm["s"]))
K.kin(doc)["laws"] = {}; K2.set_law(doc, JR, "180*t")
fr4, _ = K2.run_law(doc, built, 0.0, 1.0, 18, check=False)
sw2 = K2.swept(doc, built, fr4, names=["팔"], max_n=19)
one = plate.val().Volume()
check("팔 180° 쓸고 간 부피 > 팔 하나 · 반원 띠보다 작음", one < sw2["vol"] < math.pi * 52 ** 2 / 2 * 4 + one, (round(one), round(sw2["vol"]), sw2["s"]))

# ⑤ 영상
from PIL import Image
d = os.path.join(TMP, "frames"); os.makedirs(d)
for k in range(10):
    Image.new("RGB", (321, 241), (20 * k, 100, 200)).save(os.path.join(d, f"frame_{k:04d}.png"))
ff = r"C:\Users\USER\.genteam\agents\agent_n0aqb8ehx1bh\tools\ffmpeg\bin\ffmpeg.exe"
if os.path.exists(ff):
    os.environ["HUTIA_FFMPEG"] = ff
mp = K2.encode(d, os.path.join(TMP, "v"), 10)
check("ffmpeg 있으면 MP4(홀수 크기도 맞춤)", K2.ffmpeg_path() is None or (mp.endswith(".mp4") and os.path.getsize(mp) > 1000), mp)
real = K2.ffmpeg_path; K2.ffmpeg_path = lambda: None
gf = K2.encode(d, os.path.join(TMP, "v2"), 10); K2.ffmpeg_path = real
check("ffmpeg 없으면 GIF", gf.endswith(".gif") and Image.open(gf).n_frames == 10, gf)
print(f"결과: {ok}개 통과 · {bad}개 실패", flush=True)
