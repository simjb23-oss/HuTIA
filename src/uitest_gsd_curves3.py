"""3D 원 · 꺾은선 · 등매개 곡선 화면 시험(조태산 2026-12-11) — 실제 창을 띄우고 「선 · 점 · 평면」 메뉴 단추로 만든다.
원본 src 에서: python uitest_gsd_curves3.py  (공유본에서 돌릴 땐 HUTIA_PATHS 에 ; 로 모듈 폴더들을 준다)"""
import os, sys, time
_paths = [p for p in os.environ.get("HUTIA_PATHS", "").split(";") if p]
if os.environ.get("HUTIA_SHARE"):   # 공유본: hu-cad\src + work\ 아래 모듈 폴더 모두(원본 src 에서 돌릴 땐 필요 없음)
    S = os.environ["HUTIA_SHARE"]; _paths.append(os.path.join(S, "hu-cad", "src"))
    for root, ds, fs in os.walk(os.path.join(S, "work")):
        ds[:] = [x for x in ds if not x.startswith(("__", ".", "venv", "out"))]
        if any(f.endswith(".py") for f in fs):
            _paths.append(root)
for d in reversed(_paths):
    sys.path.insert(0, d)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication.instance() or QApplication(sys.argv)
import hutia_app as A
import hutia_gsd_ui as GU
import hutia_gsd_curves3 as C3
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


t0 = time.time()
w = A.Hutia(); w.show(); app.processEvents()
C3.install(w); C3.install(w)   # 두 번 불러도 한 번만
names = [a.text() for a in w.gsd_wire_menu.actions()]
ok("선 · 점 · 평면 메뉴에 3D 원 · 꺾은선 · 등매개 곡선(한 번씩)", all(names.count(C3.NAMES[k]) == 1 for k in C3.NAMES), names[-5:])


def built(o):
    return w.gsd_built.get(o["id"], (None, "?")) if o else (None, "없음")


# 3D 원: 고른 것 없이 → 원점 XY R12
w.sel_items = []; w.gsd_pos = {}; w._extra_answer = {"radius": 12.0}
b = built(w.gsd_curves3["circle3d"]()); app.processEvents()
ok("3D 원(중심 · 반지름) R12 → 둘레 75.40", b[0] is not None and abs(b[0].Length() - 2 * 3.14159265 * 12) < 1e-3, b[1])
w._extra_answer = {"radius": 10.0, "start": 0.0, "end": 90.0}
b = built(w.gsd_curves3["circle3d"]())
ok("3D 원 호 0→90° → 길이 15.71", b[0] is not None and abs(b[0].Length() - 3.14159265 * 5) < 1e-3, b[1])

# 예제 부품 꼭짓점으로 세 점 원 · 꺾은선
w.file_open(os.path.join(os.path.dirname(GU.__file__), "..", "examples", "juicer_4parts.hutia")); app.processEvents()
vs = w.built[0][0].val().Vertices()
import numpy as np
P = [np.array(v.toTuple()) for v in vs]
pick = [0]
for i in range(1, len(P)):   # 서로 떨어지고 한 줄 위에 있지 않은 점 셋
    if len(pick) == 1 and np.linalg.norm(P[i] - P[pick[0]]) > 1:
        pick.append(i)
    elif len(pick) == 2 and np.linalg.norm(np.cross(P[pick[1]] - P[pick[0]], P[i] - P[pick[0]])) > 1:
        pick.append(i); break
ok("예제 부품에서 꼭짓점 셋 고름", len(pick) == 3, pick)
w.sel_items = [(0, "vertex", i) for i in pick]; w.gsd_pos = {}
w._extra_answer = {"full": True}
b = built(w.gsd_curves3["circle3d"]())
cen, r, _ = C3.circle_of_3pt(*[P[i] for i in pick])
ok("세 점 온 원 — 세 꼭짓점을 지남", b[0] is not None and abs(b[0].Length() - 2 * np.pi * r) < 1e-3, (b[1], round(r, 2)))
w.sel_items = [(0, "vertex", i) for i in pick]
w._extra_answer = {"radius": 0.0, "closed": True}
b = built(w.gsd_curves3["polyline"]())
per = sum(np.linalg.norm(P[pick[(k + 1) % 3]] - P[pick[k]]) for k in range(3))
ok("꺾은선(닫힘) — 세 꼭짓점 삼각형 둘레", b[0] is not None and abs(b[0].Length() - per) < 1e-6, (b[1], round(per, 2)))
w.sel_items = []; o = w.gsd_curves3["polyline"]()
ok("꺾은선: 점이 모자라면 안내만", o is None and "꺾은선" in w.statusBar().currentMessage())

# 등매개 곡선: 부품 면 하나(비율 0.5)
faces = w.built[0][0].val().Faces()
fi = max(range(len(faces)), key=lambda i: faces[i].Area())
w.sel_items = [(0, "face", fi)]; w.gsd_pos = {}; w._extra_answer = {"direction": "u", "at_pick": False, "ratio": 0.5}
b = built(w.gsd_curves3["isoparam"]())
ok("등매개 곡선(가장 큰 면, U 일정 · 비율 0.5)", b[0] is not None and sum(e.Length() for e in b[0].Edges()) > 0, b[1])
w.sel_items = []; o = w.gsd_curves3["isoparam"]()
ok("등매개 곡선: 면을 안 고르면 안내만", o is None and "등매개" in w.statusBar().currentMessage())

# 트리에 남아 다시 만들어도 같음
ids = [o_["id"] for o_ in w.doc.get("gsd", []) if o_["op"] in C3.NAMES] if isinstance(w.doc.get("gsd"), list) else []
w.rebuild_all() if hasattr(w, "rebuild_all") else None; app.processEvents()
again = [w.gsd_built.get(i, (None,))[0] is not None for i in ids]
ok("다시 만들기 뒤에도 그대로(곡면 작업 목록에 남음)", (not ids) or all(again), (len(ids), again))
for _ in range(20):
    app.processEvents(); time.sleep(0.05)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
