# 휴티아가 쓰는 VTK 모듈만 모은 것 — `import vtk` 는 VTK 전체(100개 넘는 모듈 · DLL 200여 개)를 끌어와 exe 가 900MB 가까이 된다.
# 앱이 맨 처음 sys.modules["vtk"] 를 이것으로 바꿔 두므로, 다른 모듈의 `import vtk` 도 이 묶음을 받는다.
# 새 VTK 클래스를 쓰면 그 클래스가 든 모듈을 여기에 한 줄 더한다(빌드 build.sh 의 hidden-import 도 같이).
from vtkmodules.vtkCommonCore import *            # noqa: F401,F403  vtkPoints · vtkIntArray · vtkUnsignedCharArray
from vtkmodules.vtkCommonDataModel import *       # noqa: F401,F403  vtkPolyData · vtkCellArray
from vtkmodules.vtkCommonTransforms import *      # noqa: F401,F403  vtkTransform(큰 조립 인스턴스 자리)
from vtkmodules.vtkFiltersCore import *           # noqa: F401,F403  vtkPolyDataNormals
from vtkmodules.vtkFiltersSources import *        # noqa: F401,F403  vtkCubeSource
from vtkmodules.vtkRenderingCore import *         # noqa: F401,F403  vtkActor · vtkRenderer · vtkCellPicker · vtkCoordinate …
from vtkmodules.vtkRenderingOpenGL2 import *      # noqa: F401,F403  그리기 구현 + vtkShadowMapPass 등
from vtkmodules.vtkRenderingAnnotation import *   # noqa: F401,F403  vtkAxesActor
from vtkmodules.vtkRenderingFreeType import *     # noqa: F401,F403  축 글자(X · Y · Z)
from vtkmodules.vtkInteractionStyle import *      # noqa: F401,F403  vtkInteractorStyleTrackballCamera
from vtkmodules.vtkInteractionWidgets import *    # noqa: F401,F403  vtkOrientationMarkerWidget
from vtkmodules.vtkIOImage import *               # noqa: F401,F403  vtkPNGWriter
import vtkmodules.vtkRenderingUI                  # noqa: F401  창 상호작용(QVTKRenderWindowInteractor)
