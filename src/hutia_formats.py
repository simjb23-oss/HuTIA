"""휴티아 바깥 파일 열기 — 모든 확장자를 한 창에서 받아 STEP 으로 바꿔 넣는다(곽두팔 2026-12-10, 준보 「확장자 다 지원」).

길은 세 가지:
  1) 바로 읽기(OCC): STEP · IGES · BREP · STL · glTF/GLB · VRML
  2) 카티아 다리: CATIA V4(.model .dlv .exp .fic .data) · V5/V6(.CATPart .CATProduct .cgr) · 3DXML
     → 이 PC 에 CATIA V5/V6 가 깔려 있으면 COM 으로 열어 STEP(.cgr 는 STL)로 내보낸 뒤 읽는다.
  3) 바꿈 도구 자리(CONVERTERS): 유료 SDK(CAD Exchanger · Datakit 등)를 사면 여기에 명령 한 줄로 붙인다.
     없으면 「카티아에서 STEP(AP242)으로 저장해 주세요」라고 까닭과 함께 알린다.
CATDrawing 은 2D 도면이라 3D 로 넣지 않고 도면 작업대 몫으로 따로 알린다.
바꾼 STEP 은 원본 옆 .hutia_cache/convert/<해시>.step 에 두고, 원본이 바뀌지 않으면 다시 바꾸지 않는다.
"""
import hashlib, os, shutil, subprocess

NATIVE = {".step": "STEP", ".stp": "STEP", ".iges": "IGES", ".igs": "IGES", ".brep": "BREP", ".brp": "BREP",
          ".stl": "STL", ".gltf": "glTF", ".glb": "glTF", ".wrl": "VRML", ".vrml": "VRML"}
CATIA = {".catpart": "CATIA V5/V6 부품", ".catproduct": "CATIA V5/V6 조립", ".cgr": "CATIA 보기용(CGR)",
         ".model": "CATIA V4", ".dlv": "CATIA V4", ".exp": "CATIA V4", ".fic": "CATIA V4", ".data": "CATIA V4",
         ".3dxml": "3DEXPERIENCE 3DXML"}
DRAWING = {".catdrawing": "CATIA 도면"}
MESH_ONLY = {".stl", ".gltf", ".glb", ".wrl", ".vrml", ".cgr"}

# 유료 바꿈 도구를 사면 여기에: 확장자 → [명령, "{src}", "{dst}"] (예: CAD Exchanger 명령줄)
CONVERTERS = {}


def all_patterns():
    exts = list(NATIVE) + list(CATIA) + list(DRAWING) + [".hutia"]
    both = " ".join(f"*{e} *{e.upper()}" for e in exts)
    return ";;".join([
        f"모든 CAD 파일 ({both})",
        "CATIA (" + " ".join(f"*{e}" for e in list(CATIA) + list(DRAWING)) + ")",
        "STEP · IGES · BREP (*.step *.stp *.iges *.igs *.brep *.brp)",
        "메시 (*.stl *.gltf *.glb *.wrl *.vrml)",
        "모든 파일 (*.*)"])


def kind(path):
    e = os.path.splitext(path)[1].lower()
    if e in NATIVE: return "native", NATIVE[e]
    if e in CATIA: return "catia", CATIA[e]
    if e in DRAWING: return "drawing", DRAWING[e]
    if e == ".hutia": return "hutia", "휴티아"
    return "unknown", e or "확장자 없음"


def _cache_path(src, ext=".step"):
    st = os.stat(src)
    h = hashlib.sha1(f"{os.path.abspath(src)}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]
    d = os.path.join(os.path.dirname(os.path.abspath(src)), ".hutia_cache", "convert")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:  # 읽기 전용 자리면 사용자 폴더에
        d = os.path.join(os.path.expanduser("~"), ".hutia_cache", "convert"); os.makedirs(d, exist_ok=True)
    return os.path.join(d, h + ext)


def _write_step(shape, dst):
    from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
    from OCP.IFSelect import IFSelect_RetDone
    w = STEPControl_Writer(); w.Transfer(shape, STEPControl_AsIs)
    if w.Write(dst) != IFSelect_RetDone:
        raise RuntimeError("STEP 로 쓰지 못했어요")
    return dst


def _mesh_to_shape(path):
    """삼각형 메시 → 삼각형 면을 꿰맨 껍질(닫혀 있으면 입체). 모양 보기 · 간섭용 — 필렛 같은 작업은 안 된다."""
    e = os.path.splitext(path)[1].lower()
    from OCP.TopoDS import TopoDS_Shape
    if e == ".stl":
        from OCP.StlAPI import StlAPI_Reader
        sh = TopoDS_Shape()
        if not StlAPI_Reader().Read(sh, path):
            raise RuntimeError("STL 을 읽지 못했어요")
    elif e in (".gltf", ".glb"):
        from OCP.RWGltf import RWGltf_CafReader
        from OCP.TDocStd import TDocStd_Document
        from OCP.TCollection import TCollection_ExtendedString, TCollection_AsciiString
        from OCP.Message import Message_ProgressRange
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_FACE
        from OCP.BRep import BRep_Tool
        from OCP.TopLoc import TopLoc_Location
        from OCP.TopoDS import TopoDS
        r = RWGltf_CafReader(); doc = TDocStd_Document(TCollection_ExtendedString("glb"))
        r.SetDocument(doc)
        if not r.Perform(TCollection_AsciiString(path), Message_ProgressRange()):
            raise RuntimeError("glTF 를 읽지 못했어요")
        src = r.SingleShape(); sew = BRepBuilderAPI_Sewing(1e-4); n = 0
        ex = TopExp_Explorer(src, TopAbs_FACE)
        while ex.More():
            f = TopoDS.Face_s(ex.Current()); loc = TopLoc_Location()
            tri = BRep_Tool.Triangulation_s(f, loc)
            if tri is not None:
                tr = loc.Transformation()
                for i in range(1, tri.NbTriangles() + 1):
                    a, b, c = tri.Triangle(i).Get()
                    pg = BRepBuilderAPI_MakePolygon(*(tri.Node(k).Transformed(tr) for k in (a, b, c)), True)
                    if pg.IsDone():
                        sew.Add(BRepBuilderAPI_MakeFace(pg.Wire(), True).Face()); n += 1
            ex.Next()
        if not n:
            raise RuntimeError("glTF 에 삼각형이 없어요")
        sew.Perform(); sh = sew.SewedShape()
    else:  # VRML
        from OCP.VrmlAPI import VrmlAPI_CafReader
        raise RuntimeError("VRML 은 아직 읽기 길이 없어요 — STL 로 바꿔 주세요")
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
    from OCP.TopoDS import TopoDS
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SHELL
    sew = BRepBuilderAPI_Sewing(1e-4); sew.Add(sh); sew.Perform(); sh = sew.SewedShape()
    ex = TopExp_Explorer(sh, TopAbs_SHELL)  # 닫힌 껍질이면 입체로(부피 · 간섭 · 단면이 되게)
    if ex.More():
        shell = TopoDS.Shell_s(ex.Current())
        try:
            from OCP.BRep import BRep_Tool
            from OCP.BRepCheck import BRepCheck_Analyzer
            ms = BRepBuilderAPI_MakeSolid(shell)
            if ms.IsDone():
                so = ms.Solid()
                from OCP.BRepClass3d import BRepClass3d_SolidClassifier
                from OCP.GProp import GProp_GProps
                from OCP.BRepGProp import BRepGProp
                g = GProp_GProps(); BRepGProp.VolumeProperties_s(so, g)
                if g.Mass() < 0:  # 면 방향이 안쪽이면 뒤집기
                    so.Reverse()
                return so
        except Exception:
            pass
    return sh


def _native_to_step(path):
    e = os.path.splitext(path)[1].lower()
    if e in (".step", ".stp"):
        return path
    dst = _cache_path(path)
    if os.path.exists(dst):
        return dst
    if e in (".iges", ".igs"):
        from OCP.IGESControl import IGESControl_Reader
        from OCP.IFSelect import IFSelect_RetDone
        r = IGESControl_Reader()
        if r.ReadFile(path) != IFSelect_RetDone:
            raise RuntimeError("IGES 를 읽지 못했어요")
        r.TransferRoots(); sh = r.OneShape()
    elif e in (".brep", ".brp"):
        from OCP.BRepTools import BRepTools
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Shape
        sh = TopoDS_Shape()
        if not BRepTools.Read_s(sh, path, BRep_Builder()):
            raise RuntimeError("BREP 을 읽지 못했어요")
    else:
        sh = _mesh_to_shape(path)
    return _write_step(sh, dst)


def find_catia():
    """CATIA V5/V6 가 깔려 있으면 COM 이름을 돌려준다(없으면 None)."""
    if os.name != "nt":
        return None
    try:
        import winreg
        for name in ("CATIA.Application", "CNEXT.Application"):
            try:
                winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, name + "\\CLSID")); return name
            except OSError:
                pass
    except ImportError:
        pass
    return None


def _catia_export(src, dst, fmt, timeout=600):
    """CATIA COM(PowerShell)으로 열어 STEP/STL 로 내보낸다. CATIA 창은 숨긴다."""
    ps = f"""
$ErrorActionPreference='Stop'
$c = New-Object -ComObject CATIA.Application
$c.Visible = $false; $c.DisplayFileAlerts = $false
$d = $c.Documents.Open('{os.path.abspath(src).replace("'", "''")}')
$d.ExportData('{os.path.abspath(dst).replace("'", "''")}', '{fmt}')
$d.Close()
"""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 or not os.path.exists(dst):
        raise RuntimeError("CATIA 로 바꾸지 못했어요: " + (r.stderr or r.stdout).strip()[-300:])
    return dst


def _catia_to_step(path):
    e = os.path.splitext(path)[1].lower()
    if e in CONVERTERS:  # 유료 바꿈 도구가 붙어 있으면 그것 먼저
        dst = _cache_path(path)
        if not os.path.exists(dst):
            cmd = [a.replace("{src}", path).replace("{dst}", dst) for a in CONVERTERS[e]]
            subprocess.run(cmd, check=True, timeout=900)
        return dst
    if find_catia():
        if e == ".cgr":  # 보기용 메시 — STL 로 받아 메시 길로
            stl = _cache_path(path, ".stl")
            if not os.path.exists(stl):
                _catia_export(path, stl, "stl")
            return _native_to_step(stl)
        dst = _cache_path(path)
        return dst if os.path.exists(dst) else _catia_export(path, dst, "stp")
    raise RuntimeError(
        f"{CATIA[e]} 파일은 다쏘 전용 형식이라, 이 PC 에 CATIA 가 깔려 있어야 바로 열 수 있어요.\n"
        "· CATIA 가 있는 PC 에서 휴티아를 열면 저절로 STEP 으로 바꿔 넣어요.\n"
        "· 아니면 카티아에서 「다른 이름으로 저장 → STEP AP242(.stp)」로 저장해 그 파일을 넣어 주세요.\n"
        "· 유료 바꿈 도구(CAD Exchanger 등)를 사면 카티아 없이도 열리게 붙일 수 있어요.")


def to_step(path):
    """어떤 파일이든 휴티아가 읽는 STEP 경로로 바꿔 돌려준다. 메시 원본이면 (경로, True)."""
    k, label = kind(path)
    e = os.path.splitext(path)[1].lower()
    if k == "native":
        return _native_to_step(path), e in MESH_ONLY
    if k == "catia":
        return _catia_to_step(path), e in MESH_ONLY
    if k == "drawing":
        raise RuntimeError("CATDrawing 은 2D 도면이에요. 3D 부품으로는 넣을 수 없어요 — 카티아에서 DXF/PDF 로 저장해 도면 작업대에서 열어 주세요.")
    if k == "hutia":
        raise RuntimeError("휴티아 파일은 [파일 → 열기]로 여세요.")
    raise RuntimeError(f"모르는 형식이에요({label}).")


def import_any(app, path=None):
    """[STEP 부품 넣기] 자리 — 모든 확장자를 받아 부품으로 넣는다."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox, QApplication
    from PySide6.QtCore import Qt
    import hutia_model as M
    if not path:
        path, _ = QFileDialog.getOpenFileName(app, "바깥 CAD 넣기", "", all_patterns())
    if not path:
        return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        step, mesh = to_step(path)
    except Exception as ex:
        QApplication.restoreOverrideCursor()
        app._last_import_error = str(ex)
        QMessageBox.warning(app, "휴티아", os.path.basename(path) + chr(10) * 2 + str(ex)); return None
    QApplication.restoreOverrideCursor()
    note = " · 메시라 모양만(필렛 · 구멍 같은 작업은 안 됨)" if mesh else ""
    app.push_undo()
    p = M.new_part(os.path.splitext(os.path.basename(path))[0])
    p["features"].append({"id": "f1", "type": "step", "name": f"{kind(path)[1]} 원본",
                          "params": {"path": step, "source": path}, "op": "union", "suppressed": False})
    app.doc["parts"].append(p); app.rebuild_all()
    app.statusBar().showMessage(f"넣음: {os.path.basename(path)} ({kind(path)[1]}){note}")
    return p
