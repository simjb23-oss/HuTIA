"""hutia_step_salvage — 끝이 잘린 STEP 살리기 (조태산 2026-12-11, 곽두팔 「STEP 들이기 보강」 1번)

H310A 처럼 파일 끝이 잘린 STEP 은 OpenCascade 가 ReadFile 에서 통째로 실패한다.
여기서는 글자 단계에서 고쳐, 온전한 고체만 남은 「읽을 수 있는 STEP」을 새로 쓴다.

  info = check(path)                     잘렸는지만 빨리 본다(끝 64KB). → {"truncated": bool}
  rep  = salvage(path, out_path)         고친 STEP 을 쓰고 보고 dict 를 돌려준다.
  msg  = warning_text(rep)               「일부만 읽음 · 깨진 고체 n개」 경고 글

고치는 규칙
  1. 끝의 덜 쓴 엔티티(; 로 안 끝난 것)는 버린다.
  2. 없는 #번호를 가리키는 엔티티는 「깨짐」. 깨짐은 위로 번진다(점 → 모서리 → 면 → 껍질 → 고체).
  3. 다만 묶음 엔티티(…REPRESENTATION · GEOMETRIC_SET · 레이어 · 분류)는 목록 안의
     깨진 항목만 빼고 살린다 — 고체 하나가 깨져도 같은 표현의 다른 고체는 남는다.
  4. 남은 엔티티로 ENDSEC; END-ISO-10303-21; 까지 다시 쓴다.
보고에는 고체 수(온전 · 깨짐), 단위 · 제품 구조가 남았는지, 어느 표현에도 안 걸린 고체(orphans,
자리 · 단위를 모름)의 #번호가 들어 있다.  numpy 만 쓰고, 큰 파일(수백 MB)도 한 번 훑어 끝낸다.
"""
from __future__ import annotations

import os
import re
import time

import numpy as np

__all__ = ["check", "salvage", "warning_text", "SOLID_TYPES"]

SOLID_TYPES = ("MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS", "FACETED_BREP")
_POOL_TYPES = {"GEOMETRIC_SET", "GEOMETRIC_CURVE_SET", "PRESENTATION_LAYER_ASSIGNMENT",
               "PRODUCT_RELATED_PRODUCT_CATEGORY", "DRAUGHTING_MODEL",
               "APPLIED_GROUP_ASSIGNMENT", "PRESENTATION_LAYER_USAGE"}
_HEAD = re.compile(r"\s*#(\d+)\s*=\s*", re.S)
_REF = re.compile(r"#(\d+)")
_STR = re.compile(r"'(?:[^']|'')*'", re.S)
_END_TAG = "END-ISO-10303-21"


def check(path, tail=65536):
    """끝 부분만 읽어 잘렸는지 본다(큰 파일도 바로)."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(max(0, size - tail))
        t = f.read().decode("latin-1")
    return {"truncated": _END_TAG not in t, "size": size}


def _statements(body):
    """DATA 본문을 ; 로 나눈다(따옴표 안의 ; 는 건너뜀). 마지막 덜 쓴 조각은 따로 돌려준다."""
    parts = body.split(";")
    out, buf = [], None
    for p in parts[:-1]:
        if buf is not None:
            buf += ";" + p
            if buf.count("'") % 2 == 0:
                out.append(buf)
                buf = None
            continue
        if p.count("'") % 2:
            buf = p
        else:
            out.append(p)
    tail = parts[-1] if buf is None else buf + ";" + parts[-1]
    return out, tail


def _type_of(txt):
    t = txt.lstrip()
    if t.startswith("("):
        return "(COMPLEX)"
    p = t.find("(")
    return (t[:p] if p > 0 else t).strip().upper()


def _is_pool(typ):
    return typ in _POOL_TYPES or (typ.endswith("REPRESENTATION") and typ != "(COMPLEX)")


def _top_level_args(txt):
    """TYPE( a , b , (c,d) ) → 맨 바깥 괄호 안 인자를 (시작, 끝) 위치로."""
    s = _STR.sub(lambda m: "_" * len(m.group(0)), txt)
    i = s.find("(")
    if i < 0:
        return []
    depth, start, out = 0, i + 1, []
    for k in range(i, len(s)):
        c = s[k]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                out.append((start, k))
                break
        elif c == "," and depth == 1:
            out.append((start, k))
            start = k + 1
    return out


def _prune(txt, bad):
    """묶음 엔티티에서 목록 안의 깨진 #번호만 뺀다. 목록 밖(하나짜리) 참조가 깨졌으면 None."""
    args = _top_level_args(txt)
    pieces, last = [], 0
    for a, b in args:
        arg = txt[a:b]
        refs = [int(x) for x in _REF.findall(_STR.sub("''", arg))]
        if not any(r in bad for r in refs):
            continue
        if not arg.strip().startswith("("):
            return None
        inner = arg.strip()[1:-1]
        items = [x.strip() for x in inner.split(",")] if inner.strip() else []
        keep = [x for x in items if not (x.startswith("#") and int(x[1:]) in bad)]
        pieces.append(txt[last:a])
        pieces.append("(" + ",".join(keep) + ")")
        last = b
    pieces.append(txt[last:])
    return "".join(pieces)


def salvage(path, out_path=None, log=None):
    """잘린 STEP 을 고쳐 out_path 에 쓴다. out_path 가 None 이면 보고만 한다."""
    t0 = time.time()
    raw = open(path, "rb").read().decode("latin-1")
    i = raw.find("DATA;")
    if i < 0:
        raise RuntimeError("STEP 머리(HEADER)까지 잘려 읽을 수 없습니다 — DATA; 가 없습니다.")
    header, body = raw[:i + 5], raw[i + 5:]
    had_end = _END_TAG in raw[-4096:]
    j = body.rfind("ENDSEC;")
    if had_end and j >= 0:
        body = body[:j]
    del raw
    stmts, tail = _statements(body)
    del body
    tail_id = None
    m = _HEAD.match(tail)
    if m and tail.strip():
        tail_id = int(m.group(1))

    ids, typs, txts = [], [], []
    for s in stmts:
        m = _HEAD.match(s)
        if not m:
            continue
        ids.append(int(m.group(1)))
        t = s[m.end():].strip()
        txts.append(t)
        typs.append(_type_of(t))
    del stmts
    n = len(ids)
    ids_a = np.asarray(ids, np.int64)
    pos_of = {eid: k for k, eid in enumerate(ids)}
    if log:
        log(f"엔티티 {n:,}개 나눔 {time.time() - t0:.1f}s")

    # 참조 → (부모 위치, 자식 #번호)
    src, dst = [], []
    for k, t in enumerate(txts):
        body_t = _STR.sub("''", t) if "'" in t else t
        for r in _REF.findall(body_t):
            src.append(k)
            dst.append(int(r))
    src = np.asarray(src, np.int64)
    dst = np.asarray(dst, np.int64)
    known = np.isin(dst, ids_a)
    missing_ids = set(np.unique(dst[~known]).tolist())
    dst_pos = np.full(len(dst), -1, np.int64)
    if known.any():
        order = np.argsort(ids_a)
        dst_pos[known] = order[np.searchsorted(ids_a[order], dst[known])]

    # 거꾸로 찾기: 자식 위치 → 부모 위치들
    kk = np.nonzero(known)[0]
    rev_order = kk[np.argsort(dst_pos[kk], kind="stable")]
    rev_child = dst_pos[rev_order]
    rev_parent = src[rev_order]

    pool = np.array([_is_pool(t) for t in typs], bool)
    bad = np.zeros(n, bool)
    touched = set()            # 목록에서 깨진 항목을 빼야 하는 묶음 엔티티 위치
    stack = []
    for k in np.unique(src[~known]).tolist():
        if pool[k]:
            touched.add(k)
        else:
            bad[k] = True
            stack.append(k)
    while stack:
        c = stack.pop()
        a = np.searchsorted(rev_child, c, "left")
        b = np.searchsorted(rev_child, c, "right")
        for p in rev_parent[a:b].tolist():
            if bad[p]:
                continue
            if pool[p]:
                touched.add(p)
            else:
                bad[p] = True
                stack.append(p)

    bad_ids = missing_ids | set(ids_a[bad].tolist())
    rewritten = {}
    for k in sorted(touched):
        if bad[k]:
            continue
        new = _prune(txts[k], bad_ids)
        if new is None:                 # 하나짜리 참조(문맥 등)가 깨짐 → 이 묶음도 깨짐, 위로 다시 번짐
            bad[k] = True
            st = [k]
            while st:
                c = st.pop()
                a = np.searchsorted(rev_child, c, "left")
                b = np.searchsorted(rev_child, c, "right")
                for p in rev_parent[a:b].tolist():
                    if not bad[p] and not pool[p]:
                        bad[p] = True
                        st.append(p)
                    elif pool[p] and not bad[p]:
                        touched.add(p)
            bad_ids.add(ids[k])
        else:
            rewritten[k] = new
    # 늦게 깨진 것 때문에 다시 고쳐야 할 묶음
    for k in sorted(touched):
        if not bad[k]:
            new = _prune(txts[k], bad_ids)
            if new is None:
                bad[k] = True
            else:
                rewritten[k] = new

    typs_a = np.array(typs, dtype=object)
    solid_mask = np.isin(typs_a, SOLID_TYPES)
    solids_ok = np.nonzero(solid_mask & ~bad)[0]
    solids_bad = int((solid_mask & bad).sum())
    tail_solid = bool(tail_id is not None and _type_of(tail[_HEAD.match(tail).end():]) in SOLID_TYPES)
    solids_bad += int(tail_solid)
    # 고체 표현(…BREP_SHAPE_REPRESENTATION)이 가리키는데 파일에 아예 없는 고체(잘린 뒤쪽에 있던 것)
    lost = set()
    for k, t in enumerate(typs):
        if t.endswith("BREP_SHAPE_REPRESENTATION"):
            args = _top_level_args(txts[k])
            if len(args) >= 2:
                a, b = args[1]
                for r in _REF.findall(txts[k][a:b]):
                    if int(r) in missing_ids:
                        lost.add(int(r))
    lost.discard(tail_id if tail_solid else -1)
    solids_bad += len(lost)

    # 어느 표현(…REPRESENTATION)에도 안 걸린 온전한 고체 = 자리 · 단위를 모름
    alive = ~bad
    orphan = []
    for k in solids_ok.tolist():
        a = np.searchsorted(rev_child, k, "left")
        b = np.searchsorted(rev_child, k, "right")
        held = False
        for p in rev_parent[a:b].tolist():
            if alive[p] and typs[p].endswith("REPRESENTATION") and \
                    (p not in rewritten or re.search(r"#%d(?!\d)" % ids[k], rewritten[p])):
                held = True
                break
        if not held:
            orphan.append(ids[k])

    def alive_type(*names):
        return any(alive[k] for k, t in enumerate(typs) if t in names)

    has_units = any(alive[k] and t == "(COMPLEX)" and "GEOMETRIC_REPRESENTATION_CONTEXT" in txts[k]
                    for k, t in enumerate(typs))
    has_tree = alive_type("NEXT_ASSEMBLY_USAGE_OCCURRENCE", "SHAPE_DEFINITION_REPRESENTATION")

    rep = {
        "path": path, "out": out_path, "truncated": not had_end,
        "entities": n, "entities_dropped": int(bad.sum()), "tail_dropped_id": tail_id,
        "missing_refs": len(missing_ids), "pools_pruned": len(rewritten),
        "solids_total": int(solid_mask.sum()) + int(tail_solid) + len(lost),
        "solids_lost_after_cut": len(lost),
        "solids_ok": int(len(solids_ok)), "solids_broken": solids_bad,
        "orphans": orphan, "has_units": bool(has_units), "has_product_tree": bool(has_tree),
        "seconds": 0.0,
    }
    if out_path:
        tmp = out_path + ".tmp"
        with open(tmp, "w", encoding="latin-1", newline="\n") as f:
            f.write(header)
            f.write("\n")
            for k in range(n):
                if bad[k]:
                    continue
                f.write("#%d=%s;\n" % (ids[k], rewritten.get(k, txts[k])))
            if orphan:   # 표현에 안 걸린 고체를 새 표현 하나로 묶어 OCC 가 옮길 수 있게(남은 문맥, 없으면 mm 문맥)
                nid = int(ids_a.max()) + 1 if n else 1
                ctx = next((ids[k] for k, t in enumerate(typs) if alive[k] and t == "(COMPLEX)"
                            and "GEOMETRIC_REPRESENTATION_CONTEXT" in txts[k]), None)
                if ctx is None:
                    u, a, sa, unc, ctx = nid, nid + 1, nid + 2, nid + 3, nid + 4
                    f.write("#%d=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n" % u)
                    f.write("#%d=(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.));\n" % a)
                    f.write("#%d=(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT());\n" % sa)
                    f.write("#%d=UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),#%d,"
                            "'distance_accuracy_value','');\n" % (unc, u))
                    f.write("#%d=(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#%d))"
                            "GLOBAL_UNIT_ASSIGNED_CONTEXT((#%d,#%d,#%d))REPRESENTATION_CONTEXT('salvaged',''));\n"
                            % (ctx, unc, u, a, sa))
                    nid += 5
                # 부품(PRODUCT)으로 감싸 XCAF 가 자유 부품으로 읽게 한다 — 이름 「잘린파일_고체_<#번호>」
                ac, pc, pdc = nid, nid + 1, nid + 2
                f.write("#%d=APPLICATION_CONTEXT('automotive design');\n" % ac)
                f.write("#%d=PRODUCT_CONTEXT('',#%d,'mechanical');\n" % (pc, ac))
                f.write("#%d=PRODUCT_DEFINITION_CONTEXT('part definition',#%d,'design');\n" % (pdc, ac))
                nid += 3
                for o in orphan:
                    nm = "잘린파일_고체_%d" % o
                    enc = re.sub(r"[^\x00-\x7f]+", lambda m: "\\X2\\" + "".join(
                        "%04X" % ord(c) for c in m.group(0)) + "\\X0\\", nm)
                    p, pf, pd, pds, rp, sdr = range(nid, nid + 6)
                    f.write("#%d=PRODUCT('%s','%s','',(#%d));\n" % (p, enc, enc, pc))
                    f.write("#%d=PRODUCT_DEFINITION_FORMATION('','',#%d);\n" % (pf, p))
                    f.write("#%d=PRODUCT_DEFINITION('design','',#%d,#%d);\n" % (pd, pf, pdc))
                    f.write("#%d=PRODUCT_DEFINITION_SHAPE('','',#%d);\n" % (pds, pd))
                    f.write("#%d=ADVANCED_BREP_SHAPE_REPRESENTATION('',(#%d),#%d);\n" % (rp, o, ctx))
                    f.write("#%d=SHAPE_DEFINITION_REPRESENTATION(#%d,#%d);\n" % (sdr, pds, rp))
                    nid += 6
            f.write("ENDSEC;\n" + _END_TAG + ";\n")
        os.replace(tmp, out_path)
    rep["seconds"] = round(time.time() - t0, 2)
    return rep


def warning_text(rep, name=None):
    """사람에게 보일 경고 글. 잘리지 않았으면 빈 글."""
    if not rep or not rep.get("truncated"):
        return ""
    nm = name or os.path.basename(rep.get("path", ""))
    if rep.get("solids_ok", 0) == 0:
        return (f"{nm}: 파일 끝이 잘려 읽을 수 있는 고체가 하나도 없습니다 "
                f"(깨진 고체 {rep.get('solids_broken', 0):,}개). 원본을 다시 받아 주세요.")
    s = (f"일부만 읽음 · 깨진 고체 {rep['solids_broken']:,}개 — {nm}\n"
         f"파일 끝이 잘려 온전한 고체 {rep['solids_ok']:,}개만 넣고, 깨진 고체는 뺐습니다.")
    if rep.get("orphans"):
        s += f"\n· 그중 {len(rep['orphans']):,}개는 조립 자리 정보가 잘려 원점에 놓았습니다."
    if not rep.get("has_units"):
        s += "\n· 단위 정보가 잘려 mm 로 보고 읽었습니다."
    s += "\n원본을 다시 받아 열면 전부 들어옵니다."
    return s


if __name__ == "__main__":
    import json
    import sys
    for p in sys.argv[1:]:
        r = salvage(p, p + ".salvaged.stp", log=print)
        r["orphans"] = len(r["orphans"])
        print(json.dumps(r, ensure_ascii=False, indent=1))
