# 평면 조인트 시험(김일 2026-12-11) — 자유도 3(u · v 미끄럼 + 법선 둘레 회전) · 한 값 구동 · 사슬 · 한계 · 법칙 · 간섭 · 저장
#   python selftest_kin_planar.py [--src <hu-cad 의 src>]   (또는 환경 변수 HUTIA_SRC, 없으면 이 파일 옆)
import math, os, sys, tempfile
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
src = os.environ.get("HUTIA_SRC") or HERE
if "--src" in args:
    src = args[args.index("--src") + 1]
sys.path.insert(0, os.path.abspath(src)); sys.path.insert(0, HERE)
import cadquery as cq
import numpy as np
import hutia_model as M
import hutia_kin as K
import hutia_kin2 as K2
import hutia_kin_planar as P

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if str(info) else ""), flush=True)
    ok += bool(cond); bad += (not cond)


def doc_of(items):
    doc = {"parts": [], "mates": []}; built = []
    for name, wp, (x, y, z) in items:
        p = M.new_part(name); p["placement"].update(x=x, y=y, z=z); doc["parts"].append(p); built.append((wp, None))
    return doc, built


def moved(T, p):
    return (T @ np.array([*p, 1.0]))[:3]


P.install(); P.install()
check("종류 표에 「평면」 · 움직임 조인트에 들어감", K.TYPES.get("planar") == "평면" and "planar" in K.MOTOR)
doc, built = doc_of([("바닥", cq.Workplane("XY").box(300, 300, 4).translate((0, 0, -2)), (0, 0, 0)),
                     ("판", cq.Workplane("XY").box(40, 20, 4).translate((0, 0, 2)), (0, 0, 0)),
                     ("핀", cq.Workplane("XY").box(4, 4, 10).translate((0, 0, 5)), (15, 0, 4)),
                     ("벽", cq.Workplane("XY").box(4, 60, 20).translate((0, 0, 10)), (60, 0, 0))])
J = P.add_planar(doc, None, "판", o=(0, 0, 0), d=(0, 0, 1))
H = K.add_joint(doc, "revolute", "판", "핀", o=(15, 0, 4), d=(0, 0, 1))   # 사슬: 판 위의 핀
check("u · v 방향 자동: 법선에 수직 · 서로 수직", abs(np.dot(J["u"], J["d"])) < 1e-12 and abs(np.linalg.norm(J["u"]) - 1) < 1e-12)
check("설명 글", "평면" in K.describe(J) and "바닥" in K.describe(J), K.describe(J))

T = K.pose_T(doc, {J["id"]: (0, 10, 5)})["판"]
check("u 10 · v 5 미끄럼: 점 (0,0,0) → (10,5,0)", np.allclose(moved(T, (0, 0, 0)), (10, 5, 0)), moved(T, (0, 0, 0)))
T = K.pose_T(doc, {J["id"]: (90, 0, 0)})["판"]
check("각 90°: 점 (20,0,0) → (0,20,0)(평면 안에서만 돎)", np.allclose(moved(T, (20, 0, 0)), (0, 20, 0)), moved(T, (20, 0, 0)))
T = K.pose_T(doc, {J["id"]: (90, 10, 0)})["판"]
check("각 + 미끄럼: 법선 성분(z)은 늘 그대로", all(abs(moved(T, p)[2] - p[2]) < 1e-9 for p in ((3, 4, 7), (-20, 9, 1))))
Tp = K.pose_T(doc, {J["id"]: (0, 10, 5), H["id"]: 90})
check("사슬: 판 위의 핀은 판 움직임 + 자기 회전", np.allclose(moved(Tp["핀"], (15, 0, 4)), (25, 5, 4)) and np.allclose(moved(Tp["핀"], (17, 0, 4)), (25, 7, 4)),
      moved(Tp["핀"], (17, 0, 4)))
J["drive"] = 1
check("한 값 구동(drive 칸 u): 7 → u 7 mm", np.allclose(moved(K.pose_T(doc, {J["id"]: 7})["판"], (0, 0, 0)), (7, 0, 0)))
J["drive"] = 0
check("한 값 구동(drive 칸 각): 180 → 점 (20,0,0) → (−20,0,0)", np.allclose(moved(K.pose_T(doc, {J["id"]: 180})["판"], (20, 0, 0)), (-20, 0, 0)))
# 기울어진 평면
doc2, _ = doc_of([("a", cq.Workplane("XY").box(10, 10, 10), (0, 0, 0))])
J2 = P.add_planar(doc2, None, "a", o=(0, 0, 0), d=(1, 1, 0), u=(0, 0, 1))
T2 = K.pose_T(doc2, {J2["id"]: (0, 5, 0)})["a"]
check("기울어진 평면(법선 1,1,0 · u = Z): u 5 → z 로 5", np.allclose(moved(T2, (0, 0, 0)), (0, 0, 5)))
T2 = K.pose_T(doc2, {J2["id"]: (37, 3, 4)})["a"]
n = np.array([1, 1, 0]) / math.sqrt(2)
check("기울어진 평면: 어느 값이든 법선 거리는 그대로", all(abs(np.dot(moved(T2, p), n) - np.dot(p, n)) < 1e-9 for p in ((1, 2, 3), (-4, 0, 9))))

# 한계 · 법칙(2차)
K2.set_limit(doc, J["id"], -45, 45); K2.set_limit(doc, J["id"], 0, 20, second=True); K2.set_limit(doc, J["id"], -5, 5, third=True)
hits = K2.limit_hit(doc, K.values(doc, {J["id"]: (10, 25, -8)}))
check("한계: 각 안 · u 25 > 20 · v −8 < −5 둘 다 잡음", sorted((h[3], h[4]) for h in hits) == [("최대", "mm"), ("최소", "mm")], hits)
check("한계: 안쪽 값은 통과", K2.limit_hit(doc, K.values(doc, {J["id"]: (10, 5, 1)})) == [])
K2.set_law(doc, J["id"], "90*t"); K2.set_law(doc, J["id"], "10*t", second=True); K2.set_law(doc, J["id"], "-2*t", third=True)
drv = K2.law_drive(doc, 0.5)
check("법칙: J.1 각 · J.2 u · J.3 v 셋 다 (45, 5, −1)", np.allclose(P.split(J, drv[J["id"]]), (45, 5, -1)), drv)
fr, why = K2.run_law(doc, built, 0, 0.5, steps=4, check=False)
check("법칙 구동: 0.5초까지 한계(각 45 · u 20 · v −5) 안(u 20 · v −5 안) — 끝까지", why is None and len(fr) == 5, why)
K.kin(doc)["laws"] = {J["id"] + ".2": "40*t"}
fr, why = K2.run_law(doc, built, 0, 1, steps=4, check=False)
check("법칙 구동: u 가 20 을 넘으면 그 앞 칸에서 멈춤", why is not None and len(fr) < 5, why)
K.kin(doc)["laws"] = {}

# 간섭(움직이는 동안)
fr = K.simulate(doc, built, J["id"], 0, 0, steps=1)   # 각 0 그대로
J["drive"] = 1
fr = K.simulate(doc, built, J["id"], 0, 40, steps=4)
hit = [f for f in fr if f["hits"]]
check("구동 중 간섭: u 로 밀어 벽(x 58~62)에 닿으면 빨강", hit and any("벽" in h[:2] for f in hit for h in f["hits"]), [(round(f["v"], 1), f["hits"]) for f in hit][:2])
check("구동 중 간섭: 처음 칸은 없음", not fr[0]["hits"])

# 저장 · 열기
tmp = tempfile.mkdtemp(prefix="planar_"); pth = os.path.join(tmp, "k.hutia")

try:
    d0 = M.new_doc(); d0["parts"] = doc["parts"]; d0["kin"] = doc["kin"]; M.save(d0, pth); dl = M.load(pth)
    jl = K.joint(dl, J["id"])
    check("저장 · 열기: 평면 조인트 기록(u · 한계 · drive) 같음", jl["type"] == "planar" and jl["u"] == J["u"] and jl.get("hi2") == 20 and jl.get("drive") == 1)
except Exception as e:
    check("저장 · 열기", False, e)
# 다른 조인트는 그대로
doc3, _ = doc_of([("r", cq.Workplane("XY").box(10, 10, 10), (0, 0, 0)), ("c", cq.Workplane("XY").box(10, 10, 10), (0, 0, 0))])
Jr = K.add_joint(doc3, "revolute", None, "r", o=(0, 0, 0), d=(0, 0, 1)); Jc = K.add_joint(doc3, "cylindrical", None, "c", o=(0, 0, 0), d=(0, 0, 1))
v = K.values(doc3, {Jr["id"]: 30, Jc["id"]: (10, 4)})
check("회전 · 원통 조인트 값은 그대로", v[Jr["id"]] == (30.0, 0.0) and v[Jc["id"]] == (10.0, 4.0), v)
print(f"{ok}/{ok + bad}")
sys.exit(0 if bad == 0 else 1)
