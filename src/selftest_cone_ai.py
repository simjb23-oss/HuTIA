import sys, time; sys.path.insert(0, "src")
import hutia_model as M, hutia_ai as A, hutia_compare as C
t = time.time(); ok = bad = 0
def chk(n, c, i=""):
    global ok, bad
    print("OK  " if c else "FAIL", n, i); ok += bool(c); bad += (not c)
doc = M.new_doc(); doc["parts"][0]["name"] = "스크류"
r1 = A.add_feature(doc, "스크류", "원뿔 몸체", {"아래 반지름": 22, "위 반지름": 14, "높이": 90, "아래 축 반지름": 8, "아래 축 길이": 10})
r2 = A.add_feature(doc, "스크류", "나선 리브", {"높이": 70, "아래 심 반지름": 21, "위 심 반지름": 15, "아래 날 반지름": 36, "위 날 반지름": 26,
                                              "아래 피치": 30, "위 피치": 20, "날 수": 2})
chk("말로 원뿔 몸체 + 나선 날", r1["kind"] == "add" and r2["kind"] == "add", r1["text"] + " / " + r2["text"])
env = M.eval_params(doc)[0]
s, errs, _ = M.rebuild(doc["parts"][0], env=env)
chk("다시 만들기 오류 없음", s is not None and not errs, str(errs))
v1 = s.val().Volume()
f = doc["parts"][0]["features"][0]; f["params"]["r0"] = 25.0
s2, errs2, _ = M.rebuild(doc["parts"][0], env=env)
chk("치수 고치면 다시 만들어짐", s2 is not None and s2.val().Volume() > v1 and not errs2, f"{v1:.0f}→{s2.val().Volume():.0f}")
kt = A.kinds_text()
chk("AI 명령 목록에 원뿔 몸체·나선 날", "원뿔 몸체" in kt and "나선 날" in kt)
r = C.compare(s2, s, png="../h410/cone_map.png")
chk("비교: r0 22→25 면 최대 어긋남 ≈3 안쪽", 1.0 < r["max_dev"] <= 3.05, str({k: r[k] for k in ("vol_diff_pct", "max_dev", "mean_dev")}))
print(f"{ok} 통과 / {bad} 실패, {time.time()-t:.1f}s")
