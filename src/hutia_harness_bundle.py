# 휴티아 배선 2차 — 묶음(번들) · 전선 길이표 · 굽힘 경고 모음 (주철민)
# 경로 · 굽힘 · 스윕 · 간섭은 김호철 hutia_harness(route · fillet_path · tube) 를 그대로 빌려 쓴다(그 파일은 안 고침).
#   묶음 = doc["bundles"] = [{"name": "바닥 묶음", "trunk": [[x, y, z]…] 세계 좌표 줄기, "members": [하네스 이름…],
#                             "bend": 줄기 굽힘 반경(없으면 묶음 지름 × 6), "min_bend": 최소 굽힘(없으면 묶음 지름 × 6)}]
#   하네스는 단자 → (via_in) → 줄기 → (via_out) → 단자 로 깔린다. 줄기 방향은 단자에서 가까운 끝부터 자동으로.
#   route_all(doc, built)  → 하네스 · 묶음을 모두 깔고 점검(묶음 결과는 b["result"])
#   length_table(doc)      → 길이표 줄 목록(하네스 + 묶음), table_lines(rows) · export_csv(rows, 경로)
#   hand_length(pts, R)    → 꺾은선 길이 - Σ2R·tan(θ/2) + ΣRθ (손 계산식, 검산용)
#   warnings(doc)          → 모든 경고(굽힘 반경 부족 · 간섭 · 전류 …) 한 줄씩
import csv
import math
import numpy as np

import hutia_harness as H

FILL = 0.75  # 굵기가 다른 전선 묶음의 채움률(원 채우기 대략값) — 같은 굵기면 H.BUNDLE 표를 쓴다


def bundle_od(ods):
    """전선(또는 하네스 묶음) 바깥지름 목록 → 묶음 바깥지름."""
    ods = [float(x) for x in ods if x]
    if not ods:
        return 0.0
    if max(ods) - min(ods) < 1e-9 and len(ods) in H.BUNDLE:
        return ods[0] * H.BUNDLE[len(ods)]
    return max(max(ods), math.sqrt(sum(x * x for x in ods) / FILL))


def set_bend_rule(doc, factor=4.0):
    """최소 굽힘 반경 규칙을 「묶음 지름 × factor」로 — min_bend 를 직접 적지 않은 하네스 · 묶음에 적는다(호철 기본은 ×6).
    돌려줌 = 바꾼 이름 목록. 사람이 적은 min_bend 는 건드리지 않는다."""
    out = []
    for h in doc.get("harness", []):
        if not h.get("min_bend") or h.get("_rule"):
            h["_rule"] = factor; h["min_bend"] = factor * H.wire_spec(dict(h, min_bend=None))[2]
            out.append(h["name"])
    for b in doc.get("bundles", []):
        if not b.get("min_bend") or b.get("_rule"):
            b["_rule"] = factor; b.pop("min_bend", None); out.append(b["name"])
    doc["bend_rule"] = factor
    return out


def hand_length(pts, R):
    """손 계산 길이 — 모서리마다 접선 길이 R·tan(θ/2) 두 번을 빼고 원호 R·θ 를 더한다(자리가 모자란 모서리는 없다고 본다)."""
    P = [np.asarray(p, float) for p in pts]
    L = sum(float(np.linalg.norm(P[k + 1] - P[k])) for k in range(len(P) - 1))
    for k in range(1, len(P) - 1):
        u = P[k] - P[k - 1]; v = P[k + 1] - P[k]
        th = math.acos(max(-1.0, min(1.0, float(u @ v / np.linalg.norm(u) / np.linalg.norm(v)))))
        L += -2 * R * math.tan(th / 2) + R * th
    return L


def _find(doc, name):
    return next((h for h in doc.get("harness", []) if h.get("name") == name), None)


def add_bundle(doc, name, trunk, members, **kw):
    b = {"name": name, "trunk": [list(map(float, p)) for p in trunk], "members": list(members)}
    b.update(kw)
    doc.setdefault("bundles", []).append(b)
    return b


def member_via(doc, h, b):
    """묶음에 든 하네스의 지나갈 점 = via_in + 줄기(가까운 끝부터) + via_out."""
    a, _ = H._world(doc, h["from"])
    T = [np.asarray(p, float) for p in b["trunk"]]
    if np.linalg.norm(T[-1] - a) < np.linalg.norm(T[0] - a):
        T = T[::-1]
    return [list(map(float, p)) for p in h.get("via_in", [])] + [p.tolist() for p in T] + \
           [list(map(float, p)) for p in h.get("via_out", [])]


def route_bundle(doc, b, built):
    """묶음 하나 — 멤버를 줄기 따라 깔고, 줄기 묶음 지름 · 굽힘 · 공유 길이를 점검한다."""
    res = {"name": b["name"], "members": list(b["members"]), "warnings": [], "checks": {}}
    ods, miss = [], []
    for nm in b["members"]:
        h = _find(doc, nm)
        if h is None:
            miss.append(nm); continue
        h["via"] = member_via(doc, h, b)
        h["bundle"] = b["name"]
        r = H.route(doc, h, built)
        ods.append(r["od"])
    if miss:
        res["warnings"].append("묶음에 없는 하네스: " + ", ".join(miss))
    od = bundle_od(ods)
    mb = float(b.get("min_bend") or float(doc.get("bend_rule") or H.BEND_FACTOR) * od)
    R = float(b.get("bend") or mb)
    pieces, bends, L = H.fillet_path(b["trunk"], R)
    tight = [x for x in bends if x["r"] < mb - 1e-6]
    res.update(od=round(od, 3), min_bend=round(mb, 3), bend=round(R, 3), points=b["trunk"], bends=bends, length=round(L, 3))
    res["checks"]["굽힘 반경"] = not tight
    if tight:
        res["warnings"].append(f"묶음 「{b['name']}」 굽힘 반경 부족 {len(tight)}곳 — 묶음 지름 {od:.1f} mm 라 최소 {mb:.1f} mm 인데 " +
                               ", ".join(f"{x['r']:.1f} mm({x['angle']:.0f}°)" for x in tight[:4]))
    res["ok"] = not tight and not miss
    res["_pieces"] = pieces
    b["result"] = {k: v for k, v in res.items() if not k.startswith("_")}
    return res


def route_all(doc, built=None):
    """하네스 · 묶음을 모두 깔고 점검. 돌려줌 = (하네스 결과 목록, 묶음 결과 목록)."""
    import hutia_model as M
    if built is None:
        built = M.rebuild_doc(doc)[0]
    inb = {nm for b in doc.get("bundles", []) for nm in b["members"]}
    bres = [route_bundle(doc, b, built) for b in doc.get("bundles", [])]
    hres = []
    for h in doc.get("harness", []):
        if h.get("name") not in inb:
            h.pop("bundle", None)
            hres.append(H.route(doc, h, built))
        else:
            hres.append(dict(h["result"]))
    return hres, bres


def tubes(doc, results=None):
    """3D 에 그릴 입체 [(이름, cq 입체, 통과?)…] — 하네스마다 + 묶음 줄기(묶음 지름)."""
    out = []
    for h in doc.get("harness", []):
        r = h.get("result")
        if r:
            out.append((h["name"], H.tube(r), bool(r.get("ok"))))
    for b in doc.get("bundles", []):
        r = b.get("result")
        if r:
            out.append((b["name"], H.tube(r), bool(r.get("ok"))))
    return out


def _part(end):
    return end.get("part") or "(세계 좌표)"


def length_table(doc):
    """길이표 — 하네스마다 한 줄, 묶음은 「묶음」 줄. 길이는 mm."""
    rows = []
    for i, h in enumerate(doc.get("harness", []), 1):
        r = h.get("result") or {}
        bends = r.get("bends") or []
        rows.append({"no": f"W{i}", "kind": "전선", "name": h.get("name", "하네스"), "from": _part(h["from"]), "to": _part(h["to"]),
                     "wire": r.get("wire") or (h.get("wire") if isinstance(h.get("wire"), str) else "사용자"),
                     "cores": int(h.get("cores", 1)), "od": r.get("od"), "bundle": h.get("bundle", ""),
                     "length": r.get("length"), "cut_length": r.get("cut_length"), "bends": len(bends),
                     "min_r": min((b["r"] for b in bends), default=None), "min_bend": r.get("min_bend"),
                     "ok": r.get("ok"), "warn": " / ".join(r.get("warnings") or [])})
    for j, b in enumerate(doc.get("bundles", []), 1):
        r = b.get("result") or {}
        bends = r.get("bends") or []
        rows.append({"no": f"B{j}", "kind": "묶음", "name": b["name"], "from": "", "to": "", "wire": "+".join(b["members"]),
                     "cores": sum(int((_find(doc, m) or {}).get("cores", 0)) for m in b["members"]), "od": r.get("od"),
                     "bundle": b["name"], "length": r.get("length"), "cut_length": None, "bends": len(bends),
                     "min_r": min((x["r"] for x in bends), default=None), "min_bend": r.get("min_bend"),
                     "ok": r.get("ok"), "warn": " / ".join(r.get("warnings") or [])})
    return rows


COLS = [("no", "번호"), ("kind", "종류"), ("name", "이름"), ("from", "시작"), ("to", "끝"), ("wire", "전선"), ("cores", "가닥"),
        ("od", "지름"), ("bundle", "묶음"), ("length", "경로 길이"), ("cut_length", "자를 길이"), ("bends", "굽힘"),
        ("min_r", "최소 r"), ("min_bend", "허용 r"), ("ok", "판정"), ("warn", "경고")]


def _cell(k, v):
    if v is None:
        return ""
    if k == "ok":
        return "통과" if v else "경고"
    if isinstance(v, float):
        return f"{v:.1f}"
    return str(v)


def table_lines(rows):
    """화면 · 대화에 찍을 글 줄."""
    out = [" | ".join(t for _, t in COLS[:-1])]
    for r in rows:
        out.append(" | ".join(_cell(k, r.get(k)) for k, _ in COLS[:-1]))
        if r.get("warn"):
            out.append("   ⚠ " + r["warn"])
    return out


def export_csv(rows, path):
    """엑셀에서 바로 열리게 UTF-8(BOM) CSV."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([t for _, t in COLS])
        for r in rows:
            w.writerow([_cell(k, r.get(k)) for k, _ in COLS])
    return path


def warnings(doc):
    out = []
    for h in doc.get("harness", []):
        out += [f"[{h.get('name')}] {w}" for w in (h.get("result") or {}).get("warnings", [])]
    for b in doc.get("bundles", []):
        out += [f"[{b['name']}] {w}" for w in (b.get("result") or {}).get("warnings", [])]
    return out
