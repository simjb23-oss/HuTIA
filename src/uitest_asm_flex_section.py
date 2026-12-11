# 함께 고정 · 유연 하위 조립 · 단면 더 화면 시험 (박철중 2026-12-11) — 실제 창을 띄운다. python uitest_asm_flex_section.py
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("HUTIA_SRC", r"C:\hutia_run\hu-cad\src")
sys.path[:0] = [HERE, SRC]
import faulthandler; faulthandler.dump_traceback_later(280, exit=True)
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
from PySide6.QtCore import Qt
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
import hutia_model as M, hutia_app as H, hutia_assembly as A, hutia_asm_sub as S
import hutia_asm_flex, hutia_asm_section

ok = 0; bad = []


def check(name, cond, more=""):
    global ok
    ok += bool(cond)
    if not cond:
        bad.append(name)
    print(("통과 " if cond else "실패 ") + name + (f"  {more}" if more else ""), flush=True)


def box(name, w_, h_, d_, **pl):
    p = M.new_part(name); M.new_feature(p, "pad", profile="rect", w=w_, h=h_, depth=d_); p["placement"].update(pl); return p


app = QApplication(sys.argv)
w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; app.processEvents()
P = w.asm_panel
F = hutia_asm_flex.install(w); X = hutia_asm_section.install(w)
btn = lambda key: w.findChild(QPushButton, key)
check("단추: 함께 고정 · 풀기 · 유연↔강체", all(btn(k) is not None for k in ("ft_make", "ft_free", "grp_flex")))
check("단추: 단면 더(고른 면 · 반대쪽 · 저장 · 불러오기 · DXF · 끄기)",
      all(btn(k) is not None for k in ("sec_face", "sec_flip", "sec_save", "sec_load", "sec_dxf", "sec_off_btn")))
check("두 번 붙여도 하나", hutia_asm_flex.install(w) is F and hutia_asm_section.install(w) is X)

w.file_new() if hasattr(w, "file_new") else None
w.doc = dict(M.new_doc(), parts=[box("바닥", 100, 100, 10), box("기둥", 10, 10, 30, x=30.0, z=40.0), box("팔", 30, 10, 5, x=50.0, z=80.0),
                                 box("덮개", 20, 20, 4, x=-40.0, z=5.0)])
w.rebuild_all(reset=True); app.processEvents()
ix = lambda n: S._ix(w.doc, n)
pl = lambda n: tuple(round(w.doc["parts"][ix(n)]["placement"][k], 4) for k in ("x", "y", "z"))
rel = lambda a_, b_: tuple(round(pl(b_)[k] - pl(a_)[k], 4) for k in range(3))
r0 = rel("기둥", "팔")


def tree_texts():
    out = []

    def walk(it):
        out.append(it.text(0))
        for k in range(it.childCount()):
            walk(it.child(k))
    for k in range(w.tree.topLevelItemCount()):
        walk(w.tree.topLevelItem(k))
    return out


# 1 함께 고정 — 3D 에서 둘 고르고 단추
w.sel_items = [(ix("기둥"), "face", 0), (ix("팔"), "face", 0)]
btn("ft_make").click(); app.processEvents()
check("함께 고정 단추 → 묶음 생김", w.doc.get("fix_together") == [{"name": "함께 고정.1", "parts": ["기둥", "팔"]}], str(w.doc.get("fix_together")))
check("트리 줄에 ⛓ 함께 고정.1", sum("⛓ 함께 고정.1" in t for t in tree_texts()) == 2, str([t for t in tree_texts() if "⛓" in t]))
A.add(w.doc, "fix", None, "바닥"); A.add(w.doc, "stack", "바닥", "기둥"); w.rebuild_all(); app.processEvents()
check("밖 구속이 기둥을 바닥에 붙이면 팔도 따라옴", abs(pl("기둥")[2] - 10.0) < 1e-6 and rel("기둥", "팔") == r0, f"{pl('기둥')} {pl('팔')}")
w.push_undo(); n_undo = len(w.undo_stack)
w.sel_items = [(ix("팔"), "face", 0)]; btn("ft_free").click(); app.processEvents()
check("풀기 단추 → 묶음 없어짐 · 트리 표시 사라짐", not w.doc.get("fix_together") and not any("⛓" in t for t in tree_texts()))
if hasattr(w, "undo"):
    w.undo(); app.processEvents()
    check("되돌리기로 묶음 돌아옴", bool(w.doc.get("fix_together")), str(w.doc.get("fix_together")))
    F.free("팔")

# 2 유연 하위 조립
P.sub.make_group("팔 묶음", ["기둥", "팔"]); app.processEvents()
gi = None
for k in range(w.tree.topLevelItemCount()):
    root = w.tree.topLevelItem(k)
    for j in range(root.childCount()):
        d = root.child(j).data(0, Qt.UserRole)
        if d and d[0] == "group" and d[2] == "팔 묶음":
            gi = root.child(j)
check("트리에 하위 조립 줄", gi is not None)
if gi is not None:
    w.tree.setCurrentItem(gi)
btn("grp_flex").click(); app.processEvents()
check("유연 단추 → flexible", S.group(w.doc, "팔 묶음").get("flexible") is True)
check("트리 줄에 「유연 하위 조립」", any("유연 하위 조립" in t for t in tree_texts()), str([t for t in tree_texts() if "팔 묶음" in t]))
z_arm = pl("팔")[2]; w.doc["parts"][ix("기둥")]["placement"]["z"] = 50.0; w.rebuild_all(); app.processEvents()
check("유연: 기둥만 구속대로 내려오고 팔은 그대로", abs(pl("기둥")[2] - 10.0) < 1e-6 and pl("팔")[2] == z_arm, f"{pl('기둥')} {pl('팔')} (팔 전 {z_arm})")
F.toggle_flex("팔 묶음"); app.processEvents()
w.doc["parts"][ix("기둥")]["placement"]["z"] = 50.0; w.rebuild_all(); app.processEvents()
check("강체로 되돌리면 통째로(팔도 같이 −40)", abs(pl("기둥")[2] - 10.0) < 1e-6 and abs(pl("팔")[2] - (z_arm - 40.0)) < 1e-6, f"{pl('기둥')} {pl('팔')}")

# 3 단면 더 — 기둥의 +X 옆면을 골라 기운 아닌 면부터
s1 = M.placed(w.doc["parts"][ix("바닥")], w.built[ix("바닥")][0]).val()
fy = next(k for k, f in enumerate(s1.Faces()) if f.geomType() == "PLANE" and f.normalAt(f.Center()).y > 0.99)
w.sel_items = [(ix("바닥"), "face", fy)]; btn("sec_face").click(); app.processEvents()
info = X.info or {}
check("고른 면으로: 평면 y=50 · 법선 +Y", info and abs(info["o"][1] - 50.0) < 1e-6 and [round(v, 6) for v in info["n"]] == [0.0, 1.0, 0.0], str(info.get("o")))
X.off.setValue(-50.0); app.processEvents(); info = X.info
check("옮김 −50 → y=0 에서 바닥 · 기둥 · 팔 · 덮개 잘림", info["o"][1] == 0.0 and set(info["parts"]) == {"바닥", "기둥", "팔", "덮개"}, str(info["parts"]))
check("바닥 단면 넓이 100×10", abs(info["area"]["바닥"] - 1000.0) < 1e-3, str(info["area"]))
clips = [a_.GetMapper().GetClippingPlanes().GetNumberOfItems() if a_.GetMapper().GetClippingPlanes() else 0 for a_ in w.actors]
check("모든 부품 배우에 자르는 평면 1개", clips and set(clips) == {1}, str(set(clips)))
check("자른 면 그림(부품 수만큼 이상)", len(X.caps) >= 4, str(len(X.caps)))
n0 = X.caps[0].GetPosition(); X.flip(); app.processEvents(); n1 = X.caps[0].GetPosition()
check("반대쪽: 자른 면 띄움 방향이 뒤집힘", n0[1] * n1[1] < 0, f"{n0} → {n1}")
X.thk.setValue(6.0); app.processEvents(); info = X.info
clips = {a_.GetMapper().GetClippingPlanes().GetNumberOfItems() for a_ in w.actors}
check("두께 6: 평면 둘 · 배우마다 자르는 평면 2개", info["planes"] == 2 and clips == {2}, f"{info['planes']} {clips}")
w.refresh_view(); app.processEvents()
clips = {a_.GetMapper().GetClippingPlanes().GetNumberOfItems() if a_.GetMapper().GetClippingPlanes() else 0 for a_ in w.actors}
check("화면 다시 그려도 자르기 남음", clips == {2}, str(clips))
btn("sec_save").click(); app.processEvents()
check("저장 → 문서 sections · 목록", [s["name"] for s in w.doc.get("sections", [])] == ["단면.1"] and X.saved.currentText() == "단면.1"
      and w.doc["sections"][0]["t"] == 6.0)
fd = os.path.join(tempfile.mkdtemp(), "sec.dxf"); X.export_dxf(fd)
check("DXF 내보내기 파일", os.path.exists(fd) and os.path.getsize(fd) > 1000, fd)
btn("sec_off_btn").click(); app.processEvents()
clips = {a_.GetMapper().GetClippingPlanes().GetNumberOfItems() if a_.GetMapper().GetClippingPlanes() else 0 for a_ in w.actors}
check("끄기: 자르기 · 자른 면 없음", X.cur is None and clips == {0} and not X.caps)
btn("sec_load").click(); app.processEvents()
check("불러오기: 저장한 두께 단면 다시", X.cur is not None and X.info["planes"] == 2 and abs(X.info["o"][1]) < 1e-6, str(X.info and X.info["o"]))

# 4 기운 면: 덮개를 X 둘레 30° 돌리고 그 윗면으로
w.doc["parts"][ix("덮개")]["placement"]["rx"] = 30.0; w.rebuild_all(); app.processEvents()
s4 = M.placed(w.doc["parts"][ix("덮개")], w.built[ix("덮개")][0]).val()
ft = max(range(len(s4.Faces())), key=lambda k: s4.Faces()[k].normalAt(s4.Faces()[k].Center()).z if s4.Faces()[k].geomType() == "PLANE" else -9)
w.sel_items = [(ix("덮개"), "face", ft)]; X.thk.setValue(0.0); btn("sec_face").click(); app.processEvents()
nz = X.info["n"]
check("기운 면 → 기운 단면(법선 z = cos30°)", abs(abs(nz[2]) - 0.8660254) < 1e-4, str(nz))

# 5 축 [단면] 을 켜면 단면 더는 꺼짐
P.section(True, axis="Y"); app.processEvents()
check("축 단면 켜면 단면 더 꺼짐", X.cur is None and P.sec_on)
P.section(False); app.processEvents()
check("상태줄에 오류 없음", "실패" not in w.statusBar().currentMessage() and "✗" not in w.statusBar().currentMessage(), w.statusBar().currentMessage())

print(f"결과: {ok}개 통과 · {len(bad)}개 실패")
sys.stdout.flush(); os._exit(1 if bad else 0)
