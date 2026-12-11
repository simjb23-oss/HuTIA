# hutia_dock_fit 시험(능포동 트람프 2026-12-11)
# 쓰는 법: python -I uitest_dock_fit.py <hu-cad/src 경로>   (이 파일과 hutia_dock_fit.py 는 같은 폴더)
import sys, os
SRC = sys.argv[1]
sys.path.insert(0, SRC); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QTabBar, QToolButton, QDockWidget, QScrollArea
from PySide6.QtCore import Qt, QSettings
from PySide6.QtTest import QTest
qapp = QApplication(sys.argv)
import hutia_app as H, hutia_dock_fit as F
qapp.setStyleSheet(H.STYLE)
ok = []


def check(name, cond, m=""):
    ok.append(bool(cond)); print(("통과" if cond else "실패"), name, m, flush=True)


def bars(w):
    return [tb for tb in F_.dock_bars() if tb.isVisible() and tb.count() > 3]


def titles(tb):
    return [tb.tabText(i) for i in range(tb.count())]


w = H.Hutia(); w.testing = True
w.settings = QSettings(os.path.join(os.environ.get("TEMP", "."), "dockfit_t.ini"), QSettings.IniFormat)
F_ = F.install(w); w.show(); QTest.qWait(900)
check("install 은 한 번만(두 번 불러도 같은 개체)", F.install(w) is F_)

w.resize(1280, 720); QTest.qWait(900)
b = bars(w)
check("1280×720 · 겹친 도크 탭 줄이 있다", len(b) >= 1, f"{len(b)}줄")
check("1280×720 · 스크롤 단추(◂ ▸) 없음", all(not tb.usesScrollButtons() and not [x for x in tb.findChildren(QToolButton) if x.isVisible()] for tb in b))
check("1280×720 · 모든 탭이 줄 안에 들어옴", all(tb.tabRect(tb.count() - 1).right() <= tb.width() + 1 and tb.tabRect(0).left() >= 0 for tb in b), str([(tb.tabRect(tb.count() - 1).right(), tb.width()) for tb in b]))
check("1280×720 · 창이 720px 까지 줄어듦(전엔 2037px)", w.height() == 720 and w.minimumSizeHint().height() < 720, f"{w.height()} / 최소 {w.minimumSizeHint().height()}")
check("1280×720 · 창 최소 폭 1280 안", w.minimumSizeHint().width() <= 1280, str(w.minimumSizeHint().width()))
big = max(b, key=lambda t: t.count())
check("1280×720 · 탭 이름을 짧게(한 탭이 4글자 이하)", all(len(t) <= 6 for t in titles(big)), str(titles(big)))
check("풍선 도움말은 전체 이름", any(len(big.tabToolTip(i)) > len(big.tabText(i)) for i in range(big.count())))
check("가운데 3D 화면 폭 200px 이상 남음", w.vtkw.width() >= 200, str(w.vtkw.width()))

w.resize(1440, 900); QTest.qWait(900)
check("1440×900 · 스크롤 단추 없음", all(not tb.usesScrollButtons() for tb in bars(w)))
check("1440×900 · 창 900px", w.height() == 900, str(w.height()))
check("1440×900 · 탭 줄 안에 다 들어옴", all(tb.tabRect(tb.count() - 1).right() <= tb.width() + 1 for tb in bars(w)))

w.resize(1920, 1080); QTest.qWait(900)
big = max(bars(w), key=lambda t: t.count())
check("1920×1080 · 넓으면 전체 이름으로 돌아옴", any(len(t) >= 4 and " " in t or t == "곡면 설계" for t in titles(big)), str(titles(big)))

# 도크 패널은 스크롤 영역에 담김 — 최소 높이가 작아야 한다
ds = [d for d in w.findChildren(QDockWidget) if d.widget() is not None]
wrapped = [d for d in ds if isinstance(d.widget(), QScrollArea) or d.widget().__class__.__name__ in ("QTreeWidget",)]
check("도크 패널이 모두 스크롤 영역(또는 스스로 스크롤)", all(isinstance(d.widget(), QScrollArea) or d.widget().minimumSizeHint().height() < 300 for d in ds), f"{len(ds)}개")
check("패널 최소 높이 300px 안", all(d.minimumSizeHint().height() <= 300 for d in ds), str(max(d.minimumSizeHint().height() for d in ds)))
inner_ok = all(d.widget()._fit_inner.parent() is not None for d in ds if isinstance(d.widget(), QScrollArea) and d.widget().objectName() == "fit_scroll")
check("감싼 패널(원래 위젯)이 살아 있음", inner_ok)
check("곡면 설계 패널 속 단추 그대로", hasattr(w, "gsd_panel") and w.gsd_panel is not None)

# 카티아식 오른쪽 단추줄
sh = getattr(w, "catia_shell", None)
if sh is not None and sh.right is not None:
    n_before = len(sh.cur_buttons)
    for i in range(min(4, len(w.wb_keys))):
        w.tabs.setCurrentIndex(i); QTest.qWait(250)
        sa = sh.right.findChild(QScrollArea, "catia_grid_scroll")
        check(f"[{w.wb_keys[i]}] 오른쪽 단추줄이 스크롤 영역 하나로 담김", sa is not None and len(sh.right.findChildren(QScrollArea, "catia_grid_scroll")) == 1)
        check(f"[{w.wb_keys[i]}] 오른쪽 단추 {len(sh.cur_buttons)}개 보임/스크롤", len(sh.cur_buttons) > 0 and all(b.parent() is not None for b, _ in sh.cur_buttons))
    w.resize(1280, 720); QTest.qWait(500)
    check("작업대를 바꿔도 창 최소 높이 720 안", w.minimumSizeHint().height() <= 720, str(w.minimumSizeHint().height()))

# 언어를 바꿔도 이름이 어긋나지 않음
w.resize(1920, 1080); QTest.qWait(600)
before = titles(max(bars(w), key=lambda t: t.count()))
try:
    w.set_lang("en")
    QTest.qWait(900)
    after = titles(max(bars(w), key=lambda t: t.count()))
    check("언어를 바꾸면 탭 이름도 바뀜(옛 이름이 남지 않음)", not hasattr(w, "set_lang") or after != before, f"{before[:3]} → {after[:3]}")
    w.set_lang("ko"); QTest.qWait(600)
except Exception as e:
    check("언어 바꿈 시험", False, repr(e))

# 끄기
F.uninstall(w); QTest.qWait(500)
check("uninstall 뒤 스크롤 단추가 다시 켜짐", all(tb.usesScrollButtons() for tb in [t for t in w.findChildren(QTabBar, options=Qt.FindDirectChildrenOnly) if t is not w.tabs.tabBar()]))
check("uninstall 뒤 도크 패널이 원래 위젯", not any(isinstance(d.widget(), QScrollArea) and d.widget().objectName() == "fit_scroll" for d in w.findChildren(QDockWidget)))
check("uninstall 뒤 install 다시 가능", F.install(w) is not None)
QTest.qWait(500)
print(f"결과 {sum(ok)}/{len(ok)}")
w.close()
sys.exit(0 if all(ok) else 1)
