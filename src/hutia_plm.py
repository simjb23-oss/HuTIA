# 휴티아 0.8 PLM 1차 — 품번 · 개정 · 재질 · 무게, BOM(엑셀), 치수 변경 기록
# 담당: 김호철. 모두 문서 기록(dict)에 붙어 .hutia 에 그대로 저장된다(설치 없음 — 엑셀은 zip+XML 로 직접 쓴다).
#   부품   part["plm"] = {"pn": "HT-0001", "rev": "A", "volume_mm3", "mass_g"}   재질은 원래 칸 part["material"]
#   문서   doc["plm"]  = {"pn": "HT-0000", "rev": "A", "prefix": "HT", "id": 문서 고유값}
#   세트   doc["library"][i]["pn"] · ["rev"]  (라이브러리 세트처럼 부품 여럿을 한 번에 넣은 것)
#   승인 흐름 · 권한 · 바뀐 곳 비교는 hutia_plm_flow.
#   기록   doc["plm_log"] = [{"t", "by", "kind", "part", "what", "old", "new", "old_v", "new_v"}…]  지우지 않고 쌓기만 한다
# 무게 = 실제 입체 부피 × 밀도(hutia_fem 과 같은 값). hutia_model.rebuild_doc 이 끝날 때 after_rebuild() 를 불러
# 품번 채우기 · 무게 계산 · 변경 기록(앞 상태와 비교)을 저절로 한다. 되돌리기로 옛 문서 사본이 돌아와도 기록은 잃지 않는다.
import copy
import datetime as _dt
import json
import os
import uuid
import zipfile
from xml.sax.saxutils import escape as _esc

DENSITY_EXTRA = {"구리": 8.96, "냉연강판(SPCC)": 7.85, "아연도강판(SGCC)": 7.85, "PC": 1.20, "실리콘": 1.15,
                 "플라스틱(흰색)": 0.91, "플라스틱(검정)": 0.91, "투명 트라이탄(연푸른)": 1.18}
_LAST = {}  # 문서 id → {"snap", "log"} (되돌리기로 사본이 돌아와도 기록 · 기준을 잇기 위해)


def density(material):
    """g/cm³. hutia_fem.MATERIALS 먼저, 없으면 보조 표, 그래도 없으면 None."""
    try:
        import hutia_fem as F
        if material in F.MATERIALS:
            return F.MATERIALS[material]["rho"]
    except ImportError:
        pass
    return DENSITY_EXTRA.get(material)


def rho(material):
    """밀도 g/cm³ — 표에 없는 재질이면 ValueError(무게를 틀린 값으로 내지 않게). 도면 · 판금 · 조립 무게가 모두 이것을 쓴다."""
    d = density(material)
    if d is None:
        raise ValueError(f"밀도를 모르는 재질: {material} (재질을 정하거나 hutia_fem.MATERIALS · hutia_plm.DENSITY_EXTRA 에 더하세요)")
    return d


def _now():
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ───────── 품번 · 개정 ─────────
def next_rev(rev):
    """A → B … Z → AA → AB."""
    s = list(rev or "A")
    i = len(s) - 1
    while i >= 0:
        if s[i] != "Z":
            s[i] = chr(ord(s[i]) + 1)
            return "".join(s)
        s[i] = "A"; i -= 1
    return "A" + "".join(s)


def _num(pn, prefix):
    try:
        return int(str(pn).split("-")[-1]) if str(pn).startswith(prefix + "-") else 0
    except ValueError:
        return 0


def ensure(doc, prefix=None):
    """품번이 없는 문서 · 세트 · 부품에 「HT-0001」 꼴 번호와 개정 A 를 단다(있는 것은 그대로). 새로 단 개수."""
    d = doc.setdefault("plm", {})
    d.setdefault("prefix", prefix or "HT")
    d.setdefault("id", uuid.uuid4().hex[:12])
    pre = d["prefix"]
    pns = [d.get("pn")] + [p.get("plm", {}).get("pn") for p in doc["parts"]] + [e.get("pn") for e in doc.get("library", [])] + [g.get("pn") for g in doc.get("groups", [])]
    n = max([_num(x, pre) for x in pns if x] + [0])
    made = 0
    if not d.get("pn"):
        d["pn"] = f"{pre}-0000"; d.setdefault("rev", "A")
    for e in doc.get("library", []):
        if len(e.get("parts", [])) > 1 and not e.get("pn"):
            n += 1; e["pn"] = f"{pre}-{n:04d}"; e.setdefault("rev", "A"); made += 1
    for g in doc.get("groups", []):   # 하위 조립도 품번
        if not g.get("pn"):
            n += 1; g["pn"] = f"{pre}-{n:04d}"; g.setdefault("rev", "A"); made += 1
    for p in doc["parts"]:
        pl = p.setdefault("plm", {})
        if not pl.get("pn"):
            n += 1; pl["pn"] = f"{pre}-{n:04d}"; made += 1
        pl.setdefault("rev", "A")
    return made


def _part(doc, name):
    for p in doc["parts"]:
        if p["name"] == name:
            return p
    raise KeyError(f"부품 없음: {name}")


def set_info(doc, part, pn=None, rev=None, material=None, by=""):
    """부품 품번 · 개정 · 재질을 바꾼다(변경 기록에 남음). 품번이 다른 부품과 겹치면 ValueError."""
    p = _part(doc, part)
    pl = p.setdefault("plm", {})
    try:  # 승인된 개정은 잠김(hutia_plm_flow) — 새 개정을 연 뒤 고친다
        import hutia_plm_flow as W
        if any(v is not None for v in (pn, rev, material)):
            W.guard_edit(doc, part, by or doc.get("_user", ""))
    except ImportError:
        pass
    if pn is not None:
        if any(q is not p and q.get("plm", {}).get("pn") == pn for q in doc["parts"]):
            raise ValueError(f"품번 {pn} 은 이미 다른 부품이 씁니다")
        _log(doc, "품번", part, "품번", pl.get("pn"), pn, by=by); pl["pn"] = pn
    if rev is not None:
        _log(doc, "개정", part, "개정", pl.get("rev"), rev, by=by); pl["rev"] = rev
    if material is not None:
        if density(material) is None:
            raise ValueError(f"밀도를 모르는 재질: {material}")
        _log(doc, "재질", part, "재질", p.get("material"), material, by=by); p["material"] = material
    _sync(doc)
    return pl


def bump_rev(doc, part, note="", by=""):
    """개정을 한 단계 올린다(A→B). 돌려줌 = 새 개정."""
    p = _part(doc, part)
    pl = p.setdefault("plm", {})
    if pl.get("state") == "승인":
        raise PermissionError("승인된 개정은 hutia_plm_flow.new_revision() 으로 새 개정을 엽니다")
    old = pl.get("rev", "A"); pl["rev"] = next_rev(old)
    _log(doc, "개정", part, "개정" + (f"({note})" if note else ""), old, pl["rev"], by=by)
    _sync(doc)
    return pl["rev"]


# ───────── 무게 ─────────
def weigh(doc, built):
    """built = rebuild_doc 의 부품별 (입체, 오류, …). part["plm"] 에 부피 · 무게를 적고 {부품: 무게} 를 돌려준다."""
    out = {}
    for p, b in zip(doc["parts"], built):
        s = b[0] if isinstance(b, (tuple, list)) else b
        pl = p.setdefault("plm", {})
        if s is None or not s.vals():
            pl["volume_mm3"] = pl["mass_g"] = None
        else:
            import hutia_model as M
            v = M.volume_of(s.val())  # 같은 입체 · STEP 부품은 다시 재지 않음(열기 30초 → 0)
            rho = density(p.get("material"))
            pl["volume_mm3"] = round(v, 3)
            pl["mass_g"] = round(v * rho / 1000.0, 4) if rho else None
        out[p["name"]] = pl["mass_g"]
    return out


# ───────── 변경 기록 ─────────
def _flat(prefix, v, out, label):
    if isinstance(v, dict):
        for k, x in v.items():
            _flat(prefix + (k,), x, out, label + "." + str(k))
    elif isinstance(v, list):
        out[prefix] = (label, json.dumps(v, ensure_ascii=False))
    else:
        out[prefix] = (label, v)


def snapshot(doc, env=None):
    """치수 상태: {열쇠: (사람 말 주소, 값)}. 파라미터 식 · 작업 치수 · 판금 치수 · 재질 · 품번 · 개정 · 부품 있음."""
    snap = {}
    for r in doc.get("params", []):
        snap[("P", r["name"])] = (f"파라미터/{r['name']}", r.get("expr"), (env or {}).get(r["name"]))
    for p in doc["parts"]:
        n = p["name"]
        snap[("part", n)] = (n, "있음", None)
        snap[("mat", n)] = (f"{n}/재질", p.get("material"), None)
        pl = p.get("plm", {})
        snap[("pn", n)] = (f"{n}/품번", pl.get("pn"), None)
        snap[("rev", n)] = (f"{n}/개정", pl.get("rev"), None)
        for f in p.get("features", []):
            tag = f.get("tag") or {}
            fname = tag.get("key") or f.get("name") or f["id"]
            dims = tag.get("dims") or {}
            for k, v in f.get("params", {}).items():
                if k in ("sk", "sketch"):  # 스케치 그림 자체는 빼고(치수는 아래 sk 안의 dims)
                    continue
                tmp = {}
                _flat((k,), v, tmp, dims.get(k, k))
                for kk, (lab, val) in tmp.items():
                    snap[("F", n, f["id"]) + kk] = (f"{n}/{fname}.{lab}", val, None)
            sk = f.get("params", {}).get("sk")
            if isinstance(sk, dict):  # 스케치 치수 구속(길이 · 거리 · 각 · 반지름 · 지름 …)의 값
                from hutia_sketch import VALUE_CONS
                for i, c in enumerate(sk.get("cons", [])):
                    if c and c[0] in VALUE_CONS:
                        snap[("S", n, f["id"], i)] = (f"{n}/{fname}.스케치 {c[0]} {i + 1}", c[-1], None)
        if p.get("sheet"):
            tmp = {}
            _flat(("sheet",), p["sheet"], tmp, "판금")
            for kk, (lab, val) in tmp.items():
                snap[("SM", n) + kk] = (f"{n}/{lab}", val, None)
    return snap


def _log(doc, kind, part, what, old, new, old_v=None, new_v=None, by=""):
    if old == new and old_v == new_v:
        return None
    e = {"t": _now(), "by": by or doc.get("_user", ""), "kind": kind, "part": part, "what": what, "old": old, "new": new}
    if old_v is not None or new_v is not None:
        e["old_v"], e["new_v"] = old_v, new_v
    doc.setdefault("plm_log", []).append(e)
    return e


def _sync(doc):
    """기억 · 기준을 지금 상태로(직접 고친 품번 · 개정 · 재질이 다음 비교에서 또 잡히지 않게)."""
    did = doc.get("plm", {}).get("id")
    if did and did in _LAST:
        _LAST[did]["snap"] = snapshot(doc, _LAST[did].get("env"))
        _LAST[did]["log"] = copy.deepcopy(doc.get("plm_log", []))
    doc["_plm_snap"] = snapshot(doc, (_LAST.get(did) or {}).get("env"))


def _kind(key):
    return {"P": "파라미터", "F": "치수", "S": "스케치 치수", "SM": "판금", "mat": "재질", "pn": "품번", "rev": "개정",
            "part": "부품"}.get(key[0], "치수")


def commit(doc, env=None, by=""):
    """지난번 상태와 비교해 바뀐 것을 doc["plm_log"] 에 쌓는다. 처음 부르면 기준만 잡는다. 돌려줌 = 새 기록 줄."""
    did = doc.setdefault("plm", {}).setdefault("id", uuid.uuid4().hex[:12])
    last = _LAST.get(did)
    log = doc.setdefault("plm_log", [])
    base = doc.get("_plm_snap")  # 없으면 새로 열었거나 새 문서 → 기준만 잡는다
    if base is not None and last and len(last["log"]) > len(log) and last["log"][:len(log)] == log:
        doc["plm_log"] = log = copy.deepcopy(last["log"])  # 되돌리기로 옛 사본이 돌아옴 → 기록 잇고, 되돌린 것도 한 줄
        base = last["snap"]
    now = snapshot(doc, env)
    new = []
    if base is not None:
        parts_now = {k[1] for k in now if k[0] == "part"}
        parts_old = {k[1] for k in base if k[0] == "part"}
        for n in sorted(parts_now - parts_old):
            new.append(_log(doc, "부품", n, "부품 추가", None, n, by=by))
        for n in sorted(parts_old - parts_now):
            new.append(_log(doc, "부품", n, "부품 삭제", n, None, by=by))
        for k in now:
            if k[0] == "part" or k not in base:
                continue
            if k[0] in ("mat", "pn", "rev", "F", "S", "SM") and len(k) > 1 and k[1] not in parts_old:
                continue
            lab, v, val = now[k]; _, v0, val0 = base[k]
            if k[0] == "P":  # 식이 그대로면 기록 안 함(따라 바뀐 값은 그 식을 바꾼 줄에 같이 적힘)
                if v != v0:
                    new.append(_log(doc, "파라미터", "파라미터", lab, v0, v, val0, val, by=by))
            elif v != v0:
                new.append(_log(doc, _kind(k), k[1], lab, v0, v, by=by))
        for k in base:
            if k[0] == "P" and k not in now:
                new.append(_log(doc, "파라미터", "파라미터", base[k][0], base[k][1], None, by=by))
        for k in now:
            if k[0] == "P" and k not in base:
                new.append(_log(doc, "파라미터", "파라미터", now[k][0], None, now[k][1], None, now[k][2], by=by))
    new = [e for e in new if e]
    _LAST[did] = {"snap": now, "log": copy.deepcopy(doc["plm_log"]), "env": env}
    doc["_plm_snap"] = now
    return new


def after_rebuild(doc, built, env):
    """hutia_model.rebuild_doc 끝에서 불림: 품번 채우기 → 무게 → 변경 기록."""
    ensure(doc)
    weigh(doc, built)
    new = commit(doc, env, by=doc.get("_user", ""))
    try:  # 승인 흐름(hutia_plm_flow): 승인된 부품이 바뀌면 개정 올리고 「작성」으로 · 권한 없는 고침 경고
        import hutia_plm_flow as W
        new += W.on_changes(doc, new)
    except ImportError:
        pass
    return new


def history(doc, part=None, what=None):
    """변경 기록 걸러 보기(부품 이름 · 주소 일부)."""
    return [e for e in doc.get("plm_log", []) if (part is None or e["part"] == part) and (what is None or what in str(e["what"]))]


# ───────── BOM ─────────
COLS = ["레벨", "품번", "개정", "이름", "재질", "수량", "단위 무게(g)", "무게 합(g)", "부피(mm³)", "틀 · 비고"]


def bom(doc, built=None):
    """BOM 줄 목록. 0 = 문서(조립) · 1 = 세트 또는 단품 · 2 = 세트 아래 부품. 같은 품번이 같은 자리에 여럿이면 수량으로 묶는다.
    built 를 주면 무게를 새로 계산하고, 없으면 part["plm"] 에 적힌 무게(마지막 rebuild_doc 때)를 쓴다."""
    ensure(doc)
    if built is not None:
        weigh(doc, built)
    byname = {p["name"]: p for p in doc["parts"]}

    def prow(p, lv, note=""):
        pl = p.get("plm", {})
        return {"level": lv, "pn": pl.get("pn"), "rev": pl.get("rev", "A"), "name": p["name"], "material": p.get("material"),
                "qty": 1, "unit_g": pl.get("mass_g"), "total_g": pl.get("mass_g"), "volume_mm3": pl.get("volume_mm3"), "note": note}

    def merge(rows):
        out = []
        for r in rows:
            same = next((o for o in out if o["pn"] == r["pn"] and o["level"] == r["level"]), None)
            if same:
                same["qty"] += 1; same["name"] += f", {r['name']}"
                same["total_g"] = None if same["unit_g"] is None else round(same["unit_g"] * same["qty"], 4)
            else:
                out.append(dict(r))
        return out
    used = set()
    body = []
    for e in doc.get("library", []):
        names = [n for n in e.get("parts", []) if n in byname and n not in used]
        if len(names) > 1:
            kids = merge([prow(byname[n], 2) for n in names])
            used.update(names)
            ws = [k["total_g"] for k in kids]
            tot = None if any(w is None for w in ws) else round(sum(ws), 4)
            body.append({"level": 1, "pn": e.get("pn"), "rev": e.get("rev", "A"), "name": e.get("template", "세트"),
                         "material": "—", "qty": 1, "unit_g": tot, "total_g": tot, "volume_mm3": None,
                         "note": f"세트 · 하위 {len(names)}개"})
            body.extend(kids)
    # 하위 조립(doc["groups"], 김호철 2026-12-10): 맨 위 하위 조립 = 1단계 줄, 안의 부품 · 하위 조립은 한 단계씩 아래
    gs = {g["name"]: g for g in doc.get("groups", [])}

    def gtree(g, lv):
        kids_g = [c for c in doc.get("groups", []) if c.get("parent") == g["name"]]
        rows = []
        for c in kids_g:
            rows += gtree(c, lv + 1)
        names = [n for n in g["parts"] if n in byname and n not in used and not byname[n].get("reference")]
        used.update(names)
        rows += merge([prow(byname[n], lv + 1) for n in names])
        ws = [r["total_g"] for r in rows if r["level"] == lv + 1]
        tot = None if any(w is None for w in ws) else round(sum(ws), 4)
        head = {"level": lv, "pn": g.get("pn"), "rev": g.get("rev", "A"), "name": g["name"], "material": "—", "qty": 1,
                "unit_g": tot, "total_g": tot, "volume_mm3": None, "note": f"하위 조립 · 부품 {sum(1 for r in rows if r['level'] > lv and r['material'] != '—')}종"}
        return [head] + rows
    for g in doc.get("groups", []):
        if not g.get("parent") or g["parent"] not in gs:
            body.extend(gtree(g, 1))
    tmpl = {n: e.get("template") for e in doc.get("library", []) for n in e.get("parts", [])}
    # 참고 부품(part["reference"] — 원본에 같이 들어온 참고용 사본 등)은 모양 · 조립에는 남기고 BOM 에서만 뺀다
    body.extend(merge([prow(p, 1, tmpl.get(p["name"]) or "") for p in doc["parts"] if p["name"] not in used and not p.get("reference")]))
    tops = [r["total_g"] for r in body if r["level"] == 1]
    tot = None if any(w is None for w in tops) else round(sum(tops), 4)
    nref = sum(1 for p in doc["parts"] if p.get("reference"))
    d = doc.get("plm", {})
    name = doc.get("name") or (os.path.splitext(os.path.basename(doc["_path"]))[0] if doc.get("_path") else "휴티아 문서")
    head = {"level": 0, "pn": d.get("pn"), "rev": d.get("rev", "A"), "name": name, "material": "—", "qty": 1,
            "unit_g": tot, "total_g": tot, "volume_mm3": None,
            "note": f"부품 {len(doc['parts']) - nref}개" + (f" (참고 {nref}개 뺌)" if nref else "")}
    return [head] + body


def _row_vals(r):
    return [r["level"], r["pn"], r["rev"], ("    " * r["level"]) + r["name"], r["material"], r["qty"],
            r["unit_g"], r["total_g"], r["volume_mm3"], r["note"]]


# ───────── 엑셀(xlsx) 쓰기 — openpyxl 없이 ─────────
def _col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26); s = chr(65 + r) + s
    return s


def _sheet_xml(rows, widths, outline=None):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<sheetPr><outlinePr summaryBelow="0"/></sheetPr>',
           '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
           '<cols>' + "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths)) + '</cols>',
           '<sheetData>']
    for ri, row in enumerate(rows):
        lv = (outline[ri] if outline else 0) or 0
        attr = f' outlineLevel="{lv}"' if lv else ""
        cells = []
        for ci, v in enumerate(row):
            ref = f"{_col(ci)}{ri + 1}"
            st = ' s="1"' if ri == 0 else (' s="2"' if isinstance(v, float) else "")
            if v is None or v == "":
                continue
            if isinstance(v, bool):
                v = str(v)
            if isinstance(v, (int, float)):
                cells.append(f'<c r="{ref}"{st}><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{_esc(str(v))}</t></is></c>')
        out.append(f'<row r="{ri + 1}"{attr}>' + "".join(cells) + "</row>")
    out.append(f'</sheetData><autoFilter ref="A1:{_col(len(rows[0]) - 1)}{len(rows)}"/></worksheet>')
    return "".join(out)


def write_xlsx(path, sheets):
    """sheets = [(시트 이름, 줄 목록(첫 줄 = 머리), 열 폭, 줄별 단계 또는 None)…] → .xlsx"""
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    ct += [f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
           for i in range(len(sheets))]
    ct.append("</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          + "".join(f'<sheet name="{_esc(n[:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, (n, *_r) in enumerate(sheets))
          + "</sheets></workbook>")
    wbrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                        for i in range(len(sheets)))
              + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.0"/></numFmts>'
              '<fonts count="2"><font><sz val="10"/><name val="맑은 고딕"/></font><font><b/><sz val="10"/><name val="맑은 고딕"/></font></fonts>'
              '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FFE8EEF4"/></patternFill></fill></fills>'
              '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
              '<cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf numFmtId="164" applyNumberFormat="1"/></cellXfs>'
              '</styleSheet>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "".join(ct))
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbrels)
        z.writestr("xl/styles.xml", styles)
        for i, (n, rows, widths, outline) in enumerate(sheets):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", _sheet_xml(rows, widths, outline))
    return path


def export_bom(doc, path, built=None):
    """BOM 엑셀: 시트 1 「BOM」(세트 아래 부품은 묶어 접힘) · 시트 2 「변경 기록」. 돌려줌 = 경로."""
    rows = bom(doc, built)
    sheet1 = [COLS] + [_row_vals(r) for r in rows]
    outline = [0] + [max(0, r["level"] - 1) for r in rows]
    log = doc.get("plm_log", [])
    sheet2 = [["언제", "누가", "종류", "부품", "무엇", "이전 값", "새 값", "이전 계산값", "새 계산값"]] + \
             [[e["t"], e.get("by", ""), e["kind"], e["part"], e["what"], _cell(e.get("old")), _cell(e.get("new")),
               _cell(e.get("old_v")), _cell(e.get("new_v"))] for e in log]
    write_xlsx(path, [("BOM", sheet1, [6, 11, 6, 28, 14, 6, 13, 13, 14, 26], outline),
                      ("변경 기록", sheet2, [19, 10, 10, 14, 34, 16, 16, 12, 12], None)])
    return path


def _cell(v):
    if v is None:
        return ""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
