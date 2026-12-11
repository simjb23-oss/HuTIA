# 휴티아 조립 작업대 화면 — 담당: 김호철 2026-12-10. 새 파일(앱 hutia_app.py 는 고치지 않음 — install(앱) 한 줄로 붙는다).
#   부품 넣기      STEP · .hutia(부품 여러 개) · 새 부품. 넣은 부품은 기존 조립 오른쪽에 놓는다.
#   구속 도구 줄   일치 · 접촉 · 거리 · 각도 — 단추를 누르고 화면에서 면 두 개(기준 → 움직일)를 누르면 건다.
#                  일치: 평면은 같은 평면(마주 보면 맞닿음), 원통 둘이면 같은 축. 거리: 값 칸만큼 띄움. 각도: Z 둘레 값 칸만큼.
#   나침반         [나침반] 을 켜고 부품을 고르면 그 부품 가운데에 X · Y · Z 화살표가 선다. 화살표를 끌면 그 축으로 옮긴다(놓으면 다시 맞춤).
#   간섭           구속 · 옮기기를 할 때마다 움직인 부품의 겹침을 바로 재서 겹친 부품을 빨갛게, 목록에 적는다. [전체 간섭] 은 모든 짝.
#   BOM 창         hutia_plm.bom + 분해 순서 · 방향(hutia_asm_ctx.plm_pack) — [PLM 에 묶기] 로 변경 기록에 남기고 [엑셀] 로 내보낸다.
#   조립 안 새 부품 [새 부품] → 옆 부품의 평평한 면(먼저 골라 두거나 누르면) → 새 부품에 그 면을 따르는 기준면(hutia_asm_ctx.link_face
#                  파라미터 refN_* 를 식으로)을 만들고 위 탭을 「부품 설계」로 바꿔 그 기준면에 스케치를 연다(바탕에 옆 부품 선).
#                  상태 줄 [조립으로 돌아가기](또는 「조립」 탭)로 돌아와 새 부품 간섭을 바로 잰다. 옆 부품이 움직이면 따라온다.
#   분해도         [분해도] 한 번에 펼치고 다시 누르면 접는다 — hutia_asm_ext.disassembly 의 빼는 순서대로 한 부품씩(접을 땐 거꾸로).
#   끌어 놓기      탐색기의 STEP · .hutia, 왼쪽 부품 라이브러리의 틀을 3D 화면에 끌어 놓으면 놓은 자리에 넣는다
#                  (부품 면 위에 놓으면 그 위에 얹고, 빈 곳이면 바닥 높이 평면 위 그 자리).
#   비스듬한 면     축에 바로 서지 않은 평면도 [새 부품] 기준면으로 — 기준면 o(가운데) · n(법선)을 refN_cx … refN_nz 식으로(옆 부품이 돌면 따라 돎).
#                  hutia_model 은 고치지 않고 _datum 만 감싼다(o · n 이 없는 기준면은 원래대로).
#   패턴 · 대칭     고른 부품(원본)을 원형(Z 둘레) · 직선 · 구멍 따라(원본이 동축으로 걸린 구멍과 같은 구멍마다) · 대칭으로 늘어놓는다.
#                  사본은 원본 피처 · 품번을 따르고 자리는 다시 만들 때마다 원본에서 다시 낸다(BOM 은 같은 품번 → 수량).
#   세 축 돌림     나침반에 X · Y · Z 회전 고리 — 고리를 끌면 부품 가운데를 지나는 그 축 둘레로 돌린다(각 칸만큼 맞춤, 놓으면 다시 맞춤).
#                  자리는 x · y · z · rx · ry · rz(hutia_model.rot_matrix). 여기서 건 같은 축 · 면 맞춤 · 맞닿음은 orient — 축 · 법선이 어긋나면 돌려 맞춤.
#   아무 축 원형    [축 고르기] — 고른 원통 면(그 축) · 곧은 모서리(그 선)를 원형 패턴 축으로. 안 고르면 전처럼 구속 상대 가운데 Z.
#   뒤집은 대칭     [대칭] 의 「뒤집기」 칸 — 「뒤집은 새 부품 -L · -R」 이면 모양까지 뒤집은 새 부품(원본 피처 + 몸 대칭 keep=False, 품번 -L · -R).
#   움직여 보기     [움직여 보기] — 회전(같은 축 · 각도) · 미끄럼(같은 축 방향 · 면 법선) 구속 하나를 골라 슬라이더로 움직인다.
#                  움직이는 부품 + 그 부품에 구속된 부품들을 같이. 겹치면 빨강 · 그 각도(위치)를 적는다. [훑기] 는 범위를 나눠 모두 잰다.
#   단면           [단면] — 평면(X · Y · Z 에 수직) 하나로 조립 전체를 자르고, 자른 면을 부품마다 다른 색, 두 부품이 겹친 곳은 빨강.
#                  평면 화살표를 끌어 옮긴다(끄는 동안은 자르기만, 놓으면 자른 면 · 겹침을 다시 잰다).
# 붙이기(앱): try: import hutia_asm_ui as AU; self.asm_panel = AU.install(self)
#             except ImportError: self.asm_panel = None
import copy
import math
import os
import time

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QDoubleSpinBox, QListWidget, QListWidgetItem,
    QDialog, QTableWidget, QTableWidgetItem, QFileDialog, QDockWidget, QHeaderView, QGroupBox, QCheckBox, QMessageBox, QSpinBox, QComboBox
)
from PySide6.QtCore import Qt, QObject, QEvent, Signal, QTimer
from PySide6.QtWidgets import QAbstractItemView

import vtk
import cadquery as cq

import hutia_model as M
import hutia_asm_perf as PF
import hutia_assembly as A
import hutia_asm_ext as X
import hutia_asm_ctx as C

RED = (0.9, 0.12, 0.12)
AXES = {"X": ((1, 0, 0), (0.85, 0.15, 0.15)), "Y": ((0, 1, 0), (0.15, 0.65, 0.2)), "Z": ((0, 0, 1), (0.15, 0.35, 0.9))}
MATES = [("coin", "일치", "두 면을 한 평면에(마주 보면 맞닿음) · 원통 둘이면 같은 축"), ("contact", "접촉", "두 면이 마주 보며 닿게"),
         ("dist", "거리", "두 면 사이를 값 칸만큼 띄움"), ("angle", "각도", "Z 둘레 돌림을 기준 부품 + 값 칸")]
DROP_EXT = (".step", ".stp", ".hutia")
LIB_MIME = "application/x-hutia-lib"   # 부품 라이브러리 틀 이름(끌어 놓기)
PALETTE = [(0.22, 0.49, 0.80), (0.96, 0.62, 0.15), (0.30, 0.69, 0.31), (0.61, 0.35, 0.71), (0.0, 0.67, 0.71),
           (0.85, 0.75, 0.2), (0.55, 0.43, 0.39), (0.94, 0.45, 0.6), (0.4, 0.5, 0.55), (0.2, 0.3, 0.6)]   # 단면 부품 색(빨강은 겹침 몫)
EXACT_FACES = 400   # 움직여 보기: 두 부품 면 수 합이 이 안이면 겹친 부피를 정밀하게(넘으면 삼각망 깊이로 — 6차)


def _vtxt(vol):
    return vol if isinstance(vol, str) else f"{vol:.1f} mm³"


SEC_ASYNC_AT = 20   # 부품이 이보다 많으면 단면 자른 면을 나눠 채움(6차)
PAT_KINDS = {"circ": "원형", "lin": "직선", "holes": "구멍 따라", "mirror": "대칭"}
FLIPS = [("", "자리만"), ("L", "뒤집은 새 부품 -L"), ("R", "뒤집은 새 부품 -R")]
FLIP_FEAT = {"id": "flip_lr", "type": "mirror", "name": "대칭 뒤집기", "params": {"feature": "", "plane": "YZ", "keep": False}}
RINGS = {"rX": ("X", (0, 1, 0), (0, 0, 1)), "rY": ("Y", (0, 0, 1), (1, 0, 0)), "rZ": ("Z", (1, 0, 0), (0, 1, 0))}   # 고리: 축, 고리 평면 e1 · e2(e1×e2 = 축)


def _ring(c, ax, R, col):
    """c 가운데, 축 ax 둘레 반지름 R 고리(나침반 회전)."""
    src = vtk.vtkDiskSource(); src.SetInnerRadius(R * 0.95); src.SetOuterRadius(R * 1.05); src.SetCircumferentialResolution(96)   # 납작한 고리(hutia_vtk 묶음 안 클래스만)
    tf = vtk.vtkTransform(); tf.Translate(*c)
    if ax == "X":
        tf.RotateY(90)
    elif ax == "Y":
        tf.RotateX(90)
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
    act = vtk.vtkActor(); act.SetMapper(m); act.SetUserTransform(tf)
    act.GetProperty().SetColor(*[0.35 + 0.65 * v for v in col]); act.GetProperty().LightingOff()
    return act


def _rot_tf(R, about=(0, 0, 0), shift=(0, 0, 0)):
    """돌림 행렬 R(about 지남) + 옮김 → vtkTransform(그림만 움직일 때)."""
    q = M.mat_vec(R, about)
    el = [R[0][0], R[0][1], R[0][2], about[0] - q[0] + shift[0], R[1][0], R[1][1], R[1][2], about[1] - q[1] + shift[1],
          R[2][0], R[2][1], R[2][2], about[2] - q[2] + shift[2], 0.0, 0.0, 0.0, 1.0]
    tf = vtk.vtkTransform(); tf.SetMatrix(el); return tf   # vtkMatrix4x4 는 hutia_vtk 묶음에 없어 16칸으로

_datum0 = M._datum


def _datum_ctx(p, ctx, solid):
    """기준면에 o(가운데) · n(법선)이 있으면 그 평면 — 조립 안 설계의 비스듬한 면 참조(옆 부품이 돌면 n 이 따라 돈다).
    x 방향은 Z × n(법선이 Z 와 나란하면 X) — Z 둘레로 돌면 같이 돈다."""
    o, n = p.get("o"), p.get("n")
    if o is None or n is None:
        return _datum0(p, ctx, solid)
    o = cq.Vector(*[float(v) for v in o]); n = cq.Vector(*[float(v) for v in n]).normalized()
    xd = cq.Vector(0, 0, 1).cross(n) if abs(n.z) < 0.999 else cq.Vector(1, 0, 0)
    return cq.Plane(o + n * float(p.get("offset", 0.0) or 0.0), xd.normalized(), n)


if not getattr(M._datum, "_asm_ui", False):   # hutia_model 은 고치지 않고 기준면 만들기만 감싼다(o · n 이 없으면 원래대로)
    _datum_ctx._asm_ui = True; M._datum = _datum_ctx


def _rot_z(v, ang, c=(0.0, 0.0)):
    a = math.radians(ang); ca, sa = math.cos(a), math.sin(a); x, y = v[0] - c[0], v[1] - c[1]
    return (c[0] + x * ca - y * sa, c[1] + x * sa + y * ca)


def _arrow(c, ax, L, col):
    """c 에서 축 ax 방향 길이 L 화살표(나침반 · 단면)."""
    src = vtk.vtkArrowSource(); src.SetTipLength(0.25); src.SetShaftRadius(0.02); src.SetTipRadius(0.07)
    tf = vtk.vtkTransform(); tf.Translate(*c)
    if ax == "Y":
        tf.RotateZ(90)
    elif ax == "Z":
        tf.RotateY(-90)
    tf.Scale(L, L, L)
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
    act = vtk.vtkActor(); act.SetMapper(m); act.SetUserTransform(tf)
    act.GetProperty().SetColor(*col); act.GetProperty().LightingOff()
    return act



class _DragFilter(QObject):
    """3D 창 마우스 — 나침반 화살표를 누르면 끌기를 가로챈다(아니면 원래대로 화면 돌리기 · 고르기)."""
    def __init__(self, panel):
        super().__init__(panel); self.p = panel

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.DragEnter, QEvent.DragMove):
            if self.p._drop_what(ev) is not None:
                ev.setDropAction(Qt.CopyAction); ev.accept(); return True
            return False
        if t == QEvent.Drop:
            w = self.p._drop_what(ev)
            if w is None:
                return False
            ev.setDropAction(Qt.CopyAction); ev.accept()
            pos = ev.position(); QTimer.singleShot(0, lambda: self.p.drop(w, pos)); return True
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            return self.p._drag_start(ev.position())
        if t == QEvent.MouseMove and self.p._drag is not None:
            self.p._drag_move(ev.position()); return True
        if t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton and self.p._drag is not None:
            self.p._drag_end(); return True
        return False


class AsmPanel(QWidget):
    changed = Signal()

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.mode = None          # 구속 기다림: "coin" | "contact" | "dist" | "angle"
        self.picks = []           # [(부품 번호, 면 번호)]
        self.red = set()          # 빨갛게 칠할 부품 번호
        self.hits = []            # 마지막 간섭 줄
        self.compass_on = False; self.compass_part = None; self.compass_actors = {}; self._drag = None
        self.ctx_wait = False; self.ctx_part = None; self._back_bar = None     # 조립 안 새 부품
        self.exp_offs = {}; self.exp_order = []; self.exp_T = 0.0; self.exp_on = False; self._anim = None; self.anim_log = []; self.trail_actors = []
        self._timer = QTimer(self); self._timer.setInterval(30); self._timer.timeout.connect(self._tick)
        self.sec_on = False; self.sec = None; self.sec_actors = {}; self.cap_actors = []; self.sec_key = None; self.sec_info = {"parts": [], "over": []}
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6)
        g = QGroupBox("부품 넣기"); hl = QHBoxLayout(g)
        for key, txt, fn in (("ins_step", "STEP", self.insert_step), ("ins_hutia", ".hutia", self.insert_hutia), ("ins_new", "새 부품", self.insert_new)):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(lambda _=False, f=fn: f()); hl.addWidget(b)
            if key == "ins_new":
                b.setToolTip("조립 안에서 새 부품 — 옆 부품의 평평한 면을 고르고 누르면 그 면에 스케치를 엽니다")
        lay.addWidget(g)
        g = QGroupBox("구속"); gl = QGridLayout(g)
        self.btn = {}
        for k, (key, txt, tip) in enumerate(MATES):
            b = QPushButton(txt); b.setObjectName("mate_" + key); b.setToolTip(tip); b.setCheckable(True)
            b.clicked.connect(lambda _=False, m=key: self.start_mate(m)); gl.addWidget(b, 0, k); self.btn[key] = b
        gl.addWidget(QLabel("값(mm · °)"), 1, 0)
        self.val = QDoubleSpinBox(); self.val.setRange(-10000, 10000); self.val.setDecimals(3); self.val.setValue(5.0); self.val.setObjectName("mate_val")
        gl.addWidget(self.val, 1, 1, 1, 2)
        self.strict = QCheckBox("겹치면 취소"); self.strict.setObjectName("mate_strict"); gl.addWidget(self.strict, 1, 3)
        self.hint = QLabel("단추를 누르고 면 두 개(기준 → 움직일)를 누르세요"); self.hint.setWordWrap(True); gl.addWidget(self.hint, 2, 0, 1, 4)
        self.mlist = QListWidget(); self.mlist.setObjectName("mate_list"); self.mlist.setMaximumHeight(130)
        self.mlist.setToolTip("구속 목록 — 고르고 [값 고치기] · [지우기]. 왼쪽 트리 「조립 구속」 을 두 번 눌러도 여기서 골라집니다")
        gl.addWidget(self.mlist, 3, 0, 1, 4)
        for k, (key, txt, fn) in enumerate((("mate_fix", "고정", self.fix_part), ("mate_edit", "값 고치기", self.edit_mate),
                                             ("mate_del", "지우기", self.delete_mate), ("mate_unfix", "고정 풀기", self.unfix_part))):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(lambda _=False, f=fn: f()); gl.addWidget(b, 4, k)
        lay.addWidget(g)
        g = QGroupBox("옮기기"); gl = QGridLayout(g)
        self.cbtn = QPushButton("나침반"); self.cbtn.setObjectName("compass"); self.cbtn.setCheckable(True); self.cbtn.clicked.connect(self.toggle_compass)
        self.cbtn.setToolTip("부품을 고르면 X · Y · Z 화살표가 섭니다 — 화살표를 끌어 옮기세요"); gl.addWidget(self.cbtn, 0, 0)
        gl.addWidget(QLabel("한 칸"), 0, 1)
        self.snap = QDoubleSpinBox(); self.snap.setRange(0, 1000); self.snap.setValue(1.0); self.snap.setObjectName("snap"); gl.addWidget(self.snap, 0, 2)
        for k, (ax, sg) in enumerate((("X", -1), ("X", 1), ("Y", -1), ("Y", 1), ("Z", -1), ("Z", 1))):
            b = QPushButton(f"{'−' if sg < 0 else '+'}{ax}"); b.setObjectName(f"nudge_{ax}{'m' if sg < 0 else 'p'}")
            b.clicked.connect(lambda _=False, a=ax, s=sg: self.nudge(a, s)); gl.addWidget(b, 1 + k // 3, k % 3)
        self.ebtn = QPushButton("분해도"); self.ebtn.setObjectName("explode"); self.ebtn.setCheckable(True)
        self.ebtn.setToolTip("누르면 빼는 순서대로 펼치고, 다시 누르면 거꾸로 접습니다"); self.ebtn.clicked.connect(lambda _=False: self.explode())
        gl.addWidget(self.ebtn, 3, 0)
        gl.addWidget(QLabel("벌림 틈"), 3, 1)
        self.egap = QDoubleSpinBox(); self.egap.setRange(0, 500); self.egap.setValue(10.0); self.egap.setObjectName("explode_gap");         gl.addWidget(self.egap, 3, 2)
        gl.addWidget(QLabel("각 칸(°)"), 4, 1)
        self.asnap = QDoubleSpinBox(); self.asnap.setRange(0, 180); self.asnap.setValue(15.0); self.asnap.setObjectName("angle_snap")
        self.asnap.setToolTip("나침반 회전 고리를 끌 때 맞추는 각(0 = 맞추지 않음)"); gl.addWidget(self.asnap, 4, 2)
        self.mbtn = QPushButton("움직여 보기"); self.mbtn.setObjectName("motion")
        self.mbtn.setToolTip("회전 · 미끄럼 구속 하나를 골라 슬라이더로 움직여 봅니다 — 겹치면 빨강 · 그 각도"); self.mbtn.clicked.connect(lambda _=False: self.open_motion())
        gl.addWidget(self.mbtn, 4, 0)
        lay.addWidget(g)
        g = QGroupBox("패턴 · 대칭 · 단면"); gl = QGridLayout(g)
        for k, (key, txt, tip) in enumerate((("circ", "원형", "고른 부품을 구속 상대 가운데의 Z 축 둘레로 개수만큼(각 0 = 고르게)"),
                                             ("lin", "직선", "고른 부품을 방향 칸 쪽으로 개수만큼(간격 0 = 크기 + 5 mm)"),
                                             ("holes", "구멍 따라", "원본이 동축으로 걸린 구멍과 같은 지름 · 방향의 구멍마다 하나씩"),
                                             ("mirror", "대칭", "방향 칸 축에 수직인 면(구속 상대 가운데 지남)에 대칭으로 하나 — 「뒤집기」 칸에서 모양까지 뒤집은 새 부품(-L · -R)을 고를 수 있음"))):
            b = QPushButton(txt); b.setObjectName("pat_" + key); b.setToolTip(tip); b.clicked.connect(lambda _=False, m=key: self.pattern(m)); gl.addWidget(b, 0, k)
        gl.addWidget(QLabel("개수"), 1, 0)
        self.pn = QSpinBox(); self.pn.setRange(2, 500); self.pn.setValue(4); self.pn.setObjectName("pat_n"); gl.addWidget(self.pn, 1, 1)
        gl.addWidget(QLabel("간격 · 각"), 1, 2)
        self.pstep = QDoubleSpinBox(); self.pstep.setRange(-10000, 10000); self.pstep.setValue(0.0); self.pstep.setObjectName("pat_step"); gl.addWidget(self.pstep, 1, 3)
        gl.addWidget(QLabel("방향 · 축"), 2, 0)
        self.pax = QComboBox(); self.pax.addItems(["X", "Y", "Z"]); self.pax.setObjectName("pat_axis"); gl.addWidget(self.pax, 2, 1)
        self.axbtn = QPushButton("축 고르기"); self.axbtn.setObjectName("pat_pickaxis"); self.axbtn.setCheckable(True)
        self.axbtn.setToolTip("원형 패턴 축 — 원통 면이나 곧은 모서리를 고르고 누르세요(다시 누르면 풀림, 안 고르면 구속 상대 가운데 Z)")
        self.axbtn.clicked.connect(lambda _=False: self.pick_axis()); gl.addWidget(self.axbtn, 3, 0)
        self.axlbl = QLabel("축: Z(구속 상대 가운데)"); self.axlbl.setObjectName("pat_axis_label"); gl.addWidget(self.axlbl, 3, 1, 1, 3)
        gl.addWidget(QLabel("뒤집기"), 4, 0)
        self.pflip = QComboBox(); self.pflip.setObjectName("pat_flip")
        for key, txt in FLIPS:
            self.pflip.addItem(txt, key)
        self.pflip.setToolTip("대칭: 자리만 옮길지, 모양까지 뒤집은 새 부품(품번 -L · -R)을 만들지"); gl.addWidget(self.pflip, 4, 1, 1, 3)
        self.pat_axis_ref = None
        self.sbtn = QPushButton("단면"); self.sbtn.setObjectName("section"); self.sbtn.setCheckable(True)
        self.sbtn.setToolTip("조립 전체를 평면 하나로 자릅니다 — 자른 면은 부품마다 색, 겹친 곳은 빨강. 화살표를 끌어 옮기세요")
        self.sbtn.clicked.connect(lambda _=False: self.section()); gl.addWidget(self.sbtn, 2, 2)
        self.sax = QComboBox(); self.sax.addItems(["X", "Y", "Z"]); self.sax.setCurrentText("Y"); self.sax.setObjectName("section_axis")
        self.sax.setToolTip("자르는 평면에 수직인 축"); self.sax.currentTextChanged.connect(lambda _t: self.section(True) if self.sec_on else None)
        gl.addWidget(self.sax, 2, 3)
        lay.addWidget(g)
        g = QGroupBox("간섭 · BOM"); vl = QVBoxLayout(g); hl = QHBoxLayout()
        b = QPushButton("전체 간섭"); b.setObjectName("interf_all"); b.clicked.connect(self.check_all); hl.addWidget(b)
        b = QPushButton("빨강 지우기"); b.setObjectName("interf_clear"); b.clicked.connect(self.clear_red); hl.addWidget(b)
        b = QPushButton("BOM 창"); b.setObjectName("bom"); b.clicked.connect(self.open_bom); hl.addWidget(b)
        vl.addLayout(hl)
        self.lst = QListWidget(); self.lst.setObjectName("hits"); vl.addWidget(self.lst)
        lay.addWidget(g, 1)
        self.filter = _DragFilter(self); app.vtkw.installEventFilter(self.filter); app.vtkw.setAcceptDrops(True)

    # ───────── 도움 ─────────
    def _say(self, s):
        self.hint.setText(s); self.app.statusBar().showMessage(s)

    def _raw(self, pi):
        return self.app.built[pi][0]

    def _rebuild(self):
        self.app.rebuild_all()

    # ───────── 부품 넣기 ─────────
    def _right_of(self):
        xs = [PF.wbb(p, b[0]).xmax for p, b in zip(self.app.doc["parts"], self.app.built) if b[0] is not None and not p.get("hidden")]
        return (max(xs) + 20.0) if xs else 0.0

    def insert_parts(self, parts, params=()):
        """부품 목록을 조립에 넣는다(이름이 겹치면 뒤에 번호). 넣은 부품 번호들."""
        a = self.app; a.push_undo(); x0 = self._right_of(); names = {p["name"] for p in a.doc["parts"]}
        have = {r["name"] for r in a.doc.get("params", [])}
        a.doc.setdefault("params", []).extend(copy.deepcopy(r) for r in params if r["name"] not in have)
        out = []
        for p in parts:
            p = copy.deepcopy(p); nm, k = p["name"], 2
            while p["name"] in names:
                p["name"] = f"{nm}.{k}"; k += 1
            names.add(p["name"]); p["placement"] = {**p.get("placement", {}), "x": x0 + float(p.get("placement", {}).get("x", 0.0))}
            a.doc["parts"].append(p); out.append(len(a.doc["parts"]) - 1)
        self._rebuild(); self._say(f"부품 {len(out)}개를 넣었습니다 — 구속 단추로 자리를 잡으세요")
        return out

    def insert_hutia(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "부품 넣기", "", "휴티아 (*.hutia)")
        if not path:
            return []
        d = M.load(path); base = os.path.dirname(path)
        for p in d["parts"]:
            for f in p["features"]:
                if f["type"] == "step" and not os.path.isabs(f["params"].get("path", "")):
                    f["params"]["path"] = os.path.join(base, f["params"]["path"])
        return self.insert_parts(d["parts"], d.get("params", []))

    def insert_step(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "STEP 넣기", "", "STEP (*.step *.stp)")
        if not path:
            return []
        p = M.new_part(os.path.splitext(os.path.basename(path))[0])
        p["features"].append({"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": path}, "op": "union", "suppressed": False})
        return self.insert_parts([p])

    def insert_new(self):
        """[새 부품] — 고른 평평한 면이 있으면 바로, 없으면 면을 누를 때까지 기다린다(다시 누르면 취소)."""
        a = self.app
        faces = [q for q in a.sel_items if q[1] == "face"]
        if faces:
            return self.new_in_context(faces[-1][0], faces[-1][2])
        self.ctx_wait = not self.ctx_wait
        self._say("조립 안 새 부품: 참조할 옆 부품의 평평한 면을 누르세요" if self.ctx_wait else "새 부품을 취소했습니다")
        if self.ctx_wait and a.pick_mode != "face":
            a.set_pick("face")
        return None

    def _ref_id(self):
        have = {r["name"] for r in self.app.doc.get("params", [])} | {L["id"] for p in self.app.doc["parts"] for L in p.get("ctx") or []}
        k = 1
        while f"ref{k}" in have or f"ref{k}_cx" in have:
            k += 1
        return f"ref{k}"

    def new_in_context(self, src_pi, fidx, sketch=True):
        """옆 부품 src_pi 의 fidx 번 면을 참조하는 새 부품 — 그 면을 따르는 기준면을 만들고 부품 설계 탭에서 스케치를 연다."""
        a = self.app; self.ctx_wait = False
        src = a.doc["parts"][src_pi]; f = M.placed(src, self._raw(src_pi)).val().Faces()[fidx]
        if f.geomType() != "PLANE":
            self._say(f"평평한 면을 골라 주세요(지금은 {f.geomType()})"); return None
        n = f.normalAt(f.Center()); nv = (n.x, n.y, n.z); ax = max(range(3), key=lambda k: abs(nv[k]))
        oblique = abs(nv[ax]) < 0.999
        base, key = {2: ("XY", "cz"), 1: ("XZ", "cy"), 0: ("YZ", "cx")}[ax]
        zd = M.BASE_PLANES[base][2][ax]                     # 기본 평면 법선의 그 축 성분(±1)
        a.push_undo()
        names = {p["name"] for p in a.doc["parts"]}; k = len(a.doc["parts"]) + 1
        while f"부품.{k}" in names:
            k += 1
        p = C.new_in_context(a.doc, f"부품.{k}"); pi = len(a.doc["parts"]) - 1
        lid = self._ref_id(); C.link_face(a.doc, a.built, p, lid, src["name"], fidx)
        if oblique:   # 면 가운데 · 법선으로(옆 부품이 돌면 같이 돈다)
            d = M.new_feature(p, "datum", base=base, offset=0.0, angle=0.0,
                              o=[f"={lid}_c{q}" for q in "xyz"], n=[f"={lid}_n{q}" for q in "xyz"])
        else:
            d = M.new_feature(p, "datum", base=base, offset=f"={'-' if zd < 0 else ''}{lid}_{key}", angle=180.0 if nv[ax] * zd < 0 else 0.0)
        d["name"] = f"{src['name']} 면 참조({lid})"
        self.ctx_part = pi; a.cur_part = pi
        a.rebuild_all()
        a.cur_part = pi; a.sel_feature = (pi, d["id"])
        keys = getattr(a, "wb_keys", [])
        if "wb_part" in keys:
            a.tabs.setCurrentIndex(keys.index("wb_part"))
        self._show_back()
        self._say(f"{p['name']}: {src['name']} 면을 참조한 기준면에 스케치합니다 — 다 되면 [조립으로 돌아가기]")
        if sketch:
            a._start_sketch(d["id"])
        return pi

    def _show_back(self):
        self._drop_back()
        bar = QWidget(); hl = QHBoxLayout(bar); hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(QLabel(f"<b>조립 안 설계:</b> {self.app.doc['parts'][self.ctx_part]['name']}"))
        b = QPushButton("조립으로 돌아가기"); b.setObjectName("ctx_back"); b.clicked.connect(lambda _=False: self.back_to_asm()); hl.addWidget(b)
        self._back_bar = bar; self.app.statusBar().insertPermanentWidget(0, bar)

    def _drop_back(self):
        if self._back_bar is not None:
            self.app.statusBar().removeWidget(self._back_bar); self._back_bar.deleteLater(); self._back_bar = None

    def back_to_asm(self):
        """조립 안 설계를 마치고 조립 탭으로 — 새 부품 간섭을 바로 잰다."""
        a = self.app; pi, self.ctx_part = self.ctx_part, None; self._drop_back()
        if pi is None:
            return None
        keys = getattr(a, "wb_keys", [])
        if "wb_asm" in keys and a.tabs.currentIndex() != keys.index("wb_asm"):
            a.tabs.setCurrentIndex(keys.index("wb_asm"))
        self._raise()
        if pi < len(a.doc["parts"]):
            a.cur_part = pi
            if self._raw(pi) is not None:
                self._after(pi, f"{a.doc['parts'][pi]['name']} 조립 안 설계 끝")
            else:
                self._say(f"{a.doc['parts'][pi]['name']} 은 아직 모양이 없습니다(스케치 → 돌출)")
        return pi

    def ctx_background(self, pi, fid, bg):
        """스케치 바탕에 옆 부품(참조한 부품)의 모서리 중 그 평면 위에 놓인 것을 더한다."""
        a = self.app; part = a.doc["parts"][pi]
        srcs = {L["src"] for L in part.get("ctx") or []}
        f = next((g for g in part["features"] if g["id"] == fid), None)
        if not srcs or f is None:
            return bg
        try:
            plane = M.get_plane(f["params"]["plane"], part.get("_ctx") or {"planes": {}}, None)
        except Exception:
            return bg
        out = list(bg)
        for j, q in enumerate(a.doc["parts"]):
            if q["name"] not in srcs or self._raw(j) is None:
                continue
            for e in M.placed(q, self._raw(j)).val().Edges():
                pts = [plane.toLocalCoords(e.positionAt(k / 12)) for k in range(13)]
                if all(abs(p.z) < 1e-3 for p in pts):
                    out += [(pts[k].x, pts[k].y, pts[k + 1].x, pts[k + 1].y) for k in range(12)]
        return out

    # ───────── 구속 ─────────
    def start_mate(self, m):
        for k, b in self.btn.items():
            b.setChecked(k == m and self.mode != m)
        self.mode = None if self.mode == m else m; self.picks = []
        if self.mode == "angle":
            self._say("각도: 기준 부품의 면 → 움직일 부품의 면을 누르세요(어느 면이든 됩니다)")
        elif self.mode:
            self._say(f"{dict((k, t) for k, t, _ in MATES)[m]}: 기준 부품의 면을 누르세요")
        else:
            self._say("구속을 취소했습니다")

    def on_pick(self):
        a = self.app
        if self.ctx_wait and a.sel_items and a.sel_items[-1][1] == "face":
            pi, _, idx = a.sel_items[-1]; QTimer.singleShot(0, lambda: self.new_in_context(pi, idx)); return
        if self.compass_on and a.sel_items:
            self.show_compass(a.sel_items[-1][0])
        if not self.mode or not a.sel_items:
            return
        pi, kind, idx = a.sel_items[-1]
        if kind != "face":
            self._say("면을 눌러 주세요(면 고르기 모드)"); return
        if self.picks and self.picks[0][0] == pi:
            self.picks = [(pi, idx)]; self._say("같은 부품입니다 — 기준 면을 바꿨습니다. 움직일 부품의 면을 누르세요"); return
        self.picks.append((pi, idx))
        if len(self.picks) == 1:
            self._say(f"기준: {a.doc['parts'][pi]['name']} 면 {idx + 1} — 움직일 부품의 면을 누르세요")
            return
        QTimer.singleShot(0, self.apply_mate)

    def apply_mate(self):
        """고른 두 면(기준, 움직일)으로 구속을 걸고 간섭을 바로 잰다."""
        a = self.app; (b, fb), (m, fm) = self.picks[:2]; mode = self.mode; self.picks = []
        tb, nb = _face_info(M.placed(a.doc["parts"][b], self._raw(b)), fb)
        tm, nm = _face_info(M.placed(a.doc["parts"][m], self._raw(m)), fm)
        kw = {"base_ref": M.face_ref(self._raw(b), fb), "move_ref": M.face_ref(self._raw(m), fm)}
        v = float(self.val.value())
        if mode == "angle":
            kind, kw = "angle", {"angle": v}
        elif tb == "CYLINDER" and tm == "CYLINDER" and mode == "coin":
            kind = "coaxial"
        elif nb is None or nm is None:
            self._say("일치 · 접촉 · 거리는 평면 둘(일치는 원통 둘도)을 골라야 합니다 — 다시 고르세요"); return None
        else:
            facing = nb.dot(nm) < 0
            if mode == "contact" and not facing:
                self._say("접촉은 두 면이 마주 봐야 합니다 — 같은 쪽을 보면 일치를 쓰세요"); return None
            kind = "contact" if facing else "flush"
            kw["gap"] = v if mode == "dist" else 0.0
        if kind in ("coaxial", "flush", "contact"):
            kw["orient"] = True   # 축 · 법선이 어긋나 있으면 움직일 부품을 돌려 맞춘다(세 축 자리)
        bn, mn = a.doc["parts"][b]["name"], a.doc["parts"][m]["name"]
        a.push_undo()
        try:
            r = C.mate_checked(a.doc, a.built, kind, bn, mn, env=a.env, strict=self.strict.isChecked(), **kw)
        except Exception as e:
            a.undo_stack.pop(); self._say(f"구속을 못 걸었습니다: {e}"); return None
        for bt in self.btn.values():
            bt.setChecked(False)
        self.mode = None
        self._after(m, f"{A.MATE_TYPES.get(kind, kind)} {bn} ← {mn}" + (" · 겹쳐서 취소함" if r["undone"] else "")
                    + (f" · 오류 {list(r['errors'].values())[0]}" if r["errors"] else ""))
        return r

    def _after(self, moved, what):
        """다시 그리고, 움직인 부품과 겹친 부품을 빨갛게 · 목록에."""
        a = self.app; names = [p["name"] for p in a.doc["parts"]]
        self._explode_reset()
        self._rebuild()
        hits = C._hits(a.doc, a.built, moved, 0.3)
        self.hits = [(names[moved], h) for h in hits]
        over = [h for h in hits if h["kind"] == "겹침"]
        self.red = ({moved} | {names.index(h["with"]) for h in over}) if over else set()
        self._list(); self.paint()
        self._say(what + (f" — 겹침 {len(over)}곳(빨강)" if over else " — 겹침 없음"))
        self.changed.emit()

    def _list(self):
        self.lst.clear()
        for a_, h in self.hits:
            if h.get("note"):   # 7차: 면 많은 짝은 삼각망 값(깊이 약 x mm 등)
                it = QListWidgetItem(f"{a_} ↔ {h['with']}: {h['kind']} — {h['note']}")
            else:
                it = QListWidgetItem(f"{a_} ↔ {h['with']}: {h['kind']}" + (f" {h['vol']:.2f} mm³" if h["kind"] == "겹침" else f" 틈 {h['gap']}"))
            if h["kind"] == "겹침":
                it.setForeground(Qt.red)
            self.lst.addItem(it)

    def paint(self):
        """빨강 부품 · 나침반을 화면에(앱이 다시 그린 뒤에도 불린다)."""
        a = self.app
        for act, info in a.pick_index.items():
            if info[1] == "face" and info[0] in self.red:
                act.GetProperty().SetColor(*RED)
        if self.compass_on and self.compass_part is not None:
            self._draw_compass()
        if self.exp_T > 0:
            self._apply_explode(self.exp_T)
        if self.sec_on and self.sec is not None:
            self._sec_draw()
        a.rw.Render()

    def check_all(self):
        a = self.app; names = [p["name"] for p in a.doc["parts"]]
        self.refine_stop()
        rows = X.clearance(a.doc, a.built, min_gap=0.3)
        self._show_rows(rows)
        self._say(self._sum_text(rows))
        self.refine_start(rows, 0.3)   # 8차: 얕은 겹침일 수 있는 짝은 뒤에서 정밀하게
        return rows

    def _show_rows(self, rows):
        names = [p["name"] for p in self.app.doc["parts"]]
        self.hits = [(r["a"], {"with": r["b"], "kind": r["kind"], "gap": r["gap"], "vol": r["vol"], "note": r.get("note")}) for r in rows]
        self.red = {names.index(n) for r in rows if r["kind"] == "겹침" for n in (r["a"], r["b"])}
        self._list(); self.app.refresh_view()
        self._rows_hits = self.hits   # 그사이 다른 점검(부품 옮김 등)이 목록을 바꿨으면 뒤 결과로 덮지 않는다

    @staticmethod
    def _sum_text(rows):
        return f"전체 간섭: 겹침 {sum(r['kind'] == '겹침' for r in rows)}짝 · 틈 부족 {sum(r['kind'] == '틈 부족' for r in rows)} · 맞닿음 {sum(r['kind'] == '맞닿음' for r in rows)}"

    # ───────── 8차: 얕은 겹침 뒤에서 정밀 확인(자식 프로세스 — 화면 안 멈춤) ─────────
    def refine_start(self, rows, min_gap):
        import hutia_asm_refine as RF
        from PySide6.QtCore import QProcess, QProcessEnvironment
        a = self.app
        self.refine_rows, self.refine_done = rows, 0
        self.refine_jobs = RF.jobs(a.doc, a.built, rows, min_gap)
        if not self.refine_jobs:
            return None
        for jb in self.refine_jobs:   # 목록에 「정밀 확인 중」 표시
            for r in rows:
                if (r["a"], r["b"]) == (jb["a"], jb["b"]):
                    r["note"] = (r.get("note") or "") + " · 정밀 확인 중"
        self._show_rows(rows)
        self._refine_job = RF.write_jobs(a.doc, a.built, self.refine_jobs, min_gap)
        prog, args = RF.command(self._refine_job)
        p = QProcess(self); self.refine_proc, self._refine_buf = p, b""
        if not getattr(self, "_refine_quit_hooked", False):   # 앱을 닫으면 자식도 끈다
            from PySide6.QtCore import QCoreApplication
            QCoreApplication.instance().aboutToQuit.connect(self.refine_stop); self._refine_quit_hooked = True
        p.setProcessChannelMode(QProcess.SeparateChannels)
        env = QProcessEnvironment.systemEnvironment(); env.insert("PYTHONIOENCODING", "utf-8"); p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(lambda pp=p: self._refine_read(pp))
        p.finished.connect(lambda *_, pp=p: self._refine_end(pp))
        p.start(prog, args)
        self._say(self._sum_text(rows) + f" · 얕은 겹침 정밀 확인 0/{len(self.refine_jobs)}")
        return p

    def _refine_read(self, p):
        import json
        import hutia_asm_ext as X
        if p is not getattr(self, "refine_proc", None):
            return
        try:
            self._refine_buf += bytes(p.readAllStandardOutput())
        except RuntimeError:   # 앱을 닫으며 프로세스가 먼저 지워짐
            return
        *lines, self._refine_buf = self._refine_buf.split(b"\n")
        rows = self.refine_rows
        for ln in lines:
            try:
                got = json.loads(ln.decode("utf-8", "replace"))
            except Exception:
                continue
            jb = self.refine_jobs[got.pop("k")]; got.pop("s", None)
            self.refine_done += 1
            for r in rows:
                if (r["a"], r["b"]) == (jb["a"], jb["b"]):
                    if "error" in got:   # 못 잰 짝은 삼각망 값 그대로
                        r["note"] = (r.get("note") or "").replace(" · 정밀 확인 중", " · 정밀 확인 못 함")
                    else:
                        r.clear(); r.update({"a": jb["a"], "b": jb["b"], **got})
                        X._PAIR_MEM[jb["key"]] = got
                        if jb["dk"]:
                            X._disk_put(jb["dk"], got)
        rank = {"겹침": 0, "틈 부족": 1, "맞닿음": 2}
        if self.hits is not getattr(self, "_rows_hits", None):
            return   # 목록은 다른 점검 것 — 캐시에만 넣었다
        rows.sort(key=lambda r: (rank.get(r["kind"], 3), r["gap"] if r["gap"] is not None else 9e9, -r["vol"]))
        self._show_rows(rows)
        n = len(self.refine_jobs)
        self._say(self._sum_text(rows) + (f" · 얕은 겹침 정밀 확인 {self.refine_done}/{n}" if self.refine_done < n else " · 정밀 확인 끝"))

    def _refine_end(self, p):
        if p is not getattr(self, "refine_proc", None):
            return
        self._refine_read(p)
        try:
            self.refine_err = bytes(p.readAllStandardError()).decode("utf-8", "replace")[-3000:]
        except RuntimeError:
            return
        n = len(self.refine_jobs)
        if self.refine_done < n:   # 자식이 중간에 끝남 — 남은 짝은 삼각망 값 그대로
            for r in self.refine_rows:
                if " · 정밀 확인 중" in (r.get("note") or ""):
                    r["note"] = r["note"].replace(" · 정밀 확인 중", " · 정밀 확인 못 함")
            self._show_rows(self.refine_rows)
            self._say(self._sum_text(self.refine_rows) + f" · 정밀 확인 {self.refine_done}/{n}에서 멈춤")
        self.refine_proc = None
        if self.refine_done >= n:
            __import__("shutil").rmtree(os.path.dirname(self._refine_job), ignore_errors=True)

    def refine_stop(self):
        p = getattr(self, "refine_proc", None); self.refine_proc = None
        if p is not None:   # 끊기 전에 신호를 떼어 지워진 프로세스를 읽지 않게
            try:
                p.readyReadStandardOutput.disconnect(); p.finished.disconnect()
            except Exception:
                pass
            p.kill(); p.waitForFinished(2000); p.deleteLater()

    def refine_wait(self, ms=600000):
        """시험용: 뒤 정밀 확인이 끝날 때까지 화면을 돌리며 기다린다(끝나면 True)."""
        from PySide6.QtCore import QCoreApplication, QElapsedTimer
        t = QElapsedTimer(); t.start()
        while getattr(self, "refine_proc", None) is not None and t.elapsed() < ms:
            QCoreApplication.processEvents(); time.sleep(0.02)
        return getattr(self, "refine_proc", None) is None

    def clear_red(self):
        self.red, self.hits = set(), []; self.lst.clear(); self.app.refresh_view()

    # ───────── 구속 목록 · 고정 · 고치기 · 지우기 ─────────
    def fill_mates(self):
        a = self.app; cur = self.mlist.currentRow(); self.mlist.clear()
        errs = getattr(a, "mate_errs", {}) or {}
        for k, m in enumerate(a.doc.get("mates", [])):
            try:
                txt = A.describe(m)
            except Exception:
                txt = f"{m['type']}: {m.get('base')} ← {m.get('move')}"
            it = QListWidgetItem(f"{k + 1}. {txt}")
            if k in errs:
                it.setForeground(Qt.red); it.setToolTip("오류: " + str(errs[k]))
            self.mlist.addItem(it)
        if 0 <= cur < self.mlist.count():
            self.mlist.setCurrentRow(cur)

    def _sel_part(self):
        a = self.app
        if a.sel_items:
            return a.sel_items[-1][0]
        return self.compass_part if self.compass_part is not None else a.cur_part

    def fix_part(self, pi=None):
        """고른 부품을 고정(고정 구속) — 구속을 풀 때 움직이지 않는 기준."""
        a = self.app; pi = self._sel_part() if pi is None else pi; nm = a.doc["parts"][pi]["name"]
        if any(m["type"] == "fix" and m["move"] == nm for m in a.doc.get("mates", [])):
            self._say(f"{nm} 은 이미 고정입니다"); return None
        a.push_undo(); m = A.add(a.doc, "fix", None, nm); self._rebuild(); self.fill_mates(); self._say(f"{nm} 고정")
        return m

    def unfix_part(self, pi=None):
        a = self.app; pi = self._sel_part() if pi is None else pi; nm = a.doc["parts"][pi]["name"]
        ks = [k for k, m in enumerate(a.doc.get("mates", [])) if m["type"] == "fix" and m["move"] == nm]
        if not ks:
            self._say(f"{nm} 은 고정이 아닙니다"); return 0
        a.push_undo(); a.doc["mates"] = [m for k, m in enumerate(a.doc["mates"]) if k not in ks]; self._rebuild(); self.fill_mates()
        self._say(f"{nm} 고정 풀기"); return len(ks)

    def edit_mate(self, k=None, value=None):
        """고른 구속의 값(거리 gap · 각도 angle)을 값 칸으로 바꾸고 다시 맞춘다 — 간섭도 바로."""
        a = self.app; k = self.mlist.currentRow() if k is None else k
        ms = a.doc.get("mates", [])
        if not 0 <= k < len(ms):
            self._say("고칠 구속을 목록에서 고르세요"); return None
        m = ms[k]; v = float(self.val.value()) if value is None else value
        if m["type"] == "fix":
            self._say("고정에는 값이 없습니다"); return None
        a.push_undo()
        m["angle" if m["type"] == "angle" else "gap"] = v
        mv = A._idx(a.doc, m["move"])
        self._after(mv, f"{k + 1}번 구속 값 {v:g} 로"); self.mlist.setCurrentRow(k)
        return m

    def delete_mate(self, k=None):
        a = self.app; k = self.mlist.currentRow() if k is None else k
        ms = a.doc.get("mates", [])
        if not 0 <= k < len(ms):
            self._say("지울 구속을 목록에서 고르세요"); return None
        a.push_undo(); m = ms.pop(k); self._rebuild(); self.fill_mates()
        self._say(f"{k + 1}번 구속 지움 — {m['type']} {m.get('base') or ''} ← {m['move']}"); return m

    def tree_pick(self, item, _col=0):
        """트리 「조립 구속」 줄을 두 번 누르면 이 목록에서 골라 앞으로."""
        d = item.data(0, Qt.UserRole)
        if d and d[0] == "mate":
            self.mlist.setCurrentRow(d[2]); self._raise(); self._say(f"{d[2] + 1}번 구속 — 값 칸을 바꾸고 [값 고치기] 또는 [지우기]")

    def _raise(self):
        dk = getattr(self.app, "dock_asm", None)
        if dk is not None:
            dk.show(); dk.raise_()

    # ───────── 옮기기 · 나침반 ─────────
    def nudge(self, ax, sg):
        a = self.app; pi = self.compass_part if self.compass_part is not None else a.cur_part
        a.push_undo(); a.doc["parts"][pi]["placement"][ax.lower()] += sg * float(self.snap.value() or 1.0)
        self._after(pi, f"{a.doc['parts'][pi]['name']} {ax} {'+' if sg > 0 else '−'}{self.snap.value():g} mm")

    def toggle_compass(self, on=None):
        self.compass_on = bool(self.cbtn.isChecked() if on is None else on); self.cbtn.setChecked(self.compass_on)
        if not self.compass_on:
            self._drop_compass(); self.app.rw.Render(); self._say("나침반 끔")
        else:
            self.show_compass(self.app.cur_part)

    def show_compass(self, pi):
        self.compass_part = pi; self._draw_compass(); self.app.rw.Render()
        self._say(f"나침반: {self.app.doc['parts'][pi]['name']} — 화살표를 끌어 옮기세요")

    def _drop_compass(self):
        for act in self.compass_actors:
            self.app.ren.RemoveActor(act)
        self.compass_actors = {}

    def _center_len(self, pi):
        bb = PF.wbb(self.app.doc["parts"][pi], self._raw(pi))
        return (bb.center.x, bb.center.y, bb.center.z), max(bb.DiagonalLength * 0.6, 10.0)

    def _draw_compass(self):
        self._drop_compass()
        pi = self.compass_part
        if pi is None or pi >= len(self.app.built) or self._raw(pi) is None:
            return
        c, L = self._center_len(pi)
        for ax, (d, col) in AXES.items():
            act = _arrow(c, ax, L, col); self.app.ren.AddActor(act); self.compass_actors[act] = ax
        for key, (ax, _e1, _e2) in RINGS.items():   # 회전 고리(끌면 그 축 둘레로 돎)
            act = _ring(c, ax, L * 0.7, AXES[ax][1]); self.app.ren.AddActor(act); self.compass_actors[act] = key

    def _disp(self, p):
        r = self.app.ren; r.SetWorldPoint(p[0], p[1], p[2], 1.0); r.WorldToDisplay(); return r.GetDisplayPoint()[:2]

    def tip(self, ax):
        """화살표 끝 근처(80%)의 화면 점 — 시험 · 도움말용."""
        c, L = self._center_len(self.compass_part); d = AXES[ax][0]
        return self._disp((c[0] + d[0] * L * 0.8, c[1] + d[1] * L * 0.8, c[2] + d[2] * L * 0.8))

    def ring_point(self, key, deg):
        """고리 위 deg 도 자리의 화면 점 — 시험 · 도움말용."""
        c, L = self._center_len(self.compass_part); _ax, e1, e2 = RINGS[key]; a = math.radians(deg); R = L * 0.7
        return self._disp(tuple(c[i] + R * (math.cos(a) * e1[i] + math.sin(a) * e2[i]) for i in range(3)))

    def _ring_angle(self, x, y):
        """화면 점(x, y)의 시선이 고리 평면과 만나는 곳의 고리 각(도). 평면을 옆으로 보면 None."""
        import numpy as np
        r = self.app.ren; g = self._drag; _ax, e1, e2 = RINGS[g["ring"]]; e1, e2 = np.array(e1, float), np.array(e2, float)
        d = np.cross(e1, e2); c = np.array(g["c"], float); ends = []
        for z in (0.0, 1.0):
            r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint(); ends.append(np.array(w_[:3]) / (w_[3] or 1.0))
        o, u = ends[0], ends[1] - ends[0]; den = u.dot(d)
        if abs(den) < 1e-9:
            return None
        h = o + u * ((c - o).dot(d) / den) - c
        return math.degrees(math.atan2(h.dot(e2), h.dot(e1)))

    def press_at(self, x, y):
        """화면 점(디스플레이)에서 화살표를 누름 — 맞으면 끌기 시작."""
        a = self.app
        if self.sec_on and self.sec_actors:
            pk = vtk.vtkPropPicker(); pk.PickFromListOn()
            for act, ax in self.sec_actors.items():
                if ax:
                    pk.AddPickList(act)
            if pk.Pick(x, y, 0, a.ren) and self.sec_actors.get(pk.GetActor()):
                self._drag = {"ax": self.sec["ax"], "c": tuple(self.sec["o"]), "d": 0.0, "sec": True}
                self._drag["t0"] = self._axis_t(x, y); self._drop_caps(); return True
        if not self.compass_on or not self.compass_actors:
            return False
        pk = vtk.vtkPropPicker(); pk.PickFromListOn()
        for act in self.compass_actors:
            pk.AddPickList(act)
        if not pk.Pick(x, y, 0, a.ren):
            return False
        ax = self.compass_actors.get(pk.GetActor())
        if ax is None:
            return False
        c, L = self._center_len(self.compass_part)
        if ax in RINGS:   # 회전 고리
            self._drag = {"ring": ax, "c": c, "d": 0.0, "raw": 0.0}
            a0 = self._ring_angle(x, y)
            if a0 is None:
                self._drag = None; return False
            self._drag["a0"] = self._drag["prev"] = a0
            return True
        self._drag = {"ax": ax, "c": c, "d": 0.0}
        self._drag["t0"] = self._axis_t(x, y)
        return True

    def _axis_t(self, x, y):
        """화면 점(x, y)을 지나는 시선과 끄는 축(부품 가운데 지남)이 가장 가까운 곳의 축 위치(mm) — 마우스를 그대로 따라간다."""
        import numpy as np
        r = self.app.ren; g = self._drag; d = np.array(AXES[g["ax"]][0], float); c = np.array(g["c"], float)
        ends = []
        for z in (0.0, 1.0):
            r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint(); ends.append(np.array(w_[:3]) / (w_[3] or 1.0))
        o, u = ends[0], ends[1] - ends[0]; u = u / (np.linalg.norm(u) or 1.0)
        w0 = c - o; b = d.dot(u); den = 1 - b * b
        if den < 1e-9:  # 축을 정면으로 보면 못 끈다
            return 0.0
        return float((b * u.dot(w0) - d.dot(w0)) / den)

    def _drag_start(self, pos):
        a = self.app; s = a.vtkw.devicePixelRatioF()
        return self.press_at(int(round(pos.x() * s)), int(round((a.vtkw.height() - pos.y() - 1) * s)))

    def drag_to(self, x, y):
        """끌기 중 화면 점(x, y 디스플레이)까지 — 축 방향 이동(mm, 한 칸 맞춤)을 돌려준다. 부품 그림만 옮긴다."""
        g = self._drag; a = self.app
        if g.get("ring"):   # 회전: 이전 각에서 이어(±180 넘김) 누적, 각 칸 맞춤 — 부품 그림만 돌린다
            an = self._ring_angle(x, y)
            if an is None:
                return g["d"]
            dd = (an - g["prev"] + 180.0) % 360.0 - 180.0; g["prev"] = an; g["raw"] += dd
            st = float(self.asnap.value() or 0); t = round(g["raw"] / st) * st if st > 0 else g["raw"]
            g["d"] = t; ax = RINGS[g["ring"]][0]
            tf = _rot_tf(M.axis_matrix(AXES[ax][0], t), g["c"])
            for act, info in a.pick_index.items():
                if info[0] == self.compass_part:
                    act.SetUserTransform(tf)
            a.rw.Render(); self._say(f"{ax} 둘레 {t:+g}°")
            return t
        t = self._axis_t(x, y) - g["t0"]
        st = float(self.snap.value() or 0)
        if st > 0:
            t = round(t / st) * st
        g["d"] = t; d = AXES[g["ax"]][0]
        if g.get("sec"):   # 단면 평면: 자르기만 따라오고 자른 면은 놓을 때
            self._sec_clip(t)
            for act in self.sec_actors:
                act.SetPosition(d[0] * t, d[1] * t, d[2] * t)
            a.rw.Render(); self._say(f"단면 {g['ax']} {g['c']['XYZ'.index(g['ax'])] + t:.1f} mm")
            return t
        for act, info in a.pick_index.items():
            if info[0] == self.compass_part:
                act.SetPosition(d[0] * t, d[1] * t, d[2] * t)
        for act in self.compass_actors:
            act.SetPosition(d[0] * t, d[1] * t, d[2] * t)
        a.rw.Render(); self._say(f"{g['ax']} {t:+g} mm")
        return t

    def _drag_move(self, pos):
        a = self.app; s = a.vtkw.devicePixelRatioF()
        self.drag_to(int(round(pos.x() * s)), int(round((a.vtkw.height() - pos.y() - 1) * s)))

    def _drag_end(self):
        g, self._drag = self._drag, None; a = self.app; pi = self.compass_part
        if g is not None and g.get("sec"):
            self.sec["o"]["XYZ".index(g["ax"])] += g["d"]
            for act in self.sec_actors:
                act.SetPosition(0, 0, 0)
            self._sec_draw(force=True); a.rw.Render(); return g["d"]
        if g is None or abs(g["d"]) < 1e-9:
            a.refresh_view(); return 0.0
        if g.get("ring"):
            ax = RINGS[g["ring"]][0]; part = a.doc["parts"][pi]
            a.push_undo(); part["placement"] = M.rigid(part["placement"], M.axis_matrix(AXES[ax][0], g["d"]), about=g["c"])
            held = any(mt["move"] == part["name"] for mt in a.doc.get("mates", []))
            self._after(pi, f"{part['name']} {ax} 둘레 {g['d']:+g}° 돌림" + (" (구속은 다시 맞춰짐)" if held else ""))
            return g["d"]
        a.push_undo(); a.doc["parts"][pi]["placement"][g["ax"].lower()] += g["d"]
        held = any(mt["move"] == a.doc["parts"][pi]["name"] for mt in a.doc.get("mates", []))
        self._after(pi, f"{a.doc['parts'][pi]['name']} {g['ax']} {g['d']:+g} mm 옮김" + (" (구속 방향은 다시 맞춰짐)" if held else ""))
        return g["d"]

    # ───────── 부품 패턴 · 대칭 ─────────
    # 사본은 part["pattern"] = {"src", "kind", "i", …} 를 달고 원본 피처 · 재질 · 품번을 그대로 쓴다(BOM 은 같은 품번이라 수량으로 묶임).
    # 자리는 다시 만들 때마다 원본 자리에서 다시 낸다 — 원본을 옮기거나 구속을 바꾸면 사본이 따라온다. 사본에는 구속을 걸지 않는다.
    def _pat_src(self):
        a = self.app
        pi = a.sel_items[-1][0] if a.sel_items else (self.compass_part if self.compass_part is not None else a.cur_part)
        sp = a.doc["parts"][pi].get("pattern")
        return A._idx(a.doc, sp["src"]) if sp else pi

    def pick_axis(self, item=None):
        """원형 패턴 축을 지금 고른 것(원통 면 · 곧은 모서리)으로. 이미 축이 있으면(다시 누름) 풀림. 축 기록을 돌려준다."""
        a = self.app
        if self.pat_axis_ref is not None and item is None:
            self.pat_axis_ref = None; self.axbtn.setChecked(False); self.axlbl.setText("축: Z(구속 상대 가운데)"); self._say("원형 축 풀림 — Z(구속 상대 가운데)"); return None
        item = item or (a.sel_items[-1] if a.sel_items else None)
        if item is None:
            self.axbtn.setChecked(False); self._say("원통 면이나 곧은 모서리를 먼저 고르세요"); return None
        pi, kind, idx = item[:3]; raw = self._raw(pi); name = a.doc["parts"][pi]["name"]
        if kind == "face" and raw.val().Faces()[idx].geomType() == "CYLINDER":
            ref = {"part": name, "face": M.face_ref(raw, idx)}; what = f"{name} 원통 면 {idx + 1} 축"
        elif kind == "edge" and raw.val().Edges()[idx].geomType() == "LINE":
            ref = {"part": name, "edge": M.edge_ref(raw, idx)}; what = f"{name} 모서리 {idx + 1}"
        else:
            self.axbtn.setChecked(False); self._say("원형 축은 원통 면이나 곧은 모서리만 됩니다"); return None
        self.pat_axis_ref = ref; self.axbtn.setChecked(True); self.axlbl.setText("축: " + what); self._say("원형 패턴 축: " + what)
        return ref

    def _axis_world(self, ref):
        """축 기록 → (점, 단위 방향) 조립 좌표. 그 부품이 움직이면 따라간다."""
        a = self.app; i = A._idx(a.doc, ref["part"]); part = a.doc["parts"][i]; raw = self._raw(i)
        if raw is None:
            raise RuntimeError(f"{ref['part']} 모양이 없습니다")
        if "face" in ref:
            p, d = A._cyl_axis(part, raw, ref["face"])
        else:
            e = M.find_edges(raw, [ref["edge"]])[0]
            p, d = C._to_world(part, e.positionAt(0.5)), C._dir_world(part, e.tangentAt(0.5))
        d = d.normalized()
        return (p.x, p.y, p.z), (d.x, d.y, d.z)

    def _about(self, src):
        """돌림축 · 대칭면이 지나는 부품 — 원본이 구속된 상대(첫 구속의 기준). 없으면 None(원점)."""
        for m in self.app.doc.get("mates", []):
            if m.get("move") == src and m.get("base"):
                return m["base"]
        return None

    def _center(self, name):
        a = self.app
        if not name:
            return (0.0, 0.0, 0.0)
        i = A._idx(a.doc, name)
        c = PF.wbb(a.doc["parts"][i], self._raw(i)).center
        return (c.x, c.y, c.z)

    def _holes(self, src):
        """원본이 동축 구속된 구멍과 같은 지름 · 같은 방향 구멍들의 축 위 점(조립 좌표) — [걸린 구멍, 나머지 …]. 동축이 없으면 None."""
        a = self.app
        m = next((m for m in a.doc.get("mates", []) if m.get("move") == src and m["type"] == "coaxial" and m.get("base_ref")), None)
        if m is None:
            return None
        bi = A._idx(a.doc, m["base"]); base = a.doc["parts"][bi]; raw = self._raw(bi)
        ref = M.find_face(raw, m["base_ref"])
        if ref.geomType() != "CYLINDER":
            return None

        def cyl(f):
            c = f._geomAdaptor().Cylinder(); ax = c.Axis(); d = ax.Direction(); p = ax.Location()
            return c.Radius(), cq.Vector(d.X(), d.Y(), d.Z()), cq.Vector(p.X(), p.Y(), p.Z())
        r0, d0, p0 = cyl(ref); c0 = ref.Center()
        foot = lambda p, d: p + d * ((c0 - p).dot(d))   # 축 위에서 걸린 구멍 가운데 높이의 점
        pts = []
        for f in raw.val().Faces():
            if f.geomType() != "CYLINDER":
                continue
            r, d, p = cyl(f)
            if abs(r - r0) > 1e-3 or abs(abs(d.dot(d0)) - 1) > 1e-6:
                continue
            q = foot(p, d0)
            if all((q - o).Length > 1e-3 for o in pts):
                pts.append(q)
        q0 = foot(p0, d0)
        first = min(pts, key=lambda q: (q - q0).Length)
        rest = sorted((q for q in pts if q is not first), key=lambda q: (round(q.x, 3), round(q.y, 3), round(q.z, 3)))
        return [C._to_world(base, q) for q in [first] + rest]

    def pattern(self, kind, n=None, step=None, axis=None, pi=None, flip=None):
        """원본(고른 부품)을 kind 로 늘어놓는다 — circ: Z 둘레 n 개(각 0 = 360/n) · lin: axis 방향 n 개(간격 0 = 크기+5) ·
        holes: 걸린 구멍과 같은 구멍마다 · mirror: axis 에 수직인 면(구속 상대 가운데 지남)에 대칭 1 개. 넣은 사본 번호들."""
        a = self.app; pi = self._pat_src() if pi is None else pi; src = a.doc["parts"][pi]
        n = int(self.pn.value()) if n is None else int(n); step = float(self.pstep.value()) if step is None else float(step)
        axis = self.pax.currentText() if axis is None else axis
        if self._raw(pi) is None:
            self._say(f"{src['name']} 은 모양이 없습니다"); return []
        spec = {"src": src["name"], "kind": kind}
        if kind == "holes":
            hs = self._holes(src["name"])
            if hs is None:
                self._say("구멍 따라: 원본을 먼저 구멍에 동축(일치 → 원통 둘) 구속하세요"); return []
            count = len(hs) - 1
            if count < 1:
                self._say("같은 지름 · 방향의 다른 구멍이 없습니다"); return []
        elif kind == "circ":
            count = n - 1; spec.update(ang=step if abs(step) > 1e-9 else 360.0 / n, about=self._about(src["name"]))
            if self.pat_axis_ref is not None:   # 고른 원통 축 · 모서리 둘레
                spec["axis_ref"] = copy.deepcopy(self.pat_axis_ref)
        elif kind == "lin":
            bb = PF.wbb(src, self._raw(pi))
            size = {"X": bb.xlen, "Y": bb.ylen, "Z": bb.zlen}[axis]
            count = n - 1; spec.update(dir=axis, step=step if abs(step) > 1e-9 else size + 5.0)
        elif kind == "mirror":
            count = 1; spec.update(axis=axis, about=self._about(src["name"]))
            fl = self.pflip.currentData() if flip is None else flip
            if fl:
                spec["flip"] = fl
        else:
            raise ValueError(kind)
        if count < 1:
            self._say("개수를 2 이상으로 하세요"); return []
        import hutia_plm as P
        a.push_undo(); P.ensure(a.doc)
        names = {p["name"] for p in a.doc["parts"]}; out = []
        for k in range(1, count + 1):
            c = copy.deepcopy({k_: v for k_, v in src.items() if not k_.startswith("_") and k_ not in ("ctx", "pattern")})
            j = k + 1
            while f"{src['name']}.{j}" in names:
                j += 1
            c["name"] = f"{src['name']}.{j}"; names.add(c["name"]); c["pattern"] = dict(spec, i=k)
            if spec.get("flip"):   # 뒤집은 새 부품: 이름 · 품번 -L/-R, 피처 끝에 몸 대칭(원본 안 남김)
                nm = f"{src['name']}-{spec['flip']}"; j = 2
                while nm in names:
                    nm = f"{src['name']}-{spec['flip']}.{j}"; j += 1
                names.discard(c["name"]); c["name"] = nm; names.add(nm)
                c["features"] = c.get("features", []) + [copy.deepcopy(FLIP_FEAT)]
                pn = (src.get("plm") or {}).get("pn")
                if pn:
                    c.setdefault("plm", {})["pn"] = f"{pn}-{spec['flip']}"
            a.doc["parts"].append(c); out.append(len(a.doc["parts"]) - 1)
        self.pattern_apply()
        if spec.get("flip"):
            self._after(pi, f"대칭(뒤집은 새 부품): {src['name']} → {a.doc['parts'][out[0]]['name']}"); return out
        self._after(pi, f"{PAT_KINDS[kind]} 패턴: {src['name']} + 사본 {count}개 — BOM 수량 {count + 1}")
        return out

    def pattern_sync(self):
        """사본 피처 · 재질을 원본과 같게(다시 만들기 전에). 원본이 없어진 사본은 패턴을 뗀다. 사본이 있는지."""
        doc = self.app.doc; names = {p["name"]: p for p in doc["parts"]}; any_ = False
        for c in doc["parts"]:
            sp = c.get("pattern")
            if not sp:
                continue
            s = names.get(sp["src"])
            if s is None:
                c.pop("pattern"); continue
            any_ = True
            fl = sp.get("flip")
            for k in ("features", "material", "color", "sheet"):
                want = s.get(k)
                if k == "features" and fl:
                    want = (s.get("features") or []) + [FLIP_FEAT]
                if want != c.get(k):
                    if want is not None:
                        c[k] = copy.deepcopy(want)
                    else:
                        c.pop(k, None)
            pn = (s.get("plm") or {}).get("pn")
            if pn and fl:
                pn = f"{pn}-{fl}"
            if pn and (c.get("plm") or {}).get("pn") != pn:
                c.setdefault("plm", {})["pn"] = pn
        return any_

    def pattern_apply(self):
        """사본 자리를 원본 자리에서 다시 낸다. 바뀐 것이 있는지."""
        a = self.app; changed = False
        for c in a.doc["parts"]:
            if not c.get("pattern"):
                continue
            try:
                pl = self._pat_place(c)
            except Exception as e:
                a.statusBar().showMessage(f"⚠ 패턴 {c['name']}: {e}"); continue
            old = c.get("placement", {})
            if any(abs(float(old.get(k, 0.0) or 0.0) - float(pl.get(k, 0.0) or 0.0)) > 1e-9 for k in set(pl) | {"rx", "ry"}):
                c["placement"] = {**{k: v for k, v in old.items() if k not in ("rx", "ry")}, **pl}; changed = True
        return changed

    def _pat_place(self, c):
        a = self.app; sp = c["pattern"]; k = sp["i"]; si = A._idx(a.doc, sp["src"])
        s = a.doc["parts"][si]["placement"]
        pl = {"x": float(s.get("x", 0.0)), "y": float(s.get("y", 0.0)), "z": float(s.get("z", 0.0)), "rz": float(s.get("rz", 0.0) or 0.0)}
        for key in ("rx", "ry"):   # 기운 원본이면 사본도
            if s.get(key):
                pl[key] = float(s[key])
        if sp["kind"] == "lin":
            d = AXES[sp["dir"]][0]
            for q, ax in enumerate("xyz"):
                pl[ax] += d[q] * sp["step"] * k
        elif sp["kind"] == "circ" and sp.get("axis_ref"):   # 고른 축 둘레(세 축 돌림)
            o, d = self._axis_world(sp["axis_ref"])
            pl = M.rigid(pl, M.axis_matrix(d, sp["ang"] * k), about=o)
        elif sp["kind"] == "circ":
            cen = self._center(sp.get("about")); ang = sp["ang"] * k
            if M.tilted(pl):
                pl = M.rigid(pl, M.axis_matrix((0, 0, 1), ang), about=cen)
            else:
                pl["x"], pl["y"] = _rot_z((pl["x"], pl["y"]), ang, cen[:2]); pl["rz"] += ang
        elif sp["kind"] == "mirror" and sp.get("flip"):   # 뒤집은 새 부품: 자기 좌표 YZ 대칭(F) — 자리 Q' = M_P · Q · F, 점은 면에 비춤
            ax = "XYZ".index(sp["axis"]); o = self._center(sp.get("about"))
            n = [0.0, 0.0, 0.0]; n[ax] = 1.0
            MP = [[(1.0 if i == j else 0.0) - 2 * n[i] * n[j] for j in range(3)] for i in range(3)]
            F = [[-1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
            Q = M.mat_mul(M.mat_mul(MP, M.rot_matrix(pl)), F)
            q = [pl["x"], pl["y"], pl["z"]]; q[ax] = 2 * o[ax] - q[ax]
            pl.update(x=q[0], y=q[1], z=q[2]); M.set_rot(pl, Q)
        elif sp["kind"] == "holes":
            hs = self._holes(sp["src"])
            if hs is None or k >= len(hs):
                raise RuntimeError("구멍을 못 찾음(원본 동축 구속을 확인)")
            dv = hs[k] - hs[0]; pl["x"] += dv.x; pl["y"] += dv.y; pl["z"] += dv.z
        elif sp["kind"] == "mirror":
            ax = "XYZ".index(sp["axis"]); o = self._center(sp.get("about")); raw = self._raw(si)
            c0 = PF.wbb(a.doc["parts"][si], raw).center; c0 = [c0.x, c0.y, c0.z]
            if M.tilted(pl):   # 세 축: 면 대칭 MP · R · 자기 좌표 대칭 F(Y, Z 축 대칭은 Z) — 뒤집지 않는 돌림
                n = [0.0, 0.0, 0.0]; n[ax] = 1.0
                MP = [[(1.0 if i == j else 0.0) - 2 * n[i] * n[j] for j in range(3)] for i in range(3)]
                F = [[1.0, 0, 0], [0, -1.0, 0], [0, 0, 1.0]] if ax < 2 else [[1.0, 0, 0], [0, 1.0, 0], [0, 0, -1.0]]
                rp = M.set_rot({"x": 0.0, "y": 0.0, "z": 0.0}, M.mat_mul(M.mat_mul(MP, M.rot_matrix(pl)), F))
            else:
                rp = {"x": 0.0, "y": 0.0, "z": 0.0, "rz": {0: 180.0 - pl["rz"], 1: -pl["rz"], 2: pl["rz"]}[ax]}
            cc = PF.wbb({"placement": rp}, raw).center; cc = [cc.x, cc.y, cc.z]
            want = list(c0); want[ax] = 2 * o[ax] - c0[ax]
            for k in ("rx", "ry"):
                pl.pop(k, None)
            pl.update(x=want[0] - cc[0], y=want[1] - cc[1], z=want[2] - cc[2], **{k: v for k, v in rp.items() if k not in "xyz"})
        return pl

    # ───────── 움직여 보기 ─────────
    def open_motion(self, k=None):
        dlg = MotionDialog(self)
        if k is None and self.mlist.currentRow() >= 0:
            k = self.mlist.currentRow()
        if k is not None:
            dlg.choose(k)
        dlg.show(); self.motion_dlg = dlg
        return dlg

    # ───────── 조립 단면 ─────────
    def _asm_box(self):
        import hutia_asm_perf as PF   # 놓인 상자는 캐시 상자 꼭짓점으로(6차 — 정확한 상자는 부품마다 0.7초)
        a = self.app; bbs = [PF.world_box(p, b[0]) for p, b in zip(a.doc["parts"], a.built) if b[0] is not None and not p.get("hidden")]
        if not bbs:
            return (0.0, 0.0, 0.0), 100.0
        lo = [min(b[0][k] for b in bbs) for k in range(3)]; hi = [max(b[1][k] for b in bbs) for k in range(3)]
        return tuple((lo[k] + hi[k]) / 2 for k in range(3)), max(math.dist(lo, hi), 10.0)

    def section(self, on=None, axis=None, at=None):
        """[단면] — 조립 전체를 평면(축 칸 X · Y · Z 에 수직) 하나로 자른다. at = 평면이 지나는 점(없으면 조립 가운데)."""
        a = self.app; on = (not self.sec_on) if on is None else bool(on)
        if axis:
            self.sax.setCurrentText(axis)
        self.sec_on = on; self.sbtn.setChecked(on)
        if not on:
            self._sec_clear(); a.rw.Render(); self._say("단면 끔"); return None
        if self.exp_T > 0:
            self.explode(False, secs=0)
        ax = self.sax.currentText()
        if at is not None or self.sec is None or self.sec["ax"] != ax:
            self.sec = {"ax": ax, "o": list(at if at is not None else self._asm_box()[0])}
        self._sec_draw(force=True); a.rw.Render()
        return self.sec_info

    def _sec_side(self):
        """보는 쪽(카메라가 있는 쪽) +1 · -1 — 그쪽 반을 잘라 내야 자른 면이 보인다."""
        n = AXES[self.sec["ax"]][0]; c = self.app.ren.GetActiveCamera().GetPosition()
        return 1.0 if sum(n[k] * (c[k] - self.sec["o"][k]) for k in range(3)) >= 0 else -1.0

    def _sec_plane(self, shift=0.0):
        n = AXES[self.sec["ax"]][0]; o = [self.sec["o"][k] + n[k] * shift for k in range(3)]; sd = self._sec_side()
        pl = vtk.vtkPlane(); pl.SetOrigin(*o); pl.SetNormal(-sd * n[0], -sd * n[1], -sd * n[2])   # 보는 쪽 반을 잘라 낸다
        return pl

    def _sec_clip(self, shift=0.0):
        pl = self._sec_plane(shift)
        for act in self.app.actors:
            m = act.GetMapper(); m.RemoveAllClippingPlanes(); m.AddClippingPlane(pl)

    def _sec_clear(self):
        self._sec_stop()
        for act in self.app.actors:
            act.GetMapper().RemoveAllClippingPlanes()
        self._drop_caps()
        for act in self.sec_actors:
            self.app.ren.RemoveActor(act)
        self.sec_actors = {}; self.sec_key = None

    def _drop_caps(self):
        for act in self.cap_actors:
            self.app.ren.RemoveActor(act)
        self.cap_actors = []

    def _sec_draw(self, force=False):
        a = self.app
        self._sec_clip()
        key = (self.sec["ax"], tuple(self.sec["o"]), self._sec_side(), tuple((p["name"], id(b[0]), tuple(sorted(p.get("placement", {}).items())), bool(p.get("hidden")))
                                                         for p, b in zip(a.doc["parts"], a.built)))
        if getattr(self, "_sec_job", None) is not None and not force and key == self.sec_key:
            pass   # 자른 면을 나눠 채우는 중(6차)
        elif force or key != self.sec_key or not self.cap_actors:
            self.sec_key = key
            if len(a.doc["parts"]) > SEC_ASYNC_AT:   # 큰 조립: 자르기는 바로, 자른 면 · 겹침은 나눠 채움(화면이 멈추지 않게)
                self._sec_start()
            else:
                self._sec_caps()
        else:
            for act in self.cap_actors:
                a.ren.AddActor(act)
        self._sec_arrow()
        info = self.sec_info
        self._say(f"단면 {self.sec['ax']} = {self.sec['o']['XYZ'.index(self.sec['ax'])]:.1f} mm · 잘린 부품 {len(info['parts'])}개"
                  + (f" · 겹침 {len(info['over'])}곳(빨강)" if info["over"] else " · 겹침 없음") + " — 화살표를 끌어 옮기세요")

    def _sec_caps(self):
        """잘린 면을 부품마다 다른 색으로, 두 부품의 잘린 면이 겹친 곳은 빨강으로(한 번에)."""
        self._sec_stop()
        for _ in self._sec_caps_iter():
            pass
        return self.sec_info

    def _sec_stop(self):
        if getattr(self, "_sec_job", None) is not None:
            self._sec_tm.stop(); self._sec_job = None

    def _sec_start(self):
        """자른 면을 QTimer 로 나눠 채운다 — 한 번에 0.08초만 쓰고 화면에 돌려줌."""
        import time as _t
        self._sec_stop(); self._sec_job = self._sec_caps_iter()
        if not hasattr(self, "_sec_tm"):
            self._sec_tm = QTimer(self); self._sec_tm.setInterval(0)

            def step():
                job = self._sec_job
                if job is None:
                    self._sec_tm.stop(); return
                t0 = _t.perf_counter(); done = False
                try:
                    while _t.perf_counter() - t0 < 0.08:
                        msg = next(job)
                except StopIteration:
                    done = True
                self.app.rw.Render()
                if done:
                    self._sec_tm.stop(); self._sec_job = None; info = self.sec_info
                    self._say(f"단면 {self.sec['ax']} = {self.sec['o']['XYZ'.index(self.sec['ax'])]:.1f} mm · 잘린 부품 {len(info['parts'])}개"
                              + (f" · 겹침 {len(info['over'])}곳(빨강)" if info["over"] else " · 겹침 없음") + " — 화살표를 끌어 옮기세요")
                else:
                    self.app.statusBar().showMessage(f"단면 자른 면 채우는 중 {msg} — 그동안 돌려 보거나 다시 끌 수 있습니다")
            self._sec_tm.timeout.connect(step)
        self._sec_tm.start()

    def _sec_caps_iter(self):
        """_sec_caps 를 부울 연산 하나마다 멈추며(yield 진행 글) 한다."""
        self._drop_caps(); a = self.app; ax = self.sec["ax"]; k_ = "XYZ".index(ax)
        self.sec_info = {"parts": [], "over": []}
        n = cq.Vector(*AXES[ax][0]); o = cq.Vector(*self.sec["o"]); got = []
        info = {"parts": [], "over": []}; self.sec_info = info
        sd = self._sec_side(); lift = lambda act, h: act.SetPosition(n.x * h * sd, n.y * h * sd, n.z * h * sd)
        for i, p in enumerate(a.doc["parts"]):
            if i >= len(a.built) or self._raw(i) is None or p.get("hidden"):
                continue
            bb = PF.wbb(p, self._raw(i))
            lo, hi = (bb.xmin, bb.ymin, bb.zmin)[k_], (bb.xmax, bb.ymax, bb.zmax)[k_]
            if not lo - 1e-9 <= self.sec["o"][k_] <= hi + 1e-9:
                continue
            s = M.placed(p, self._raw(i)).val()   # 자를 부품만 놓아 본다
            c = bb.center; q = c - n * ((c - o).dot(n)); L = 2 * bb.DiagonalLength + 10
            try:
                fs = [f for f in s.intersect(cq.Face.makePlane(L, L, basePnt=q, dir=n)).Faces() if f.Area() > 1e-6]
            except Exception:
                fs = []
            if fs:   # 그 부품 자른 면을 바로 그린다
                col = PALETTE[len(got) % len(PALETTE)]; comp = cq.Compound.makeCompound(fs)
                pd, _ = a._poly_faces(cq.Workplane(obj=comp)); act = a._actor(pd, col); act.GetProperty().LightingOff(); lift(act, 0.01)
                a.ren.AddActor(act); self.cap_actors.append(act)
                info["parts"].append({"name": p["name"], "area": round(sum(f.Area() for f in fs), 4), "color": col})
                got.append((i, fs, X._bb(cq.Workplane(obj=comp))))
            yield f"부품 {i + 1}/{len(a.doc['parts'])}"
        for u in range(len(got)):
            for v in range(u + 1, len(got)):
                if X._box_gap(got[u][2], got[v][2]) > 0:
                    continue
                yield f"겹침 {u + 1}/{len(got)}"
                A_, B_ = cq.Compound.makeCompound(got[u][1]), cq.Compound.makeCompound(got[v][1])
                try:
                    com = [f for f in A_.intersect(B_).Faces() if f.Area() > 1e-4]
                except Exception:
                    com = []
                if not com:
                    continue
                pd, _ = a._poly_faces(cq.Workplane(obj=cq.Compound.makeCompound(com))); act = a._actor(pd, RED)
                act.GetProperty().LightingOff(); lift(act, 0.03); a.ren.AddActor(act); self.cap_actors.append(act)
                info["over"].append({"a": a.doc["parts"][got[u][0]]["name"], "b": a.doc["parts"][got[v][0]]["name"], "area": round(sum(f.Area() for f in com), 4)})
        self.sec_info = info

    def _sec_arrow(self):
        """평면을 끄는 화살표(법선 방향) + 반투명 평면 판."""
        a = self.app
        for act in self.sec_actors:
            a.ren.RemoveActor(act)
        self.sec_actors = {}
        c, L = self._asm_box(); ax = self.sec["ax"]; d, col = AXES[ax]; o = self.sec["o"]
        act = _arrow(o, ax, L * 0.35 * self._sec_side(), col); a.ren.AddActor(act); self.sec_actors[act] = ax   # 보는 쪽으로
        ps = vtk.vtkPlaneSource(); ps.SetCenter(*o); ps.SetNormal(*d)
        h = L * 0.6; u = [(1, 0, 0), (0, 1, 0), (0, 0, 1)][(("XYZ".index(ax)) + 1) % 3]; w_ = [x for x in (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])]
        ps.SetOrigin(*[o[k] - h * u[k] - h * w_[k] for k in range(3)]); ps.SetPoint1(*[o[k] + h * u[k] - h * w_[k] for k in range(3)])
        ps.SetPoint2(*[o[k] - h * u[k] + h * w_[k] for k in range(3)])
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(ps.GetOutputPort()); pa = vtk.vtkActor(); pa.SetMapper(m)
        pa.GetProperty().SetColor(*col); pa.GetProperty().SetOpacity(0.12); pa.GetProperty().LightingOff(); pa.PickableOff()
        a.ren.AddActor(pa); self.sec_actors[pa] = None

    def sec_tip_world(self):
        """단면 화살표 끝 근처(80%)의 조립 좌표 점."""
        _, L = self._asm_box(); d = AXES[self.sec["ax"]][0]; o = self.sec["o"]; sd = self._sec_side()
        return tuple(o[k] + d[k] * L * 0.35 * 0.8 * sd for k in range(3))

    def sec_tip(self):
        """단면 화살표 끝 근처의 화면 점 — 시험용."""
        return self._disp(self.sec_tip_world())

    # ───────── 분해도 ─────────
    def _explode_reset(self):
        """문서가 바뀌면 분해 자리를 버리고 접힌 상태로(다음 [분해도] 때 새로 잰다)."""
        if self._timer.isActive():
            self._timer.stop()
        self._anim = None; self.exp_offs, self.exp_order, self.exp_T, self.exp_on = {}, [], 0.0, False
        self._drop_trails()
        if getattr(self, "ebtn", None) is not None:
            self.ebtn.setChecked(False)

    def explode_plan(self):
        """빼는 순서(hutia_asm_ext.disassembly) · 벌린 자리(explode_seq, 벌림 틈 칸)."""
        a = self.app; t0 = time.time()
        seq = X.disassembly(a.doc, a.built)
        offs = X.explode_seq(a.doc, a.built, seq, gap=float(self.egap.value()))
        self.exp_offs = {k: tuple(float(x) for x in v) for k, v in offs.items()}
        self.exp_order = [r["part"] for r in seq.get("order", []) if max(abs(v) for v in self.exp_offs.get(r["part"], (0, 0, 0))) > 1e-9]
        return {"order": list(self.exp_order), "stuck": seq.get("stuck", []), "s": round(time.time() - t0, 2)}

    def explode(self, on=None, secs=None):
        """[분해도] — 펼치기(on=True) · 접기(False) · 바꾸기(None). secs=0 이면 바로."""
        on = (not self.exp_on) if on is None else bool(on)
        if on and self.sec_on:
            self.section(False)
        if on and not self.exp_offs:
            self._say("분해 순서를 재는 중…"); plan = self.explode_plan()
            if not self.exp_order:
                self.exp_offs = {}; self.ebtn.setChecked(False)
                self._say("뺄 수 있는 부품이 없습니다(고정 · 막힘)" + (f" — 막힘: {', '.join(plan['stuck'])}" if plan["stuck"] else "")); return []
        self.exp_on = on; self.ebtn.setChecked(on)
        secs = (0.5 + 0.35 * len(self.exp_order)) if secs is None else secs
        self.anim_log = []
        if secs <= 0:
            self._set_T(1.0 if on else 0.0); return self.exp_order
        to = 1.0 if on else 0.0
        self._anim = {"t0": time.time(), "from": self.exp_T, "to": to, "secs": secs * abs(to - self.exp_T)}
        self._timer.start()
        self._say(("펼치는 중 — " if on else "접는 중 — ") + " → ".join(self.exp_order if on else self.exp_order[::-1]))
        return self.exp_order

    def _tick(self):
        g = self._anim
        if g is None:
            self._timer.stop(); return
        u = 1.0 if g["secs"] <= 1e-6 else min(1.0, (time.time() - g["t0"]) / g["secs"])
        self._set_T(g["from"] + (g["to"] - g["from"]) * u)
        if u >= 1.0:
            self._timer.stop(); self._anim = None
            self._say(f"분해도 {'펼침' if self.exp_on else '접음'} — 부품 {len(self.exp_order)}개" + (" · 다시 누르면 접습니다" if self.exp_on else ""))

    def fracs(self, T):
        """시간 T(0~1)에 부품마다 얼마나 벌렸는지 — 빼는 순서 k 번째는 [k/N, (k+1)/N] 동안 움직인다(접을 땐 T 가 줄어 거꾸로)."""
        N = max(len(self.exp_order), 1)
        return {n: min(1.0, max(0.0, T * N - k)) for k, n in enumerate(self.exp_order)}

    def _set_T(self, T):
        self.exp_T = T; self._apply_explode(T)
        self.anim_log.append((round(T, 4), self.fracs(T)))
        if T <= 0:
            self._drop_trails()
        self.app.rw.Render()

    def _apply_explode(self, T):
        a = self.app; fr = self.fracs(T); names = [p["name"] for p in a.doc["parts"]]
        for act, info in a.pick_index.items():
            n = names[info[0]] if info[0] < len(names) else None
            o = self.exp_offs.get(n, (0, 0, 0)); u = fr.get(n, 0.0)
            act.SetPosition(o[0] * u, o[1] * u, o[2] * u)
        self._draw_trails(fr)

    def _drop_trails(self):
        for act in self.trail_actors:
            self.app.ren.RemoveActor(act)
        self.trail_actors = []

    def _draw_trails(self, fr):
        """원래 자리 → 지금 자리 선(움직인 부품만)."""
        self._drop_trails(); a = self.app
        for i, p in enumerate(a.doc["parts"]):
            u = fr.get(p["name"], 0.0)
            if u <= 0 or i >= len(a.built) or self._raw(i) is None:
                continue
            c = PF.wbb(p, self._raw(i)).center; o = self.exp_offs[p["name"]]
            ln = vtk.vtkLineSource(); ln.SetPoint1(c.x, c.y, c.z); ln.SetPoint2(c.x + o[0] * u, c.y + o[1] * u, c.z + o[2] * u)
            m = vtk.vtkPolyDataMapper(); m.SetInputConnection(ln.GetOutputPort())
            act = vtk.vtkActor(); act.SetMapper(m); pr = act.GetProperty(); pr.SetColor(0.35, 0.4, 0.45); pr.SetLineWidth(1.5)
            a.ren.AddActor(act); self.trail_actors.append(act)

    # ───────── 끌어 놓기 ─────────
    def _lib_list(self):
        lp = getattr(self.app, "lib_panel", None)
        return getattr(lp, "list_w", None) if lp is not None else None

    def _drop_what(self, ev):
        """놓을 것: ("files", [경로]) · ("lib", 틀 이름) · None."""
        md = ev.mimeData()
        if md.hasFormat(LIB_MIME):
            return ("lib", bytes(md.data(LIB_MIME)).decode("utf-8"))
        lw = self._lib_list()
        if lw is not None and ev.source() is lw and lw.currentItem() is not None:
            return ("lib", lw.currentItem().text())
        if md.hasUrls():
            fs = [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(DROP_EXT)]
            if fs:
                return ("files", fs)
        return None

    def world_at(self, x, y):
        """화면 점(디스플레이) → (조립 좌표 점, 얹을지). 부품 면 위면 그 점, 빈 곳이면 시선과 바닥(맨 아래 부품 높이) 평면이 만나는 점,
        바닥과 나란히 보면 화면 가운데(초점) 깊이."""
        a = self.app; pk = vtk.vtkCellPicker(); pk.SetTolerance(0.002); pk.PickFromListOn()
        for act, info in a.pick_index.items():
            if info[1] == "face":
                pk.AddPickList(act)
        if pk.Pick(x, y, 0, a.ren) and pk.GetActor() is not None:
            return tuple(pk.GetPickPosition()), True
        r = a.ren; ends = []
        for z in (0.0, 1.0):
            r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint(); ends.append([w_[k] / (w_[3] or 1.0) for k in range(3)])
        zs = [PF.wbb(p, b[0]).zmin for p, b in zip(a.doc["parts"], a.built) if b[0] is not None and not p.get("hidden")]
        g = min(zs) if zs else 0.0; dz = ends[1][2] - ends[0][2]
        if abs(dz) > 1e-9:
            t = (g - ends[0][2]) / dz
            if 0 <= t <= 1:
                return tuple(ends[0][k] + t * (ends[1][k] - ends[0][k]) for k in range(3)), True
        f = r.GetActiveCamera().GetFocalPoint()
        r.SetWorldPoint(f[0], f[1], f[2], 1.0); r.WorldToDisplay(); z = r.GetDisplayPoint()[2]
        r.SetDisplayPoint(x, y, z); r.DisplayToWorld(); w_ = r.GetWorldPoint()
        return tuple(w_[k] / (w_[3] or 1.0) for k in range(3)), False

    def drop(self, what, pos):
        """끌어 놓기 — pos 는 3D 창 위치(Qt 좌표). 넣은 부품 번호들."""
        a = self.app; s = a.vtkw.devicePixelRatioF()
        x, y = int(round(pos.x() * s)), int(round((a.vtkw.height() - pos.y() - 1) * s))
        if self.exp_T > 0:
            self.explode(False, secs=0)
        pt, on_face = self.world_at(x, y)
        kind, val = what; out = []
        if kind == "files":
            for f in val:
                out += self.insert_hutia(f) if f.lower().endswith(".hutia") else self.insert_step(f)
        else:
            out = self.insert_lib(val)
        if not out:
            return []
        self.place_at(out, pt, on_face)
        nm = a.doc["parts"][out[0]]["name"]; self.last_drop = {"pt": pt, "on_face": on_face, "parts": out}
        self._after(out[0], f"{nm}{f' 외 {len(out) - 1}개' if len(out) > 1 else ''} 끌어 놓음 — "
                    + f"({pt[0]:.0f}, {pt[1]:.0f}, {pt[2]:.0f}) 에 얹음" if on_face else f"({pt[0]:.0f}, {pt[1]:.0f}, {pt[2]:.0f})")
        return out

    def insert_lib(self, name):
        lp = getattr(self.app, "lib_panel", None)
        if lp is None:
            self._say("부품 라이브러리가 이 판에 없습니다"); return []
        if lp.cur is None or lp.cur["name"] != name:
            items = lp.list_w.findItems(name, Qt.MatchExactly)
            if not items:
                self._say(f"라이브러리에 「{name}」 틀이 없습니다"); return []
            lp.list_w.setCurrentItem(items[0])
            if lp.cur is None or lp.cur["name"] != name:
                lp.select(name)
        n0 = len(self.app.doc["parts"])
        res = lp.insert()
        if not res:
            self._say("라이브러리 넣기 실패: " + lp.msg.text()); return []
        names = [p["name"] for p in self.app.doc["parts"]]
        out = [names.index(n) for n in res.get("parts", []) if n in names]
        return out or list(range(n0, len(names)))

    def place_at(self, idxs, pt, on_face):
        """넣은 부품들(한 덩어리)을 pt 로 — 면 위면 바닥 가운데를, 아니면 가운데를 pt 에."""
        a = self.app; bbs = [PF.wbb(a.doc["parts"][i], self._raw(i)) for i in idxs if self._raw(i) is not None]
        if not bbs:
            return
        x0, x1 = min(b.xmin for b in bbs), max(b.xmax for b in bbs); y0, y1 = min(b.ymin for b in bbs), max(b.ymax for b in bbs)
        z0, z1 = min(b.zmin for b in bbs), max(b.zmax for b in bbs)
        d = (pt[0] - (x0 + x1) / 2, pt[1] - (y0 + y1) / 2, pt[2] - (z0 if on_face else (z0 + z1) / 2))
        for i in idxs:
            pl = a.doc["parts"][i].setdefault("placement", {})
            for k, ax in enumerate("xyz"):
                pl[ax] = float(pl.get(ax, 0.0)) + d[k]

    # ───────── BOM ─────────
    def open_bom(self):
        self.bom_dlg = BomDialog(self); self.bom_dlg.show(); return self.bom_dlg


def motions(doc):
    """움직여 볼 수 있는 구속: [(구속 번호, "rot"|"slide", 글)] — 같은 축은 회전 · 축 방향 미끄럼, 각도는 회전, 면 맞춤 · 맞닿음 · 거리는 법선 미끄럼."""
    out = []
    for k, m in enumerate(doc.get("mates", [])):
        t = m["type"]; nm = f"{m.get('base')} ← {m['move']}"
        if t == "coaxial":
            out += [(k, "rot", f"회전(같은 축): {nm}"), (k, "slide", f"미끄럼(축 방향): {nm}")]
        elif t == "angle":
            out.append((k, "rot", f"회전(Z 둘레): {nm}"))
        elif t in ("flush", "contact", "offset", "stack", "seat"):
            out.append((k, "slide", f"미끄럼(면 법선): {nm}"))
    return out


class MotionDialog(QDialog):
    """회전 · 미끄럼 구속 하나를 골라 슬라이더로 움직여 본다. 문서는 바꾸지 않는다(창을 닫으면 원래 자리 그림)."""
    STEPS = 1000

    def __init__(self, panel):
        super().__init__(panel.app); self.p = panel; a = panel.app
        self.setWindowTitle("움직여 보기"); self.setObjectName("motion_dlg"); self.resize(460, 420)
        from PySide6.QtWidgets import QSlider, QFormLayout
        lay = QVBoxLayout(self); form = QFormLayout()
        self.cands = motions(a.doc)
        self.cb = QComboBox(); self.cb.setObjectName("motion_mate")
        for k, kind, txt in self.cands:
            self.cb.addItem(txt)
        form.addRow("구속", self.cb)
        self.lo = QDoubleSpinBox(); self.lo.setRange(-100000, 100000); self.lo.setObjectName("motion_lo")
        self.hi = QDoubleSpinBox(); self.hi.setRange(-100000, 100000); self.hi.setObjectName("motion_hi")
        hl = QHBoxLayout(); hl.addWidget(self.lo); hl.addWidget(QLabel("~")); hl.addWidget(self.hi); form.addRow("범위", hl)
        self.sl = QSlider(Qt.Horizontal); self.sl.setRange(0, self.STEPS); self.sl.setObjectName("motion_slider"); form.addRow("움직임", self.sl)
        self.val = QLabel("0"); self.val.setObjectName("motion_value"); form.addRow("지금", self.val)
        self.nsweep = QSpinBox(); self.nsweep.setRange(2, 720); self.nsweep.setValue(36); self.nsweep.setObjectName("motion_steps"); form.addRow("훑기 칸 수", self.nsweep)
        lay.addLayout(form)
        hl = QHBoxLayout()
        b = QPushButton("훑기"); b.setObjectName("motion_sweep"); b.setToolTip("범위를 칸 수로 나눠 모두 재고, 겹친 각도(위치)를 적습니다"); b.clicked.connect(lambda _=False: self.sweep()); hl.addWidget(b)
        b = QPushButton("닫기"); b.setObjectName("motion_close"); b.clicked.connect(self.close); hl.addWidget(b)
        lay.addLayout(hl)
        self.state = QLabel(""); self.state.setObjectName("motion_state"); self.state.setWordWrap(True); lay.addWidget(self.state)
        self.lst = QListWidget(); self.lst.setObjectName("motion_hits"); lay.addWidget(self.lst, 1)
        self.hits = {}; self.cur = None
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(150); self._t.timeout.connect(lambda: self.check(self.value()))
        self.cb.currentIndexChanged.connect(lambda i: self._pick(i))
        self.sl.valueChanged.connect(self._slide)
        self.lo.valueChanged.connect(lambda _v: self._slide(self.sl.value())); self.hi.valueChanged.connect(lambda _v: self._slide(self.sl.value()))
        if self.cands:
            self._pick(0)
        else:
            self.state.setText("움직일 회전 · 미끄럼 구속이 없습니다 — 같은 축 · 각도 · 면 맞춤 구속을 먼저 거세요")

    # 고르기
    def choose(self, mate_k, kind=None):
        for i, (k, kd, _t) in enumerate(self.cands):
            if k == mate_k and (kind is None or kd == kind):
                self.cb.blockSignals(True); self.cb.setCurrentIndex(i); self.cb.blockSignals(False); self._pick(i); return True
        return False

    def _pick(self, i):
        if i < 0 or i >= len(self.cands):
            return
        a = self.p.app; k, kind, _t = self.cands[i]; m = a.doc["mates"][k]
        self.cur = {"k": k, "kind": kind, "m": m}
        self.cur["moving"] = self._moving(m["move"])
        self.cur["axis"] = self._axis(m, kind)
        self.lo.blockSignals(True); self.hi.blockSignals(True)
        if kind == "rot":
            self.lo.setValue(0.0); self.hi.setValue(360.0); self.lo.setSuffix("°"); self.hi.setSuffix("°")
        else:
            self.lo.setValue(-20.0); self.hi.setValue(20.0); self.lo.setSuffix(" mm"); self.hi.setSuffix(" mm")
        self.lo.blockSignals(False); self.hi.blockSignals(False)
        self.hits = {}; self.lst.clear()
        self.sl.blockSignals(True); self.sl.setValue(self._pos(0.0)); self.sl.blockSignals(False)
        self._show(0.0); self.state.setText(f"움직이는 부품: {', '.join(a.doc['parts'][j]['name'] for j in self.cur['moving'])}")

    def _moving(self, name):
        """움직일 부품 + 그 부품에 (구속 기준으로) 매달린 부품들(고정 부품은 빼고)."""
        a = self.p.app; mates = a.doc.get("mates", [])
        fixed = {m["move"] for m in mates if m["type"] == "fix"}; got = [name]; ch = True
        while ch:
            ch = False
            for m in mates:
                if m["type"] != "fix" and m.get("base") in got and m["move"] not in got and m["move"] not in fixed:
                    got.append(m["move"]); ch = True
        return [A._idx(a.doc, n) for n in got]

    def _axis(self, m, kind):
        """(점, 단위 방향) 조립 좌표 — 같은 축: 고른 원통 축(없으면 부품 주축) · 각도: 움직일 부품 가운데 Z · 면: 기준 면 법선."""
        a = self.p.app; b = A._idx(a.doc, m["move"]); pb = a.doc["parts"][b]; raw = self.p._raw(b)
        t = m["type"]
        if t == "coaxial":
            if m.get("move_ref"):
                p, d = A._cyl_axis(pb, raw, m["move_ref"])
            else:
                p, d = A._axis(M.placed(pb, raw))
        elif t == "angle":
            c = PF.wbb(pb, raw).center; p, d = cq.Vector(c.x, c.y, c.z), cq.Vector(0, 0, 1)
        else:
            if m.get("base_ref") and m.get("base"):
                i = A._idx(a.doc, m["base"]); _c, d = A._face(None, m["base_ref"], a.doc["parts"][i], self.p._raw(i))
            else:
                d = cq.Vector(0, 0, 1)
            c = PF.wbb(pb, raw).center; p = cq.Vector(c.x, c.y, c.z)
        d = d.normalized()
        return (p.x, p.y, p.z), (d.x, d.y, d.z)

    # 값
    def _pos(self, v):
        lo, hi = self.lo.value(), self.hi.value()
        return int(round((v - lo) / (hi - lo) * self.STEPS)) if abs(hi - lo) > 1e-12 else 0

    def value(self):
        lo, hi = self.lo.value(), self.hi.value()
        return lo + (hi - lo) * self.sl.value() / self.STEPS

    def _motion(self, v):
        o, d = self.cur["axis"]
        if self.cur["kind"] == "rot":
            return M.axis_matrix(d, v), o, (0.0, 0.0, 0.0)
        return [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]], (0.0, 0.0, 0.0), tuple(c * v for c in d)

    def _slide(self, _pos):
        if self.cur is None:
            return
        v = self.value(); self._show(v); self._t.start()

    def set_value(self, v, check=True):
        """시험 · 말 명령용: v(° · mm)로 옮기고 바로 잰다. 겹친 짝 목록."""
        self.sl.blockSignals(True); self.sl.setValue(self._pos(v)); self.sl.blockSignals(False)
        self._show(self.value())
        return self.check(self.value()) if check else None

    def _show(self, v):
        """그림만 옮긴다(움직이는 부품 액터에 변환)."""
        a = self.p.app; R, o, sh = self._motion(v); tf = _rot_tf(R, o, sh); mv = set(self.cur["moving"])
        for act, info in a.pick_index.items():
            if info[0] in mv:
                act.SetUserTransform(tf)
        self.val.setText(f"{v:.1f}{'°' if self.cur['kind'] == 'rot' else ' mm'}")
        a.rw.Render()

    def hits_at(self, v):
        """값 v 에서 움직이는 부품 ↔ 서 있는 부품 겹침: [(이름, 이름, 부피 mm³ | "깊이 x mm")].
        6차: 상자가 겹친 짝을 먼저 삼각망 파고듦(0.1 mm 넘게)으로 거르고(맞닿음 · 떨어짐은 여기서 끝), 파고든 짝만 부피를 정밀하게 —
        면이 많은 짝(EXACT_FACES 넘음)은 부울 연산이 몇 초씩이라 깊이로 알린다."""
        a = self.p.app; R, o, sh = self._motion(v); mv = self.cur["moving"]; doc = a.doc
        pls = {}
        for i, (p, b) in enumerate(zip(doc["parts"], a.built)):
            if b[0] is None or p.get("hidden"):
                continue
            pls[i] = M.rigid(p["placement"], R, o, sh) if i in mv else p["placement"]
        boxes = {i: PF.wbb({"placement": pl}, a.built[i][0]) for i, pl in pls.items()}

        def over(A_, B_):
            return A_.xmin <= B_.xmax and B_.xmin <= A_.xmax and A_.ymin <= B_.ymax and B_.ymin <= A_.ymax and A_.zmin <= B_.zmax and B_.zmin <= A_.zmax
        out = []
        for i in mv:
            if i not in pls:
                continue
            for j in pls:
                if j in mv or not over(boxes[i], boxes[j]):
                    continue
                ri, rj = a.built[i][0], a.built[j][0]
                dep, near = PF.penetration(ri, pls[i], rj, pls[j])
                if not near and dep <= 0:
                    continue   # 겉면이 멀다 — 닿지도 겹치지도 않음
                if len(ri.val().Faces()) + len(rj.val().Faces()) <= EXACT_FACES:
                    try:
                        vol = M.placed({"placement": pls[i]}, ri).intersect(M.placed({"placement": pls[j]}, rj)).val().Volume()
                    except Exception:
                        vol = 0.0
                    if vol > 1e-3:
                        out.append((doc["parts"][i]["name"], doc["parts"][j]["name"], round(vol, 2)))
                elif dep > 0:
                    out.append((doc["parts"][i]["name"], doc["parts"][j]["name"], f"깊이 약 {dep:.2f} mm(삼각망)"))
        return out

    def check(self, v):
        if self.cur is None:
            return []
        a = self.p.app; hs = self.hits_at(v); names = [p["name"] for p in a.doc["parts"]]
        red = {names.index(n) for h in hs for n in h[:2]}
        self.red = red
        for act, info in a.pick_index.items():
            if info[1] != "face":
                continue
            col = getattr(act, "_mo_col", None)
            if col is None:
                col = act.GetProperty().GetColor(); act._mo_col = col
            act.GetProperty().SetColor(*(RED if info[0] in red else col))
        unit = "°" if self.cur["kind"] == "rot" else " mm"
        if hs:
            self.hits[round(v, 6)] = hs
            self.state.setText(f"{v:.1f}{unit} 에서 겹침 {len(hs)}짝(빨강): " + ", ".join(f"{x} ↔ {y} {_vtxt(vol)}" for x, y, vol in hs))
            self.state.setStyleSheet("color:#c62828")
        else:
            self.state.setText(f"{v:.1f}{unit} — 겹침 없음"); self.state.setStyleSheet("")
        self._fill(); a.rw.Render()
        return hs

    def _fill(self):
        unit = "°" if self.cur and self.cur["kind"] == "rot" else " mm"
        self.lst.clear()
        for v in sorted(self.hits):
            it = QListWidgetItem(f"{v:.1f}{unit}: " + ", ".join(f"{x} ↔ {y} {_vtxt(vol)}" for x, y, vol in self.hits[v])); it.setForeground(Qt.red)
            self.lst.addItem(it)

    def sweep(self, n=None):
        """범위를 n 칸으로 나눠 모두 잰다. 겹친 값 목록(정렬)."""
        if self.cur is None:
            return []
        n = int(self.nsweep.value()) if n is None else int(n); lo, hi = self.lo.value(), self.hi.value()
        full = self.cur["kind"] == "rot" and abs(abs(hi - lo) - 360.0) < 1e-9   # 한 바퀴면 끝 = 처음이라 빼기
        vals = [lo + (hi - lo) * k / n for k in range(n if full else n + 1)]
        found = {}; bad = []
        for v in vals:
            hs = self.hits_at(v)
            if hs:
                found[round(v, 6)] = hs; bad.append(v)
        self.set_value(bad[0] if bad else lo, check=True)
        self.hits = found
        unit = "°" if self.cur["kind"] == "rot" else " mm"
        self.state.setText((f"훑기 {len(vals)}칸: 겹침 {len(bad)}곳(빨강) — " + ", ".join(f"{v:g}{unit}" for v in bad[:24]) + (" …" if len(bad) > 24 else ""))
                           if bad else f"훑기 {len(vals)}칸: 겹침 없음")
        self.state.setStyleSheet("color:#c62828" if bad else ""); self._fill()
        return bad

    def closeEvent(self, ev):
        self._t.stop(); self.p.app.refresh_view(); super().closeEvent(ev)


class BomDialog(QDialog):
    COLS = [("level", "단계"), ("pn", "품번"), ("rev", "개정"), ("name", "이름"), ("material", "재질"), ("qty", "수량"), ("unit_g", "무게 g"),
            ("explode_order", "분해 순서"), ("explode_at", "벌린 자리")]

    def __init__(self, panel):
        super().__init__(panel); self.panel = panel; self.setWindowTitle("BOM — PLM 연결"); self.resize(860, 420)
        lay = QVBoxLayout(self)
        self.tbl = QTableWidget(); self.tbl.setObjectName("bom_table"); lay.addWidget(self.tbl)
        hl = QHBoxLayout()
        for key, txt, fn in (("bom_refresh", "새로 고침", self.load), ("bom_plm", "PLM 에 묶기(분해 순서 포함)", self.pack), ("bom_xlsx", "엑셀", self.xlsx)):
            b = QPushButton(txt); b.setObjectName(key); b.clicked.connect(lambda _=False, f=fn: f()); hl.addWidget(b)
        self.msg = QLabel(""); hl.addWidget(self.msg, 1); lay.addLayout(hl)
        self.rows = []; self.load()

    def _fill(self, rows):
        self.rows = rows; self.tbl.clear(); self.tbl.setColumnCount(len(self.COLS)); self.tbl.setRowCount(len(rows))
        self.tbl.setHorizontalHeaderLabels([t for _, t in self.COLS])
        for i, r in enumerate(rows):
            for j, (k, _) in enumerate(self.COLS):
                v = r.get(k)
                if isinstance(v, float):
                    v = f"{v:,.1f}"
                elif isinstance(v, list):
                    v = ", ".join(f"{x:g}" for x in v)
                self.tbl.setItem(i, j, QTableWidgetItem("" if v is None else str(v)))
        self.tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)

    def load(self):
        import hutia_plm as P
        a = self.panel.app; rows = P.bom(a.doc, a.built)
        old = (a.doc.get("plm") or {}).get("asm") or {}
        info = {r["name"]: r for r in old.get("rows", [])}
        for r in rows:
            for k in ("explode_order", "explode_at"):
                if k in info.get(r["name"], {}):
                    r[k] = info[r["name"]][k]
        self._fill(rows); self.msg.setText(f"{len(rows)}줄")
        return rows

    def pack(self):
        a = self.panel.app
        pack, log = C.plm_pack(a.doc, a.built, a.env)
        self._fill(pack["rows"]); self.msg.setText(f"PLM 에 묶음 · 분해 {len(pack['order'])}개 · 변경 기록 {len(log or [])}줄 · {pack['s']}초")
        return pack

    def xlsx(self, path=None):
        import hutia_plm as P
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "BOM 엑셀", "BOM.xlsx", "Excel (*.xlsx)")
        if not path:
            return None
        P.export_bom(self.panel.app.doc, path, self.panel.app.built); self.msg.setText(f"저장: {path}")
        return path


def install(app):
    """앱에 조립 작업대 패널을 붙인다(오른쪽 도크, 속성과 탭). 앱 함수는 감싸기만 한다(고르기 · 다시 그리기 뒤에 패널이 이어 받음)."""
    import sys as _sys
    if "--asm-refine" in _sys.argv:   # 8차: 묶은 HuTIA.exe 가 자식으로 뜬 것 — 창을 띄우기 전에 정밀 확인만 하고 끝(hutia_app 은 안 고침)
        import hutia_asm_refine as RF
        RF.worker(_sys.argv[_sys.argv.index("--asm-refine") + 1]); _sys.stdout.flush(); os._exit(0)
    try:   # 6차: 큰 조립 속도(면 삼각망 · 이름표 캐시)
        import hutia_asm_perf as PF; PF.install(app)
    except Exception as e:
        print("조립 속도 도구를 못 붙임:", e)
    panel = AsmPanel(app)
    dock = QDockWidget("조립"); dock.setObjectName("dock_asm"); dock.setWidget(panel)
    app.addDockWidget(Qt.RightDockWidgetArea, dock)
    if getattr(app, "dock_prop", None) is not None:
        app.tabifyDockWidget(app.dock_prop, dock)
    app.dock_asm = dock
    pick0, refresh0, rebuild0 = app.pick, app.refresh_view, app.rebuild_all
    bg0 = getattr(app, "_sketch_background", None)

    def tab(i):  # 위 「조립」 탭을 누르면 조립 패널이 앞으로, 다른 작업대로 가면 속성이 앞으로(카티아: 작업대 = 화면)
        keys = getattr(app, "wb_keys", [])
        now = 0 <= i < len(keys) and keys[i] == "wb_asm"
        if now:
            panel._raise()
            if panel.ctx_part is not None:   # 조립 안 설계 중 「조립」 탭을 누르면 돌아가기와 같다
                QTimer.singleShot(0, panel.back_to_asm)
        elif getattr(panel, "_on_asm", False) and getattr(app, "dock_prop", None) is not None and not dock.isFloating():
            app.dock_prop.raise_()  # 조립에서 다른 작업대로 갈 때만(그 작업대가 제 패널을 앞으로 낸 뒤라면 그대로 둔다)
        panel._on_asm = now
    if getattr(app, "tabs", None) is not None:
        app.tabs.currentChanged.connect(tab); panel._on_asm = True; tab(app.tabs.currentIndex())  # 처음엔 지금 작업대에 맞춤(조립이 아니면 속성을 앞으로)
    if getattr(app, "tree", None) is not None:
        app.tree.itemDoubleClicked.connect(panel.tree_pick)

    def pick(x, y, add=False):
        pick0(x, y, add=add); panel.on_pick()

    def refresh_view(reset=False):
        refresh0(reset=reset)
        panel.fill_mates()
        if panel.red or panel.compass_on or panel.exp_T > 0 or panel.sec_on:
            panel.paint()
    def rebuild_all(reset=False):
        pat = panel.pattern_sync()
        if pat:
            panel.pattern_apply()
        rebuild0(reset=reset)
        if pat and panel.pattern_apply():   # 원본이 구속으로 움직였으면 사본도
            app.refresh_view()
        app.ctx_errs = {}
        if any(p.get("ctx") for p in app.doc["parts"]):   # 조립 안 설계: 옆 부품 면 값 → 파라미터 → 다시(바뀐 것이 없을 때까지)
            for _ in range(C.MAX_PASS):
                ch, errs = C.update(app.doc, app.built)
                app.ctx_errs = errs
                if not ch:
                    break
                rebuild0(reset=False)
            if app.ctx_errs:
                app.statusBar().showMessage("⚠ 조립 안 설계: " + "; ".join(f"{k} {v[0]}" for k, v in app.ctx_errs.items()))

    def sketch_background(pi, fid):
        bg, label = bg0(pi, fid)
        if app.doc["parts"][pi].get("ctx"):
            bg = panel.ctx_background(pi, fid, bg); label += " · 옆 부품 참조"
        return bg, label
    app.pick, app.refresh_view, app.rebuild_all = pick, refresh_view, rebuild_all
    if bg0 is not None:
        app._sketch_background = sketch_background
    def lib_drag():   # 라이브러리 틀을 3D 화면으로 끌 수 있게(라이브러리는 앱이 이 패널 뒤에 붙인다)
        lw = panel._lib_list()
        if lw is not None:
            lw.setDragEnabled(True); lw.setDragDropMode(QAbstractItemView.DragOnly)
            lw.setToolTip("틀을 3D 화면에 끌어 놓으면 그 자리에 넣습니다")
    lib_drag(); QTimer.singleShot(0, lib_drag)
    try:   # 4차: 하위 조립 · 자유도 · 부품 바꾸기(hutia_asm_sub_ui)
        import hutia_asm_sub_ui as SU; SU.install(panel)
    except Exception as e:
        panel.sub = None; app.statusBar().showMessage(f"하위 조립 도구를 못 붙임: {e}")
    try:   # 9차: 기구학(조인트 · 구동 · 움직이며 간섭)
        import hutia_kin_ui as KU; KU.install(panel)
    except Exception as e:
        panel.kin = None; app.statusBar().showMessage(f"기구학을 못 붙임: {e}")
    try:   # 6차: 단추 도움말 · 상태 줄 「다음:」
        import hutia_asm_help as HP; HP.install(panel)
    except Exception as e:
        app.statusBar().showMessage(f"도움말을 못 붙임: {e}")
    return panel


def _face_info(solid, idx):
    f = solid.val().Faces()[idx]
    try:
        n = f.normalAt(f.Center()) if f.geomType() == "PLANE" else None
    except Exception:
        n = None
    return f.geomType(), n
