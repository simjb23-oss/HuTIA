# 카티아 V5 ↔ 휴티아 용어집 — 카티아에서 넘어온 사람이 「그거 휴티아에선 뭐지?」를 찾는 표(2026-12-11)
#   (김호철 2026-12-11 고침: 판금 조그 · 컷아웃 · 스탬프 · 비드 · 루버, 곡면 힐링 · 곡면 봉합 — 「없음」 → 실제 단추 키)
#   (김호철 2026-12-11 2차: 다중 단면 제거 → rloft, 용접 기호 · 구멍 표 · 좌굴 · 피로 줄 더함, 부분 단면 설명)
#   GLOSSARY: 항목 dict 목록(catia_en · catia_ko · hutia · key · wb · desc · status)
#   find(text) · tooltip(key) · to_markdown() · save_markdown()
#   status 는 불러올 때 소스를 직접 읽어 정한다 — 키가 소스에 있으면 「있음」, 키가 없으면 적어 둔 「약함」/「없음」.
#   key 꼴: 「pad_sk」 처럼 앱 단추 키 · objectName 그대로 / 「pd_pocket」 처럼 앞붙이(pd_ · pdm_ · thk_ · mate_ · pat_)가 붙는 단추
#           / 「gsd.fill」 처럼 「모듈.작업 키」(hutia_gsd.py · hutia_gsd_ui.py 안의 작업 이름)
import glob
import os
import re

SRC = os.path.dirname(os.path.abspath(__file__))
DOC_MD = os.path.join(os.path.dirname(SRC), "docs", "용어집.md")

WB_ORDER = ["공통", "스케치", "부품 설계", "곡면 설계", "자유 곡면", "조립", "기구학", "도면", "판금",
            "분석", "금형", "구조 해석", "지식설계", "배선", "가공", "렌더·기타"]

# (catia_en, catia_ko, 휴티아 이름, key, 작업대, 뜻, 키 없을 때 상태)
_ROWS = [
    # ── 공통 화면 ──
    ("Specification Tree", "스펙 트리", "스펙 트리", "tree", "공통", "왼쪽 작업 목록 — 두 번 눌러 고치기", None),
    ("Properties", "속성", "속성", "prop", "공통", "고른 작업의 치수 · 이름 창(오른쪽)", None),
    ("Workbench", "워크벤치", "작업대(위 탭)", "wb_sketch", "공통", "위 탭을 바꾸면 도구 줄이 바뀜", None),
    ("Update", "업데이트", "적용(다시 만들기)", "apply", "공통", "고친 값으로 모델을 다시 만듦", None),
    ("Undo", "실행 취소", "되돌리기", "undo", "공통", "Ctrl+Z", None),
    ("Redo", "다시 실행", "다시 하기", "redo", "공통", "Ctrl+Y", None),
    ("New", "새로 만들기", "새로 만들기", "new", "공통", "새 문서", None),
    ("Open", "열기", "열기(.hutia)", "open", "공통", "휴티아 문서 열기", None),
    ("Save", "저장", "저장(.hutia)", "save", "공통", "휴티아 문서 저장", None),
    ("Save As STEP/IGES", "다른 이름으로 저장(STEP)", "내보내기(STEP·IGES·STL)", "export", "공통", "바깥 CAD 형식으로 내보내기", None),
    ("Hide/Show", "숨기기/표시", "숨기기/보이기", "hide", "공통", "고른 것 감추기 · 다시 보이기", None),
    ("Delete", "삭제", "지우기", "delete", "공통", "고른 작업 지우기", None),
    ("Deactivate", "비활성화", "끄기/켜기", "suppress", "공통", "작업을 지우지 않고 잠시 끔", None),
    ("Isometric View", "등각 보기", "등각", "iso", "공통", "3D 비스듬한 보기", None),
    ("Front View (3D)", "정면 보기", "정면", "front", "공통", "3D 화면을 정면에서", None),
    ("Top View", "평면 보기", "윗면", "top", "공통", "3D 화면을 위에서", None),
    ("Right View", "우측면 보기", "옆면", "side", "공통", "3D 화면을 옆에서", None),
    ("Fit All In", "전체 보기", "화면 맞춤", "fit", "공통", "모든 것을 화면에 맞춤", None),
    ("Shading with Edges", "모서리 포함 음영", "모서리 보기", "edges", "공통", "모서리 선 켜기 · 끄기", None),
    ("Selection Filter (Face/Edge/Vertex)", "선택 필터", "면 · 모서리 · 꼭짓점 고르기", "sel_face", "공통", "3D 에서 무엇을 고를지 정함", None),
    ("Tools > Options", "도구 > 옵션", "옵션", "options.OptionsDialog", "공통", "마우스 방식 · 배경 · 자동 저장 등", None),
    ("Power Input", "명령 입력줄", "말로 고치기", "talk", "공통", "글로 명령 — 예: 드럼 벽 두께 4로", None),
    ("Apply Material", "재질 적용", "재질", "material", "공통", "부품 재질 · 밀도", None),
    ("Compass", "컴퍼스", "나침반", "compass", "공통", "끌어서 부품 옮기기 · 돌리기", None),
    ("Catalog Browser", "카탈로그 브라우저", "부품 라이브러리", "library.LibraryPanel", "공통", "표준 부품 틀을 끌어 놓기", None),
    ("Insert Existing Component (STEP)", "기존 부품 삽입", "바깥 CAD 넣기", "import_step", "공통", "STEP 등 바깥 파일 넣기", None),
    ("Macro (VBA)", "매크로", "(없음 — 파이썬 직접)", None, "공통", "기록 매크로는 없음, 파이썬 모듈로 대신", "약함"),
    # ── 스케치 ──
    ("Sketcher", "스케처", "새 스케치", "sketch_new", "스케치", "평면에 2D 단면 그리기", None),
    ("Positioned Sketch", "위치 지정 스케치", "면 위 스케치", "sketch_face", "스케치", "고른 면 위에 스케치", None),
    ("Exit Workbench", "워크벤치 나가기", "스케치 나가기", "exit", "스케치", "스케치 마치고 3D 로", None),
    ("Profile", "프로파일", "프로파일(이어 그리기)", "sketch.line", "스케치", "선 · 호를 이어 그림", None),
    ("Line", "선", "선", "sketch.line", "스케치", "두 점 직선", None),
    ("Rectangle", "사각형", "사각형", "sketch.rect", "스케치", "두 구석으로 사각형", None),
    ("Circle", "원", "원", "sketch.circle", "스케치", "중심 · 반지름", None),
    ("Three Point Arc", "3점 호", "호", "sketch.arc", "스케치", "호 그리기", None),
    ("Spline", "스플라인", "스플라인", "sketch.spline", "스케치", "점을 지나는 매끈한 곡선", None),
    ("Elongated Hole", "장공", "슬롯", "upto.slot_tool", "스케치", "가운데 두 점 · 반지름의 긴 구멍 모양", None),
    ("Hexagon / Polygon", "다각형", "다각형", "upto.polygon_tool", "스케치", "정다각형", None),
    ("Corner", "코너", "코너", "upto.corner_tool", "스케치", "두 선을 반지름으로 둥글게", None),
    ("Chamfer (Sketch)", "모따기(스케치)", "모따기", "upto.chamfer_tool", "스케치", "두 선을 비스듬히 자름", None),
    ("Quick Trim", "빠른 자르기", "빠른 자르기", "sketch.trim", "스케치", "눌러서 선 조각 지우기", None),
    ("Trim / Extend", "자르기/늘이기", "늘이기", "sketch.extend", "스케치", "선을 다른 선까지", None),
    ("Mirror (Sketch)", "대칭(스케치)", "미러", "sketch.mirror", "스케치", "축에 대칭 복사", None),
    ("Rectangular Pattern (Sketch)", "직선 패턴(스케치)", "직선 패턴", "sketch.pattern_linear", "스케치", "스케치 요소 줄 복사", None),
    ("Circular Pattern (Sketch)", "원형 패턴(스케치)", "원형 패턴", "sketch.pattern_circular", "스케치", "스케치 요소 원 둘레 복사", None),
    ("Project 3D Elements", "3D 요소 투영", "3D 요소 투영", "cst_project", "스케치", "3D 모서리를 스케치로 끌어옴", None),
    ("Construction Element", "구성 요소", "(보조선 없음)", None, "스케치", "보조선 전용 꼴은 아직 없음", "없음"),
    ("Axis (Sketch)", "축(스케치)", "축(스케치)", "sketch.axis", "스케치", "회전 · 그루브의 축으로 쓰는 선", "약함"),
    ("Constraint", "구속", "구속", "cst_toggle", "스케치", "치수 · 기하 구속(끄기 · 켜기)", None),
    ("Auto Constraint", "자동 구속", "자동 구속", "cst_auto", "스케치", "그리면서 수평 · 일치 등을 자동으로", None),
    ("Snap to Point (Grid)", "그리드 스냅", "격자 붙기", "cst_grid", "스케치", "격자 점에 붙여 그림", None),
    ("Coincidence", "일치", "일치", "sketch.coincident", "스케치", "두 점(점과 선)이 한 곳", None),
    ("Horizontal", "수평", "수평", "sketch.horizontal", "스케치", "선을 가로로", None),
    ("Vertical", "수직", "수직", "sketch.vertical", "스케치", "선을 세로로", None),
    ("Parallelism", "평행", "평행", "sketch.parallel", "스케치", "두 선 평행", None),
    ("Perpendicularity", "직각", "직각", "sketch.perpendicular", "스케치", "두 선 직각", None),
    ("Tangency", "접합", "접함", "sketch.tangent", "스케치", "선 · 원이 매끈하게 닿음", None),
    ("Concentricity", "동심", "동심", "sketch.concentric", "스케치", "두 원 중심이 같음", None),
    ("Symmetry (Constraint)", "대칭 구속", "대칭", "sketch.symmetric", "스케치", "축에 대해 대칭", None),
    ("Equal (Length/Radius)", "같음", "같은 길이 · 같은 반지름", "sketch.equal", "스케치", "길이 · 반지름을 같게", None),
    ("Fix", "고정", "고정", "sketch.fixed", "스케치", "점을 움직이지 않게", None),
    ("Dimension (Length/Distance)", "치수 구속", "길이 · 거리", "sketch.distance", "스케치", "길이 · 거리 · 각도 · 반지름 값", None),
    ("Over-constrained", "과구속", "부딪히는 구속", "cst_conf_head", "스케치", "서로 어긋나는 구속 표시", None),
    # ── 부품 설계 ──
    ("Part Design", "파트 디자인", "부품 설계", "wb_part", "부품 설계", "입체 부품 작업대", None),
    ("Part", "파트", "부품", "add_part", "부품 설계", "부품 하나(문서 안 여러 개)", None),
    ("Body", "바디", "바디", "pd_mb_body", "부품 설계", "작업이 쌓이는 입체 덩어리", None),
    ("Boolean (Add/Remove/Intersect)", "불리언", "불리언", "pd_mb_bool", "부품 설계", "바디끼리 더하기 · 빼기 · 교차", None),
    ("Publication", "퍼블리케이션", "공개", "pd_mb_pub", "부품 설계", "면 · 모서리를 이름 붙여 밖에 공개", None),
    ("Pad", "패드", "돌출", "pad_sk", "부품 설계", "스케치를 밀어 올려 입체", None),
    ("Pocket", "포켓", "포켓", "pd_pocket", "부품 설계", "단면을 안으로 밀어 파냄", None),
    ("Shaft", "샤프트", "회전", "rev_sk", "부품 설계", "단면을 축 둘레로 돌려 입체", None),
    ("Groove", "그루브", "그루브", "pd_groove", "부품 설계", "단면을 돌려 깎아냄", None),
    ("Hole", "홀", "구멍", "hole", "부품 설계", "드릴 구멍", None),
    ("Thread / Tap", "나사산/탭", "나사산 구멍", "pd_thread_hole", "부품 설계", "나사 구멍(호칭 · 깊이)", None),
    ("Rib", "리브(스윕)", "스윕", "sweep", "부품 설계", "단면을 중심 곡선 따라 쓸어 입체 — 휴티아 「리브」와 다름!", None),
    ("Slot", "슬롯(스윕 컷)", "(없음 — 스윕 뒤 빼기)", None, "부품 설계", "단면을 곡선 따라 쓸어 파냄", "약함"),
    ("Stiffener", "보강대", "리브", "rib", "부품 설계", "얇은 보강 벽 — 카티아 Rib 과 헷갈리지 말 것", None),
    ("Multi-sections Solid", "다중 단면 솔리드", "로프트", "loft", "부품 설계", "여러 단면을 이어 입체", None),
    ("Removed Multi-sections Solid", "다중 단면 제거", "다중 단면 제거", "rloft", "부품 설계", "단면들을 이어 파냄(용기 안쪽 · 호퍼 깔때기) — [로프트] 옆 단추", None),
    ("Edge Fillet", "모서리 필렛", "필렛", "fillet", "부품 설계", "모서리를 R 로 둥글게", None),
    ("Variable Radius Fillet", "가변 반경 필렛", "변수 필렛", "pd_vfillet", "부품 설계", "시작 · 끝 R 이 다른 필렛", None),
    ("Face-Face Fillet", "면-면 필렛", "면-면 필렛", "thk_ffillet", "부품 설계", "이웃 아닌 두 면 사이를 R 로", None),
    ("Tritangent Fillet", "3접선 필렛", "3접선 필렛", "thk_tfillet", "부품 설계", "세 면에 닿는 R(가운데 면을 없앰)", None),
    ("Chamfer", "모따기", "모따기", "chamfer", "부품 설계", "모서리를 비스듬히", None),
    ("Draft Angle", "구배", "빼기 구배", "draft", "부품 설계", "금형 빼기용 기울기", None),
    ("Shell", "쉘", "속 비우기", "shell", "부품 설계", "면을 열고 속을 비워 두께만", None),
    ("Variable Thickness Shell", "가변 두께 쉘", "두께 다른 쉘", "vshell", "부품 설계", "면마다 두께가 다른 쉘", None),
    ("Thickness", "두께", "두께 주기", "pd_thickness", "부품 설계", "고른 면에 두께를 붙이거나 깎음", None),
    ("Remove Face", "면 제거", "면 지우기", "pd_remove_face", "부품 설계", "면을 지우고 이웃 면으로 메움", None),
    ("Rectangular Pattern", "직사각형 패턴", "직선 패턴", "pd_lpattern", "부품 설계", "방향으로 간격 · 개수 반복", None),
    ("Circular Pattern", "원형 패턴", "원형 패턴", "pd_cpattern", "부품 설계", "축 둘레로 반복", None),
    ("User Pattern", "사용자 패턴", "사용자 패턴", "pdm_upattern", "부품 설계", "점 목록마다 복사", None),
    ("Mirror", "미러", "대칭", "pd_mirror", "부품 설계", "평면에 대칭 복사", None),
    ("Split", "분할", "분할", "pdm_split", "부품 설계", "평면으로 잘라 한쪽만", None),
    ("Thick Surface", "두꺼운 곡면", "두껍게", "thk_thick", "부품 설계", "곡면에 두께를 주어 입체", None),
    ("Close Surface", "곡면 닫기", "입체로", "gsd.solid", "부품 설계", "닫힌 곡면을 입체로 채움", None),
    ("Sew Surface", "곡면 봉합", "곡면 꿰매기", "heal.sew_surface", "부품 설계", "곡면으로 입체를 덧붙이거나 깎음(곡면 설계 › 꿰매기)", None),
    ("Translation (Body)", "이동", "바디 옮기기", "pdm_move_body", "부품 설계", "몸 전체 옮기기", None),
    ("Rotation (Body)", "회전 이동", "바디 옮기기(돌리기)", "pdm_move_body", "부품 설계", "몸 전체를 축 둘레로", None),
    ("Scaling", "배율", "바디 옮기기(배율)", "pdm_move_body", "부품 설계", "크기 배율", None),
    ("Remove Lump", "덩어리 제거", "덩어리 지우기", "pdm_remove_lump", "부품 설계", "떨어진 작은 조각 지우기", None),
    ("Point (Reference)", "점(참조)", "기준점", "pdm_datum_point", "부품 설계", "좌표로 기준점", None),
    ("Line (Reference Axis)", "선(참조 축)", "기준 축", "pdm_datum_axis", "부품 설계", "점 + 방향으로 기준 축", None),
    ("Plane", "평면", "기준면", "datum", "부품 설계", "띄움 · 각도로 기준 평면", None),
    ("Up to Next", "다음까지", "다음 면까지", "upto.next", "부품 설계", "패드 · 포켓 끝 조건", None),
    ("Up to Last", "마지막까지", "마지막 면까지", "upto.last", "부품 설계", "패드 · 포켓 끝 조건", None),
    ("Up to Surface", "곡면까지", "끝 면(고른 면까지)", "upto.until_face", "부품 설계", "고른 면까지 돌출", None),
    ("Parameter", "파라미터", "파라미터 표", "params", "부품 설계", "이름 붙은 값 — 치수에 이름으로 씀", None),
    ("Formula", "수식", "파라미터 표(식)", "params", "부품 설계", "치수칸에 식(W/2 등)", None),
    ("Power Copy", "파워 카피", "파워카피", "pd_pc_make", "부품 설계", "작업 묶음을 틀로 저장", None),
    ("Instantiate (Power Copy / UDF)", "인스턴스화", "틀 넣기", "pd_pc_insert", "부품 설계", "만든 틀을 다른 자리에 넣기", None),
    ("User Feature (UDF)", "사용자 피처", "사용자 피처", "udf", "부품 설계", "속을 감춘 틀 작업", None),
    ("Reorder", "순서 변경", "트리 끌어 옮기기", None, "부품 설계", "스펙 트리에서 끌어 순서 바꿈(단추 없음)", "약함"),
    ("Define In Work Object", "작업 개체 정의", "(없음)", None, "부품 설계", "중간 작업까지만 보기", "없음"),
    ("Helix Solid (Spring)", "나선 솔리드", "스크류 나선", "screw", "부품 설계", "착즙 스크류 같은 나선 입체", None),
    ("Snap Fit (Plastic)", "스냅핏", "스냅핏", "snap", "부품 설계", "걸림 고리 — 카티아엔 기본 명령 없음", None),
    ("Screw Boss", "나사 보스", "나사 보스", "mboss", "부품 설계", "사출품 나사 기둥", None),
    # ── 곡면 설계(GSD) ──
    ("Generative Shape Design", "곡면 설계(GSD)", "곡면 설계", "dock_gsd", "곡면 설계", "곡면 · 와이어 작업대", None),
    ("Geometrical Set", "형상 세트", "곡면 세트", "dock_gsd", "곡면 설계", "곡면 · 선 · 점을 묶는 폴더", None),
    ("Extrude", "돌출(곡면)", "돌출 곡면", "gsd.extrude", "곡면 설계", "선을 밀어 곡면", None),
    ("Revolve (Surface)", "회전(곡면)", "(없음 — 입체 회전만)", None, "곡면 설계", "선을 돌려 곡면", "약함"),
    ("Sweep", "스윕", "쓸기", "gsd.sweep", "곡면 설계", "단면을 길잡이 따라 쓸어 곡면", None),
    ("Fill", "채우기", "채우기", "gsd.fill", "곡면 설계", "닫힌 경계 안을 곡면으로", None),
    ("Multi-sections Surface", "다중 단면 곡면", "다중 단면 곡면", "gsd.multisec", "곡면 설계", "단면 여러 개를 이은 곡면", None),
    ("Blend", "블렌드", "잇기", "gsd.blend", "곡면 설계", "두 곡면 끝을 매끈하게 이음", None),
    ("Join", "결합", "붙이기", "gsd.join", "곡면 설계", "곡면들을 하나로", None),
    ("Trim", "트림", "자르기", "gsd.trim", "곡면 설계", "서로 잘라 남길 쪽만", None),
    ("Split (Surface)", "분할(곡면)", "나누기", "gsd.split", "곡면 설계", "곡면을 다른 요소로 자름", None),
    ("Extrapolate", "연장", "늘이기", "gsd.extend", "곡면 설계", "곡면 끝을 늘림", None),
    ("Offset", "오프셋", "곡면 띄우기", "gsd.offset", "곡면 설계", "곡면을 일정 거리 띄움", None),
    ("Shape Fillet", "형상 필렛", "면 이음 필렛", "gsd.fillet2", "곡면 설계", "두 곡면 사이 필렛", None),
    ("Boundary", "경계", "경계 나누기", "gsd.split_edge", "곡면 설계", "곡면 경계 선 다루기", None),
    ("Point", "점", "점", "gsd.point", "곡면 설계", "좌표 · 선 위 · 비율로 점", None),
    ("Line (Wireframe)", "선(와이어)", "선", "gsd.line", "곡면 설계", "점-점 · 방향 등으로 선", None),
    ("Plane (Wireframe)", "평면(와이어)", "평면", "gsd.plane", "곡면 설계", "띄움 · 각도 · 세 점 평면", None),
    ("3D Curve / Spline", "3D 곡선", "3D 스플라인", "gsd.spline", "곡면 설계", "공간 스플라인", None),
    ("Helix", "헬릭스", "나선", "gsd.helix", "곡면 설계", "피치 · 높이 나선 선", None),
    ("Projection", "투영", "투영", "gsd.project", "곡면 설계", "선을 곡면에 투영", None),
    ("Intersection", "교차", "교차선", "gsd.intersect", "곡면 설계", "두 요소가 만나는 선", None),
    ("Translate", "이동", "옮기기", "gsd.translate", "곡면 설계", "요소 사본 옮기기", None),
    ("Rotate", "회전", "돌리기", "gsd.rotate", "곡면 설계", "요소 사본 돌리기", None),
    ("Symmetry", "대칭", "대칭", "gsd.symmetry", "곡면 설계", "요소 사본 대칭", None),
    ("Scaling (Surface)", "배율(곡면)", "크기", "gsd.scale", "곡면 설계", "요소 사본 배율", None),
    ("Sphere / Cylinder (Surface)", "구 · 원통 곡면", "(없음)", None, "곡면 설계", "기본 곡면 도형", "없음"),
    ("Healing", "힐링", "힐링", "heal.heal", "곡면 설계", "틈(≤ 허용값)을 메워 한 껍질로 꿰매고 뒤틀린 모서리 · 면을 고침", None),
    ("Isolate / Import Surface", "곡면 가져오기", "곡면 넣기", "gsd.import", "곡면 설계", "STEP 겉면을 곡면 세트로", None),
    # ── 자유 곡면(FreeStyle) ──
    ("FreeStyle", "프리스타일", "제어점 고치기", "freestyle", "자유 곡면", "자유 곡면 작업대", None),
    ("Control Points", "제어점", "제어점 고치기", "freestyle", "자유 곡면", "곡면 제어점을 끌어 모양 고침", None),
    ("Converter Wizard (Order)", "차수 변환", "차수 올리기", None, "자유 곡면", "제어점 창 안 단추(키 없음)", "약함"),
    ("Styling Fillet (G2)", "스타일 필렛", "G2 필렛", "g2fillet", "자유 곡면", "곡률까지 이어지는 필렛", None),
    ("Smooth Loft", "매끈 로프트", "곡면 로프트", "skin", "자유 곡면", "단면을 매끈한 곡면 입체로", None),
    ("Highlight / Reflection Lines", "반사선", "제브라", "zebra", "자유 곡면", "줄무늬로 매끈함 보기", None),
    ("Connect Checker", "연결 검사", "이음 검사", "cont", "자유 곡면", "G0 · G1 · G2 이음 색", None),
    ("Surface Curvature Analysis", "곡면 곡률 분석", "곡률 색", "curv", "자유 곡면", "곡률을 색으로", None),
    # ── 조립 ──
    ("Assembly Design", "어셈블리 디자인", "조립", "wb_asm", "조립", "부품을 모아 구속하는 작업대", None),
    ("Product", "프로덕트", "조립 문서", "wb_asm", "조립", "부품 · 하위 조립을 묶은 것", None),
    ("Insert New Part", "새 파트 삽입", "새 부품(조립 안)", "ins_new", "조립", "조립 안에서 새 부품", None),
    ("Insert Existing Component", "기존 컴포넌트 삽입", "STEP · .hutia 넣기", "ins_step", "조립", "바깥 부품 넣기", None),
    ("Insert New Product (Sub-assembly)", "새 프로덕트 삽입", "하위 조립 만들기", "grp_make", "조립", "고른 부품을 하위 조립으로", None),
    ("Replace Component", "컴포넌트 교체", "다른 STEP 으로 바꾸기", "replace", "조립", "부품을 다른 파일로 바꿈", None),
    ("Edit in Context", "컨텍스트 편집", "조립 안 편집(돌아가기)", "ctx_back", "조립", "조립 화면에서 부품 고치기", None),
    ("Fix Component", "고정", "고정", "mate_fix", "조립", "부품을 바닥에 고정", None),
    ("Fix Together", "함께 고정", "(없음)", None, "조립", "여러 부품을 한 덩어리로", "약함"),
    ("Coincidence Constraint", "일치 구속", "일치", "mate_coin", "조립", "두 면 한 평면 · 두 원통 같은 축", None),
    ("Coaxiality (Axis Coincidence)", "축 일치", "같은 축", "coax", "조립", "두 원통 축을 맞춤", None),
    ("Contact Constraint", "접촉 구속", "접촉", "mate_contact", "조립", "두 면이 마주 닿음", None),
    ("Offset Constraint", "오프셋 구속", "거리", "mate_dist", "조립", "두 면 사이 거리", None),
    ("Angle Constraint", "각도 구속", "각도", "mate_angle", "조립", "두 요소 사이 각도", None),
    ("Manipulation", "조작", "옮기기(나침반 · 한 칸씩)", "compass", "조립", "부품을 손으로 옮기기", None),
    ("Snap", "스냅", "스냅 칸(mm)", "snap", "조립", "옮길 때 칸 단위", None),
    ("Explode", "분해", "분해도", "explode", "조립", "부품을 벌려 보기", None),
    ("Clash", "간섭", "전체 간섭", "interf_all", "조립", "부품끼리 겹침 찾기(빨강)", None),
    ("Sectioning (DMU)", "단면(DMU)", "단면", "section", "조립", "평면으로 잘라 속 보기", None),
    ("Reuse Pattern", "패턴 재사용", "구멍 따라", "pat_holes", "조립", "구멍 패턴마다 부품 놓기", None),
    ("Multi-Instantiation", "다중 인스턴스", "여러 개 놓기", "inst_add", "조립", "같은 부품 여러 개", None),
    ("Circular Pattern (Assembly)", "원형 패턴(조립)", "원형", "pat_circ", "조립", "부품을 축 둘레로 반복", None),
    ("Rectangular Pattern (Assembly)", "직선 패턴(조립)", "직선", "pat_lin", "조립", "부품을 방향으로 반복", None),
    ("Symmetry (Assembly)", "대칭(조립)", "대칭", "pat_mirror", "조립", "부품을 면에 대칭", None),
    ("Bill of Material", "부품 목록(BOM)", "부품표(BOM)", "bom", "조립", "품번 · 수량 · 무게 표", None),
    ("Degrees of Freedom", "자유도", "자유도", "dof", "조립", "부품이 아직 움직일 수 있는 방향", None),
    ("Load / Unload (Cache)", "로드/언로드", "불러오기 · 내려놓기", "ext_load", "조립", "큰 조립에서 부품 잠시 내림", None),
    ("Manipulate with Constraints", "구속 유지 이동", "움직여 보기", "motion", "조립", "구속 따라 움직이며 겹침 훑기", None),
    # ── 기구학(DMU Kinematics) ──
    ("DMU Kinematics", "DMU 키네마틱스", "기구학", "kin_add", "기구학", "조인트 · 구동 · 움직이며 간섭", None),
    ("Mechanism", "메커니즘", "조인트 목록", "kin_list", "기구학", "조인트 묶음", None),
    ("Revolute Joint", "회전 조인트", "회전", "kin.revolute", "기구학", "축 둘레로 돎", None),
    ("Prismatic Joint", "직선 조인트", "미끄럼", "kin.prismatic", "기구학", "한 방향으로 미끄러짐", None),
    ("Cylindrical Joint", "원통 조인트", "원통", "kin.cylindrical", "기구학", "돌고 미끄러짐", None),
    ("Screw Joint", "나사 조인트", "나사", "kin.screw", "기구학", "돌면 피치만큼 나감", None),
    ("Gear Joint", "기어 조인트", "기어", "kin.gear", "기구학", "두 회전을 비율로 묶음", None),
    ("Rack Joint", "랙 조인트", "랙", "kin.rack", "기구학", "회전-직선을 묶음", None),
    ("Rigid Joint", "고정 조인트", "붙음(구속→조인트 제안)", "kin2.rigid", "기구학", "두 부품을 한 몸으로", None),
    ("Planar Joint", "평면 조인트", "(제안만)", None, "기구학", "평면 위 미끄럼 — 조인트 종류엔 없음", "약함"),
    ("Assembly Constraints Conversion", "구속 변환", "구속→조인트", "kin_conv", "기구학", "조립 구속을 조인트로 바꿈", None),
    ("Simulation with Commands", "명령으로 시뮬레이션", "구동", "kin_run", "기구학", "값을 칸마다 바꾸며 움직임", None),
    ("Simulation with Laws", "법칙으로 시뮬레이션", "법칙 구동", "kin_law_run", "기구학", "시간 식으로 구동", None),
    ("Formula (Kinematic Law)", "법칙 수식", "법칙 넣기", "kin_law_set", "기구학", "360*t 같은 식", None),
    ("Joint Limits", "조인트 한계", "한계 정하기", "kin_lim", "기구학", "최소 · 최대 값", None),
    ("Sensors", "센서", "점 고르기", "kin_sensor", "기구학", "움직이는 점 따라 재기", None),
    ("Trace / Graph", "궤적 · 그래프", "그래프", "kin_graph", "기구학", "센서 값 그래프", None),
    ("Swept Volume", "스웹트 볼륨", "쓸고 간 부피", "kin_swept", "기구학", "움직이며 지나간 공간", None),
    ("Compile Simulation (Video)", "시뮬레이션 컴파일", "영상 저장", "kin_video", "기구학", "움직임을 영상으로", None),
    # ── 도면 ──
    ("Drafting", "드래프팅", "도면 작업대", "drafting", "도면", "2D 도면 작업대", None),
    ("Front View", "정면도", "정면도", "drafting.front", "도면", "기준 뷰", None),
    ("Projection View", "투상도", "투상도", "drafting.projection", "도면", "정면도에서 위 · 옆 투상", None),
    ("Section View", "단면도", "단면도", "drafting.section", "도면", "자른 면 보기", None),
    ("Detail View", "상세도", "상세도", "drafting.detail", "도면", "부분 확대", None),
    ("Auxiliary View", "보조 투상도", "보조 투상도", "drafting.auxiliary", "도면", "비스듬한 면 바로 보기", None),
    ("Broken View", "브로큰 뷰", "깨진 뷰", "drafting_more.break", "도면", "긴 부품 가운데를 줄임", None),
    ("Breakout View", "브레이크아웃 뷰", "부분 단면", "drafting_more.breakout", "도면", "일부만 파서 속 보기 — 깊이 「구멍」 = 구멍 축까지, [부분 단면 고치기]로 하나씩", None),
    ("Dimension", "치수", "치수", "drafting_more.g_dim", "도면", "치수 넣기", None),
    ("Generate Dimensions", "치수 생성", "치수 자동 생성", "drafting.generate_dimensions", "도면", "3D 에서 치수 끌어오기", None),
    ("Extension Line", "치수 보조선", "치수 보조선", "drafting_more.g_ext", "도면", "보조선", None),
    ("Title Block (Frame)", "표제란", "표제란", "drafting.frame_title_block", "도면", "테두리 · 표제란", None),
    ("BOM (Drawing)", "도면 부품표", "부품표(BOM)", "drawing.bom_table", "도면", "도면 안 BOM 표", None),
    ("Balloon", "벌룬", "벌룬(자동 도면)", "drawing_auto.balloons", "도면", "부품 번호 동그라미", None),
    ("Geometrical Tolerance", "기하 공차", "기하 공차", "drawing_auto.gdt_frame", "도면", "GD&T 틀", None),
    ("Roughness Symbol", "표면 거칠기", "표면 거칠기", "drawing_auto.roughness_symbol", "도면", "거칠기 기호", None),
    ("Area Fill (Hatching)", "해칭", "해칭", "drawing_auto.hatch_lines", "도면", "단면 빗금", None),
    ("Datum Feature", "데이텀", "데이텀 기호", "drawing_auto.datum_symbol", "도면", "기준 기호", None),
    ("Assembly Drawing", "조립도", "조립도", "draw_asm", "도면", "조립 도면", None),
    ("Save As DXF", "DXF 저장", "빠른 도면 DXF", "draw_dxf", "도면", "DXF 로 내보내기", None),
    ("Print (PDF)", "인쇄(PDF)", "빠른 도면 PDF", "draw_pdf", "도면", "PDF 로 내보내기", None),
    ("Weld Symbol", "용접 기호", "용접 기호", "drafting_annot.weld", "도면", "필렛 · V · 베벨 · I · 점 · 플러그 · 심, 화살표 쪽은 기선 아래(KS B 0052)", "없음"),
    ("Hole Table", "홀 테이블", "구멍 표", "drafting_annot.hole_table", "도면", "뷰의 구멍마다 기호(A1 …) · X · Y · 지름 · 깊이 표 — 3D 를 고치면 따라 바뀜", "없음"),
    # ── 판금 ──
    ("Generative Sheetmetal Design", "판금 설계", "판금", "wb_sheet", "판금", "판금 작업대", None),
    ("Wall", "벽", "새 판금 부품", "sm_new", "판금", "기본 판(두께 · R)", None),
    ("Flange", "플랜지", "플랜지", "sm_flange", "판금", "모서리를 접어 올림", None),
    ("Hem", "헴", "헴(단추 없음)", "sheetmetal.add_hem", "판금", "끝을 접어 겹침 — 함수만 있음", None),
    ("Bend Relief", "벤드 릴리프", "릴리프", "sheetmetal.set_relief", "판금", "접힘 끝 따내기 — 함수만 있음", None),
    ("Jog", "조그", "조그", "sm_jog", "판금", "판을 계단처럼 Z자로 두 번 꺾음(펼친 길이 자동)", None),
    ("Cut Out", "컷아웃", "컷아웃", "sm_cutout", "판금", "바닥판 · 플랜지 벽에 원 · 사각 · 장공 뚫기(펼친 모양에도 같은 자리)", None),
    ("Stamp", "스탬프", "엠보스", "sm_emboss", "판금", "눌러 찍는 모양(사각 · 원 엠보스)", None),
    ("Bead", "비드", "비드", "sm_bead", "판금", "보강 줄무늬(긴 둥근끝 돌출)", None),
    ("Louver", "루버", "루버", "sm_louver", "판금", "환기 루버(한 긴 변이 붙은 들린 혀)", None),
    ("Unfold", "펼치기", "전개도", "sm_flat", "판금", "판을 평평하게 펼침", None),
    ("Flat Pattern", "전개도", "전개도", "sm_flat", "판금", "펼친 모양 · 크기", None),
    ("Sheet Metal Check (K-factor)", "판금 검사", "판금 검사", "sm_check", "판금", "R · 두께 · 굽힘 검사", None),
    # ── 분석 ──
    ("Draft Analysis", "구배 분석", "구배 지도", "pd_draft_map", "분석", "빼기 방향에 대한 구배 색", None),
    ("Curvature Analysis", "곡률 분석", "곡률 색", "curv", "분석", "곡률을 색으로", None),
    ("Thickness Analysis", "두께 분석", "살두께 분석", "dock_th", "분석", "살두께를 색으로", None),
    ("Measure Between", "거리 측정", "측정 더하기", "knowledge.add_meas", "분석", "부피 · 무게 · 길이 · 무게중심 재기", None),
    ("Measure Inertia", "관성 측정", "무게 · 무게중심", "knowledge.add_meas", "분석", "무게 · 무게중심", None),
    ("Section", "단면", "단면", "section", "분석", "평면으로 잘라 보기", None),
    ("Clash Analysis", "간섭 분석", "간섭 검사", "interf", "분석", "두 부품 겹침", None),
    ("Distance and Band Analysis", "거리 분석", "(없음)", None, "분석", "부품 사이 최소 거리 색", "없음"),
    ("Compare Parts", "파트 비교", "비교", "compare.compare", "분석", "두 모델 차이", None),
    ("Digitized Shape Editor", "역설계", "역설계", "reverse.fit_loop", "분석", "점 · 메시에서 모양 맞추기", None),
    # ── 금형 ──
    ("Mold Tooling Design", "금형 설계", "금형 점검", "mold", "금형", "금형 작업대", None),
    ("Core/Cavity", "코어/캐비티", "코어 · 캐비티", "mold.core", "금형", "구배 방향 따라 코어 · 캐비티 나눔", None),
    ("Parting Line", "파팅 라인", "파팅 라인", "parting.parting_line", "금형", "금형이 갈라지는 선", None),
    ("Parting Surface", "파팅 면", "코어 · 캐비티 나누기", "parting.core_cavity", "금형", "파팅 면으로 금형 나눔", None),
    ("Pulling Direction", "빼기 방향", "빼기 방향 · 구배 분석", "mold.draft_analysis", "금형", "빼기 방향 기준 구배", None),
    ("Undercut", "언더컷", "언더컷", "mold.undercuts", "금형", "빠지지 않는 부분", None),
    ("Shrinkage (Scaling)", "수축률", "수축", "mold.shrink", "금형", "재질 수축만큼 키움", None),
    ("Split Mold", "금형 분할", "금형 나누기", "mold.split_mold", "금형", "블록을 위 · 아래로", None),
    # ── 구조 해석 ──
    ("Generative Structural Analysis", "구조 해석(GSA)", "구조 해석", "wb_fem", "구조 해석", "FEM 작업대", None),
    ("Clamp (Restraint)", "구속(클램프)", "고정 면", "fem_fix", "구조 해석", "움직이지 않는 면", None),
    ("Distributed Force / Pressure", "분포 하중 · 압력", "하중 면", "fem_load", "구조 해석", "힘 받는 면", None),
    ("Compute", "계산", "해석", "fem_run", "구조 해석", "풀기", None),
    ("Von Mises Stress", "폰 미세스 응력", "최대 응력", "fem.max_vm", "구조 해석", "응력 색", None),
    ("Displacement", "변위", "최대 변위", "fem.max_disp", "구조 해석", "변형량", None),
    ("Safety Factor", "안전율", "안전율", "fem.safety", "구조 해석", "항복/최대 응력", None),
    ("Mesh (Octree Tetrahedron)", "메시(사면체)", "자동 격자", "fem_tet.auto_mesh", "구조 해석", "사면체 격자", None),
    ("Frequency Analysis", "고유 진동 해석", "고유 진동", "fem_modal.modal", "구조 해석", "공진 주파수", None),
    ("Thermal Analysis", "열 해석", "열 해석", "fem_thermal.run_thermal", "구조 해석", "온도 분포", None),
    ("Contact (FEM)", "접촉(해석)", "접촉 해석", "fem_contact.run_contact", "구조 해석", "부품끼리 닿는 해석", None),
    ("Buckling", "좌굴", "좌굴(Buckling)", "fem_buckling", "구조 해석", "지금 하중이 몇 배면 휘며 무너지나(선형 좌굴 배수, 3배 이상 통과)", "없음"),
    ("Fatigue", "피로", "피로 수명(Fatigue)", "fem_fatigue", "구조 해석", "S-N · Goodman · Miner 로 칼날 · 스크류 · 커플링 수명(년)", "없음"),
    # ── 지식설계 ──
    ("Knowledgeware", "날리지웨어", "지식설계", "dock_kw", "지식설계", "설계표 · 규칙 · 측정", None),
    ("Design Table", "설계 테이블", "설계표(구성 더하기)", "knowledge.add_row", "지식설계", "치수 조합 표(CSV · XLSX)", None),
    ("Check (Rule)", "체크", "규칙 더하기", "knowledge.add_check", "지식설계", "식으로 규칙 검사", None),
    # ── 배선 ──
    ("Electrical Harness Assembly", "전기 하네스", "배선", "wb_wire", "배선", "배선 작업대", None),
    ("Connector (From/To)", "커넥터", "시작 · 끝 단자", "wire_from", "배선", "배선 양끝 면", None),
    ("Bundle Segment", "번들 세그먼트", "묶음", "bundle_add", "배선", "여러 선 묶음", None),
    ("Route", "경로", "경로 깔기", "wire_route", "배선", "배선 경로 자동", None),
    ("Wire Length Report", "길이 보고서", "길이표", "wire_table", "배선", "배선 길이 표", None),
    ("Harness Flattening", "하네스 평면화", "(없음)", None, "배선", "배선을 평면 도면으로", "없음"),
    # ── 가공 ──
    ("Prismatic Machining", "가공(NC)", "가공", "wb_cam", "가공", "CAM 작업대", None),
    ("Tool Path Replay / Compute", "공구 경로", "경로 만들기", "cam_make", "가공", "공구 경로 계산", None),
    ("Generate NC Code", "NC 코드 출력", "G코드 저장", "cam_save", "가공", "G 코드 파일", None),
    # ── 렌더 · 기타 ──
    ("Photo Studio / Rendering", "렌더링", "렌더 PNG", "render_png", "렌더·기타", "사진 같은 그림", None),
    ("ENOVIA PLM (BOM link)", "PLM 연동", "PLM 에 묶기", "bom_plm", "렌더·기타", "BOM 을 PLM 으로", None),
    ("Engineering Change Order", "설계 변경", "설계 변경(ECO)", "plm_eco.submit", "렌더·기타", "변경 요청 · 승인", None),
    ("Part Number / Revision", "파트 번호 · 리비전", "품번 · 개정", "pn", "렌더·기타", "BOM 칸", None),
]

GLOSSARY = []
_TEXT = {}   # 파일 이름 → 내용(불러올 때 한 번)
DYN = {"pd_": ("hutia_partdesign_ui.py", "hutia_multibody_ui.py", "hutia_powercopy_ui.py"),
       "pdm_": ("hutia_catia_ui.py",), "thk_": ("hutia_thick_ui.py",), "mate_": ("hutia_asm_ui.py",), "pat_": ("hutia_asm_ui.py",)}


def _src():
    if not _TEXT:
        for f in glob.glob(os.path.join(SRC, "hutia_*.py")):
            b = os.path.basename(f)
            if "before" in b or b == "hutia_glossary.py":
                continue
            with open(f, encoding="utf-8", errors="ignore") as fh:
                _TEXT[b] = fh.read()
    return _TEXT


def key_in_source(key):
    """키가 실제 소스에 있나 — 「모듈.이름」 은 그 모듈에서 낱말로, 아니면 따옴표 글자로, pd_ 등은 앞붙이 단추 표에서."""
    if not key:
        return False
    T = _src()
    if "." in key:
        mod, word = key.split(".", 1)
        pat = re.compile(r"\b" + re.escape(word) + r"\b")
        return any(pat.search(T.get(f"hutia_{mod}{s}.py", "")) for s in ("", "_ui"))
    if any(f'"{key}"' in t or f"'{key}'" in t for t in T.values()):
        return True
    for pre, files in DYN.items():
        if key.startswith(pre):
            suf = key[len(pre):]
            if any(f'("{suf}",' in T.get(f, "") and pre in T.get(f, "") for f in files):
                return True
    return False


for en, ko, hu, key, wb, desc, lvl in _ROWS:
    GLOSSARY.append({"catia_en": en, "catia_ko": ko, "hutia": hu, "key": key, "wb": wb, "desc": desc,
                     "status": "있음" if key_in_source(key) else (lvl or "없음")})


def _norm(s):
    return re.sub(r"[\s\-_/·()]+", "", str(s or "")).lower()


def find(text):
    """영어 · 한글 · 키 어느 쪽으로 쳐도 — 대소문자 · 띄어쓰기 무시, 부분 일치. 딱 맞는 것이 앞에."""
    q = _norm(text)
    if not q:
        return []
    hits = []
    for e in GLOSSARY:
        fields = [_norm(e[k]) for k in ("catia_en", "catia_ko", "hutia", "key")]
        if q in fields:
            rank = 0
        elif any(f.startswith(q) for f in fields):
            rank = 1
        elif any(q in f for f in fields):
            rank = 2
        else:
            continue
        hits.append((rank, len(e["catia_en"]), e))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits]


def tooltip(key):
    """「패드 (CATIA: Pad)」 꼴 툴팁 — 키로 찾고, 없으면 find 로."""
    e = next((x for x in GLOSSARY if x["key"] == key), None) or next(iter(find(key)), None)
    return f"{e['hutia']} (CATIA: {e['catia_en']})" if e else ""


def counts():
    by_wb, by_st = {}, {}
    for e in GLOSSARY:
        by_wb[e["wb"]] = by_wb.get(e["wb"], 0) + 1
        by_st[e["status"]] = by_st.get(e["status"], 0) + 1
    return by_wb, by_st


def to_markdown():
    by_wb, by_st = counts()
    out = ["# 카티아 V5 ↔ 휴티아 용어집", "",
           f"항목 {len(GLOSSARY)}개 · 있음 {by_st.get('있음', 0)} · 약함 {by_st.get('약함', 0)} · 없음 {by_st.get('없음', 0)}  ",
           "있음 = 휴티아 소스에 그 단추 · 작업 키가 있음 / 약함 = 비슷한 것은 있으나 단추가 없거나 일부만 / 없음 = 아직 없음  ",
           "만든 곳: `src/hutia_glossary.py` (`find(\"pad\")`, `tooltip(\"pad_sk\")`)", ""]
    for wb in WB_ORDER + sorted(set(by_wb) - set(WB_ORDER)):
        rows = [e for e in GLOSSARY if e["wb"] == wb]
        if not rows:
            continue
        out += [f"## {wb} ({len(rows)})", "", "| CATIA V5 | 카티아 한글 | 휴티아 | 키 | 상태 | 뜻 |", "|---|---|---|---|---|---|"]
        for e in rows:
            k = f"`{e['key']}`" if e["key"] else "—"
            out.append(f"| {e['catia_en']} | {e['catia_ko']} | {e['hutia']} | {k} | {e['status']} | {e['desc']} |")
        out.append("")
    return "\n".join(out)


def save_markdown(path=DOC_MD):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(to_markdown())
    return path


if __name__ == "__main__":
    p = save_markdown()
    wb, st = counts()
    print(f"{len(GLOSSARY)}개 → {p}")
    print("작업대:", wb)
    print("상태:", st)
