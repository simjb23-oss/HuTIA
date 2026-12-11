"""실시간 협업 화면 시험 — 앱 두 개(철수 · 영희)를 띄워 같은 공유 공간에서 잠금 · 올리기 · 자동 받기 · 코멘트(곽두팔 2026-12-11)."""
import os, shutil, sys, tempfile, time
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_model as M
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []
def ok(name, cond, info=""):
    res.append(cond); print(("통과 " if cond else "실패 ") + name, info)
t0 = time.time()
root = tempfile.mkdtemp(prefix="hutia_live_ui_")
wa, wb = A.Hutia(), A.Hutia(); wa.show(); wb.show(); app.processEvents()
pa, pb = wa.live_panel, wb.live_panel
ok("도크 붙음", wa.dock_live is not None and any(m.title() == "협업" for m in [a.menu() for a in wa.menuBar().actions() if a.menu()]))
wb.doc = M.new_doc(); wb.rebuild_all(reset=True)  # 영희는 빈 문서에서 시작
for p, w, u in ((pa, wa, "철수"), (pb, wb, "영희")):
    p.root.setText(root); p.user.setText(u); p.join()
ok("둘 다 들어옴", sorted(o["user"] for o in pa.sp.online()) == ["영희", "철수"])
na = [p["name"] for p in wa.doc["parts"]]
ok("영희가 철수 부품 받음", [p["name"] for p in wb.doc["parts"]] == na, [p["name"] for p in wb.doc["parts"]])
nerr = sum(len(b[1]) for b in wb.built)
ok("받은 부품 다시 만들어짐", len(wb.built) == len(wb.doc["parts"]) and nerr == 0, f"오류 {nerr}")
# 잠금
wa.cur_part = 0; pa.lock(); wb.cur_part = 0
ok("철수 잠금 → 영희 못 고침", not pb.sp.can_edit(na[0]))
# 철수가 고치고 저장 → 영희 자동 받기
wa.doc["parts"][0]["placement"]["x"] = 33.0; wa.rebuild_all()
fn = os.path.join(root, "a.hutia"); wa.path = fn; wa.file_save()
ok("저장하면 올라감", pa.sp.summary()["parts"][na[0]]["note"] == "저장")
pb.tick(); app.processEvents()
ok("영희 자동 받기", wb.doc["parts"][0]["placement"]["x"] == 33.0)
ok("소식 줄 생김", pb.feed.count() > 0 and "올림" in pb.feed.item(0).text(), pb.feed.item(0).text() if pb.feed.count() else "")
# 영희가 잠긴 부품을 고쳐도 안 올라감
wb.doc["parts"][0]["placement"]["x"] = 1.0; r = pb.push()
ok("잠긴 부품 못 올림", r["locked"] == [na[0]], r)
wb.doc["parts"][0]["placement"]["x"] = 33.0
# 자동 올리기
pa.unlock(); pb.auto_push.setChecked(True); wb.cur_part = 0; pb.lock()
wb.doc["parts"][0]["placement"]["y"] = 7.0; wb.rebuild_all()
pa.tick(); app.processEvents()
ok("영희 자동 올리기 → 철수 받음", wa.doc["parts"][0]["placement"]["y"] == 7.0)
# 코멘트
pb.cmt_in.setText("구배 1도 더 주세요"); pb.comment(); pa.tick(); pa.refresh()
ok("코멘트 보임", pa.cmts.count() == 1 and "구배" in pa.cmts.item(0).text())
pa.cmts.setCurrentRow(0); pa.resolve()
ok("해결 표시", pa.cmts.item(0).text().startswith("✔"))
ok("부품 목록에 잠금 표시", any("🔒 영희" in pa.parts.item(i).text() for i in range(pa.parts.count())))
pb.leave()
ok("나가면 잠금 풀림", pa.sp.lock_owner(na[0]) is None)
pa.leave(); shutil.rmtree(root, ignore_errors=True)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
