# 스킨 바꾸기 시험(hutia_skin) — 가짜 창으로 4 스킨 적용 · 저장 · glossify · 캡처.
#   실행: QT_QPA_PLATFORM=offscreen PYTHONIOENCODING=utf-8 python uitest_skin.py
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")   # offscreen 에서 글자 네모 막기
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import Qt, QSize, QSettings, QByteArray
from PySide6.QtGui import QPixmap, QPainter, QColor, QFont, QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QMainWindow, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem
from PySide6.QtSvg import QSvgRenderer
import hutia_icons as I
import hutia_skin as S

OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "out", "skin"))
os.makedirs(OUT, exist_ok=True)
INI = os.path.join(OUT, "uitest_skin.ini")
if os.path.exists(INI):
    os.remove(INI)

qa = QApplication.instance() or QApplication(sys.argv)
res = []


def check(name, ok, info=""):
    res.append((name, bool(ok)))
    print(("통과" if ok else "실패"), name, info)


BAR_KEYS = ["pad_sk", "pocket", "rev_sk", "hole", "fillet", "chamfer", "shell", "draft",
            "rect", "circle", "sketch_new", "mirror", "lpattern", "cpattern", "loft", "sweep"]


class Fake(QMainWindow):
    def __init__(self, ini=INI):
        super().__init__()
        self.settings = QSettings(ini, QSettings.IniFormat)
        self.menus, self.acts, self.tool_btns = {}, {}, []
        self.resize(520, 700)
        self.right = QToolBar("카티아 단추줄"); self.right.setObjectName("catia_right"); self.right.setOrientation(Qt.Vertical)
        self.right.setStyleSheet("QToolBar#catia_right{background:#ece9e2}QToolButton{border:1px solid transparent}")
        self.addToolBar(Qt.RightToolBarArea, self.right)
        from PySide6.QtWidgets import QWidget, QGridLayout
        box = QWidget(); gl = QGridLayout(box); gl.setContentsMargins(2, 2, 2, 2); gl.setSpacing(1)
        self.btns = []
        for i, k in enumerate(BAR_KEYS):
            b = QToolButton(); b.setObjectName("cat_" + k if i % 2 else k); b.setCheckable(True)
            b.setIconSize(QSize(24, 24)); b.setFixedSize(34, 34); b.setChecked(k == "circle")
            gl.addWidget(b, i // 2, i % 2); self.btns.append(b)
        self.right.addWidget(box)
        self.bottom = QToolBar("보기"); self.addToolBar(Qt.BottomToolBarArea, self.bottom)
        for k in ("new", "open", "save", "undo", "redo"):
            a = QAction(k, self); self.acts[k] = a; self.bottom.addAction(a)
        va = QAction("맞춤", self); va.setObjectName("cat_view_fit"); self.bottom.addAction(va); self.view_act = va
        self.tree = QTreeWidget(); QTreeWidgetItem(self.tree, ["부품1"]); self.setCentralWidget(self.tree)
        self.statusBar().showMessage("준비")


def img(icon):
    return icon.pixmap(24, 24).toImage()


# 1 스킨 4개
check("SKINS 4개", list(S.SKINS) == ["catia_v5", "glossy", "dark", "classic_hutia"], list(S.SKINS))

# 2 glossify 한 개
g = S.glossify(I.svg("pad"))
r = QSvgRenderer(QByteArray(g.encode()))
check("glossify(pad) 올바른 SVG", r.isValid() and "linearGradient" in g and g.count("<svg") == 1)

# 3 141개 모두 glossify 후 isValid + 실제로 그려짐 + 평면과 다름
bad, blank, same = [], [], []
for n in I.ICONS:
    gs = S.glossify(I.svg(n, 24))
    rr = QSvgRenderer(QByteArray(gs.encode()))
    if not rr.isValid():
        bad.append(n); continue
    a = S._pm(gs, 24).toImage(); b = S._pm(I.svg(n, 24), 24).toImage()
    if all(a.pixelColor(x, y).alpha() == 0 for x in range(24) for y in range(24)):
        blank.append(n)
    if a == b:
        same.append(n)
check(f"아이콘 {len(I.ICONS)}개 모두 glossify isValid", len(I.ICONS) >= 141 and not bad, bad[:5])
check("glossify 아이콘 빈 그림 없음", not blank, blank[:5])
check("glossify 가 평면과 다르게 그려짐", not same, same[:5])

# 4 dark 변환도 모두 올바름
dbad = [n for n in I.ICONS if not QSvgRenderer(QByteArray(S.darken_bg(I.svg(n)).encode())).isValid()]
check("dark 아이콘 변환 모두 isValid", not dbad, dbad[:5])

# 5 가짜 창에 스킨 4개 차례로
w = Fake(); w.show(); qa.processEvents()
caps, prev = [], None
for name in S.SKINS:
    S.apply_skin(w, name); qa.processEvents()
    q = w.styleSheet(); col = S.SKINS[name]["win"]
    check(f"[{name}] 창 QSS 바뀜(색 {col}, 표시 1번)", col in q and q.count(S.MARK0) == 1 and ":checked" in q and S.ORANGE in q)
    check(f"[{name}] 자기 QSS 가진 단추줄에도 덧붙음", S.MARK0 in w.right.styleSheet() and S.SKINS[name]["panel"] in w.right.styleSheet())
    cur = [img(b.icon()) for b in w.btns]
    ok_ic = all(not b.icon().isNull() for b in w.btns)
    if prev is not None:
        ok_ic = ok_ic and any(a != b for a, b in zip(cur, prev))
    check(f"[{name}] 아이콘 다시 입힘(cat_ 붙은 이름 포함 {len(w.btns)}개)", ok_ic)
    check(f"[{name}] opt/skin 저장", w.settings.value(S.KEY) == name)
    prev = cur
    p = os.path.join(OUT, f"skin_{name}.png"); w.right.grab().save(p); caps.append((name, p))

check("보기줄 동작(new·cat_view_fit) 아이콘", not w.acts["new"].icon().isNull() and not w.view_act.icon().isNull())
S.apply_skin(w, "glossy"); S.apply_skin(w, "glossy")
check("두 번 적용해도 QSS 안 겹침", w.styleSheet().count(S.MARK0) == 1 and w.right.styleSheet().count(S.MARK0) == 1)
check("모르는 이름 → catia_v5", S.apply_skin(w, "없는스킨", save=False) == "catia_v5")
S.apply_skin(w, "dark")

# 6 다시 읽기: 새 창 install → 저장된 dark 적용 + 메뉴(옵션 없는 앱)
w2 = Fake(); S.install(w2); qa.processEvents()
check("다시 읽기: 새 창 시작 때 저장된 스킨(dark) 적용", getattr(w2, "_skin", None) == "dark" and S.SKINS["dark"]["win"] in w2.styleSheet())
acts = getattr(w2, "_skin_acts", {})
check("옵션 없으면 도구 ▸ 스킨 메뉴 라디오 4개", len(acts) == 4 and all(a.isCheckable() for a in acts.values()) and acts["dark"].isChecked())
acts["classic_hutia"].trigger(); qa.processEvents()
check("메뉴로 바꾸기 → 적용 · 저장", w2._skin == "classic_hutia" and w2.settings.value(S.KEY) == "classic_hutia" and not acts["dark"].isChecked())

# 7 옵션 창에 「스킨」 칸
try:
    import hutia_options as O
    S.patch_options()
    w3 = Fake(); w3._opt_installed = True
    d = O.OptionsDialog(w3)
    cats = [d.cats.item(i).text() for i in range(d.cats.count())]
    picks = [b for b in d.findChildren(QToolButton) if b.objectName().startswith("skin_pick_")]
    check("옵션 창에 「스킨」 칸 + 미리보기 4개", "스킨" in cats and d.skin_combo.count() == 4 and len(picks) == 4
          and all(not b.icon().isNull() for b in picks), cats)
    picks[1].click()
    d.skin_combo.currentData() == "glossy" and S.apply_skin(w3, d.skin_combo.currentData())
    check("옵션 미리보기 누름 → 콤보 · 적용", d.skin_combo.currentData() == "glossy" and w3._skin == "glossy")
    d.deleteLater()
except Exception as e:
    check("옵션 창에 「스킨」 칸", False, repr(e))

# 8 미리보기 그림
pms = [S.preview_pixmap(k) for k in S.SKINS]
check("미리보기 그림 4개", all(not p.isNull() and p.width() > 40 for p in pms), [p.size().toTuple() for p in pms])

# 9 compare.png (4장 나란히)
ims = [QPixmap(p) for _, p in caps]
W = sum(i.width() for i in ims) + 20 * (len(ims) + 1); H = max(i.height() for i in ims) + 40
cmp_ = QPixmap(W, H); cmp_.fill(QColor("#ffffff"))
pa = QPainter(cmp_); pa.setFont(QFont("Malgun Gothic", 9)); x = 20
for (name, _), im in zip(caps, ims):
    pa.drawText(x, 18, name); pa.drawPixmap(x, 28, im); x += im.width() + 20
pa.end()
cp = os.path.join(OUT, "compare.png"); cmp_.save(cp)
check("캡처 PNG 4장 + compare.png", all(os.path.getsize(p) > 500 for _, p in caps) and os.path.getsize(cp) > 2000, cp)

n = sum(ok for _, ok in res)
print(f"\n결과 {n}/{len(res)}")
sys.exit(0 if n == len(res) else 1)
