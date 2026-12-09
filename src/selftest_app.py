# 휴티아 화면 자가시험 — 창을 띄워 주요 동작을 차례로 눌러 보고, 창 하나만 찍는다.
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDoubleSpinBox
from PySide6.QtCore import QTimer
import hutia_app as H
import hutia_model as M

out_dir = sys.argv[1] if len(sys.argv) > 1 else tempfile.gettempdir()
bad = 0
def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

H._step_patch()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
w = H.Hutia(); w.show(); app.processEvents()

def run():
    w.load_demo(); app.processEvents()
    vd, vs = (b[0].val().Volume() for b in w.built)
    ok("예제 스크류+드럼 만들기", not any(b[1] for b in w.built), f"드럼 {vd:,.0f} 스크류 {vs:,.0f}")

    # 파라메트릭: 드럼 첫 돌출 지름 110→130 바꾸면 뒤 작업(속 비우기·구멍 패턴·구멍)이 모두 다시 만들어지는가
    f = w.doc["parts"][0]["features"][0]
    w.sel_feature = (0, f["id"]); w.show_props(("feat", 0, f["id"]))
    spins = [s for s in w.prop_form_holder.findChildren(QDoubleSpinBox)]
    sel = ("feat", 0, f["id"])
    edits = {k: None for k in []}
    f2 = dict(f["params"])
    w.push_undo(); f["params"]["d"] = 130.0; w.rebuild_all(); app.processEvents()
    vd2 = w.built[0][0].val().Volume(); bb = w.built[0][0].val().BoundingBox()
    ok("치수 바꿔 다시 만들기(드럼 지름 110→130)", vd2 > vd and abs(bb.xlen - 130) < 0.5 and not w.built[0][1],
       f"부피 {vd:,.0f}→{vd2:,.0f}, 폭 {bb.xlen:.1f}")
    w.undo(); app.processEvents()
    ok("되돌리기(Ctrl+Z)", abs(w.built[0][0].val().Volume() - vd) < 1)
    w.redo(); app.processEvents()
    ok("다시 하기(Ctrl+Y)", abs(w.built[0][0].val().Volume() - vd2) < 1)
    w.undo()

    # 스크류 피치 14→10
    sf = [x for x in w.doc["parts"][1]["features"] if x["type"] == "screw"][0]
    w.push_undo(); sf["params"]["pitch"] = 10.0; w.rebuild_all()
    vs2 = w.built[1][0].val().Volume()
    ok("스크류 피치 14→10 다시 만들기", abs(vs2 - vs) > 1 and not w.built[1][1], f"{vs:,.0f}→{vs2:,.0f}")
    w.undo()

    # 속성 창의 [적용] 단추 경로
    w.show_props(sel)
    sb = w.prop_form_holder.findChildren(QDoubleSpinBox)
    ok("속성 창 치수 칸", len(sb) >= 5, f"{len(sb)}칸")

    # 작업 추가 · 오류 표시
    w.cur_part = 0; w.add_feature("fillet"); w.doc["parts"][0]["features"][-1]["params"]["r"] = 999; w.rebuild_all()
    ok("잘못된 치수는 그 작업만 빨갛게(오류 표시)", len(w.built[0][1]) == 1)
    w.undo()

    # 저장 · 열기
    p = os.path.join(tempfile.gettempdir(), "hutia_test.hutia")
    M.save(w.doc, p); d = M.load(p)
    ok(".hutia 저장·열기", len(d["parts"]) == 2 and d["parts"][1]["features"][1]["type"] == "screw")
    for ext in ("step", "igs", "stl"):
        q = os.path.join(tempfile.gettempdir(), "hutia_test." + ext); M.export(w.built[1][0], q)
        ok("내보내기 " + ext.upper(), os.path.getsize(q) > 1000)

    # 조립: 간섭 · 같은 축 · 맞붙이기
    rep = M.interference_report(w._placed_solids())
    ok("간섭 검사(스크류가 드럼 바닥에 3mm 떠 있음 → 겹침 없음)", rep and rep[0][2] < 1e-3, f"{rep[0][2]:.1f}")
    w.doc["parts"][1]["placement"]["z"] = -5; w.rebuild_all()
    rep = M.interference_report(w._placed_solids())
    ok("간섭 검사(바닥 뚫고 내려감 → 겹침)", rep[0][2] > 1, f"{rep[0][2]:,.0f} mm3")
    w.doc["parts"][1]["placement"]["x"] = 17
    M.constrain_coaxial(w.doc, 0, 1, w._placed_solids()); M.constrain_stack(w.doc, 0, 1, w._placed_solids())
    ok("같은 축 + 맞붙이기", abs(w.doc["parts"][1]["placement"]["x"]) < 0.5, str(w.doc["parts"][1]["placement"]))
    w.load_demo()

    # 도면
    for ext in ("pdf", "dxf"):
        q = os.path.join(out_dir, "드럼_도면." + ext); M.export_drawing(w.built[0][0], q, part_name="드럼")
        ok("3면도 " + ext.upper(), os.path.getsize(q) > 2000)

    # 고르기(면) · 트리 강조
    w.set_pick("face"); w.view_iso(); app.processEvents()
    sz = w.vtkw.size(); w.pick(sz.width() // 2, sz.height() // 2)
    ok("면 고르기", w.st_sel.text() != "", w.st_sel.text())
    item = w.tree.topLevelItem(0).child(1).child(1)
    w.on_tree_click(item); app.processEvents()
    ok("트리 누르면 3D 강조", w.hl_actor is not None, item.text(0))
    w.set_lang("en"); ok("영어 화면", w.tabs.tabText(1) == "Part Design"); w.set_lang("zh"); w.set_lang("ko")
    app.processEvents()
    w.save_window_shot(os.path.join(out_dir, "hutia_화면.png"))
    print("ALL PASS" if not bad else f"{bad} FAIL", flush=True)
    app.exit(1 if bad else 0)

def safe():
    try:
        run()
    except Exception:
        import traceback; traceback.print_exc(); app.exit(2)

QTimer.singleShot(300, safe)
sys.exit(app.exec())
