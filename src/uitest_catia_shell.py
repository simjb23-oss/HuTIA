# 카티아식 화면 껍데기 시험(고동일 2026-12-11) — hutia_catia_shell
#   ① 작업대 6개(파트 · 스케처 · 조립 · 도면 · 곡면 · 판금)를 바꾸며 오른쪽 단추 개수 = 기존 탭 단추 개수
#   ② 단추를 하나씩 눌러 오류가 없는지(파일 창 · 알림 창은 시험용으로 바로 닫음)
#   ③ 켜고 끄기 두 번 → 옛 화면으로 그대로 돌아오는지   ④ 캡처 PNG + 설계 00 과 나란히
import sys, os, tempfile, traceback, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QInputDialog, QDialog, QToolBar
from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtGui import QPixmap, QPainter, QColor, QFont
from PySide6.QtTest import QTest
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "catia_shell")
DESIGN = sys.argv[2] if len(sys.argv) > 2 else ""
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp()
qapp = QApplication(sys.argv)
import hutia_app as H, hutia_catia_shell as CS
qapp.setStyleSheet(H.STYLE)
ok = []; errs = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


# 창 · 대화상자는 시험에서 바로 닫는다(멈춤 방지)
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
for n in ("information", "warning", "critical"):
    setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
QInputDialog.getDouble = staticmethod(lambda *a, **k: (0.0, False))
QInputDialog.getInt = staticmethod(lambda *a, **k: (0, False))
QInputDialog.getItem = staticmethod(lambda *a, **k: ("", False))
_exec = QDialog.exec
QDialog.exec = lambda self, *a: (QTimer.singleShot(0, self.reject), _exec(self))[1]
QDialog.exec_ = QDialog.exec


def hook(t, v, tb):
    errs.append("".join(traceback.format_exception(t, v, tb))[-600:])
sys.excepthook = hook

w = H.Hutia(); w.resize(1600, 960); w.show(); w.testing = True; QTest.qWait(300)
w.settings = QSettings(os.path.join(TMP, "t.ini"), QSettings.IniFormat)
sh = CS.install(w)
check("설치 · 기본 켬", sh.on and sh.right is not None and sh.act.isChecked())
tb = sh._tabs_bar()
check("탭 줄 숨김 · 트리 3D 위 · 나침반 · 작업대 아이콘", tb is not None and not tb.isVisible() and w.tree.parent() is w.vtkw
      and not w.dock_tree.isVisible() and sh.compass.isVisible() and sh.wbbtn.isVisible())
check("명령칸 = 아래 줄 · AI 에게 칸 보임", w.cmdbar is None or (not w.statusBar().isAncestorOf(w.cmdbar) and w.cmdbar.isVisible() and (not hasattr(w.cmdbar, "ai_edit") or (w.cmdbar.ai_edit.isVisible() and w.cmdbar.ai_edit.height() >= 16))))
check("배경 그라데이션", bool(w.ren.GetGradientBackground()))

WBS = [("wb_part", "파트"), ("wb_sketch", "스케처"), ("wb_asm", "조립"), ("wb_draw", "도면"), ("wb_gsd" if "wb_gsd" in w.wb_keys else "wb_surf", "곡면"), ("wb_sheet", "판금")]
for wk, name in WBS:
    if wk not in w.wb_keys:
        check(f"[{name}] 작업대 있음", False, wk); continue
    i = w.wb_keys.index(wk)
    w.tabs.setCurrentIndex(i); QTest.qWait(60)
    from collections import Counter
    tab_keys = Counter(str(k) for k, _ in sh.page_buttons(i))
    right_keys = Counter(b.objectName()[4:] for b, _ in sh.cur_buttons)   # "cat_" 떼기
    extra = sorted((right_keys - tab_keys).elements())                    # 오른쪽에만 있음(남는 단추)
    miss = sorted((tab_keys - right_keys).elements())                     # 탭에만 있음(빠진 단추)
    dup = sorted(k for k, c in tab_keys.items() if c > 1)                 # 탭 안에서 이름이 겹침
    got, want = sum(right_keys.values()), sum(tab_keys.values())
    check(f"[{name}] 오른쪽 단추 {got}개 = 기존 탭 단추 {want}개(이름까지 맞음)", not extra and not miss and got > 0,
          f"남음 {extra or '-'} · 빠짐 {miss or '-'} · 탭 안 겹친 이름 {dup or '-'}")
    if wk == "wb_part":
        sh.shot(os.path.join(OUT, "catia_shell_part.png"))
    bad = []
    t0 = time.time()
    for b, ob in list(sh.cur_buttons):
        if not b.isEnabled():
            continue
        try:
            w.file_new(); w.add_feature("pad"); QTest.qWait(10)
        except Exception:
            pass
        n0 = len(errs)
        hit = []
        ob.clicked.connect(lambda *_: hit.append(1))
        b.click(); QTest.qWait(30)
        for d in qapp.topLevelWidgets():
            if isinstance(d, QDialog) and d.isVisible():
                d.reject()
        if not hit:
            bad.append(b.objectName() + ":안 이어짐")
        if len(errs) > n0:
            bad.append(b.objectName() + ":" + errs[-1].strip().splitlines()[-1][:120])
        if wk == "wb_part" and b.objectName() == "cat_pad_sk":
            pass
    check(f"[{name}] 단추 {len(sh.cur_buttons)}개 눌러 오류 0 · 모두 기존 기능에 이어짐", not bad, f"{time.time()-t0:.1f}s " + " | ".join(bad[:6]))
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(50)

# 시작 메뉴로 작업대 바꾸면 단추줄도 바뀜
m = sh._start_menu()
acts = [a for a in m.actions() if a.text()]
ai = [a.text() for a in acts]
asm_t = w.tabs.tabText(w.wb_keys.index("wb_asm"))
if asm_t in ai:
    acts[ai.index(asm_t)].trigger(); QTest.qWait(50)
check("시작 메뉴 → 조립 → 단추줄 = 조립 단추", w.tabs.currentIndex() == w.wb_keys.index("wb_asm") and any(b.objectName() == "cat_coax" for b, _ in sh.cur_buttons))
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); QTest.qWait(50)

def _off_qss():   # 끈 뒤 = 켜기 전 스타일(+ 스킨이 붙었으면 그 스킨 스타일, hutia_skin 이 끄기 뒤 다시 입힘)
    base = sh.saved.get("win_qss", "")
    if "hutia_skin" in sys.modules and getattr(w, "_skin", None):
        import hutia_skin as SKN
        return SKN._with(base, SKN.qss(w._skin))
    return base


# 켜고 끄기 두 번
for n in (1, 2):
    sh.act.setChecked(False); QTest.qWait(80)
    tb = sh._tabs_bar(); cb = sh._cmd_bar()
    off_ok = (not sh.on and tb.isVisible() and w.tree.parent() is not w.vtkw and w.dock_tree.widget() is w.tree and w.dock_tree.isVisible()
              and not [t for t in w.findChildren(QToolBar) if t.objectName() in ("catia_right", "catia_bottom") and t.isVisible()]
              and (w.cmdbar is None or (cb is not None and cb.isVisible())) and bool(w.ren.GetGradientBackground()) == bool(sh.saved["bg"][0]) and tuple(w.ren.GetBackground()) == tuple(sh.saved["bg"][1]))
    off_ok = off_ok and all(d.isVisible() for d in sh.saved.get("left_docks", [])) and w.styleSheet() == _off_qss()
    check(f"끄기 {n}번째 → 옛 휴티아 그대로", off_ok, (sh.on, tb.isVisible(), w.tree.parent() is w.vtkw, w.dock_tree.isVisible(), bool(w.ren.GetGradientBackground())))
    if n == 1:
        sh.shot(os.path.join(OUT, "catia_shell_off.png"))
    # 옛 탭 단추도 그대로 동작
    w.file_new(); hit = []
    i = w.wb_keys.index("wb_part"); b0 = dict(sh.page_buttons(i))["pad_sk"]; b0.clicked.connect(lambda *_: hit.append(1)); b0.click(); QTest.qWait(30)
    check(f"끄기 {n}번째 → 옛 탭 단추 동작", hit)
    sh.act.setChecked(True); QTest.qWait(80)
    check(f"켜기 {n}번째 → 카티아식 다시", sh.on and sh.right is not None and w.tree.parent() is w.vtkw and len(sh.cur_buttons) > 0
          and len([t for t in w.findChildren(QToolBar) if t.objectName() == "catia_right"]) == 1)
check("설정 저장(opt/catia_shell)", str(w.settings.value("opt/catia_shell")).lower() == "true")
check("시험 중 잡힌 오류 0", not errs, errs[-1][-300:] if errs else "")

# 캡처 + 설계 00 과 나란히
w.tabs.setCurrentIndex(w.wb_keys.index("wb_part")); w.file_new(); w.add_feature("pad"); QTest.qWait(200); w.view_iso(); QTest.qWait(200)
p_on = sh.shot(os.path.join(OUT, "catia_shell_part.png"))
if DESIGN and os.path.exists(DESIGN):
    a, b = QPixmap(DESIGN), QPixmap(p_on)
    H2 = 900
    a = a.scaledToHeight(H2, Qt.SmoothTransformation); b = b.scaledToHeight(H2, Qt.SmoothTransformation)
    pm = QPixmap(a.width() + b.width() + 30, H2 + 50); pm.fill(QColor("#d9dde3"))
    p = QPainter(pm); f = QFont("Malgun Gothic", 14); f.setBold(True); p.setFont(f)
    p.drawText(10, 30, "설계 00 (고동일)"); p.drawText(a.width() + 30, 30, "실제 화면 — hutia_catia_shell")
    p.drawPixmap(10, 45, a); p.drawPixmap(a.width() + 20, 45, b); p.end()
    pm.save(os.path.join(OUT, "catia_shell_vs_design.png"))
print(f"\n{sum(ok)}/{len(ok)} {'ALL PASS' if all(ok) else 'FAIL'}")
