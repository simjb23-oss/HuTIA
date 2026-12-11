# 틀 범위를 넣은 뒤에도 지킨다(김일 2026-12-11, 강명식 말→모델 채점 버그 B · 곽두팔 배분 ①)
#   라이브러리 틀로 만든 문서의 파라미터 줄에는 「min」 · 「max」 · 「unit」 이 들어 있다(hutia_library.make).
#   그런데 넣은 뒤 「feed_d 120으로」 · 「투입구 지름 120으로」 가 그대로 통과했다(투입구 20~80 — 손이 들어가는 크기라 안전 문제).
#   여기서 세 길을 막는다 — 원본 파일은 고치지 않고 감싼다(install() · install_class(Hutia)).
#     ① 말 명령 · AI 명령의 바탕 hutia_tags.command : 범위 밖이 되면 고치기 전으로 되돌리고 ValueError
#        → AI check_plan 은 이 오류를 「bad」 로 거르고, run_plan 은 처음 문서로 되돌린다(원래 길 그대로).
#     ② AI 검사 hutia_ai._bad_values : 범위 밖 파라미터 줄도 「나빠진 값」 으로(다른 명령이 식으로 밀어낸 경우까지)
#     ③ 앱 파라미터 표(Hutia.edit_params) : [확인] 뒤 범위 밖이면 경고하고 바꾸기 전 표로 되돌림 — install_class(Hutia)
#   out_of_range(doc) 는 점검 · 시험에서 그대로 쓴다.
import copy

import hutia_model as M

EPS = 1e-9


def _rng(r):
    lo, hi = r.get("min"), r.get("max")
    try:
        lo = None if lo is None else float(lo)
        hi = None if hi is None else float(hi)
    except (TypeError, ValueError):
        return None, None
    return lo, hi


def out_of_range(doc, env=None):
    """범위(min · max)가 있는 파라미터 줄 중 지금 값이 밖이거나, 개수(개 · 단)인데 정수가 아닌 것
    → [{"name", "label", "value", "min", "max", "unit", "why"}]."""
    env = env if env is not None else M.eval_params(doc)[0]
    out = []
    for r in doc.get("params", []) or []:
        lo, hi = _rng(r)
        if lo is None and hi is None:
            continue
        v = env.get(r["name"])
        if not isinstance(v, (int, float)):
            continue
        unit = r.get("unit", "")
        why = None
        if (lo is not None and v < lo - EPS) or (hi is not None and v > hi + EPS):
            why = "범위 밖"
        elif unit in ("개", "단") and abs(v - round(v)) > EPS:
            why = "정수가 아님"
        if why:
            out.append({"name": r["name"], "label": r.get("label") or r["name"], "value": float(v), "min": lo, "max": hi,
                        "unit": unit, "why": why})
    return out


def text(x):
    lo = "" if x["min"] is None else f"{x['min']:g}"
    hi = "" if x["max"] is None else f"{x['max']:g}"
    if x["why"] == "정수가 아님":
        return f"{x['label']}({x['name']}) {x['value']:g}{x['unit']} 은 정수여야 합니다"
    return f"{x['label']}({x['name']}) {x['value']:g}{x['unit']} 은 범위 밖입니다({lo} ~ {hi}{x['unit']})"


def _names(lst):
    return {x["name"] for x in lst}


def install():
    """hutia_tags.command · hutia_ai._bad_values 를 감싼다(두 번 불러도 한 번)."""
    import hutia_tags as T
    if getattr(T, "_range_guard", False):
        return
    o_cmd = T.command

    def command(doc, text_, env=None, local=False):
        before = _names(out_of_range(doc, env))
        snap = copy.deepcopy(doc.get("params", []))
        res = o_cmd(doc, text_, env, local)
        bad = [x for x in out_of_range(doc) if x["name"] not in before]
        if bad:
            doc["params"] = snap   # 파라미터 줄만 바뀐다(범위는 파라미터 줄에만 있다)
            raise ValueError(text(bad[0]) + " — 안 바꿨습니다")
        return res
    T.command = command
    T._range_guard = True
    try:
        import hutia_ai as A
        o_bad = A._bad_values

        def _bad_values(doc, env, skip=()):
            out = o_bad(doc, env, skip)
            for x in out_of_range(doc, env):
                a = f"파라미터/{x['name']}"
                if a not in skip:
                    out.append((a, x["value"]))
            return out
        A._bad_values = _bad_values
    except Exception as e:
        print("범위 검사: AI 검사를 못 감쌈 —", e)


def install_class(cls):
    """앱 클래스(hutia_app.Hutia)의 파라미터 표에 범위 검사. 단추 · 단축키가 만들 때 묶이므로 창을 만들기 전에 클래스에 붙인다."""
    install()
    if getattr(cls, "_range_ui", False):
        return
    o_edit = cls.edit_params

    def edit_params(self):
        old = copy.deepcopy(self.doc.get("params", []))
        before = _names(out_of_range(self.doc))
        r = o_edit(self)
        bad = [x for x in out_of_range(self.doc) if x["name"] not in before]
        if bad:
            self.doc["params"] = old; self.rebuild_all()
            msg = "범위 밖 값이 있어 파라미터 표를 바꾸지 않았습니다:\n" + "\n".join(text(x) for x in bad[:6])
            self.statusBar().showMessage(msg.replace("\n", " · "))
            if not getattr(self, "testing", False):
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "휴티아", msg)
        return r
    edit_params.__doc__ = o_edit.__doc__
    cls.edit_params = edit_params
    cls._range_ui = True
