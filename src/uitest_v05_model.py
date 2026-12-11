# 휴티아 0.5 화면 시험(박철중 몫: 파라미터 표 · 모서리 골라 필렛 · 패턴 · 조립 따라오기) — 마우스로 누른다.
# 단추 · 메뉴 · 표 칸 · 3D 모서리를 화면 좌표로 눌러(QTest 마우스 이벤트) 사람이 하는 순서대로 진행하고,
# 장면마다 이 창(과 열린 대화 상자)만 찍어 GIF 로 묶는다. 전체 화면 캡처는 쓰지 않는다.
import sys, os, math, tempfile, faulthandler
faulthandler.enable()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QToolButton, QPushButton, QLineEdit, QDialog, QFileDialog, QMessageBox
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtTest import QTest
import vtk
import hutia_app as H
import hutia_model as M

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "hutia_ui05")
os.makedirs(OUT, exist_ok=True)
bad = 0; frames = []


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
w = H.Hutia(); w.resize(1440, 900); w.show(); QTest.qWait(500)


def shot(label, extra=None):
    """이 창만 찍고(VTK 합성) 열린 대화 상자가 있으면 오른쪽 아래에 겹쳐 붙인다."""
    p = os.path.join(OUT, f"{len(frames):02d}.png")
    w.save_window_shot(p)
    if extra is not None:
        from PySide6.QtGui import QPixmap, QPainter, QColor, QFont
        base = QPixmap(p); dl = extra.grab(); pa = QPainter(base)
        x, y = base.width() - dl.width() - 20, base.height() - dl.height() - 40
        pa.fillRect(x - 3, y - 3, dl.width() + 6, dl.height() + 6, QColor("#1f6e38")); pa.drawPixmap(x, y, dl); pa.end(); base.save(p)
    from PySide6.QtGui import QPixmap, QPainter, QColor, QFont
    pm = QPixmap(p); pa = QPainter(pm); pa.fillRect(0, pm.height() - 34, pm.width(), 34, QColor(0, 0, 0, 170))
    pa.setPen(QColor("white")); pa.setFont(QFont("Malgun Gothic", 12, QFont.Bold))
    pa.drawText(12, pm.height() - 10, f"{len(frames) + 1}. {label}"); pa.end(); pm.save(p)
    frames.append(p)


def tool_button(key):
    """지금 탭에서 보이는 도구 단추(이름 키)를 찾는다."""
    sh = getattr(w, "catia_shell", None)
    if sh is not None and sh.on:   # 새 배치(카티아식 겉옷): 보기 · 고르기 단추는 아래 보기줄, 나머지는 오른쪽 세로 단추줄(김호철 2026-12-11)
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QToolButton
        act = sh.bottom.findChild(QAction, "cat_view_" + key) if sh.bottom is not None else None
        if act is not None and sh.bottom.widgetForAction(act) is not None:
            return sh.bottom.widgetForAction(act)
        b = w.findChild(QToolButton, "cat_" + key)
        if b is not None and b.isVisible():
            return b
    for b, k in w.tool_btns:
        if k == key and (b.isVisible() or w.tabs.currentWidget().isAncestorOf(b)):
            return b
    raise RuntimeError("단추 없음: " + key)


def click_native(widget, pos, mod=Qt.NoModifier):
    """VTK 화면은 따로 창(native)이라 QTest 의 놓기 이벤트가 안 닿는다 — 같은 마우스 이벤트를 위젯에 직접 보낸다."""
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent, QPointF
    gp = QPointF(widget.mapToGlobal(pos))
    for typ, btns in ((QEvent.MouseMove, Qt.NoButton), (QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
        btn = Qt.NoButton if typ == QEvent.MouseMove else Qt.LeftButton
        QApplication.sendEvent(widget, QMouseEvent(typ, QPointF(pos), gp, btn, btns, mod)); QTest.qWait(40)
    QTest.qWait(250)


def click(widget, pos=None, mod=Qt.NoModifier):
    pos = pos or widget.rect().center()
    QTest.mouseMove(widget, pos); QTest.qWait(60)
    QTest.mouseClick(widget, Qt.LeftButton, mod, pos); QTest.qWait(250)


def click_tab(i):
    bar = w.tabs.tabBar(); click(bar, bar.tabRect(i).center())


def click_menu(menu_key, act_key):
    mb = w.menuBar(); menu = w.menus[menu_key]
    click(mb, mb.actionGeometry(menu.menuAction()).center()); QTest.qWait(300)
    a = w.acts[act_key]; click(menu, menu.actionGeometry(a).center()); QTest.qWait(300)


def screen_of(p):
    """3D 점 → VTK 화면 위젯 좌표(Qt, 왼쪽 위 원점)."""
    c = vtk.vtkCoordinate(); c.SetCoordinateSystemToWorld(); c.SetValue(*p)
    x, y = c.GetComputedDoubleDisplayValue(w.ren)
    r = w.vtkw.devicePixelRatioF()
    return QPoint(int(round(x / r)), int(round(w.vtkw.height() - y / r)))


def click_edge(pi, pred, mod=Qt.NoModifier):
    """조건(pred)에 맞는 모서리에서 카메라 쪽 점을 3D 화면에서 마우스로 누른다."""
    e = None
    for _ in range(20):   # 다시 만들기 · 화면 갱신이 늦게 끝나는 때가 있어 기다렸다 다시 찾는다(주철민 12-11)
        part = w.doc["parts"][pi]; s = M.placed(part, w.built[pi][0]).val()
        e = next((e for e in s.Edges() if pred(e)), None)
        if e is not None:
            break
        QTest.qWait(250)
    if e is None:
        raise AssertionError("조건에 맞는 모서리가 없음: " + str([(x.geomType(), round(x.Center().z, 3)) for x in s.Edges()]))
    cam = w.ren.GetActiveCamera().GetPosition()
    pts = [e.positionAt(k / 40) for k in range(41)]
    p = min(pts, key=lambda q: (q.x - cam[0]) ** 2 + (q.y - cam[1]) ** 2 + (q.z - cam[2]) ** 2)
    q = screen_of((p.x, p.y, p.z))
    click(w.vtkw, q, mod)
    if not w.sel_items:
        print("  (빗나감)", q, w.vtkw.size(), "iren pos", w.iren.GetEventPosition(), "mode", w.pick_mode,
              "edge actors", sum(1 for i in w.pick_index.values() if i[1] == "edge"), flush=True)
    return e


def type_cell(tb, row, col, val):
    """표 칸을 마우스로 두 번 눌러 편집 칸을 열고 키보드로 쓴 뒤 Enter."""
    rect = tb.visualItemRect(tb.item(row, col))
    QTest.mouseDClick(tb.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center()); QTest.qWait(200)
    eds = [e for e in tb.findChildren(QLineEdit) if e.isVisible()]
    for k in range(4):    # 편집 칸이 늦게 뜨면 값이 안 들어가 =dia 가 안 먹던 것(주철민 12-11): 열릴 때까지 다시 누른다
        if eds:
            break
        print("  (편집 칸 안 열림 — 다시 두 번 누르기)", flush=True)
        QTest.mouseClick(tb.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center()); QTest.qWait(150 + 150 * k)
        QTest.mouseDClick(tb.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center()); QTest.qWait(300 + 200 * k)
        eds = [e for e in tb.findChildren(QLineEdit) if e.isVisible()]
    assert eds, f"표 {row},{col} 편집 칸이 끝내 안 열림"
    ed = eds[0]
    QTest.keyClick(ed, Qt.Key_A, Qt.ControlModifier); QTest.keyClicks(ed, val); QTest.keyClick(ed, Qt.Key_Return); QTest.qWait(200)


def edit_in_dialog(after_ms, fn):
    QTimer.singleShot(after_ms, fn)


def active_dialog():
    for tl in QApplication.topLevelWidgets():
        if isinstance(tl, QDialog) and tl.isVisible():
            return tl
    return None


def run():
    # ── 1. 새 문서 → 스케치 탭 → 원 돌출(마우스) ──
    click_menu("file", "new"); shot("파일 → 새로 만들기")
    click_tab(0); click(tool_button("circle")); QTest.qWait(300)
    ok("원 돌출 단추로 입체 생성", w.built[0][0] is not None, f"부피 {w.built[0][0].val().Volume():,.0f}")
    shot("스케치 탭 [원 돌출] — 속성 창에 치수")

    # ── 2. 파라미터 표(fx): 줄 두 개(dia, hgt = dia*0.75) 만들기 ──
    click_tab(1)

    def fill_params():
        d, tb, rows = w._param_dialog
        btns = {b.text(): b for b in d.findChildren(QPushButton)}
        click(btns["+ 줄 더하기"]); click(btns["+ 줄 더하기"])
        for row, (name, expr) in enumerate((("dia", "60"), ("hgt", "dia*0.75"))):
            for col, val in ((0, name), (1, expr)):
                type_cell(tb, row, col, val)
        shot("파라미터 표: dia = 60, hgt = dia*0.75 (값 칸이 바로 계산됨)", d)
        ok_btn = [b for b in d.findChildren(QPushButton) if b.text() in ("OK", "확인", "&OK")][0]
        click(ok_btn)
    edit_in_dialog(500, fill_params)
    click(tool_button("params"))
    ok("파라미터 표 계산", w.env.get("hgt") == 45.0, f"env={w.env}")

    # ── 3. 돌출 치수 칸에 =dia, =hgt 를 키보드로 넣고 [적용] 누르기 ──
    item = [it for it in w.tree.findItems("돌출.1", Qt.MatchContains | Qt.MatchRecursive)][0]
    click(w.tree.viewport(), w.tree.visualItemRect(item).center())
    edits = {le.parent().parent().layout().labelForField(le.parent()).text() if le.parent() and le.parent().parent() and hasattr(le.parent().parent().layout(), "labelForField") and le.parent().parent().layout().labelForField(le.parent()) else "": le
             for le in w.prop_form_holder.findChildren(QLineEdit)}
    for lab, val in (("지름", "=dia"), ("돌출 길이", "=hgt")):
        le = edits[lab]; click(le); QTest.keyClick(le, Qt.Key_A, Qt.ControlModifier); QTest.keyClicks(le, val)
    shot("돌출 치수 칸에 「=dia」「=hgt」 입력")
    click([b for b in w.prop_form_holder.findChildren(QPushButton) if "적용" in b.text()][0])
    bb = w.built[0][0].val().BoundingBox()
    ok("치수 칸 식(=dia, =hgt) 적용", abs(bb.xlen - 60) < 1e-3 and abs(bb.zlen - 45) < 1e-3, f"{bb.xlen:.1f} x {bb.zlen:.1f}")

    # ── 4. 모서리 고르기 → 윗면 둘레 모서리를 3D 에서 눌러 필렛 ──
    click(tool_button("sel_edge")); QTest.qWait(300)
    click(tool_button("iso")); QTest.qWait(300)  # 등각 보기(화면 맞춤)
    zt = bb.zmax
    click_edge(0, lambda e: e.geomType() == "CIRCLE" and abs(e.Center().z - zt) < 1e-3)
    ok("3D 에서 윗면 모서리 누르기", len(w.sel_items) == 1 and w.sel_items[0][1] == "edge", w.st_sel.text())
    shot("[모서리 고르기] 후 윗면 둘레를 마우스로 누름(주황)")
    click(tool_button("fillet"))
    f = w.doc["parts"][0]["features"][-1]
    ok("고른 모서리에 필렛", f["type"] == "fillet" and len(f["params"]["edges"]) == 1 and not w.built[0][1])
    le = [le for le in w.prop_form_holder.findChildren(QLineEdit)][0]
    click(le); QTest.keyClick(le, Qt.Key_A, Qt.ControlModifier); QTest.keyClicks(le, "6")
    click([b for b in w.prop_form_holder.findChildren(QPushButton) if "적용" in b.text()][0])
    faces = w.built[0][0].val().Faces()
    ok("필렛 R6 — 윗면만 둥글고 바닥은 그대로", sum(1 for x in faces if x.geomType() == "TORUS") == 1, f"면 {len(faces)}개")
    shot("필렛 R6 (윗면 둘레만)")

    # ── 5. 바닥 둘레는 모따기 ──
    zb = w.built[0][0].val().BoundingBox().zmin
    click(tool_button("front")); QTest.qWait(300)
    click_edge(0, lambda e: e.geomType() == "CIRCLE" and abs(e.Center().z - zb) < 1e-3)
    click(tool_button("chamfer"))
    ok("바닥 모서리 모따기", w.doc["parts"][0]["features"][-1]["type"] == "chamfer" and not w.built[0][1])
    click(tool_button("iso")); QTest.qWait(300); shot("바닥 둘레 모따기")

    # ── 6. 파라미터 dia 60 → 90 바꾸면 필렛 · 모따기가 같은 모서리를 다시 찾는가(면·모서리 참조 유지) ──
    def change_dia():
        d, tb, rows = w._param_dialog
        type_cell(tb, 0, 1, "90"); shot("파라미터 dia 60 → 90", d)
        click([b for b in d.findChildren(QPushButton) if b.text() in ("OK", "확인", "&OK")][0])
    edit_in_dialog(500, change_dia)
    click(tool_button("params"))
    bb2 = w.built[0][0].val().BoundingBox(); faces = w.built[0][0].val().Faces()
    ok("dia 90 → 필렛 · 모따기 오류 없이 따라옴", not w.built[0][1] and abs(bb2.xlen - 90) < 1e-3 and abs(bb2.zlen - 67.5) < 1e-3
       and sum(1 for x in faces if x.geomType() == "TORUS") == 1 and sum(1 for x in faces if x.geomType() == "CONE") == 1,
       f"{bb2.xlen:.1f} x {bb2.zlen:.1f}, 오류 {w.built[0][1]}")
    shot("dia 90: 필렛 · 모따기 그대로 따라옴")

    # ── 6b. 윗면을 3D 에서 눌러 고르고 → [면 위 스케치] → 스케치 화면에서 마우스로 원 그리기 → [포켓] ──
    click(tool_button("sel_face")); QTest.qWait(300); click(tool_button("iso")); QTest.qWait(300)
    s0 = w.built[0][0].val(); zt = s0.BoundingBox().zmax
    top = max(s0.Faces(), key=lambda f: f.Center().z)
    c = top.Center(); click(w.vtkw, screen_of((c.x + 5, c.y - 5, c.z)))
    ok("3D 에서 윗면 누르기", w.sel_items and w.sel_items[0][1] == "face", w.st_sel.text())
    shot("[면 고르기] 후 윗면을 누름")
    vol0 = s0.Volume()

    def draw_on_face():
        e = w._sketch_editor
        QTest.qWait(400)
        cv = e.canvas
        b = [x for x in e.tool_btns.buttons() if x.property("tool") == "circle"][0]; click(b)
        for x, y in ((15, 0), (25, 0)):
            p = cv.to_s(x, y).toPoint(); QTest.mouseMove(cv, p); QTest.mouseClick(cv, Qt.LeftButton, Qt.NoModifier, p); QTest.qWait(200)
        shot("면 위 스케치: 바탕(회색)은 윗면 테두리, 원을 마우스로 그림", e)
        okb = [x for x in e.findChildren(QPushButton) if x.text() in ("OK", "확인", "&OK")]
        click(okb[0]) if okb else e.accept()
    edit_in_dialog(800, draw_on_face)
    click_tab(0); click(tool_button("sketch_face"))
    sk = w.doc["parts"][0]["features"][-1]
    ok("면 위 스케치 저장(면 참조)", sk["type"] == "sketch" and isinstance(sk["params"]["plane"], dict) and sk["params"]["sk"]["circles"],
       str(sk["params"]["plane"].get("face", {}).get("ext") if isinstance(sk["params"]["plane"], dict) else sk["params"]["plane"]))
    click_tab(1); click(tool_button("pocket"))
    import hutia_partdesign_ui as _PDU  # 새 포켓은 값 창이 뜬다 — 확인까지 눌러 문서에 저장된 결과를 본다
    _d = getattr(_PDU.attach(w), "dialog", None)
    if _d is not None:
        QTest.qWait(_PDU.PREVIEW_MS + 250); _d.buttons.button(_d.buttons.StandardButton.Ok).click(); QTest.qWait(300)
    v1 = w.built[0][0].val().Volume()
    ok("윗면 원 → 포켓(안쪽으로 파임)", not w.built[0][1] and v1 < vol0 - 100, f"{vol0:,.0f} → {v1:,.0f}")
    shot("[포켓] — 윗면에서 아래로 파임")

    # ── 7. 착즙기 4부품 예제 → 피치 · 드럼 지름 바꾸기 ──
    click_menu("file", "demo"); QTest.qWait(300)
    ok("착즙기 4부품(파라미터 표 하나로) 만들기", all(b[0] is not None and not b[1] for b in w.built) and not w.mate_errs,
       " · ".join(f"{p['name']} {b[0].val().Volume():,.0f}" for p, b in zip(w.doc["parts"], w.built)))
    shot("예제: 착즙기 4부품(드럼 · 스트레이너 · 스크류 · 뚜껑) + 조립 구속 6개")
    vol_s = w.built[2][0].val().Volume()

    def change(names_vals, label):
        def go():
            d, tb, rows = w._param_dialog
            for name, val in names_vals:
                r = [i for i, x in enumerate(rows) if x["name"] == name][0]
                type_cell(tb, r, 1, val)
            shot(label, d)
            click([b for b in d.findChildren(QPushButton) if b.text() in ("OK", "확인", "&OK")][0])
        return go
    edit_in_dialog(500, change([("pitch", "10")], "피치 14 → 10"))
    click(tool_button("params"))
    ok("피치 14→10: 스크류만 바뀌고 오류 없음", abs(w.built[2][0].val().Volume() - vol_s) > 1 and not any(b[1] for b in w.built) and not w.mate_errs,
       f"스크류 {vol_s:,.0f} → {w.built[2][0].val().Volume():,.0f}")
    lid_z0 = w.doc["parts"][3]["placement"]["z"]
    edit_in_dialog(500, change([("drum_h", "screw_h + 35")], "드럼 높이 = screw_h + 35"))
    click(tool_button("params"))
    lid_z1 = w.doc["parts"][3]["placement"]["z"]
    ok("드럼 높이 바꾸면 뚜껑이 조립 구속으로 따라 올라감", abs((lid_z1 - lid_z0) - 15) < 1e-3 and not any(b[1] for b in w.built) and not w.mate_errs,
       f"뚜껑 z {lid_z0:.1f} → {lid_z1:.1f}")
    shot("드럼 높이 +15 → 뚜껑이 따라 올라감(조립 구속 기록)")

    # ── 7b. 아래 「말로 고치기」 줄을 마우스로 누르고 「드럼 벽 두께 4로」 입력 → Enter ──
    if w.cmdbar is not None:
        ed = w.cmdbar.edit; click(ed)
        # 한글은 키 이벤트가 아니라 입력기(IME)가 글자를 넘겨준다 — 같은 길(QInputMethodEvent)로 한 글자씩 넣는다
        from PySide6.QtGui import QInputMethodEvent
        for ch in "드럼 벽 두께 4로":
            ev = QInputMethodEvent(); ev.setCommitString(ch); QApplication.sendEvent(ed, ev); QTest.qWait(30)
        QTest.qWait(400)
        shot("말로 고치기: 「드럼 벽 두께 4로」 — 바뀔 곳 미리 보기")
        QTest.keyClick(ed, Qt.Key_Return); QTest.qWait(600)
        sh = [f for f in w.doc["parts"][0]["features"] if f["type"] == "shell"][0]
        ok("말로 고치기 → 드럼 벽 두께 4", M.resolve(sh["params"]["t"], w.env) == 4.0 or w.env.get("wall") == 4.0, f"t={sh['params']['t']} wall={w.env.get('wall')}")
        shot("말로 고치기 실행 → 다시 만들어짐")

    # ── 8. 내보내기(STEP) 메뉴 → 다시 읽어 검사 ──
    p = os.path.join(OUT, "스크류.step")
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (p, ""))  # 저장 창 대신 경로만(창 자체는 OS 것이라)
    w.cur_part = 2; click_menu("file", "export")
    import cadquery as cq
    r = cq.importers.importStep(p).val()
    ok("파일 → 내보내기 STEP 다시 읽기", r.isValid() and abs(r.Volume() - w.built[2][0].val().Volume()) < 1, f"{r.Volume():,.0f} mm³")

    # GIF 로 묶기
    from PIL import Image
    ims = [Image.open(f).convert("RGB").resize((1152, 720)) for f in frames]
    ims[0].save(os.path.join(OUT, "hutia05_model_test.gif"), save_all=True, append_images=ims[1:], duration=1600, loop=0)
    print("GIF", os.path.join(OUT, "hutia05_model_test.gif"), len(frames), "장")
    print("ALL PASS" if not bad else f"{bad} FAIL", flush=True)
    app.exit(1 if bad else 0)


QTimer.singleShot(300, run)
sys.exit(app.exec())
