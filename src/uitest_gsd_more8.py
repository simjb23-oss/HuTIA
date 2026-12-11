"""구 · 원통 곡면 · 곡면 꿰매기 · 차수 변환 단추 시험(김춘배 2026-12-11) — 실제 창(원본 앱 + hutia_gsd_extra_ui 가 붙은 상태에서)."""
import os, sys, time, math, tempfile
from PySide6.QtWidgets import QApplication, QMessageBox, QToolButton
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app = QApplication.instance() or QApplication(sys.argv)
import cadquery as cq
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_gsd_more8 as D
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
tmp = tempfile.gettempdir()
def step(name, shape):
    p = os.path.join(tmp, f"hutia_more8_{name}.step"); cq.exporters.export(cq.Workplane().add(shape), p); return p

w = A.Hutia(); w.testing = True; w.show(); app.processEvents(); w.activateWindow(); app.processEvents()
ok("원본 앱에 gsd_extra(구 · 원통 · 꿰매기) 있음", all(k in getattr(w, "gsd_extra", {}) for k in ("sphere", "cylinder", "sew")))
D.install(w)
pn = w.gsd_panel
ok("곡면 패널 단추: 만들기 [구 곡면][원통 곡면] · 고치기 [곡면 꿰매기][차수 변환]",
   all(k in pn.btn for k in ("sphere", "cylinder", "sew", "degree")) and pn.btn["degree"].text() == "차수 변환")
pd = w.findChild(QToolButton, "pd_sew")
ok("파트 디자인 탭 [곡면 봉합] 단추", pd is not None and pd.text() == "곡면 봉합")
ok("단축키 Ctrl+Alt+D · Ctrl+Alt+W", w.more8_actions["degree"].shortcut().toString() == "Ctrl+Alt+D" and w.more8_actions["sew"].shortcut().toString() == "Ctrl+Alt+W")
GU.show_panel(w)
L = lambda: GU._gsd(w)

w._extra_answer = {"r": 15.0}
pn.btn["sphere"].click(); app.processEvents()
o = L()[-1]; s, msg = w.gsd_built[o["id"]]
ok("[구 곡면] → 트리 작업 · 넓이 4π·15²", o["op"] == "sphere" and abs(s.Area() - 4 * math.pi * 225) < 0.5, msg)
sph = o["id"]
w._extra_answer = {"r": 8.0, "l1": 30.0}
pn.btn["cylinder"].click(); app.processEvents()
o = L()[-1]; s, msg = w.gsd_built[o["id"]]
ok("[원통 곡면] → 넓이 2π·8·30", o["op"] == "cylinder" and abs(s.Area() - 2 * math.pi * 8 * 30) < 0.5, msg)

w.sel_items = []; w.gsd_sel = []
n = len(L()); pn.btn["degree"].click(); app.processEvents()
ok("[차수 변환] 고른 것 없으면 안내만", len(L()) == n and "차수 변환" in pn.report.text(), pn.report.text())
w.gsd_sel = [(sph, "face", 0)]; w._more8_answer = {"du": 5, "dv": 5}
pn.btn["degree"].click(); app.processEvents()
o = L()[-1]; s, msg = w.gsd_built[o["id"]]
ok("[차수 변환] 구 → 5×5 트리 작업", o["op"] == "degree" and "u5×v5" in msg and abs(s.positionAt(0.3, 0.6).Length - 15) < 1e-6, msg)
pn.edit(o["id"], {"du": 6.0}); app.processEvents()
s2, msg2 = w.gsd_built[o["id"]]
ok("트리 「값 고치기」 u 6 → 다시 계산", "u6×v5" in msg2, msg2)
# 단축키로
w.gsd_sel = [(sph, "face", 0)]; w._more8_answer = {"du": 4, "dv": 4}
n = len(L()); w.activateWindow(); w.setFocus(); app.processEvents()
QTest.keyClick(w, Qt.Key_D, Qt.ControlModifier | Qt.AltModifier); app.processEvents()
if len(L()) == n:   # 창이 앞에 없으면 키가 안 갈 수 있다 — 같은 동작을 직접
    print("  (키 입력이 창에 닿지 않아 동작을 직접 부름)"); w.more8_actions["degree"].trigger(); app.processEvents()
o = L()[-1]
ok("Ctrl+Alt+D → 차수 변환 작업", len(L()) == n + 1 and o["op"] == "degree" and "u4×v4" in w.gsd_built[o["id"]][1], w.gsd_built[o["id"]][1])

# 곡면 꿰매기: 상자 입체 + 비스듬한 평면 곡면 → 위쪽 칸 덜어 내기
box = cq.Workplane().box(40, 40, 40).val()
cutter = cq.Face.makePlane(100, 100, (0, 0, 5), (0.2, 0, 1))
ob = GU.add_op(w, "import", [], {"path": step("box", box)}); oc = GU.add_op(w, "import", [], {"path": step("cut", cutter)}); app.processEvents()
top = max(range(len(w.gsd_built[ob["id"]][0].Faces())), key=lambda i: w.gsd_built[ob["id"]][0].Faces()[i].Center().z)
w.gsd_sel = [(ob["id"], "face", top), (oc["id"], "face", 0)]; w._extra_answer = {"x": 0.0, "y": 0.0, "z": 15.0}
pn.btn["sew"].click(); app.processEvents()
o = L()[-1]; s, msg = w.gsd_built[o["id"]]
ok("[곡면 꿰매기] → 위 칸 덜어 냄(부피 줄어듦)", o["op"] == "sew" and s is not None and s.Volume() < 64000 - 1000 and "덜어" in msg, msg)
ok("덜어 낸 부피 ≈ 40·40·(20−5) = 24000", s is not None and abs((64000 - s.Volume()) - 24000) < 50, f"{64000 - s.Volume():.0f}")
w.sel_items = []; w.gsd_sel = []
n = len(L()); pd.click(); app.processEvents()
ok("파트 디자인 [곡면 봉합] — 고른 것 없으면 안내만", len(L()) == n and "꿰매기" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
w.gsd_sel = [(ob["id"], "face", top), (oc["id"], "face", 0)]; w._extra_answer = {"x": 0.0, "y": 0.0, "z": -15.0}
w.more8_actions["sew"].trigger(); app.processEvents()
o = L()[-1]; s, msg = w.gsd_built[o["id"]]
ok("Ctrl+Alt+W 동작 → 아래 칸 덜어 냄", o["op"] == "sew" and s is not None and abs((64000 - s.Volume()) - 40000) < 50, msg)
w.close()
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
