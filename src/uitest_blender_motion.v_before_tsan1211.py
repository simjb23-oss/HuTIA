"""칼날 회전 화면 시험(조태산 2026-12-11) — 실제 창에서 칼날 세트 + 1.5L 용기를 열고 조립 작업대 › 기구학 › [법칙 구동] 한 바퀴 → 영상.
   python uitest_blender_motion.py [결과 폴더]   (공유본에서 돌릴 땐 HUTIA_SHARE=<hutia_share>)"""
import os, sys, time
_paths = []
if os.environ.get("HUTIA_SHARE"):
    S = os.environ["HUTIA_SHARE"]; _paths.append(os.path.join(S, "hu-cad", "src"))
    for root, ds, fs in os.walk(os.path.join(S, "work")):
        ds[:] = [x for x in ds if not x.startswith(("__", ".", "venv", "out"))]
        if any(f.endswith(".py") for f in fs):
            _paths.append(root)
for d in reversed(_paths):
    sys.path.insert(0, d)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
from PySide6.QtTest import QTest
app = QApplication.instance() or QApplication(sys.argv)
import numpy as np
import hutia_blender_parts as B  # 이 폴더 새 판을 앱보다 먼저(앱이 src 를 길 맨 앞에 넣음)
import hutia_blender_motion as BM
import hutia_app as H
import hutia_model as M
import hutia_library as L
import hutia_kin as K
import hutia_blender_parts as B
import hutia_blender_motion as BM
import hutia_blender_jar as J
QMessageBox.warning = staticmethod(lambda *a, **k: None); QMessageBox.information = staticmethod(lambda *a, **k: None)
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_blender_motion")
os.makedirs(OUT, exist_ok=True)
res = []


def ok(name, cond, info=""):
    res.append(bool(cond)); print(("통과 " if cond else "실패 ") + name, info, flush=True)


t0 = time.time()
J.install(); BM.install()
doc = BM.with_jar(L.make("믹서기 칼날 세트", blade_n=6), L.make("믹서기 용기", 용량=1.5))
path = os.path.join(OUT, "blade_set_15L.hutia"); M.save(doc, path)
w = H.Hutia(); w.resize(1400, 900); w.show(); w.testing = True; QTest.qWait(300)
w.file_open(path); QTest.qWait(200)
nerr = sum(len(b[1]) for b in w.built)
ok("칼날 세트(6날) + 1.5L 용기 문서가 앱에서 열림 · 오류 0", len(w.doc["parts"]) == 8 and nerr == 0, ([p["name"] for p in w.doc["parts"]], nerr))
P = w.asm_panel; KT = P.kin; K2T = getattr(KT, "k2", None)
w.tabs.setCurrentIndex(w.wb_keys.index("wb_asm")); QTest.qWait(100); KT.fill()
ok("조립 작업대 › 조인트 목록에 「칼날 회전」", KT.lst.count() == 1 and "J1" in KT.lst.item(0).text(), KT.lst.item(0).text() if KT.lst.count() else None)
jid = BM.blade_joint(w.doc)["id"]
fr = KT.run(jid, 0.0, 90.0, 6, sync=True); QTest.qWait(50)
ok("구동 0→90° (6칸): 새 간섭 0", len(fr) == 7 and not any(f["hits"] for f in fr), [f["hits"] for f in fr if f["hits"]][:1])
lf = K2T.run_law(1.0, 24, sync=True); QTest.qWait(50)
ang = [f["vals"][jid][0] for f in lf]
ok("[법칙 구동] θ=360·t 한 바퀴 25칸 · 간섭 0", len(lf) == 25 and abs(ang[-1] - 360) < 1e-9 and not any(f["hits"] for f in lf) and K2T.stop is None,
   (len(lf), round(ang[-1], 1), K2T.state.text() if hasattr(K2T, "state") else ""))
# 그림이 실제로 돈다: 칼날 액터의 변환이 칸마다 바뀜
names = [p["name"] for p in w.doc["parts"]]
acts = [a for a, info in w.pick_index.items() if 0 <= info[0] < len(names) and names[info[0]] == "칼날"]
KT.show(lf[6]["T"]); m6 = acts[0].GetUserTransform().GetMatrix().GetElement(0, 1) if acts and acts[0].GetUserTransform() else None
ok("90° 칸 그림: 칼날 액터가 Z 축으로 90° 돎", m6 is not None and abs(abs(m6) - 1) < 1e-6, m6)
hous = [a for a, info in w.pick_index.items() if 0 <= info[0] < len(names) and names[info[0]] in ("베어링 하우징", "용기")]
ok("하우징 · 용기 그림은 그대로", all(a.GetUserTransform() is None or np.allclose(
    [a.GetUserTransform().GetMatrix().GetElement(r, c) for r in range(3) for c in range(3)], np.eye(3).ravel(), atol=1e-9) for a in hous))
nsee = BM.see_through(w); w.view_iso() if hasattr(w, "view_iso") else None; QTest.qWait(50)
ok("용기 반투명(안쪽 칼날이 보이게)", nsee >= 1, nsee)
v = K2T.video(fps=12, out=os.path.join(OUT, "칼날회전_1.5L"))
ok("영상 저장(MP4 · 없으면 GIF) · 25장", v and os.path.exists(v["path"]) and v["n"] == 25, v)
r = BM.spin(w.doc, w.built, steps=12)
ok("틈(회전 자취 ↔ 용기): 옆 ≥ 2 · 바닥 ≥ 1.5", r["ok"], (r["gap"]["msg"], round(r["gap"]["side"], 2), round(r["gap"]["bottom"], 2)))
KT.home(); QTest.qWait(100)
print(f"\n{sum(res)}/{len(res)} 통과 · {time.time() - t0:.1f}s")
sys.exit(0 if all(res) else 1)
