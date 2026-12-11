# 휴티아 PLM 3차 시험(김호철 2026-12-10) — 설계 변경 요청(ECO) 묶음 승인 · 영향 범위 · 조립 개정 따라 올리기 · 해석 판정표
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_library as L
import hutia_plm as P
import hutia_plm_flow as W
import hutia_plm_eco as E
import hutia_fem_check as C

bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def raises(n, exc, f, word=""):
    try:
        f(); ok(n, False, "막히지 않음")
    except exc as e:
        ok(n, word in str(e), str(e))


d = L.make("착즙기 4종 세트")
M.rebuild_doc(d)
names = [p["name"] for p in d["parts"]]
a, b = names[0], names[1]
W.set_roles(d, "심준보", ["승인자"], by="심준보")
W.set_roles(d, "김작성", ["작성자"], by="심준보")
W.set_roles(d, "이검토", ["검토자"], by="심준보")


def release(target):
    W.submit(d, target, by="김작성"); W.review(d, target, by="이검토"); W.approve(d, target, by="심준보")


for n in (a, b, None):
    release(n)
ok("시작: 두 부품 · 문서 승인", W.state(d, a) == W.state(d, b) == W.state(d, None) == "승인")
log0 = len(d.get("plm_log", []))

# ── 만들기 ──
raises("까닭 없으면 못 만듦", ValueError, lambda: E.create(d, "스크류 날 각도", [a], by="김작성"), "까닭")
raises("없는 부품은 못 넣음", KeyError, lambda: E.create(d, "x", ["없는부품"], by="김작성", reason="r"))
raises("검토자는 ECO 못 만듦", W.Denied, lambda: E.create(d, "x", [a], by="이검토", reason="r"))
eid = E.create(d, "착즙 효율 개선", [a, b], by="김작성", reason="즙 수율 2% 올리기")
ok("ECO 번호", eid == "ECO-0001", eid)
raises("같은 부품을 열린 다른 ECO 에 또 못 넣음", ValueError, lambda: E.create(d, "y", [b], by="김작성", reason="r"), "이미 열린")
imp = E.get(d, eid)["impact"][a]
ok("영향 범위: 구속 · 쓰는 부품 칸이 있음", set(imp) == {"mates", "used_by", "same_pn"}, str(imp))
n_mates = sum(1 for m in d.get("mates", []) if a in (m.get("base"), m.get("move")))
ok("영향 범위: 그 부품 구속 수와 같음", len(imp["mates"]) == n_mates, f"{len(imp['mates'])}/{n_mates}")

# ── 승인된 채로는 검토 요청 못 함 → 새 개정 열기 ──
raises("승인된 부품이 있으면 검토 요청 막힘", ValueError, lambda: E.submit(d, eid, by="김작성"), "open_parts")
revs = E.open_parts(d, eid, by="김작성")
ok("두 부품 새 개정 A→B", revs == {a: ("A", "B"), b: ("A", "B")}, str(revs))
ok("열린 부품은 작성", W.state(d, a) == W.state(d, b) == "작성")

# ── 묶음 검토 · 승인 ──
E.submit(d, eid, by="김작성")
ok("묶음 검토 요청 → 두 부품 다 검토", W.state(d, a) == W.state(d, b) == "검토" and E.get(d, eid)["state"] == "검토")
raises("올린 사람은 검토 못 함", W.Denied, lambda: E.review(d, eid, by="김작성"))
ok("막혀도 반쯤 바뀐 것 없음", not W._plm(d, a).get("reviewed_by") and not W._plm(d, b).get("reviewed_by"))
raises("검토 전에는 승인 못 함", W.Denied, lambda: E.approve(d, eid, by="심준보"), "검토 완료")
ok("승인 막혀도 부품은 그대로 검토", W.state(d, a) == W.state(d, b) == "검토")
E.review(d, eid, by="이검토")
asm = E.approve(d, eid, by="심준보", note="시험 통과")
e = E.get(d, eid)
ok("묶음 승인 → 두 부품 승인 B", W.state(d, a) == W.state(d, b) == "승인" and W._plm(d, a)["rev"] == W._plm(d, b)["rev"] == "B")
ok("승인본 B 사진 남김", "B" in W._plm(d, a).get("released", {}) and "A" in W._plm(d, a).get("released", {}))
ok("조립(문서) 개정 A→B, 작성으로", asm == ("A", "B") and W.state(d, None) == "작성", str(asm))
ok("ECO 기록: 승인 · 개정표", e["state"] == "승인" and e["revs"] == {a: ["A", "B"], b: ["A", "B"]} and e["assembly_rev"] == ("A", "B"), str(e["revs"]))
raises("승인된 부품은 잠김(ECO 없이 못 고침)", W.Locked, lambda: W.guard_edit(d, a, by="김작성"))

# ── 반려 ──
eid2 = E.create(d, "뚜껑 두께", [b], by="김작성", reason="낙하 시험")
E.open_parts(d, eid2, by="김작성"); E.submit(d, eid2, by="김작성")
raises("반려 까닭 필수", ValueError, lambda: E.reject(d, eid2, by="이검토"), "까닭")
E.reject(d, eid2, by="이검토", note="두께 근거 부족")
ok("반려 → ECO 반려 · 부품 작성(C)", E.get(d, eid2)["state"] == "반려" and W.state(d, b) == "작성" and W._plm(d, b)["rev"] == "C")
eid3 = E.create(d, "뚜껑 두께 2차", [b], by="김작성", reason="낙하 시험 근거 붙임")
ok("반려된 ECO 부품은 새 ECO 에 다시 넣을 수 있음", eid3 == "ECO-0003")

# ── 기록은 지우지 않음 ──
kinds = [x["kind"] for x in d["plm_log"][log0:]]
ok("변경 기록이 쌓이기만 함", len(d["plm_log"]) > log0 and kinds.count("ECO") >= 6, f"{len(d['plm_log']) - log0}줄 · ECO {kinds.count('ECO')}")
tb = E.table(d)
ok("ECO 목록 3건", [r["state"] for r in tb] == ["승인", "반려", "작성"], str([(r["id"], r["state"]) for r in tb]))

# ── 해석 판정표 ──
st = {"material": "PP", "max_vm": 10.0}
md = {"freqs_hz": [41.0, 95.0], "sources": [{"name": "모터", "rpm": 2400}], "band": 0.15, "resonance": []}
th = {"max_T": 62.0, "t_limit": 100.0}
v = C.verdict(st, md, th)
ok("판정: 구조 PP 30/10 = 안전율 3 합격", v["rows"][0]["verdict"] == "합격" and abs(v["rows"][0]["sf"] - 3) < 1e-9, v["rows"][0]["why"])
ok("판정: 진동 41 Hz ↔ 40 Hz 여유 2.5% → 주의", v["rows"][1]["verdict"] == "주의" and abs(v["rows"][1]["margin_pct"] - 2.5) < 1e-6, v["rows"][1]["why"])
ok("판정: 열 62/100 합격", v["rows"][2]["verdict"] == "합격", v["rows"][2]["why"])
ok("판정: 전체 = 가장 나쁜 것(주의)", v["overall"] == "주의")
md2 = dict(md, resonance=[{"mode": 1, "f_hz": 41.0, "source": "모터", "rpm": 2400, "order": 1, "f_exc_hz": 40.0, "gap_pct": 2.5}])
v2 = C.verdict({"material": "PEI", "max_vm": 70.0}, md2, {"max_T": 95.0, "t_limit": 100.0})
ok("판정: 공진 겹침 → 불합격 · PEI 105/70=1.5 → 주의 · 열 여유 5 → 주의",
   [r["verdict"] for r in v2["rows"]] == ["주의", "불합격", "주의"] and v2["overall"] == "불합격", str([r["verdict"] for r in v2["rows"]]))
v3 = C.verdict(None, None, {"max_T": 120.0, "t_limit": 100.0})
ok("판정: 안 한 칸은 「안 함」 · 열 초과 불합격", [r["verdict"] for r in v3["rows"]] == ["안 함", "안 함", "불합격"] and v3["overall"] == "불합격")
C.attach(d["parts"][0], v)
ok("판정을 부품 PLM 에 붙임", d["parts"][0]["plm"]["analysis"]["overall"] == "주의")
print("\n".join(C.lines(v)))

print("결과:", "모두 통과" if not bad else f"실패 {bad}개")
sys.exit(1 if bad else 0)
