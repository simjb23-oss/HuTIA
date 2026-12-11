"""hutia_step_cache — STEP 들이기 캐시 + 잘린 파일 들이기 (조태산 2026-12-11, 곽두팔 「STEP 들이기 보강」)

왜: H410 조립 STEP 은 STEPCAFControl 로 읽기(ReadFile) 336초 + 바꾸기(Transfer) 128초가 걸린다.
    hutia_assembly.read_step_asm 은 캐시가 없어 열 때마다 이 시간을 다시 쓴다.
    (hutia_model.read_step 은 김호철 캐시가 있어 부품 하나짜리는 이미 빠르다.)

무엇을:
  read_step_asm(path)    hutia_assembly.read_step_asm 과 같은 결과(잘린 파일의 자리 잃은 고체는 「잘린파일_고체_n」 부품, 원점) [(이름, cq.Shape, 자리 dict)].
                         처음엔 원래 함수로 읽고 부품마다 BinTools(.bbrep)로 저장, 두 번째부터는 그것만 읽는다.
  read_step(path)        hutia_model.read_step 앞에 붙는다 — 잘린 파일이면 고친 STEP 으로 바꿔 넘긴다.
  import_step_asm(...)   부품 STEP 을 다시 쓰지 않고(있고 같으면), 부품 .bbrep 캐시를 hutia_model 자리에 미리 깔아 둔다.
  warnings_for(path)     그 파일을 읽을 때 생긴 경고 글 목록(잘린 파일 「일부만 읽음 · 깨진 고체 n개」).
  install(app=None)      위 함수로 hutia_assembly · hutia_model 을 갈아 끼우고, 바깥 CAD 넣기 뒤에 경고 창을 띄운다.
  profile(path)          단계별 시간(ReadFile · Transfer · 캐시 쓰기 · 캐시 읽기)을 재어 돌려준다.

캐시 자리: %LOCALAPPDATA%/hutia_cache/stepasm/<폴더해시>/<이름>.<열쇠>/ (못 쓰면 STEP 옆 .hutia_cache/stepasm/)
  잘린 파일의 고친 사본도 같은 자리(<이름>.<열쇠>.salvage/)에 둔다.
  열쇠 = sha1(절대경로 | 크기 | 고친 때 | CACHE_VER). STEP 이 바뀌면 열쇠가 바뀌어 새로 만든다.
  manifest.pkl(부품 이름 · 자리 · 파일 · 경고) + pNNN.bbrep. 쓰는 도중 끊겨도 반쪽 캐시가 남지 않게
  임시 폴더에 다 쓴 뒤 이름을 바꾼다.
남의 파일은 고치지 않는다 — install() 이 함수만 바꿔 끼운다(되돌리기: uninstall()).
"""
from __future__ import annotations

import hashlib
import os
import pickle
import shutil
import time

import hutia_step_salvage as SV

CACHE_VER = "stepasm-1"
_WARN = {}          # 절대경로 → [경고 글]
_ORIG = {}          # 바꿔 끼우기 전 함수
_MEM = {}           # 열쇠 → 결과(같은 세션 안에서 다시 열 때)


# ───────── 열쇠 · 자리 ─────────
def _key(path):
    st = os.stat(path)
    raw = f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|{CACHE_VER}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _roots(path):
    """먼저 이 PC 로컬(원드라이브 · 공유 폴더에 수백 MB 캐시가 올라가지 않게), 못 쓰면 STEP 옆.
    HUTIA_STEP_CACHE 환경 변수로 자리를 정할 수 있다."""
    sub = hashlib.sha1(os.path.dirname(os.path.abspath(path)).encode("utf-8")).hexdigest()[:8]
    base = os.environ.get("HUTIA_STEP_CACHE") or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hutia_cache", "stepasm")
    yield os.path.join(base, sub)
    yield os.path.join(os.path.dirname(os.path.abspath(path)), ".hutia_cache", "stepasm")


def cache_dir(path, create=False):
    """이 STEP 의 캐시 폴더. create=True 면 쓸 수 있는 자리를 골라 돌려준다(없으면 None)."""
    stem = os.path.splitext(os.path.basename(path))[0]
    name = f"{stem}.{_key(path)}"
    for root in _roots(path):
        d = os.path.join(root, name)
        if not create:
            if os.path.exists(os.path.join(d, "manifest.pkl")):
                return d
            continue
        try:
            os.makedirs(root, exist_ok=True)
            probe = os.path.join(root, ".w")
            open(probe, "w").close()
            os.remove(probe)
            return d
        except OSError:
            continue
    return None


def warnings_for(path):
    return list(_WARN.get(os.path.abspath(path), []))


def _set_warn(path, msgs):
    _WARN[os.path.abspath(path)] = [m for m in msgs if m]


# ───────── 잘린 파일 ─────────
def readable_path(path):
    """잘린 STEP 이면 고친 사본 경로를(캐시 폴더에, 한 번만 만든다), 아니면 그대로 돌려준다.
    → (읽을 경로, 보고 dict 또는 None)"""
    if not SV.check(path)["truncated"]:
        return path, None
    d = cache_dir(path, create=True)
    if d is None:
        d = os.path.join(os.path.dirname(os.path.abspath(path)))
    fixed_dir = d + ".salvage"
    fixed = os.path.join(fixed_dir, "salvaged.stp")
    rep_file = os.path.join(fixed_dir, "report.pkl")
    if os.path.exists(fixed) and os.path.exists(rep_file):
        with open(rep_file, "rb") as f:
            rep = pickle.load(f)
    else:
        os.makedirs(fixed_dir, exist_ok=True)
        rep = SV.salvage(path, fixed)
        with open(rep_file, "wb") as f:
            pickle.dump(rep, f)
    if rep["solids_ok"] == 0:
        raise RuntimeError(SV.warning_text(rep, os.path.basename(path)))
    return fixed, rep


# ───────── 조립 읽기(캐시) ─────────
def _load_manifest(d):
    import cadquery as cq
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    with open(os.path.join(d, "manifest.pkl"), "rb") as f:
        man = pickle.load(f)
    if man.get("ver") != CACHE_VER:
        return None
    out = []
    for p in man["parts"]:
        sh = TopoDS_Shape()
        BinTools.Read_s(sh, os.path.join(d, p["file"]))
        if sh.IsNull():
            return None
        out.append((p["name"], cq.Shape.cast(sh), p["pl"]))
    return out, man


def _save_manifest(d, parts, warns, src, seconds):
    from OCP.BinTools import BinTools
    tmp = d + ".tmp%d" % os.getpid()
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    man = {"ver": CACHE_VER, "src": os.path.abspath(src), "warnings": warns,
           "read_seconds": seconds, "made": time.strftime("%Y-%m-%d %H:%M:%S"), "parts": []}
    for i, (nm, sh, pl) in enumerate(parts):
        fn = "p%04d.bbrep" % i
        BinTools.Write_s(sh.wrapped, os.path.join(tmp, fn))
        man["parts"].append({"name": nm, "file": fn, "pl": pl})
    with open(os.path.join(tmp, "manifest.pkl"), "wb") as f:
        pickle.dump(man, f)
    shutil.rmtree(d, ignore_errors=True)
    os.replace(tmp, d)


def read_step_asm(path):
    """hutia_assembly.read_step_asm 과 같은 모양을 돌려준다. 두 번째부터는 캐시에서."""
    k = (os.path.abspath(path), _key(path))
    if k in _MEM:
        return list(_MEM[k])
    d = cache_dir(path)
    if d:
        try:
            got = _load_manifest(d)
        except Exception:
            got = None
        if got:
            parts, man = got
            _set_warn(path, man.get("warnings", []))
            _MEM[k] = parts
            return list(parts)
    t0 = time.time()
    src, rep = readable_path(path)
    orig = _ORIG.get("asm") or _asm_module().read_step_asm
    parts = list(orig(src))
    warns = []
    if rep:
        warns.append(SV.warning_text(rep, os.path.basename(path)))
    _set_warn(path, warns)
    d = cache_dir(path, create=True)
    if d:
        try:
            _save_manifest(d, parts, warns, path, round(time.time() - t0, 1))
        except Exception:
            pass        # 캐시를 못 써도 읽은 결과는 돌려준다
    _MEM[k] = parts
    return list(parts)


def read_step(path):
    """hutia_model.read_step 앞자리: 잘린 파일이면 고친 사본을 넘긴다(그 뒤 캐시는 원래 함수가 한다)."""
    orig = _ORIG.get("model") or _model_module().read_step
    try:
        src, rep = readable_path(path)
    except RuntimeError:
        _set_warn(path, [SV.warning_text(SV.salvage(path), os.path.basename(path))])
        raise
    if rep:
        _set_warn(path, [SV.warning_text(rep, os.path.basename(path))])
    return orig(src)


def _part_bbrep_path(fn):
    """hutia_model.read_step 이 쓰는 .bbrep 자리(같은 규칙)."""
    st = os.stat(fn)
    key = (os.path.abspath(fn), st.st_size, st.st_mtime_ns)
    h = hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:16]
    cdir = os.path.join(os.path.dirname(fn), ".hutia_cache")
    return os.path.join(cdir, f"{os.path.splitext(os.path.basename(fn))[0]}.{h}.bbrep")


def import_step_asm(path, out_dir, doc=None):
    """hutia_assembly.import_step_asm 과 같다. 다만
    · 조립 읽기는 위 캐시를 쓰고,
    · 부품 STEP 이 이미 있고 같은 원본에서 나온 것이면 다시 쓰지 않으며,
    · 부품마다 hutia_model 의 .bbrep 캐시를 미리 깔아 부품 STEP 을 다시 번역하지 않게 한다."""
    import re
    import cadquery as cq
    from OCP.BinTools import BinTools
    A = _asm_module()
    M = A.M
    doc = doc if doc is not None else M.new_doc()
    if doc.get("parts") and not doc["parts"][0]["features"] and len(doc["parts"]) == 1:
        doc["parts"].clear()
    os.makedirs(out_dir, exist_ok=True)
    stamp_file = os.path.join(out_dir, ".hutia_src_stamp")
    stamp = _key(path)
    same_src = os.path.exists(stamp_file) and open(stamp_file).read().strip() == stamp
    have = {p["name"] for p in doc["parts"]}
    skipped = []
    for nm, sh, pl in read_step_asm(path):
        kind = shape_kind(sh)
        if kind == "empty":   # 빈 조립 · 빈 COMPOUND: 부품 목록에 넣지 않는다
            skipped.append(nm)
            continue
        name = nm; k = 2
        while name in have:
            name = f"{nm}.{k}"; k += 1
        have.add(name)
        fn = os.path.join(out_dir, re.sub(r'[\/:*?"<>|]', "_", name) + ".step")
        if not (same_src and os.path.exists(fn)):
            cq.exporters.export(cq.Workplane(obj=sh), fn)
        try:
            bb = _part_bbrep_path(fn)
            if not os.path.exists(bb):
                os.makedirs(os.path.dirname(bb), exist_ok=True)
                BinTools.Write_s(sh.wrapped, bb)
        except Exception:
            pass
        p = M.new_part(name)
        p["features"].append({"id": "f1", "type": "step", "name": "STEP 원본", "params": {"path": fn},
                              "op": "union", "suppressed": False})
        if kind != "solid":   # 곡면 · 선만 있는 부품: 무게 · 부피 계산에서 헷갈리지 않게 표시
            p["shape_note"] = KIND_LABEL[kind]
        p["placement"].update(pl)
        for key in ("rx", "ry"):
            if key not in pl:
                p["placement"].pop(key, None)
        doc["parts"].append(p)
    if skipped:
        msg = f"모양이 없는 항목 {len(skipped)}개는 부품 목록에서 뺐습니다: " + ", ".join(skipped[:5]) + (" …" if len(skipped) > 5 else "")
        _set_warn(path, list(warnings_for(path)) + [msg])
        doc.setdefault("import_notes", []).append(msg)
    try:
        with open(stamp_file, "w") as f:
            f.write(stamp)
    except OSError:
        pass
    return doc


# ───────── 끼우기 ─────────
def _asm_module():
    import hutia_assembly
    return hutia_assembly


def _model_module():
    import hutia_model
    return hutia_model


def install(app=None):
    """hutia_assembly.read_step_asm · import_step_asm, hutia_model.read_step 을 바꿔 끼운다.
    app 을 주면 바깥 CAD 넣기 뒤 경고가 있으면 창으로 보여 준다. 여러 번 불러도 한 번만 끼운다."""
    A, M = _asm_module(), _model_module()
    if "asm" not in _ORIG:
        _ORIG["asm"], _ORIG["asm_import"] = A.read_step_asm, A.import_step_asm
        A.read_step_asm, A.import_step_asm = read_step_asm, import_step_asm
    if "model" not in _ORIG:
        _ORIG["model"] = M.read_step
        M.read_step = read_step
    try:
        import hutia_formats as HF
        if "import_any" not in _ORIG:
            _ORIG["import_any"] = HF.import_any

            def import_any(app_, path=None):
                p = _ORIG["import_any"](app_, path)
                src = (p or {}).get("features", [{}])[0].get("params", {}).get("source") if p else None
                msgs = warnings_for(src) if src else []
                if msgs:
                    try:
                        from PySide6.QtWidgets import QMessageBox
                        QMessageBox.warning(app_, "휴티아 — 일부만 읽음", "\n\n".join(msgs))
                        app_.statusBar().showMessage(msgs[0].splitlines()[0])
                    except Exception:
                        pass
                return p
            HF.import_any = import_any
    except ImportError:
        pass
    return True


def uninstall():
    A, M = _asm_module(), _model_module()
    if "asm" in _ORIG:
        A.read_step_asm, A.import_step_asm = _ORIG.pop("asm"), _ORIG.pop("asm_import")
    if "model" in _ORIG:
        M.read_step = _ORIG.pop("model")
    if "import_any" in _ORIG:
        import hutia_formats as HF
        HF.import_any = _ORIG.pop("import_any")


def clear(path):
    """이 STEP 의 캐시를 지운다."""
    for root in _roots(path):
        stem = os.path.splitext(os.path.basename(path))[0]
        if os.path.isdir(root):
            for nm in os.listdir(root):
                if nm.startswith(stem + "."):
                    shutil.rmtree(os.path.join(root, nm), ignore_errors=True)
    for k in [k for k in _MEM if k[0] == os.path.abspath(path)]:
        _MEM.pop(k)


def profile(path):
    """어디서 시간이 드는지 잰다(캐시를 지우고 처음 열기 → 두 번째 열기)."""
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.IFSelect import IFSelect_RetDone
    out = {}
    src, rep = readable_path(path)
    out["salvaged"] = bool(rep)
    t = time.time()
    r = STEPCAFControl_Reader(); r.SetNameMode(True)
    ok = r.ReadFile(src) == IFSelect_RetDone
    out["ReadFile_s"] = round(time.time() - t, 2)
    if ok:
        t = time.time()
        r.Transfer(TDocStd_Document(TCollection_ExtendedString("XmlOcaf")))
        out["Transfer_s"] = round(time.time() - t, 2)
    clear(path)
    t = time.time(); parts = read_step_asm(path); out["first_open_s"] = round(time.time() - t, 2)
    _MEM.clear()
    t = time.time(); again = read_step_asm(path); out["second_open_s"] = round(time.time() - t, 2)
    out["parts"] = len(parts)
    # 부품 수 = 원래 read_step_asm 이 돌려준 맨 끝(잎) 모양 수. 한 잎에 고체가 여럿 든 경우가 있어 고체 수를 따로 센다.
    out["solids_first"] = sum(_solids(sh) for _, sh, _ in parts)
    out["solids_second"] = sum(_solids(sh) for _, sh, _ in again)
    out["solids_per_part"] = [(nm, _solids(sh)) for nm, sh, _ in parts]
    out["tree_same"] = tree_sig(parts) == tree_sig(again)
    out["kinds"] = [(nm, shape_kind(sh)) for nm, sh, _ in parts]
    return out


KIND_LABEL = {"solid": "", "surface": "곡면만(고체 없음)", "wire": "선만(고체 없음)", "empty": "모양 없음"}


def shape_kind(sh):
    """모양 종류: solid(고체 있음) · surface(면 · 껍데기만) · wire(선 · 점만) · empty(아무것도 없음)."""
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX
    if sh is None or sh.wrapped is None or sh.wrapped.IsNull():
        return "empty"
    for kind, ta in (("solid", TopAbs_SOLID), ("surface", TopAbs_FACE), ("wire", TopAbs_EDGE), ("wire", TopAbs_VERTEX)):
        if TopExp_Explorer(sh.wrapped, ta).More():
            return kind
    return "empty"


def _solids(sh):
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    e = TopExp_Explorer(sh.wrapped, TopAbs_SOLID); n = 0
    while e.More():
        n += 1; e.Next()
    return n


def tree_sig(parts):
    """부품 트리 비교용: (이름, 고체 수, 자리 x·y·z·회전 반올림) 목록."""
    out = []
    for nm, sh, pl in parts:
        out.append((nm, _solids(sh), tuple(round(float(v), 6) if isinstance(v, (int, float)) else str(v)
                                           for _, v in sorted(pl.items()))))
    return out


if __name__ == "__main__":
    import json
    import sys
    for cand in (os.environ.get("HUTIA_SRC", ""), os.getcwd(), os.path.join(os.getcwd(), "src")):
        if cand and os.path.exists(os.path.join(cand, "hutia_assembly.py")):
            sys.path.insert(0, cand)
            break
    for p in sys.argv[1:]:
        print(p, json.dumps(profile(p), ensure_ascii=False))
