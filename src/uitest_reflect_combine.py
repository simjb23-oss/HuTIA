# 단축키 넓히기 화면 시험(조태산 2026-12-11) — HUTIA_SRC 에서 hutia_app 을 찾는다. 사용자 설정은 시험용 ini 로 바꿔 끼운다.
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for cand in [os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")]:
    if cand and os.path.exists(os.path.join(cand, "hutia_app.py")):
        sys.path.insert(0, cand); break
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402
from PySide6.QtCore import QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import hutia_app as H, hutia_options as O  # noqa: E402

app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
ok = []
_closer = QTimer(); _closer.timeout.connect(lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject()); _closer.start(200)


# 반사선 구배 · 솔리드 콤바인 단추 화면 시험(곽두팔 2026-12-11)
import hutia_model as M  # noqa: E402
import hutia_reflect_combine_ui as R  # noqa: E402


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("[PASS] " if cond else "[FAIL] ") + name, m, flush=True)


w = H.Hutia(); w.resize(1440, 900); w.show(); w.testing = True; QTest.qWait(300)
keys = [k for _, k in w.tool_btns]
check("파트 작업대에 단추 2개", "reflectdraft" in keys and "combine" in keys)
check("두 번 불러도 한 번만", R.install(w) is False and keys.count("combine") == 1)
check("단축키 표에도 올라감", "reflectdraft" in w.acts and "combine" in w.acts)
w.file_new(); QTest.qWait(50)
part = w.doc["parts"][w.cur_part]
# 스케치 둘: XY 사각형 · XZ 원 → 콤바인
s1 = M.new_feature(part, "sketch"); s2 = M.new_feature(part, "sketch")
import hutia_sketch as SK  # noqa: E402
a = SK.rect_sketch(40, 20)[0]; a.solve() if hasattr(a, "solve") else None; s1["params"]["sk"] = a.to_dict(); s1["params"]["plane"] = "XY"
b = SK.Sketch(); b.circle(0, 0, 8); s2["params"]["sk"] = b.to_dict(); s2["params"]["plane"] = "XZ"
w.rebuild_all(); QTest.qWait(50)
f = R.add_combine(w); QTest.qWait(100)
err = w.built[w.cur_part][1].get(f["id"]) if f else "없음"
sol = w.built[w.cur_part][0]
vol = sol.val().Volume() if sol is not None else 0
check("콤바인 작업이 오류 없이 만들어짐", f is not None and not err, err)
check("콤바인 부피 = 반원(R8) × 20 = 2010.6 (사각 0~40×0~20 과 XZ 원 Ø16 이 겹친 양)", abs(vol - 3.14159265 * 64 / 2 * 20) < 1, round(vol, 1))
# 반사선 구배: 패드 위에 실행
w.file_new(); QTest.qWait(50)
w.add_feature("pad"); w.add_feature("reflectdraft"); QTest.qWait(100)
fr = w.doc["parts"][w.cur_part]["features"][-1]
check("반사선 구배 작업이 트리에 들어감", fr["type"] == "reflectdraft")
e = w.built[w.cur_part][1].get(fr["id"]) or ""
check("곧은 상자에는 「반사선이 없다」 오류 글만 뜨고 입체는 남음", w.built[w.cur_part][0] is not None and "반사선" in e, e)
print(f"{sum(ok)}/{len(ok)} 통과")
sys.exit(0 if all(ok) else 1)
