# AI 2단계 자가시험 — 작업 더하기 · 빼기 · 다시 켜기 · 없는 종류 · 다시 만들기 실패 거르기 · ai_log · 「아까 그거 취소」 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_ai_edit.py
# 모델은 부르지 않는다 — 정해 둔 가짜 답으로만 돈다.
import sys, os, copy, json, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.pop("ANTHROPIC_API_KEY", None)
from PySide6.QtWidgets import QApplication
import hutia_model as M
import hutia_tags as T
import hutia_sketch as S
import hutia_ai as AI
AI.CLI_OFF = True   # 이 PC 의 Claude 로그인은 시험에서 쓰지 않는다
import hutia_command_ui as CU

app = QApplication.instance() or QApplication(sys.argv)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def juicer():
    d = M.new_doc(); d["_path"] = r"C:\Users\철수\비밀\착즙기.hutia"
    d["params"] = [{"name": "D", "expr": "110"}, {"name": "T", "expr": "3"}]
    d["parts"] = []
    dr = M.new_part("드럼"); d["parts"].append(dr)
    M.new_feature(dr, "pad", profile="circle", d="=D", depth=100.0)
    M.new_feature(dr, "shell", t="=T", open=">Z")
    M.new_feature(dr, "pattern", d=4.0, r="=D/2-15", n=6.0)
    lid = M.new_part("뚜껑"); d["parts"].append(lid)
    M.new_feature(lid, "pad", profile="circle", d="=D+6", depth=10.0)
    M.new_feature(lid, "boss", x=0.0, y=0.0, dia=40.0, h=15.0, hole=30.0)
    M.new_feature(lid, "chamfer", d=1.0, sel=">Z")
    T.auto_tag(d); S.sync_doc(d)
    return d


def plain(d):
    return json.dumps(AI._plain(d), sort_keys=True, ensure_ascii=False)


def errs(d):
    built, env, perrs, merrs = M.rebuild_doc(copy.deepcopy(d))
    return list(perrs or []), [b[1] for b in built if b[1]]


doc = juicer(); orig = copy.deepcopy(doc)
ok("처음 문서는 오류 없이 만들어짐", errs(doc) == ([], []), errs(doc))

# ── 프롬프트 ──
pr = AI.build_prompt(doc, "뚜껑에 구멍 하나 더")
ok("프롬프트에 작업 목록 · 더하기 문법 · 종류별 치수", "뚜껑/모따기" in pr and '"add"' in pr and "구멍: 지름 · x 위치 · y 위치" in pr and "다시 켜" in pr, pr[pr.find("## 작업 목록"):][:200])
ok("프롬프트에 경로 · 사용자 이름 없음", "철수" not in pr and ".hutia" not in pr)

# ── 명령 종류 가르기 ──
ok("명령 종류", [AI.command_kind(x) for x in ("뚜껑 모따기 빼", "모따기 다시 켜", "뚜껑 모따기 꺼 줘", "배수 구멍 8개", {"add": "구멍"}, {"off": "x"}, {"what": 1})]
   == ["off", "on", "off", "dim", "add", "off", "bad"])

# ── 더하기 ──
ADD = {"add": "구멍", "part": "뚜껑", "params": {"지름": 5, "x": 20, "y": 0}}
p = AI.check_plan(doc, {"commands": [ADD]})
ok("더하기: 통과 · 원래 문서 그대로", len(p["ok"]) == 1 and not p["bad"] and plain(doc) == plain(orig), p["bad"])
ok("더하기 미리 보기 글", p["ok"][0]["cmd"] == "뚜껑 에 구멍 더하기 (지름 5 x 20 y 0)" and AI.result_text(p["ok"][0]["result"]) == "뚜껑/구멍 새로 (Ø5, x20 y0)", (p["ok"][0]["cmd"], AI.result_text(p["ok"][0]["result"])))
d1 = copy.deepcopy(doc); AI.run_plan(d1, p, text="뚜껑에 지름 5 구멍 하나 더 (x 20, y 0)")
f = d1["parts"][1]["features"][-1]
ok("더하기 실행: 뚜껑에 hole d5 x20 y0 · 태그 「구멍」", f["type"] == "hole" and f["params"]["d"] == 5.0 and f["params"]["x"] == 20.0 and f["tag"]["key"] == "구멍", f)
ok("더한 구멍도 주소 목록에", any(x["addr"] == "뚜껑/구멍.지름" for x in T.index(d1)))
ok("더한 뒤 다시 만들기 오류 없음", errs(d1) == ([], []), errs(d1))
ok("다른 말 · 영어 키도: 직경 · d", AI.check_plan(doc, [{"add": "hole", "part": "뚜껑", "params": {"직경": 6, "x": -20}}])["ok"] != [])

# ── 빼기 · 다시 켜기 ──
p = AI.check_plan(doc, ["뚜껑 모따기 빼"])
ok("빼기: 통과", len(p["ok"]) == 1 and p["ok"][0]["result"]["kind"] == "off", p["bad"])
d2 = copy.deepcopy(doc); AI.run_plan(d2, p, text="모따기 없애 줘")
ch = d2["parts"][1]["features"][2]
ok("빼기 실행: suppressed=True · 지우지 않음", ch["type"] == "chamfer" and ch["suppressed"] is True and len(d2["parts"][1]["features"]) == 3)
ok("작업 목록에 (꺼짐)", "뚜껑/모따기 (꺼짐)" in AI.feature_list(d2))
p = AI.check_plan(d2, ["모따기 다시 켜"])
ok("다시 켜기: 부품 이름 없이도(하나뿐이면)", len(p["ok"]) == 1 and p["ok"][0]["result"]["addr"] == "뚜껑/모따기", p["bad"])
AI.run_plan(d2, p, text="모따기 다시")
ok("다시 켜기 실행: suppressed=False", ch["suppressed"] is False)
ok("dict 꼴도: {\"off\": \"뚜껑/모따기\"}", AI.check_plan(doc, [{"off": "뚜껑/모따기"}])["ok"] != [])

# ── 거르기 ──
BADS = [{"add": "용접", "part": "뚜껑"}, {"add": "구멍", "part": "손잡이", "params": {"지름": 5}},
        {"add": "구멍", "part": "뚜껑", "params": {"깊이": 5}}, {"add": "구멍", "part": "뚜껑", "params": {"지름": "크게"}},
        {"add": "구멍", "part": "뚜껑", "params": {"지름": -5}},
        "뚜껑 손잡이 빼", "뚜껑 모따기 다시 켜", "드럼 몸통 빼", {"add": "필렛", "part": "뚜껑", "params": {"반지름": 60}}, {"what": 1}]
p = AI.check_plan(doc, BADS)
why = {x["cmd"]: x["why"] for x in p["bad"]}
ok("거르기: 10개 모두 거름 · 원래 문서 그대로", not p["ok"] and len(p["bad"]) == 10 and plain(doc) == plain(orig), [x["cmd"] for x in p["ok"]])
for c, want in (("뚜껑 에 용접 더하기", "더할 수 없는 작업 종류"), ("손잡이 에 구멍 더하기 (지름 5)", "부품이 없습니다"),
                ("뚜껑 에 구멍 더하기 (깊이 5)", "없는 치수"), ("뚜껑 에 구멍 더하기 (지름 크게)", "숫자가 아닙니다"),
                ("뚜껑 에 구멍 더하기 (지름 -5)", "범위 밖"), ("뚜껑 손잡이 빼", "작업 목록에 없습니다"),
                ("뚜껑 모따기 다시 켜", "이미 켜져"), ("드럼 몸통 빼", "다시 만들기 실패"), ("뚜껑 에 필렛 더하기 (반지름 60)", "다시 만들기 실패")):
    ok(f"  {c} → {want}", want in why.get(c, ""), why.get(c))

# ── 섞인 계획 + CommandBar + ai_log ──
MIX = {"commands": ["D 120", ADD, "뚜껑 모따기 빼", "뚜껑 에 용접 더하기 하나"], "why": "섞음"}
bar = CU.CommandBar(None, doc); bar.ai_async = False
bar.ask_model = lambda prompt: json.dumps(MIX, ensure_ascii=False)
bar.ai_edit.setText("드럼 조금 키우고 뚜껑에 구멍 하나 더, 모따기는 빼 줘"); bar.ai_plan()
ok("화면 계획: ✓3 ✗1", bar.ai_plan_now and len(bar.ai_plan_now["ok"]) == 3 and len(bar.ai_plan_now["bad"]) == 1,
   [bar.ai_list.item(i).text() for i in range(bar.ai_list.count())])
bar.ai_run()
ok("모두 실행: D 120 · 구멍 더함 · 모따기 꺼짐", doc["params"][0]["expr"] == "120" and doc["parts"][1]["features"][-1]["type"] == "hole" and doc["parts"][1]["features"][2]["suppressed"], bar.result_lbl.text())
ok("실행 뒤 다시 만들기 오류 없음", errs(doc) == ([], []), errs(doc))
log = doc.get("ai_log") or []
ent = log[-1] if log else {}
ok("ai_log 한 줄: 시각 · 말 · 명령 3 · 결과 3 · 바뀐 것", len(log) == 1 and ent["text"].startswith("드럼 조금 키우고") and len(ent["commands"]) == 3 and len(ent["results"]) == 3 and ent["time"][:2] == "20"
   and {"param", "added"} <= {k for c in ent["changes"] for k in c}, json.dumps(ent, ensure_ascii=False)[:300])
s = json.dumps(log, ensure_ascii=False)
ok("ai_log 에 경로 · 사용자 이름 · 키 없음", "철수" not in s and ".hutia" not in s and "_path" not in s and "x-api-key" not in s and "sk-" not in s)
tmp = tempfile.mkdtemp(); pa = os.path.join(tmp, "a.hutia"); M.save(doc, pa); da = M.load(pa)
ok("저장 · 열기 뒤에도 ai_log 그대로", da.get("ai_log") == log)

# 되돌리기(화면) — ai_log 줄도 같이 사라짐
after = copy.deepcopy(doc)
bar.undo()
ok("화면 되돌리기 한 번 → 처음 문서(ai_log 도 없음)", plain(doc) == plain(orig) and "ai_log" not in doc)

# 「아까 그거 취소」 — 저장해 둔 문서에서 기록으로 되돌리기
r = AI.revert_log(da)
ok("revert_log: 바뀐 것 모두 되돌림", r["reverted"] == len(log[-1]["changes"]) and not r["skipped"], r)
da2 = copy.deepcopy(da); da2.pop("ai_log"); da2.pop("_path", None)
ok("되돌린 문서 = 처음 문서(기록 빼고)", plain(da2) == plain(orig))
ok("기록에 되돌린 시각 · 두 번은 안 됨", bool(da["ai_log"][-1].get("reverted")))
try:
    AI.revert_log(da); ok("두 번 되돌리기 막음", False)
except ValueError as e:
    ok("두 번 되돌리기 막음", "이미" in str(e), e)

# 그 뒤에 사람이 또 고친 곳은 건드리지 않음
db = M.load(pa)
db["params"][0]["expr"] = "140"   # 사람이 D 를 또 고침
r = AI.revert_log(db)
ok("그 뒤에 바뀐 D 는 그대로 두고 알림 · 나머지는 되돌림", db["params"][0]["expr"] == "140" and any("D" in x for x in r["skipped"])
   and db["parts"][1]["features"][2]["suppressed"] is False and db["parts"][1]["features"][-1]["type"] == "chamfer", r)

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
