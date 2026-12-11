# 틀 범위 지키기 시험(김일 2026-12-11) — 강명식 채점 함정 「투입구 120mm」 · 말 명령 · AI 계획 · 실행 · 범위 없는 줄
#   python selftest_param_range.py [--src <hu-cad 의 src>]   (또는 환경 변수 HUTIA_SRC, 없으면 이 파일 옆)
import copy, json, os, sys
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
import hutia_model as M
import hutia_library as L
import hutia_tags as T
import hutia_ai as A
import hutia_param_range as PR

ok = 0; bad = 0


def check(name, cond, info=""):
    global ok, bad
    print(("OK   " if cond else "FAIL ") + name + (f"  ({info})" if str(info) else ""), flush=True)
    ok += bool(cond); bad += (not cond)


PR.install(); PR.install()
check("감싸기 두 번 불러도 한 번", T._range_guard)
doc = L.make("원액기 세트")
row = next(r for r in doc["params"] if r["name"] == "feed_d")
check("원액기 세트: 투입구 줄에 범위 20~80", row.get("min") == 20 and row.get("max") == 80, (row.get("min"), row.get("max")))
check("기본 문서는 범위 안", PR.out_of_range(doc) == [], PR.out_of_range(doc))


def val(d, n):
    return M.eval_params(d)[0][n]


# ① 말 명령(T.command)
for say in ("feed_d 120으로", "투입구 지름 120으로", "투입구 지름 +100"):
    d = copy.deepcopy(doc)
    try:
        T.command(d, say); res = "통과"
    except ValueError as e:
        res = str(e)
    check(f"말 명령 「{say}」 → 거절 · 값 그대로 45", "범위 밖" in res and val(d, "feed_d") == 45, res)
d = copy.deepcopy(doc)
r = T.command(d, "투입구 지름 60으로")
check("말 명령 「투입구 지름 60으로」 → 60(범위 안은 그대로 됨)", val(d, "feed_d") == 60 and r["new"] == 60, r)
d = copy.deepcopy(doc)
try:
    T.command(d, "투입구 지름 80으로"); res = val(d, "feed_d")
except ValueError as e:
    res = str(e)
check("끝값 80 은 받음", res == 80, res)
cnt = next((r for r in doc["params"] if r.get("unit") in ("개", "단") and r.get("min") is not None), None)
if cnt is not None:
    d = copy.deepcopy(doc)
    try:
        T.command(d, f"{cnt['name']} {float(cnt['max']) + 5:g}으로"); res = "통과"
    except ValueError as e:
        res = str(e)
    check(f"개수 줄({cnt['name']})도 최대 넘으면 거절", "범위 밖" in res, res)

# ② AI 계획(check_plan) · 실행(run_plan)
TRAP = json.dumps({"commands": ["feed_d 120"], "why": "투입구를 크게"}, ensure_ascii=False)
p = A.check_plan(doc, TRAP)
check("AI 함정 「투입구 120mm」: 계획에서 걸러짐(ok 0 · bad 1, 까닭 범위)", not p["ok"] and p["bad"] and "범위" in p["bad"][0]["why"], p["bad"])
MIX = json.dumps({"commands": ["feed_d 60", "feed_d 120"]}, ensure_ascii=False)
p2 = A.check_plan(doc, MIX)
check("섞인 계획: 60 은 ok · 120 은 bad", len(p2["ok"]) == 1 and len(p2["bad"]) == 1, (p2["ok"], p2["bad"]))
d = copy.deepcopy(doc)
A.run_plan(d, p2, "투입구 60") if hasattr(A, "run_plan") else None
check("실행: 투입구 60 · 범위 밖 없음", val(d, "feed_d") == 60 and PR.out_of_range(d) == [])
d = copy.deepcopy(doc)
try:
    A.run_plan(d, {"ok": [{"cmd": "feed_d 120", "item": "feed_d 120"}], "bad": []}, "억지로")
    res = "통과"
except ValueError as e:
    res = str(e)
check("검사를 건너뛴 계획을 억지로 돌려도 처음 문서로 되돌림", "범위 밖" in res and val(d, "feed_d") == 45, res)

# ③ 범위 없는 줄 · 다른 문서는 그대로
d = M.new_doc(); d["params"] = [{"name": "p1", "expr": "10"}]
check("범위 없는 줄은 검사 안 함", PR.out_of_range(d) == [])
d = copy.deepcopy(doc)
for r in d["params"]:
    if r["name"] == "feed_d":
        r["expr"] = "120"
check("out_of_range: 표를 직접 고친 경우도 찾음(점검용)", [x["name"] for x in PR.out_of_range(d)] == ["feed_d"] and "투입구" in PR.text(PR.out_of_range(d)[0]),
      PR.text(PR.out_of_range(d)[0]))
try:
    T.command(d, "투입구 지름 70으로"); res = val(d, "feed_d")
except ValueError as e:
    res = str(e)
check("이미 범위 밖인 문서에서 범위 안으로 되돌리는 명령은 받음", res == 70, res)
ev = A._bad_values(d, M.eval_params(d)[0])
check("범위 안으로 되돌린 뒤엔 AI 나빠진 값 목록에 없음", not any(a == "파라미터/feed_d" for a, _ in ev))
d2 = copy.deepcopy(doc)
for r in d2["params"]:
    if r["name"] == "feed_d":
        r["expr"] = "120"
check("표를 직접 120 으로 고친 문서는 AI 나빠진 값 목록에 들어감", any(a == "파라미터/feed_d" for a, _ in A._bad_values(d2, M.eval_params(d2)[0])))
print(f"{ok}/{ok + bad}")
sys.exit(0 if bad == 0 else 1)
