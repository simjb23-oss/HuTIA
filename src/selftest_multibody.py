# hutia_multibody 자체 시험(주철민 2026-12-10): 멀티바디(바디 · 더하기 · 빼기 · 교차) · 퍼블리케이션(공개 이름으로 다른 부품이 참조)
import math, copy
import cadquery as cq
import hutia_model as M, hutia_partdesign as P, hutia_multibody as MB
ok = 0; bad = []


def check(name, cond, info=""):
    global ok
    if cond:
        ok += 1; print("통과", name, info, flush=True)
    else:
        bad.append(name); print("실패", name, info, flush=True)


def vol(s):
    return s.val().Volume() if s is not None else 0.0


B = 40 * 20 * 10
# ── 멀티바디 ──
d = M.new_doc(); pt = d["parts"][0]
M.new_feature(pt, "pad", profile="rect", w=40.0, h=20.0, z=0.0, depth=10.0)          # 파트 바디
b2 = MB.add_body(pt)                                                                 # 바디.1 (작업 중)
check("새 바디가 작업 중인 바디", pt.get("work_body") == b2["id"])
cyl = M.new_feature(pt, "pad", profile="circle", d=10.0, x=0.0, y=0.0, z=-5.0, depth=20.0)
check("새 작업이 그 바디에 들어감", cyl.get("body") == b2["id"])
s, e, _ = P.build(pt)
check("안 합친 바디도 보임(묶음)", not e and len(s.val().Solids()) == 2, f"{len(s.val().Solids())}개")
check("바디마다 입체", set(pt["_bodies"]) == {"", b2["id"]} and abs(vol(pt["_bodies"][b2["id"]]) - math.pi * 25 * 20) < 0.5)
# 빼기
rm = MB.combine(pt, b2["id"], "cut")
check("빼기 뒤 파트 바디로 돌아감", not pt.get("work_body"))
s, e, _ = P.build(pt)
check("바디 빼기(관통 구멍)", not e and abs(vol(s) - (B - math.pi * 25 * 10)) < 0.5, f"{vol(s):.1f}")
check("쓴 바디는 닫힘", b2["id"] not in pt["_bodies"])
# 더하기로 바꾸기
rm["type"] = "body_add"
s, e, _ = P.build(pt)
check("바디 더하기", not e and abs(vol(s) - (B + math.pi * 25 * 10)) < 0.5, f"{vol(s):.1f}")
rm["type"] = "body_intersect"
s, e, _ = P.build(pt)
check("바디 교차", not e and abs(vol(s) - math.pi * 25 * 10) < 0.5, f"{vol(s):.1f}")
# 끄면 다시 따로
rm["suppressed"] = True
s, e, _ = P.build(pt)
check("불리언 끄면 바디 둘", not e and len(s.val().Solids()) == 2)
rm["suppressed"] = False; rm["type"] = "body_remove"
# 닫힌 바디에 작업 → 그 작업만 오류
late = M.new_feature(pt, "fillet", r=0.5, sel="all"); late["body"] = b2["id"]
s, e, _ = P.build(pt)
check("닫힌 바디 작업은 오류 · 나머지는 그대로", late["id"] in e and abs(vol(s) - (B - math.pi * 25 * 10)) < 0.5, e.get(late["id"], ""))
pt["features"].remove(late)
# 바디 안 작업 고치기(앞 단계) → 결과 따라옴
cyl["params"]["d"] = 6.0
s, e, _ = P.build(pt)
check("바디 안 치수 고침 → 빼기 따라옴", not e and abs(vol(s) - (B - math.pi * 9 * 10)) < 0.5)
# 트리 글 · 바디 목록
t = P.tree(pt)
check("트리에 바디 표시", "⟨바디.1⟩" in t and "⟨바디.1 → 파트 바디⟩" in t, t.replace("\n", " | "))
bl = MB.bodies(pt)
check("바디 목록", [b["name"] for b in bl] == ["파트 바디", "바디.1"] and bl[1]["consumed_by"] == rm["id"] and bl[1]["features"] == [cyl["id"]])
# 순서 지키기: 바디 안 작업을 바디 앞으로 못 옮김 · 쓰이는 바디는 지우면 안 됨(refs_of)
try:
    P.move_feature(pt, cyl["id"], 0); moved = True
except RuntimeError:
    moved = False
check("바디 안 작업을 바디 앞으로 못 옮김", not moved)
check("바디는 쓰이는 중(refs_of)", b2["id"] in P.refs_of(cyl) and b2["id"] in P.refs_of(rm))
# 여기까지 보기: 바디 안 작업이면 그 바디 입체
s, e, _ = M.rebuild(pt, upto=cyl["id"])
check("여기까지 보기 = 그 바디", abs(vol(s) - math.pi * 9 * 20) < 0.5, f"{vol(s):.1f}")
s, e, _ = M.rebuild(pt, upto=cyl["id"], before=True)
check("면 고르기(앞까지) = 그 바디 앞(비어 있음)", s is None)
# 작업 중인 바디 바꾸기 · 세 바디 · 바디끼리
d = M.new_doc(); pt = d["parts"][0]
M.new_feature(pt, "pad", profile="rect", w=30.0, h=30.0, z=0.0, depth=10.0)
ba = MB.add_body(pt, "판"); M.new_feature(pt, "pad", profile="rect", w=10.0, h=10.0, z=10.0, depth=5.0)
bb_ = MB.add_body(pt, "핀"); M.new_feature(pt, "pad", profile="circle", d=4.0, z=8.0, depth=10.0)
MB.combine(pt, bb_["id"], "cut", target=ba["id"])          # 핀을 판에서 빼고
check("바디끼리 빼면 받는 바디로", pt.get("work_body") == ba["id"])
MB.set_work_body(pt, "")
M.new_feature(pt, "fillet", r=0.5, sel="|Z")               # 파트 바디에 필렛
MB.combine(pt, ba["id"], "add")
s, e, _ = P.build(pt)
ref = 30 * 30 * 10 - 4 * (0.5 ** 2) * (1 - math.pi / 4) * 10 + 10 * 10 * 5 - math.pi * 4 * 5   # 핀은 판에서만 뺌
check("세 바디 · 작업 중 바디 바꾸기", not e and abs(vol(s) - ref) < 0.5, f"{vol(s):.1f} / {ref:.1f} {e}")
# 저장 · 열기(바디 정보가 남음)
import tempfile, os
fp = os.path.join(tempfile.gettempdir(), "mb_test.hutia"); M.save(d, fp); d2 = M.load(fp)
s2, e2, _ = P.build(d2["parts"][0])
check("저장 · 열기", not e2 and abs(vol(s2) - vol(s)) < 1e-6 and "_bodies" not in open(fp, encoding="utf-8").read())
# 옛 부품(바디 없음)은 예전 그대로
d = M.new_doc(); pt = d["parts"][0]
M.new_feature(pt, "pad", profile="rect", w=40.0, h=20.0, z=0.0, depth=10.0)
s, e, _ = P.build(pt)
check("바디 없는 부품은 예전 길", not MB.is_multi(pt) and "_bodies" not in pt and abs(vol(s) - B) < 1e-6)

# ── 퍼블리케이션 ──
d = M.new_doc(); A = d["parts"][0]; A["name"] = "몸통"
M.new_feature(A, "pad", profile="rect", w=40.0, h=40.0, z=0.0, depth=20.0)
M.new_feature(A, "hole", d=8.0, x=0.0, y=0.0)
built, env, _, _ = M.rebuild_doc(d)
sA = built[0][0]
top = next(i for i, f in enumerate(sA.val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99)
cylf = next(i for i, f in enumerate(sA.val().Faces()) if f.geomType() == "CYLINDER")
MB.publish(A, "윗면", "face", sA, top)
MB.publish(A, "구멍축", "axis", sA, cylf)
check("공개 둘", [q["name"] for q in A["pubs"]] == ["윗면", "구멍축"])
try:
    MB.publish(A, "윗.면", "face", sA, top); okname = False
except RuntimeError:
    okname = True
check("이름에 . 은 거절", okname)
Bp = M.new_part("뚜껑"); d["parts"].append(Bp)
Bp["placement"].update(x=100.0, y=0.0, z=0.0)
sk = M.new_feature(Bp, "sketch", plane="pub:몸통/윗면")
M.new_feature(Bp, "pad", profile="circle", d="@몸통/구멍축.d", x=0.0, y=0.0, z="={몸통/윗면.cz} + 1", depth=3.0)
built, env, _, _ = M.rebuild_doc(d)
sB = built[1][0]
check("뚜껑 만들어짐", not built[1][1] and sB is not None, str(built[1][1]))
bbB = sB.val().BoundingBox()
# 뚜껑은 x=100 에 놓여 있으므로 자기 좌표로 바뀐 몸통 윗면 높이 = 20(z 는 그대로), 구멍 지름 8
check("@ 지름 = 8", abs(bbB.xlen - 8) < 1e-6, f"{bbB.xlen:.3f}")
check("={…}+1 높이 = 21", abs(bbB.zmin - 21) < 1e-6, f"{bbB.zmin:.3f}")
_, plane = Bp["_ctx"]["sketches"][sk["id"]]
check("스케치 평면 = 몸통 윗면(z 20)", abs(plane.origin.z - 20) < 1e-6 and abs(plane.zDir.z - 1) < 1e-9)
# 몸통이 바뀌면 따라옴(이름은 그대로)
A["features"][0]["params"]["depth"] = 30.0; A["features"][1]["params"]["d"] = 10.0
built, env, _, _ = M.rebuild_doc(d)
bbB = built[1][0].val().BoundingBox()
check("몸통 바뀜 → 뚜껑 따라옴", abs(bbB.xlen - 10) < 1e-6 and abs(bbB.zmin - 31) < 1e-6, f"{bbB.xlen:.2f} {bbB.zmin:.2f}")
# 몸통을 옮기면 자기 좌표로 바뀌어 들어옴(z +5)
A["placement"]["z"] = 5.0
built, env, _, _ = M.rebuild_doc(d)
bbB = built[1][0].val().BoundingBox()
check("몸통 자리 옮김 → 자기 좌표로", abs(bbB.zmin - 36) < 1e-6, f"{bbB.zmin:.2f}")
A["placement"]["z"] = 0.0
# 돌린 부품: 뚜껑을 X 둘레 90° 돌리면 몸통 윗면 법선이 자기 좌표에선 -Y … 아니라 +Y? (Rx(90): y→z, 그러니 거꾸로 z→-y 가 아니라 +y)
Bp["placement"]["rx"] = 90.0
built, env, _, _ = M.rebuild_doc(d)
MB.use_doc(d, built)
inf = MB.resolve_pub("몸통/윗면", reader=Bp)
check("돌린 부품 좌표로 법선 바뀜", abs(abs(inf["n"][1]) - 1) < 1e-9 and abs(inf["n"][2]) < 1e-9, str(tuple(round(x, 3) for x in inf["n"])))
Bp["placement"]["rx"] = 0.0
built, env, _, _ = M.rebuild_doc(d)
# 조립 구속 · 화면용 번호
pi, fi, kind = MB.pub_face_index(d, built, "몸통/윗면")
fc = built[0][0].val().Faces()[fi]
check("pub_face_index", pi == 0 and kind == "face" and abs(fc.Center().z - 30) < 1e-6)
# 쓰는 곳 · 점검 · 이름 바꾸기
u = MB.users_of(d, "몸통/윗면")
check("쓰는 곳 목록", sorted(x[2] for x in u) == ["돌출.1", "스케치.1"], str(u))
check("점검: 깨진 것 없음", MB.check_pubs(d, built) == [])
n = MB.rename_pub(d, A, "윗면", "위판")
built, env, _, _ = M.rebuild_doc(d)
check("이름 바꾸면 쓰는 곳도 고침", n == 2 and not built[1][1] and Bp["features"][0]["params"]["plane"] == "pub:몸통/위판", f"{n}")
MB.unpublish(A, "구멍축")
built, env, _, _ = M.rebuild_doc(d)
br = MB.check_pubs(d, built)
check("공개 지우면 쓰는 작업만 빨강", Bp["features"][1]["id"] in built[1][1] and any(x.get("uses") == "몸통/구멍축" for x in br),
      built[1][1].get(Bp["features"][1]["id"], ""))
# 같은 부품 안 공개 이름
d = M.new_doc(); C = d["parts"][0]; C["name"] = "판"
M.new_feature(C, "pad", profile="rect", w=40.0, h=40.0, z=0.0, depth=10.0)
s, _, _ = P.build(C)
MB.publish(C, "옆", "face", s, next(i for i, f in enumerate(s.val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).x > 0.99))
M.new_feature(C, "pad", profile="rect", w=4.0, h=4.0, x="@옆.cx", z=10.0, depth=2.0)
built, env, _, _ = M.rebuild_doc(d)
check("같은 부품 공개 이름(@옆.cx = 20)", not built[0][1] and abs(built[0][0].val().BoundingBox().xmax - 22) < 1e-6,
      f"{built[0][0].val().BoundingBox().xmax:.2f} {built[0][1]}")
# 순환 참조는 오류
d = M.new_doc(); X1 = d["parts"][0]; X1["name"] = "가"; X2 = M.new_part("나"); d["parts"].append(X2)
M.new_feature(X1, "pad", profile="rect", w=10.0, h=10.0, depth=5.0); M.new_feature(X2, "pad", profile="rect", w=10.0, h=10.0, depth=5.0)
built, *_ = M.rebuild_doc(d)
MB.publish(X1, "면", "face", built[0][0], 0); MB.publish(X2, "면", "face", built[1][0], 0)
X1["features"][0]["params"]["depth"] = "={나/면.zmax} + 1"; X2["features"][0]["params"]["depth"] = "={가/면.zmax} + 1"
built, *_ = M.rebuild_doc(d)
check("순환 참조는 오류(멈추지 않음)", any("순환" in v or "물고" in v for b in built for v in b[1].values()),
      str([b[1] for b in built]))
# 멀티바디 + 퍼블리케이션 같이: 바디 안 작업이 다른 부품 공개 이름을 씀
d = M.new_doc(); A = d["parts"][0]; A["name"] = "몸통"
M.new_feature(A, "pad", profile="rect", w=40.0, h=40.0, z=0.0, depth=20.0)
built, *_ = M.rebuild_doc(d)
top = next(i for i, f in enumerate(built[0][0].val().Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99)
MB.publish(A, "윗면", "face", built[0][0], top)
Bp = M.new_part("판"); d["parts"].append(Bp)
M.new_feature(Bp, "pad", profile="rect", w=30.0, h=30.0, z="@몸통/윗면.cz", depth=4.0)
bd = MB.add_body(Bp); M.new_feature(Bp, "pad", profile="circle", d=6.0, z="@몸통/윗면.cz", depth=4.0)
MB.combine(Bp, bd["id"], "cut")
built, *_ = M.rebuild_doc(d)
check("바디 + 공개 이름", not built[1][1] and abs(vol(built[1][0]) - (900 * 4 - math.pi * 9 * 4)) < 0.5 and
      abs(built[1][0].val().BoundingBox().zmin - 20) < 1e-6, f"{vol(built[1][0]):.1f} {built[1][1]}")

print(f"\n{ok}/{ok + len(bad)} 통과" + (f" — 실패: {bad}" if bad else ""))
