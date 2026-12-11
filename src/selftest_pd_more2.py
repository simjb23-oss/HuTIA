# 파트 디자인 보강 3(hutia_pd_more2) 자체 시험 — 면 바꾸기 · 면 지우기(닫기) · 합치고 다듬기 · 두께(면 오프셋)
import os, sys, math, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_partdesign as P
import hutia_pd_more  # noqa: F401
import hutia_pd_more2  # noqa: F401
import hutia_multibody as MB

ok = fail = 0


def chk(name, cond, info=""):
    global ok, fail
    ok += bool(cond); fail += not cond
    print("PASS" if cond else "FAIL", name, "" if cond else info)


def part_with(*feats):
    d = M.new_doc(); p = d["parts"][0]
    M.new_feature(p, "pad", w=40.0, h=20.0, depth=10.0)   # x −20~20 · y −10~10 · z 0~10, 부피 8000
    out = [M.new_feature(p, t, **kw) for t, kw in feats]
    return d, p, out


def build(d):
    built, env, perr, _ = M.rebuild_doc(d)
    return built[0]


def bb(s):
    return s.val().BoundingBox()


def vol(s):
    return s.val().Volume()


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol


def fref(s, pick):
    """입체 s 에서 pick(면) 이 참인 첫 면의 참조."""
    fs = s.val().Faces()
    return M.face_ref(s, next(i for i, f in enumerate(fs) if pick(f)))


def top_ref(s, z):
    return fref(s, lambda f: f.geomType() == "PLANE" and near(f.Center().z, z) and f.normalAt(f.Center()).z > 0.99)


def roundtrip(d):
    fd, path = tempfile.mkstemp(suffix=".hutia"); os.close(fd)
    try:
        M.save(d, path); d2 = M.load(path)
    finally:
        os.remove(path)
    return d2


# ───────── 1) 면 바꾸기 ─────────
d, p, _ = part_with(("datum", {"base": "XY", "offset": 15.0}), ("replace_face", {"sel": ">Z", "to": "f2"}))
s, err, _ = build(d)
chk("면 바꾸기: 윗면을 기준면 z=15 까지 늘임", not err and near(bb(s).zmax, 15) and near(vol(s), 40 * 20 * 15), (err, s and vol(s)))
d, p, _ = part_with(("replace_face", {"sel": ">Z", "to": "XY", "offset": 6.0}))
s, err, _ = build(d)
chk("면 바꾸기: 윗면을 z=6 으로 줄임(부피 4800)", not err and near(bb(s).zmax, 6) and near(vol(s), 4800), (err, s and vol(s)))
d, p, _ = part_with(("replace_face", {"sel": ">X", "to": "YZ", "offset": 30.0}))
s, err, _ = build(d)
chk("면 바꾸기: +X 면을 x=30 까지(50×20×10)", not err and near(bb(s).xmax, 30) and near(bb(s).xmin, -20) and near(vol(s), 10000), (err, s and vol(s)))
# 낮은 단 윗면을 높은 단 윗면(같은 입체의 면)에 맞추기 → 한 덩어리 40×20×15
d, p, _ = part_with(("pad", {"w": 20.0, "h": 20.0, "depth": 5.0, "z": 10.0, "x": -10.0}))
s0, err0, _ = build(d)
lo = fref(s0, lambda f: f.geomType() == "PLANE" and near(f.Center().z, 10) and f.Center().x > 0 and f.normalAt(f.Center()).z > 0.99)
hi = top_ref(s0, 15)
M.new_feature(p, "replace_face", faces=[lo], to={"face": hi})
s, err, _ = build(d)
chk("면 바꾸기: 낮은 단 윗면 → 높은 단 윗면(12000, 윗면 하나)", not err and near(vol(s), 12000) and len(s.faces(">Z").vals()) == 1, (err, s and vol(s)))
# 곡면 기준: 떨어진 상자(x 30~70)의 −X 면을 원기둥(r=20) 옆면까지 늘임
d = M.new_doc(); p = d["parts"][0]
M.new_feature(p, "pad", profile="circle", d=40.0, depth=10.0)
M.new_feature(p, "pad", w=40.0, h=20.0, depth=10.0, x=50.0)
s0, _, _ = build(d)
cyl = fref(s0, lambda f: f.geomType() == "CYLINDER")
side = fref(s0, lambda f: f.geomType() == "PLANE" and near(f.Center().x, 30))
M.new_feature(p, "replace_face", faces=[side], to={"face": cyl})
s, err, _ = build(d)
gap = 600 - (10 * math.sqrt(300) + 400 * math.asin(0.5))   # ∫(30 − √(400−y²))dy, y −10~10
want = math.pi * 400 * 10 + 8000 + gap * 10
chk("면 바꾸기: 곡면(원기둥)까지 늘여 한 덩어리", not err and len(s.val().Solids()) == 1 and near(vol(s), want, 0.05), (err, s and vol(s), want))
d, p, _ = part_with(("replace_face", {"sel": ">Z", "to": "XZ"}))
err = build(d)[1]
chk("면 바꾸기: 면과 나란한 기준은 오류", "만나지 않습니다" in err.get("f2", ""), err)
d, p, _ = part_with(("replace_face", {"to": "XY"}))
chk("면 바꾸기: 면 안 고르면 오류", "면을 고르세요" in build(d)[1].get("f2", ""))

# ───────── 2) 면 지우기(닫기) ─────────
d, p, _ = part_with(("hole", {"d": 6.0}), ("defeature", {"sel": "%CYLINDER"}))
s, err, _ = build(d)
chk("면 지우기: 구멍 메움(8000)", not err and near(vol(s), 8000), (err, s and vol(s)))
d, p, _ = part_with(("fillet", {"r": 2.0, "sel": ">Z"}))
s0, _, _ = build(d)
one = fref(s0, lambda f: f.geomType() == "CYLINDER")
n_round = sum(1 for f in s0.val().Faces() if f.geomType() != "PLANE")
chain = P._faces_of(s0, {"faces": [one]})
chain = hutia_pd_more2.chain_faces(s0, chain)
chk("면 지우기: 필렛 한 면 → 이어진 필렛 면 전부", len(chain) == n_round and n_round >= 4, (len(chain), n_round))
M.new_feature(p, "defeature", faces=[one], chain=1.0)
s, err, _ = build(d)
chk("면 지우기: 윗 둘레 필렛 줄 전부 지워 상자로(8000)", not err and near(vol(s), 8000) and len(s.val().Faces()) == 6, (err, s and vol(s)))
d, p, _ = part_with(("pad", {"profile": "circle", "d": 10.0, "depth": 5.0, "z": 10.0}), ("defeature", {"feature": "f2"}))
s, err, _ = build(d)
chk("면 지우기: 작업(보스) 통째로 지움", not err and near(vol(s), 8000) and near(bb(s).zmax, 10), (err, s and vol(s)))
d, p, _ = part_with(("defeature", {"sel": ">X"}))
chk("면 지우기: 닫을 수 없는 면은 오류", "닫지 못했습니다" in build(d)[1].get("f2", ""), build(d)[1])
d, p, _ = part_with(("defeature", {}))
chk("면 지우기: 아무것도 안 고르면 오류", "지울 면을 고르세요" in build(d)[1].get("f2", ""))
d, p, _ = part_with(("defeature", {"feature": "f9"}))
chk("면 지우기: 없는 작업은 오류", "f9" in build(d)[1].get("f2", ""))


# ───────── 3) 합치고 다듬기 ─────────
def trim_doc():
    d = M.new_doc(); p = d["parts"][0]
    M.new_feature(p, "pad", w=40.0, h=20.0, depth=10.0)
    b = MB.add_body(p)
    M.new_feature(p, "pad", profile="circle", d=10.0, depth=30.0, z=-10.0)   # 판을 뚫는 기둥 z −10~20
    s, _, _ = build(d)
    pin = d["parts"][0]["_bodies"][b["id"]]
    return d, p, b, pin


v_pin = math.pi * 25 * 10
d, p, b, pin = trim_doc()
bot = fref(pin, lambda f: f.geomType() == "PLANE" and f.normalAt(f.Center()).z < -0.99)
M.new_feature(p, "union_trim", body=b["id"], faces=[bot])
s, err, _ = build(d)
chk("합치고 다듬기: 판 아래로 나온 기둥 버림", not err and near(vol(s), 8000 + v_pin) and near(bb(s).zmin, 0) and near(bb(s).zmax, 20), (err, s and vol(s)))
chk("합치고 다듬기: 바디가 닫힘(파트 바디에 들어감)", MB.bodies(p)[1]["consumed_by"] == p["features"][-1]["id"] and p.get("work_body") is None)
d, p, b, pin = trim_doc()
top = fref(pin, lambda f: f.geomType() == "PLANE" and f.normalAt(f.Center()).z > 0.99)
M.new_feature(p, "union_trim", body=b["id"], faces=[top])
s, err, _ = build(d)
chk("합치고 다듬기: 위로 나온 기둥 버림(z −10~10)", not err and near(vol(s), 8000 + v_pin) and near(bb(s).zmin, -10) and near(bb(s).zmax, 10), (err, s and vol(s)))
d, p, b, pin = trim_doc()
s_main = M.rebuild(p, upto="f1")[0]
tgt_side = fref(s_main, lambda f: f.geomType() == "PLANE" and near(f.Center().x, 20))
M.new_feature(p, "union_trim", body=b["id"], faces=[bot], target_faces=[tgt_side])
s, err, _ = build(d)
chk("합치고 다듬기: 받는 바디 면 쪽 조각까지 버림 → 기둥만 남음(z 0~20 판 조각 X)", not err and near(vol(s), math.pi * 25 * 20) and near(bb(s).zmin, 0), (err, s and vol(s)))
d, p, b, pin = trim_doc()
M.new_feature(p, "union_trim", body=b["id"])
chk("합치고 다듬기: 면 안 고르면 오류", "버릴 쪽 면을" in build(d)[1].get("f4", ""), build(d)[1])
d, p, _ = part_with(("union_trim", {}))
chk("합치고 다듬기: 바디 없이 쓰면 오류", "바디가 둘" in build(d)[1].get("f2", ""))

# ───────── 4) 두께(면 오프셋) ─────────
d, p, _ = part_with(("face_thick", {"t": 2.0, "sel": ">Z"}))
s, err, _ = build(d)
chk("두께: 윗면 +2(9600, z 12)", not err and near(vol(s), 9600) and near(bb(s).zmax, 12), (err, s and vol(s)))
d, p, _ = part_with(("face_thick", {"t": -3.0, "sel": "<Z"}))
s, err, _ = build(d)
chk("두께: 밑면 −3 안쪽(5600, z 3~10)", not err and near(vol(s), 5600) and near(bb(s).zmin, 3), (err, s and vol(s)))
d = M.new_doc(); p = d["parts"][0]
M.new_feature(p, "pad", profile="circle", d=20.0, depth=10.0)
M.new_feature(p, "face_thick", t=1.0, sel="%CYLINDER")
s, err, _ = build(d)
chk("두께: 원기둥 면 +1 → 반지름 11", not err and near(vol(s), math.pi * 121 * 10, 0.01) and near(bb(s).xlen, 22), (err, s and vol(s)))
d, p, _ = part_with()
s0, _, _ = build(d)
M.new_feature(p, "face_thick", t=0.0, other=[[top_ref(s0, 10), 2.0], [fref(s0, lambda f: near(f.Center().x, 20)), 5.0]])
s, err, _ = build(d)
chk("두께: 면마다 다른 두께(45×20×12)", not err and near(vol(s), 45 * 20 * 12), (err, s and vol(s)))
d = M.new_doc(); p = d["parts"][0]
M.new_feature(p, "pad", w=40.0, h=20.0, depth=10.0, draft=5.0)
M.new_feature(p, "face_thick", t=2.0, sel=">Z")
s, err, _ = build(d)
d2 = M.new_doc(); M.new_feature(d2["parts"][0], "pad", w=40.0, h=20.0, depth=12.0, draft=5.0)
s2 = build(d2)[0]
chk("두께: 구배 옆면이 늘어나 맞춤(높이 12 구배 패드와 같음)", not err and near(vol(s), vol(s2), 0.01) and near(bb(s).xlen, bb(s2).xlen), (err, s and vol(s), vol(s2)))
d, p, _ = part_with(("face_thick", {"t": 0.0, "sel": ">Z"}))
chk("두께: 0 은 오류", "두께가 0" in build(d)[1].get("f2", ""))
d, p, _ = part_with(("face_thick", {"t": 1.0, "sel": "%SPHERE"}))
chk("두께: 맞는 면 없는 규칙은 오류", "맞는 면이 없습니다" in build(d)[1].get("f2", ""))
d, p, _ = part_with(("face_thick", {"t": "=T*2", "sel": ">Z"}))
d["params"] = [{"name": "T", "expr": "1.5"}]
s, err, _ = build(d)
chk("두께: 식 값(=T*2 → 3)", not err and near(bb(s).zmax, 13), err)

# ───────── 저장 → 열기 왕복 · 순서 ─────────
d, p, _ = part_with(("hole", {"d": 6.0}), ("defeature", {"sel": "%CYLINDER"}), ("datum", {"base": "XY", "offset": 14.0}),
                    ("replace_face", {"sel": ">Z", "to": "f4"}), ("face_thick", {"t": 1.0, "sel": ">X"}))
s, err, _ = build(d); v1 = vol(s)
d2 = roundtrip(d); s2, err2, _ = build(d2)
chk("저장 → 열기: 면 지우기 · 면 바꾸기 · 두께 그대로(41×20×14)", not err and not err2 and near(v1, 41 * 20 * 14) and near(vol(s2), v1)
    and [f["type"] for f in d2["parts"][0]["features"]] == ["pad", "hole", "defeature", "datum", "replace_face", "face_thick"], (err, err2, v1))
d, p, b, pin = trim_doc()
M.new_feature(p, "union_trim", body=b["id"], faces=[fref(pin, lambda f: f.geomType() == "PLANE" and f.normalAt(f.Center()).z < -0.99)])
v1 = vol(build(d)[0])
d2 = roundtrip(d); s2, err2, _ = build(d2)
chk("저장 → 열기: 합치고 다듬기 그대로", not err2 and near(vol(s2), v1) and near(bb(s2).zmin, 0), (err2, vol(s2), v1))
d, p, _ = part_with(("datum", {"base": "XY", "offset": 14.0}), ("replace_face", {"sel": ">Z", "to": "f2"}))
msg = ""
try:
    P.move_feature(p, "f2", 2)
except RuntimeError as e:
    msg = str(e)
chk("순서: 기준면을 면 바꾸기 뒤로 못 옮김", "앞에 둘 수 없습니다" in msg, msg)

print(f"\n{ok}/{ok + fail} {'ALL PASS' if not fail else 'FAIL'}")
sys.exit(1 if fail else 0)
