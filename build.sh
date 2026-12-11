#!/bin/sh
# 휴티아 exe 묶기(onedir) — 1~10분. 0.5.1: VTK 는 hutia_vtk 에 적은 모듈만, 안 쓰는 numba·llvmlite·trame·tk·Qt Quick 은 뺀다(897MB → 400MB 아래)
cd "$(dirname "$0")"
DIST="${1:-dist}"
VTK="vtkImagingCore vtkImagingStencil vtkCommonCore vtkCommonDataModel vtkCommonMath vtkCommonTransforms vtkCommonExecutionModel vtkCommonColor vtkFiltersCore vtkFiltersSources vtkFiltersGeneral vtkFiltersExtraction vtkRenderingCore vtkRenderingOpenGL2 vtkRenderingAnnotation vtkRenderingFreeType vtkRenderingUI vtkInteractionStyle vtkInteractionWidgets vtkIOImage vtkIOXML vtkIOExport vtkIOCore vtkIOLegacy util util.numpy_support qt qt.QVTKRenderWindowInteractor"
HI=""; for m in $VTK; do HI="$HI --hidden-import vtkmodules.$m"; done
EX=""; for m in vtk numba llvmlite trame trame_client trame_common trame_components trame_server trame_vtk trame_vuetify tkinter _tkinter \
  PySide6.QtQuick PySide6.QtQml PySide6.QtQuickWidgets PySide6.QtPdf PySide6.QtWebEngineCore PySide6.QtMultimedia PySide6.Qt3DCore \
  IPython jupyter_client notebook pytest; do EX="$EX --exclude-module $m"; done
# 0.6: 해석 메시(netgen) — netgen 은 OCCT 7.8 DLL(netgen-occt, venv/bin)을 설치 기록 자리로 찾는데 묶으면 그 자리가 없어
#   netgen 이 안 들여졌다(0.5 「pyngcore DLL」 경고의 실제 까닭). DLL 을 _internal/netgen_occt_bin 에, pyngcore 가 찾는 msvcp140(netgen_mesher.libs)도 넣고 실행 훅이 그 자리를 가리킨다(룰라 2026-12-11)
engine/venv/Scripts/python.exe -m PyInstaller --add-binary "engine/venv/bin/*.dll;netgen_occt_bin" --add-binary "engine/venv/Lib/site-packages/netgen_mesher.libs/*.dll;netgen_mesher.libs" --runtime-hook hooks/rthook_netgen_occt.py --noconfirm --clean --windowed --name HuTIA --icon src/hutia.ico --version-file version_info.txt \
  --paths src --hidden-import hucad --hidden-import hutia_engine --hidden-import hutia_model --hidden-import hutia_sketch --hidden-import hutia_sketch_ui \
  --hidden-import hutia_assembly --hidden-import hutia_drawing --hidden-import hutia_sheetmetal --hidden-import juicer_parts --hidden-import hutia_tags --hidden-import hutia_mold --hidden-import hutia_mold_ui --hidden-import hutia_sketch_pick --hidden-import hutia_command_ui --hidden-import hutia_ai --hidden-import hutia_sheetmetal_roll --hidden-import hutia_kin_planar --hidden-import hutia_param_range --hidden-import hutia_revsurf --hidden-import hutia_wrap --hidden-import hutia_slot --hidden-import hutia_buckling --hidden-import hutia_drafting_annot --hidden-import hutia_drafting_annot_ui --hidden-import hutia_juicer_rotor --hidden-import hutia_sm_kin_ui --hidden-import hutia_safe_load --hidden-import hutia_inwork_ui --hidden-import hutia_multipad --hidden-import hutia_moldbase --hidden-import hutia_asm_flex --hidden-import hutia_asm_flex_ui --hidden-import hutia_asm_section --hidden-import hutia_asm_section_ui --hidden-import hutia_gsd_more7 --hidden-import hutia_dock_fit \
  --hidden-import hutia_vtk --hidden-import hutia_library --hidden-import hutia_library_ui \
  --hidden-import hutia_fem --hidden-import hutia_fem_ui --hidden-import hutia_surface --hidden-import hutia_surface_ui --hidden-import hutia_bigasm --hidden-import juicer_cover --hidden-import hutia_kin --hidden-import hutia_kin_ui --hidden-import hutia_kin2 --hidden-import hutia_kin2_ui --hidden-import hutia_asm_refine\
  --collect-all cadquery --collect-all OCP --collect-all netgen --collect-all pyngcore --collect-data matplotlib $HI $EX \
  --distpath "$DIST" --workpath "$LOCALAPPDATA/Temp/hutia_pyi" src/hutia_app.py
# 묶은 뒤 안 쓰는 Qt 조각 빼기: 화상 키보드(→Quick·Qml 끌어옴) · PDF 그림 · TLS · 네트워크 정보 · Direct2D · 소프트웨어 OpenGL · Qt 번역
Q="$DIST/HuTIA/_internal/PySide6"
rm -rf "$Q/translations" "$Q/plugins/platforminputcontexts" "$Q/plugins/tls" "$Q/plugins/networkinformation" "$Q/plugins/generic" \
  "$Q/plugins/platforms/qdirect2d.dll" "$Q/plugins/imageformats/qpdf.dll" "$Q/opengl32sw.dll" \
  "$Q/Qt6Pdf.dll" "$Q/Qt6Qml.dll" "$Q/Qt6QmlMeta.dll" "$Q/Qt6QmlModels.dll" "$Q/Qt6QmlWorkerScript.dll" "$Q/Qt6Quick.dll" "$Q/Qt6VirtualKeyboard.dll" \
  "$DIST/HuTIA/_internal/libcrypto-3-x64.dll" "$DIST/HuTIA/_internal/libssl-3-x64.dll"
du -sm "$DIST/HuTIA"
