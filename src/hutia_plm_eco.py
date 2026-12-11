# 휴티아 PLM 3차 — 설계 변경 요청(ECO) 묶음 승인 · 영향 범위 · 조립 개정 따라 올리기. 담당: 김호철.
#   hutia_plm_flow(부품 하나씩 작성 → 검토 → 승인) 위에 얹는다. 여러 부품을 한 건으로 묶어 같이 검토 · 승인한다.
#   기록   doc["plm"]["eco"] = [{"id": "ECO-0001", "title", "reason", "parts": [...], "state": 작성|검토|승인|반려,
#                               "by", "t", "flow": [...], "revs": {부품: [전 개정, 새 개정]}, "impact": {...}}]
#   흐름   create(작성자) → open_parts(승인된 부품을 새 개정으로 열기) → 고치기 → submit(묶음 검토 요청)
#          → review(검토자) → approve(승인자: 묶인 부품을 한꺼번에 승인, 하나라도 안 되면 아무것도 안 바뀜) | reject(까닭 필수)
#          승인 때 문서(조립)가 이미 승인돼 있었으면 조립 개정도 새로 올려 「작성」으로 돌린다(하위 개정이 바뀌었으니).
#   영향   impact(doc, 부품) = 그 부품이 걸린 구속 · 그 부품 이름을 식에 쓰는 다른 부품 · 같은 품번을 쓰는 부품.
#   지우지 않는다 — 반려 · 승인된 ECO 도 기록으로 남는다(PLM 변경 기록 규칙).
import copy

import hutia_plm as P
import hutia_plm_flow as F


def _list(doc):
    return doc.setdefault("plm", {}).setdefault("eco", [])


def get(doc, eco_id):
    for e in _list(doc):
        if e["id"] == eco_id:
            return e
    raise KeyError(f"ECO 가 없습니다: {eco_id}")


def impact(doc, part):
    """그 부품을 바꾸면 같이 볼 곳."""
    P._part(doc, part)
    mates = [f"{m['type']}: {m.get('base') or '-'} → {m['move']}" for m in doc.get("mates", []) if part in (m.get("base"), m.get("move"))]
    used = [n for n in F._parts_using(doc, part) if n != part]
    pn = (P._part(doc, part).get("plm") or {}).get("pn")
    same_pn = [p["name"] for p in doc["parts"] if p["name"] != part and pn and (p.get("plm") or {}).get("pn") == pn]
    return {"mates": mates, "used_by": used, "same_pn": same_pn}


def _step(e, by, frm, to, what, note=""):
    e["state"] = to
    e["flow"].append({"t": P._now(), "by": by, "from": frm, "to": to, "what": what, "note": note})


def create(doc, title, parts, by="", reason=""):
    """새 ECO(작성). 부품 이름이 하나라도 없으면 KeyError. 같은 부품이 다른 열린 ECO 에 있으면 ValueError(겹친 변경 막기)."""
    F.need(doc, by, "편집")
    if not parts:
        raise ValueError("ECO 에 넣을 부품이 없습니다")
    if not reason.strip():
        raise ValueError("변경 까닭을 적어 주세요")
    for n in parts:
        P._part(doc, n)
    for e in _list(doc):
        if e["state"] in ("작성", "검토"):
            both = set(e["parts"]) & set(parts)
            if both:
                raise ValueError(f"{', '.join(sorted(both))} 은 이미 열린 {e['id']} 에 있습니다")
    eid = f"ECO-{len(_list(doc)) + 1:04d}"
    e = {"id": eid, "title": title, "reason": reason, "parts": list(parts), "state": "작성", "by": by, "t": P._now(),
         "flow": [], "revs": {}, "impact": {n: impact(doc, n) for n in parts}}
    _list(doc).append(e)
    P._log(doc, "ECO", eid, f"만듦 — {title}({reason})", None, "작성", by=by)
    return eid


def open_parts(doc, eco_id, by=""):
    """묶인 부품 가운데 승인된 것을 새 개정(작성)으로 연다. 연 부품 {이름: (전, 새)}."""
    e = get(doc, eco_id)
    if e["state"] != "작성":
        raise ValueError(f"{eco_id} 은 {e['state']} 상태라 부품을 열 수 없습니다")
    out = {}
    for n in e["parts"]:
        if F.state(doc, n) == "승인":
            old = F._plm(doc, n).get("rev", "A")
            new = F.new_revision(doc, n, by=by, note=eco_id)
            e["revs"][n] = [old, new]; out[n] = (old, new)
    return out


def _all_or_nothing(doc, fn):
    keep = copy.deepcopy({k: doc[k] for k in ("parts", "plm") if k in doc})
    keep_log = copy.deepcopy(doc.get("plm_log"))
    try:
        return fn()
    except Exception:
        for k, v in keep.items():
            doc[k] = v
        if keep_log is not None:
            doc["plm_log"] = keep_log
        raise


def submit(doc, eco_id, by="", note=""):
    """묶음 검토 요청: 묶인 부품이 모두 「작성」이어야 한다(승인된 채면 open_parts 먼저)."""
    e = get(doc, eco_id)
    if e["state"] != "작성":
        raise ValueError(f"{eco_id} 은 {e['state']} 상태라 검토 요청을 할 수 없습니다")
    bad = [n for n in e["parts"] if F.state(doc, n) != "작성"]
    if bad:
        raise ValueError(f"작성 상태가 아닌 부품: {', '.join(bad)} — 승인된 부품은 open_parts 로 새 개정을 먼저 여세요")

    def go():
        for n in e["parts"]:
            F.submit(doc, n, by=by, note=eco_id)
        e2 = get(doc, eco_id); _step(e2, by, "작성", "검토", "검토 요청", note); e2["submitted_by"] = by
        P._log(doc, "ECO", eco_id, "검토 요청", "작성", "검토", by=by)
    _all_or_nothing(doc, go)
    return "검토"


def review(doc, eco_id, by="", note=""):
    e = get(doc, eco_id)
    if e["state"] != "검토":
        raise ValueError("검토 중인 ECO 만 검토 완료할 수 있습니다")

    def go():
        for n in e["parts"]:
            F.review(doc, n, by=by, note=eco_id)
        e2 = get(doc, eco_id); e2["reviewed_by"] = by
        e2["flow"].append({"t": P._now(), "by": by, "from": "검토", "to": "검토", "what": "검토 완료", "note": note})
        P._log(doc, "ECO", eco_id, "검토 완료", None, by, by=by)
    _all_or_nothing(doc, go)
    return "검토"


def approve(doc, eco_id, by="", note=""):
    """묶인 부품 모두 승인(하나라도 막히면 전부 되돌림). 문서(조립)가 승인 상태였으면 조립 개정을 올린다. 돌려줌 = 조립 새 개정 또는 None."""
    e = get(doc, eco_id)
    if e["state"] != "검토":
        raise ValueError("검토 중인 ECO 만 승인할 수 있습니다")

    def go():
        for n in e["parts"]:
            F.approve(doc, n, by=by, note=eco_id)
        e2 = get(doc, eco_id)
        for n in e2["parts"]:
            r = F._plm(doc, n).get("rev", "A")
            e2["revs"].setdefault(n, [r, r])[1] = r
        asm = None
        if F.state(doc, None) == "승인":
            old = F._plm(doc, None).get("rev", "A")
            pl = F._plm(doc, None); pl["rev"] = P.next_rev(old)
            pl.pop("reviewed_by", None); pl.pop("submitted_by", None)
            F._move(doc, None, "작성", by, f"하위 부품 변경({eco_id})으로 조립 개정 {pl['rev']}")
            P._log(doc, "개정", "문서", f"{eco_id} 로 조립 개정", old, pl["rev"], by=by)
            asm = (old, pl["rev"])
        e2["assembly_rev"] = asm
        _step(e2, by, "검토", "승인", "승인", note)
        P._log(doc, "ECO", eco_id, "승인", "검토", "승인", by=by)
        return asm
    return _all_or_nothing(doc, go)


def reject(doc, eco_id, by="", note=""):
    """묶음 반려 → ECO 「반려」(끝난 건으로 남김), 묶인 부품은 「작성」으로. 까닭 필수."""
    e = get(doc, eco_id)
    if not note.strip():
        raise ValueError("반려 까닭을 적어 주세요")
    if e["state"] != "검토":
        raise ValueError("검토 중인 ECO 만 반려할 수 있습니다")

    def go():
        for n in e["parts"]:
            F.reject(doc, n, by=by, note=f"{eco_id}: {note}")
        _step(get(doc, eco_id), by, "검토", "반려", "반려", note)
        P._log(doc, "ECO", eco_id, f"반려({note})", "검토", "반려", by=by)
    _all_or_nothing(doc, go)
    return "반려"


def table(doc):
    """ECO 목록 표 줄."""
    return [{"id": e["id"], "title": e["title"], "state": e["state"], "parts": ", ".join(e["parts"]),
             "revs": ", ".join(f"{n} {a}→{b}" for n, (a, b) in e["revs"].items()), "by": e["by"], "t": e["t"]} for e in _list(doc)]
