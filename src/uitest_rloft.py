"""다중 단면 제거 화면 시험(김춘배 2026-12-11) — 실제 창. 파트 디자인 탭 단추 · 단면 고르기 창 · 트리 · 되돌리기."""
import math, sys, time
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
from PySide6.QtCore import Qt
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
import hutia_rloft as R
import hutia_sketch_pick as SP
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
w = A.Hutia(); w.testing = True; w.show(); app.processEvents()
R.install(w)
hl = w.tabs.widget(w.wb_keys.index("wb_part")).layout()
loft_b = next(b for b, k in w.tool_btns if k == "loft" and hl.indexOf(b) >= 0)
ok("파트 디자인 탭: [로프트] 바로 뒤에 [다중 단면 제거]", hl.indexOf(w.rloft_btn) == hl.indexOf(loft_b) + 1 and w.rloft_btn.text() == R.LABEL)
ok("편집 메뉴 「다중 단면 제거…」", R.FT in w.acts)

# 용기 몸통(80×80×80) + 아래 R12 · 위 R30 단면 — 원액기 호퍼 깔때기 꼴
w.file_new(); p = w.doc["parts"][0]
M.new_feature(p, "pad", profile="rect", w=80.0, h=80.0, depth=80.0)
d0 = M.new_feature(p, "datum", base="XY", offset=10.0); d1 = M.new_feature(p, "datum", base="XY", offset=95.0)
circ = lambda r: {"pts": [[0.0, 0.0]], "lines": [], "circles": [[0, r]], "arcs": [], "splines": [], "cons": [], "fixed": [0]}
s0 = M.new_feature(p, "sketch", plane=d0["id"], sk=circ(12.0)); s1 = M.new_feature(p, "sketch", plane=d1["id"], sk=circ(36.0))
w.rebuild_all(); app.processEvents(); V0 = w.built[0][0].val().Volume()

# 단추 → 단면 고르기 창(로프트와 같은 창) → 두 단면 체크 → 확인
def fake_exec(self):
    for k in range(self.lw.count()):
        self.lw.item(k).setCheckState(Qt.Checked)
    self.ruled.setChecked(True); fake_exec.title = self.windowTitle()
    return QDialog.Accepted
SP.LoftPicker.exec = fake_exec
n_undo = len(w.undo_stack)
w.rloft_btn.click(); app.processEvents()
f = p["features"][-1]; sol = w.built[0][0].val(); err = w.built[0][1]
ok("단면 고르기 창 제목", getattr(fake_exec, "title", "").startswith(R.LABEL), getattr(fake_exec, "title", ""))
ok("트리에 「다중 단면 제거.1」(빼기)", f["type"] == R.FT and f["name"] == "다중 단면 제거.1" and f["op"] == "cut" and f["params"]["sections"] == [s0["id"], s1["id"]], f["name"])
# 85mm 높이 원뿔대 중 몸체 안(10~80) 부분: z=80 에서 반지름 = 12 + 24·70/85
r80 = 12 + 24 * 70 / 85; Vin = math.pi * 70 / 3 * (12 ** 2 + 12 * r80 + r80 ** 2)
ok("오류 없이 파냄 · 위로 뚫린 깔때기 부피(±0.5%)", not err and abs((V0 - sol.Volume()) - Vin) / Vin < 5e-3, (round(V0 - sol.Volume()), round(Vin)))
top = max(sol.Faces(), key=lambda q: q.Center().z)
ok("윗면에 R≈31.8 구멍", abs(top.Area() - (6400 - math.pi * r80 ** 2)) < 30, round(top.Area()))
ok("앱 되돌리기 한 칸 더해짐", len(w.undo_stack) == n_undo + 1)
# 값 고치기(곧은 이음 끄기) → 다시 계산 오류 없음
f["params"]["ruled"] = 0.0; w.rebuild_all(); app.processEvents()
ok("곧은 이음 끄고 다시 계산", not w.built[0][1] and w.built[0][0].val().isValid())
w.undo(); app.processEvents()
ok("되돌리기 → 다중 단면 제거 없음 · 부피 원래", not any(x["type"] == R.FT for x in w.doc["parts"][0]["features"]) and abs(w.built[0][0].val().Volume() - V0) < 1)
# 단면이 하나뿐이면 안내만
w.file_new(); app.processEvents(); n = len(w.doc["parts"][0]["features"])
w.rloft_btn.click(); app.processEvents()
ok("스케치 없으면 작업 안 생김", len(w.doc["parts"][0]["features"]) == n)
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
