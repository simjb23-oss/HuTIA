# 원액기 세트 + 회전부 화면 시험(김일 2026-12-11) — 앱 창에서 라이브러리 패널 [넣기] 로 세트 → 회전부, 범위 밖 말 명령
#   python uitest_juicer_set.py [그림 폴더]   — src 에서(hutia_juicer_rotor 고친 판 · hutia_param_range 를 둔 뒤)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
import hutia_app as H, hutia_model as M, hutia_library as L

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "v11_juicer_set")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


w = H.Hutia(); w.resize(1600, 1000); w.show(); w.testing = True; QTest.qWait(300)
lib = w.lib_panel
check("부품 라이브러리 패널 · 「원액기 세트」 · 「원액기 회전부」 틀", lib is not None and "원액기 세트" in L._BY and "원액기 회전부" in L._BY)
names = [lib.list_w.item(i).text() for i in range(lib.list_w.count())]
lib.preview_async = False
lib.list_w.setCurrentRow(names.index("원액기 세트")); QTest.qWait(50)
lib.insert(); QTest.qWait(200)
lib.list_w.setCurrentRow(names.index("원액기 회전부")); QTest.qWait(50)
res = lib.insert(); QTest.qWait(300)
doc = w.doc
pn = {r["name"] for r in doc["params"]}
check("패널 [넣기]: 세트에 회전부가 들어감(fit = juicer)", res and isinstance(res.get("fit"), dict) and res["fit"].get("how") == "juicer", res and res.get("fit"))
check("screw_d_b · gap_b 가 안 생김", not {"screw_d_b", "gap_b", "screw_h_b", "cpl_sq_b"} & pn, sorted(n for n in pn if n.endswith("_b")))
idx = {p["name"]: i for i, p in enumerate(doc["parts"])}
w.rebuild_all(); QTest.qWait(300)
errs = {p["name"]: b[1] for p, b in zip(doc["parts"], w.built) if b[1]}
check("다시 만들기 오류 없음", not errs, errs)
bowl = doc["parts"][idx["착즙통"]]["placement"]
check("회전부가 착즙통 축에 섬(하우징 옆이 아님)", all(doc["parts"][idx[n]]["placement"]["x"] == bowl["x"] for n in ("스크류", "스트레이너", "회전솔")))
w.view_fit(); w.rw.Render(); QTest.qWait(200); w.save_window_shot(os.path.join(OUT, "uitest_juicer_set.png"))
# 말 명령: 범위 밖 투입구는 막힘(hutia_param_range 를 붙였으면)
try:
    import hutia_param_range as PR; PR.install()
    import hutia_tags as T
    try:
        T.command(doc, "투입구 지름 120으로"); msg = "통과"
    except ValueError as e:
        msg = str(e)
    check("말 명령 「투입구 지름 120으로」 는 거절", "범위 밖" in msg and M.eval_params(doc)[0]["feed_d"] == 45, msg)
except ImportError:
    print("참고: hutia_param_range 가 없어 범위 검사는 건너뜀")
for r in doc["params"]:
    if r["name"] == "screw_d":
        r["expr"] = "90"
w.rebuild_all(); QTest.qWait(300)
env = M.eval_params(doc)[0]
check("스크류 지름 90 → 착즙통 지름이 따라 커짐", env["bowl_d"] > 130, env["bowl_d"])
w.save_window_shot(os.path.join(OUT, "uitest_juicer_set_d90.png"))
print(f"{sum(ok)}/{len(ok)}")
sys.exit(0 if all(ok) else 1)
