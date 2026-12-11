# 휴티아 기구학 2차 화면(조립 작업대 「기구학」 아래 「기구학 2」 묶음) — 김호철 2026-12-10, 곽두팔 msg_de8a8fda
#   붙이기: hutia_kin_ui.install 끝에서 한 줄. 계산은 hutia_kin2.
#   [구속→조인트] 조립 구속을 보고 조인트 제안(체크 목록) → [제안 넣기]
#   한계: 조인트 고르고 최소 · 최대(「없음」=한계 없음) → [한계 정하기]. 구동 · 법칙 구동 중 넘으면 그 앞 칸에서 멈추고 빨강 줄
#   법칙: 조인트 고르고 식(예: 360*t, 파라미터 표 이름 가능) → [법칙 넣기] → 끝 시각 · 칸 → [법칙 구동]
#   결과: [점 고르기](고른 면 가운데 = 센서) → [그래프](위치 · 속도 · 가속도 PNG · CSV + 궤적 선) · [쓸고 간 부피](STEP) · [영상 저장](MP4/GIF)
import os
import tempfile
import time

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QGroupBox, QGridLayout, QPushButton, QListWidget, QListWidgetItem, QLabel, QLineEdit,
                               QDoubleSpinBox, QSpinBox, QComboBox, QDialog, QVBoxLayout, QScrollArea)
import vtk

import hutia_kin as K
import hutia_kin2 as K2
import hutia_model as M



def _btn(key, txt, tip, fn):
    b = QPushButton(txt); b.setObjectName(key); b.setToolTip(tip); b.clicked.connect(lambda _=False: fn()); return b


class Kin2Tools:
    def __init__(self, kt):
        self.kt = kt; self.app = kt.app; self.props = []; self.last = []; self.lt = None; self.actors = []
        g = QGroupBox("기구학 2 — 구속→조인트 · 한계 · 법칙 구동 · 결과 · 영상"); gl = QGridLayout(g)
        gl.addWidget(_btn("kin_conv", "구속→조인트", "구속→조인트 — ① 이 단추: 조립 구속(같은 축 · 맞닿음 · 끼움)을 보고 조인트를 제안 ② 목록에서 넣을 것만 체크 ③ [제안 넣기]", self.convert), 0, 0, 1, 2)
        gl.addWidget(_btn("kin_conv_apply", "제안 넣기", "제안 넣기 — ① [구속→조인트] 로 제안 받기 ② 체크한 것만 ③ 이 단추: 조인트 목록에 더함", self.apply), 0, 2, 1, 2)
        self.pl = QListWidget(); self.pl.setObjectName("kin_props"); self.pl.setMaximumHeight(80); gl.addWidget(self.pl, 1, 0, 1, 4)
        self.which = QComboBox(); self.which.setObjectName("kin_lim_which"); self.which.addItem("값(각 · 거리)", False); self.which.addItem("원통 거리 쪽", True)
        self.which.setToolTip("한계 · 법칙을 걸 값 — 원통 조인트는 돌기(각)와 미끄럼(거리) 둘")
        self.lo = QLineEdit(); self.lo.setObjectName("kin_lo"); self.lo.setPlaceholderText("최소(빈칸=없음)"); self.lo.setToolTip("최소(° · mm) — 빈칸이면 한계 없음")
        self.hi = QLineEdit(); self.hi.setObjectName("kin_hi"); self.hi.setPlaceholderText("최대(빈칸=없음)"); self.hi.setToolTip("최대(° · mm) — 빈칸이면 한계 없음")
        gl.addWidget(self.which, 2, 0); gl.addWidget(self.lo, 2, 1); gl.addWidget(self.hi, 2, 2)
        gl.addWidget(_btn("kin_lim", "한계 정하기", "한계 정하기 — ① 조인트 목록에서 고르기 ② 최소 · 최대 ③ 이 단추: 구동 중 넘으면 멈추고 알림", self.set_limit), 2, 3)
        self.law = QLineEdit("360*t"); self.law.setObjectName("kin_law"); self.law.setToolTip("시간 t(초)의 식 — 예: 360*t, 10*sin(2*pi*t), rpm*6*t(파라미터 표 이름)")
        self.t1 = QDoubleSpinBox(); self.t1.setObjectName("kin_t1"); self.t1.setRange(0.01, 3600); self.t1.setValue(1.0); self.t1.setSuffix(" s"); self.t1.setToolTip("법칙 구동 끝 시각(0초부터)")
        self.lsteps = QSpinBox(); self.lsteps.setObjectName("kin_lsteps"); self.lsteps.setRange(2, 2000); self.lsteps.setValue(24); self.lsteps.setToolTip("칸 수 — 칸마다 간섭 · 한계를 봅니다")
        gl.addWidget(self.law, 3, 0, 1, 2); gl.addWidget(self.t1, 3, 2); gl.addWidget(self.lsteps, 3, 3)
        gl.addWidget(_btn("kin_law_set", "법칙 넣기", "법칙 넣기 — ① 조인트 고르기 ② 식 ③ 이 단추(빈 식이면 지움)", self.set_law), 4, 0, 1, 2)
        gl.addWidget(_btn("kin_law_run", "법칙 구동", "법칙 구동 — ① 법칙 넣기 ② 끝 시각 · 칸 ③ 이 단추: 칸마다 움직이고 간섭 빨강 · 한계에서 멈춤", self.run_law), 4, 2, 1, 2)
        for c, (k, t, tip, fn) in enumerate((
                ("kin_sensor", "점 고르기", "점 고르기 — ① 움직이는 부품의 면 고르기 ② 이 단추: 그 면 가운데가 센서(노란 점)", self.add_sensor),
                ("kin_graph", "그래프", "그래프 — ① 점 고르기 ② 구동 · 법칙 구동 ③ 이 단추: 위치 · 속도 · 가속도 그래프와 궤적 선(PNG · CSV)", self.graph),
                ("kin_swept", "쓸고 간 부피", "쓸고 간 부피 — ① 구동 · 법칙 구동 ② 이 단추: 움직인 부품이 지나간 자리를 합친 입체 STEP", self.swept),
                ("kin_video", "영상 저장", "영상 저장 — ① 구동 · 법칙 구동 ② 이 단추: 칸마다 그림을 MP4(ffmpeg 없으면 GIF) · 연속 PNG 로", self.video))):
            gl.addWidget(_btn(k, t, tip, fn), 5, c)
        self.state = QLabel(""); self.state.setObjectName("kin2_state"); self.state.setWordWrap(True); gl.addWidget(self.state, 6, 0, 1, 4)
        self.timer = QTimer(kt.panel); self.timer.setInterval(0); self.timer.timeout.connect(self._ltick)
        lay = kt.panel.layout(); lay.insertWidget(lay.indexOf(kt.box) + 1, g); self.box = g
        self._hook()

    def _say(self, s, red=False):
        self.state.setText(s); self.state.setStyleSheet("color:#c00" if red else ""); self.app.statusBar().showMessage(s)

    def _jid(self):
        js = self.kt._sel_joints()
        return js[0] if js else None

    # ───────── 1차 화면에 한계 · 법칙 끼우기 ─────────
    def _hook(self):
        kt = self.kt; fill0 = kt.fill; tick0 = kt._tick; run0 = kt.run; show0 = kt.show; a = self.app
        pick0 = getattr(a, "pick", None)
        if pick0 is not None:   # 누른 자리(3D 점)를 기억 — 센서는 면 가운데가 아니라 누른 점에
            def pick(x, y, *ar, **kw):
                r = pick0(x, y, *ar, **kw)
                try:
                    if a.picker.Pick(x, y, 0, a.ren):
                        a._kin_pick_xyz = tuple(a.picker.GetPickPosition())
                except Exception:
                    pass
                return r
            a.pick = pick

        def show(T, red=()):   # 지금 그림에 걸린 움직임(센서 점을 처음 자리로 되돌릴 때)
            kt._shown_T = T; return show0(T, red)
        kt.show = show

        def fill():   # 고른 조인트는 목록을 새로 채워도 그대로
            keep = set(kt._sel_joints()) if kt.lst.count() else set()
            fill0()
            laws = K.kin(self.app.doc).get("laws", {})
            for k in range(kt.lst.count()):
                it = kt.lst.item(k); j = K.joint(self.app.doc, it.data(Qt.UserRole))
                extra = [s for s in (K2.limits_of(j) if j else "",) if s]
                extra += [f"법칙 {laws[x]}" for x in (j["id"], j["id"] + ".2") if j and x in laws]
                if extra:
                    it.setText(it.text() + "  [" + " · ".join(extra) + "]")
                if it.data(Qt.UserRole) in keep:
                    it.setSelected(True); kt.lst.setCurrentItem(it)
        kt.fill = fill

        def tick():   # 다음 칸 값이 한계를 넘으면 그 앞 칸에서 멈춤
            c = kt.cur
            if c is not None and kt.k <= c["n"]:
                v = c["v0"] + (c["v1"] - c["v0"]) * kt.k / c["n"]
                over = K2.limit_hit(self.app.doc, K.values(self.app.doc, {c["jid"]: v}))
                if over:
                    kt.timer.stop(); kt.cur = None
                    msg = K2.limit_text(over[0]) + f" — {kt.k}/{c['n']}칸에서 멈춤"
                    it = QListWidgetItem(msg); it.setForeground(Qt.red); kt.hl.addItem(it); kt._say(msg); self._say(msg, True)
                    self._from_drive(c); return False
            r = tick0()
            if not r and c is not None:
                self._from_drive(c)
            return r
        kt._tick = tick
        kt.timer.timeout.disconnect(); kt.timer.timeout.connect(kt._tick)

        def run(*a, **k):
            self.timer.stop(); return run0(*a, **k)
        kt.run = run
        kt.fill()

    def _from_drive(self, c):
        """구동 명령 칸을 결과(그래프 · 부피 · 영상)에 — 구동은 1초 동안으로 본다."""
        fr = self.kt.frames; n = max(1, c["n"])
        self.last = [dict(f, t=k / n) for k, f in enumerate(fr)]

    # ───────── ① 구속 → 조인트 ─────────
    def convert(self):
        a = self.app; t = time.perf_counter()
        self.props = K2.convert(a.doc, a.built); self.pl.clear()
        for p in self.props:
            it = QListWidgetItem(K2.describe_prop(p))
            if p.get("type"):
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked)
            else:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            self.pl.addItem(it)
        n = sum(1 for p in self.props if p.get("type"))
        self._say(f"구속→조인트: 제안 {n}개 · 건너뜀 {len(self.props) - n}개 ({time.perf_counter() - t:.1f}초) — 체크하고 [제안 넣기]")
        return self.props

    def apply(self, pick=None):
        if pick is None:
            pick = [k for k in range(self.pl.count()) if self.pl.item(k).flags() & Qt.ItemIsUserCheckable and self.pl.item(k).checkState() == Qt.Checked]
        js = K2.apply(self.app.doc, self.props, pick)
        self.props = []; self.pl.clear(); self.kt.fill()
        self._say(f"조인트 {len(js)}개 넣음: " + ", ".join(K.describe(j) for j in js[:4]) + (" …" if len(js) > 4 else ""))
        return js

    # ───────── ② 한계 · ③ 법칙 ─────────
    def set_limit(self, jid=None, lo="ui", hi="ui", second=None):
        jid = jid or self._jid()
        if not jid:
            self._say("한계를 걸 조인트를 목록에서 고르세요"); return None
        try:
            if lo == "ui":
                lo = float(self.lo.text()) if self.lo.text().strip() else None
            if hi == "ui":
                hi = float(self.hi.text()) if self.hi.text().strip() else None
        except ValueError:
            self._say("최소 · 최대는 숫자로(빈칸=없음)", True); return None
        second = self.which.currentData() if second is None else second
        try:
            j = K2.set_limit(self.app.doc, jid, lo, hi, second)
        except ValueError as e:
            self._say(str(e), True); return None
        self.kt.fill(); self._say(f"{jid} 한계: {K2.limits_of(j) or '없음'}"); return j

    def set_law(self, jid=None, expr=None, second=None):
        jid = jid or self._jid()
        if not jid:
            self._say("법칙을 걸 조인트를 목록에서 고르세요"); return None
        expr = self.law.text() if expr is None else expr
        second = self.which.currentData() if second is None else second
        try:
            r = K2.set_law(self.app.doc, jid, expr, second)
        except Exception as e:
            self._say(f"식 오류: {e}", True); return None
        self.kt.fill(); self._say(f"{jid} 법칙: {r}" if r else f"{jid} 법칙 지움"); return r

    def run_law(self, t1=None, steps=None, sync=False):
        a = self.app
        if not K.kin(a.doc).get("laws"):
            self._say("먼저 조인트에 법칙을 넣으세요(예: 360*t)"); return None
        self.kt.timer.stop(); self.timer.stop()
        self.lt = {"t1": self.t1.value() if t1 is None else t1, "n": self.lsteps.value() if steps is None else steps, "k": 0,
                   "env": M.eval_params(a.doc)[0]}
        self._say("법칙 구동: 처음 자리 겹침 재는 중…"); a.repaint()
        self.lt["base"] = K.home_hits(a.doc, a.built); self.lframes = []; self.kt.hl.clear(); self.stop = None
        if sync:
            while self._ltick():
                pass
            return self.lframes
        self.timer.start(); return True

    def _ltick(self):
        c = self.lt
        if c is None or c["k"] > c["n"]:
            self.timer.stop(); return False
        a = self.app; t = c["t1"] * c["k"] / c["n"]
        f = K2.frame_at(a.doc, a.built, K2.law_drive(a.doc, t, c["env"]), c["base"], True, t)
        if f["over"]:
            self.timer.stop(); self.lt = None; self.stop = f["over"]; self.last = self.lframes
            msg = K2.limit_text(f["over"][0]) + f" — t={t:.3f}s 에서 멈춤(그 앞 칸까지)"
            it = QListWidgetItem(msg); it.setForeground(Qt.red); self.kt.hl.addItem(it); self._say(msg, True)
            return False
        self.lframes.append(f); self.kt.show(f["T"], {n for h in f["hits"] for n in h[:2]})
        if f["hits"]:
            it = QListWidgetItem(f"t={t:.3f}s: " + ", ".join(f"{x} ↔ {y} 깊이 {d:.2f} mm" for x, y, d in f["hits"])); it.setForeground(Qt.red); self.kt.hl.addItem(it)
        vs = ", ".join(f"{j} {v[1]:.1f}mm" if K.joint(a.doc, j)["type"] == "prismatic" else f"{j} {v[0]:.1f}°" for j, v in f["vals"].items())
        self._say(f"법칙 구동 t={t:.3f}s ({c['k']}/{c['n']}) · {vs} · " + (f"간섭 {len(f['hits'])}짝(빨강)" if f["hits"] else "새 간섭 없음"))
        c["k"] += 1
        if c["k"] > c["n"]:
            self.timer.stop(); self.lt = None; self.last = self.lframes
            self._say(f"법칙 구동 끝 — {c['n']}칸 · 간섭 난 칸 {sum(1 for x in self.lframes if x['hits'])}개")
            return False
        return True

    # ───────── ④ 결과 ─────────
    def out_dir(self):
        a = self.app
        d = os.path.join(os.path.dirname(a.path), "kin_out") if getattr(a, "path", None) else os.path.join(tempfile.gettempdir(), "hutia_kin_out")
        os.makedirs(d, exist_ok=True); return d

    def add_sensor(self, part=None, p=None):
        a = self.app
        if part is None:
            if not a.sel_items:
                self._say("센서로 쓸 면을 고르세요(움직이는 부품)"); return None
            pi, kind, idx = a.sel_items[-1]; pt = a.doc["parts"][pi]; part = pt["name"]
            xyz = getattr(a, "_kin_pick_xyz", None)
            if xyz is not None:   # 누른 점 — 그림이 움직인 채면 처음 자리로 되돌린다
                T = (getattr(self.kt, "_shown_T", None) or {}).get(part)
                q = np.r_[np.array(xyz, float), 1.0]
                p = tuple((np.linalg.inv(np.asarray(T)) @ q)[:3]) if T is not None else tuple(xyz)
            elif kind == "face":
                c = a.built[pi][0].val().Faces()[idx].Center(); p = M.to_world(pt["placement"], (c.x, c.y, c.z))
            else:
                c = M.placed(pt, a.built[pi][0]).val().BoundingBox().center; p = (c.x, c.y, c.z)
        s = K2.add_sensor(a.doc, part, p)
        self._dot(s["p"]); self._say(f"센서 {s['name']}: {part} 위 ({p[0]:.1f}, {p[1]:.1f}, {p[2]:.1f})")
        return s

    def _clear_actors(self):
        for act in self.actors:
            self.app.ren.RemoveActor(act)
        self.actors = []

    def _dot(self, p):
        src = vtk.vtkSphereSource(); src.SetCenter(*p); src.SetRadius(1.5); m = vtk.vtkPolyDataMapper(); m.SetInputConnection(src.GetOutputPort())
        act = vtk.vtkActor(); act.SetMapper(m); act.GetProperty().SetColor(1.0, 0.85, 0.0); self.app.ren.AddActor(act); self.actors.append(act); self.app.rw.Render()

    def _line(self, P):
        pts = vtk.vtkPoints(); ln = vtk.vtkPolyLine(); ln.GetPointIds().SetNumberOfIds(len(P))
        for k, q in enumerate(P):
            pts.InsertNextPoint(*q); ln.GetPointIds().SetId(k, k)
        ca = vtk.vtkCellArray(); ca.InsertNextCell(ln); pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(ca)
        m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); act = vtk.vtkActor(); act.SetMapper(m)
        act.GetProperty().SetColor(1.0, 0.85, 0.0); act.GetProperty().SetLineWidth(3); self.app.ren.AddActor(act); self.actors.append(act); self.app.rw.Render()
        return act

    def graph(self, sensor=None, show=True):
        ss = K.kin(self.app.doc).get("sensors", [])
        if not ss:
            self._say("먼저 [점 고르기]로 센서를 두세요"); return None
        if not self.last:
            self._say("먼저 구동 · 법칙 구동을 하세요"); return None
        s = sensor or ss[-1]; t, P = K2.track(self.last, s); V, Ac = K2.derivs(t, P)
        d = self.out_dir(); base = os.path.join(d, f"{s['name']}_그래프")
        png = K2.plot(t, P, V, Ac, base + ".png", f"{s['name']} — {s['part']} (칸 {len(t)})"); cs = K2.save_csv(t, P, V, Ac, base + ".csv")
        self._line(P)
        sp = np.linalg.norm(V, axis=1)
        self._say(f"그래프: {png} · 최대 속력 {sp.max():.1f} mm/s · 이동 {np.linalg.norm(np.diff(P, axis=0), axis=1).sum():.1f} mm · 궤적 노란 선")
        if show:
            dlg = QDialog(self.app); dlg.setWindowTitle(f"{s['name']} 위치 · 속도 · 가속도"); v = QVBoxLayout(dlg)
            sc = QScrollArea(); lb = QLabel(); lb.setPixmap(QPixmap(png)); sc.setWidget(lb); v.addWidget(sc); dlg.resize(900, 920); dlg.show(); self.dlg = dlg
        return {"png": png, "csv": cs, "t": t, "P": P, "V": V, "A": Ac}

    def _moved_names(self):
        ns = set()
        for f in self.last:
            for n, T in f.get("T", {}).items():
                if not np.allclose(T, np.eye(4)):
                    ns.add(n)
        return ns

    def swept(self, names=None, max_n=24):
        if not self.last:
            self._say("먼저 구동 · 법칙 구동을 하세요"); return None
        names = names or self._moved_names()
        if not names:
            self._say("움직인 부품이 없습니다"); return None
        self._say(f"쓸고 간 부피 만드는 중… ({len(names)}개 부품 · 칸 최대 {max_n})"); self.app.repaint()
        path = os.path.join(self.out_dir(), "쓸고간부피.step")
        from PySide6.QtCore import QCoreApplication

        def log(m):   # 단계마다 상태 줄 · 화면 돌려주기
            self._say(f"쓸고 간 부피: {m}"); self.swept_log.append(m); QCoreApplication.processEvents()
        self.swept_log = []
        r = K2.swept(self.app.doc, self.app.built, self.last, names, max_n, path, log=log)
        self._say(f"쓸고 간 부피: {r['vol']:.0f} mm³ · 칸 {r['n']} · 부품 {r['parts']} · {r['s']}초 · {r['method']} → {path}")
        return r

    def video(self, fps=12, out=None):
        if not self.last:
            self._say("먼저 구동 · 법칙 구동을 하세요"); return None
        a = self.app; d = out or os.path.join(self.out_dir(), "영상_" + time.strftime("%H%M%S")); os.makedirs(d, exist_ok=True)
        for k, f in enumerate(self.last):
            self.kt.show(f["T"], {n for h in f["hits"] for n in h[:2]})
            w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(a.rw); w2i.ReadFrontBufferOff(); w2i.Update()
            pw = vtk.vtkPNGWriter(); pw.SetFileName(os.path.join(d, f"frame_{k:04d}.png")); pw.SetInputConnection(w2i.GetOutputPort()); pw.Write()
        path = K2.encode(d, d, fps)
        self._say(f"영상 저장: {path} · 연속 그림 {len(self.last)}장({d})")
        return {"path": path, "dir": d, "n": len(self.last)}


def install(kt):
    kt.k2 = Kin2Tools(kt)
    return kt.k2
