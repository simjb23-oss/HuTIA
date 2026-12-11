# 휴티아 PLM 2차 — 승인 흐름(작성 → 검토 → 승인) · 사람별 권한 · 바뀐 곳 비교
# 담당: 김호철. hutia_plm(품번 · 개정 · 무게 · 변경 기록) 위에 얹는다. 모두 문서 기록(dict)에 붙어 .hutia 에 저장된다.
#   사람   doc["plm"]["users"] = {"홍길동": ["작성자", "검토자", "승인자", "관리자"]…}
#          비어 있으면 「권한 없이」(누구나 다 됨 — 옛 문서 그대로 쓰기). 한 명이라도 넣으면 그때부터 권한을 따진다.
#   상태   part["plm"]["state"] = "작성"|"검토"|"승인", ["reviewed_by"], ["submitted_by"]
#          대상이 None 이면 문서 전체(doc["plm"]).
#   승인본 plm["released"][개정] = {"t", "by", "flat": {주소: 값}, "mass_g"} — 그 개정의 치수 사진. 바뀐 곳 비교에 쓴다.
#   흐름   submit(작성→검토, 작성자) → review(검토 완료 표시, 검토자) → approve(검토→승인, 승인자) | reject(→작성, 검토자 · 승인자, 까닭 필수)
#          올린 사람은 자기 것을 검토 · 승인할 수 없다(직무 분리). 승인된 부품의 치수가 바뀌면 개정을 올리고 「작성」으로 돌린다.
import copy

import hutia_plm as P

ROLES = ("작성자", "검토자", "승인자", "관리자")
STATES = ("작성", "검토", "승인")
RIGHTS = {"편집": {"작성자", "관리자"}, "검토 요청": {"작성자", "관리자"}, "검토": {"검토자"}, "승인": {"승인자"},
          "반려": {"검토자", "승인자"}, "권한 설정": {"관리자"}}
_DIM_KINDS = {"치수", "스케치 치수", "판금", "재질", "파라미터", "부품"}


class Denied(PermissionError):
    pass


class Locked(Denied):
    """승인된 개정을 고치려 함 — new_revision() 으로 새 개정을 연 뒤 고친다."""


# ───────── 사람 · 권한 ─────────
def users(doc):
    return doc.setdefault("plm", {}).setdefault("users", {})


def set_roles(doc, name, roles, by=""):
    """사람 역할을 정한다(관리자만 — 표가 비어 있을 때는 누구나, 그 첫 사람은 관리자를 꼭 갖게 한다)."""
    us = users(doc)
    bad = [r for r in roles if r not in ROLES]
    if bad:
        raise ValueError(f"없는 역할: {', '.join(bad)} (있는 것: {', '.join(ROLES)})")
    if us:
        need(doc, by, "권한 설정")
    roles = list(dict.fromkeys(roles))
    if not us and "관리자" not in roles:
        roles.append("관리자")
    old = us.get(name)
    new_us = dict(us); new_us[name] = roles
    if not any("관리자" in r for r in new_us.values()):
        raise ValueError("관리자가 한 명은 있어야 합니다")
    us[name] = roles
    P._log(doc, "권한", "문서", f"권한/{name}", ", ".join(old) if old else None, ", ".join(roles), by=by)
    P._sync(doc)
    return roles


def remove_user(doc, name, by=""):
    us = users(doc)
    need(doc, by, "권한 설정")
    rest = {k: v for k, v in us.items() if k != name}
    if us and not any("관리자" in r for r in rest.values()):
        raise ValueError("관리자가 한 명은 있어야 합니다")
    old = us.pop(name, None)
    P._log(doc, "권한", "문서", f"권한/{name}", ", ".join(old) if old else None, None, by=by)
    P._sync(doc)


def can(doc, user, action, target=None):
    """(된다?, 까닭). 권한 표가 비어 있으면 늘 된다."""
    us = users(doc)
    if action not in RIGHTS:
        raise ValueError(f"모르는 일: {action}")
    if not us:
        return True, "권한 표 없음(누구나)"
    roles = set(us.get(user or "", []))
    if not roles:
        return False, f"「{user or '이름 없음'}」 은 이 문서 사람 표에 없습니다"
    if not roles & RIGHTS[action]:
        return False, f"{user} 님은 「{action}」 권한이 없습니다(필요: {' · '.join(sorted(RIGHTS[action]))})"
    if action == "편집" and target is not None and _plm(doc, target).get("state") == "검토":
        return False, "검토 중인 것은 고칠 수 없습니다 — 반려되거나 승인된 뒤 고쳐 주세요"
    return True, ""


def locked(doc, target=None):
    """승인된 개정이면 (True, 까닭)."""
    pl = _plm(doc, target)
    if pl.get("state") == "승인":
        return True, (f"「{_name(target)}」 개정 {pl.get('rev', 'A')} 은 승인되어 잠겨 있습니다 — "
                      f"[새 개정]으로 {P.next_rev(pl.get('rev', 'A'))} 를 연 뒤 고쳐 주세요")
    return False, ""


def guard_edit(doc, target, by=""):
    """고치기 전에 부른다(앱 · set_info). 잠긴 개정이면 Locked, 권한이 없으면 Denied. 막힌 시도는 기록에 남긴다."""
    lk, why = locked(doc, target)
    if lk:
        P._log(doc, "권한 경고", _name(target), "잠긴 개정 고치기 막음", _plm(doc, target).get("rev", "A"), by or "이름 없음", by=by)
        raise Locked(why)
    need(doc, by, "편집", target)


def new_revision(doc, target=None, by="", note=""):
    """승인 → 새 개정(A→B) 「작성」. 승인본 A 는 그대로 남는다(잠긴 채). 편집 권한(작성자 · 관리자)."""
    need(doc, by, "편집")
    pl = _plm(doc, target)
    if pl.get("state") != "승인":
        raise ValueError(f"「{_name(target)}」 은 승인 상태가 아니라 새 개정을 열 필요가 없습니다(지금 {state(doc, target)})")
    old = pl.get("rev", "A"); pl["rev"] = P.next_rev(old)
    pl.pop("reviewed_by", None); pl.pop("submitted_by", None)
    P._log(doc, "개정", _name(target), "새 개정" + (f"({note})" if note else ""), old, pl["rev"], by=by)
    _move(doc, target, "작성", by, f"새 개정 {pl['rev']}", note)
    return pl["rev"]


def need(doc, user, action, target=None):
    ok, why = can(doc, user, action, target)
    if not ok:
        raise Denied(why)


# ───────── 상태 ─────────
def _plm(doc, target):
    if target is None:
        return doc.setdefault("plm", {})
    return P._part(doc, target).setdefault("plm", {})


def _name(target):
    return "문서" if target is None else target


def state(doc, target=None):
    return _plm(doc, target).get("state", "작성")


def _move(doc, target, new, by, what, note=""):
    pl = _plm(doc, target)
    old = pl.get("state", "작성")
    pl["state"] = new
    pl.setdefault("flow", []).append({"t": P._now(), "by": by, "from": old, "to": new, "what": what, "note": note})
    P._log(doc, "승인 흐름", _name(target), what + (f"({note})" if note else ""), old, new, by=by)
    P._sync(doc)
    return new


def submit(doc, target=None, by="", note=""):
    """작성 → 검토(검토 요청)."""
    need(doc, by, "검토 요청")
    if state(doc, target) != "작성":
        raise ValueError(f"「{_name(target)}」 은 지금 {state(doc, target)} 상태라 검토 요청을 할 수 없습니다")
    pl = _plm(doc, target)
    pl["submitted_by"] = by; pl.pop("reviewed_by", None)
    return _move(doc, target, "검토", by, "검토 요청", note)


def review(doc, target=None, by="", note=""):
    """검토 완료 표시(상태는 검토 그대로, 승인자가 승인할 수 있게 됨)."""
    need(doc, by, "검토")
    pl = _plm(doc, target)
    if state(doc, target) != "검토":
        raise ValueError("검토 중인 것만 검토 완료할 수 있습니다")
    if users(doc) and by == pl.get("submitted_by"):
        raise Denied("올린 사람은 자기 것을 검토할 수 없습니다")
    pl["reviewed_by"] = by
    pl.setdefault("flow", []).append({"t": P._now(), "by": by, "from": "검토", "to": "검토", "what": "검토 완료", "note": note})
    P._log(doc, "승인 흐름", _name(target), "검토 완료" + (f"({note})" if note else ""), None, by, by=by)
    P._sync(doc)
    return "검토"


def approve(doc, target=None, by="", note=""):
    """검토 → 승인. 검토 완료가 있어야 하고, 올린 사람 · 검토한 사람이 아니어야 한다. 그 개정의 치수 사진을 남긴다."""
    need(doc, by, "승인")
    pl = _plm(doc, target)
    if state(doc, target) != "검토":
        raise ValueError("검토 중인 것만 승인할 수 있습니다")
    if users(doc):
        if not pl.get("reviewed_by"):
            raise Denied("검토자가 검토 완료를 해야 승인할 수 있습니다")
        if by in (pl.get("submitted_by"), pl.get("reviewed_by")):
            raise Denied("올린 사람 · 검토한 사람은 승인할 수 없습니다")
    rev = pl.get("rev", "A")
    pl.setdefault("released", {})[rev] = {"t": P._now(), "by": by, "flat": flat(doc, target),
                                         "mass_g": pl.get("mass_g") if target is not None else _doc_mass(doc)}
    return _move(doc, target, "승인", by, f"승인(개정 {rev})", note)


def reject(doc, target=None, by="", note=""):
    """검토 → 작성(반려). 까닭이 꼭 있어야 한다."""
    need(doc, by, "반려")
    if not note.strip():
        raise ValueError("반려 까닭을 적어 주세요")
    if state(doc, target) != "검토":
        raise ValueError("검토 중인 것만 반려할 수 있습니다")
    pl = _plm(doc, target)
    if users(doc) and by == pl.get("submitted_by"):
        raise Denied("올린 사람은 자기 것을 반려할 수 없습니다")
    pl.pop("reviewed_by", None)
    return _move(doc, target, "작성", by, "반려", note)


def _doc_mass(doc):
    ms = [p.get("plm", {}).get("mass_g") for p in doc["parts"]]
    return None if any(m is None for m in ms) else round(sum(ms), 4)


# ───────── 변경이 들어왔을 때(hutia_plm.after_rebuild 가 부름) ─────────
def _parts_using(doc, pname):
    import re
    pat = re.compile(r"(?<![\w가-힣])" + re.escape(pname) + r"(?![\w가-힣])")
    hits = []
    for p in doc["parts"]:
        txt = P.json.dumps([p.get("features", []), p.get("sheet")], ensure_ascii=False)
        if any(pat.search(s) for s in _exprs(txt)):
            hits.append(p["name"])
    return hits


def _exprs(txt):
    import re
    return re.findall(r'"(=[^"]*)"', txt)


def on_changes(doc, entries):
    """새 변경 기록 줄을 보고 (1) 승인된 부품이 바뀌었으면 개정을 올리고 「작성」으로, (2) 편집 권한 없는 사람이 고쳤으면 경고 줄."""
    if not entries:
        return []
    by = doc.get("_user", "")
    touched = set()
    for e in entries:
        if e["kind"] not in _DIM_KINDS:
            continue
        if e["kind"] == "파라미터":
            touched.update(_parts_using(doc, e["what"].split("/", 1)[-1]))
        elif e["kind"] == "부품":
            continue
        else:
            touched.add(e["part"])
    out = []
    names = {p["name"] for p in doc["parts"]}
    for n in sorted(touched & names):
        ok, why = can(doc, by, "편집", None)
        if users(doc) and not ok:
            out.append(P._log(doc, "권한 경고", n, "권한 없는 사람이 고침", None, by or "이름 없음", by=by))
        pl = _plm(doc, n)
        if pl.get("state") == "승인":
            old = pl.get("rev", "A"); pl["rev"] = P.next_rev(old)
            pl["state"] = "작성"; pl.pop("reviewed_by", None); pl.pop("submitted_by", None)
            pl.setdefault("flow", []).append({"t": P._now(), "by": by, "from": "승인", "to": "작성", "what": "승인 후 변경 → 새 개정"})
            out.append(P._log(doc, "개정", n, f"승인 후 변경 → 개정 {pl['rev']} 작성", old, pl["rev"], by=by))
        elif pl.get("state") == "검토":
            out.append(P._log(doc, "권한 경고", n, "검토 중에 고쳐짐 — 검토를 다시 받아야 함", "검토", "작성", by=by))
            pl["state"] = "작성"; pl.pop("reviewed_by", None)
    if any(out):
        P._sync(doc)
    return [e for e in out if e]


# ───────── 바뀐 곳 비교 ─────────
def flat(doc, target=None, env=None):
    """치수 사진 {주소: 값} — 부품 하나(target) 또는 문서 전체(None). 파라미터는 문서 전체일 때 · 그 부품이 쓰는 것만."""
    snap = P.snapshot(doc, env)
    out = {}
    use = None if target is None else set(_param_names_used(doc, target))
    for k, (lab, v, val) in snap.items():
        if k[0] == "P":
            if use is not None and k[1] not in use:
                continue
        elif target is not None and k[1] != target:
            continue
        if k[0] in ("pn", "rev"):
            continue
        key = lab if lab not in out else f"{lab}#{k[2] if len(k) > 2 else ''}"
        out[key] = v if not isinstance(v, float) else round(v, 6)
    return out


def _param_names_used(doc, target):
    import re
    p = P._part(doc, target)
    txt = " ".join(_exprs(P.json.dumps([p.get("features", []), p.get("sheet")], ensure_ascii=False)))
    names = {r["name"] for r in doc.get("params", [])}
    found = set()
    for n in names:
        if re.search(r"(?<![\w가-힣])" + re.escape(n) + r"(?![\w가-힣])", txt):
            found.add(n)
    # 파라미터 식이 다른 파라미터를 부르면 그것도(따라 바뀌는 값)
    for _ in range(5):
        more = set()
        for r in doc.get("params", []):
            if r["name"] in found:
                for n in names:
                    if re.search(r"(?<![\w가-힣])" + re.escape(n) + r"(?![\w가-힣])", str(r.get("expr", ""))):
                        more.add(n)
        if more <= found:
            break
        found |= more
    return sorted(found)


def diff(a, b):
    """두 치수 사진 비교 → [{"what", "kind": 바뀜|추가|삭제, "old", "new"}…] (주소 순)."""
    rows = []
    for k in sorted(set(a) | set(b)):
        if k not in a:
            rows.append({"what": k, "kind": "추가", "old": None, "new": b[k]})
        elif k not in b:
            rows.append({"what": k, "kind": "삭제", "old": a[k], "new": None})
        elif a[k] != b[k]:
            rows.append({"what": k, "kind": "바뀜", "old": a[k], "new": b[k]})
    return rows


def compare_rev(doc, target=None, rev_a=None, rev_b="현재"):
    """승인된 개정끼리 또는 승인본 ↔ 지금. rev_a 가 없으면 가장 최근 승인본. 돌려줌 = diff 줄 + 무게 줄."""
    pl = _plm(doc, target)
    rel = pl.get("released", {})
    if not rel:
        raise ValueError(f"「{_name(target)}」 은 아직 승인된 개정이 없습니다")
    rev_a = rev_a or sorted(rel, key=lambda r: (len(r), r))[-1]
    if rev_a not in rel:
        raise ValueError(f"승인된 개정에 {rev_a} 가 없습니다(있는 것: {', '.join(rel)})")
    a = rel[rev_a]["flat"]; ma = rel[rev_a].get("mass_g")
    if rev_b == "현재":
        b = flat(doc, target); mb = pl.get("mass_g") if target is not None else _doc_mass(doc)
    else:
        b = rel[rev_b]["flat"]; mb = rel[rev_b].get("mass_g")
    rows = diff(a, b)
    if ma is not None and mb is not None and abs(ma - mb) > 1e-6:
        rows.append({"what": f"{_name(target)}/무게(g)", "kind": "바뀜", "old": round(ma, 3), "new": round(mb, 3)})
    return rows


def compare_docs(doc_a, doc_b):
    """두 문서(예: 저장본 두 개) 전체 비교 — 부품 추가 · 삭제 · 치수 · 파라미터 · 재질 · 무게."""
    rows = diff(flat(doc_a), flat(doc_b))
    ma = {p["name"]: p.get("plm", {}).get("mass_g") for p in doc_a["parts"]}
    mb = {p["name"]: p.get("plm", {}).get("mass_g") for p in doc_b["parts"]}
    for n in sorted(set(ma) & set(mb)):
        if ma[n] is not None and mb[n] is not None and abs(ma[n] - mb[n]) > 1e-6:
            rows.append({"what": f"{n}/무게(g)", "kind": "바뀜", "old": round(ma[n], 3), "new": round(mb[n], 3)})
    return rows


def export_compare(rows, path, title="바뀐 곳 비교"):
    """비교 줄 → 엑셀(시트 하나)."""
    sheet = [["무엇", "구분", "이전 값", "새 값"]] + [[r["what"], r["kind"], P._cell(r["old"]), P._cell(r["new"])] for r in rows]
    return P.write_xlsx(path, [(title, sheet, [40, 8, 20, 20], None)])
