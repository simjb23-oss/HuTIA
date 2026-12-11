# AI 말 이름 시험 — 사출 기능(빼기 구배 · 고른 두께 쉘 · 구배 리브 · 나사 보스 · 스냅핏) · 나선 날 (주철민)
# 실행: engine/venv/Scripts/python.exe -I -X utf8 src/selftest_ai_molding.py
import sys, os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_ai as AI
import hutia_tags as T

bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


# 1. 말 → 종류
for word, kind in (("빼기 구배", "draft"), ("구배", "draft"), ("고른 두께 쉘", "vshell"), ("살빼기", "vshell"),
                   ("구배 리브", "mrib"), ("보강 리브", "mrib"), ("나사 보스", "mboss"), ("체결 보스", "mboss"),
                   ("스냅핏", "snap"), ("후크", "snap"), ("나선 날", "helix_blade"), ("나선 리브", "helix_blade")):
    ok(f"「{word}」 → {kind}", AI._kind_of(word) == kind, AI._kind_of(word))
# 2. 치수 이름 → 키
for kind, word, key in (("draft", "각도", "angle"), ("mrib", "두께", "t"), ("mrib", "바닥 높이", "z0"), ("mboss", "바깥 지름", "od"),
                        ("mboss", "거싯 개수", "gussets"), ("snap", "길이", "L"), ("snap", "걸림", "overhang"),
                        ("helix_blade", "아래 피치", "pitch0"), ("helix_blade", "날 수", "starts")):
    ok(f"{kind} 「{word}」 → {key}", AI._param_key(kind, word) == key, AI._param_key(kind, word))
kt = AI.kinds_text()
ok("프롬프트 종류 목록에 새 이름 6개", all(n in kt for n in ("빼기 구배", "고른 두께 쉘", "구배 리브", "나사 보스", "스냅핏", "나선 날")), kt[-400:])

# 3. 상자 하우징에 말로 차례로 더하기 → 다시 만들기 오류 없음
doc = M.new_doc(); part = doc["parts"][0]; part["name"] = "하우징"
M.new_feature(part, "pad", profile="rect", w=80.0, h=60.0, depth=40.0)
steps = [("빼기 구배", {"각도": 1.5}), ("고른 두께 쉘", {"두께": 2.0}),
         ("구배 리브", {"시작 x": -30, "시작 y": 0, "끝 x": 30, "끝 y": 0, "두께": 1.2, "높이": 12}),
         ("나사 보스", {"x": 25, "y": 15, "바깥 지름": 7, "구멍 지름": 2.5, "높이": 14, "거싯 개수": 3}),
         ("스냅핏", {"x": -35, "y": 0, "바닥 높이": 38, "길이": 10, "두께": 1.4})]
env = M.eval_params(doc)[0]
for kind, params in steps:
    try:
        r = AI.add_feature(doc, "하우징", kind, params, env)
        s, err, _ = M.rebuild(part, env=env)
        fid = r["fid"]
        ok(f"더하기 「{kind}」 → 오류 없음", fid not in err and s is not None and s.val().isValid(), (r["text"], err.get(fid)))
    except Exception as e:
        ok(f"더하기 「{kind}」", False, repr(e))
try:
    AI.add_feature(doc, "하우징", "스냅핏", {"길이": "길게"}); ok("숫자 아닌 값 거름", False)
except ValueError as e:
    ok("숫자 아닌 값 거름", "숫자" in str(e), str(e))
try:
    AI.add_feature(doc, "하우징", "고른 두께 쉘", {"곳마다 두께": 3}); ok("없는 치수 거름", False)
except ValueError as e:
    ok("없는 치수 거름", "없는 치수" in str(e), str(e))

# 4. 나선 날: 원뿔 심에 말로 더하기
d2 = M.new_doc(); sc = d2["parts"][0]; sc["name"] = "스크류"
M.new_feature(sc, "revolve", pts=[[0, 0], [14, 0], [11, 80], [0, 80]], angle=360.0)
r = AI.add_feature(d2, "스크류", "나선 날", {"시작 높이": 5, "높이": 70, "아래 심 반지름": 13.6, "위 심 반지름": 11.2,
                                          "아래 날 반지름": 24, "위 날 반지름": 18, "아래 피치": 14, "위 피치": 28, "날 수": 2})
s, err, _ = M.rebuild(sc, env={})
ok("나선 날 말로 더하기 → 오류 없음", not err and s.val().isValid(), (r["text"], err))

# 5. 계획 검사(check_plan)도 통과
plan = AI.check_plan(doc, {"commands": [{"add": "나사 보스", "part": "하우징", "params": {"x": -20, "y": -15, "바깥 지름": 6}}], "why": "시험"})
ok("check_plan 통과(나사 보스)", len(plan["ok"]) == 1 and not plan["bad"], str(plan["bad"])[:200])

print("모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
