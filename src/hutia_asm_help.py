# 조립 작업대 단추 도움말 · 상태 줄 「다음:」 안내 (김호철 2026-12-10)
#   hutia_asm_ui.install 끝에서 install(panel) 을 부른다. 단추에 마우스를 올리면 「무엇을 · 어떤 순서로」 한 줄(툴팁 · 상태 줄),
#   단추를 누르면 상태 줄에 「다음: …」 을 띄운다. 패널 함수는 감싸기만 한다(원래 일은 그대로).
from PySide6.QtCore import QObject, QEvent
from PySide6.QtWidgets import QPushButton

# objectName → (무엇을 · 어떤 순서로, 누른 뒤 「다음:」)  — 다음이 None 이면 누른 결과를 패널이 알린다
HELP = {
    "ins_step": ("STEP 부품 넣기 — ① 누름 ② 파일 고름 → 조립 오른쪽 빈 곳에 놓임", "구속 단추로 자리를 잡으세요"),
    "ins_hutia": (".hutia 부품 넣기 — ① 누름 ② 파일 고름 → 조립 오른쪽 빈 곳에 놓임", "구속 단추로 자리를 잡으세요"),
    "ins_new": ("조립 안 새 부품 — ① 옆 부품의 평평한 면 누름 ② 이 단추 → 그 면에 스케치가 열림", None),
    "mate_coin": ("일치 — ① 단추 ② 기준 부품 면 ③ 움직일 부품 면(원통 둘이면 같은 축)", "기준 부품의 면을 누르세요"),
    "mate_contact": ("접촉 — ① 단추 ② 기준 부품 면 ③ 마주 보는 움직일 부품 면", "기준 부품의 면을 누르세요"),
    "mate_dist": ("거리 — ① 값 칸에 mm ② 단추 ③ 기준 면 ④ 움직일 면", "기준 부품의 면을 누르세요"),
    "mate_angle": ("각도 — ① 값 칸에 ° ② 단추 ③ 기준 부품 면 ④ 움직일 부품 면", "기준 부품의 면을 누르세요"),
    "mate_fix": ("고정 — ① 3D · 트리에서 부품 고름 ② 이 단추 → 그 부품은 움직이지 않음", None),
    "mate_edit": ("값 고치기 — ① 구속 목록에서 줄 고름 ② 값 칸 고침 ③ 이 단추", None),
    "mate_del": ("구속 지우기 — ① 구속 목록에서 줄 고름 ② 이 단추", None),
    "mate_unfix": ("고정 풀기 — ① 고정된 부품 고름 ② 이 단추", None),
    "compass": ("나침반 — ① 단추 ② 부품 누름 ③ 화살표(이동) · 고리(돌림)를 끔", "옮길 부품을 누르세요"),
    "nudge_Xm": ("−X 로 한 칸 — ① 부품 고름 ② 누름(한 칸 = 「한 칸」 값)", None),
    "nudge_Xp": ("+X 로 한 칸 — ① 부품 고름 ② 누름(한 칸 = 「한 칸」 값)", None),
    "nudge_Ym": ("−Y 로 한 칸 — ① 부품 고름 ② 누름(한 칸 = 「한 칸」 값)", None),
    "nudge_Yp": ("+Y 로 한 칸 — ① 부품 고름 ② 누름(한 칸 = 「한 칸」 값)", None),
    "nudge_Zm": ("−Z 로 한 칸 — ① 부품 고름 ② 누름(한 칸 = 「한 칸」 값)", None),
    "nudge_Zp": ("+Z 로 한 칸 — ① 부품 고름 ② 누름(한 칸 = 「한 칸」 값)", None),
    "explode": ("분해도 — 누르면 빼는 순서대로 펼침, 다시 누르면 접음(「벌림 틈」 으로 간격)", None),
    "motion": ("움직여 보기 — ① 구속 목록에서 같은 축 · 맞닿음 줄 고름 ② 누름 ③ 슬라이더 끌기 · [훑기]", "창에서 슬라이더를 끌거나 [훑기]를 누르세요"),
    "pat_circ": ("원형 패턴 — ① 부품 고름 ② 개수 · 각 ③ (축 고르기) ④ 누름", None),
    "pat_lin": ("직선 패턴 — ① 부품 고름 ② 개수 · 간격 · 방향 ③ 누름", None),
    "pat_holes": ("구멍 따라 — ① 구멍에 같은 축으로 건 부품 고름 ② 누름 → 같은 지름 구멍마다", None),
    "pat_mirror": ("대칭 — ① 부품 고름 ② 방향 · 뒤집기 칸 ③ 누름", None),
    "pat_pickaxis": ("축 고르기 — ① 원통 면이나 곧은 모서리 누름 ② 이 단추(다시 누르면 풀림)", None),
    "section": ("단면 — ① 축 칸(X · Y · Z) ② 누름 ③ 화살표를 끌어 자르는 자리 옮김", "화살표를 끌어 자르는 자리를 옮기세요"),
    "interf_all": ("전체 간섭 — 누르면 모든 부품 짝을 재서 겹친 부품을 빨강 · 아래 목록에", None),
    "interf_clear": ("빨강 지우기 — 간섭 표시와 목록을 지움", None),
    "bom": ("BOM 창 — 누르면 부품표(하위 조립 층 · 수량) — PLM 묶기 · 엑셀", None),
    "grp_make": ("묶기 — ① 3D · 트리에서 Ctrl 로 부품 여럿 고름 ② 누름 ③ 이름 → 하위 조립", None),
    "grp_break": ("풀기 — ① 트리에서 하위 조립 줄 고름 ② 누름 → 안의 부품은 한 층 위로", None),
    "replace": ("부품 바꾸기 — ① 부품 고름 ② 누름 ③ 새 STEP · .hutia 고름 → 구속 다시 이음(원점이 다르면 모양 맞춰 놓음)", None),
    "dof": ("자유도 — 누르면 남은 이동(화살표) · 돌림(고리), 트리 색(초록 완전 · 주황 덜 묶임 · 빨강 넘침)", None),
    "ctx_back": ("조립으로 돌아가기 — 부품 설계를 마치고 조립 작업대로", None),
}
IDLE = "다음: 부품을 넣거나(STEP · .hutia) 구속 단추를 누르세요 — 단추에 마우스를 올리면 순서가 나옵니다"


class _Hover(QObject):
    """단추에 마우스를 올리면 상태 줄에 그 한 줄(툴팁을 기다리지 않아도 보이게)."""
    def __init__(self, app):
        super().__init__(app); self.app = app

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Enter:
            s = HELP.get(obj.objectName())
            if s:
                self.app.statusBar().showMessage(s[0])
        elif t == QEvent.Leave:
            nxt = getattr(self.app, "_asm_next", "")
            if nxt:
                self.app.statusBar().showMessage(nxt)
        return False


def tip(key):
    return HELP.get(key, ("", None))[0]


def install(panel):
    a = panel.app; hov = _Hover(a); panel._help_hover = hov
    seen = []
    for root in (panel,):
        for b in root.findChildren(QPushButton):
            key = b.objectName()
            if key in HELP:
                b.setToolTip(HELP[key][0]); b.setStatusTip(HELP[key][0]); b.installEventFilter(hov); seen.append(key)
                nxt = HELP[key][1]
                if nxt:
                    b.clicked.connect(lambda _=False, n=nxt, bb=b: _next(panel, n if (not bb.isCheckable() or bb.isChecked()) else None))
    # 패널 안내: 「다음:」 붙이기 — 패널이 「…을 누르세요」 로 끝나는 말을 하면 그것이 다음 할 일
    say0 = panel._say

    def _say(s):
        say0(s)
        if "누르세요" in s or "고르세요" in s or "끌어" in s:
            nx = s if s.startswith("다음:") else "다음: " + s.split(" — ")[-1] if " — " in s else "다음: " + s
            a._asm_next = nx; a.statusBar().showMessage(nx)
        else:
            a._asm_next = ""
    panel._say = _say
    a._asm_next = IDLE
    from PySide6.QtCore import QTimer

    def idle(m):   # 상태 줄이 비거나 「준비됨」 이면(조립 작업대에서) 다음 할 일을 다시
        if (not m or m == "준비됨") and getattr(panel, "_on_asm", True):
            QTimer.singleShot(0, show_idle)

    def show_idle():   # 8차: 미뤄 둔 사이 새 말(구속 결과 등)이 떴으면 덮지 않는다 — 가끔 10/11 의 원인
        if a.statusBar().currentMessage() in ("", "준비됨"):
            a.statusBar().showMessage(getattr(a, "_asm_next", "") or IDLE)
    try:
        a.statusBar().messageChanged.connect(idle); a.statusBar().showMessage(IDLE)
    except Exception:
        pass
    if getattr(a, "tabs", None) is not None:   # 조립 탭으로 오면 다음 할 일
        a.tabs.currentChanged.connect(lambda _i: QTimer.singleShot(0, lambda: getattr(panel, "_on_asm", False)
                                                                   and a.statusBar().showMessage(getattr(a, "_asm_next", "") or IDLE)))
    panel.help_keys = seen
    return seen


def _next(panel, s):
    a = panel.app
    if not s:
        a._asm_next = ""; return
    a._asm_next = "다음: " + s; a.statusBar().showMessage(a._asm_next)
