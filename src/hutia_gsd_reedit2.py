# 휴티아 곡면 트리 다시 고치기 넓히기 — 회전 곡면(revsurf) · 감싸기 곡선(wrap) (김춘배 2026-12-11, 조태산 배분 ⑦ msg_c8f64737)
# hutia_gsd_reedit(값 · 입력 바꾸기 · 부모 자식)를 고치지 않고 감싼다.
#   - 회전 곡면 고치기 창: 축(Z · X · Y · 고른 곧은 선 · 스케치 축) · 스케치 축(V · H) · 단면 스케치(부품 스케치 목록) 를 고르기로,
#     각 1 · 각 2 · 입체로 · 원점. 맞지 않는 조합(「고른 곧은 선」인데 단면 선 + 곧은 선이 없음, 스케치도 선도 없음,
#     두 각 합 360 넘음, 입체로인데 360 아님)은 창에서 거절하고 값은 그대로 둔다.
#   - 회전 곡면 입력 바꾸기: 곧은 선 하나만 고르면 축만(축 = 고른 곧은 선), 모서리들을 고르면 단면을 그 선들로(스케치 단면이면
#     스케치를 떼고 축이 스케치 축이었으면 Z 로). 축이 「고른 곧은 선」이면 원래 축 선을 뒤에 다시 붙인다.
#   - 감싸기 입력 바꾸기: 면 하나만 고르면 감길 곡면만, 모서리만 고르면 감을 선만 바꾸고 나머지는 그대로. 면이 둘 이상이면 거절.
#   - 부모 · 자식: 스케치 단면 회전 곡면은 그 스케치(부품 › 스케치 이름)를 부모로 보인다.
#   실패하면 hutia_gsd_reedit 처럼 입력 · 값을 모두 되돌리고 되돌리기 칸도 남기지 않는다.
# 앱에 붙이기: import hutia_gsd_reedit2; hutia_gsd_reedit2.install(self)  — hutia_gsd_reedit.install(self) 바로 다음 줄
import hutia_gsd_ui as GU
import hutia_gsd_reedit as R

REV_AXES = ["Z", "X", "Y", "pick", "sketch"]
R.CHOICES.setdefault(("revsurf", "axis"), REV_AXES)
R.CHOICES.setdefault(("revsurf", "sketch_axis"), ["V", "H"])
R.KEY_NAMES.update({"angle1": "각 1(앞, °)", "angle2": "각 2(뒤, °)", "origin": "축 지나는 점", "sketch": "단면 스케치",
                    "sketch_axis": "스케치 축", "chain": "이어진 선까지", "off": "곡면에서 띄우기", "surface": "곡면 조각으로"})
_APP = [None]


def _sketches(app):
    """[(\"부품번호:스케치id\", \"부품 › 스케치 이름\")] — 모든 부품의 스케치."""
    out = []
    for pi, part in enumerate((app.doc or {}).get("parts", []) if app is not None else []):
        for g in part.get("features", []):
            if g.get("type") == "sketch":
                out.append((f"{pi}:{g['id']}", f"{part.get('name', pi)} › {g.get('name', g['id'])}"))
    return out


def sketch_name(app, key):
    return dict(_sketches(app)).get(str(key), f"(없어진 스케치 {key})")


def _edge_refs(o):
    return [r for r in o.get("inputs", []) if r.get("kind") == "edge"]


def _is_line(app, r):
    try:
        return GU.resolve(app, r)[0].geomType() == "LINE"
    except Exception:
        return False


def _apart(app, prof, line, tol=1e-4):
    """line 이 곧은 선이고 단면 선들 어느 끝에도 닿지 않는가(= 축으로 고른 선)."""
    if not _is_line(app, line):
        return False
    try:
        L = GU.resolve(app, line)[0]; ends = [L.startPoint(), L.endPoint()]
        for r in prof:
            e = GU.resolve(app, r)[0]
            if any((q - v).Length < tol for q in ends for v in (e.startPoint(), e.endPoint())):
                return False
        return True
    except Exception:
        return False


def check_revsurf(app, o, p):
    """회전 곡면 값 p(바뀐 뒤 전체)가 맞는 조합인가 → None(맞음) 또는 까닭."""
    sk, ax, E = p.get("sketch") or "", str(p.get("axis", "Z")), _edge_refs(o)
    if sk and sk not in dict(_sketches(app)):
        return f"단면 스케치 「{sk}」 가 없습니다"
    if not sk and not E:
        return "단면이 없습니다 — 스케치를 고르거나 「입력 바꾸기」로 단면 선을 넣으세요"
    if not sk and ax == "sketch":
        return "스케치 단면이 아니어서 「스케치 축」을 쓸 수 없습니다"
    if not sk and ax == "pick" and (len(E) < 2 or not _is_line(app, E[-1])):
        return "축 「고른 곧은 선」은 단면 선 뒤에 곧은 선이 하나 더 있어야 합니다 — 「입력 바꾸기」로 곧은 선을 고르세요"
    a1, a2 = float(p.get("angle1", 360.0)), float(p.get("angle2", 0.0))
    if abs(a1) + abs(a2) > 360 + 1e-9:
        return f"두 각의 합({abs(a1) + abs(a2):g}°)이 360° 를 넘습니다"
    if p.get("solid") and abs(a1) + abs(a2) < 360 - 1e-9:
        return "「입체로」는 360° 일 때만 됩니다"
    return None


def fields(o, _orig=R.fields):
    fs = _orig(o)
    if o.get("op") != "revsurf":
        return fs
    out = []
    for k, kind, v, c in fs:
        if k == "sketch":
            keys = [""] + [x for x, _ in _sketches(_APP[0])]
            if v not in keys:
                keys.insert(1, v)
            out.append((k, "choice", v, keys))
        else:
            out.append((k, kind, v, c))
    if "axis" not in o.get("params", {}):
        out.append(("axis", "choice", "Z", list(REV_AXES)))
    return out


def ask(app, o, _orig=R.ask):
    v = _orig(app, o)
    if not v or o.get("op") != "revsurf":
        return v
    p = dict(o.get("params", {})); p.update(v)
    why = check_revsurf(app, o, p)
    if why:
        R._say(app, f"{o['name']} 고치기 거절(값 그대로): {why}", "bad")
        return None
    return v


def parents(app, sid, _orig=R.parents):
    out = _orig(app, sid)
    o = R._op(app, sid)
    if o is not None and o.get("op") == "revsurf" and (o.get("params") or {}).get("sketch"):
        out.append(("스케치", sketch_name(app, o["params"]["sketch"]), "sketch"))
    return out


def plan(app, o, refs):
    """입력 바꾸기 계획 → (새 입력, 바꿀 값 dict) 또는 까닭(str)."""
    op = o.get("op"); p = o.get("params", {})
    E = [r for r in refs if r.get("kind") == "edge"]; F = [r for r in refs if r.get("kind") == "face"]
    if op == "wrap":
        if len(F) > 1:
            return "감싸기: 감길 곡면은 하나만 고르세요"
        if [r for r in refs if r.get("kind") not in ("edge", "face")]:
            return "감싸기: 모서리(감을 선)와 면(감길 곡면)만 고를 수 있습니다"
        oldE = [r for r in o["inputs"] if r.get("kind") == "edge"]; oldF = [r for r in o["inputs"] if r.get("kind") == "face"]
        return (E or oldE) + (F or oldF), {}
    if op == "revsurf":
        if F or len(E) != len(refs):
            return "회전 곡면: 모서리(단면 선 · 축 곧은 선)만 고를 수 있습니다"
        ax = str(p.get("axis", "Z")); oldE = _edge_refs(o)
        if ax == "pick" and not p.get("sketch") and len(oldE) >= 2:
            if len(E) == 1 and _is_line(app, E[0]):   # 곧은 선 하나 → 축만
                return oldE[:-1] + E, {}
            if len(E) >= 2 and _apart(app, E[:-1], E[-1]):   # 단면 + 떨어진 곧은 선 → 둘 다
                return list(E), {}
            return E + [oldE[-1]], {}   # 단면만 — 축 곧은 선은 그대로 뒤에
        ch = {}
        if p.get("sketch"):
            ch["sketch"] = ""
        if len(E) >= 2 and _apart(app, E[:-1], E[-1]):   # 마지막 곧은 선이 단면에서 떨어져 있으면 그것이 축
            ch["axis"] = "pick"
        elif ax in ("sketch", "pick"):
            ch["axis"] = "Z"
        return list(E), ch
    return None


def replace_inputs(app, sid, refs=None, _orig=R.replace_inputs):
    o = R._op(app, sid)
    if o is None or o.get("op") not in ("wrap", "revsurf"):
        return _orig(app, sid, refs)
    refs = GU.selection(app) if refs is None else refs
    if not refs:
        return _orig(app, sid, refs)
    pl = plan(app, o, refs)
    if isinstance(pl, str):
        R._say(app, f"입력 바꾸기 거절: {pl}", "bad"); return False
    new, ch = pl
    if not ch:
        return _orig(app, sid, new)
    old_p = dict(o.get("params", {}))
    real = app.push_undo

    def push_then_set(*a, **k):   # 되돌리기 칸은 값을 바꾸기 전 모습으로 한 칸만
        app.push_undo = real
        r = real(*a, **k); o.setdefault("params", {}).update(ch); return r
    app.push_undo = push_then_set
    try:
        ok = _orig(app, sid, new)
    finally:
        app.push_undo = real
    if not ok and o.get("params") != old_p:
        o["params"] = old_p; app.refresh_view()
        if getattr(app, "gsd_panel", None):
            app.gsd_panel.sync()
    elif ok and ch:
        txt = app.gsd_panel.report.text() if getattr(app, "gsd_panel", None) else ""
        R._say(app, txt + " · " + ", ".join(f"{R.KEY_NAMES.get(k, k)} → {v or '없음'}" for k, v in ch.items()))
    return ok


def install(app):
    if getattr(app, "_gsd_reedit2", False):
        return
    if not getattr(app, "_gsd_reedit", False):
        R.install(app)
    app._gsd_reedit2 = True
    _APP[0] = app
    if not getattr(R, "_reedit2", False):
        R.fields, R.ask, R.parents, R.replace_inputs = fields, ask, parents, replace_inputs
        R._reedit2 = True
    app.gsd_replace_inputs = lambda sid, refs=None: R.replace_inputs(app, sid, refs)
