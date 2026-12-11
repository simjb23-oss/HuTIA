# 휴티아 부위 태그 시험(곽두팔) — engine/venv/Scripts/python.exe src/selftest_tags.py
import sys, os, tempfile, json
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_tags as T
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def juicer():
    d = M.new_doc()
    d["params"] = [{"name": "D", "expr": "110"}, {"name": "H", "expr": "120"}, {"name": "T", "expr": "3"}, {"name": "P", "expr": "14"}]
    d["parts"] = []
    dr = M.new_part("드럼"); d["parts"].append(dr)
    M.new_feature(dr, "pad", profile="circle", d="=D", depth="=H")
    M.new_feature(dr, "shell", t="=T", open=">Z")
    M.new_feature(dr, "pattern", d=4.0, r="=D/2-15", n=6.0)
    sc = M.new_part("스크류"); d["parts"].append(sc)
    M.new_feature(sc, "screw", outer_r="=D/2-8", core_r="=D/4-6", pitch="=P", height="=H-25", z="=T")
    M.new_feature(sc, "hole", d=8.0, x=0.0, y=0.0)
    lid = M.new_part("뚜껑"); d["parts"].append(lid)
    M.new_feature(lid, "pad", profile="circle", d="=D+6", depth=10.0)
    M.new_feature(lid, "boss", x=0.0, y=0.0, dia=40.0, h=15.0, hole=30.0)
    M.new_feature(lid, "chamfer", d=1.0, sel=">Z")
    return d


d = juicer()
n = T.auto_tag(d)
ok("자동 태그 — 작업 8개 모두", n == 8, n)
txt = T.index_text(d, M.eval_params(d)[0])
ok("목록에 「드럼/벽.두께 = =T (= 3)」", "드럼/벽.두께 = =T (= 3)" in txt, txt.splitlines()[:6])
ok("목록에 「스크류/나선.피치」", "스크류/나선.피치" in txt)

r = T.command(d, "배수 구멍 8개로")
ok("「배수 구멍 8개로」 → 드럼 구멍 패턴 개수 8", r["addr"] == "드럼/구멍 패턴.개수" and d["parts"][0]["features"][2]["params"]["n"] == 8.0, r)
r = T.command(d, "드럼 벽 두께 4로")
ok("「드럼 벽 두께 4로」 → 파라미터 T=4", r["target"] == "param" and d["params"][2]["expr"] == "4", r)
r = T.command(d, "스크류 피치 +2")
ok("「스크류 피치 +2」 → P 14→16", d["params"][3]["expr"] == "16" and r["old"] == 14, r)
r = T.command(d, "뚜껑 모따기 2배")
ok("「뚜껑 모따기 2배」 → 1→2", d["parts"][2]["features"][2]["params"]["d"] == 2.0, r)
r = T.command(d, "뚜껑 투입구 지름 50")
ok("「뚜껑 투입구 지름 50」 → 보스 지름(구멍 지름 아님)", r["addr"] == "뚜껑/보스.지름" and d["parts"][2]["features"][1]["params"]["dia"] == 50.0, r)
r = T.command(d, "D 130")
ok("「D 130」 → 파라미터 D", d["params"][0]["expr"] == "130", r)
r = T.command(d, "스크류 축 구멍 지름 10")
ok("「스크류 축 구멍 지름 10」", d["parts"][1]["features"][1]["params"]["d"] == 10.0, r)
try:
    T.command(d, "뭔가 5로"); ok("못 찾으면 오류", False)
except ValueError as e:
    ok("못 찾으면 오류로 알려 줌", True, str(e)[:40])

# local: 그 자리만 바꾸기
d2 = juicer(); T.auto_tag(d2)
T.command(d2, "드럼 벽 두께 5", local=True)
ok("local=True 면 파라미터 T 는 그대로, 벽만 5", d2["params"][2]["expr"] == "3" and d2["parts"][0]["features"][1]["params"]["t"] == 5.0)

# 다시 만들기 — 고친 값이 입체에 반영
built, env, perrs, merrs = M.rebuild_doc(d)
ok("고친 문서 다시 만들기 오류 없음", not perrs and all(not b[1] for b in built), [b[1] for b in built])

# 면 태그
solid = built[0][0]
names = T.auto_face_tags(d["parts"][0], solid, M)
ok("드럼 면 태그 — 윗면·바닥면·안쪽 바닥·바깥 옆면·안쪽 옆면", set(names) >= {"윗면", "바닥면", "안쪽 바닥", "바깥 옆면", "안쪽 옆면"}, names)
f = T.find_face(d["parts"][0], solid, "안쪽 바닥", M)
ok("안쪽 바닥 = z 4(새 벽 두께)", abs(f.Center().z - 4.0) < 1e-6, f.Center().z)
d["params"][0]["expr"] = "150"
built2, *_ = M.rebuild_doc(d)
f2 = T.find_face(d["parts"][0], built2[0][0], "바깥 옆면", M)
ok("D 150 으로 바꾼 뒤에도 「바깥 옆면」 다시 찾음(반지름 75)", abs(((f2.Center().x ** 2 + f2.Center().y ** 2) ** .5) - 75) < 1 or abs(f2.positionAt(.5, .5).x ** 2 + f2.positionAt(.5, .5).y ** 2 - 75 ** 2) < 1, )

# 사람이 단 태그는 보존
T.set_tag(d, "드럼", "f3", "배수구", aliases=["물빠짐 구멍"])
T.auto_tag(d)
ok("사람이 단 태그는 auto_tag 가 덮지 않음", d["parts"][0]["features"][2]["tag"]["key"] == "배수구")
r = T.command(d, "물빠짐 구멍 10개")
ok("사람이 단 다른 말로도 찾음", r["addr"] == "드럼/배수구.개수" and r["new"] == 10.0, r)

# 저장 · 열기 후에도 태그 유지
p = os.path.join(tempfile.mkdtemp(), "t.hutia"); M.save(d, p); d3 = M.load(p)
ok("저장·열기 후 작업 태그 · 면 태그 유지", d3["parts"][0]["features"][1]["tag"]["key"] == "벽" and "안쪽 바닥" in d3["parts"][0]["face_tags"])
print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
