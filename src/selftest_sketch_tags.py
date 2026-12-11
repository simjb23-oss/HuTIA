# 스케치 치수 이름(부위 태그) 자가시험 — 이름 달기 · T.index 「부품/스케치.이름」 · 말 명령으로 스케치 치수 고치기 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_sketch_tags.py
import sys, os, tempfile, copy
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QInputDialog
import hutia_model as M
import hutia_tags as T
import hutia_sketch as S
import hutia_sketch_ui as SU

app = QApplication.instance() or QApplication(sys.argv)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def build(d):
    """곽두팔 님 쪽에 넣을 고리(_apply 스케치 앞 S.sync_named)를 흉내 — 다시 만들기 전에 문서 전체를 맞춘다."""
    S.sync_doc(d)
    return M.rebuild_doc(d)


def size(solid):
    bb = solid.val().BoundingBox(); return bb.xlen, bb.zlen


# ── 1. 스케치 화면에서 이름 달기 ──
sk = S.Sketch()
sk.circle(0, 0, 50); sk.fix(0)
sk.circle(0, 0, 40)
sk.add("concentric", 0, 1)
d0 = sk.to_dict()
d0["cons"] += [["diameter", 0, "=D"], ["diameter", 1, 80.0]]
ed = SU.SketchEditor(None, d0, "XY", env={"D": 120.0})
ok("열면 =D 가 120 으로 풀림", abs(ed.sk.circles[0][1] - 60) < 1e-6, ed.sk.circles[0][1])
ed.set_name(1, "바깥 지름"); ed.set_name(2, "안 지름")
ok("목록에 이름이 보임", "「바깥 지름」" in ed.cons_list.item(1).text() and "「안 지름」" in ed.cons_list.item(2).text(), ed.cons_list.item(1).text())
for bad_name, why in (("안 지름", "겹침"), ("a.b", "점"), ("x/y", "빗금")):
    try:
        ed.set_name(1, bad_name); ok(f"잘못된 이름 막음({why})", False)
    except ValueError:
        ok(f"잘못된 이름 막음({why})", True)
try:
    ed.set_name(0, "동심"); ok("값 없는 구속에는 이름 못 담", False)
except ValueError:
    ok("값 없는 구속(동심)에는 이름을 달지 않음", True)
QInputDialog.getText = staticmethod(lambda *a, **k: ("벽 높이", True))
ed.cons_list.setCurrentRow(2); ed.name_constraint()
ok("단추(치수 이름 …)로 이름 바꿈", ed.names_at(2) == "벽 높이", ed.names)
ed.undo()
ok("되돌리면 이름도 돌아옴", ed.names_at(2) == "안 지름", ed.names)
ed.cons_list.setCurrentRow(0); ed.delete_constraint()
ok("앞 구속을 지워도 이름이 제 치수를 따라감", ed.names[:2] == ["바깥 지름", "안 지름"] and ed.sk.cons[0][0] == "diameter", ed.names)
ed.sk.add("concentric", 0, 1); ed.exprs.append(None)   # 동심 다시(뒤에 붙임 — 새 구속은 이름 없음)
res = ed.result_dict()
ok("결과 dict 에 names (cons 와 같은 길이)", res.get("names") == ["바깥 지름", "안 지름", None] and len(res["cons"]) == 3, res.get("names"))
ok("식은 그대로 「=D」", res["cons"][0][-1] == "=D", res["cons"][0])

# ── 2. 문서에 넣고 T.index ──
doc = M.new_doc()
doc["params"] = [{"name": "D", "expr": "120"}]
doc["parts"] = []
dr = M.new_part("드럼"); doc["parts"].append(dr)
f = M.new_feature(dr, "sketch", plane="XY"); f["params"]["sk"] = res
f["tag"] = {"key": "단면", "aliases": ["드럼 단면"]}
M.new_feature(dr, "pad", sketch=f["id"], depth=30.0)
T.auto_tag(doc)
S.sync_doc(doc)
env = M.eval_params(doc)[0]
txt = T.index_text(doc, env)
ok("T.index 에 「드럼/단면.바깥 지름 = =D (= 120)」", "드럼/단면.바깥 지름 = =D (= 120)" in txt, txt.splitlines())
ok("T.index 에 「드럼/단면.안 지름 = 80」", "드럼/단면.안 지름 = 80" in txt)
built, env, perrs, merrs = build(doc)
ok("만들기 — 바깥 120 링", not perrs and not built[0][1] and abs(size(built[0][0])[0] - 120) < 1e-3, built[0][1] or size(built[0][0]))

# ── 3. 말 명령으로 스케치 치수 고치기 ──
r = T.command(doc, "드럼 단면 안 지름 90으로")
ok("「드럼 단면 안 지름 90으로」 → 드럼/단면.안 지름", r["addr"] == "드럼/단면.안 지름" and r["new"] == 90.0, r)
r = T.command(doc, "드럼 단면 바깥 지름 130으로")
ok("「… 바깥 지름 130으로」 → =D 이라 파라미터 D 를 고침", r["target"] == "param" and doc["params"][0]["expr"] == "130", r)
built, env, perrs, merrs = build(doc)
sk1 = doc["parts"][0]["features"][0]["params"]["sk"]
ok("다시 만들면 구속 값도 90 으로 들어감", sk1["cons"][1][-1] == 90.0, sk1["cons"])
ok("입체 바깥 130", not built[0][1] and abs(size(built[0][0])[0] - 130) < 1e-3, size(built[0][0]))
r = T.command(doc, "드럼 단면 바깥 지름 140", local=True)
S.sync_doc(doc)
ok("local=True 면 스케치 구속만 140(식 풀림), D 는 130", sk1["cons"][0][-1] == 140.0 and doc["params"][0]["expr"] == "130", sk1["cons"][0])

# ── 4. 스케치 화면에서 고친 값이 다시 params 로 ──
ed2 = SU.SketchEditor(None, copy.deepcopy(sk1), "XY", env=env)
ok("다시 열면 바뀐 값(140 · 90)", abs(ed2.sk.circles[0][1] * 2 - 140) < 1e-6 and abs(ed2.sk.circles[1][1] * 2 - 90) < 1e-6)
ed2.sk.cons[1] = ed2.sk.cons[1][:-1] + (100.0,); ed2.sk.solve()
ed2.set_name(0, "외경")
f["params"]["sk"] = ed2.result_dict()
S.sync_doc(doc)
ok("화면에서 고친 100 이 params 로", f["params"].get("dim:안 지름") == 100.0, f["params"].get("dim:안 지름"))
ok("이름을 바꾸면 옛 주소는 빠지고 새 주소", "dim:바깥 지름" not in f["params"] and f["params"].get("dim:외경") == 140.0, [k for k in f["params"] if k.startswith("dim:")])
ok("T.index 에 「드럼/단면.외경」", any(x["addr"] == "드럼/단면.외경" for x in T.index(doc, env)))

# ── 5. 다른 태그 일과 함께 ──
T.auto_tag(doc)
ok("auto_tag 가 스케치 태그를 덮지 않음", f["tag"]["key"] == "단면" and "dim:외경" in f["tag"]["dims"])
T.set_tag(doc, "드럼", f["id"], "단면도")
S.sync_doc(doc)
ok("set_tag 로 이름을 바꿔도 치수 태그가 다시 붙음", f["tag"]["key"] == "단면도" and f["tag"]["dims"].get("dim:외경") == "외경", f["tag"])
p = os.path.join(tempfile.mkdtemp(), "t.hutia"); M.save(doc, p); d3 = M.load(p)
ok("저장 · 열기 뒤에도 이름 · 주소 유지", any(x["addr"] == "드럼/단면도.외경" for x in T.index(d3, env)) and d3["parts"][0]["features"][0]["params"]["sk"]["names"][0] == "외경")
ok("열고 바로 sync 해도 값이 바뀌지 않음", S.sync_doc(d3) == 0)

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
