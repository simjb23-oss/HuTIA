# 휴티아 — 원액기 부품 3D 설계 (카티아식 화면)
# 가운데 3D 화면 · 왼쪽 스펙 트리 · 위 작업대 탭 · 오른쪽 속성 창 · 아래 상태 줄
# 원칙: 네트워크 코드 없음 · 모든 계산은 이 PC 안에서.
import sys, os, copy, json, math

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem,
    QTabWidget, QToolBar, QLabel, QFormLayout, QDoubleSpinBox, QComboBox, QLineEdit, QPushButton,
    QDockWidget, QMessageBox, QFileDialog, QDialog, QDialogButtonBox, QMenu, QInputDialog, QCheckBox,
    QToolButton, QSizePolicy, QTableWidget, QTableWidgetItem, QListWidget, QAbstractItemView, QHeaderView
)
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor, QFont, QKeySequence, QImage
from PySide6.QtCore import Qt, QSettings, QSize, QTimer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_vtk as vtk  # VTK 전체 대신 쓰는 모듈만(exe 크기) — 다른 모듈의 `import vtk` 도 이것을 받게 한다
sys.modules.setdefault("vtk", vtk)
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
import cadquery as cq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hutia_model as M
import hutia_axis_system  # 좌표계(작업 「axis」) · 평면 나선 hutia_gsd.spiral(조태산 2026-12-11) — import 만으로 붙음
import hutia_reflect_combine  # 반사선 구배 · 솔리드 콤바인(주철민 2026-12-11) — 작업 reflectdraft · combine
import hutia_gsd_combine  # 조합 곡선 · 척추선 hutia_gsd.combine · spine(조태산 2026-12-11) — 메뉴는 hutia_gsd_extra_ui
import hutia_sketch_circle3  # 스케치 세 점 원 · 세 점 호(조태산 2026-12-11) — Sketch.circle3 · arc3
import hutia_sketch_rects  # 스케치 중심 사각형 · 기운 사각형(조태산 2026-12-11) — Sketch.center_rect · rect3
import hutia_sketch_axis  # 스케치 축선 → 회전 · 그루브 축(김춘배 2026-12-11) — M._apply · M._tool 을 감쌈
import hutia_sketch_axis_ui  # 스케치 화면 「축선 그리기」 · 「고른 선을 축선으로」 · 점쇄선 · 지울 때 번호 맞춤(김춘배 2026-12-11)
import hutia_vdraft  # 가변 구배 작업 vdraft(주철민 2026-12-11)
import hutia_asm_feature  # 조립 구멍 · 포켓(주철민 2026-12-11)
import hutia_inwork  # 작업 개체 정의 · 순서 바꾸기(주철민 2026-12-11)
try:
    import hutia_sheetmetal_roll; hutia_sheetmetal_roll.install()  # 말린 벽 · 호퍼 · 플랜지 컷아웃 · 브리지(김일 2026-12-11)
    import hutia_kin_planar; hutia_kin_planar.install()  # 평면 조인트(김일 2026-12-11)
    import hutia_param_range; hutia_param_range.install()  # 틀 범위 지키기 — 말 · AI 명령(김일 2026-12-11)
except Exception:
    import traceback; traceback.print_exc()
import hutia_partdesign  # 포켓 · 그루브 · 두께 주기 · 면 지우기 · 변수 필렛 · 나사산 구멍 · 트리 편집(주철민 2026-12-10)
import hutia_sketch_construct, hutia_sketch_construct_ui  # 스케치 보조선(조태산 2026-12-11)
import hutia_blender_parts  # 틀 「믹서기 칼날 세트」 · 「믹서기 베이스」 + 칼날-용기 틈 검사(조태산 2026-12-11) — hutia_axis_system 뒤
try:
    import hutia_blender_jar; hutia_blender_jar.install()  # 틀 「믹서기 용기」 · 식 jar_h · 금형 검사 hutia_jar_mold(김춘배 2026-12-11)
except Exception:
    import traceback; traceback.print_exc()
try:
    import hutia_blender_motion; hutia_blender_motion.install()  # 칼날 회전 조인트 · spin · with_jar(조태산 2026-12-11)
except Exception:
    import traceback; traceback.print_exc()
import hutia_engine as E
try:  # 다시 만들기 캐시(곽두팔 2026-12-11): 바뀐 단계부터만 — 문제 생기면 hutia_rebuild_cache.uninstall()
    import hutia_rebuild_cache; hutia_rebuild_cache.install()
except Exception as _e:
    print("다시 만들기 캐시를 못 켬:", _e)

VERSION = "0.6.1"
GREEN, GREEN_D, GREEN_L = "#2e9b4f", "#1f6e38", "#e8f5ec"

# ───────── 한 · 영 · 中 ─────────
TR = {
    "title": ("휴티아 — 원액기 부품 3D 설계", "HuTIA — 3D Part Design", "HuTIA — 三维零件设计"),
    "wb_sketch": ("스케치", "Sketch", "草图"), "wb_part": ("부품 설계", "Part Design", "零件设计"),
    "wb_asm": ("조립", "Assembly", "装配"), "wb_draw": ("도면", "Drawing", "工程图"), "wb_render": ("렌더", "Render", "渲染"),
    "wb_fem": ("구조 해석", "Analysis", "结构分析"), "fem_fix": ("고정 면", "Fix face", "固定面"), "fem_load": ("하중 면", "Load face", "载荷面"),
    "wb_surf": ("곡면", "Surfaces", "曲面"), "skin": ("곡면 로프트", "Smooth loft", "曲面放样"), "g2fillet": ("G2 필렛", "G2 fillet", "G2圆角"),
    "curv": ("곡률 색", "Curvature", "曲率"), "zebra": ("제브라", "Zebra", "斑马纹"), "cont": ("이음 검사", "Continuity", "连续性"),
    "surf_clear": ("색 지우기", "Clear", "清除"), "cover_demo": ("커버 예제", "Cover sample", "外壳示例"),
    "wb_wire": ("배선", "Harness", "布线"), "wire_from": ("시작 단자", "From face", "起点"), "wire_to": ("끝 단자", "To face", "终点"),
    "wire_add": ("배선 더하기", "Add harness", "添加线束"), "wire_route": ("경로 깔기", "Route", "布线"), "wire_clear": ("선 지우기", "Clear wires", "清除线束"),
    "wire": ("배선", "Harness", "布线"),
    "wb_cam": ("가공", "Machining", "加工"), "cam_make": ("경로 만들기", "Make toolpath", "生成刀路"),
    "cam_save": ("G코드 저장", "Save G-code", "保存G代码"), "cam_clear": ("선 지우기", "Clear paths", "清除刀路"), "cam": ("가공", "Machining", "加工"),
    "fem_run": ("해석", "Solve", "求解"), "fem_clear": ("색 지우기", "Clear color", "清除颜色"), "fem": ("구조 해석", "Analysis", "结构分析"),
    "tree": ("스펙 트리", "Specification Tree", "特征树"), "prop": ("속성", "Properties", "属性"),
    "apply": ("적용(다시 만들기)", "Apply (rebuild)", "应用(重建)"),
    "file": ("파일", "File", "文件"), "edit": ("편집", "Edit", "编辑"), "view": ("보기", "View", "视图"), "lang": ("언어", "Language", "语言"),
    "new": ("새로 만들기", "New", "新建"), "open": ("열기(.hutia)", "Open (.hutia)", "打开(.hutia)"),
    "save": ("저장(.hutia)", "Save (.hutia)", "保存(.hutia)"), "export": ("내보내기(STEP·IGES·STL)", "Export (STEP/IGES/STL)", "导出(STEP/IGES/STL)"),
    "undo": ("되돌리기", "Undo", "撤销"), "redo": ("다시 하기", "Redo", "重做"),
    "front": ("정면", "Front", "前视"), "top": ("윗면", "Top", "俯视"), "side": ("옆면", "Right", "右视"), "iso": ("등각", "Iso", "等轴"),
    "fit": ("화면 맞춤", "Fit all", "全部显示"), "edges": ("모서리 보기", "Show edges", "显示边线"),
    "sel_face": ("면 고르기", "Pick face", "选面"), "sel_edge": ("모서리 고르기", "Pick edge", "选边"), "sel_vert": ("꼭짓점 고르기", "Pick vertex", "选顶点"),
    "ready": ("준비됨", "Ready", "就绪"), "units": ("단위 mm", "Units mm", "单位 mm"),
    "rect": ("사각 돌출", "Rect pad", "矩形拉伸"), "circle": ("원 돌출", "Circle pad", "圆拉伸"), "poly": ("그려서 돌출", "Draw & pad", "绘制拉伸"),
    "revolve": ("회전", "Revolve", "旋转"), "screw": ("스크류 나선", "Screw helix", "螺旋"), "hole": ("구멍", "Hole", "孔"),
    "pattern": ("구멍 패턴", "Hole pattern", "孔阵列"), "fillet": ("필렛", "Fillet", "圆角"), "shell": ("속 비우기", "Shell", "抽壳"),
    "boss": ("보스", "Boss", "凸台"), "rib": ("리브", "Rib", "筋"),
    "draft": ("빼기 구배", "Draft", "拔模"), "vshell": ("두께 다른 쉘", "Variable shell", "变厚抽壳"), "mrib": ("구배 리브", "Drafted rib", "拔模筋"),
    "mboss": ("나사 보스", "Screw boss", "螺丝柱"), "snap": ("스냅핏", "Snap fit", "卡扣"),
    "add_part": ("새 부품", "New part", "新零件"), "import_step": ("바깥 CAD 넣기", "Insert CAD file", "插入CAD文件"),
    "coax": ("같은 축", "Coaxial", "同轴"), "stack": ("맞붙이기(위에)", "Contact (on top)", "贴合(上方)"),
    "offset": ("거리", "Offset", "距离"), "interf": ("간섭 검사", "Clash check", "干涉检查"), "section": ("단면", "Section", "剖面"), "motion": ("기구 운동", "Kinematics", "运动仿真"),
    "draw_asm": ("조립도", "Assembly drawing", "装配图"), "bom": ("부품표(BOM)", "BOM (CSV)", "明细表"),
    "asm_step": ("조립 STEP", "Assembly STEP", "装配 STEP"),
    "ext_add": ("바깥 부품", "External part", "外部零件"), "ext_load": ("불러오기", "Load", "加载"), "ext_unload": ("내려놓기", "Unload", "卸载"),
    "inst_add": ("여러 개 놓기", "Instances", "阵列实例"),
    "draw_pdf": ("빠른 도면 PDF", "Quick drawing PDF", "快速工程图 PDF"), "draw_dxf": ("빠른 도면 DXF", "Quick drawing DXF", "快速工程图 DXF"),
    "drafting": ("도면 작업대", "Drafting", "工程图工作台"),
    "render_png": ("렌더 PNG", "Render PNG", "渲染 PNG"), "demo": ("예제: 착즙기 4부품", "Demo: juicer 4 parts", "示例: 榨汁机 4 零件"),
    "hide": ("숨기기/보이기", "Hide/Show", "隐藏/显示"), "delete": ("지우기", "Delete", "删除"), "suppress": ("끄기/켜기", "Deactivate/Activate", "停用/激活"),
    "sketch_new": ("새 스케치", "New sketch", "新草图"), "sketch_face": ("면 위 스케치", "Sketch on face", "面上草图"),
    "pad_sk": ("돌출", "Pad", "凸台"), "pocket": ("포켓", "Pocket", "凹槽"), "rev_sk": ("회전", "Revolve", "旋转体"),
    "sweep": ("스윕", "Sweep", "扫掠"), "loft": ("로프트", "Loft", "放样"), "lpattern": ("직선 패턴", "Linear pattern", "线性阵列"),
    "cpattern": ("원형 패턴", "Circular pattern", "圆形阵列"), "mirror": ("대칭", "Mirror", "镜像"), "datum": ("기준면", "Datum plane", "基准面"),
    "chamfer": ("모따기", "Chamfer", "倒角"), "params": ("파라미터 표", "Parameters", "参数表"),
    "seat": ("안쪽 바닥에 앉히기", "Seat inside", "坐入底部"), "wb_sheet": ("판금", "Sheet Metal", "钣金"),
    "sm_new": ("새 판금 부품", "New sheet part", "新钣金件"), "sm_flange": ("플랜지", "Flange", "折弯边"),
    "sm_flat": ("전개도", "Flat pattern", "展开图"), "sm_check": ("판금 검사", "Check", "检查"),
    "mold": ("금형 점검", "Mold check", "模具检查"), "talk": ("말로 고치기", "Edit by words", "用语言修改"),
    "material": ("재질", "Material", "材料"), "color": ("색", "Color", "颜色"), "op": ("합치는 방법", "Operation", "布尔运算"),
}
LANGS = ["ko", "en", "zh"]


class Hutia(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("Hurom", "HuTIA")
        self.lang = self.settings.value("lang", "ko")
        self.doc = M.new_doc()
        self.cur_part = 0
        self.sel_feature = None          # (부품 번호, 작업 id) 또는 (부품 번호, None)
        self.undo_stack, self.redo_stack = [], []
        self.built = []                  # 부품마다 (입체, 오류, 도구)
        self.pick_mode = "face"
        self.sel_items = []              # 3D 에서 고른 것: (부품 번호, "face"|"edge"|"vertex", 번호) — Ctrl 로 여러 개
        self.env, self.param_errs, self.mate_errs = {}, {}, {}
        self.show_edges = True
        self.path = None

        self.resize(1440, 900)
        self._build_vtk()
        self._build_docks()
        self._build_menu_and_tabs()
        self.statusBar().setStyleSheet(f"background:{GREEN_L};")
        self.cmdbar = None
        try:  # 말로 고치기 입력줄(주철민 CommandBar: 자동 완성 · 미리 보기 · 되돌리기) — 창 아래에 붙인다
            import hutia_command_ui as CU
            self.cmdbar = CU.CommandBar(self, self.doc)
            self.cmdbar.changed.connect(self._cmd_changed)
            tb2 = QToolBar("말로 고치기"); tb2.setMovable(False); tb2.addWidget(self.cmdbar)
            self.addToolBar(Qt.BottomToolBarArea, tb2)
        except ImportError:
            if self._tags():
                self.talk = QLineEdit(); self.talk.setPlaceholderText("말로 고치기 — 예: 드럼 벽 두께 4로 · 스크류 피치 +2 · 배수 구멍 8개 (Enter)")
                self.talk.setMinimumWidth(420); self.talk.returnPressed.connect(self.talk_edit)
                self.statusBar().addWidget(self.talk)
        try:
            import hutia_mold_ui as MU
            self.mold_panel = MU.MoldPanel(self, get_shape=lambda: (self.doc["parts"][self.cur_part]["name"], self.built[self.cur_part][0]))
            self.mold_panel.colorsReady.connect(self._mold_colors)
            self.mold_panel.cleared.connect(lambda: self.refresh_view())
            self.mold_panel.faceClicked.connect(lambda i: (setattr(self, "sel_items", [(self.cur_part, "face", i)]), self._redraw_selection()))  # 문제 목록 누르면 그 면 고르기(김호철 2026-12-11)
            self.dock_mold = QDockWidget("금형 점검"); self.dock_mold.setWidget(self.mold_panel)
            self.addDockWidget(Qt.RightDockWidgetArea, self.dock_mold); self.tabifyDockWidget(self.dock_prop, self.dock_mold)
            self.dock_prop.raise_()
        except ImportError:
            self.mold_panel = None
        self.fem_panel = None
        try:  # 구조 해석(박철중 FemPanel + 김호철 hutia_fem) — 오른쪽, 속성 · 금형 점검과 탭으로
            import hutia_fem_ui as FU
            import hutia_fatigue as _FAT; _FAT.install()  # 피로 수명(S-N · Goodman · Miner, 김호철 2026-12-11)
            import hutia_buckling as _BK; _BK.install()  # 좌굴(선형 고유값, 김호철 · 김일 2026-12-11)
            self.fem_panel = FU.FemPanel(self)
            self.fem_panel.colored.connect(self._fem_colors)
            self.dock_fem = QDockWidget(self.t("fem")); self.dock_fem.setWidget(self.fem_panel)
            self.addDockWidget(Qt.RightDockWidgetArea, self.dock_fem); self.tabifyDockWidget(self.dock_prop, self.dock_fem)
            self.dock_prop.raise_()
        except ImportError:
            pass
        self.cam_panel = None; self.cam_actors = []
        try:  # 가공(박철중 CamPanel + 곽두팔 hutia_cam) — 오른쪽, 속성 · 해석과 탭으로
            import hutia_cam_ui as CU
            self.cam_panel = CU.CamPanel(self)
            self.cam_panel.paths.connect(self._cam_paths)
            self.dock_cam = QDockWidget(self.t("cam")); self.dock_cam.setWidget(self.cam_panel)
            self.addDockWidget(Qt.RightDockWidgetArea, self.dock_cam); self.tabifyDockWidget(self.dock_prop, self.dock_cam)
            self.dock_prop.raise_()
        except ImportError:
            pass
        self.wire_panel = None; self.wire_actors = []
        try:  # 배선(박철중 HarnessPanel + 김호철 hutia_harness) — 오른쪽, 속성 · 해석 · 가공과 탭으로
            import hutia_harness_ui as WU
            self.wire_panel = WU.HarnessPanel(self)
            self.wire_panel.tubes.connect(self._wire_tubes)
            self.dock_wire = QDockWidget(self.t("wire")); self.dock_wire.setWidget(self.wire_panel)
            self.addDockWidget(Qt.RightDockWidgetArea, self.dock_wire); self.tabifyDockWidget(self.dock_prop, self.dock_wire)
            self.dock_prop.raise_()
        except ImportError:
            pass
        try:  # 조립 작업대(김호철 hutia_asm_ui: 부품 넣기 · 구속 · 나침반 · 간섭 빨강 · BOM) — 오른쪽 「조립」 도크, 위 「조립」 탭과 같이 바뀜
            import hutia_asm_ui as AU; self.asm_panel = AU.install(self)
        except Exception as e:
            self.asm_panel = None; print("조립 패널을 못 붙임:", e); self.statusBar().showMessage(f"조립 패널을 못 붙임: {e}")
        self.lib_panel = None
        try:  # 부품 라이브러리(주철민 LibraryPanel: 틀 목록 · 미리 보기 · 값 칸 · [넣기]) — 왼쪽, 스펙 트리와 탭으로
            import hutia_library_ui as LU
            self.lib_panel = LU.LibraryPanel(self, self.doc)
            self.lib_panel.inserting.connect(lambda _name: self.push_undo())
            self.lib_panel.inserted.connect(self._lib_inserted)
            self.dock_lib = QDockWidget("부품 라이브러리"); self.dock_lib.setWidget(self.lib_panel)
            self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_lib); self.tabifyDockWidget(self.dock_tree, self.dock_lib)
            self.dock_tree.raise_()
        except ImportError:
            pass
        self.st_units = QLabel(); self.st_xyz = QLabel("X — Y — Z —"); self.st_sel = QLabel("")
        for w in (self.st_sel, self.st_xyz, self.st_units):
            self.statusBar().addPermanentWidget(w)
        self.retranslate()
        self.rebuild_all()
        self.show_props(None)
        import hutia_partdesign_ui  # 파트 디자인 작업대 화면(주철민 2026-12-10): 단추 · 값 창 · 트리 오른쪽 단추 · 끌어 옮기기
        hutia_partdesign_ui.attach(self)
        try:  # 작업 개체 · 순서 바꾸기 트리 메뉴(주철민 hutia_inwork_ui 2026-12-11)
            import hutia_inwork_ui; hutia_inwork_ui.install(self)
        except Exception as e:
            print("작업 개체 메뉴를 못 붙임:", e)
        try:  # 멀티 패드 · 구배 필렛 패드(주철민 hutia_multipad 2026-12-11)
            import hutia_multipad; hutia_multipad.install(self)
        except Exception as e:
            print("멀티 패드를 못 붙임:", e)
        try:  # 곡면 설계 작업대(박철중 hutia_gsd_ui 2026-12-10): 채우기 · 잇기 · 늘이기 · 자르기 · 붙이기 · 줄무늬 · 곡률 색
            import hutia_gsd_ui; hutia_gsd_ui.install(self)
        except Exception as e:
            print("곡면 설계 작업대를 못 붙임:", e); self.statusBar().showMessage(f"곡면 설계 작업대를 못 붙임: {e}")
        try:  # 곡면 설계 보강(2026-12-11): 힐링 · 곡면 꿰매기(김춘배 hutia_heal) · 연결 곡선 · 축별 크기 · 구 · 원통 곡면(hutia_gsd_more4) · 평면 나선 · 삽입 → 좌표계(조태산)
            import hutia_gsd_extra_ui; hutia_gsd_extra_ui.install(self)
            import hutia_gsd_curves3; hutia_gsd_curves3.install(self)  # 3D 원 · 꺾은선 · 등매개 곡선(조태산 2026-12-11)
        except Exception as e:
            print("곡면 설계 보강을 못 붙임:", e)
        try:  # 회전 곡면(조태산 2026-12-11) — 묶기(PyInstaller)가 찾게 import 를 그대로 적는다
            import hutia_revsurf; hutia_revsurf.install(self)
        except Exception as e:
            print("회전 곡면을 못 붙임:", e)
        try:  # 감싸기(조태산 2026-12-11)
            import hutia_wrap; hutia_wrap.install(self)
        except Exception as e:
            print("감싸기를 못 붙임:", e)
        try:  # 슬롯(조태산 2026-12-11)
            import hutia_slot; hutia_slot.install(self)
        except Exception as e:
            print("슬롯을 못 붙임:", e)
        try:  # 트림 풀기 · 법칙 띄우기/쓸기/구배 · 전개(김춘배 hutia_gsd_more7 2026-12-11)
            import hutia_gsd_more7; hutia_gsd_more7.install(self)
        except Exception as e:
            print("트림 풀기 · 법칙 · 전개를 못 붙임:", e)
        try:  # 구 · 원통 곡면 · 곡면 꿰매기 · 차수 변환 단추, 파트 디자인 [곡면 봉합](김춘배 hutia_gsd_more8 2026-12-11)
            import hutia_gsd_more8; hutia_gsd_more8.install(self)
        except Exception as e:
            print("차수 변환 · 곡면 단추를 못 붙임:", e)
        try:  # 법칙 나선(가변 피치) — combine · spine 은 원본 hutia_gsd_combine 것(김춘배 hutia_gsd_more5 · 0.6)
            import hutia_gsd_more5; hutia_gsd_more5.install(self)
        except Exception as e:
            print("법칙 나선을 못 붙임:", e)
        try:  # 가변 구배 · 3D 코너 · 조립 구멍 · 용접 기호 계산(김춘배 hutia_part_more6 · 0.6) — gsd_more5 뒤
            import hutia_part_more6  # noqa: F401
        except Exception as e:
            print("부품 작업 더하기를 못 붙임:", e)
        try:  # 스케치 밑그림 사진(김춘배 hutia_sketch_underlay · 0.6)
            import hutia_sketch_underlay  # noqa: F401
        except Exception as e:
            print("스케치 밑그림을 못 붙임:", e)
        try:  # 연속성 색 지도 · 곡면 품질 보고서(김춘배 hutia_surf_quality + 서버_일출 hutia_continuity_map 1211b · 0.6)
            import hutia_surf_quality, hutia_continuity_map; hutia_surf_quality.install(self)
        except Exception as e:
            print("곡면 품질 검사를 못 붙임:", e)
        try:  # 곡면 힐링 단추(김춘배 hutia_heal_more 2026-12-11): 틈 메우기 · 같은 면 합치기 · 작은 면 치우기
            import hutia_heal_more; hutia_heal_more.install(self)
        except Exception as e:
            print("힐링 단추를 못 붙임:", e)
        try:  # 서브디비전 곡면(김춘배 hutia_subd 극한면판 2026-12-11, 곽두팔 메뉴): 곡면 설계 › 만들기 › 서브디비전 곡면
            import hutia_subd_ui; hutia_subd_ui.install(self)
        except Exception as e:
            print("서브디비전 곡면을 못 붙임:", e)
        try:  # 서브디비전 곡면(김춘배 hutia_subd 2026-12-11): 곡면 설계 작업 「서브디비전 곡면」(케이지 → 극한면, 이음 꺾임 ~0.1°)
            import hutia_subd; hutia_subd.install(self)
        except Exception as e:
            print("서브디비전 곡면을 못 붙임:", e)
        try:  # 다중 단면 제거(김춘배 hutia_rloft 2026-12-11): 파트 디자인 [로프트] 옆
            import hutia_rloft; hutia_rloft.install(self)
        except Exception as e:
            print("다중 단면 제거를 못 붙임:", e)
        try:  # 서브디비전 케이지 편집 창(김춘배 hutia_subd_cage_ui 2026-12-11): 곡면 설계 › 만들기 › 서브디비전 케이지 편집…
            import hutia_subd_cage_ui; hutia_subd_cage_ui.install(self)
        except Exception as e:
            print("케이지 편집을 못 붙임:", e)
        try:  # 힐링 ✚ 틈 · 작은 면(김춘배 2026-12-11)
            import hutia_heal_more; hutia_heal_more.install(self)
        except Exception as e:
            print("힐링 단추을 못 붙임:", e)
        try:  # 곡면 작업 정의 고치기 · 입력 바꾸기(김춘배 2026-12-11)
            import hutia_gsd_reedit; hutia_gsd_reedit.install(self)
        except Exception as e:
            print("곡면 다시 고치기을 못 붙임:", e)
        try:  # 회전 곡면 · 감싸기까지 다시 고치기(김춘배 hutia_gsd_reedit2 · 0.6)
            import hutia_gsd_reedit2; hutia_gsd_reedit2.install(self)
        except Exception as e:
            print("곡면 다시 고치기 2 를 못 붙임:", e)
        try:  # 3D 코너(조태산 hutia_corner3d 2026-12-11, 곽두팔 메뉴): 곡면 설계 › 선 › 3D 코너
            import hutia_corner3d_ui; hutia_corner3d_ui.install(self)
        except Exception as e:
            print("3D 코너를 못 붙임:", e)
        try:  # 실시간 실사 렌더링(곽두팔 hutia_render_ui 2026-12-11): 메뉴 「렌더링」 — PBR 재질 · 환경광 · 바닥 그림자 · SSAO · 톤매핑 (Ctrl+Shift+R)
            import hutia_render_ui; hutia_render_ui.install(self)
        except Exception as e:
            print("실사 렌더링을 못 붙임:", e)
        try:  # 실시간 협업(곽두팔 hutia_live_ui 2026-12-11): 공유 공간 폴더로 여럿이 동시에 — 들어온 사람 · 부품 잠금 · 올리기/받기 · 코멘트
            import hutia_live_ui; hutia_live_ui.install(self)
        except Exception as e:
            print("실시간 협업을 못 붙임:", e)
        try:  # 지식설계 작업대(곽두팔 hutia_knowledge_ui 2026-12-10): 설계표 · 규칙 검사 · 측정 — 오른쪽 「지식설계」 도크
            import hutia_knowledge_ui; hutia_knowledge_ui.install(self)
        except Exception as e:
            print("지식설계 작업대를 못 붙임:", e)
        try:  # 카티아식 화면(곽두팔 hutia_catia_ui 2026-12-11): 파트 보강 2 단추 · 삽입 메뉴 · 도구 → 옵션 · 시작 메뉴 · 마우스 방식
            import hutia_pd_more, hutia_catia_ui; hutia_catia_ui.install(self)
        except Exception as e:
            print("카티아식 화면을 못 붙임:", e)
        try:  # 배율 · 비례 · 수축 보정(박철중 2026-12-11)
            import hutia_affinity; hutia_affinity.install(self)
        except Exception as e:
            print("배율 · 비례을 못 붙임:", e)
        try:  # remesh 모서리 살리기, 기본 꺼짐 sharp=True(박철중 2026-12-11)
            import hutia_remesh_sharp; hutia_remesh_sharp.install()
        except Exception as e:
            print("remesh 모서리을 못 붙임:", e)
        try:  # 곽두팔 4개 기능 화면(김호철 hutia_more_ui 2026-12-11): 판금 보강 단추 · DXF · 원액기 점검 · 용어집 툴팁 — 겉옷보다 먼저(05 v2 묶음)
            import hutia_more_ui; hutia_more_ui.install(self)
        except Exception as e:
            print("추가 기능 화면을 못 붙임:", e)
        try:  # 판금 3차 단추 · 평면 조인트 화면(김일 2026-12-11)
            import hutia_sm_kin_ui; hutia_sm_kin_ui.install(self)
        except Exception as e:
            print("판금 3차 · 평면 조인트를 못 붙임:", e)
        try:  # STEP 들이기 보강(조태산 hutia_step_cache 2026-12-11, 곽두팔 연결): 두 번째 열기 캐시 · 잘린 STEP 살리기 · 고체 없는 부품 표시
            import hutia_step_cache; hutia_step_cache.install(self)
        except Exception as e:
            print("STEP 캐시를 못 붙임:", e)
        try:  # 안전 읽기(주철민 hutia_safe_load 2026-12-11): 캐시 pickle 기본 자료형만 · 공유 폴더 옆 캐시 안 읽기 · 틀 식 safe_eval
            import hutia_safe_load; hutia_safe_load.install(self)
        except Exception as e:
            print("안전 읽기를 못 붙임:", e)
        try:  # 큰 조립 빨리 열기(박철중 hutia_dispcache 2026-12-11, 곽두팔 가전 대기열 ②): 화면 삼각형 캐시 · 복사 없는 자리 놓기
            import hutia_dispcache, hutia_model as _HM; hutia_dispcache.install(self); hutia_dispcache.install_placed(_HM)
        except Exception as e:
            print("화면 캐시를 못 붙임:", e)
        try:  # 큰 조립 가볍게: 곡면만 부품 안 읽기 · 보기 › 껍질 부품 보이기(박철중 hutia_asm_lite 2026-12-11)
            import hutia_asm_lite; hutia_asm_lite.install(self)
        except Exception as e:
            print("조립 가볍게를 못 붙임:", e)
        try:  # 함께 고정 · 유연 하위 조립(박철중 hutia_asm_flex 2026-12-11)
            import hutia_asm_flex; hutia_asm_flex.install(self)
        except Exception as e:
            print("함께 고정 · 유연 하위 조립을 못 붙임:", e)
        try:  # 조립 단면 더: 고른 면 · 두께 · 저장 · DXF(박철중 hutia_asm_section 2026-12-11)
            import hutia_asm_section; hutia_asm_section.install(self)
        except Exception as e:
            print("조립 단면 더를 못 붙임:", e)
        try:  # 금형 베이스 · 밀핀(주철민 hutia_moldbase 2026-12-11) — mold_panel 뒤
            import hutia_moldbase; hutia_moldbase.install(self)
        except Exception as e:
            print("금형 베이스를 못 붙임:", e)
        try:  # 메시 모델 → 라이브러리 틀 · 피처 meshmodel · attach(박철중 hutia_mesh_template 2026-12-11)
            import hutia_mesh_template; hutia_mesh_template.install(self)
        except Exception as e:
            print("메시 틀을 못 붙임:", e)
        try:  # 카티아 V5식 겉옷(고동일 설계 00·05 → hutia_catia_shell, 김호철 연결 2026-12-11): 오른쪽 2열 단추줄 · 트리 겹침 · 나침반 · 보기줄 · 명령칸
            import hutia_catia_shell; hutia_catia_shell.install(self)
        except Exception as e:
            print("카티아식 겉옷을 못 붙임:", e)
        try:  # 스킨 4종(곽두팔 hutia_skin 2026-12-11): 카티아 V5 · 입체 광택 · 어두운 화면 · 옛 휴티아 — 옵션 「스킨」
            import hutia_skin; hutia_skin.install(self)
        except Exception as e:
            print("스킨을 못 붙임:", e)
        try:  # 도크 탭 이름 · 패널 · 오른쪽 단추줄 잘림 막기(트람프 hutia_dock_fit · 0.6) — 박철중 tabfix · dock_scroll 대신
            import hutia_dock_fit; hutia_dock_fit.install(self)
            def _fit_screen(w=self):  # 첫 화면에서 창이 화면보다 크게 뜨면(0.5 에서 2,076px) 화면 안으로 줄임 — 아래 AI 입력줄이 보이게(룰라 0.5.1)
                g = w.screen().availableGeometry()
                if w.frameGeometry().height() > g.height() or w.frameGeometry().width() > g.width():
                    w.resize(min(w.width(), g.width() - 40), min(w.height(), g.height() - 60))
                    w.move(g.x() + max(0, (g.width() - w.frameGeometry().width()) // 2), g.y())
            for _ms in (0, 1500):
                QTimer.singleShot(_ms, _fit_screen)
        except Exception as e:
            print("도크 맞추기를 못 붙임:", e)
        try:  # 거리 분석 색 띠(이명박근혜 hutia_distance_band · 0.6)
            import hutia_distance_band_ui as DBU; DBU.install(self)
        except Exception as e:
            print("거리 분석을 못 붙임:", e)
        try:  # 설계 규정 검사(김호철 hutia_design_rules_ui 2026-12-11, 곽두팔 msg_69099ac0): 도구 › 설계 규정 검사 · 출도 전 자동 검사
            import hutia_design_rules_ui; hutia_design_rules_ui.install(self)
            import hutia_design_rules_fix as _DRF; _DRF.install()  # 곡면 구배 · 빼기 방향(언더컷) · 두께 넓이 가운데값(김호철 2026-12-11)
        except Exception as e:
            print("설계 규정 검사를 못 붙임:", e)
        try:  # 블렌더식 사실 렌더 · 턴테이블 · 분해 영상(김호철 hutia_blender 2026-12-11, 준보 msg_a4510e5c) — 렌더 작업대 단추
            import hutia_blender; hutia_blender.install(self)
        except Exception as e:
            print("블렌더식 렌더를 못 붙임:", e)
        try:  # 구배 분석 도크(주철민 hutia_draft_check_ui 2026-12-11): 빼기 방향 · 최소 구배 · 색 지도 · 언더컷
            import hutia_draft_check_ui; hutia_draft_check_ui.install(self)
        except Exception as e:
            print("구배 분석을 못 붙임:", e)
        try:  # 반사선 구배 · 솔리드 콤바인 단추(주철민 계산, 곽두팔 연결 2026-12-11) — 단축키보다 먼저
            import hutia_reflect_combine_ui; hutia_reflect_combine_ui.install(self)
        except Exception as e:
            print("반사선 · 콤바인 단추를 못 붙임:", e)
        try:  # 단축키 190개 · 카티아식 기본 키 · 단축키 목록(조태산 hutia_shortcuts 2026-12-11) — 단추를 모두 모아야 해서 맨 마지막
            import hutia_shortcuts; hutia_shortcuts.install(self)
        except Exception as e:
            print("단축키를 못 붙임:", e)

    def t(self, k):
        return TR.get(k, (k, k, k))[LANGS.index(self.lang)]

    # ───────── 3D 화면 ─────────
    def _build_vtk(self):
        self.vtkw = QVTKRenderWindowInteractor(self)
        self.setCentralWidget(self.vtkw)
        self.ren = vtk.vtkRenderer()
        self.ren.SetBackground(0.86, 0.90, 0.93); self.ren.SetBackground2(1, 1, 1); self.ren.GradientBackgroundOn()
        self.rw = self.vtkw.GetRenderWindow(); self.rw.AddRenderer(self.ren); self.rw.SetMultiSamples(4)
        self.iren = self.rw.GetInteractor()
        self.iren.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        # 왼쪽 아래 축 표시(카티아의 나침반 대신)
        axes = vtk.vtkAxesActor()
        self.marker = vtk.vtkOrientationMarkerWidget(); self.marker.SetOrientationMarker(axes)
        self.marker.SetInteractor(self.iren); self.marker.SetViewport(0, 0, 0.12, 0.18); self.marker.EnabledOn(); self.marker.InteractiveOff()
        self.picker = vtk.vtkCellPicker(); self.picker.SetTolerance(0.004)
        self._press = None
        # 누르기 · 놓기는 Qt 쪽에서 받는다 — VTK 관찰자로 받으면 놓기(Release)가 축 표시 위젯 등에 먹혀 고르기가 안 되는 일이 있었다(0.4)
        self.vtkw.installEventFilter(self)
        self.iren.AddObserver("MouseMoveEvent", self._on_move, 1.0)
        self.actors, self.hl_actors = [], []
        self.pick_index = {}   # vtkActor -> (부품, 종류, 목록)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is self.vtkw and ev.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) and ev.button() == Qt.LeftButton:
            p = ev.position()
            if ev.type() == QEvent.MouseButtonPress:
                self._press = (p.x(), p.y())
            elif self._press and abs(p.x() - self._press[0]) + abs(p.y() - self._press[1]) < 4:  # 끌지 않고 누른 것만 고르기
                r = self.vtkw.devicePixelRatioF()
                QTimer.singleShot(0, lambda x=int(round(p.x() * r)), y=int(round((self.vtkw.height() - p.y() - 1) * r)),
                                  add=bool(ev.modifiers() & Qt.ControlModifier): self.pick(x, y, add=add))
                self._press = None
        return False

    def _on_move(self, obj, ev):
        x, y = obj.GetEventPosition()
        if self.picker.Pick(x, y, 0, self.ren):
            p = self.picker.GetPickPosition()
            self.st_xyz.setText(f"X {p[0]:.2f}  Y {p[1]:.2f}  Z {p[2]:.2f}")

    def _poly_faces(self, solid):
        """면마다 삼각형을 만들고 cell 에 면 번호를 붙인다(고르기용)."""
        pts, polys, fid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray()
        fid.SetName("face")
        faces = solid.val().Faces()
        for i, f in enumerate(faces):
            vs, ts = f.tessellate(0.05, 0.2)
            base = pts.GetNumberOfPoints()
            for v in vs:
                pts.InsertNextPoint(v.x, v.y, v.z)
            for a, b, c in ts:
                polys.InsertNextCell(3); polys.InsertCellPoint(base + a); polys.InsertCellPoint(base + b); polys.InsertCellPoint(base + c)
                fid.InsertNextValue(i)
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys); pd.GetCellData().AddArray(fid)
        n = vtk.vtkPolyDataNormals(); n.SetInputData(pd); n.SplittingOff(); n.ConsistencyOn(); n.Update()
        return n.GetOutput(), faces

    def _poly_edges(self, solid):
        pts, lines, eid = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkIntArray()
        edges = solid.val().Edges()
        for i, e in enumerate(edges):
            n = 1 if e.geomType() == "LINE" else 24
            ids = []
            for k in range(n + 1):
                p = e.positionAt(k / n); ids.append(pts.InsertNextPoint(p.x, p.y, p.z))
            lines.InsertNextCell(len(ids))
            for q in ids:
                lines.InsertCellPoint(q)
            eid.InsertNextValue(i)
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
        return pd, edges

    def _poly_verts(self, solid):
        pts, verts = vtk.vtkPoints(), vtk.vtkCellArray()
        vs = solid.val().Vertices()
        for v in vs:
            verts.InsertNextCell(1); verts.InsertCellPoint(pts.InsertNextPoint(v.X, v.Y, v.Z))
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetVerts(verts)
        return pd, vs

    def _actor(self, pd, color, opacity=1.0, line=False, point=False):
        m = vtk.vtkPolyDataMapper(); m.SetInputData(pd); m.ScalarVisibilityOff()
        if not line and not point:
            m.SetResolveCoincidentTopologyToPolygonOffset()
        a = vtk.vtkActor(); a.SetMapper(m)
        pr = a.GetProperty(); pr.SetColor(*color); pr.SetOpacity(opacity)
        if line:
            pr.SetLineWidth(1.4); pr.LightingOff()
        elif point:
            pr.SetPointSize(7); pr.RenderPointsAsSpheresOn()
        else:
            pr.SetInterpolationToPhong(); pr.SetSpecular(0.35); pr.SetSpecularPower(40); pr.SetAmbient(0.25); pr.SetDiffuse(0.8)
        return a

    def _big(self):
        """큰 조립 모드: 인스턴스 · 바깥 부품이 있거나 부품이 50개 넘을 때(hutia_bigasm 이 그린다)."""
        d = self.doc
        return bool(d.get("instances")) or len(d["parts"]) > 50 or any(p.get("external") for p in d["parts"])

    def refresh_view(self, reset=False):
        for a in self.actors:
            self.ren.RemoveActor(a)
        self.actors, self.pick_index = [], {}
        self._clear_highlight()
        if self._big():
            import hutia_bigasm as B
            if not hasattr(self, "bigdisp"):
                self.bigdisp = B.Display()
            self.big_stats = self.bigdisp.draw(self)
            self._draw_sketches()
            if reset:
                self.view_iso()
            self.rw.Render()
            return
        for pi, part in enumerate(self.doc["parts"]):
            solid = self.built[pi][0] if pi < len(self.built) else None
            if solid is None or part.get("hidden"):
                continue
            s = M.placed(part, solid)
            col = part.get("color") or E.PRESETS.get(part.get("material"), E.PRESETS["스테인리스"])[0]
            pd, faces = self._poly_faces(s)
            fa = self._actor(pd, col, 0.35 if part.get("material", "").startswith("투명") else 1.0)
            self.ren.AddActor(fa); self.actors.append(fa); self.pick_index[fa] = (pi, "face", faces, pd)
            if self.show_edges:
                ed, edges = self._poly_edges(s)
                ea = self._actor(ed, (0.12, 0.16, 0.2), line=True)
                self.ren.AddActor(ea); self.actors.append(ea); self.pick_index[ea] = (pi, "edge", edges, ed)
            if self.pick_mode == "vertex":
                vd, vs = self._poly_verts(s)
                va = self._actor(vd, (0.1, 0.1, 0.1), point=True)
                self.ren.AddActor(va); self.actors.append(va); self.pick_index[va] = (pi, "vertex", vs, vd)
        self._draw_sketches()
        if reset:
            self.view_iso()
        self.rw.Render()

    def _draw_sketches(self):
        """스케치 선을 3D 에 파랗게. 입체를 만드는 데 쓴 스케치는 숨기고, 트리에서 고르면 보인다(카티아처럼)."""
        for pi, part in enumerate(self.doc["parts"]):
            ctx = part.get("_ctx") or {}
            if part.get("hidden"):
                continue
            pl = part["placement"]; RM = M.rot_matrix(pl)   # 세 축 돌림(rx · ry 없으면 Z 둘레만)
            for fid, (sk, plane) in ctx.get("sketches", {}).items():
                f = self._feat(pi, fid)
                used = any(fid in (g["params"].get("sketch"), g["params"].get("profile"), g["params"].get("path"))
                           or fid in (g["params"].get("sections") or []) for g in part["features"])
                if f is None or f.get("suppressed") or (used and self.sel_feature != (pi, fid)):
                    continue
                pts, lines = vtk.vtkPoints(), vtk.vtkCellArray()
                for c in sk.curves():
                    if c[0] == "line":
                        seq = [c[1], c[2]]
                    elif c[0] == "arc":
                        a0 = math.atan2(c[2][1] - c[1][1], c[2][0] - c[1][0]); a1 = math.atan2(c[3][1] - c[1][1], c[3][0] - c[1][0])
                        a1 += 2 * math.pi if a1 <= a0 else 0
                        seq = [(c[1][0] + c[4] * math.cos(a0 + (a1 - a0) * k / 24), c[1][1] + c[4] * math.sin(a0 + (a1 - a0) * k / 24)) for k in range(25)]
                    else:
                        seq = [(c[1][0] + c[2] * math.cos(2 * math.pi * k / 48), c[1][1] + c[2] * math.sin(2 * math.pi * k / 48)) for k in range(49)]
                    ids = []
                    for q in seq:
                        w = plane.toWorldCoords(q)
                        r = M.mat_vec(RM, (w.x, w.y, w.z)); ids.append(pts.InsertNextPoint(r[0] + pl["x"], r[1] + pl["y"], r[2] + pl["z"]))
                    lines.InsertNextCell(len(ids))
                    for q in ids:
                        lines.InsertCellPoint(q)
                pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
                a = self._actor(pd, (0.1, 0.35, 0.9), line=True); a.GetProperty().SetLineWidth(2.2)
                self.ren.AddActor(a); self.actors.append(a)

    def _clear_highlight(self):
        for a in self.hl_actors:
            self.ren.RemoveActor(a)
        self.hl_actors = []

    def _highlight_shape(self, shape, kind="face", add=False):
        """고른 면 · 모서리 · 꼭짓점 · 작업 도구 입체를 주황색으로 강조(add=True 면 앞 강조를 남김)."""
        if not add:
            self._clear_highlight()
        orange = (1.0, 0.55, 0.0)
        if kind == "solid":
            pd, _ = self._poly_faces(shape)
            hl = self._actor(pd, orange, 0.45)
        elif kind == "face":
            vs, ts = shape.tessellate(0.05, 0.2)
            pts, polys = vtk.vtkPoints(), vtk.vtkCellArray()
            for v in vs:
                pts.InsertNextPoint(v.x, v.y, v.z)
            for a, b, c in ts:
                polys.InsertNextCell(3); polys.InsertCellPoint(a); polys.InsertCellPoint(b); polys.InsertCellPoint(c)
            pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(polys)
            hl = self._actor(pd, orange)
            hl.GetMapper().SetRelativeCoincidentTopologyPolygonOffsetParameters(-2, -2)
        elif kind == "edge":
            pd, _ = self._poly_edges(cq.Workplane(obj=shape))
            hl = self._actor(pd, orange, line=True); hl.GetProperty().SetLineWidth(4)
        else:
            pts, verts = vtk.vtkPoints(), vtk.vtkCellArray()
            verts.InsertNextCell(1); verts.InsertCellPoint(pts.InsertNextPoint(shape.X, shape.Y, shape.Z))
            pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetVerts(verts)
            hl = self._actor(pd, orange, point=True); hl.GetProperty().SetPointSize(12)
        self.hl_actors.append(hl); self.ren.AddActor(hl); self.rw.Render()

    def pick(self, x, y, add=False):
        self.picker.InitializePickList()
        want = {"face": "face", "edge": "edge", "vertex": "vertex"}[self.pick_mode]
        for a, info in self.pick_index.items():
            if info[1] == want:
                self.picker.AddPickList(a)
        self.picker.PickFromListOn()
        if not self.picker.Pick(x, y, 0, self.ren):
            if not add:
                self._clear_highlight(); self.sel_items = []; self.st_sel.setText(""); self.rw.Render()
            return
        a = self.picker.GetActor(); info = self.pick_index.get(a)
        if not info:
            return
        pi, kind, items, pd = info
        cid = self.picker.GetCellId()
        if not add or (self.sel_items and self.sel_items[0][0] != pi):
            self.sel_items = []
        idx_ = pd.GetCellData().GetArray("face").GetValue(cid) if kind == "face" else cid
        if (pi, kind, idx_) in self.sel_items:  # 다시 누르면 빼기
            self.sel_items.remove((pi, kind, idx_)); self._redraw_selection(); return
        self.sel_items.append((pi, kind, idx_))
        add = add and len(self.sel_items) > 1
        if kind == "face":
            idx = pd.GetCellData().GetArray("face").GetValue(cid)
            f = items[idx]
            self._highlight_shape(f, "face", add)
            self.st_sel.setText(f"{self.doc['parts'][pi]['name']} · 면 {idx + 1} ({f.geomType()}) · 넓이 {f.Area():.1f} mm²")
        elif kind == "edge":
            e = items[cid]
            self._highlight_shape(e, "edge", add)
            n = sum(1 for q in self.sel_items if q[1] == "edge")
            self.st_sel.setText(f"{self.doc['parts'][pi]['name']} · 모서리 {cid + 1} ({e.geomType()}) · 길이 {e.Length():.2f} mm"
                                + (f" · 고른 모서리 {n}개(Ctrl+누르기로 더하기)" if n > 1 else ""))
        else:
            v = items[cid]
            self._highlight_shape(v, "vertex", add)
            self.st_sel.setText(f"{self.doc['parts'][pi]['name']} · 꼭짓점 ({v.X:.2f}, {v.Y:.2f}, {v.Z:.2f})")
        self.cur_part = pi
        if getattr(self, "_plane_wait", False) and kind == "face":
            QTimer.singleShot(0, self._plane_picked)  # 카티아: [Sketch] 뒤에 고른 면으로 바로 스케처

    def _redraw_selection(self):
        self._clear_highlight()
        for k, (pi, kind, idx) in enumerate(self.sel_items):
            s = M.placed(self.doc["parts"][pi], self.built[pi][0]).val()
            shape = {"face": s.Faces, "edge": s.Edges, "vertex": s.Vertices}[kind]()[idx]
            self._highlight_shape(shape, kind, add=k > 0)
        self.rw.Render()

    def _mold_colors(self, rgb):
        """금형 패널이 준 면 색(구배 지도)을 지금 부품의 면 actor 에 칠한다."""
        import hutia_mold_ui as MU
        for a, info in self.pick_index.items():
            if info[0] == self.cur_part and info[1] == "face":
                MU.color_actor(a, rgb)
        self.rw.Render()

    # ───────── 큰 조립(0.6) ─────────
    def ext_add(self, path=None):
        """바깥 .hutia 부품을 「안 불러온」 채로 넣는다(상자만 보임)."""
        import hutia_bigasm as B
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "바깥 부품", "", "휴티아 (*.hutia)")
        if not path:
            return
        self.push_undo(); p = B.add_external(self.doc, path); self.rebuild_all()
        self.statusBar().showMessage(f"바깥 부품 「{p['name']}」 — 상자로만 보입니다. 고르고 [불러오기]를 누르면 모양을 읽습니다.")

    def _ext_targets(self):
        """트리에서 고른 부품이 바깥 부품이면 그것, 아니면 모든 바깥 부품."""
        ps = self.doc["parts"]
        it = self.tree.currentItem()
        d = it.data(0, Qt.UserRole) if it is not None else None
        if d and d[0] == "part" and 0 <= d[1] < len(ps) and ps[d[1]].get("external"):
            return [ps[d[1]]]
        return [p for p in ps if p.get("external")]

    def ext_load(self, parts=None):
        import hutia_bigasm as B
        parts = parts or [p for p in self._ext_targets() if not p["external"].get("loaded")]
        t = __import__("time").time()
        for p in parts:
            B.load_external(p)
        self.rebuild_all()
        c = B.counts(self.doc)
        self.statusBar().showMessage(f"불러옴 {len(parts)}개({__import__('time').time() - t:.1f}초) — 바깥 부품 불러옴 {c['ext_loaded']} · 대기 {c['ext_waiting']}")

    def ext_unload(self):
        import hutia_bigasm as B
        for p in self._ext_targets():
            if p["external"].get("loaded"):
                B.unload_external(p)
        self.rebuild_all()

    def inst_add(self):
        """지금 부품을 격자로 여러 개 놓기(인스턴스 — 모양은 한 번만 만들고 화면 그림을 같이 씀)."""
        import hutia_bigasm as B
        part = self.doc["parts"][self.cur_part]
        txt, ok = QInputDialog.getText(self, "여러 개 놓기", f"「{part['name']}」 을 가로 × 세로 × 높이 개수, 간격 mm (예: 10 10 1 40)", text="10 10 1 40")
        if not ok:
            return
        try:
            nx, ny, nz, st = [float(x) for x in txt.split()]
        except ValueError:
            QMessageBox.warning(self, "휴티아", "숫자 네 개를 띄어 쓰세요(예: 10 10 1 40)"); return
        if nx * ny * nz > 20000:
            QMessageBox.warning(self, "휴티아", "한 번에 2만 개까지 놓을 수 있습니다."); return
        self.push_undo(); B.grid_instances(self.doc, part["name"], int(nx), int(ny), int(nz), (st, st, st)); self.rebuild_all(reset=True)
        s = getattr(self, "big_stats", {})
        self.statusBar().showMessage(f"놓인 수 {s.get('placed')} · 가볍게 {'켜짐' if s.get('light') else '꺼짐'} · 그린 시간 {s.get('time_s')}초")

    # ───────── 곡면(0.6) ─────────
    def add_g2fillet(self):
        """곡률 연속 필렛: 3D 에서 고른 모서리(Ctrl 로 여러 개)에. 보통 필렛과 달리 모든 모서리에 한꺼번에 걸지는 않는다."""
        pi = self.cur_part; part = self.doc["parts"][pi]
        ids = [q[2] for q in self.sel_items if q[1] == "edge" and q[0] == pi]
        if self.built[pi][0] is None or not ids:
            QMessageBox.information(self, "휴티아", "[모서리 고르기] 후 3D 에서 모서리를 고르고 다시 누르세요(Ctrl 로 여러 개)."); return
        self.push_undo()
        self._after_add(M.new_feature(part, "g2fillet", edges=[M.edge_ref(self.built[pi][0], i) for i in ids]))

    def load_cover(self):
        self.push_undo()
        import juicer_cover as JC
        self.doc = JC.cover_doc(); self.cur_part = 0; self.path = None
        self.rebuild_all(reset=True)

    def _surf(self, what):
        import hutia_surface_ui as SU
        pi = self.cur_part
        if self.built[pi][0] is None:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.refresh_view()
            if what == "curv":
                r = SU.curvature_colors(self, pi)
                lo, hi, lim = r.get(pi, (0, 0, 0))
                self.statusBar().showMessage(f"곡률 색(평균 곡률): 빨강 볼록 · 파랑 오목 · 흰 평평 — 범위 {lo:.4f} ~ {hi:.4f} 1/mm, 색 끝 ±{lim:.4f}")
            elif what == "zebra":
                SU.zebra_colors(self, pi)
                self.statusBar().showMessage("제브라: 줄이 끊기면 틈, 꺾이면 접선이 안 맞음(G0), 굵기가 갑자기 바뀌면 곡률이 안 이어짐(G1) — 화면을 돌린 뒤 다시 누르세요")
            else:
                rows = SU.continuity_rows(self, pi)
                SU.draw_continuity(self, pi, rows)
                self.last_cont = SU.ContinuityDialog(self, pi, rows)
                c = self.last_cont.counts
                self.statusBar().showMessage(f"이음 검사: G2 {c['G2']} · G1 {c['G1']} · 꺾임 {c['꺾임(G0)']} · 틈 {c['틈']}")
                if not getattr(self, "testing", False):
                    self.last_cont.show()
        finally:
            QApplication.restoreOverrideCursor()

    # ───────── 구조 해석 ─────────
    def _fem(self, what):
        if self.fem_panel is None:
            QMessageBox.information(self, "휴티아", "구조 해석이 이 판에 들어 있지 않습니다."); return
        self.dock_fem.show(); self.dock_fem.raise_()
        getattr(self.fem_panel, what)()

    def _camui(self, what):
        if self.cam_panel is None:
            QMessageBox.information(self, "휴티아", "가공이 이 판에 들어 있지 않습니다."); return
        self.dock_cam.show(); self.dock_cam.raise_()
        if what == "clear":
            self._cam_paths(self.cur_part, None)
        else:
            getattr(self.cam_panel, what)()

    def _cam_paths(self, pi, ops):
        """가공 경로(부품 좌표)를 놓인 자리로 옮겨 3D 에 그린다 — 자르는 길 주황, 드릴 구멍은 세로 자홍 선. ops=None 이면 지운다."""
        for a in self.cam_actors:
            self.ren.RemoveActor(a)
        self.cam_actors = []
        if ops:
            pl = self.doc["parts"][pi]["placement"]; RM = M.rot_matrix(pl)
            put = lambda x, y, z: tuple(a + b for a, b in zip(M.mat_vec(RM, (x, y, z)), (pl["x"], pl["y"], pl["z"])))
            for col, segs in (((1.0, 0.45, 0.0), [ps for op in ops for ps in op.get("passes", [])]),
                              ((0.85, 0.0, 0.75), [[(h["x"], h["y"], h["z_top"] + 3), (h["x"], h["y"], h["z_bottom"])] for op in ops for h in op.get("holes", [])])):
                if not segs:
                    continue
                pts, lines = vtk.vtkPoints(), vtk.vtkCellArray()
                for ps in segs:
                    lines.InsertNextCell(len(ps))
                    for q in ps:
                        lines.InsertCellPoint(pts.InsertNextPoint(*put(*q)))
                pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetLines(lines)
                a = self._actor(pd, col, line=True); a.GetProperty().SetLineWidth(1.6 if col[0] == 1.0 else 3.0)
                self.ren.AddActor(a); self.cam_actors.append(a)
        self.rw.Render()

    def _wireui(self, what):
        if self.wire_panel is None:
            QMessageBox.information(self, "휴티아", "배선이 이 판에 들어 있지 않습니다."); return
        self.dock_wire.show(); self.dock_wire.raise_()
        if what == "clear":
            self._wire_tubes([])
        elif what in ("from", "to"):
            self.wire_panel.set_end(what)
        else:
            getattr(self.wire_panel, what)()

    def _wire_tubes(self, items):
        """배선 입체(세계 좌표)를 3D 에 — 통과는 주황 · 문제 있으면 빨강. 빈 목록이면 지운다."""
        for a in self.wire_actors:
            self.ren.RemoveActor(a)
        self.wire_actors = []
        for _name, t, ok in items:
            pd, _faces = self._poly_faces(t)
            a = self._actor(pd, (0.95, 0.55, 0.1) if ok else (0.9, 0.1, 0.1))
            self.ren.AddActor(a); self.wire_actors.append(a)
        self.rw.Render()

    def _tab_changed(self, i):
        if self.wb_keys[i] == "wb_wire" and getattr(self, "wire_panel", None) is not None:
            self.dock_wire.show(); self.dock_wire.raise_(); self.set_pick("face"); self.wire_panel.sync()
            self.statusBar().showMessage("배선: 3D 에서 면을 골라 [시작 단자] · [끝 단자] → [배선 더하기] → [경로 깔기]")
        if self.wb_keys[i] == "wb_cam" and getattr(self, "cam_panel", None) is not None:
            self.dock_cam.show(); self.dock_cam.raise_(); self.cam_panel.sync()
            self.statusBar().showMessage("가공: 공구 지름 · 깊이 · 간격을 넣고 [경로 만들기] → [G코드 저장]")
        if self.wb_keys[i] == "wb_fem" and getattr(self, "fem_panel", None) is not None:
            self.dock_fem.show(); self.dock_fem.raise_(); self.set_pick("face"); self.fem_panel.sync()
            self.statusBar().showMessage("구조 해석: 3D 에서 면을 고르고 [고정 면] · [하중 면] → [해석]")

    def _fem_colors(self, pi, data):
        """해석 응력(요소 중심 von Mises)을 그 부품 면 actor 꼭짓점에 jet 색으로 칠한다. data=None 이면 원래 색."""
        import hutia_fem_ui as FU
        from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
        import numpy as np
        for a, info in self.pick_index.items():
            if info[0] != pi or info[1] != "face":
                continue
            m = a.GetMapper(); pd = info[3]
            if data is None:
                self.refresh_view(); return
            pts = vtk_to_numpy(pd.GetPoints().GetData()).astype(float)
            pl = self.doc["parts"][pi]["placement"]  # 화면은 놓인 자리, 해석은 부품 자리 — 되돌려 맞춘다
            pts = pts - [pl["x"], pl["y"], pl["z"]]
            if M.turned(pl):   # 되돌림 = 돌림 행렬의 전치
                pts = pts @ np.array(M.rot_matrix(pl))
            rgb = FU.stress_rgb(pts, data["ecen"], data["vm"], data["vmax"])
            arr = numpy_to_vtk(rgb, deep=True); arr.SetName("fem_rgb")
            pd.GetPointData().AddArray(arr)
            m.SetScalarModeToUsePointFieldData(); m.SelectColorArray("fem_rgb"); m.SetColorModeToDirectScalars(); m.ScalarVisibilityOn()
            m.Modified(); a.GetProperty().SetOpacity(1.0)  # 투명 재질도 색이 보이게
        self.rw.Render()

    def _cam(self, pos, up):
        c = self.ren.GetActiveCamera()
        c.SetFocalPoint(0, 0, 0); c.SetPosition(*pos); c.SetViewUp(*up)
        self.ren.ResetCamera(); self.rw.Render()

    def view_front(self): self._cam((0, -1, 0), (0, 0, 1))
    def view_top(self): self._cam((0, 0, 1), (0, 1, 0))
    def view_side(self): self._cam((1, 0, 0), (0, 0, 1))
    def view_iso(self): self._cam((1, -1, 0.8), (0, 0, 1))
    def view_fit(self): self.ren.ResetCamera(); self.rw.Render()

    def set_pick(self, mode):
        self.pick_mode = mode
        self.refresh_view()

    # ───────── 왼쪽 트리 · 오른쪽 속성 ─────────
    def _build_docks(self):
        self.tree = QTreeWidget(); self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(self.on_tree_click)
        self.tree.itemDoubleClicked.connect(self.on_tree_double)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_tree_menu)
        self.dock_tree = QDockWidget(); self.dock_tree.setWidget(self.tree)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_tree)

        self.prop_w = QWidget(); self.prop_lay = QVBoxLayout(self.prop_w)
        self.prop_form_holder = QWidget(); self.prop_lay.addWidget(self.prop_form_holder); self.prop_lay.addStretch()
        self.dock_prop = QDockWidget(); self.dock_prop.setWidget(self.prop_w)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_prop)
        self.resizeDocks([self.dock_tree, self.dock_prop], [260, 280], Qt.Horizontal)

    def fill_tree(self):
        self.tree.clear()
        root = QTreeWidgetItem([("조립" if len(self.doc["parts"]) > 1 else "제품") + (f" — {os.path.basename(self.path)}" if self.path else "")])
        root.setData(0, Qt.UserRole, ("doc", None, None))
        self.tree.addTopLevelItem(root)
        for pi, part in enumerate(self.doc["parts"]):
            errs = self.built[pi][1] if pi < len(self.built) else {}
            pit = QTreeWidgetItem([("◌ " if part.get("hidden") else "") + part["name"] + ("  [판금]" if part.get("sheet") else "") + ("  [참고 · BOM 뺌]" if part.get("reference") else "")])
            if "sheet" in errs:
                pit.setForeground(0, QColor("#c62828")); pit.setToolTip(0, errs["sheet"])
            pit.setData(0, Qt.UserRole, ("part", pi, None))
            f = pit.font(0); f.setBold(True); pit.setFont(0, f)
            root.addChild(pit)
            for feat in part["features"]:
                txt = feat["name"]
                if feat["type"] == "sketch":
                    pl = feat["params"].get("plane")
                    txt += "  (" + ("면 위" if isinstance(pl, dict) else M.PLANE_NAMES.get(pl, self._feat(pi, pl)["name"] if self._feat(pi, pl) else str(pl))) + ")"
                if M.FEATURES[feat["type"]][2] and feat is not part["features"][0]:
                    txt += f"  [{M.OP_NAMES.get(feat.get('op', 'union'))}]"
                tag = (feat.get("tag") or {}).get("key")
                if tag and tag not in feat["name"]:
                    txt += f"  «{tag}»"
                if feat.get("suppressed"):
                    txt = "⊘ " + txt
                it = QTreeWidgetItem([txt])
                it.setData(0, Qt.UserRole, ("feat", pi, feat["id"]))
                if feat["id"] in errs:
                    it.setForeground(0, QColor("#c62828")); it.setToolTip(0, "오류: " + errs[feat["id"]])
                elif feat.get("suppressed"):
                    it.setForeground(0, QColor("#888"))
                elif feat["id"] in (part.get("_warn") or {}):  # 사출 기능 · 필렛이 건너뛰거나 줄인 것(멈추지는 않음)
                    it.setForeground(0, QColor("#d02020" if str(part["_warn"][feat["id"]]).startswith("⛔") else "#e08a00")); it.setToolTip(0, "주의: " + part["_warn"][feat["id"]])
                pit.addChild(it)
        if self.doc.get("params"):
            pr = QTreeWidgetItem(["파라미터"]); pr.setData(0, Qt.UserRole, ("params", None, None)); root.addChild(pr)
            for r in self.doc["params"]:
                v = self.env.get(r["name"])
                it = QTreeWidgetItem([f"{r['name']} = {r['expr']}" + (f"  → {v:g}" if v is not None and str(r['expr']).strip() != f'{v:g}' else "")])
                it.setData(0, Qt.UserRole, ("params", None, None))
                if r["name"] in self.param_errs:
                    it.setForeground(0, QColor("#c62828")); it.setToolTip(0, "오류: " + self.param_errs[r["name"]])
                pr.addChild(it)
        if self.doc.get("mates"):
            mr = QTreeWidgetItem(["조립 구속"]); mr.setData(0, Qt.UserRole, ("mates", None, None)); root.addChild(mr)
            for k, m in enumerate(self.doc["mates"]):
                txt = f"{M.MATE_NAMES.get(m['type'], m['type'])}: {m.get('base', '')} ← {m.get('move', '')}"
                try:
                    import hutia_assembly as A
                    txt = A.describe(m)
                except Exception:
                    pass
                it = QTreeWidgetItem([txt]); it.setData(0, Qt.UserRole, ("mate", None, k))
                if k in self.mate_errs:
                    it.setForeground(0, QColor("#c62828")); it.setToolTip(0, "오류: " + self.mate_errs[k])
                mr.addChild(it)
        self.tree.expandAll()

    def _feat(self, pi, fid):
        for f in self.doc["parts"][pi]["features"]:
            if f["id"] == fid:
                return f

    def on_tree_click(self, item):
        kind, pi, fid = item.data(0, Qt.UserRole)
        if kind in ("doc", "params", "mates", "mate"):
            self._clear_highlight(); self.rw.Render(); self.show_props(None)
            if kind == "mate":
                self.st_sel.setText(item.text(0) + (f" · 오류: {self.mate_errs[fid]}" if fid in self.mate_errs else ""))
            return
        self.cur_part = pi
        if getattr(self, "_plane_wait", False) and kind == "feat" and (self._feat(pi, fid) or {}).get("type") == "datum":
            self._end_wait_plane(); QTimer.singleShot(0, lambda: self._start_sketch(fid)); return
        if getattr(self, "fem_panel", None) is not None:
            self.fem_panel.sync()
        if getattr(self, "cam_panel", None) is not None:
            self.cam_panel.sync()
        old_sel = self.sel_feature
        self.sel_feature = (pi, fid)
        part = self.doc["parts"][pi]
        if kind == "feat" and self._feat(pi, fid)["type"] in ("sketch", "datum"):
            self._clear_highlight()
            if old_sel != (pi, fid):
                self.refresh_view()
        elif kind == "feat":
            tools = self.built[pi][2]
            if fid in tools:
                self._highlight_shape(M.placed(part, tools[fid]), "solid")
            else:  # 구멍 · 필렛처럼 도구 입체가 없는 작업은 그 작업까지 만든 모양을 강조
                s, _, _ = M.rebuild(part, upto=fid, env=self.env)
                if s is not None:
                    self._highlight_shape(M.placed(part, s), "solid")
            err = self.built[pi][1].get(fid)
            self.st_sel.setText(f"{part['name']} · {self._feat(pi, fid)['name']}" + (f" · 오류: {err}" if err else ""))
        else:
            if self.built[pi][0] is not None:
                self._highlight_shape(M.placed(part, self.built[pi][0]), "solid")
            self.st_sel.setText(part["name"])
        self.show_props((kind, pi, fid))

    def on_tree_double(self, item):
        kind, pi, fid = item.data(0, Qt.UserRole)
        if kind == "params":
            self.edit_params(); return
        if kind == "feat" and self._feat(pi, fid)["type"] == "sketch":
            self.open_sketch(pi, fid); return
        self.on_tree_click(item)
        self.dock_prop.raise_(); self.dock_prop.show()
        first = self.prop_form_holder.findChild(QDoubleSpinBox)
        if first:
            first.setFocus(); first.selectAll()

    def on_tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        kind, pi, fid = item.data(0, Qt.UserRole)
        if kind in ("doc", "params", "mates"):
            return
        if kind == "mate":
            m = QMenu(self); a_del = m.addAction(self.t("delete"))
            if m.exec(self.tree.viewport().mapToGlobal(pos)) == a_del:
                self.push_undo(); del self.doc["mates"][fid]; self.rebuild_all()
            return
        m = QMenu(self)
        a_hide = m.addAction(self.t("hide")) if kind == "part" else None
        a_sup = m.addAction(self.t("suppress")) if kind == "feat" else None
        a_del = m.addAction(self.t("delete"))
        a_ren = m.addAction("이름 바꾸기")
        a_tag = m.addAction("부위 이름 바꾸기(말로 고치기용)") if kind == "feat" and self._tags() else None
        act = m.exec(self.tree.viewport().mapToGlobal(pos))
        if act is None:
            return
        if act == a_tag:
            self.rename_tag(pi, fid); return
        self.push_undo()
        part = self.doc["parts"][pi]
        if act == a_hide:
            part["hidden"] = not part.get("hidden")
        elif act == a_sup:
            f = self._feat(pi, fid); f["suppressed"] = not f.get("suppressed")
        elif act == a_del:
            if kind == "feat":
                part["features"] = [f for f in part["features"] if f["id"] != fid]
            elif len(self.doc["parts"]) > 1:
                del self.doc["parts"][pi]; self.cur_part = 0
        elif act == a_ren:
            obj = self._feat(pi, fid) if kind == "feat" else part
            name, ok = QInputDialog.getText(self, "이름 바꾸기", "새 이름", text=obj["name"])
            if ok and name:
                obj["name"] = name
        self.rebuild_all()

    def show_props(self, sel):
        old = self.prop_form_holder
        self.prop_form_holder = QWidget()
        self.prop_lay.removeWidget(old); old.hide(); old.setParent(None); old.deleteLater()
        self.prop_lay.insertWidget(0, self.prop_form_holder)
        form = QFormLayout(self.prop_form_holder)
        if not sel:
            form.addRow(QLabel("트리에서 작업이나 부품을 고르세요.\n두 번 누르면 치수를 바로 고칩니다."))
            return
        kind, pi, fid = sel
        part = self.doc["parts"][pi]
        edits = {}
        if kind == "feat":
            f = self._feat(pi, fid)
            form.addRow(QLabel(f"<b>{f['name']}</b>"))
            for k, v in f["params"].items():
                if isinstance(v, bool):
                    continue
                if k in REF_KEYS and not (k == "profile" and f["type"] == "pad"):
                    cb = self._ref_combo(pi, f, k, v); form.addRow(PNAMES.get(k, k), cb); edits[k] = cb; continue
                if k == "sk":
                    b = QPushButton("스케치 열기(마우스로 그리기)"); b.clicked.connect(lambda _=False, a=pi, b_=fid: self.open_sketch(a, b_))
                    form.addRow(b); continue
                if k == "edges":
                    lab = QLabel(f"고른 모서리 {len(v)}개" if v else "모서리 안 고름(「모서리 규칙」을 씀)")
                    b = QPushButton("3D 에서 고른 모서리로 바꾸기"); b.clicked.connect(lambda _=False, a=pi, b_=fid: self.reassign_edges(a, b_))
                    form.addRow("모서리", lab); form.addRow(b); continue
                if k == "sections" and any(isinstance(x, dict) for x in v):  # 곡면 로프트: 둥근 사각 단면 표(값 또는 =식)
                    cols = ["a", "b", "n", "z", "rot"]
                    tb = QTableWidget(len(v), len(cols)); tb.setHorizontalHeaderLabels(["반폭 a", "반폭 b", "모서리 n", "높이 z", "돌림 °"])
                    tb.setMinimumHeight(28 + 26 * len(v)); tb.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
                    for r, sc in enumerate(v):
                        for c_, key in enumerate(cols):
                            x = sc.get(key, 0.0) if isinstance(sc, dict) else ""
                            tb.setItem(r, c_, QTableWidgetItem(f"{x:g}" if isinstance(x, (int, float)) else str(x)))
                    tb.setToolTip("단면 하나가 한 줄(아래→위). 칸마다 숫자 또는 =식. n=2 타원 · 클수록 네모")
                    form.addRow(QLabel("단면(아래 → 위)")); form.addRow(tb); edits[k] = tb; continue
                if k == "sections":
                    le = QLineEdit(", ".join(v)); le.setPlaceholderText("스케치 id 를 쉼표로(예: f1, f3)")
                    form.addRow(PNAMES.get(k, k), le); edits[k] = le; continue
                if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().startswith("=")):
                    le = QLineEdit(f"{v:g}" if isinstance(v, (int, float)) else v)
                    unit = "°" if k in ("angle", "draft", "start") else ("" if k in ("n", "mid", "reverse", "helix", "ruled", "frenet") else " mm")
                    try:
                        val = M.resolve(v, self.env) if not isinstance(v, (int, float)) else None
                    except Exception:
                        val = None
                    le.setToolTip("숫자 또는 =식(파라미터 이름 사용 가능, 예: =drum_d/2 - wall)")
                    row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0); hl.addWidget(le)
                    hl.addWidget(QLabel((f"= {val:g}" if val is not None else "") + unit))
                    form.addRow(PNAMES_BY_TYPE.get((f["type"], k), PNAMES.get(k, k)), row); edits[k] = le
                elif k == "profile":
                    cb = QComboBox(); cb.addItems(["rect", "circle", "poly"]); cb.setCurrentText(v); form.addRow("모양", cb); edits[k] = cb
                else:
                    le = QLineEdit(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)); le.setProperty("is_text", isinstance(v, str))
                    form.addRow(PNAMES.get(k, k), le); edits[k] = le
            if M.FEATURES[f["type"]][2] and f is not part["features"][0]:
                cb = QComboBox(); [cb.addItem(M.OP_NAMES[o], o) for o in M.OPS]; cb.setCurrentIndex(M.OPS.index(f.get("op", "union")))
                form.addRow(self.t("op"), cb); edits["__op"] = cb
        else:
            form.addRow(QLabel(f"<b>{part['name']}</b>"))
            cb = QComboBox(); cb.addItems(list(E.PRESETS.keys())); cb.setCurrentText(part.get("material", "스테인리스"))
            form.addRow(self.t("material"), cb); edits["__mat"] = cb
            colb = QPushButton("기본(재질색)" if not part.get("color") else "■"); edits["__colbtn"] = colb
            form.addRow(self.t("color"), colb)
            colb.clicked.connect(lambda: self._pick_color(pi))
            if part.get("sheet"):
                for k in ("w", "h", "t", "r"):
                    if k in part["sheet"]:
                        le = QLineEdit(str(part["sheet"][k])); form.addRow({"w": "판 가로", "h": "판 세로", "t": "두께", "r": "굽힘 안쪽 R"}[k], le); edits["__sm_" + k] = le
            for k in ("x", "y", "z", "rx", "ry", "rz"):   # 돌림은 X → Y → Z 순(rx · ry 없는 옛 문서는 0)
                sb = QDoubleSpinBox(); sb.setRange(-10000, 10000); sb.setDecimals(2); sb.setValue(float(part["placement"].get(k, 0.0) or 0.0))
                sb.setSuffix("°" if k[0] == "r" else " mm"); form.addRow({"x": "위치 X", "y": "위치 Y", "z": "위치 Z", "rx": "X축 회전", "ry": "Y축 회전", "rz": "Z축 회전"}[k], sb); edits["__pl_" + k] = sb
            if self.built[pi][0] is not None:
                s = self.built[pi][0].val(); bb = s.BoundingBox()
                form.addRow("부피", QLabel(f"{s.Volume():,.0f} mm³"))
                form.addRow("크기", QLabel(f"{bb.xlen:.1f} × {bb.ylen:.1f} × {bb.zlen:.1f} mm"))
        btn = QPushButton(self.t("apply")); btn.setStyleSheet(f"background:{GREEN};color:white;padding:6px;font-weight:bold;")
        btn.clicked.connect(lambda: self.apply_props(sel, edits))
        form.addRow(btn)

    def _pick_color(self, pi):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(parent=self)
        if c.isValid():
            self.push_undo()
            self.doc["parts"][pi]["color"] = [c.redF(), c.greenF(), c.blueF()]
            self.rebuild_all()

    def apply_props(self, sel, edits):
        kind, pi, fid = sel
        self.push_undo()
        part = self.doc["parts"][pi]
        try:
            if kind == "feat":
                f = self._feat(pi, fid)
                for k, w in edits.items():
                    if k == "__op":
                        f["op"] = w.currentData()
                    elif isinstance(w, QDoubleSpinBox):
                        f["params"][k] = w.value()
                    elif isinstance(w, QComboBox):
                        f["params"][k] = w.currentData() if w.currentData() is not None else w.currentText()
                    elif k == "sections" and isinstance(w, QTableWidget):
                        secs = []
                        for r in range(w.rowCount()):
                            sc = {}
                            for c_, key in enumerate(["a", "b", "n", "z", "rot"]):
                                t = (w.item(r, c_).text() if w.item(r, c_) else "0").strip() or "0"
                                if t.startswith("="):
                                    M.safe_eval(t, self.env); sc[key] = t
                                else:
                                    sc[key] = float(t)
                            secs.append(sc)
                        f["params"][k] = secs
                    elif k == "sections":
                        f["params"][k] = [x.strip() for x in w.text().split(",") if x.strip()]
                    else:
                        t = w.text().strip()
                        if t.startswith("="):
                            M.safe_eval(t, self.env)  # 식이 맞는지 먼저 본다
                            f["params"][k] = t
                        else:
                            try:
                                f["params"][k] = float(t) if not w.property("is_text") or t.replace(".", "", 1).lstrip("-").isdigit() else t
                            except ValueError:
                                f["params"][k] = json.loads(t)
            else:
                part["material"] = edits["__mat"].currentText()
                for k, wdg in edits.items():
                    if k.startswith("__sm_"):
                        t = wdg.text().strip(); part["sheet"][k[5:]] = t if t.startswith("=") else float(t)
                for k in ("x", "y", "z", "rz"):
                    part["placement"][k] = edits["__pl_" + k].value()
                for k in ("rx", "ry"):   # 0 이면 칸을 두지 않음(옛 형식 그대로)
                    v = edits["__pl_" + k].value()
                    if abs(v) > 1e-9:
                        part["placement"][k] = v
                    else:
                        part["placement"].pop(k, None)
        except Exception as e:
            QMessageBox.warning(self, "휴티아", f"값을 읽지 못했습니다: {e}"); return
        self.rebuild_all()
        self.show_props(sel)

    # ───────── 다시 만들기 · 되돌리기 ─────────
    def push_undo(self):
        self.undo_stack.append(copy.deepcopy(self.doc)); self.redo_stack.clear()
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(copy.deepcopy(self.doc)); self.doc = self.undo_stack.pop(); self.rebuild_all()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(copy.deepcopy(self.doc)); self.doc = self.redo_stack.pop(); self.rebuild_all()

    def rebuild_all(self, reset=False):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            first = not any(b[0] is not None for b in self.built)
            T = self._tags()
            if T:
                T.auto_tag(self.doc)
            self.built, self.env, self.param_errs, self.mate_errs = M.rebuild_doc(self.doc)
            if getattr(self, "cmdbar", None) is not None and getattr(self.cmdbar, "doc", None) is not self.doc:
                self.cmdbar.set_doc(self.doc)
            if getattr(self, "fem_panel", None) is not None:
                self.cur_part = min(self.cur_part, len(self.doc["parts"]) - 1); self.fem_panel.sync()
            if getattr(self, "cam_panel", None) is not None:
                self.cur_part = min(self.cur_part, len(self.doc["parts"]) - 1); self.cam_panel.sync()
            if getattr(self, "wire_panel", None) is not None:
                self.wire_panel.sync()
            if getattr(self, "lib_panel", None) is not None and self.lib_panel.doc is not self.doc:
                self.lib_panel.set_doc(self.doc)
            if T:
                for p, b in zip(self.doc["parts"], self.built):
                    if b[0] is not None:
                        try:
                            T.auto_face_tags(p, b[0], M)
                        except Exception:
                            pass
            self.cur_part = min(self.cur_part, len(self.doc["parts"]) - 1)
            self.sel_items = []
            nerr = sum(len(b[1]) for b in self.built) + len(self.param_errs) + len(self.mate_errs)
            self.fill_tree()
            self.refresh_view(reset=reset or first)
            msg = self.t("ready") if not nerr else f"⚠ 오류 {nerr}개 — 트리의 빨간 작업에 마우스를 올려 보세요"
            self.hole_warns = []  # 구멍 뚫림 점검(구멍 컷이 리브 같은 다른 피처까지 뚫음)
            for p, b in zip(self.doc["parts"], self.built):
                try:
                    self.hole_warns += [dict(w, part=p["name"]) for w in M.hole_overcuts(p, b[0], b[2] if len(b) > 2 else None)]
                except Exception:
                    pass
            if self.hole_warns and not nerr:
                w0 = self.hole_warns[0]
                msg = (f"⚠ 구멍 뚫림: {w0['part']} · {w0['name']} {w0['n']}/{w0['of']}개가 다른 피처까지 {w0['max']:g}mm 뚫어요"
                       f"(다른 구멍은 {w0['depth']:g}mm) — 구멍 자리를 옮기세요" + (f" 외 {len(self.hole_warns) - 1}건" if len(self.hole_warns) > 1 else ""))
            self.statusBar().showMessage(msg)
            self.statusBar().setStyleSheet(f"background:{'#fdecea' if nerr else ('#fff4d6' if self.hole_warns else GREEN_L)};")
        finally:
            QApplication.restoreOverrideCursor()

    # ───────── 메뉴 · 작업대 탭 ─────────
    def _icon(self, text, color=GREEN):
        pm = QPixmap(32, 32); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawRoundedRect(1, 1, 30, 30, 7, 7)
        p.setPen(QColor("white")); p.setFont(QFont("Segoe UI Symbol", 15, QFont.Bold))
        p.drawText(pm.rect(), Qt.AlignCenter, text); p.end()
        return QIcon(pm)

    def _build_menu_and_tabs(self):
        self.menus = {}
        mb = self.menuBar()
        for k in ("file", "edit", "view", "lang"):
            self.menus[k] = mb.addMenu("")
        self.acts = {}

        def A(key, fn, menu=None, sc=None):
            a = QAction(self); a.triggered.connect(fn); self.acts[key] = a
            if sc: a.setShortcut(QKeySequence(sc))
            if menu: self.menus[menu].addAction(a)
            return a
        A("new", self.file_new, "file", "Ctrl+N"); A("open", self.file_open, "file", "Ctrl+O"); A("save", self.file_save, "file", "Ctrl+S")
        A("export", self.file_export, "file", "Ctrl+E"); A("demo", self.load_demo, "file")
        A("undo", self.undo, "edit", "Ctrl+Z"); A("redo", self.redo, "edit", "Ctrl+Y")
        for k, fn in (("front", self.view_front), ("top", self.view_top), ("side", self.view_side), ("iso", self.view_iso), ("fit", self.view_fit)):
            A(k, fn, "view")
        e = A("edges", self.toggle_edges, "view"); e.setCheckable(True); e.setChecked(True)
        for code, label in (("ko", "한국어"), ("en", "English"), ("zh", "中文")):
            a = QAction(label, self); a.triggered.connect(lambda _=False, c=code: self.set_lang(c)); self.menus["lang"].addAction(a)

        # 작업대 탭(카티아 workbench) — 탭마다 도구 줄이 바뀐다
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.setMaximumHeight(92)
        A("params", self.edit_params, "edit", "Ctrl+P")
        wbs = {
            "wb_sketch": [("sketch_new", "✎", self.new_sketch), ("sketch_face", "面", lambda: self.new_sketch(on_face=True)),
                          ("datum", "▱", self.add_datum), ("params", "fx", self.edit_params),
                          ("rect", "▭", lambda: self.add_feature("pad", profile="rect")), ("circle", "◯", lambda: self.add_feature("pad", profile="circle"))],
            "wb_part": [("sketch_new", "✎", self.new_sketch), ("pad_sk", "▮", lambda: self.add_from_sketch("pad")),
                        ("pocket", "▯", lambda: self.add_from_sketch("pad", op="cut")), ("rev_sk", "↻", lambda: self.add_from_sketch("revolve")),
                        ("sweep", "∿", self.add_sweep), ("loft", "◇", self.add_loft),
                        ("hole", "◎", lambda: self.add_feature("hole")), ("fillet", "◜", lambda: self.add_edge_feature("fillet")),
                        ("chamfer", "◸", lambda: self.add_edge_feature("chamfer")), ("shell", "▢", lambda: self.add_feature("shell")),
                        ("lpattern", "⋯", lambda: self.add_pattern("lpattern")), ("cpattern", "⁘", lambda: self.add_pattern("cpattern")),
                        ("mirror", "⇋", lambda: self.add_pattern("mirror")), ("datum", "▱", self.add_datum),
                        ("screw", "⌇", lambda: self.add_feature("screw")), ("rib", "┃", lambda: self.add_feature("rib")),
                        ("draft", "⊿", lambda: self.add_feature("draft")), ("vshell", "▣", lambda: self.add_feature("vshell")),
                        ("mrib", "╽", lambda: self.add_feature("mrib")), ("mboss", "⊙", lambda: self.add_feature("mboss")),
                        ("snap", "⌐", lambda: self.add_feature("snap")),
                        ("params", "fx", self.edit_params)],
            "wb_asm": [("add_part", "+", self.add_part), ("import_step", "⇩", self.import_step), ("motion", "⟳", lambda: self.motion_study()),
                       ("ext_add", "⇲", self.ext_add), ("ext_load", "⇣", self.ext_load), ("ext_unload", "⇡", self.ext_unload), ("inst_add", "⁙", self.inst_add), ("coax", "⊚", self.asm_coax),
                       ("stack", "⬒", self.asm_stack), ("offset", "↕", self.asm_offset), ("seat", "⤓", self.asm_seat), ("interf", "✕", self.asm_interf), ("section", "◧", self.section_view)],
            "wb_sheet": [("sm_new", "▭", self.sm_new), ("sm_flange", "⌐", self.sm_flange), ("sm_flat", "▤", self.sm_flat),
                         ("sm_check", "✓", self.sm_check)],
            "wb_draw": [("drafting", "▣", self.open_drafting), ("draw_pdf", "P", lambda: self.drawing("pdf")), ("draw_dxf", "D", lambda: self.drawing("dxf")),
                        ("draw_asm", "A", self.drawing_asm), ("bom", "≡", self.export_bom), ("asm_step", "⇪", self.export_asm_step)],
            "wb_render": [("render_png", "★", self.render_png)],
            "wb_surf": [("skin", "◠", lambda: self.add_feature("skin")), ("g2fillet", "◝", self.add_g2fillet),
                        ("curv", "κ", lambda: self._surf("curv")), ("zebra", "≋", lambda: self._surf("zebra")),
                        ("cont", "⌒", lambda: self._surf("cont")), ("surf_clear", "○", lambda: self.refresh_view()),
                        ("cover_demo", "☂", self.load_cover)],
            "wb_fem": [("fem_fix", "⊥", lambda: self._fem("add_fixed")), ("fem_load", "↓", lambda: self._fem("add_load")),
                       ("fem_run", "▶", lambda: self._fem("run")), ("fem_clear", "○", lambda: self._fem_colors(self.cur_part, None))],
            "wb_wire": [("wire_from", "A", lambda: self._wireui("from")), ("wire_to", "B", lambda: self._wireui("to")),
                        ("wire_add", "+", lambda: self._wireui("add")), ("wire_route", "∿", lambda: self._wireui("route")),
                        ("wire_clear", "○", lambda: self._wireui("clear"))],
            "wb_cam": [("cam_make", "⚙", lambda: self._camui("make")), ("cam_save", "G", lambda: self._camui("save_gcode")),
                       ("cam_clear", "○", lambda: self._camui("clear"))],
        }
        self.wb_keys = list(wbs)
        self.tool_btns = []
        for wk, tools in wbs.items():
            page = QWidget(); hl = QHBoxLayout(page); hl.setContentsMargins(4, 2, 4, 2); hl.setSpacing(2)
            for key, glyph, fn in tools:
                b = QToolButton(); b.setIcon(self._icon(glyph)); b.setIconSize(QSize(30, 30))
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn); b.setMinimumWidth(62)
                hl.addWidget(b); self.tool_btns.append((b, key))
            hl.addStretch()
            # 보기 단추는 모든 탭 오른쪽에 같이
            for key, glyph, fn in (("front", "F", self.view_front), ("top", "T", self.view_top), ("side", "R", self.view_side), ("iso", "3D", self.view_iso),
                                   ("sel_face", "面", lambda: self.set_pick("face")), ("sel_edge", "╱", lambda: self.set_pick("edge")),
                                   ("sel_vert", "•", lambda: self.set_pick("vertex"))):
                b = QToolButton(); b.setIcon(self._icon(glyph, "#4a6572")); b.setIconSize(QSize(24, 24))
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setAutoRaise(True); b.clicked.connect(fn)
                hl.addWidget(b); self.tool_btns.append((b, key))
            self.tabs.addTab(page, "")
        self.tabs.setCurrentIndex(1)
        self.tabs.currentChanged.connect(self._tab_changed)
        tb = QToolBar(); tb.setMovable(False); tb.addWidget(self.tabs); self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.addToolBar(Qt.TopToolBarArea, tb)

    def retranslate(self):
        self.setWindowTitle(f"{self.t('title')} ({VERSION})")
        for k, m in self.menus.items():
            m.setTitle(self.t(k))
        for k, a in self.acts.items():
            a.setText(self.t(k))
        for i, k in enumerate(self.wb_keys):
            self.tabs.setTabText(i, self.t(k))
        for b, k in self.tool_btns:
            b.setText(self.t(k))
        self.dock_tree.setWindowTitle(self.t("tree")); self.dock_prop.setWindowTitle(self.t("prop"))
        if getattr(self, "fem_panel", None) is not None:
            self.dock_fem.setWindowTitle(self.t("fem"))
        if getattr(self, "cam_panel", None) is not None:
            self.dock_cam.setWindowTitle(self.t("cam"))
        if getattr(self, "wire_panel", None) is not None:
            self.dock_wire.setWindowTitle(self.t("wire"))
        self.st_units.setText(self.t("units"))

    def set_lang(self, code):
        self.lang = code; self.settings.setValue("lang", code); self.retranslate()

    def toggle_edges(self):
        self.show_edges = not self.show_edges; self.refresh_view()

    # ───────── 작업 추가 ─────────
    def add_feature(self, ftype, **over):
        part = self.doc["parts"][self.cur_part]
        if not M.FEATURES[ftype][2] and not part["features"]:
            QMessageBox.information(self, "휴티아", "먼저 돌출 · 회전 · 스크류로 입체를 만드세요."); return
        self.push_undo()
        if ftype == "pad" and over.get("profile") == "circle":
            over.setdefault("d", 40.0)
        f = M.new_feature(part, ftype, **over)
        if ftype == "pad" and part["features"][0] is not f and self.built[self.cur_part][0] is not None:
            f["params"]["z"] = self.built[self.cur_part][0].val().BoundingBox().zmax  # 윗면 위에 올림
        self.rebuild_all()
        self.sel_feature = (self.cur_part, f["id"])
        self.show_props(("feat", self.cur_part, f["id"]))
        self.statusBar().showMessage(f"{f['name']} 추가 — 오른쪽 속성 창에서 치수를 고치고 [적용]")

    def draw_and_pad(self):
        from hucad import SketchView  # 2D 스케치 판(기존)
        d = QDialog(self); d.setWindowTitle(self.t("poly")); d.resize(700, 560)
        lay = QVBoxLayout(d); st = self.statusBar()
        sv = SketchView(st); lay.addWidget(sv)
        lay.addWidget(QLabel("점을 눌러 도형을 그리고 더블클릭으로 닫은 뒤 [OK]"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); lay.addWidget(bb)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        if d.exec() == QDialog.Accepted and len(sv.points_mm) >= 3:
            self.add_feature("pad", profile="poly", pts=[list(p) for p in sv.points_mm])

    # ───────── 0.5: 스케치 · 스케치 작업 · 모서리 작업 · 패턴 · 파라미터 ─────────
    def _feats_of(self, pi, types):
        return [f for f in self.doc["parts"][pi]["features"] if f["type"] in types]

    def _ref_combo(self, pi, f, key, cur):
        """참조 칸(스케치 · 작업 · 평면)을 고르는 상자. 이 작업보다 앞의 것만 보인다."""
        cb = QComboBox(); before = []
        for g in self.doc["parts"][pi]["features"]:
            if g is f:
                break
            before.append(g)
        if key in ("sketch", "profile", "path"):
            opts = [(g["name"], g["id"]) for g in before if g["type"] == "sketch"]
            if key == "sketch":
                opts = [("(스케치 안 씀 — 숫자 모양)", "")] + opts
        elif key == "feature":
            opts = [(g["name"], g["id"]) for g in before if g["type"] not in ("sketch", "datum", "fillet", "chamfer", "shell", "boss", "rib")]
            if f["type"] == "mirror":
                opts = [("(몸 전체)", "")] + opts
        elif key == "axis":
            opts = [("세로(스케치 V)", "V"), ("가로(스케치 H)", "H")] if f["type"] == "revolve" else [("Z 축", "Z"), ("X 축", "X"), ("Y 축", "Y")]
        else:  # plane · base
            opts = [(M.PLANE_NAMES[k], k) for k in ("XY", "XZ", "YZ")] + [(g["name"], g["id"]) for g in before if g["type"] == "datum"]
            if isinstance(cur, dict):
                opts.append(("고른 면(면 위)", cur))
        for name, val in opts:
            cb.addItem(name, val)
        for i in range(cb.count()):
            if cb.itemData(i) == cur:
                cb.setCurrentIndex(i)
        return cb

    def _pick_plane(self, title):
        """평면 고르기: 3D 에서 고른 면이 있으면 그 면, 없으면 XY · XZ · YZ · 기준면 중에서."""
        pi = self.cur_part
        faces = [q for q in self.sel_items if q[1] == "face" and q[0] == pi]
        if faces and self.built[pi][0] is not None:
            f = self.built[pi][0].val().Faces()[faces[0][2]]
            if f.geomType() != "PLANE":
                QMessageBox.information(self, "휴티아", "평평한 면을 골라 주세요(지금 고른 면은 " + f.geomType() + ")."); return None
            return {"face": M.face_ref(self.built[pi][0], faces[0][2])}
        names = [M.PLANE_NAMES[k] for k in ("XY", "XZ", "YZ")]; keys = ["XY", "XZ", "YZ"]
        for g in self._feats_of(pi, ("datum",)):
            names.append(g["name"]); keys.append(g["id"])
        n, ok = QInputDialog.getItem(self, title, "스케치를 그릴 평면(면 위에 그리려면 먼저 3D 에서 면을 누르세요)", names, 0, False)
        return keys[names.index(n)] if ok else None

    def new_sketch(self, on_face=False):
        """카티아처럼: 평평한 면이나 기준면(트리)을 고른 상태면 바로 스케처로, 고른 게 없으면 [Sketch] 뒤에 평면을 고르게 한다."""
        pi = self.cur_part
        faces = [q for q in self.sel_items if q[1] == "face" and q[0] == pi]
        if faces:
            plane = self._pick_plane(self.t("sketch_new"))
            if plane is not None:
                self._start_sketch(plane)
            return
        sel = self.sel_feature
        if sel and sel[0] == pi and sel[1] and (self._feat(pi, sel[1]) or {}).get("type") == "datum":
            self._start_sketch(sel[1]); return
        self._wait_plane()

    def _wait_plane(self):
        """평면 기다리기 — 3D 에서 평평한 면을 누르거나, 아래 띠의 XY · XZ · YZ · 기준면 단추나 트리의 기준면을 누른다."""
        self._end_wait_plane()
        self._plane_wait = True
        if self.pick_mode != "face":
            self.set_pick("face")
        bar = QWidget(); hl = QHBoxLayout(bar); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(3)
        hl.addWidget(QLabel("<b>스케치 평면:</b>"))
        opts = [(M.PLANE_NAMES[k], k) for k in ("XY", "XZ", "YZ")] + [(g["name"], g["id"]) for g in self._feats_of(self.cur_part, ("datum",))]
        for name, key in opts:
            b = QPushButton(name); b.setObjectName("plane_" + key); b.clicked.connect(lambda _=False, k=key: (self._end_wait_plane(), self._start_sketch(k)))
            hl.addWidget(b)
        c = QPushButton("취소"); c.setObjectName("plane_cancel"); c.clicked.connect(self._end_wait_plane); hl.addWidget(c)
        self._plane_bar = bar; self.statusBar().insertPermanentWidget(0, bar)  # 보통 칸은 상태 글이 뜨면 숨는다
        self.statusBar().showMessage("")
        self.st_sel.setText("스케치를 그릴 평면이나 평평한 면을 고르세요(3D 면 · 트리 기준면 · 아래 단추)")

    def _end_wait_plane(self):
        self._plane_wait = False
        bar = getattr(self, "_plane_bar", None)
        if bar is not None:
            self.statusBar().removeWidget(bar); bar.deleteLater(); self._plane_bar = None

    def _plane_picked(self):
        if not getattr(self, "_plane_wait", False):
            return
        faces = [q for q in self.sel_items if q[1] == "face"]
        if not faces:
            return
        pi = faces[0][0]; f = self.built[pi][0].val().Faces()[faces[0][2]]
        if f.geomType() != "PLANE":
            self.st_sel.setText(f"평평한 면을 골라 주세요(지금 고른 면은 {f.geomType()}) — 스케치 평면을 기다리는 중"); return
        self.cur_part = pi; self._end_wait_plane()
        self._start_sketch({"face": M.face_ref(self.built[pi][0], faces[0][2])})

    def _start_sketch(self, plane):
        pi = self.cur_part
        self.push_undo()
        f = M.new_feature(self.doc["parts"][pi], "sketch", plane=plane)
        self.rebuild_all(); self.sel_feature = (pi, f["id"])
        if not self.open_sketch(pi, f["id"], new=True):
            self.undo()

    def _sketch_background(self, pi, fid):
        """스케치 화면 바탕에 깔 선: 그 평면 위에 놓인 앞 입체의 모서리(평면 좌표 x0,y0,x1,y1)."""
        part = self.doc["parts"][pi]
        solid, _, _ = M.rebuild(part, upto=fid, env=self.env, before=True)
        f = self._feat(pi, fid)
        pl = f["params"]["plane"]
        label = "면 위" if isinstance(pl, dict) else M.PLANE_NAMES.get(pl, (self._feat(pi, pl) or {}).get("name", str(pl)))
        try:
            plane = M.get_plane(pl, part.get("_ctx") or {"planes": {}}, solid)
        except Exception:
            return [], label
        bg = []
        if solid is not None:
            for e in solid.val().Edges():
                pts = [plane.toLocalCoords(e.positionAt(k / 12)) for k in range(13)]
                if all(abs(p.z) < 1e-3 for p in pts):  # 그 평면 위에 놓인 모서리만
                    bg += [(pts[k].x, pts[k].y, pts[k + 1].x, pts[k + 1].y) for k in range(12)]
        return bg, label

    def open_sketch(self, pi, fid, new=False):
        """스케치 화면(주철민 hutia_sketch_ui)을 열어 마우스로 그리고 구속을 건다. 확인하면 True."""
        f = self._feat(pi, fid)
        try:
            import hutia_sketch_ui as SU
        except ImportError:
            QMessageBox.information(self, "휴티아", "스케치 화면 모듈(hutia_sketch_ui)이 아직 없습니다."); return False
        bg, label = self._sketch_background(pi, fid)
        try:
            ed = SU.SketchEditor(self, copy.deepcopy(f["params"]["sk"]), label, background=bg, env=self.env)
        except TypeError:
            ed = SU.SketchEditor(self, copy.deepcopy(f["params"]["sk"]), label, background=bg)
        self._sketch_editor = ed  # 시험이 찾을 수 있게
        if ed.exec() != QDialog.Accepted:
            return False
        if not new:
            self.push_undo()
        f["params"]["sk"] = ed.result_dict()
        import hutia_sketch as SK
        SK.sync_named(f)  # 이름 붙은 스케치 치수를 말로 고칠 수 있게 params 에도 올린다
        self.sel_feature = (pi, fid); self.rebuild_all()
        self.statusBar().showMessage(f"{f['name']} 저장 — [돌출]·[포켓]·[회전]으로 입체를 만드세요")
        return True

    def _default_sketch(self, pi):
        sel = self.sel_feature
        if sel and sel[0] == pi and sel[1] and self._feat(pi, sel[1]) and self._feat(pi, sel[1])["type"] == "sketch":
            return sel[1]
        sks = self._feats_of(pi, ("sketch",))
        return sks[-1]["id"] if sks else None

    def add_from_sketch(self, ftype, op="union"):
        pi = self.cur_part; sk = self._default_sketch(pi)
        if not sk:
            QMessageBox.information(self, "휴티아", "먼저 [새 스케치]로 모양을 그리세요."); return
        part = self.doc["parts"][pi]
        self.push_undo()
        f = M.new_feature(part, ftype, sketch=sk)
        if op == "cut":
            f["op"] = "cut"; f["name"] = f"포켓.{sum(1 for g in part['features'] if g.get('op') == 'cut' and g['type'] == 'pad')}"
            if isinstance(self._feat(pi, sk)["params"]["plane"], dict):
                f["params"]["reverse"] = 1.0  # 면 위 포켓은 안쪽(면 법선 반대)으로
        self._after_add(f)

    def _after_add(self, f):
        self.sel_feature = (self.cur_part, f["id"])
        self.rebuild_all()
        self.show_props(("feat", self.cur_part, f["id"]))
        err = self.built[self.cur_part][1].get(f["id"])
        self.statusBar().showMessage(f"{f['name']} 추가" + (f" — 오류: {err}" if err else " — 오른쪽 속성 창에서 치수를 고치고 [적용]"))

    def _pick_sketches(self, pi):
        ctx = self.doc["parts"][pi].get("_ctx") or {}
        return [(g["id"], g["name"], ctx.get("sketches", {}).get(g["id"], (g["params"]["sk"],))[0]) for g in self._feats_of(pi, ("sketch",))]

    def add_sweep(self):
        pi = self.cur_part; sks = self._feats_of(pi, ("sketch",))
        if not sks:
            QMessageBox.information(self, "휴티아", "단면 스케치를 먼저 그리세요."); return
        try:
            import hutia_sketch_pick as SP
        except ImportError:
            SP = None
        if SP is not None:
            d = SP.SweepPicker(self, self._pick_sketches(pi), {"profile": sks[-1]["id"]})
            self._sweep_dialog = d
            if d.exec() != QDialog.Accepted:
                return
            self.push_undo(); self._after_add(M.new_feature(self.doc["parts"][pi], "sweep", **d.result())); return
        names = [g["name"] for g in sks]
        prof, ok = QInputDialog.getItem(self, self.t("sweep"), "단면 스케치(닫힌 모양)", names, len(names) - 1, False)
        if not ok:
            return
        paths = ["나선(스크류 날)"] + [n for n in names if n != prof]
        path, ok = QInputDialog.getItem(self, self.t("sweep"), "따라갈 길", paths, 0, False)
        if not ok:
            return
        self.push_undo()
        over = {"profile": sks[names.index(prof)]["id"]}
        if path == paths[0]:
            over["helix"] = 1.0
        else:
            over["path"] = sks[names.index(path)]["id"]; over["helix"] = 0.0
        self._after_add(M.new_feature(self.doc["parts"][pi], "sweep", **over))

    def add_loft(self):
        pi = self.cur_part; sks = self._feats_of(pi, ("sketch",))
        if len(sks) < 2:
            QMessageBox.information(self, "휴티아", "로프트는 단면 스케치가 2개 이상 있어야 합니다(기준면을 띄워 그리세요)."); return
        try:
            import hutia_sketch_pick as SP
            d = SP.LoftPicker(self, self._pick_sketches(pi), {})
            self._loft_dialog = d
            if d.exec() != QDialog.Accepted:
                return
            self.push_undo(); self._after_add(M.new_feature(self.doc["parts"][pi], "loft", **d.result())); return
        except ImportError:
            pass
        d = QDialog(self); d.setWindowTitle(self.t("loft")); lay = QVBoxLayout(d)
        lay.addWidget(QLabel("이을 단면을 순서대로 고르세요"))
        lw = QListWidget(); lw.setSelectionMode(QAbstractItemView.MultiSelection)
        for g in sks:
            lw.addItem(g["name"])
        lay.addWidget(lw)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); lay.addWidget(bb)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        self._loft_dialog = (d, lw)
        if d.exec() != QDialog.Accepted:
            return
        secs = [sks[lw.row(it)]["id"] for it in lw.selectedItems()]
        if len(secs) < 2:
            return
        self.push_undo(); self._after_add(M.new_feature(self.doc["parts"][pi], "loft", sections=secs))

    def add_edge_feature(self, ftype):
        """필렛 · 모따기: 3D 에서 고른 모서리(Ctrl 로 여러 개)에 건다. 안 골랐으면 모든 모서리."""
        pi = self.cur_part; part = self.doc["parts"][pi]
        if self.built[pi][0] is None:
            QMessageBox.information(self, "휴티아", "먼저 입체를 만드세요."); return
        ids = [q[2] for q in self.sel_items if q[1] == "edge" and q[0] == pi]
        refs = [M.edge_ref(self.built[pi][0], i) for i in ids]  # 맨 끝 입체 = 새 작업이 받을 입체
        if not refs:
            r = QMessageBox.question(self, "휴티아", "고른 모서리가 없습니다. 모든 모서리에 걸까요?\n(골라서 걸려면 [모서리 고르기] 후 Ctrl+누르기)")
            if r != QMessageBox.Yes:
                return
        self.push_undo()
        self._after_add(M.new_feature(part, ftype, edges=refs, sel="" if refs else "all"))

    def reassign_edges(self, pi, fid):
        part = self.doc["parts"][pi]
        ids = [q[2] for q in self.sel_items if q[1] == "edge" and q[0] == pi]
        if not ids:
            QMessageBox.information(self, "휴티아", "[모서리 고르기] 후 3D 에서 모서리를 Ctrl+누르기로 고르고 다시 누르세요."); return
        # 고른 모서리는 지금(맨 끝) 입체 기준 — 이 작업 바로 앞 입체에서 같은 모서리를 찾아 참조로 바꾼다
        before, _, _ = M.rebuild(part, upto=fid, env=self.env, before=True)
        try:
            found = M.find_edges(before, [M.edge_ref(self.built[pi][0], i) for i in ids])
        except Exception as e:
            QMessageBox.warning(self, "휴티아", str(e)); return
        allb = before.val().Edges()
        refs = [M.edge_ref(before, next(k for k, e in enumerate(allb) if e.isSame(x))) for x in found]
        self.push_undo(); self._feat(pi, fid)["params"]["edges"] = refs; self.rebuild_all(); self.show_props(("feat", pi, fid))

    def add_pattern(self, ftype):
        pi = self.cur_part; part = self.doc["parts"][pi]
        if self.built[pi][0] is None:
            QMessageBox.information(self, "휴티아", "먼저 입체를 만드세요."); return
        srcs = [g for g in part["features"] if g["id"] in self.built[pi][2]]
        sel = self.sel_feature[1] if self.sel_feature and self.sel_feature[0] == pi else None
        names = (["(몸 전체)"] if ftype == "mirror" else []) + [g["name"] for g in srcs]
        if not names:
            QMessageBox.information(self, "휴티아", "반복할 작업(돌출 · 포켓 · 구멍)이 없습니다."); return
        cur = next((i for i, g in enumerate(srcs) if g["id"] == sel), len(srcs) - 1) + (1 if ftype == "mirror" else 0)
        n, ok = QInputDialog.getItem(self, self.t(ftype), "반복할 작업", names, max(cur, 0), False)
        if not ok:
            return
        fid = "" if n == "(몸 전체)" else srcs[[g["name"] for g in srcs].index(n)]["id"]
        self.push_undo(); self._after_add(M.new_feature(part, ftype, feature=fid))

    def add_datum(self):
        pi = self.cur_part
        plane = self._pick_plane(self.t("datum"))
        if plane is None:
            return
        self.push_undo(); self._after_add(M.new_feature(self.doc["parts"][pi], "datum", base=plane))

    def edit_params(self):
        """파라미터 표: 이름 · 식 · 값. 식에는 다른 파라미터 이름과 + - * / ( ) sqrt sin … 를 쓴다."""
        d = QDialog(self); d.setWindowTitle(self.t("params")); d.resize(560, 420); lay = QVBoxLayout(d)
        lay.addWidget(QLabel("치수에 이름을 붙이고 식으로 묶습니다. 작업 치수 칸에 「=이름」이나 「=식」을 쓰면 따라 바뀝니다."))
        tb = QTableWidget(0, 3); tb.setHorizontalHeaderLabels(["이름", "식", "값"])
        tb.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        rows = copy.deepcopy(self.doc.get("params", []))

        def fill():
            env, errs = M.eval_params({"params": rows})
            tb.blockSignals(True); tb.setRowCount(len(rows))
            for i, r in enumerate(rows):
                tb.setItem(i, 0, QTableWidgetItem(r["name"])); tb.setItem(i, 1, QTableWidgetItem(str(r["expr"])))
                v = QTableWidgetItem(errs.get(r["name"], f"{env[r['name']]:g}" if r["name"] in env else ""))
                v.setFlags(Qt.ItemIsEnabled)
                if r["name"] in errs:
                    v.setForeground(QColor("#c62828"))
                tb.setItem(i, 2, v)
            tb.blockSignals(False)

        def changed(it):
            if it.column() < 2 and it.row() < len(rows):
                rows[it.row()]["name" if it.column() == 0 else "expr"] = it.text().strip()
                fill()
        tb.itemChanged.connect(changed)
        fill(); lay.addWidget(tb)
        hb = QHBoxLayout(); b_add = QPushButton("+ 줄 더하기"); b_del = QPushButton("− 고른 줄 지우기"); hb.addWidget(b_add); hb.addWidget(b_del); hb.addStretch()
        lay.addLayout(hb)

        def add_row():
            k = 1
            while any(r["name"] == f"p{k}" for r in rows):
                k += 1
            rows.append({"name": f"p{k}", "expr": "10"}); fill()

        def del_row():
            r = tb.currentRow()
            if 0 <= r < len(rows):
                del rows[r]; fill()
        b_add.clicked.connect(add_row); b_del.clicked.connect(del_row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); lay.addWidget(bb)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        self._param_dialog = (d, tb, rows)  # 시험이 찾을 수 있게
        if d.exec() != QDialog.Accepted:
            return
        bad = [r["name"] for r in rows if not r["name"].isidentifier()]
        if bad:
            QMessageBox.warning(self, "휴티아", "이름은 글자 · 숫자 · _ 로만(숫자로 시작 못 함): " + ", ".join(bad)); return
        self.push_undo(); self.doc["params"] = rows; self.rebuild_all()

    # ───────── 판금 ─────────
    def sm_new(self):
        import hutia_sheetmetal as S
        self.push_undo()
        p = M.new_part(f"판금.{sum(1 for q in self.doc['parts'] if q.get('sheet')) + 1}")
        p["sheet"] = S.new_sheet()
        if len(self.doc["parts"]) == 1 and not self.doc["parts"][0]["features"] and not self.doc["parts"][0].get("sheet"):
            self.doc["parts"] = [p]
        else:
            self.doc["parts"].append(p)
        self.cur_part = self.doc["parts"].index(p); self.rebuild_all(reset=True)
        self.show_props(("part", self.cur_part, None))
        self.statusBar().showMessage("판금 바닥판을 만들었습니다 — [플랜지]로 변을 접으세요(속성 창에서 가로 · 세로 · 두께)")

    def _sheet(self):
        sm = self.doc["parts"][self.cur_part].get("sheet")
        if not sm:
            QMessageBox.information(self, "휴티아", "판금 부품을 고르세요([새 판금 부품])."); return None
        return sm

    def _sheet_values(self, sm):
        """판금 기록의 「=식」(라이브러리 트레이 tray_h · tray_hole 등)을 지금 파라미터 값으로 푼 사본 — 전개도 · 점검 · 변 세기에 쓴다.
        기록 자체(sm)는 식 그대로 둔다(주철민 M.resolve_sheet)."""
        return M.resolve_sheet(sm, self.env) if hasattr(M, "resolve_sheet") else sm

    def sm_flange(self):
        import hutia_sheetmetal as S
        sm = self._sheet()
        if sm is None: return
        n = len(S._base(self._sheet_values(sm))) if hasattr(S, "_base") else 4
        e, ok = QInputDialog.getInt(self, self.t("sm_flange"), f"접을 변 번호(0~{n - 1})", 0, 0, n - 1)
        if not ok: return
        h, ok = QInputDialog.getDouble(self, self.t("sm_flange"), "플랜지 높이(mm)", 20, 0.1, 10000, 2)
        if not ok: return
        a, ok = QInputDialog.getDouble(self, self.t("sm_flange"), "굽힘 각(°)", 90, 1, 180, 1)
        if not ok: return
        self.push_undo(); S.add_flange(sm, e, h, a, "up"); self.rebuild_all()

    def sm_flat(self):
        import hutia_sheetmetal as S
        sm = self._sheet()
        if sm is None: return
        name = self.doc["parts"][self.cur_part]["name"]
        path, _ = QFileDialog.getSaveFileName(self, self.t("sm_flat"), f"{name}_전개도.dxf", "DXF (*.dxf);;PDF (*.pdf);;PNG (*.png)")
        if path:
            S.export_flat(self._sheet_values(sm), path, part_name=name); self.statusBar().showMessage(f"전개도 저장: {path}")

    def sm_check(self):
        import hutia_sheetmetal as S
        sm = self._sheet()
        if sm is None: return
        res = S.check(self._sheet_values(sm))
        QMessageBox.information(self, self.t("sm_check"), "\n".join(str(x) for x in res) if res else "문제 없음")

    # ───────── 부위 태그 · 말로 고치기(곽두팔 hutia_tags) ─────────
    def _tags(self):
        try:
            import hutia_tags as T
            return T
        except ImportError:
            return None

    def talk_edit(self):
        T = self._tags(); text = self.talk.text().strip()
        if not T or not text:
            return
        self.push_undo()
        try:
            r = T.command(self.doc, text, self.env)
        except Exception as e:
            self.undo_stack.pop(); self.statusBar().showMessage(f"말로 고치기: {e}"); return
        self.rebuild_all(); self.talk.clear()
        self.statusBar().showMessage(f"말로 고치기: {r.get('addr')} {r.get('old')} → {r.get('new')}" + (f" · {r['note']}" if r.get("note") else ""))

    def _cmd_changed(self, res):
        self.rebuild_all()
        if res.get("text"):  # AI 묶음 · 되돌리기 등은 입력줄이 사람 말로 만든 한 줄을 준다
            self.statusBar().showMessage("말로 고치기: " + res["text"])
        elif res.get("undo"):
            self.statusBar().showMessage("말로 고치기: 되돌렸습니다")
        elif res.get("addr"):
            self.statusBar().showMessage(f"말로 고치기: {res.get('addr')} {res.get('old')} → {res.get('new')}")

    def _lib_inserted(self, res):
        names = [p["name"] for p in self.doc["parts"]]
        if res.get("parts") and res["parts"][0] in names:
            self.cur_part = names.index(res["parts"][0])
        self.rebuild_all(reset=True)
        self.statusBar().showMessage(f"부품 라이브러리: 「{res.get('template', '')}」 넣음 — " + " · ".join(res.get("parts", [])))

    def show_library(self):
        if self.lib_panel is None:
            QMessageBox.information(self, "휴티아", "부품 라이브러리가 이 판에 들어 있지 않습니다."); return
        self.dock_lib.show(); self.dock_lib.raise_()

    # ───────── 시작 화면(처음 열 때) ─────────
    def example_path(self):
        here = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__)))
        p = os.path.join(here, "examples", "juicer_4parts.hutia")
        return p if os.path.exists(p) else None

    def show_start(self):
        d = StartDialog(self, self.settings)
        if d.exec() != QDialog.Accepted:
            return
        if d.choice == "example":
            p = self.example_path()
            self.file_open(p) if p else self.load_demo()
        elif d.choice == "new":
            self.file_new(); self.statusBar().showMessage("새 부품 — 부품 설계 탭에서 스케치나 돌출부터 시작하세요.")
        elif d.choice == "library":
            self.file_new(); self.show_library()

    def rename_tag(self, pi, fid):
        T = self._tags()
        f = self._feat(pi, fid)
        cur = (f.get("tag") or {}).get("key", f["name"])
        name, ok = QInputDialog.getText(self, "부위 이름 바꾸기", "부위 이름(말로 고칠 때 이 이름으로 찾습니다)", text=cur)
        if ok and name.strip():
            self.push_undo(); T.set_tag(self.doc, self.doc["parts"][pi]["name"], fid, name.strip()); self.rebuild_all()

    # ───────── 조립 ─────────
    def add_part(self):
        self.push_undo()
        self.doc["parts"].append(M.new_part(f"부품.{len(self.doc['parts']) + 1}"))
        self.cur_part = len(self.doc["parts"]) - 1
        self.rebuild_all(); self.statusBar().showMessage("새 부품을 넣었습니다 — 부품 설계 탭에서 작업을 더하세요.")

    def import_step(self, path=None):  # 바깥 CAD 넣기 — STEP · IGES · BREP · STL · glTF · CATIA V4/V5/V6 (hutia_formats, 곽두팔)
        import hutia_formats as HF
        return HF.import_any(self, path)

    def _two_parts(self, title):
        names = [p["name"] for p in self.doc["parts"]]
        if len(names) < 2:
            QMessageBox.information(self, "휴티아", "부품이 2개 이상 있어야 합니다."); return None
        a, ok = QInputDialog.getItem(self, title, "기준 부품(안 움직임)", names, 0, False)
        if not ok: return None
        b, ok = QInputDialog.getItem(self, title, "움직일 부품", names, 1, False)
        if not ok or a == b: return None
        return names.index(a), names.index(b)

    def _placed_solids(self):
        return [M.placed(p, b[0]) for p, b in zip(self.doc["parts"], self.built)]

    def asm_coax(self):
        ab = self._two_parts(self.t("coax"))
        if ab:
            self.push_undo(); M.add_mate(self.doc, "coaxial", *ab); self.rebuild_all()

    def asm_stack(self):
        ab = self._two_parts(self.t("stack"))
        if ab:
            self.push_undo(); M.add_mate(self.doc, "stack", *ab); self.rebuild_all()

    def asm_offset(self):
        ab = self._two_parts(self.t("offset"))
        if not ab: return
        g, ok = QInputDialog.getText(self, self.t("offset"), "윗면에서 띄울 거리(mm, 숫자 또는 =식)", text="5")
        if ok and g.strip():
            g = g.strip()
            try:
                val = g if g.startswith("=") else float(g)
                M.resolve(val, self.env)
            except Exception as e:
                QMessageBox.warning(self, "휴티아", f"거리 값을 읽지 못했습니다: {e}"); return
            self.push_undo(); M.add_mate(self.doc, "offset", *ab, val); self.rebuild_all()

    def asm_seat(self):
        ab = self._two_parts(self.t("seat"))
        if ab:
            import hutia_assembly as A
            self.push_undo(); A.add(self.doc, "seat", *ab); self.rebuild_all()

    def asm_interf(self):
        rep = M.interference_report(self._placed_solids())
        names = [p["name"] for p in self.doc["parts"]]
        lines = [f"{names[i]} ↔ {names[j]}: " + ("겹침 없음" if v < 1e-3 else f"겹침 {v:,.1f} mm³ ⚠") for i, j, v in rep]
        QMessageBox.information(self, self.t("interf"), "\n".join(lines) or "부품이 2개 이상 있어야 합니다.")

    def section_view(self):
        y, ok = QInputDialog.getDouble(self, self.t("section"), "자르는 위치 Y(mm) — 다시 누르면 꺼짐", 0, -5000, 5000, 2)
        if not ok: return
        self._section = None if getattr(self, "_section", None) == y else y
        saved = self.built
        if self._section is not None:
            self.built = [((M.E.section_cut(M.placed(p, b[0]), "XZ", y).translate((-p["placement"]["x"], -p["placement"]["y"], -p["placement"]["z"]))
                            if b[0] is not None and not M.turned(p["placement"]) else b[0]), b[1], b[2]) for p, b in zip(self.doc["parts"], saved)]
        self.refresh_view(); self.built = saved
        self.statusBar().showMessage("단면 보기" if self._section is not None else "단면 끔")

    # ───────── 도면 · 렌더 ─────────
    def _cur_solid(self):
        s = self.built[self.cur_part][0]
        if s is None:
            QMessageBox.information(self, "휴티아", "먼저 입체를 만드세요.")
        return s

    def drawing(self, kind):
        s = self._cur_solid()
        if s is None: return
        name = self.doc["parts"][self.cur_part]["name"]
        path, _ = QFileDialog.getSaveFileName(self, self.t("draw_" + kind), f"{name}.{kind}", f"{kind.upper()} (*.{kind})")
        if path:
            try:  # 주철민 자동 도면(정면 · 평면 · 단면 · 상세 + 치수 · 공차 · GD&T · 휴롬 표제란)
                import hutia_drawing_auto as DA
                DA.export_auto(self.doc, self.cur_part, path)
            except ImportError:
                try:  # 김호철 도면 모듈(구멍 · 반지름 · 단면 · 표제란)
                    import hutia_drawing as D
                    D.export_drawing(s, path, part_name=name, material=self.doc["parts"][self.cur_part].get("material", ""))
                except ImportError:
                    M.export_drawing(s, path, part_name=name)
            self.statusBar().showMessage(f"도면 저장: {path}")

    # ───────── 기구 운동(박철중 hutia_motion) ─────────
    def motion_drivers(self):
        """돌릴 부품: 문서에 「스크류」 · 「회전솔」이 있으면 모터 하나로(회전솔은 반대 방향), 없으면 지금 부품."""
        import hutia_motion as MO
        names = [p["name"] for p in self.doc["parts"]]
        drv = [d for d in MO.JUICER_DRIVERS if d["part"] in names]
        return drv or [{"part": names[self.cur_part], "ratio": 1.0}]

    def motion_study(self, drivers=None, steps=24, wait=False):
        """모터 한 바퀴 — 간섭 · 가장 좁은 틈. 따로 도는 스레드, 끝나면 결과 창 + 3D 에서 돌려 보이기. 결과는 doc["motion"] 에(저장됨)."""
        import threading
        import hutia_motion as MO
        if getattr(self, "_motion_job", None):
            return
        drivers = drivers or self.motion_drivers()
        doc, built = self.doc, self.built
        job = {"done": False, "res": None, "err": None, "k": 0, "n": steps}
        self._motion_job = job

        def work():
            try:
                job["res"] = MO.study(doc, built, drivers, steps=steps, progress=lambda k, n: job.update(k=k))
            except Exception as e:
                job["err"] = str(e) or type(e).__name__
            job["done"] = True
        self.statusBar().showMessage("기구 운동: " + ", ".join(d["part"] for d in drivers) + " 돌리는 중…")
        if wait:
            work(); self._motion_finish(job, doc); return job["res"]
        threading.Thread(target=work, daemon=True).start()
        t = QTimer(self); t.setInterval(250)

        def poll():
            if job["done"]:
                t.stop(); self._motion_finish(job, doc)
            else:
                self.statusBar().showMessage(f"기구 운동: {job['k']}/{job['n']}칸 재는 중…")
        t.timeout.connect(poll); t.start()

    def _motion_finish(self, job, doc):
        import hutia_motion as MO
        self._motion_job = None
        if job["err"]:
            self.statusBar().showMessage("✗ 기구 운동: " + job["err"].splitlines()[0]); return
        res = self.motion_last = job["res"]
        lines = MO.summary(res)
        if doc is self.doc:
            g = res["min_gap"]
            doc["motion"] = {"drivers": res["drivers"], "steps": res["steps"], "max_interf": res["max_interf"], "hits": res["hits"],
                             "contacts": res["contacts"], "min_gap": {k: g[k] for k in ("gap", "a", "b", "angle")}, "summary": lines}
        self.statusBar().showMessage(lines[1] + " · " + (lines[-2] if len(lines) > 2 else ""))
        self.statusBar().setStyleSheet(f"background:{'#fdecea' if res['max_interf'] > 0 else GREEN_L};")
        self.motion_play(res)
        if not getattr(self, "testing", False):
            QMessageBox.information(self, "기구 운동", "\n".join(lines))

    def motion_play(self, res, seconds=3.0, fps=30):
        """3D 에서 도는 부품을 한 바퀴 돌려 보인다(화면만, 문서는 그대로)."""
        names = [p["name"] for p in self.doc["parts"]]
        drv = {names.index(d["part"]): d for d in res["drivers"] if d["part"] in names}
        acts = [(a, drv[info[0]]) for a, info in self.pick_index.items() if info[0] in drv]
        n = max(1, int(seconds * fps)); state = {"k": 0}
        t = QTimer(self); t.setInterval(int(1000 / fps)); self._motion_timer = t

        def tick():
            k = state["k"] = state["k"] + 1
            ang = 360.0 * k / n
            for a, d in acts:
                x, y = d["axis"]; tr = vtk.vtkTransform()
                tr.Translate(x, y, 0); tr.RotateZ(ang * d["ratio"] if k < n else 0); tr.Translate(-x, -y, 0)
                a.SetUserTransform(tr)
            self.rw.Render()
            if k >= n:
                t.stop()
        t.timeout.connect(tick); t.start()

    def open_drafting(self):
        """주철민 도면 작업대(DraftingWindow). 도면 기록은 doc["drawings"] 에 부품 이름으로 하나씩 — 저장 때 창의 w.dw 를 옮겨 적는다."""
        if self._cur_solid() is None: return
        try:
            import hutia_drafting_ui as DU
        except ImportError:
            QMessageBox.information(self, "휴티아", "도면 작업대가 이 판에 들어 있지 않습니다."); return
        name = self.doc["parts"][self.cur_part]["name"]
        self.drafting_wins = [w for w in getattr(self, "drafting_wins", []) if w.isVisible()]
        for w in self.drafting_wins:
            if w.dw["part"] == name and w.doc is self.doc:
                w.raise_(); w.activateWindow(); return w
        old = next((d for d in self.doc.get("drawings", []) if d.get("part") == name), None)
        w = DU.DraftingWindow(self, self.doc, name, dw=copy.deepcopy(old) if old else None)
        self.drafting_wins.append(w); w.show()
        self.statusBar().showMessage(f"도면 작업대: {name} — [한 번에] 또는 정면도부터 · 저장하면 .hutia 에 같이 남습니다")
        return w

    def _sync_drawings(self):
        """열린 도면 창의 기록(w.dw)을 doc["drawings"] 에 옮겨 적는다(같은 부품이면 바꿔 넣기)."""
        for w in getattr(self, "drafting_wins", []):
            if w.doc is not self.doc:
                continue
            ds = self.doc.setdefault("drawings", [])
            ds[:] = [d for d in ds if d.get("part") != w.dw["part"]] + [copy.deepcopy(w.dw)]

    def drawing_asm(self):
        import hutia_drawing as D
        path, _ = QFileDialog.getSaveFileName(self, self.t("draw_asm"), "조립도.pdf", "PDF (*.pdf);;PNG (*.png);;SVG (*.svg);;DXF (*.dxf)")
        if path:
            D.export_assembly_drawing(self.doc, self.built, path); self.statusBar().showMessage(f"조립도 저장: {path}")

    def export_bom(self):
        import hutia_assembly as A
        path, _ = QFileDialog.getSaveFileName(self, self.t("bom"), "부품표.csv", "CSV (*.csv)")
        if path:
            A.bom_csv(A.bom(self.doc, self.built), path); self.statusBar().showMessage(f"부품표 저장: {path}")

    def export_asm_step(self):
        import hutia_assembly as A
        path, _ = QFileDialog.getSaveFileName(self, self.t("asm_step"), "조립.step", "STEP (*.step *.stp)")
        if path:
            A.export_step(self.doc, self.built, path); self.statusBar().showMessage(f"조립 STEP 저장: {path}")

    def render_png(self):
        s = self._cur_solid()
        if s is None: return
        path, _ = QFileDialog.getSaveFileName(self, self.t("render_png"), "render.png", "PNG (*.png)")
        if path:
            E.render_png(s, path, self.doc["parts"][self.cur_part].get("material", "스테인리스"))
            self.statusBar().showMessage(f"렌더 저장: {path}")

    # ───────── 파일 ─────────
    def file_new(self):
        self.push_undo(); self.doc = M.new_doc(); self.path = None; self.cur_part = 0; self.rebuild_all(reset=True)

    def file_open(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, self.t("open"), "", "휴티아 (*.hutia)")
        if not path: return
        try:
            doc = M.load(path)
        except Exception as e:
            QMessageBox.critical(self, "휴티아", str(e)); return
        self.push_undo(); self.doc = doc; self.path = path; self.cur_part = 0; self.rebuild_all(reset=True)
        nerr = sum(len(b[1]) for b in self.built)
        if nerr:
            self.statusBar().showMessage(f"⚠ 열었지만 오류 {nerr}개 — 빨간 작업에 마우스를 올려 이유를 보세요")

    def file_save(self):
        path = self.path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, self.t("save"), "part.hutia", "휴티아 (*.hutia)")
        if path:
            self._sync_drawings()
            M.save(self.doc, path); self.path = path; self.doc["_path"] = path; self.fill_tree(); self.statusBar().showMessage(f"저장: {path}")

    def file_export(self):
        s = self._cur_solid()
        if s is None: return
        path, _ = QFileDialog.getSaveFileName(self, self.t("export"), self.doc["parts"][self.cur_part]["name"] + ".step",
                                              "STEP (*.step *.stp);;IGES (*.igs *.iges);;STL (*.stl)")
        if path:
            M.export(s, path); self.statusBar().showMessage(f"내보냄: {path}")

    def load_demo(self):
        self.push_undo()
        import juicer_parts as J
        self.doc = J.add_mates(J.juicer_doc()); self.cur_part = 0; self.path = None
        self.doc["parts"][0]["material"] = "투명 트라이탄(연푸른)"
        self.rebuild_all(reset=True)

    # ───────── 창 하나만 찍기(전체 화면 캡처 안 씀) ─────────
    def save_window_shot(self, path):
        pm = self.grab()  # 이 창만
        w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(self.rw); w2i.ReadFrontBufferOff(); w2i.Update()
        img = w2i.GetOutput(); w, h, _ = img.GetDimensions()
        from vtkmodules.util.numpy_support import vtk_to_numpy
        arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(h, w, -1)[::-1].copy()
        qi = QImage(arr.data, w, h, arr.strides[0], QImage.Format_RGB888 if arr.shape[2] == 3 else QImage.Format_RGBA8888)
        p = QPainter(pm)
        tl = self.vtkw.mapTo(self, self.vtkw.rect().topLeft())
        p.drawImage(tl, qi.scaled(self.vtkw.width(), self.vtkw.height()))
        p.end()
        pm.save(path)
        return path


PNAMES_BY_TYPE = {("chamfer", "d"): "모따기 크기", ("hole", "d"): "구멍 지름", ("pattern", "d"): "구멍 지름", ("rib", "z0"): "시작 높이(빈칸=윗면)",
                  ("rib", "h"): "리브 높이", ("pattern", "r"): "배치 반지름", ("sweep", "z"): "나선 시작 높이"}
REF_KEYS = {"sketch", "profile", "path", "feature", "plane", "base", "axis"}
PNAMES = {"sketch": "스케치", "profile": "단면 스케치", "path": "길 스케치", "feature": "반복할 작업", "plane": "평면", "base": "기준",
          "axis": "축", "mid": "가운데 기준(1=예)", "reverse": "반대 방향(1=예)", "helix": "나선 길(1=예)", "frenet": "프레네(1=예)",
          "radius": "나선 반지름", "sections": "단면 스케치들", "ruled": "직선 연결(1=예)", "dx": "간격 X", "dy": "간격 Y", "dz": "간격 Z",
          "offset": "띄울 거리", "edges": "모서리",
          "w": "가로", "h": "세로/높이", "d": "지름", "depth": "돌출 길이", "draft": "구배 각", "x": "X", "y": "Y", "z": "Z(시작 높이)",
          "pts": "점 목록", "angle": "각도", "outer_r": "날 바깥 반지름", "core_r": "축 반지름", "pitch": "피치", "height": "높이",
          "cx": "중심 X", "cy": "중심 Y", "r": "반지름", "n": "개수", "start": "시작 각", "sel": "모서리 규칙(all · >Z 등)", "t": "두께",
          "open": "열 면", "dia": "바깥 지름", "hole": "나사 구멍 지름", "x0": "시작 X", "y0": "시작 Y", "x1": "끝 X", "y1": "끝 Y"}

STYLE = f"""
QMainWindow {{ background:#f4f7f5; }}
QMenuBar {{ background:{GREEN_D}; color:white; }} QMenuBar::item:selected {{ background:{GREEN}; }}
QTabBar::tab {{ background:#dfe9e2; padding:5px 16px; border:1px solid #c5d6ca; border-bottom:none; }}
QTabBar::tab:selected {{ background:{GREEN}; color:white; font-weight:bold; }}
QDockWidget::title {{ background:{GREEN}; color:white; padding:4px; }}
QTreeWidget {{ background:white; }} QTreeWidget::item:selected {{ background:#ffe0b2; color:black; }}
QToolButton:hover {{ background:{GREEN_L}; border-radius:6px; }}
"""


try:  # 틀 범위 지키기 — 파라미터 표 [확인](김일 2026-12-11)
    import hutia_param_range; hutia_param_range.install_class(Hutia)
except Exception:
    import traceback; traceback.print_exc()


class StartDialog(QDialog):
    """처음 열 때 고르는 세 가지: 예제 열기 · 새 부품 · 부품 라이브러리. 「시작할 때 보기」를 끄면 다음부터 안 뜬다."""
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("휴티아 시작"); self.choice = None; self.settings = settings
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 16); lay.setSpacing(10)
        head = QLabel(f"<span style='font-size:18pt; font-weight:bold; color:{GREEN_D}'>휴티아</span>"
                      "<br><span style='color:#555'>원액기 부품 3D 설계 — 무엇부터 할까요?</span>")
        lay.addWidget(head)
        for key, title, desc in (("example", "예제 열기", "착즙기 4부품(드럼 · 스트레이너 · 스크류 · 뚜껑)과 조립을 엽니다"),
                                 ("new", "새 부품", "빈 부품에서 스케치 · 돌출로 시작합니다"),
                                 ("library", "부품 라이브러리", "휴롬 부품 틀에 값만 넣어 바로 만듭니다")):
            b = QPushButton(f"{title}\n{desc}"); b.setObjectName("start_" + key); b.setMinimumSize(380, 58)
            b.setStyleSheet(f"QPushButton {{ text-align:left; padding:8px 14px; border:1px solid #c5d6ca; border-radius:8px; background:white; }}"
                            f"QPushButton:hover {{ background:{GREEN_L}; }}")
            b.clicked.connect(lambda _=False, k=key: self._pick(k)); lay.addWidget(b)
        self.again = QCheckBox("시작할 때 이 화면 보기"); self.again.setChecked(True); lay.addWidget(self.again)

    def _pick(self, key):
        self.choice = key; self.accept()

    def done(self, r):
        self.settings.setValue("start/show", self.again.isChecked())
        super().done(r)


def _step_patch():
    """0.5 부터 STEP 부품은 hutia_model 이 직접 읽는다(옛 시험 호환용으로만 남김)."""
    return None


def main():
    _step_patch()
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE); app.setFont(QFont("Malgun Gothic", 9))
    w = Hutia(); w.show()
    if "--demo" in sys.argv or "--shot" in sys.argv:
        w.load_demo()
    files = [a for a in sys.argv[1:] if a.endswith(".hutia")]
    for a in files:
        w.file_open(a)
    if not files and not any(a in sys.argv for a in ("--demo", "--shot", "--no-start")) \
            and str(w.settings.value("start/show", True)).lower() not in ("false", "0"):
        QTimer.singleShot(0, w.show_start)
    if "--shot" in sys.argv:  # 시험용: 예제를 띄우고 이 창만 찍고 끝낸다
        out = sys.argv[sys.argv.index("--shot") + 1]
        def shoot():
            w.save_window_shot(out); app.quit()
        QTimer.singleShot(2500, shoot)
    sys.exit(app.exec())


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # 역설계 맞춤 병렬(exe 로 묶었을 때 자식 프로세스가 앱을 다시 띄우지 않게)
    main()
