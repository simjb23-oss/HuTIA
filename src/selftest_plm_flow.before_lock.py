# 휴티아 PLM 2차 시험(김호철) — 승인 흐름 · 사람별 권한 · 바뀐 곳 비교
# engine/venv/Scripts/python.exe -I src/selftest_plm_flow.py [결과 폴더]
import sys, os, json, tempfile, zipfile
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_tags as T
import hutia_library as L
import hutia_plm as P
import hutia_plm_flow as W

OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hutia_flow_")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m)


def raises(n, exc, f, word=""):
    try:
        f(); ok(n, False, "막히지 않음")
    except exc as e:
        ok(n, word in str(e), str(e))


d = L.make("착즙기 4종 세트")
M.rebuild_doc(d)

# ── 권한 표 없을 때: 누구나(옛 문서 그대로) ──
ok("권한 표 없으면 누구나", W.can(d, "아무나", "승인")[0])

# ── 사람 · 역할 ──
W.set_roles(d, "심준보", ["승인자"], by="심준보")
ok("첫 사람은 관리자도 같이", W.users(d)["심준보"] == ["승인자", "관리자"], W.users(d))
raises("관리자 아닌 사람은 권한 못 바꿈", W.Denied, lambda: W.set_roles(d, "김작성", ["작성자"], by="모르는사람"), "없습니다")
W.set_roles(d, "김작성", ["작성자"], by="심준보")
W.set_roles(d, "이검토", ["검토자"], by="심준보")
W.set_roles(d, "박겸직", ["작성자", "승인자"], by="심준보")
raises("관리자 0명 막음", ValueError, lambda: W.set_roles(d, "심준보", ["승인자"], by="심준보"), "관리자")
raises("없는 역할 막음", ValueError, lambda: W.set_roles(d, "최", ["사장"], by="심준보"), "없는 역할")
ok("권한 바꾼 것도 기록", any(e["kind"] == "권한" and e["what"] == "권한/이검토" for e in d["plm_log"]))

# ── 흐름: 작성 → 검토 → 승인 ──
dr = "드럼"
ok("처음 상태 = 작성", W.state(d, dr) == "작성")
raises("검토자는 검토 요청 못 함", W.Denied, lambda: W.submit(d, dr, by="이검토"), "권한")
W.submit(d, dr, by="김작성")
ok("검토 요청 → 검토", W.state(d, dr) == "검토")
raises("검토 중엔 편집 권한 막힘", W.Denied, lambda: W.need(d, "김작성", "편집", dr), "검토 중")
raises("검토 완료 전 승인 막음", W.Denied, lambda: W.approve(d, dr, by="심준보"), "검토 완료")
raises("작성자는 검토 못 함", W.Denied, lambda: W.review(d, dr, by="김작성"), "권한")
W.review(d, dr, by="이검토", note="리브 두께 확인")
raises("승인자 아닌 검토자는 승인 못 함", W.Denied, lambda: W.approve(d, dr, by="이검토"), "권한")
W.approve(d, dr, by="심준보", note="양산 1차")
ok("승인 → 상태 승인 · 개정 A 승인본", W.state(d, dr) == "승인" and "A" in d["parts"][0]["plm"]["released"], d["parts"][0]["plm"].get("state"))
ok("승인본에 치수 사진 · 무게", len(d["parts"][0]["plm"]["released"]["A"]["flat"]) > 5 and d["parts"][0]["plm"]["released"]["A"]["mass_g"] > 0)

# 직무 분리: 올린 사람이 승인자여도 자기 것은 승인 못 함
W.submit(d, "스크류", by="박겸직"); W.review(d, "스크류", by="이검토")
raises("올린 사람은 자기 것 승인 못 함", W.Denied, lambda: W.approve(d, "스크류", by="박겸직"), "올린 사람")
raises("반려는 까닭 필수", ValueError, lambda: W.reject(d, "스크류", by="심준보"), "까닭")
W.reject(d, "스크류", by="심준보", note="피치 재검토")
ok("반려 → 작성", W.state(d, "스크류") == "작성")
ok("흐름 기록(누가 · 언제 · 무엇)", [f["what"] for f in d["parts"][2]["plm"]["flow"]] == ["검토 요청", "검토 완료", "반려"])

# ── 승인된 부품이 바뀌면: 개정 B · 작성으로 ──
d["_user"] = "김작성"
T.command(d, "drain_n 8"); M.rebuild_doc(d)
p0 = d["parts"][0]["plm"]
ok("승인 후 치수 변경 → 개정 A→B · 상태 작성", p0["rev"] == "B" and p0["state"] == "작성", (p0["rev"], p0["state"]))
ok("기록에 「승인 후 변경 → 개정 B 작성」", any("승인 후 변경" in e["what"] for e in d["plm_log"]))
ok("드럼 안 쓰는 파라미터는 드럼 개정 안 올림", d["parts"][3]["plm"]["rev"] == "A")

# 권한 없는 사람이 고치면 경고
d["_user"] = "이검토"
T.command(d, "feed_d 24"); M.rebuild_doc(d)
ok("편집 권한 없는 사람 고침 → 권한 경고 기록", any(e["kind"] == "권한 경고" and e["new"] == "이검토" for e in d["plm_log"]))
d["_user"] = "김작성"

# ── 바뀐 곳 비교 ──
rows = W.compare_rev(d, dr)
whats = {r["what"]: r for r in rows}
ok("승인본 A ↔ 지금: 배수 구멍 개수 12 → 8", any("drain_n" in k and str(r["old"]) == "12" and str(r["new"]) == "8" for k, r in whats.items()), rows[:4])
ok("비교에 무게 변화 줄", any(k.endswith("무게(g)") for k in whats), [r for r in rows if "무게" in r["what"]])
ok("드럼과 상관없는 투입구는 드럼 비교에 없음", not any("feed_d" in k for k in whats))
# B 승인 후 A ↔ B
W.submit(d, dr, by="김작성"); W.review(d, dr, by="이검토"); W.approve(d, dr, by="심준보")
rows_ab = W.compare_rev(d, dr, "A", "B")
ok("개정 A ↔ B 비교", any("drain_n" in r["what"] for r in rows_ab), len(rows_ab))
ok("B 승인 직후 B ↔ 지금 = 바뀐 것 없음", W.compare_rev(d, dr, "B") == [])
# 문서 두 개 비교(저장본 ↔ 고친 것)
pth = os.path.join(OUT, "flow.hutia"); M.save(d, pth)
d2 = M.load(pth); M.rebuild_doc(d2)
L.insert(d2, "받침 트레이"); T.command(d2, "screw_h 80"); M.rebuild_doc(d2)
rows2 = W.compare_docs(d, d2)
ok("문서 비교: 부품 추가 · 파라미터 바뀜", any(r["kind"] == "추가" and r["what"].startswith("받침 트레이") for r in rows2)
   and any(r["what"] == "파라미터/screw_h" and r["kind"] == "바뀜" for r in rows2), len(rows2))
xp = W.export_compare(rows2, os.path.join(OUT, "compare.xlsx"))
with zipfile.ZipFile(xp) as z:
    ok("비교 엑셀", "xl/worksheets/sheet1.xml" in z.namelist())

# ── 저장 · 열기 후에도 그대로 ──
raw = json.load(open(pth, encoding="utf-8"))
ok("저장에 사람 표 · 상태 · 승인본 · 흐름", raw["plm"]["users"]["심준보"] and raw["parts"][0]["plm"]["state"] == "승인"
   and set(raw["parts"][0]["plm"]["released"]) == {"A", "B"} and raw["parts"][0]["plm"]["flow"])
d3 = M.load(pth); n = len(d3["plm_log"]); M.rebuild_doc(d3)
ok("다시 열어도 헛기록 · 헛개정 없음", len(d3["plm_log"]) == n and d3["parts"][0]["plm"]["rev"] == "B")
ok("다시 연 문서도 권한 따짐", not W.can(d3, "이검토", "승인")[0])

print("\n최근 기록:")
for e in d["plm_log"][-8:]:
    print("     ", e["t"], e.get("by", ""), e["kind"], e["part"], e["what"], e.get("old"), "→", e.get("new"))
print(f"\n결과 폴더 {OUT}")
print("모두 통과" if bad == 0 else f"실패 {bad}개")
sys.exit(1 if bad else 0)
