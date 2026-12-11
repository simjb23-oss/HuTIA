# 휴티아 말 명령 입력줄 — 「드럼 벽 두께 4로」를 쓰면 바뀔 곳을 미리 보여 주고, Enter 로 고치고, 되돌린다 (주철민)
# 쓰는 법(앱): bar = CommandBar(parent, doc); bar.changed.connect(다시 만들기); 아래쪽에 붙인다. 문서를 바꾸면 bar.set_doc(doc)
# 고치기는 곽두팔 hutia_tags.command 그대로. 미리 보기는 문서 사본에 돌려 보고 버린다. 네트워크 · 파일 쓰기 없음.
# [Claude 로그인] — 키가 없을 때 이 PC 의 Claude Code CLI 로그인으로 AI 칸을 쓴다(hutia_ai.cli_*, 곽두팔).
import re, os, copy, threading

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QLabel, QToolButton, QCompleter, QListWidget, QListWidgetItem
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtCore import Qt, Signal, QStringListModel, QEvent

import hutia_model as M
import hutia_tags as T
import hutia_ai as AI

NUM = re.compile(r"[+\-]?\d+(?:\.\d+)?\s*(?:배|개|도|°)?")


def spoken(addr):
    """「드럼/벽.두께」 → 「드럼 벽 두께」 · 「파라미터/D」 → 「D」 — 입력줄에 넣을 말 모양."""
    part, rest = addr.split("/", 1)
    key, dim = rest.rsplit(".", 1) if "." in rest else (rest, "")
    if part == "파라미터":
        return key
    return " ".join(x for x in (part, key, dim) if x)


class CommandBar(QWidget):
    changed = Signal(dict)   # 고치거나 되돌린 뒤 — 결과 dict(되돌리기는 {"undo": True, …}). 앱은 여기서 다시 만든다
    _ai_answer = Signal(int, object, object)   # (몇 번째 물음, 답 글, 오류) — 일꾼 스레드 → 화면 스레드
    _cli_state = Signal(object, object)          # (Claude 로그인 상태, 오류 글) — 일꾼 스레드 → 화면 스레드

    def __init__(self, parent=None, doc=None):
        super().__init__(parent)
        self.doc = doc; self.history = []   # [(고치기 전 문서 사본, 결과)]
        self.edit = QLineEdit(); self.edit.setPlaceholderText("말로 고치기 — 예: 드럼 벽 두께 4로 · 배수 구멍 8개 · 스크류 피치 +2 · 뚜껑 모따기 빼 · 모따기 다시 켜")
        self.model = QStringListModel(self)
        self.comp = QCompleter(self.model, self)
        self.comp.setFilterMode(Qt.MatchContains); self.comp.setCaseSensitivity(Qt.CaseInsensitive)
        self.edit.setCompleter(self.comp)
        self.edit.textChanged.connect(self.preview)
        self.edit.returnPressed.connect(self.run)
        self.undo_btn = QToolButton(); self.undo_btn.setText("되돌리기"); self.undo_btn.clicked.connect(self.undo)
        self.preview_lbl = QLabel(); self.preview_lbl.setStyleSheet("color:#1b4f9c")
        self.result_lbl = QLabel(); self.result_lbl.setStyleSheet("color:#555")
        self.choice_box = QHBoxLayout(); self.choice_box.setContentsMargins(0, 0, 0, 0)
        self.choice_w = QWidget(); self.choice_w.setLayout(self.choice_box)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("말 명령")); row.addWidget(self.edit, 1); row.addWidget(self.undo_btn)
        lay = QVBoxLayout(self); lay.setContentsMargins(4, 2, 4, 2); lay.setSpacing(2)
        lay.addLayout(row); lay.addWidget(self.preview_lbl); lay.addWidget(self.choice_w); lay.addWidget(self.result_lbl)
        # AI 에게 — 자유로운 말 → 계획 목록(먼저 보여 줌) → [모두 실행]. 되돌리기는 한 번에
        self.ask_model = AI.ask_model   # 모델 부르기(prompt → 답 글). 아직 연결 전 — 앱 · 시험이 바꿔 끼운다
        self.ai_edit = QLineEdit(); self.ai_edit.setPlaceholderText("AI 에게 — 예: 드럼을 좀 크게 하고 배수 구멍은 늘려 줘")
        self.ai_edit.returnPressed.connect(self.ai_plan)
        self.ai_btn = QToolButton(); self.ai_btn.setText("계획 보기"); self.ai_btn.clicked.connect(self.ai_plan)
        self.ai_run_btn = QToolButton(); self.ai_run_btn.setText("모두 실행"); self.ai_run_btn.clicked.connect(self.ai_run)
        self.ai_log_btn = QToolButton(); self.ai_log_btn.setText("AI 기록"); self.ai_log_btn.setToolTip("AI 로 고친 기록 보기 — 「아까 그거 취소」 로 마지막 것을 되돌린다")
        self.ai_log_btn.clicked.connect(self.show_log)
        self.ai_list = QListWidget(); self.ai_list.setMaximumHeight(110)
        self.ai_lbl = QLabel(); self.ai_lbl.setStyleSheet("color:#555")
        arow = QHBoxLayout(); arow.setContentsMargins(0, 0, 0, 0)
        # Claude 로그인 — API 키가 없어도 이 PC 의 Claude Code CLI 에 로그인하면 AI 칸이 그 계정으로 묻는다
        self.cli_btn = QToolButton(); self.cli_btn.setText("Claude 로그인"); self.cli_btn.clicked.connect(self.cli_login)
        self.cli_lbl = QLabel(); self.cli_lbl.setStyleSheet("color:#777")
        arow.addWidget(QLabel("AI 에게")); arow.addWidget(self.ai_edit, 1); arow.addWidget(self.ai_btn); arow.addWidget(self.ai_run_btn); arow.addWidget(self.ai_log_btn); arow.addWidget(self.cli_btn)
        lay.addLayout(arow); lay.addWidget(self.cli_lbl); lay.addWidget(self.ai_lbl); lay.addWidget(self.ai_list)
        self._cli_state.connect(self._cli_got)
        self.ai_plan_now = None; self._show_plan(None)
        self.ai_async = True     # 모델 답(최대 30초)을 기다리는 동안 화면이 멈추지 않게 따로 부른다. 시험은 False
        self._ai_seq = 0; self._ai_answer.connect(self._ai_got)
        self.edit.installEventFilter(self)   # 입력줄이 비었을 때 Ctrl+Z 는 고친 것 되돌리기(글이 있으면 글자 되돌리기)
        self.choices = []
        self.set_doc(doc)
        self.cli_refresh(fresh=False)

    # ── Claude 로그인 ──
    def _cli_bg(self, fn):
        def bg():
            try:
                st, err = fn(), None
            except AI.AIError as e:
                st, err = None, str(e)
            except Exception as e:
                st, err = None, f"Claude 상태를 읽지 못했습니다: {type(e).__name__}"
            try:
                self._cli_state.emit(st, err)
            except RuntimeError:
                pass
        if not self.ai_async:
            try:
                return self._cli_got(fn(), None)
            except AI.AIError as e:
                return self._cli_got(None, str(e))
        threading.Thread(target=bg, daemon=True).start()

    def cli_refresh(self, fresh=True):
        """로그인 상태 줄 — API 키가 있으면 키를 쓴다고만 적는다."""
        if os.environ.get("ANTHROPIC_API_KEY", "").strip() and os.environ.get("HUTIA_AI_BACKEND", "").strip().lower() != "cli":
            self.cli_lbl.setText("AI: API 키로 연결됨"); self.cli_btn.setVisible(False); return
        self.cli_lbl.setText("Claude 로그인 확인 중 …")
        self._cli_bg(lambda: AI.cli_status(fresh=fresh))

    def cli_login(self):
        """[Claude 로그인] — 로그인돼 있으면 상태만 새로, 아니면 브라우저 로그인(최대 3분)을 따로 띄운다."""
        st = AI._cli_cache.get("st")
        if st and st.get("loggedIn"):
            return self.cli_refresh()
        self.cli_btn.setEnabled(False); self.cli_lbl.setText("브라우저에서 Claude 로그인을 마쳐 주세요 … (최대 3분)")
        self._cli_bg(AI.cli_login)

    def _cli_got(self, st, err):
        self.cli_btn.setEnabled(True)
        if err:
            self.cli_lbl.setText(err); return st
        self.cli_lbl.setText(AI.cli_text(st))
        self.cli_btn.setText("상태 새로" if st and st.get("loggedIn") else "Claude 로그인")
        self.cli_btn.setVisible(bool(st and st.get("installed")))
        return st

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == QEvent.KeyPress and e.matches(QKeySequence.Undo) and not self.edit.text():
            self.undo(); return True
        return super().eventFilter(obj, e)

    # ── 공통 ──
    def set_doc(self, doc):
        self.doc = doc; self.history = []
        self.refresh_index(); self._update_undo(); self.preview(self.edit.text())

    def env(self, doc=None):
        try:
            return M.eval_params(doc or self.doc)[0]
        except Exception:
            return {}

    def refresh_index(self):
        """자동 완성 목록 = T.index 주소(말 모양). 면 태그(값 없음)는 뺀다."""
        rows = T.index(self.doc, self.env()) if self.doc else []
        self.addrs = [r["addr"] for r in rows if r["dim"] is not None]
        self.model.setStringList(sorted({spoken(a) for a in self.addrs}))

    def _update_undo(self):
        self.undo_btn.setEnabled(bool(self.history))
        self.undo_btn.setToolTip(f"되돌리기: {self.history[-1][1]['addr']}" if self.history else "되돌릴 것 없음")

    def _try(self, text):
        """문서 사본에 돌려 본다. (결과, 오류 글, 애매할 때 후보 주소 목록)."""
        d = copy.deepcopy(self.doc)
        if self.toggle_kind(text):   # 「뚜껑 모따기 빼」 · 「모따기 다시 켜」 — 더하기는 AI 칸에만
            try:
                return AI.apply_command(d, text), None, []
            except ValueError as e:
                s = str(e)
                return None, s, ([a.strip() for a in s.split(":", 1)[1].split("·")][:4] if s.startswith("어느 것인지 애매") else [])
            except Exception as e:
                return None, f"고치지 못했습니다: {e}", []
        try:
            before = {x["addr"]: x["value"] for x in T.index(copy.deepcopy(self.doc), self.env())}
            r = T.command(d, text, self.env(d))
            r["also"] = [x["addr"] for x in T.index(d, self.env(d))     # 같이 바뀌는 곳 = 값이 달라진 다른 주소
                         if x["addr"] != r["addr"] and x["dim"] is not None and x["value"] != before.get(x["addr"])]
            return r, None, []
        except ValueError as e:
            cands = []
            if str(e).startswith("애매"):
                sc = T.find(copy.deepcopy(self.doc), text, self.env())
                top = sc[0][0] if sc else 0
                cands = [r["addr"] for s, r in sc if abs(s - top) < 1e-9][:4]
            return None, str(e), cands
        except Exception as e:
            return None, f"고치지 못했습니다: {e}", []

    @staticmethod
    def toggle_kind(text):
        """숫자 없는 「… 빼」 · 「… 다시 켜」 면 "off" · "on", 아니면 None."""
        k = AI.command_kind(text.strip()) if text and text.strip() else None
        return k if k in ("off", "on") else None

    @staticmethod
    def describe(r):
        if r.get("kind") in ("add", "off", "on"):
            return AI.result_text(r)
        s = f"{r['addr']} : {r['old']:g} → {r['new']:g}"
        note = (r.get("note") or "").split(" — ")[0]
        s += f"  ({note})" if note else ""
        also = r.get("also") or []
        if also:
            s += "  · 같이 바뀌는 곳: " + ", ".join(also[:5]) + (f" 외 {len(also) - 5}곳" if len(also) > 5 else "")
        return s

    # ── 미리 보기 ──
    def _set_choices(self, addrs, text):
        while self.choice_box.count():
            w = self.choice_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.choices = []
        if addrs:
            self.choice_box.addWidget(QLabel("어느 것인가요?"))
        for a in addrs:
            b = QToolButton(); b.setText(a); b.clicked.connect(lambda _=False, a=a: self.choose(a, text))
            self.choice_box.addWidget(b); self.choices.append(b)
        self.choice_box.addStretch(1)
        self.choice_w.setVisible(bool(addrs))

    def preview(self, text=None):
        text = (self.edit.text() if text is None else text).strip()
        self._set_choices([], text)
        if not text or not self.doc:
            self.preview_lbl.setText(""); return None
        if not NUM.search(text) and not self.toggle_kind(text):
            self.preview_lbl.setText("바꿀 값을 숫자로 써 주세요 (예: 4로 · 8개 · +2 · 2배) · 끄기는 「뚜껑 모따기 빼」"); return None
        r, err, cands = self._try(text)
        if r:
            self.preview_lbl.setText("바뀔 곳 — " + self.describe(r) + "   [Enter 로 고치기]")
        else:
            self.preview_lbl.setText(err.splitlines()[0] if err else "")
            self._set_choices(cands, text)
        return r

    def choose(self, addr, text):
        """애매할 때 후보 단추 — 그 주소 + 원래 값으로 다시 쓴다."""
        k = self.toggle_kind(text)
        if k:
            self.edit.setText(f"{addr.replace('/', ' ')} {'다시 켜' if k == 'on' else '빼'}"); self.edit.setFocus(); return
        m = NUM.search(text)
        self.edit.setText(f"{spoken(addr)} {m.group(0) if m else ''}".strip())
        self.edit.setFocus()

    # ── 실행 · 되돌리기 ──
    def run(self):
        text = self.edit.text().strip()
        if not text or not self.doc:
            return None
        r, err, cands = self._try(text)
        if not r:
            self.result_lbl.setText("✗ " + (err or "고치지 못했습니다").splitlines()[0]); self._set_choices(cands, text); return None
        before = copy.deepcopy(self.doc)
        also = r.get("also")
        if r.get("kind") in ("off", "on"):
            r = AI.apply_command(self.doc, text)
        else:
            r = T.command(self.doc, text, self.env()); r["also"] = also
        self.history.append((before, r)); del self.history[:-50]
        self.result_lbl.setText("✓ " + self.describe(r))
        self.edit.clear(); self.refresh_index(); self._update_undo()
        self.changed.emit(r)
        return r

    def undo(self):
        if not self.history:
            self.result_lbl.setText("되돌릴 것이 없습니다"); return None
        before, r = self.history.pop()
        AI.restore(self.doc, before)      # 앱이 쥔 문서 객체는 그대로 두고 속만 되돌린다
        if "batch" in r:
            self.result_lbl.setText(f"↶ 되돌림 — {r['addr']}")
        elif r.get("kind") in ("off", "on"):
            self.result_lbl.setText(f"↶ 되돌림 — {r['addr']} : {r['new']} → {r['old']}")
        else:
            self.result_lbl.setText(f"↶ 되돌림 — {r['addr']} : {r['new']:g} → {r['old']:g}")
        self.refresh_index(); self._update_undo(); self.preview()
        out = dict(r, undo=True); self.changed.emit(out)
        return out

    # ── AI 에게 ──
    def _show_plan(self, plan):
        self.ai_plan_now = plan; self.ai_list.clear()
        self.ai_run_btn.setEnabled(bool(plan and plan["ok"]))
        self.ai_list.setVisible(bool(plan))
        if not plan:
            return
        if plan.get("revert") is not None:
            for it in plan["ok"]:
                self.ai_list.addItem(QListWidgetItem(f"↶ {it['cmd']}"))
            for it in plan["bad"]:
                w = QListWidgetItem(f"– {it['cmd']}   —  {it['why']}"); w.setForeground(Qt.darkYellow)
                self.ai_list.addItem(w)
            return
        for it in plan["ok"]:
            self.ai_list.addItem(QListWidgetItem(f"✓ {it['cmd']}   →  {self.describe(it['result'])}"))
        for it in plan["bad"]:
            w = QListWidgetItem(f"✗ {it['cmd']}   —  {it['why']} (빼고 실행)"); w.setForeground(Qt.darkRed)
            self.ai_list.addItem(w)

    def ai_plan(self):
        """AI 에게 물어 계획을 만들고 검사한 목록을 보여 준다(아직 실행하지 않음)."""
        text = self.ai_edit.text().strip()
        if not text or not self.doc:
            return None
        if AI.is_revert_text(text):   # 「아까 그거 취소」 — 모델에 묻지 않고 마지막 AI 기록 되돌리기 계획
            self._ai_seq += 1; self.ai_btn.setEnabled(True)   # 묻는 중이던 답은 버린다
            try:
                plan = AI.revert_preview(self.doc, -1)
            except ValueError as e:
                self._show_plan(None); self.ai_lbl.setText(str(e)); return None
            n, b = len(plan["ok"]), len(plan["bad"])
            self.ai_lbl.setText(f"{plan['why']} — {n}곳" + (f" · 그 뒤에 바뀌어 건드리지 않을 곳 {b}곳" if b else "")
                                + ("   [모두 실행]을 누르면 되돌립니다" if n else "   되돌릴 곳이 없습니다"))
            self._show_plan(plan)
            return plan
        prompt = AI.build_prompt(self.doc, text, self.env()); self._ai_text = text
        self._ai_seq += 1; seq = self._ai_seq
        self._show_plan(None)
        if not self.ai_async:
            ans, err = self._ask(prompt)
            return self._ai_got(seq, ans, err)
        self.ai_lbl.setText("AI 에게 묻는 중 … (최대 30초)"); self.ai_btn.setEnabled(False)
        snap, env = copy.deepcopy(AI._plain(self.doc)), self.env()

        def bg():   # 모델 묻기 + 계획 검사(사본에서 다시 만들기)까지 여기서 — 화면이 멈추지 않게
            ans, err = self._ask(prompt)
            if not err:
                try:
                    ans = AI.check_plan(snap, ans, env)
                except Exception as ex:
                    ans, err = None, f"계획을 검사하지 못했습니다: {str(ex).splitlines()[0] if str(ex) else type(ex).__name__}"
            try:
                self._ai_answer.emit(seq, ans, err)
            except RuntimeError:   # 기다리는 사이 창을 닫았다 — 답은 버린다
                pass
        threading.Thread(target=bg, daemon=True).start()
        return None

    def _ask(self, prompt):
        try:
            return self.ask_model(prompt), None
        except NotImplementedError as e:
            return None, str(e)
        except AI.AIError as e:
            return None, str(e)
        except Exception as e:
            return None, f"AI 에게 묻지 못했습니다: {str(e).splitlines()[0] if str(e) else type(e).__name__}"

    def _ai_got(self, seq, ans, err):
        """답이 왔을 때(화면 스레드). 그사이 또 물었으면 옛 답은 버린다. 오류면 한 줄만 — 문서는 건드리지 않는다."""
        if seq != self._ai_seq:
            return None
        self.ai_btn.setEnabled(True)
        if err:
            self.ai_lbl.setText(err); self._show_plan(None); return None
        plan = ans if isinstance(ans, dict) and "ok" in ans and "bad" in ans else AI.check_plan(self.doc, ans, self.env())
        n, b = len(plan["ok"]), len(plan["bad"])
        self.ai_lbl.setText(f"계획 {n}개" + (f" · 뺀 것 {b}개" if b else "") + (f" — {plan['why']}" if plan["why"] else "")
                            + ("   [모두 실행]을 누르면 고칩니다" if n else ""))
        self._show_plan(plan)
        return plan

    def ai_run(self):
        """보여 준 계획을 실행 — 되돌리기 한 번에 전부 돌아가게 묶는다."""
        plan = self.ai_plan_now
        if not plan or not plan["ok"]:
            return None
        before = copy.deepcopy(self.doc)
        if plan.get("revert") is not None:
            try:
                res = AI.revert_log(self.doc, plan["revert"])
            except (ValueError, IndexError) as e:
                self.result_lbl.setText("✗ " + str(e)); return None
            r = {"addr": f"AI 기록 되돌림 {res['reverted']}곳", "batch": [], "revert": res, "old": "", "new": "",
                 "text": f"{plan['why']} — {res['reverted']}곳"}
            self.history.append((before, r)); del self.history[:-50]
            self.result_lbl.setText(f"↶ {r['text']}" + (" · 건드리지 않음: " + ", ".join(res["skipped"]) if res["skipped"] else ""))
            self.ai_edit.clear(); self._show_plan(None); self.ai_lbl.setText("")
            self.refresh_index(); self._update_undo()
            self.changed.emit(r)
            return r
        try:
            done = AI.run_plan(self.doc, plan, text=getattr(self, "_ai_text", ""))
        except ValueError as e:
            self.result_lbl.setText("✗ " + str(e)); return None
        r = {"addr": f"AI 묶음 {len(done)}개", "batch": done, "cmds": [it["cmd"] for it in plan["ok"]], "old": "", "new": "",
             "text": " · ".join(AI.result_text(x) for x in done)}
        self.history.append((before, r)); del self.history[:-50]
        self.result_lbl.setText(f"✓ AI 묶음 {len(done)}개 고침 — " + " · ".join(AI.result_text(x) for x in done))
        self.ai_edit.clear(); self._show_plan(None); self.ai_lbl.setText("")
        self.refresh_index(); self._update_undo()
        self.changed.emit(r)
        return r

    def show_log(self):
        """[AI 기록] — 이 문서의 ai_log 를 목록에(새것 먼저). 한 번 더 누르면 닫는다. 문서는 건드리지 않는다."""
        if not self.ai_list.isHidden() and self.ai_plan_now is None and self.ai_list.count():
            self.ai_list.clear(); self.ai_list.setVisible(False); self.ai_lbl.setText(""); return []
        self._show_plan(None)
        lines = AI.log_lines(self.doc) if self.doc else []
        for s in lines:
            self.ai_list.addItem(QListWidgetItem(s))
        self.ai_list.setVisible(bool(lines))
        self.ai_lbl.setText(f"AI 기록 {len(lines)}개 — 마지막 것은 「아까 그거 취소」 로 되돌립니다" if lines else "AI 기록이 없습니다")
        return lines
