# 휴티아 화면 자가시험(0.5.1 — 착즙기 4부품 예제 기준) — 창을 띄워 주요 동작을 차례로 눌러 보고, 창 하나만 찍는다.
# 예제: 드럼 · 스트레이너 · 스크류 · 뚜껑, 치수는 파라미터 표(pitch · screw_d · gap · wall · strainer_d · drum_d …)의 식으로 묶여 있다.
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QLineEdit
from PySide6.QtCore import QTimer
import hutia_app as H
import hutia_model as M

out_dir = sys.argv[1] if len(sys.argv) > 1 else tempfile.gettempdir()
os.makedirs(out_dir, exist_ok=True)
bad = 0
def ok(n, c, m=""):
    global bad
    if not c: bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)

H._step_patch()
app = QApplication(sys.argv); app.setStyleSheet(H.STYLE)
w = H.Hutia(); w.show(); app.processEvents()

NAMES = ["드럼", "스트레이너", "스크류", "뚜껑"]
D, ST, SC, LID = range(4)

def param(name, expr=None):
    r = next(r for r in w.doc["params"] if r["name"] == name)
    if expr is not None:
        r["expr"] = str(expr)
    return r["expr"]

def vol(i):
    return w.built[i][0].val().Volume()

def width(i):
    return w.built[i][0].val().BoundingBox().xlen

def errs():
    return sum(len(b[1]) for b in w.built) + len(w.param_errs) + len(w.mate_errs)

def run():
    w.load_demo(); app.processEvents()
    ok("예제 4부품 만들기(오류 없음)", [p["name"] for p in w.doc["parts"]] == NAMES and errs() == 0 and all(b[0] is not None for b in w.built),
       " · ".join(f"{n} {vol(i):,.0f}" for i, n in enumerate(NAMES)))
    ok("드럼 폭 = drum_d(78)", abs(width(D) - 78) < 0.5 and w.env.get("drum_d") == 78, f"폭 {width(D):.1f}")
    vd, vst, vs = vol(D), vol(ST), vol(SC)

    # 파라메트릭: drum_d 식을 숫자 100으로 → 드럼 · 뚜껑이 따라오고 스트레이너는 그대로
    w.push_undo(); param("drum_d", "100"); w.rebuild_all(); app.processEvents()
    vd2 = vol(D)
    ok("파라미터 drum_d 78→100 다시 만들기", errs() == 0 and abs(width(D) - 100) < 0.5 and vd2 > vd and abs(vol(ST) - vst) < 1,
       f"드럼 폭 {width(D):.1f} · 부피 {vd:,.0f}→{vd2:,.0f}")
    ok("뚜껑도 따라옴(drum_d/2 + 2)", abs(width(LID) - 104) < 0.5, f"뚜껑 폭 {width(LID):.1f}")
    w.undo(); app.processEvents()
    ok("되돌리기(Ctrl+Z)", abs(vol(D) - vd) < 1 and param("drum_d") == "strainer_d + 30")
    w.redo(); app.processEvents()
    ok("다시 하기(Ctrl+Y)", abs(vol(D) - vd2) < 1)
    w.undo(); app.processEvents()

    # 식 따라가기: 틈(gap) 1.5→3 → 스트레이너 지름 · 드럼 지름(strainer_d + 30)이 같이 커진다
    w.push_undo(); param("gap", "3"); w.rebuild_all(); app.processEvents()
    ok("gap 1.5→3 → 스트레이너 · 드럼이 식으로 따라옴", errs() == 0 and abs(width(ST) - 51) < 0.5 and abs(width(D) - 81) < 0.5,
       f"스트레이너 {width(ST):.1f} · 드럼 {width(D):.1f}")
    w.undo(); app.processEvents()

    # 스크류 피치 14→10(스윕 나선 날)
    w.push_undo(); param("pitch", "10"); w.rebuild_all(); app.processEvents()
    ok("스크류 피치 14→10 다시 만들기", errs() == 0 and abs(vol(SC) - vs) > 1, f"{vs:,.0f}→{vol(SC):,.0f}")
    w.undo(); app.processEvents()

    # 속성 창: 드럼 축 구멍(숫자 치수) 고르면 치수 칸이 뜬다
    hole = next(f for f in w.doc["parts"][D]["features"] if f.get("name") == "축 구멍")
    sel = ("feat", D, hole["id"]); w.sel_feature = (D, hole["id"]); w.show_props(sel); app.processEvents()
    n = len(w.prop_form_holder.findChildren(QDoubleSpinBox)) + len(w.prop_form_holder.findChildren(QLineEdit))
    ok("속성 창 치수 칸", n >= 3, f"{n}칸")

    # 작업 추가 · 오류 표시: 너무 큰 필렛은 그 작업만 빨갛게
    w.cur_part = D; w.add_feature("fillet"); w.doc["parts"][D]["features"][-1]["params"]["r"] = 999; w.rebuild_all()
    ok("잘못된 치수는 그 작업만 빨갛게(오류 표시)", len(w.built[D][1]) == 1 and w.built[D][0] is not None)
    w.undo(); app.processEvents()
    ok("되돌리면 오류 없음", errs() == 0)

    # 저장 · 열기(파라미터 · 조립 구속 · 태그가 그대로)
    p = os.path.join(tempfile.gettempdir(), "hutia_test.hutia")
    M.save(w.doc, p); d = M.load(p)
    ok(".hutia 저장·열기", [x["name"] for x in d["parts"]] == NAMES and len(d["params"]) == len(w.doc["params"])
       and len(d.get("mates", [])) == len(w.doc.get("mates", []))
       and any(f.get("tag", {}).get("key") == "리브" for f in d["parts"][D]["features"]))
    w.file_open(p); app.processEvents()
    ok("저장한 파일 다시 열면 같은 모양", errs() == 0 and abs(vol(D) - vd) < 1 and abs(vol(SC) - vs) < 1)
    for ext in ("step", "igs", "stl"):
        q = os.path.join(tempfile.gettempdir(), "hutia_test." + ext); M.export(w.built[SC][0], q)
        ok("내보내기 " + ext.upper(), os.path.getsize(q) > 1000)

    # 조립: 구속대로 놓인 상태 · 간섭 · 같은 축
    pl = w._placed_solids()
    rep = {(i, j): v for i, j, v in M.interference_report(pl)}
    ok("조립 구속으로 놓기(스크류가 드럼 축 위)", abs(pl[SC].val().BoundingBox().center.x - pl[D].val().BoundingBox().center.x) < 0.5
       and abs(pl[SC].val().BoundingBox().center.y - pl[D].val().BoundingBox().center.y) < 0.5)
    ok("간섭 검사(드럼 ↔ 스크류 겹침 없음)", rep[(D, SC)] < 1e-3, f"{rep[(D, SC)]:.3f}")
    w.doc["parts"][SC]["placement"]["z"] -= 30
    rep2 = {(i, j): v for i, j, v in M.interference_report(w._placed_solids())}
    ok("간섭 검사(스크류를 30 내림 → 드럼 바닥과 겹침)", rep2[(D, SC)] > 1, f"{rep2[(D, SC)]:,.0f} mm3")
    w.doc["parts"][SC]["placement"]["x"] += 17
    M.constrain_coaxial(w.doc, D, SC, w._placed_solids())
    pl = w._placed_solids()
    ok("같은 축 맞추기", abs(pl[SC].val().BoundingBox().center.x - pl[D].val().BoundingBox().center.x) < 0.5)
    w.rebuild_all(); app.processEvents()
    ok("다시 만들면 구속대로 돌아옴", (rep3 := {(i, j): v for i, j, v in M.interference_report(w._placed_solids())})[(D, SC)] < 1e-3)

    # 도면
    for ext in ("pdf", "dxf"):
        q = os.path.join(out_dir, "드럼_도면." + ext); M.export_drawing(w.built[D][0], q, part_name="드럼")
        ok("3면도 " + ext.upper(), os.path.getsize(q) > 2000)

    # 고르기(면) · 트리 강조
    w.set_pick("face"); w.view_iso(); app.processEvents()
    sz = w.vtkw.size(); w.pick(sz.width() // 2, sz.height() // 2)
    ok("면 고르기", w.st_sel.text() != "", w.st_sel.text())
    from PySide6.QtWidgets import QTreeWidgetItemIterator
    rib = next(f for f in w.doc["parts"][D]["features"] if f.get("name") == "리브")
    it = QTreeWidgetItemIterator(w.tree); item = None
    while it.value():
        if it.value().data(0, H.Qt.UserRole) == ("feat", D, rib["id"]):
            item = it.value(); break
        it += 1
    w.on_tree_click(item); app.processEvents()
    ok("트리(드럼 리브) 누르면 3D 강조", item is not None and len(w.hl_actors) > 0, item.text(0) if item else "트리에 없음")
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
