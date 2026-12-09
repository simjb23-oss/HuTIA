# 휴티아 (HuTIA, 옛 휴CAD)

원액기(주스기) 부품 3D 설계 도구. CATIA 정품 크랙·복제가 아니라, 공개 엔진(OpenCASCADE, cadquery)으로 새로 만든 프로그램입니다.

## 범위 (2026-12-09 기준, 1단계)
- 평면(XY)에 점을 눌러 도형을 그리거나 사각형·원 단추로 바로 만든다.
- **돌출**(두께) 또는 **회전**(축·각도, 원액기의 깔때기·노즐 같은 회전체에 맞음)으로 입체를 만든다.
- STEP으로 저장, 또는 [휴뷰3D로 보기]로 바로 돌려 본다.

## 범위 (2단계, 2026-12-09 추가)
- **구멍**: 지름·위치를 정해 위(+Z)에서 아래로 관통.
- **필렛(모깎기)**: 반지름 하나로 모든 모서리를 한꺼번에 둥글림.
- **불리언**: 입체를 새로 만들 때마다 합치기(union)·빼기(cut)·교집합(intersect) 중 골라 기존 입체와 합침.
- **IGES 열기**: `.igs`/`.iges` 파일을 읽어 입체로 불러옴. **중요**: IGES는 면(surface) 포맷이라 그냥 읽으면 솔리드가 아니라 조각난 면들만 나온다 — 읽은 뒤 `BRepBuilderAPI_Sewing`(이어붙이기) → `BRepBuilderAPI_MakeSolid`(솔리드화)를 거쳐야 부피가 있는 진짜 입체가 된다(`import_iges_as_solid()`). 이 과정 없이 읽으면 부피 계산이 엉뚱하게 나온다(자가시험에서 실제로 30000mm³ 가 6200mm³ 로 나오는 걸 확인하고 고쳤음).

## 역할 분담 (중복 방지)
- **만들기 = 휴CAD**(이 프로젝트), **보기 = 기존 휴뷰3D**(`주철민_화이트해커` 작업,
  `../../../pc장곽민 화이트해커/work/huview/HuView3D.exe`). 3D 뷰포트를 새로 만들지 않고 그대로 불러 쓴다.
- 휴뷰3D는 이미 STEP(.stp) → STL 변환(`step2stl.exe`, OpenCascade)과 STL 3D 보기(돌리기·확대·와이어프레임)를 갖추고 있음.

## 구조
- `engine/venv` — 파이썬 가상환경 (cadquery, PySide6, pyinstaller)
- `src/hucad.py` — 메인 앱(화면 + 엔진 호출). `--selftest` 로 GUI 없이 엔진만 시험 가능.

## 빌드 · 시험
```
engine\venv\Scripts\python.exe src\hucad.py --selftest   # 엔진 자가시험(사각형 돌출·원통 회전·STEP 저장)
engine\venv\Scripts\python.exe src\hucad.py              # 화면 띄우기
```
exe로 묶기(pyinstaller)는 아직 안 함(2단계 이후).

## 3단계 (2026-12-09 완료, 이름 「휴티아」로 확정 — 심준보 지시, 휴CAD/휴캐드로 부르지 않음)
- src/hutia_engine.py: 속 비우기 · 구배(taper) · 구멍 패턴(원형/직선) · 보스 · 리브 · 간섭 검사 · 단면 · 스크류 나선 스윕 · 렌더링(VTK Phong+그림자, 재질 6종, PNG). 시험 src/selftest3.py(--selftest 에 포함) 전부 통과. 화면 단추 연결 완료.
- 렌더링: 환경맵 없는 VTK PBR 금속은 까맣게 나와 Phong+반사광으로 함.

## 남은 일 (옛 목록, 위 3단계로 대부분 끝남)
- 리브·보스, 뽑기 구배(draft), 패턴 반복(구멍 여러 개 한 번에), 간섭 검사, 단면 보기
- 스크류(맷돌) 나선 스윕(MakePipeShell)
- exe 묶기 + 설치 마법사 + 한·영·중 화면

## 확인된 것 (2026-12-09)
- 엔진 자가시험 7개 모두 통과: 사각형 돌출(30,000mm³), 원통 회전(50,265mm³), STEP 저장, 구멍(관통 29,607.3mm³), 필렛(29,242.9mm³), 불리언(union 12,000·cut 4,000·intersect 4,000), IGES 왕복(이어붙이기+솔리드화 후 30,000mm³ 정확히 복구).
- 깔때기·노즐 모양(회전체) 실제 생성 시험: 부피 169,646mm³, STEP 저장 성공.
- STEP → step2stl.exe → STL 변환, 휴뷰3D로 열기까지 끝까지 확인(창이 뜨고 크래시 없음).
- 화면 사진(GUI 스크린샷)은 아직 안전하게 못 찍음 — 전체 화면 캡처 방식이 다른 창(민감 자료)까지 찍어서 보류. 창 하나만 찍는 법으로 다시 시도 예정.


## 0.4 — 카티아식 화면 + 파라메트릭 (2026-12-09, 곽두팔 정리 msg_2755b010 · 심준보)
- 실행: `engineenv\Scripts\python.exe src\hutia_app.py [--demo] [파일.hutia]` (옛 화면 src/hucad.py 는 2D 스케치 판(SketchView)만 빌려 씀)
- src/hutia_model.py: 작업 기록(스펙 트리) · 처음부터 다시 만들기(rebuild, 오류 난 작업만 빨갛게) · .hutia(JSON) 저장 · STEP/IGES/STL 내보내기 · 조립(같은 축 · 맞붙이기 · 거리 · 간섭) · 3면도(HLR, 3각법) PDF/DXF · 예제 demo_screw/demo_drum
- src/hutia_app.py: 가운데 VTK 3D 화면(면/모서리/꼭짓점 고르기, 정면·윗면·옆면·등각) · 왼쪽 트리(누르면 강조, 두 번 누르면 치수, 오른쪽 클릭 숨기기·끄기·지우기·이름) · 위 작업대 탭(스케치·부품 설계·조립·도면·렌더) · 오른쪽 속성 · 아래 상태 줄(좌표·고른 것·mm) · 초록 테마 · 한/영/中 · Ctrl+Z/Y
- 창 사진: save_window_shot() = 이 창 grab + VTK 화면 합성(전체 화면 캡처 쓰지 않음)
- 시험: src/selftest_app.py docs/v04 (19개 통과) · src/selftest3.py
- 설치: build.sh(PyInstaller onedir → dist/HuTIA) → ISCC setup.iss(%LOCALAPPDATA%\Programs\Inno Setup 6) → out/HuTIA_Setup_0.4.exe, .hutia 연결. 서명은 주철민 배포점검.md 순서
- 못 한 것: 스케치 구속 조건(python-solvespace 설치 허락 필요), 도면 상세 치수(지금은 외형 치수만), 조립 구속은 기록 아닌 한 번 이동
