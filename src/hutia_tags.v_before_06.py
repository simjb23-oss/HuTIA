# 휴티아 부위 태그 — 부품 · 작업 · 치수 · 면마다 사람 말 이름을 미리 달아 두고, 나중에 AI 가 「드럼 벽 두께 4로」처럼 말로 고치게 한다.
# 담당: 곽두팔. 모델 파일(hutia_model)은 건드리지 않는다 — 태그는 기록(dict)에만 붙어 .hutia 에 그대로 저장된다.
#   작업 태그   f["tag"] = {"key": "벽", "aliases": [...], "dims": {"t": "두께"}}   (사람이 고친 태그는 auto_tag 가 덮지 않음: f["tag"]["user"]=True)
#   면 태그     part["face_tags"] = {"윗면": face_ref, "안쪽 바닥": face_ref, …}  (hutia_model.find_face 로 다시 찾는다)
#   주소        "드럼/벽.두께" — 부품/부위.치수. index() 가 AI 에게 줄 목록을, command() 가 말 한 줄을 고침으로 바꾼다.
import re

# 작업 종류별 기본 부위 이름 · 다른 말 · 치수 이름
DEFAULT = {
    "pad":      ("몸통",      ["본체", "외형", "바디"],          {"d": "지름", "w": "가로", "h": "세로", "depth": "높이", "draft": "구배"}),
    "revolve":  ("회전체",    ["몸통", "링"],                    {"angle": "회전각"}),
    "screw":    ("나선",      ["스크류 날", "날개", "스크류"],    {"outer_r": "바깥 반지름", "core_r": "심 반지름", "pitch": "피치", "height": "높이"}),
    "sweep":    ("스윕",      ["관", "파이프"],                  {"pitch": "피치", "height": "높이", "radius": "반지름"}),
    "loft":     ("로프트",    ["전이부"],                        {}),
    "hole":     ("구멍",      ["축 구멍", "관통 구멍"],           {"d": "지름", "x": "x 위치", "y": "y 위치"}),
    "pattern":  ("구멍 패턴",  ["배수 구멍", "구멍들", "타공"],    {"d": "구멍 지름", "r": "배치 반지름", "n": "개수", "start": "시작각"}),
    "lpattern": ("직선 패턴",  [],                               {"n": "개수", "dx": "x 간격", "dy": "y 간격"}),
    "cpattern": ("원형 패턴",  [],                               {"n": "개수", "angle": "각도"}),
    "fillet":   ("필렛",      ["라운드", "모서리 둥글기", "R"],   {"r": "반지름"}),
    "chamfer":  ("모따기",    ["C면", "챔퍼"],                   {"d": "크기"}),
    "shell":    ("벽",        ["살두께", "쉘", "속 비우기"],       {"t": "두께"}),
    "boss":     ("보스",      ["투입구", "돌기"],                 {"dia": "지름", "h": "높이", "hole": "구멍 지름"}),
    "rib":      ("리브",      ["보강대", "날개벽"],               {"t": "두께", "h": "높이"}),
}
DIM_WORDS = {  # 치수 이름의 다른 말
    "두께": ["두께", "t", "살"], "지름": ["지름", "직경", "Ø", "파이"], "반지름": ["반지름", "반경", "R"],
    "높이": ["높이", "깊이", "길이"], "개수": ["개수", "갯수", "수", "개"], "피치": ["피치", "간격"],
}


def _norm(s):
    return re.sub(r"[\s_·/.\-]+", "", str(s)).lower()


def auto_tag(doc):
    """모든 부품 · 작업에 태그가 없으면 단다(사람이 단 태그는 그대로). 같은 부품 안에서 이름이 겹치면 「구멍 2」처럼 번호."""
    n = 0
    for p in doc["parts"]:
        seen = {}
        for f in p["features"]:
            if f["type"] not in DEFAULT:
                continue
            key, al, dims = DEFAULT[f["type"]]
            if f.get("tag", {}).get("user"):
                seen[f["tag"]["key"]] = 1
                continue
            seen[key] = seen.get(key, 0) + 1
            k = key if seen[key] == 1 else f"{key} {seen[key]}"
            f["tag"] = {"key": k, "aliases": list(al), "dims": {d: w for d, w in dims.items() if d in f["params"] and d not in _unused(f)}}
            n += 1
    for r in doc.get("params", []):
        r.setdefault("tag", r["name"])
    return n


def _unused(f):
    """그 작업이 실제로 쓰지 않는 치수(주소 목록에 내지 않는다). 돌출: 스케치면 지름·가로·세로, 원이면 가로·세로, 사각이면 지름."""
    if f["type"] != "pad":
        return set()
    p = f["params"]
    if p.get("sketch"):
        return {"d", "w", "h"}
    return {"w", "h"} if p.get("profile") == "circle" else ({"d"} if p.get("profile") == "rect" else set())


def set_tag(doc, part, fid, key, aliases=(), dims=None):
    """사람(또는 AI)이 부위 이름을 직접 단다 — 이후 auto_tag 가 덮지 않는다."""
    p = _part(doc, part)
    f = next(f for f in p["features"] if f["id"] == fid)
    base = DEFAULT.get(f["type"], (key, [], {}))[2]
    f["tag"] = {"key": key, "aliases": list(aliases), "dims": dims or {d: w for d, w in base.items() if d in f["params"]}, "user": True}
    return f["tag"]


def _part(doc, name):
    for p in doc["parts"]:
        if p["name"] == name:
            return p
    raise KeyError(f"부품 없음: {name}")


# ───────── 면 태그 ─────────
def auto_face_tags(part, solid, model):
    """만든 입체에서 자주 부를 면에 이름을 단다: 윗면 · 바닥면 · 바깥 옆면 · 안쪽 옆면 · 안쪽 바닥.
    model = hutia_model 모듈(face_ref 를 빌려 쓴다)."""
    faces = solid.val().Faces()
    bb = solid.val().BoundingBox()
    tags = {}
    planes = []
    for i, f in enumerate(faces):
        c = f.Center()
        if f.geomType() == "PLANE":
            nz = f.normalAt(c).z
            planes.append((i, nz, c.z, f.Area()))
    ups = [x for x in planes if x[1] > 0.999]
    dns = [x for x in planes if x[1] < -0.999]
    if ups:
        top = max(ups, key=lambda x: (round(x[2], 6), x[3]))
        tags["윗면"] = top[0]
        inner = [x for x in ups if x[2] < top[2] - 1e-6 and x[2] > bb.zmin + 1e-6]
        if inner:
            tags["안쪽 바닥"] = max(inner, key=lambda x: x[3])[0]
    if dns:
        tags["바닥면"] = min(dns, key=lambda x: (round(x[2], 6), -x[3]))[0]
    cyl = []
    for i, f in enumerate(faces):
        if f.geomType() in ("CYLINDER", "CONE"):
            c = f.Center(); p = f.positionAt(0.5, 0.5); nv = f.normalAt(p)
            rx, ry = p.x - (bb.xmin + bb.xmax) / 2, p.y - (bb.ymin + bb.ymax) / 2
            outward = nv.x * rx + nv.y * ry > 0
            cyl.append((i, outward, f.Area(), (rx * rx + ry * ry) ** 0.5))
    outs = [x for x in cyl if x[1]]
    ins = [x for x in cyl if not x[1]]
    if outs:
        tags["바깥 옆면"] = max(outs, key=lambda x: (round(x[3], 3), x[2]))[0]
    if ins:
        tags["안쪽 옆면"] = max(ins, key=lambda x: (round(x[3], 3), x[2]))[0]
    keep = {k: v for k, v in part.get("face_tags", {}).items() if isinstance(v, dict) and v.get("user")}
    part["face_tags"] = {k: model.face_ref(solid, i) for k, i in tags.items()}
    part["face_tags"].update(keep)
    return sorted(part["face_tags"])


def find_face(part, solid, name, model):
    ref = part.get("face_tags", {}).get(name)
    if ref is None:
        raise KeyError(f"면 태그 없음: {name} (있는 것: {', '.join(part.get('face_tags', {}))})")
    return model.find_face(solid, ref)


# ───────── AI 에게 줄 목록 ─────────
def index(doc, env=None):
    """[{"addr": "드럼/벽.두께", "part", "fid", "dim", "expr", "value"}…] + 파라미터 줄. AI 프롬프트에 그대로 넣는다."""
    try:  # 스케치 화면을 막 닫았어도 이름 치수가 최신이 되게(주철민 hutia_sketch.sync_doc)
        import hutia_sketch as SK
        SK.sync_doc(doc)
    except Exception:
        pass
    rows = []
    for r in doc.get("params", []):
        rows.append({"addr": f"파라미터/{r['name']}", "part": None, "fid": None, "dim": r["name"], "expr": r["expr"],
                     "value": (env or {}).get(r["name"])})
    for p in doc["parts"]:
        for f in p["features"]:
            t = f.get("tag")
            if not t:
                continue
            for d, w in t["dims"].items():
                v = f["params"].get(d)
                val = v
                if env is not None and isinstance(v, str) and v.startswith("="):
                    try:
                        import hutia_model as M
                        val = M.resolve(v, env)
                    except Exception:
                        val = None
                rows.append({"addr": f"{p['name']}/{t['key']}.{w}", "part": p["name"], "fid": f["id"], "dim": d,
                             "expr": v, "value": val})
        for k in p.get("face_tags", {}):
            rows.append({"addr": f"{p['name']}/면:{k}", "part": p["name"], "fid": None, "dim": None, "expr": None, "value": None})
    return rows


def index_text(doc, env=None):
    out = []
    for r in index(doc, env):
        if r["dim"] is None:
            out.append(r["addr"])
        else:
            v = r["expr"]
            extra = f" (= {r['value']:g})" if isinstance(v, str) and isinstance(r["value"], (int, float)) else ""
            out.append(f"{r['addr']} = {v}{extra}")
    return "\n".join(out)


# ───────── 말 한 줄 → 고침 ─────────
_NUM = r"([+\-]?\d+(?:\.\d+)?)"


def _tok(k):
    t = ""
    while True:
        t = chr(97 + k % 26) + t; k //= 26
        if not k:
            return f"§{t}§"


def _mask_parts(doc, text):
    """말 속 부품 이름(「드럼 2」처럼 숫자가 든 것 포함)을 표지로 바꾼다 — 긴 이름부터, 숫자로 읽히지 않게."""
    names = sorted({p["name"] for p in doc.get("parts", [])}, key=lambda n: -len(_norm(n)))
    marks = {}
    for k, n in enumerate(names):
        core = re.sub(r"\s+", "", n)
        if not core:
            continue
        pat = r"\s*".join(map(re.escape, core)) + (r"(?![\d.])" if core[-1].isdigit() else "")
        new = re.sub(pat, " " + _tok(k) + " ", text)
        if new != text:
            marks[n] = _tok(k); text = new
    return text, marks


def _score(row, words, doc, unit="", marks=None):
    if row["dim"] is None:
        return 0
    s = 0
    if unit == "개" and row["dim"] == "n":  # 「8개」는 개수
        s += 1.5
    if unit in ("도", "°") and row["dim"] in ("angle", "start", "draft"):
        s += 1.5
    part, rest = row["addr"].split("/", 1)
    key, dimw = rest.rsplit(".", 1) if "." in rest else (rest, "")
    names = [key]
    if row["fid"]:
        f = next(f for f in _part(doc, part)["features"] if f["id"] == row["fid"])
        names += f["tag"].get("aliases", [])
    # 「구멍 지름」처럼 두 낱말 치수는 이름 전체가 있어야 맞는다(「지름」만 말하면 그냥 「지름」 쪽)
    dimnames = [dimw] + (DIM_WORDS.get(dimw, []) if dimw and " " not in dimw else [])
    text = "".join(words)
    if part != "파라미터" and (marks.get(part, "§없음§") in text if marks is not None else _norm(part) in text):
        s += 4
    if any(_norm(n) and _norm(n) in text for n in names):
        s += 3 + max(len(_norm(n)) for n in names if _norm(n) in text) / 10
    if any(_norm(d) and _norm(d) in text for d in dimnames):
        s += 2 + max(len(_norm(d)) for d in dimnames if _norm(d) in text) / 10
    if part == "파라미터" and _norm(row["dim"]) in [_norm(w) for w in words]:
        s += 6
    return s


def find(doc, text, env=None):
    """말에서 고칠 치수 후보를 점수 순으로. [(점수, row)…]"""
    text, marks = _mask_parts(doc, text)
    words = [_norm(w) for w in re.split(r"\s+", re.sub(_NUM + r"\s*(로|으로|mm|개|배|°|도)?", " ", text)) if w]
    rows = index(doc, env)
    um = re.search(_NUM + r"\s*(개|도|°)", text)
    unit = um.group(2) if um else ""
    sc = sorted(((_score(r, words, doc, unit, marks), r) for r in rows), key=lambda x: -x[0])
    return [x for x in sc if x[0] > 0]


def command(doc, text, env=None, local=False):
    """「드럼 벽 두께 4로」 · 「배수 구멍 8개」 · 「스크류 피치 +2」 · 「뚜껑 모따기 2배」 → 고친다.
    값이 「=T」처럼 파라미터 하나에 묶여 있으면 그 파라미터를 고친다(같이 쓰는 곳도 따라 바뀜) — local=True 면 그 자리만 숫자로 푼다.
    반환 {"addr", "old", "new", "target": "param"|"feature", "note"}. 못 찾거나 애매하면 ValueError."""
    m = re.search(_NUM + r"\s*(배)?", _mask_parts(doc, text)[0])
    if not m:
        raise ValueError("바꿀 숫자가 없습니다")
    num, mul = float(m.group(1)), bool(m.group(2))
    rel = m.group(1)[0] in "+-" and not mul
    cands = find(doc, text, env)
    if not cands:
        raise ValueError("어느 부위인지 찾지 못했습니다 — index_text() 의 주소로 말해 주세요")
    if len(cands) > 1 and abs(cands[0][0] - cands[1][0]) < 1e-9:
        raise ValueError("애매합니다: " + " · ".join(c[1]["addr"] for c in cands[:3]))
    row = cands[0][1]
    import hutia_model as M
    env = env if env is not None else M.eval_params(doc)[0]

    def newval(old):
        return old * num if mul else (old + num if rel else num)

    if row["part"] is None:  # 파라미터 줄
        r = next(r for r in doc["params"] if r["name"] == row["dim"])
        old = env[r["name"]]; nv = newval(old)
        r["expr"] = f"{nv:g}"
        return {"addr": row["addr"], "old": old, "new": nv, "target": "param", "note": ""}
    f = next(f for f in _part(doc, row["part"])["features"] if f["id"] == row["fid"])
    v = f["params"][row["dim"]]
    old = M.resolve(v, env)
    nv = newval(old)
    if isinstance(v, str) and re.fullmatch(r"=\s*([A-Za-z_가-힣][\w가-힣]*)", v.strip()) and not local:
        pname = v.strip()[1:].strip()
        r = next((r for r in doc["params"] if r["name"] == pname), None)
        if r is not None:
            users = [x["addr"] for x in index(doc, env) if isinstance(x["expr"], str) and re.search(rf"\b{pname}\b", x["expr"]) and x["addr"] != row["addr"]]
            r["expr"] = f"{nv:g}"
            note = f"파라미터 {pname} 를 고쳤습니다" + (f" — 같이 바뀌는 곳: {', '.join(users)}" if users else "")
            return {"addr": row["addr"], "old": old, "new": nv, "target": "param", "note": note}
    if row["dim"] == "n":
        nv = float(max(1, min(1000, round(nv))))
    f["params"][row["dim"]] = nv
    note = "식이 있던 자리를 숫자로 바꿨습니다" if isinstance(v, str) else ""
    return {"addr": row["addr"], "old": old, "new": nv, "target": "feature", "note": note}
