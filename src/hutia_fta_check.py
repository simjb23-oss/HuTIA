# 휴티아 3D 공차 의미 검사(카티아 FTA 「Semantic check」 같은 것) — ISO 1101 / 5459 / 2692 기준 (주철민)
# hutia_fta 가 part["fta"] 에 적은 주석 목록을 읽어 규칙에 어긋나는 것을 찾고, 한국어 보고 글과 자동 고침 제안을 낸다.
#   check(part 또는 주석 목록)   → 문제 목록 [{"rule", "severity": "오류"|"경고", "id", "key", "message", "how", "fix"}…]
#   check_doc(doc)               → {부품 이름: 문제 목록}(fta 있는 부품만)
#   report(문제 목록, 이름)       → 한국어 보고 글(줄 목록)
#   apply_fixes(part, 문제 목록)  → 자동으로 고칠 수 있는 것(fix 가 있는 것)을 고친 새 주석 목록(원본은 안 건드림)
#   RULES                        → {규칙 id: (심각도, 제목, 설명, 고칠 방법)}
# 주석 모양(hutia_fta 그대로) + 이 검사가 더 읽는 선택 필드:
#   gdt  : "modifier": "M"|"L"|None(공차 값 뒤 Ⓜ/Ⓛ), "ted": True 또는 TED 글 목록(위치를 정하는 이론 정확 치수)
#          "datums" 칸에 "A(M)" · "B(L)" 처럼 데이텀 수식어를 붙여도 된다
#   dim  : "basic": True → 이론 정확 치수(상자 치수, 공차 없음)
#   face : plane {"z", "normal"(±1) 또는 "n": [x,y,z]} · cyl {"d", "outer", "axis": [x,y,z], "xy": [x,y], "n": 구멍 개수, "at"}
#          cyl 의 축은 따로 안 적으면 부품 축(원점, Z) 위로 본다(hutia_fta 의 축대칭 부품 기준). "n" > 1 = 구멍 무리(패턴).
import copy

import numpy as np

FORM = {"flatness", "straightness", "circularity", "cylindricity"}                 # 데이텀 금지
NEED_DATUM = {"position", "parallelism", "perpendicularity", "angularity", "concentricity",
              "symmetry", "runout", "total_runout"}                                 # 데이텀 필요
ORIENT = {"parallelism", "perpendicularity", "angularity"}                          # 자리(이동)는 상관없음
RUNOUT = {"runout", "total_runout"}
NO_MOD = {"runout", "total_runout", "circularity", "cylindricity", "line_profile", "surface_profile"}  # Ⓜ/Ⓛ 못 씀
NAMES = {"flatness": "평면도", "straightness": "직진도", "circularity": "진원도", "cylindricity": "원통도",
         "parallelism": "평행도", "perpendicularity": "직각도", "angularity": "경사도", "position": "위치도",
         "concentricity": "동심도", "symmetry": "대칭도", "runout": "원주 흔들림", "total_runout": "온 흔들림",
         "line_profile": "선의 윤곽도", "surface_profile": "면의 윤곽도"}
DIM_NAMES = {"height": "높이", "outer_d": "바깥 Ø", "bore_d": "안지름 Ø", "depth": "속 깊이", "wall": "벽", "floor": "바닥"}
BIG_RATIO = 0.1     # 공차 값이 형체 크기의 10 % 를 넘으면 지나치게 큼
BIG_ABS = 2.0       # 크기를 모를 때 기준(mm)

ERR, WARN = "오류", "경고"
RULES = {
    "FTA-D01": (ERR, "형상 공차에 데이텀", "평면도 · 직진도 · 진원도 · 원통도는 형체 자기 모양만 보는 공차라 데이텀을 쓰지 않는다(ISO 1101).",
                "데이텀 칸을 비운다."),
    "FTA-D02": (ERR, "데이텀 없는 자세 · 위치 · 흔들림 공차", "위치 · 평행 · 직각 · 경사 · 동심 · 대칭 · 흔들림은 기준(데이텀) 없이 뜻이 없다.",
                "알맞은 데이텀을 붙인다(평면 자세 → 바닥 A, 축 관련 → 축 B)."),
    "FTA-D03": (ERR, "데이텀 순서에 같은 글자 두 번", "데이텀 칸(1차 · 2차 · 3차)에 같은 데이텀이 거듭 나온다(ISO 5459).",
                "겹친 글자를 지운다."),
    "FTA-D04": (ERR, "없는 데이텀 참조", "공차가 가리키는 데이텀 글자가 이 부품에 정의되어 있지 않다(또는 끊김).",
                "데이텀을 정의하거나 있는 데이텀으로 바꾼다."),
    "FTA-D05": (WARN, "데이텀 체계가 자유도를 다 못 막음", "1차 · 2차 · 3차 데이텀이 이 공차에 필요한 자유도를 다 고정하지 못한다"
                " (예: 평면 + 축만으로는 축 둘레 회전이 남아 구멍 무리의 방향이 안 정해짐).",
                "3차 데이텀(다른 평면 · 구멍 · 홈)을 더한다. 방향이 기능상 상관없으면 무시해도 된다."),
    "FTA-D06": (WARN, "쓸모없는 데이텀", "앞 데이텀이 이미 막은 자유도만 막는 데이텀이다(예: 평행한 두 평면).",
                "그 데이텀을 빼거나 다른 방향 형체로 바꾼다."),
    "FTA-V01": (ERR, "공차 값 0 이하", "기하 공차 값 · 치수 공차 폭은 0 보다 커야 한다.", "양수 값으로 바꾼다."),
    "FTA-V02": (WARN, "공차 값이 지나치게 큼", f"공차 값이 형체 크기의 {BIG_RATIO:.0%} 를 넘는다(크기를 모르면 {BIG_ABS:g} mm).",
                "값을 줄이거나 형체 크기를 확인한다."),
    "FTA-M01": (ERR, "크기 형체가 아닌 곳에 Ⓜ/Ⓛ", "최대 · 최소 실체 조건은 크기 형체(원통 · 마주 보는 두 평면)에만 쓴다(ISO 2692).",
                "수식어를 지운다."),
    "FTA-M02": (ERR, "Ⓜ/Ⓛ 를 못 쓰는 공차 종류", "흔들림 · 진원도 · 원통도 · 윤곽도에는 실체 조건 수식어를 쓸 수 없다.", "수식어를 지운다."),
    "FTA-T01": (ERR, "TED 없는 위치도", "위치도는 형체의 참 자리를 이론 정확 치수(상자 치수)로 정해야 한다(ISO 1101).",
                "구멍 자리(피치원 · 간격)를 상자 치수(TED)로 붙인다."),
    "FTA-X01": (WARN, "같은 형체에 같은 공차 중복", "한 형체에 같은 종류 기하 공차가 둘 이상 있다(값이 다르면 어느 것을 따를지 모름).",
                "하나만 남긴다(더 엄한 값)."),
    "FTA-S01": (WARN, "크기 공차 없는 크기 형체", "기하 공차 · 데이텀이 붙은 원통(크기 형체)에 지름 치수 공차가 없다.",
                "지름 치수와 공차(또는 일반 공차)를 붙인다."),
    "FTA-R01": (ERR, "흔들림 데이텀이 축이 아님", "흔들림은 회전 축(원통 데이텀 축) 기준으로만 잰다.", "원통 형체 축 데이텀(B 등)으로 바꾼다."),
    "FTA-R02": (WARN, "흔들림 대상이 회전체가 아님", "흔들림은 회전체 면(원통 · 원뿔 · 축에 수직인 끝면)에만 쓴다.",
                "원통 면으로 옮기거나 다른 공차(평면도 · 직각도)로 바꾼다."),
    "FTA-L01": (WARN, "끊긴 주석", "모양이 바뀌어 면을 다시 찾지 못한 주석이다(status=끊김).", "면을 다시 고르거나 지운다."),
}


# ───────── 작은 도구 ─────────
def _anns(part):
    return part.get("fta", []) if isinstance(part, dict) else list(part)


def _split(ref):
    """「A(M)」 · 「AⓂ」 → ("A", "M")."""
    s = str(ref).strip()
    for m, ks in (("M", ("(M)", "Ⓜ")), ("L", ("(L)", "Ⓛ"))):
        for k in ks:
            if s.endswith(k):
                return s[: -len(k)].strip(), m
    return s, None


def _name(a):
    if a["kind"] == "gdt":
        return NAMES.get(a["key"], a["key"])
    if a["kind"] == "dim":
        return DIM_NAMES.get(a["key"], a["key"])
    return "데이텀 " + str(a.get("letter", a["key"]))


def _is_size(face):
    if not face:
        return False
    t = face.get("type")
    return t in ("cyl", "cyl_pair", "cone", "sphere", "width") or (t == "plane" and face.get("pair") is not None)


def _size(face, anns):
    """형체 크기(mm) — 원통이면 지름, 마주 보는 평면이면 거리, 평면은 부품 높이 · 바깥 지름 중 큰 것."""
    if not face:
        return None
    t = face.get("type")
    if t in ("cyl", "cone", "sphere") and face.get("d"):
        return float(face["d"])
    if t == "plane" and face.get("pair") is not None and face.get("z") is not None:
        return abs(float(face["pair"]) - float(face["z"]))
    if t == "plane":
        v = [a["value"] for a in anns if a["kind"] == "dim" and a["key"] in ("height", "outer_d") and a.get("value")]
        return max(v) if v else None
    return None


def _feat_key(face):
    """같은 형체인지 견줄 열쇠(값 반올림)."""
    if not face:
        return None
    return tuple(sorted((k, tuple(round(float(x), 4) for x in v) if isinstance(v, (list, tuple))
                         else round(float(v), 4) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                        for k, v in face.items()))


def _same_cyl(f1, f2):
    if not f1 or not f2:
        return False
    d1 = f1.get("d")
    if f2.get("type") == "cyl_pair":
        return f1.get("type") == "cyl" and any(abs(float(d1) - float(x)) < 1e-4 for x in f2.get("d", []))
    return f1.get("type") == f2.get("type") == "cyl" and d1 is not None and f2.get("d") is not None \
        and abs(float(d1) - float(f2["d"])) < 1e-4 and bool(f1.get("outer")) == bool(f2.get("outer"))


# ───────── 자유도(나사 이론, 6 = 회전 3 + 이동 3) ─────────
def _perp(n):
    n = np.asarray(n, float); n = n / np.linalg.norm(n)
    h = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = np.cross(n, h); e1 /= np.linalg.norm(e1)
    return n, e1, np.cross(n, e1)


def _geom(face):
    """면 → ("plane", 법선, 점) | ("axis", 방향, 점) | ("pattern", 방향, 점) | None."""
    if not face:
        return None
    t = face.get("type")
    if t == "plane":
        n = face.get("n") or [0, 0, face.get("normal", 1) or 1]
        return "plane", np.asarray(n, float), np.array([0.0, 0.0, float(face.get("z", 0) or 0)])
    if t in ("cyl", "cone"):
        ax = np.asarray(face.get("axis") or [0, 0, 1], float)
        xy = face.get("xy") or [0, 0]
        p = np.array([float(xy[0]), float(xy[1]), 0.0])
        return ("pattern" if (face.get("n") or 1) > 1 else "axis"), ax, p
    return None


def _constraints(g):
    """데이텀 형체가 막는 비틀림(w, v) 줄들. 점 x 의 속도 = v + w × x."""
    kind, n, p = g
    n, e1, e2 = _perp(n)
    z = np.zeros(3)
    if kind == "plane":   # 법선 방향 이동 1 + 법선 아닌 회전 2
        return [np.r_[np.cross(p, n), n], np.r_[e1, z], np.r_[e2, z]]
    # 축(구멍 무리도 무리 축으로): 축에 수직 회전 2 + 축 위 점의 수직 이동 2
    return [np.r_[e1, z], np.r_[e2, z], np.r_[np.cross(p, e1), e1], np.r_[np.cross(p, e2), e2]]


def _invariant(g, orient=False):
    """이 형체를 움직여도 모양이 같은 비틀림(이 방향 자유도는 안 막혀도 됨)."""
    out = []
    if g:
        kind, n, p = g
        n, e1, e2 = _perp(n)
        z = np.zeros(3)
        if kind == "plane":
            out = [np.r_[z, e1], np.r_[z, e2], np.r_[n, np.cross(p, n)]]
        elif kind == "axis":
            out = [np.r_[z, n], np.r_[n, np.cross(p, n)]]
        else:
            out = [np.r_[z, n]]
    if orient:   # 자세 공차 — 자리 이동은 상관없음
        out += [np.r_[np.zeros(3), e] for e in np.eye(3)]
    return out


def _rank(rows):
    return int(np.linalg.matrix_rank(np.array(rows), tol=1e-7)) if rows else 0


def dof(datum_faces, target_face=None, orient=False):
    """데이텀 면들(순서대로) → {"locked": 막은 수, "free": 남은 수, "uncovered": 공차에 필요한데 남은 수, "redundant": [쓸모없는 순번]}."""
    rows, red = [], []
    for i, f in enumerate(datum_faces):
        g = _geom(f)
        if g is None:
            continue
        r0 = _rank(rows)
        rows += _constraints(g)
        if _rank(rows) == r0:
            red.append(i)
    locked = _rank(rows)
    if rows:
        _, s, vt = np.linalg.svd(np.array(rows))
        free = vt[int((s > 1e-7).sum()):]
    else:
        free = np.eye(6)
    inv = _invariant(_geom(target_face), orient)
    ri = _rank(inv)
    unc = _rank(inv + list(free)) - ri if len(free) else 0
    return {"locked": locked, "free": 6 - locked, "uncovered": unc, "redundant": red}


# ───────── 검사 ─────────
def _issue(rule, a, msg, fix=None):
    sev, title, _, how = RULES[rule]
    return {"rule": rule, "severity": sev, "title": title, "id": a.get("id", "") if a else "",
            "key": a.get("key", "") if a else "", "message": msg, "how": how, "fix": fix}


def check(part):
    """주석 목록(또는 part)을 검사 → 문제 목록(오류 먼저)."""
    anns = _anns(part)
    out = []
    for a in anns:
        if a.get("status", "ok") != "ok":
            out.append(_issue("FTA-L01", a, f"{a.get('id')} {_name(a)} — 면을 잃었습니다", {"op": "remove", "id": a.get("id")}))
    ok = [a for a in anns if a.get("status", "ok") == "ok"]
    datums = {str(a.get("letter", a["key"])): a for a in ok if a["kind"] == "datum"}
    dims = [a for a in ok if a["kind"] == "dim"]
    gdts = [a for a in ok if a["kind"] == "gdt"]
    has_basic = any(d.get("basic") for d in dims)

    # 치수 공차 값
    for a in dims:
        t = a.get("tol")
        if a.get("basic") or t is None:
            continue
        if isinstance(t, (list, tuple)):
            if float(t[0]) - float(t[1]) <= 0:
                out.append(_issue("FTA-V01", a, f"{a['id']} {_name(a)} 공차 폭 {float(t[0]) - float(t[1]):g} (위 {t[0]} / 아래 {t[1]})",
                                  {"op": "set_tol", "id": a["id"], "tol": None}))
        elif float(t) <= 0:
            out.append(_issue("FTA-V01", a, f"{a['id']} {_name(a)} 공차 ±{t}", {"op": "set_tol", "id": a["id"], "tol": None}))

    seen = {}
    for a in gdts:
        k, nm, face = a["key"], _name(a), a.get("face") or {}
        refs = [_split(r) for r in (a.get("datums") or [])]
        letters = [r[0] for r in refs]
        # 데이텀 필요 여부
        if k in FORM and letters:
            out.append(_issue("FTA-D01", a, f"{a['id']} {nm} 에 데이텀 {' | '.join(letters)}", {"op": "set_datums", "id": a["id"], "datums": []}))
        if k in NEED_DATUM and not letters:
            sug = None
            if k in RUNOUT or k == "concentricity":
                sug = next((L for L, d in datums.items() if (d.get("face") or {}).get("type") in ("cyl", "cone")), None)
            else:
                sug = next((L for L, d in datums.items() if (d.get("face") or {}).get("type") == "plane"), None)
            out.append(_issue("FTA-D02", a, f"{a['id']} {nm} 에 데이텀이 없습니다" + (f" — {sug} 추천" if sug else ""),
                              {"op": "set_datums", "id": a["id"], "datums": [sug]} if sug else None))
        # 순서 중복 · 없는 데이텀
        if len(set(letters)) < len(letters):
            uniq = []
            for r in a.get("datums") or []:
                if _split(r)[0] not in [_split(u)[0] for u in uniq]:
                    uniq.append(r)
            out.append(_issue("FTA-D03", a, f"{a['id']} {nm} 데이텀 {' | '.join(letters)}", {"op": "set_datums", "id": a["id"], "datums": uniq}))
        miss = [L for L in dict.fromkeys(letters) if L not in datums]
        if miss:
            keep = [r for r in a.get("datums") or [] if _split(r)[0] in datums]
            out.append(_issue("FTA-D04", a, f"{a['id']} {nm} 가 없는 데이텀 {', '.join(miss)} 을 가리킵니다",
                              {"op": "set_datums", "id": a["id"], "datums": keep} if keep or k in FORM else None))
        # 자유도
        present = [L for L in dict.fromkeys(letters) if L in datums]
        dfaces = [datums[L].get("face") for L in present]
        if k in NEED_DATUM and dfaces:
            r = dof(dfaces, face, orient=k in ORIENT or k in RUNOUT)   # 흔들림도 자리(이동)는 안 봄
            if r["uncovered"] > 0:
                out.append(_issue("FTA-D05", a, f"{a['id']} {nm} | {' | '.join(letters)} — 막은 자유도 {r['locked']}/6, "
                                                f"이 공차에 필요한데 남은 자유도 {r['uncovered']}"))
            for i in r["redundant"]:
                L = present[i]
                out.append(_issue("FTA-D06", a, f"{a['id']} {nm} 의 데이텀 {L} 은 앞 데이텀이 막은 것만 막습니다",
                                  {"op": "set_datums", "id": a["id"], "datums": [r_ for r_ in a["datums"] if _split(r_)[0] != L]}))
        # 흔들림
        if k in RUNOUT and letters:
            axes = [L for L in letters if L in datums and (datums[L].get("face") or {}).get("type") in ("cyl", "cone")]
            if not axes and all(L in datums for L in letters):
                sug = next((L for L, d in datums.items() if (d.get("face") or {}).get("type") in ("cyl", "cone")), None)
                out.append(_issue("FTA-R01", a, f"{a['id']} {nm} 데이텀 {' | '.join(letters)} 에 회전 축이 없습니다" + (f" — {sug} 추천" if sug else ""),
                                  {"op": "set_datums", "id": a["id"], "datums": [sug]} if sug else None))
        if k in RUNOUT:
            g = _geom(face)
            rot = face.get("type") in ("cyl", "cone", "sphere") or (g and g[0] == "plane" and abs(abs(_perp(g[1])[0][2]) - 1) < 1e-6)
            if not rot:
                out.append(_issue("FTA-R02", a, f"{a['id']} {nm} 대상 면 종류 {face.get('type')}"))
        # 값
        v = a.get("value")
        if v is None or float(v) <= 0:
            out.append(_issue("FTA-V01", a, f"{a['id']} {nm} 값 {v}"))
        else:
            size = _size(face, ok)
            lim = BIG_RATIO * size if size else BIG_ABS
            if float(v) > lim:
                out.append(_issue("FTA-V02", a, f"{a['id']} {nm} {float(v):g} mm > 기준 {lim:g} mm" + (f" (형체 크기 {size:g})" if size else ""),
                                  {"op": "set_value", "id": a["id"], "value": round(lim, 4)}))
        # 수식어
        mod = a.get("modifier")
        if mod:
            if k in NO_MOD:
                out.append(_issue("FTA-M02", a, f"{a['id']} {nm} 에 Ⓜ/Ⓛ({mod})", {"op": "set_modifier", "id": a["id"], "modifier": None}))
            elif not _is_size(face):
                out.append(_issue("FTA-M01", a, f"{a['id']} {nm} 대상({face.get('type')})이 크기 형체가 아닌데 {mod}",
                                  {"op": "set_modifier", "id": a["id"], "modifier": None}))
        for L, m in refs:
            if m and L in datums and not _is_size(datums[L].get("face")):
                out.append(_issue("FTA-M01", a, f"{a['id']} {nm} 데이텀 {L}({m}) — 데이텀 {L} 은 크기 형체가 아닙니다",
                                  {"op": "set_datums", "id": a["id"], "datums": [L2 if L2 == L else r for (L2, _), r in zip(refs, a["datums"])]}))
        # TED
        if k == "position" and not a.get("ted") and not has_basic:
            out.append(_issue("FTA-T01", a, f"{a['id']} {nm} — 자리를 정하는 상자 치수가 없습니다",
                              {"op": "set_ted", "id": a["id"], "ted": True}))
        # 중복
        fk = (k, _feat_key(face))
        if fk in seen:
            b = seen[fk]
            out.append(_issue("FTA-X01", a, f"{a['id']} 와 {b['id']} 가 같은 형체에 {nm}" +
                              (f" (값 {b.get('value')} ≠ {v})" if b.get("value") != v else ""),
                              {"op": "remove", "id": a["id"] if (v or 0) >= (b.get("value") or 0) else b["id"]}))
        else:
            seen[fk] = a

    # 크기 공차 없는 크기 형체(원통)
    done = set()
    for a in gdts + list(datums.values()):
        face = a.get("face") or {}
        if face.get("type") != "cyl" or _feat_key(face) in done:
            continue
        done.add(_feat_key(face))
        if not any(_same_cyl(face, d.get("face")) and not d.get("basic") for d in dims):
            out.append(_issue("FTA-S01", a, f"{a['id']} {_name(a)} 대상 Ø{float(face.get('d', 0)):g}"
                              + (f" × {face['n']}" if (face.get("n") or 1) > 1 else "") + " 에 지름 치수가 없습니다",
                              {"op": "add_dim", "face": dict(face), "value": face.get("d")}))
    out.sort(key=lambda i: (i["severity"] != ERR, i["rule"], i["id"]))
    return out


def check_doc(doc):
    return {p["name"]: check(p) for p in doc.get("parts", []) if p.get("fta")}


def summary(issues):
    e = sum(1 for i in issues if i["severity"] == ERR)
    return {"errors": e, "warnings": len(issues) - e, "ok": e == 0, "fixable": sum(1 for i in issues if i.get("fix"))}


def report(issues, name=""):
    """한국어 보고 글(줄 목록)."""
    s = summary(issues)
    out = [f"3D 공차 의미 검사{(' — ' + name) if name else ''}: 오류 {s['errors']} · 경고 {s['warnings']} · 자동 고침 가능 {s['fixable']}"]
    if not issues:
        out.append("문제 없음 — ISO 1101/5459/2692 규칙을 모두 지킵니다.")
        return out
    for i in issues:
        out.append(f"[{i['severity']}] {i['rule']} {i['title']} — {i['message']}")
        out.append(f"    고칠 방법: {i['how']}" + (f"  (자동: {fix_text(i['fix'])})" if i.get("fix") else ""))
    out.append("판정: " + ("통과(경고만 있음)" if s["ok"] else "불합격 — 오류를 먼저 고치세요"))
    return out


def fix_text(f):
    op = f["op"]
    if op == "remove":
        return f"{f['id']} 지우기"
    if op == "set_datums":
        return f"{f['id']} 데이텀 → " + (" | ".join(f["datums"]) if f["datums"] else "없음")
    if op == "set_value":
        return f"{f['id']} 값 → {f['value']:g}"
    if op == "set_tol":
        return f"{f['id']} 공차 → 일반 공차"
    if op == "set_modifier":
        return f"{f['id']} 수식어 지우기"
    if op == "set_ted":
        return f"{f['id']} 자리 치수를 TED(상자)로"
    if op == "add_dim":
        return f"Ø{float(f.get('value') or 0):g} 지름 치수(일반 공차) 붙이기"
    return op


def apply_fixes(part, issues=None, rules=None):
    """자동 고침 — 고친 새 주석 목록을 돌려준다(원본 그대로). rules 로 고칠 규칙만 고를 수 있다."""
    anns = copy.deepcopy(_anns(part))
    issues = check(anns) if issues is None else issues
    by = {a.get("id"): a for a in anns}
    gone = set()
    for i in issues:
        f = i.get("fix")
        if not f or (rules and i["rule"] not in rules):
            continue
        a = by.get(f.get("id"))
        op = f["op"]
        if op == "remove":
            gone.add(f["id"])
        elif op == "add_dim":
            n = len(anns) + 1
            while f"FTA.{n}" in by:
                n += 1
            face = f["face"]
            key = ("outer_d" if face.get("outer") else "hole_d") + (f"@{float(face.get('d', 0)):g}" if not face.get("outer") else "")
            d = {"id": f"FTA.{n}", "kind": "dim", "key": key, "value": face.get("d"), "tol": None, "face": face,
                 "anchor": [0.0, 0.0, 0.0], "status": "ok", "text": f"Ø{float(face.get('d', 0)):g}"}
            anns.append(d); by[d["id"]] = d
        elif a is None:
            continue
        elif op == "set_datums":
            a["datums"] = list(f["datums"])
        elif op == "set_value":
            a["value"] = f["value"]
        elif op == "set_tol":
            a["tol"] = f["tol"]
        elif op == "set_modifier":
            a["modifier"] = f["modifier"]
        elif op == "set_ted":
            a["ted"] = f["ted"]
        if a is not None and a["kind"] == "gdt" and op != "remove":
            a["text"] = _gdt_text(a)
    return [a for a in anns if a.get("id") not in gone]


def _gdt_text(a):
    v = a.get("value")
    if not a.get("modifier") and v is not None:
        try:   # 도면과 같은 글(hutia_fta 와 같은 함수)
            import hutia_drawing_auto as DA
            if a["key"] in DA.SYM_NAMES:
                return f"{DA.SYM_NAMES[a['key']]} " + ("Ø" if a.get("dia") else "") + DA._n(v) +                     (" | " + " | ".join(a["datums"]) if a.get("datums") else "")
        except Exception:
            pass
    t = ("Ø" if a.get("dia") else "") + (f"{float(v):g}" if v is not None else "?") + ({"M": " Ⓜ", "L": " Ⓛ"}.get(a.get("modifier"), ""))
    return f"{NAMES.get(a['key'], a['key'])} {t}" + (" | " + " | ".join(a["datums"]) if a.get("datums") else "")
