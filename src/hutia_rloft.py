# 휴티아 다중 단면 제거(카티아 Part Design 「Removed Multi-sections Solid」) (김춘배 2026-12-11, 곽두팔 msg_4672a01e ④)
# 단면 스케치 둘 이상을 이은 로프트 입체로 몸체를 파낸다 — 용기 안쪽 · 호퍼 깔때기처럼 단면이 바뀌는 속을 한 번에.
# hutia_model 은 고치지 않는다(주철민 hutia_partdesign 과 같은 방식: FEATURES 에 더하고 _apply 를 감싼다).
#   작업 "rloft": params {"sections": [스케치 id…], "section_edges": [...], "ruled": 0|1}  — 로프트(loft)와 같은 칸, 늘 빼기(cut)
#   파낸 부피가 0 이면(단면이 몸체 밖) 오류로 알린다. 도구 입체는 로프트와 같은 계산(M._tool loft)이라 단면 고르기 창도 같이 쓴다.
#   화면: 파트 디자인 탭 [로프트] 단추 옆 [다중 단면 제거] · 편집 메뉴 「다중 단면 제거…」 — 로프트와 같은 단면 고르기 창(hutia_sketch_pick.LoftPicker)
# 앱에 붙이기: import hutia_rloft; hutia_rloft.install(self)  — hutia_partdesign_ui 뒤
import cadquery as cq
import hutia_model as M

FT = "rloft"
LABEL = "다중 단면 제거"
M.FEATURES.setdefault(FT, (LABEL, {"sections": [], "section_edges": [], "ruled": 0.0}, False))

_orig_apply = M._apply


def _apply(solid, f, ctx):
    if f["type"] != FT:
        return _orig_apply(solid, f, ctx)
    if solid is None:
        raise RuntimeError("다중 단면 제거: 앞에 파낼 입체가 없습니다(돌출 · 회전을 먼저)")
    p = M.resolved_params(f, ctx["env"])
    if len(p.get("sections") or []) < 2:
        raise RuntimeError("다중 단면 제거: 단면 스케치를 2개 이상 고르세요")
    tool = M._tool({"type": "loft", "params": p, "id": f["id"]}, p, ctx, solid)
    ctx["ops"][f["id"]] = "cut"
    out = solid.cut(tool)
    v0 = solid.val().Volume(); v1 = out.val().Volume()
    if v0 - v1 < 1e-6 * max(v0, 1.0):
        raise RuntimeError("다중 단면 제거: 단면이 몸체와 겹치지 않아 파낸 곳이 없습니다")
    return out, tool


M._apply = _apply




# ───────── 화면 ─────────
def add(app, sections=None, ruled=False):
    """단면을 고르는 창(로프트와 같은 것)으로 rloft 를 더한다. sections 를 주면 창 없이(시험 · 말 명령)."""
    from PySide6.QtWidgets import QMessageBox, QDialog
    pi = app.cur_part
    sks = app._feats_of(pi, ("sketch",))
    if sections is None and len(sks) < 2:
        QMessageBox.information(app, "휴티아", f"{LABEL}: 단면 스케치가 2개 이상 있어야 합니다(기준면을 띄워 그리세요)."); return None
    if sections is None:
        import hutia_sketch_pick as SP
        d = SP.LoftPicker(app, app._pick_sketches(pi), {}); d.setWindowTitle(f"{LABEL} — 단면 고르기"); app._rloft_dialog = d
        if d.exec() != QDialog.Accepted:
            return None
        prm = d.result()
    else:
        prm = {"sections": list(sections), "section_edges": [], "ruled": 1.0 if ruled else 0.0}
    if len(prm["sections"]) < 2:
        return None
    app.push_undo()
    f = M.new_feature(app.doc["parts"][pi], FT, **prm); f["op"] = "cut"
    app._after_add(f)
    return f


def install(app):
    if getattr(app, "_rloft_ui", False):
        return
    app._rloft_ui = True
    app.add_rloft = lambda sections=None, ruled=False: add(app, sections, ruled)
    try:   # 파트 디자인 탭: [로프트] 단추 바로 뒤
        from PySide6.QtWidgets import QToolButton
        from PySide6.QtCore import Qt, QSize
        page = app.tabs.widget(app.wb_keys.index("wb_part"))
        hl = page.layout()
        loft = next((b for b, k in getattr(app, "tool_btns", []) if k == "loft" and hl.indexOf(b) >= 0), None)
        b = QToolButton(); b.setIcon(app._icon("◆", "#b71c1c")); b.setIconSize(QSize(30, 30)); b.setText(LABEL)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.setMinimumWidth(62); b.setObjectName(f"pd_{FT}")
        b.setToolTip("단면 스케치 둘 이상을 이은 모양으로 몸체를 파냅니다(용기 안쪽 · 호퍼 깔때기)")
        b.clicked.connect(lambda *_: add(app))
        hl.insertWidget(hl.indexOf(loft) + 1 if loft is not None else hl.count(), b)
        app.tool_btns.append((b, FT)); app.rloft_btn = b
    except Exception as e:
        print(f"{LABEL} 단추를 못 붙임:", e)
    m = getattr(app, "menus", {}).get("edit")
    if m is not None:
        a = m.addAction(LABEL + "…"); a.triggered.connect(lambda *_: add(app)); app.acts[FT] = a
