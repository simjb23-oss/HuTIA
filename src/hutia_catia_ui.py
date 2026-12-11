import sys
# 휴티아 카티아식 화면 보강(곽두팔 2026-12-11) — 파트 디자인 탭에 보강 2 단추(분할 · 사용자 패턴 · 바디 옮기기 · 덩어리 지우기 · 기준점 · 기준 축)
#   + 「삽입」 메뉴 + 옵션(hutia_options: 도구 → 옵션 · 시작 메뉴 · 마우스 방식 · 배경 · 자동 저장). 앱은 install(app) 한 줄로.
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QToolButton, QSpacerItem
import hutia_pd_more as PM
import hutia_options as O

TOOLS = [("split", "⊟", "분할", "평면(XY · XZ · YZ · 기준면)으로 잘라 한쪽만 남깁니다 — ① 단추 ② 오른쪽 속성에서 평면 · 띄우기 · 남길 쪽(+/−)"),
         ("upattern", "⁙", "사용자 패턴", "고른 작업을 점마다 복사합니다 — ① 단추 ② 반복할 작업 id ③ 옮길 자리 목록 [[x,y,z], …]"),
         ("move_body", "⤧", "바디 옮기기", "몸 전체를 옮기기 · 돌리기(축 X · Y · Z · 기준 축) · 크기 배율 — ① 단추 ② 값"),
         ("remove_lump", "⌧", "덩어리 지우기", "떨어진 작은 조각을 지우고 큰 것만 남깁니다 — 남길 개수 · 최소 부피"),
         ("datum_point", "•", "기준점", "좌표로 기준점 — 다른 작업의 기준"),
         ("datum_axis", "↕", "기준 축", "점 + 방향으로 기준 축 — 원형 패턴 · 바디 돌리기의 축으로 고름")]


def _add_buttons(app):
    i = app.wb_keys.index("wb_part")
    hl = app.tabs.widget(i).layout()
    at = next(k for k in range(hl.count()) if isinstance(hl.itemAt(k), QSpacerItem))
    app.pdm_btns = {}
    for n, (ft, glyph, name, tip) in enumerate(TOOLS):
        b = QToolButton(); b.setIcon(app._icon(glyph, "#1f5fa8")); b.setIconSize(QSize(30, 30)); b.setText(name); b.setToolTip(tip)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName("pdm_" + ft)
        b.clicked.connect(lambda _=False, t=ft: app.add_feature(t))
        hl.insertWidget(at + n, b); app.pdm_btns[ft] = b
    m = app.menuBar().addMenu("삽입")
    for ft, _, name, tip in TOOLS:
        a = m.addAction(name, lambda t=ft: app.add_feature(t)); a.setToolTip(tip)
    m.setToolTipsVisible(True)
    app.menus["insert_more"] = m


def _add_tr_keys(app):
    # 언어 바꾸기(retranslate) 때 메뉴 제목이 키 글자로 바뀌지 않게
    mod = sys.modules.get(type(app).__module__)
    tr = getattr(mod, "TR", None)
    if isinstance(tr, dict):
        tr.setdefault("insert_more", ("삽입", "Insert", "插入"))
        tr.setdefault("tools", ("도구", "Tools", "工具"))


def install(app):
    _add_tr_keys(app)
    if getattr(app, "pdm_btns", None) is not None:
        return
    _add_buttons(app)
    O.install(app)
