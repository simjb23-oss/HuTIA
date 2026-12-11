# 금형 패널 자가시험 (주철민) — engine/venv/Scripts/python.exe src/selftest_mold_ui.py [결과 폴더]
import sys, os, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
import cadquery as cq
import hutia_mold as HM
import hutia_mold_ui as MU

app = QApplication.instance() or QApplication(sys.argv)
app.setFont(QFont("Malgun Gothic", 9))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "mold_ui")
os.makedirs(OUT, exist_ok=True)
bad = 0


def ok(n, c, m=""):
    global bad
    if not c:
        bad += 1
    print(("OK   " if c else "FAIL ") + n, m, flush=True)


def cup(draft=3.0):
    w = cq.Workplane().rect(40, 40).extrude(20, taper=draft)
    return w.faces(">Z").workplane().rect(30, 30).cutBlind(-15, taper=draft)


def grooved(draft=3.0):
    body = cq.Workplane().circle(20).extrude(20, taper=draft)
    return body.cut(cq.Workplane().workplane(offset=8).circle(30).circle(16).extrude(4))


# 1) 색 나누기
c = cup(); fa = HM.draft_analysis(c); uc = HM.undercuts(c)
cls = MU.face_class(fa, uc)
ok("구배 준 컵: 초록 · 파랑만, 노랑 · 빨강 없음", set(cls.values()) <= {"cavity", "core", "cavity_flat", "core_flat"} and "cavity" in cls.values() and "core_flat" in cls.values(), str(sorted(set(cls.values()))))
cls0 = MU.face_class(HM.draft_analysis(cup(0.0)), [])
ok("구배 없는 컵: 벽은 노랑(구배 부족)", sum(v == "straight" for v in cls0.values()) == 8, str(sorted(cls0.values())))
g = grooved(); gfa = HM.draft_analysis(g); guc = HM.undercuts(g); gcls = MU.face_class(gfa, guc)
ok("홈 원통: 언더컷 면 빨강", sum(v == "undercut" for v in gcls.values()) >= 2 and all(MU.face_rgb(gfa, guc)[u["i"]] == MU.COLORS["undercut"] for u in guc), f"언더컷 {len(guc)}")
ok("문제 목록 글", len(MU.issues(gfa, guc, 1.0)) >= 2 and all("언더컷" in t for _, t in MU.issues(gfa, guc, 1.0) if _ in {u["i"] for u in guc}))

# 2) 패널: 분석 → 색 신호, 문제 목록 누르기 → 면 신호, 빼는 방향 바꾸면 코어/캐비티가 바뀜
p = MU.MoldPanel(None, get_shape=lambda: ("홈 원통", g)); p.resize(340, 640); p.show(); QTest.qWaitForWindowExposed(p)
got, faces = [], []
p.colorsReady.connect(got.append); p.faceClicked.connect(faces.append)
p.run()
ok("분석하면 모든 면 색이 나감", got and len(got[-1]) == len(g.val().Faces()), f"{len(got[-1]) if got else 0}/{len(g.val().Faces())}")
ok("문제 목록 채워짐", p.list.count() == len(MU.issues(gfa, guc, 1.0)), str(p.list.count()))
it = p.list.item(0); r = p.list.visualItemRect(it)
QTest.mouseClick(p.list.viewport(), Qt.LeftButton, Qt.NoModifier, r.center())
ok("목록 누르면 그 면 번호", faces == [it.data(Qt.UserRole)], str(faces))
p.grab().save(os.path.join(OUT, "1_panel.png"))
k = p.material.findData("POM"); p.material.setCurrentIndex(k)
ok("재질 POM → 수축률 2.0%", abs(p.shrink.value() - 2.0) < 1e-9)
pc = MU.MoldPanel(None, get_shape=lambda: ("컵", c)); col = []
pc.colorsReady.connect(col.append); pc.run(); up = MU.face_class(pc.fa, pc.uc)
pc.pull.setCurrentIndex(1); pc.run(); dn = MU.face_class(pc.fa, pc.uc)
swap = {"cavity": "core", "core": "cavity", "cavity_flat": "core_flat", "core_flat": "cavity_flat"}
ok("빼는 방향 −Z: 캐비티 ↔ 코어가 바뀜", all(dn[i] == swap.get(up[i], up[i]) for i in up), "")
pc.min_draft.setValue(5.0); pc.pull.setCurrentIndex(0); pc.run()
ok("최소 구배 5° → 3° 벽이 노랑", sum(v == "straight" for v in MU.face_class(pc.fa, pc.uc).values()) == 8)
cleared = []; pc.cleared.connect(lambda: cleared.append(1)); pc.clear()
ok("색 지우기 신호", cleared == [1] and pc.list.count() == 0)

# 3) 3D 색칠: 셀마다 그 면 색, 화면 밖 그림
pd = MU.poly_faces(g); MU.color_polydata(pd, MU.face_rgb(gfa, guc))
arr = pd.GetCellData().GetArray("mold_rgb"); fid = pd.GetCellData().GetArray("face")
want = MU.face_rgb(gfa, guc)
okc = all(tuple(int(v * 255) for v in want[int(fid.GetValue(k))]) == tuple(int(x) for x in arr.GetTuple3(k)) for k in range(pd.GetNumberOfCells()))
ok("삼각형마다 자기 면 색", okc and pd.GetNumberOfCells() > 50, f"cells={pd.GetNumberOfCells()}")
try:
    png = MU.render_png(g, want, os.path.join(OUT, "2_grooved_map.png"))
    MU.render_png(cup(0.0), MU.face_rgb(HM.draft_analysis(cup(0.0)), []), os.path.join(OUT, "3_cup_nodraft_map.png"))
    MU.render_png(c, MU.face_rgb(fa, uc), os.path.join(OUT, "4_cup_map.png"))
    ok("색 지도 그림(PNG)", os.path.getsize(png) > 5000, f"{os.path.getsize(png)}B")
except Exception as ex:
    ok("색 지도 그림(PNG)", False, repr(ex))

# 4) 내보내기: 수축 반영 코어 · 캐비티 STEP + 보고서, 부피 맞음
tmp = tempfile.mkdtemp(prefix="hutia_moldui_")
pc.material.setCurrentIndex(pc.material.findData("PP")); pc.min_draft.setValue(1.0)
r = pc.export(tmp)
vol = lambda f: abs(cq.importers.importStep(f).val().Volume())
k3 = 1.015 ** 3
part_v = c.val().Volume() * k3
def blk_of(r):   # 두 판을 합친 바깥 상자 = 금형 블록
    a = cq.importers.importStep(r["cavity"]).val().BoundingBox(); b = cq.importers.importStep(r["core"]).val().BoundingBox()
    return (max(a.xmax, b.xmax) - min(a.xmin, b.xmin)) * (max(a.ymax, b.ymax) - min(a.ymin, b.ymin)) * (max(a.zmax, b.zmax) - min(a.zmin, b.zmin))
blk_v = blk_of(r)
want_blk = (40 * 1.015 + 30) ** 2 * (20 * 1.015 + 30)
ok("블록 = 수축한 부품 + 사방 15mm (화면에 그린 부품이어도)", abs(blk_v - want_blk) / want_blk < 1e-3, f"{blk_v:.0f} vs {want_blk:.0f}")
s = vol(r["cavity"]) + vol(r["core"])
ok("STEP 둘 + 보고서", all(os.path.exists(r[k]) for k in ("cavity", "core", "report")) and r["pct"] == 1.5)
ok("코어 + 캐비티 = 블록 − 부품×1.015³", abs(s - (blk_v - part_v)) / blk_v < 1e-3, f"{s:.0f} vs {blk_v - part_v:.0f}")
md = open(r["report"], encoding="utf-8").read()
ok("보고서에 수축률 · 파일 이름", "수축률 1.5%" in md and os.path.basename(r["cavity"]) in md)
# 옆으로 빼는 부품: 컵을 +X 쪽으로 눕히고 빼는 방향 +X
side = cq.Workplane().add(c.val().rotate((0, 0, 0), (0, 1, 0), 90))
ps = MU.MoldPanel(None, get_shape=lambda: ("옆컵", side)); ps.pull.setCurrentIndex(4)
ps.run(); sc = MU.face_class(ps.fa, ps.uc)
ok("+X 로 빼면 옆으로 눕힌 컵도 초록 · 파랑만", set(sc.values()) <= {"cavity", "core", "cavity_flat", "core_flat"}, str(sorted(set(sc.values()))))
r2 = ps.export(tmp)
cav = cq.importers.importStep(r2["cavity"]).val().BoundingBox(); core = cq.importers.importStep(r2["core"]).val().BoundingBox()
ok("+X 금형: 캐비티는 +X 쪽, 코어는 −X 쪽(원래 방향으로 되돌림)", cav.xmin > core.xmin and cav.xmax > core.xmax and abs(cav.zlen - core.zlen) < 1e-3,
   f"cav x {cav.xmin:.1f}~{cav.xmax:.1f} · core x {core.xmin:.1f}~{core.xmax:.1f}")
s2 = vol(r2["cavity"]) + vol(r2["core"])
ok("+X 금형 부피도 맞음(블록 − 부품×1.015³)", abs(s2 - (blk_of(r2) - part_v)) / blk_of(r2) < 2e-3, f"{s2:.0f} vs {blk_of(r2) - part_v:.0f}")

print("결과:", "모두 통과" if bad == 0 else f"{bad}개 실패", flush=True)
sys.exit(1 if bad else 0)
