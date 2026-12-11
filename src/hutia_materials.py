# -*- coding: utf-8 -*-
"""hutia_materials — 휴티아 공용 재질표(가전 · 원액기 · 블렌더 · 금속).

    import hutia_materials as HM
    HM.get("PPSU")            → 재질 한 장(dict). 별명(「피피에스유」·「폴리페닐설폰」·「radel」)도 됨
    HM.fem_props("PPSU")      → {"E","nu","rho","yield","note"}          (hutia_fem 표 모양)
    HM.thermal_props("PPSU")  → {"k","t_max"}                             (hutia_fem_thermal 표 모양)
    HM.shrink("PPSU")         → 성형 수축률 %                              (hutia_mold.SHRINK 모양)
    HM.mold_rules("PPSU")     → (살 최소, 살 최대, 리브 비, 구배 최소, 안쪽 R 비, 보스 비)  (hutia_design_rules._MOLD 모양)
    HM.allow_strain("PPSU")   → 스냅핏 한 번 끼우기 허용 변형률             (hutia_molding.ALLOW_STRAIN 모양)
    HM.cti_group("PPSU")      → "I"·"II"·"IIIa"·"IIIb"                    (hutia_design_rules.CTI_GROUP 모양)
    HM.recycle_entry("PPSU")  → (ISO 1043 기호, 밀도)                       (hutia_recycle_rules.MATERIALS 모양)
    HM.cam_params("PPSU")     → 절삭 조건 dict                              (hutia_cam_more.MATERIALS 모양)
    HM.food_entry("PPSU")     → {"food","max_c","note","alias"}            (hutia_juicer.MATERIALS 모양)
    HM.fill(table, kind)      → 다른 모듈의 재질표에 빠진 재질을 채운다(있는 값은 건드리지 않는다)
    HM.table_md()             → 재질표 마크다운(docs/재질표.md)

값은 공급사 카탈로그 · 공개 자료의 상온 대표값이다(PPSU=Solvay Radel R-5000, PSU=Udel P-1700, PEI=Ultem 1000,
PEEK=Victrex 450G, 트라이탄=Eastman TX1001, PCTG=Eastman DN011 계열). 회사 실측 · 성적서가 오면 여기 한 곳만 고친다.
"""
import unicodedata

# 칸 뜻: kind 플라스틱/금속/탄성체 · iso ISO 1043-1 기호 · rho g/cm³ · E MPa · nu · yield MPa(항복 또는 인장강도)
#        k W/(m·K) · t_max 연속 사용 한계 ℃ · food 식품접촉 적합/주의/부적합 · shrink 성형 수축률 %
#        mold (살두께 최소, 최대, 리브 두께 비, 구배 최소 °, 안쪽 R 비, 보스 바깥/구멍 비) · strain 스냅핏 허용 변형률
#        cti CTI 재료군 · cam 절삭 조건(초경 기준) · use 원액기 · 가전에서 쓰는 곳
MATERIALS = {
    # ───── 고내열 엔지니어링 플라스틱 ─────
    "PPSU": dict(ko="폴리페닐설폰", kind="plastic", iso="PPSU", rho=1.29, E=2340.0, nu=0.40, yld=70.0, k=0.35, t_max=180.0,
                 food="적합", shrink=0.7, mold=(1.5, 4.0, 0.6, 1.0, 0.5, 2.2), strain=0.05, cti="IIIb",  # CTI PLC 4(100~175V) → IIIb(김춘배 2026-12-11)
                 cam=dict(vc=180, fz_k=0.010, drill_vc=70, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
                 note="Radel R-5000 대표값. 젖병 · 의료기 급 — 증기 소독(134℃) 반복 가능, 투명(호박색), 내충격 PC 급.",
                 use="고온 착즙 드럼 · 스크류 · 뜨거운 재료 용기 · 스팀 세척 부품", alias=["피피에스유", "폴리페닐설폰", "radel", "라델", "polyphenylsulfone"]),
    "PSU": dict(ko="폴리설폰", kind="plastic", iso="PSU", rho=1.24, E=2480.0, nu=0.37, yld=70.0, k=0.26, t_max=160.0,
                food="주의", shrink=0.7, mold=(1.5, 4.0, 0.6, 1.0, 0.5, 2.2), strain=0.04, cti="IIIb",
                cam=dict(vc=180, fz_k=0.010, drill_vc=70, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
                note="Udel P-1700 대표값. PPSU 보다 싸고 내충격은 낮음. 식기세척기 · 열수 반복 가능. "
                     "식품: BPA 원료 — EU (EU) 2024/3190 으로 식품 접촉 BPA 금지(품목별 유예 다름, 담당 부서 확인).",
                use="커피머신 · 정수기 온수 부품", alias=["폴리설폰", "udel", "polysulfone"]),
    "PES": dict(ko="폴리에테르설폰", kind="plastic", iso="PES", rho=1.37, E=2700.0, nu=0.39, yld=90.0, k=0.18, t_max=180.0,
                food="주의", shrink=0.6, mold=(1.5, 4.0, 0.6, 1.0, 0.5, 2.2), strain=0.04, cti="IIIb",
                cam=dict(vc=180, fz_k=0.010, drill_vc=70, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
                note="BASF Ultrason E2010 대표값(김춘배 2026-12-11). 투명 호박색 · 고온 열수. 식품: 비스페놀S 원료 — 등급 · 이행 시험 확인.",
                use="고온 열수 부품 · 필터 하우징", alias=["pesu", "폴리에테르설폰", "ultrason", "울트라손"]),
    "PEI": dict(ko="폴리에테르이미드(울템)", kind="plastic", iso="PEI", rho=1.27, E=3580.0, nu=0.36, yld=105.0, k=0.22, t_max=170.0,
                food="적합", shrink=0.6, mold=(1.5, 4.0, 0.6, 1.0, 0.5, 2.2), strain=0.03, cti="IIIb",
                cam=dict(vc=180, fz_k=0.010, drill_vc=70, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
                note="Ultem 1000 대표값. 고강성 · 고온 · 고가. 식품 등급(FDA) 있음.",
                use="스크류 · 스트레이너 뼈대 · 압착 부품", alias=["울템", "ultem", "폴리에테르이미드", "울템(PEI)"]),
    "PEEK": dict(ko="폴리에테르에테르케톤", kind="plastic", iso="PEEK", rho=1.30, E=3600.0, nu=0.38, yld=100.0, k=0.25, t_max=250.0,
                 food="적합", shrink=1.1, mold=(1.0, 3.5, 0.6, 1.0, 0.5, 2.2), strain=0.05, cti="IIIb",
                 cam=dict(vc=150, fz_k=0.010, drill_vc=60, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=True),  # 열이 안 빠져 녹아 붙음 → POM 0.6배 · 냉각(김춘배 2026-12-11)
                 note="Victrex 450G 대표값. 가장 비싼 범용 슈퍼 엔플라. 마찰 · 내약품 · 내열 모두 좋음.",
                 use="기어 · 부싱 · 고온 베어링(금속 대체)", alias=["피크", "polyetheretherketone"]),
    "PPS": dict(ko="폴리페닐렌설파이드", kind="plastic", iso="PPS", rho=1.35, E=3300.0, nu=0.36, yld=85.0, k=0.29, t_max=220.0,
                food="적합", shrink=0.6, mold=(0.8, 3.0, 0.5, 0.5, 0.5, 2.0), strain=0.015, cti="IIIa",
                cam=dict(vc=180, fz_k=0.010, drill_vc=70, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
                note="무충전 대표값. 치수 안정 · 내약품 좋고 잘 깨짐(GF 보강이 보통).", use="모터 주변 내열 부품 · 히터 하우징",
                alias=["폴리페닐렌설파이드"]),
    "PPS-GF40": dict(ko="PPS 유리섬유 40%", kind="plastic", iso="PPS-GF40", rho=1.65, E=14000.0, nu=0.38, yld=190.0, k=0.30, t_max=220.0,
                     food="주의", shrink=0.3, mold=(0.8, 3.0, 0.5, 0.75, 0.5, 2.0), strain=0.01, cti="IIIb",
                     note="유리섬유 보강 — 흐름 방향 따라 수축 다름(0.2~0.6%). 식품 접촉은 등급 확인.",
                     use="고온 구조 부품 · 모터 브래킷", alias=["pps gf40", "ppsgf40"]),
    # ───── 투명 · 식품접촉 ─────
    "트라이탄": dict(ko="트라이탄(코폴리에스터)", kind="plastic", iso="PCT", rho=1.18, E=1550.0, nu=0.38, yld=44.0, k=0.21, t_max=94.0,
                   food="적합", shrink=0.6, mold=(1.0, 3.5, 0.6, 1.0, 0.5, 2.2), strain=0.04, cti="IIIa",
                   cam=dict(vc=180, fz_k=0.012, drill_vc=80, frev_k=0.025, ap_k=0.5, ae=0.5, coolant=False),
                   note="Eastman Tritan TX1001. BPA 없음 · 투명 · 식기세척기 가능.", use="드럼 · 스크린 · 용기",
                   alias=["tritan", "코폴리에스터", "pct"]),
    "PCTG": dict(ko="PCTG(코폴리에스터)", kind="plastic", iso="PCTG", rho=1.23, E=1700.0, nu=0.38, yld=45.0, k=0.20, t_max=70.0,
                 food="적합", shrink=0.5, mold=(1.0, 3.5, 0.6, 1.0, 0.5, 2.2), strain=0.045, cti="IIIa",
                 note="투명 · 내충격 · 저온용. 70℃ 넘는 뜨거운 재료 · 식기세척기 위 칸은 피한다.", use="저온 용기 · 뚜껑 · 투명 커버",
                 alias=["피씨티지"]),
    "SAN": dict(ko="SAN(스티렌-아크릴로니트릴)", kind="plastic", iso="SAN", rho=1.08, E=3600.0, nu=0.35, yld=72.0, k=0.17, t_max=75.0,
                food="적합", shrink=0.5, mold=(1.2, 3.5, 0.5, 0.5, 0.5, 2.0), strain=0.015, cti="IIIa",
                note="투명 · 단단하고 잘 깨짐. 차가운 식품만(뜨거운 것 X).", use="블렌더 투명 용기(저가형) · 뚜껑",
                alias=["산", "styrene acrylonitrile"]),
    "PC": dict(ko="폴리카보네이트", kind="plastic", iso="PC", rho=1.20, E=2300.0, nu=0.37, yld=62.0, k=0.20, t_max=120.0,
               food="주의", shrink=0.6, mold=(1.0, 3.8, 0.6, 1.0, 0.5, 2.2), strain=0.04, cti="IIIa",
               cam=dict(vc=200, fz_k=0.012, drill_vc=80, frev_k=0.025, ap_k=0.5, ae=0.5, coolant=False),
               note="BPA 용출 우려(영유아 용품 금지). 새 식품 접촉 부품은 트라이탄 · PPSU 권장.", use="블렌더 용기(기존) · 투명 커버",
               alias=["폴리카보네이트", "폴리카"]),
    "PMMA": dict(ko="아크릴", kind="plastic", iso="PMMA", rho=1.18, E=3000.0, nu=0.37, yld=70.0, k=0.19, t_max=80.0,
                 food="주의", shrink=0.5, mold=(1.2, 3.5, 0.5, 1.0, 0.5, 2.0), strain=0.015, cti="IIIa",
                 note="투명도 최고, 잘 깨짐. 식품 접촉은 등급 확인.", use="표시창 · 조작부 커버", alias=["아크릴", "acrylic"]),
    # ───── 범용 · 구조 ─────
    "ABS": dict(ko="ABS", kind="plastic", iso="ABS", rho=1.05, E=2300.0, nu=0.35, yld=40.0, k=0.17, t_max=80.0,
                food="주의", shrink=0.5, mold=(1.2, 3.5, 0.6, 0.5, 0.5, 2.0), strain=0.025, cti="IIIa",
                cam=dict(vc=200, fz_k=0.012, drill_vc=80, frev_k=0.025, ap_k=0.5, ae=0.5, coolant=False),
                note="범용 외장. 식품 직접 접촉은 등급 제한 — 외장 · 비접촉 권장.", use="본체 외장 · 베이스", alias=["에이비에스"]),
    "PC+ABS": dict(ko="PC/ABS 얼로이", kind="plastic", iso="PC+ABS", rho=1.15, E=2400.0, nu=0.36, yld=50.0, k=0.19, t_max=100.0,
                   food="주의", shrink=0.55, mold=(1.2, 3.5, 0.6, 0.75, 0.5, 2.0), strain=0.03, cti="IIIa",
                   note="ABS 보다 내열 · 내충격, PC 보다 흐름 좋음.", use="본체 외장(고급형) · 손잡이", alias=["pc/abs", "pcabs"]),
    "PP": dict(ko="폴리프로필렌", kind="plastic", iso="PP", rho=0.905, E=1500.0, nu=0.42, yld=30.0, k=0.22, t_max=100.0,
               food="적합", shrink=1.5, mold=(0.8, 3.0, 0.6, 1.0, 0.5, 2.0), strain=0.06, cti="I",
               cam=dict(vc=200, fz_k=0.012, drill_vc=80, frev_k=0.025, ap_k=0.5, ae=0.5, coolant=False),
               note="내열 · 내약품 좋음. 카로틴(당근) 착색 잘 됨. 힌지(living hinge) 가능.", use="용기 · 뚜껑 · 호퍼 · 주스컵",
               alias=["폴리프로필렌", "피피"]),
    "PE-HD": dict(ko="고밀도 폴리에틸렌", kind="plastic", iso="PE-HD", rho=0.96, E=1000.0, nu=0.42, yld=26.0, k=0.45, t_max=90.0,
                  food="적합", shrink=2.0, mold=(0.8, 3.0, 0.6, 1.0, 0.5, 2.0), strain=0.07, cti="I",
                  note="수축 크고 치수 정밀 어려움.", use="주스 받침 · 저가 용기", alias=["hdpe", "pe", "폴리에틸렌"]),
    "POM": dict(ko="폴리아세탈", kind="plastic", iso="POM", rho=1.41, E=2800.0, nu=0.35, yld=65.0, k=0.31, t_max=90.0,
                food="적합", shrink=2.0, mold=(0.8, 3.0, 0.5, 0.5, 0.5, 2.0), strain=0.06, cti="II",
                cam=dict(vc=250, fz_k=0.012, drill_vc=100, frev_k=0.025, ap_k=0.75, ae=0.5, coolant=False),
                note="마찰 · 피로 좋음(기어 · 부싱 · 스크류 축). 강산 · 염소 장기 접촉 약함.", use="기어 · 부싱 · 커플링",
                alias=["아세탈", "폴리아세탈", "델린", "delrin"]),
    "PA66": dict(ko="나일론 66", kind="plastic", iso="PA66", rho=1.14, E=2800.0, nu=0.39, yld=80.0, k=0.25, t_max=100.0,
                 food="주의", shrink=1.5, mold=(0.8, 3.0, 0.5, 0.5, 0.5, 2.0), strain=0.05, cti="II",
                 cam=dict(vc=200, fz_k=0.010, drill_vc=80, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
                 note="수분 흡수로 치수 · 강성 변함(건조 기준 값). 식품 접촉은 등급 확인.", use="기어 · 커플링 · 체결 부품",
                 alias=["나일론", "나일론66", "nylon", "pa"]),
    "PA66-GF30": dict(ko="나일론 66 유리섬유 30%", kind="plastic", iso="PA66-GF30", rho=1.37, E=9500.0, nu=0.39, yld=180.0, k=0.30, t_max=120.0,
                      food="주의", shrink=0.4, mold=(1.0, 3.0, 0.5, 0.75, 0.5, 2.0), strain=0.02, cti="II",
                      note="구조 부품 표준. 흐름 방향 수축 차(0.2~0.8%) · 웰드라인 강도 반.", use="모터 마운트 · 기어박스 · 브래킷",
                      alias=["pa66gf30", "pa66 gf30", "나일론gf30"]),
    "PBT": dict(ko="폴리부틸렌테레프탈레이트", kind="plastic", iso="PBT", rho=1.31, E=2500.0, nu=0.39, yld=55.0, k=0.21, t_max=120.0,
                food="주의", shrink=1.5, mold=(0.8, 3.0, 0.5, 0.5, 0.5, 2.0), strain=0.05, cti="IIIa",
                note="전기 부품 표준(커넥터 · 스위치). 치수 안정 좋음.", use="커넥터 · 스위치 하우징", alias=["피비티"]),
    "PBT-GF30": dict(ko="PBT 유리섬유 30%", kind="plastic", iso="PBT-GF30", rho=1.53, E=9500.0, nu=0.35, yld=135.0, k=0.25, t_max=140.0,
                     food="주의", shrink=0.5, mold=(1.0, 3.0, 0.5, 0.75, 0.5, 2.0), strain=0.015, cti="IIIa",
                     note="유리 30% 범용 대표값(건조 · 흐름 방향, 강도는 파단값 — 김춘배 2026-12-11). 식품: 유리섬유 노출 — 비접촉 부품용.",
                     use="모터 하우징 · 커넥터 · 구조 브래킷(비접촉)", alias=["pbtgf30", "pbt gf30", "피비티gf30"]),
    "PET": dict(ko="PET", kind="plastic", iso="PET", rho=1.38, E=2900.0, nu=0.38, yld=55.0, k=0.24, t_max=70.0,
                food="적합", shrink=1.6, mold=(1.0, 3.0, 0.5, 0.5, 0.5, 2.0), strain=0.02, cti="IIIa",
                note="병 · 시트. 사출 구조 부품으론 PBT 가 보통.", use="병 · 투명 포장", alias=["페트"]),
    "PS": dict(ko="폴리스티렌", kind="plastic", iso="PS", rho=1.05, E=3200.0, nu=0.35, yld=45.0, k=0.14, t_max=70.0,
               food="부적합", shrink=0.5, mold=(1.0, 3.5, 0.5, 0.5, 0.5, 2.0), strain=0.01, cti="IIIa",
               note="잘 깨지고 스티렌 용출 — 식품 접촉 · 가전 구조에 쓰지 않는다.", use="(쓰지 않음)", alias=["스티렌", "styrene"]),
    "HIPS": dict(ko="내충격 폴리스티렌", kind="plastic", iso="PS-HI", rho=1.04, E=2000.0, nu=0.35, yld=25.0, k=0.14, t_max=70.0,
                 food="주의", shrink=0.5, mold=(1.0, 3.5, 0.6, 0.5, 0.5, 2.0), strain=0.03, cti="IIIa",
                 note="저가 외장 · 포장 트레이.", use="포장 트레이", alias=["하이임팩트 ps"]),
    "PVC": dict(ko="PVC", kind="plastic", iso="PVC", rho=1.38, E=3000.0, nu=0.38, yld=50.0, k=0.16, t_max=60.0,
                food="부적합", shrink=0.4, mold=(1.0, 3.5, 0.5, 0.5, 0.5, 2.0), strain=0.02, cti="IIIa",
                note="가소제 · 염소 — 자원순환 규정에서 피하라고 함. 전선 피복 외엔 쓰지 않는다.", use="(전선 피복)", alias=["피브이씨"]),
    # ───── 탄성체 ─────
    "TPE": dict(ko="열가소성 탄성체", kind="elastomer", iso="TPE", rho=1.10, E=30.0, nu=0.48, yld=8.0, k=0.20, t_max=100.0,
                food="적합", shrink=1.5, mold=(1.0, 4.0, 0.7, 0.0, 0.5, 2.0), strain=0.3, cti="I",
                note="연질 손잡이 · 패킹 · 미끄럼 방지 발. 식품 등급(TPE-S) 확인. FEM 선형 값은 참고만.", use="손잡이 그립 · 패킹 · 발",
                alias=["엘라스토머", "tpe-s", "tpv", "tpu"]),
    "실리콘": dict(ko="실리콘 고무", kind="elastomer", iso="VMQ", rho=1.15, E=5.0, nu=0.49, yld=7.0, k=0.20, t_max=200.0,
                 food="적합", shrink=2.5, mold=None, strain=0.5, cti="I",
                 note="백금 경화 식품용. 냄새 · 색 흡착. 사출이 아니라 LSR/압축 성형(수축 2~3%).", use="패킹 · 브러시 · 와이퍼",
                 alias=["silicone", "실리콘고무", "si", "vmq", "lsr"]),
    # ───── 금속 ─────
    "스테인리스": dict(ko="스테인리스 STS304", kind="metal", iso="STS304", rho=7.93, E=193000.0, nu=0.29, yld=215.0, k=16.2, t_max=400.0,
                    food="적합", shrink=None, mold=None, strain=None, cti=None,
                    cam=dict(vc=80, fz_k=0.004, drill_vc=45, frev_k=0.012, ap_k=0.2, ae=0.30, coolant=True),
                    note="망(스크린) · 칼날 · 샤프트. 염분 많은 즙 장기면 STS316.", use="스크린 · 칼날 · 스크류 샤프트",
                    alias=["sus304", "sts304", "sus", "sts", "스텐", "stainless"]),
    "STS316": dict(ko="스테인리스 STS316", kind="metal", iso="STS316", rho=7.98, E=193000.0, nu=0.29, yld=205.0, k=16.3, t_max=400.0,
                   food="적합", shrink=None, mold=None, strain=None, cti=None,
                   cam=dict(vc=70, fz_k=0.004, drill_vc=40, frev_k=0.012, ap_k=0.2, ae=0.30, coolant=True),
                   note="몰리브덴 든 내식 스테인리스 — 염분 · 산 강함(김치 · 레몬).", use="염분 즙 접촉 망 · 칼날",
                   alias=["sus316", "316"]),
    "STS430": dict(ko="스테인리스 STS430(페라이트)", kind="metal", iso="STS430", rho=7.70, E=200000.0, nu=0.28, yld=205.0, k=26.0, t_max=400.0,
                   food="적합", shrink=None, mold=None, strain=None, cti=None,
                   cam=dict(vc=90, fz_k=0.005, drill_vc=50, frev_k=0.012, ap_k=0.25, ae=0.30, coolant=True),
                   note="자석 붙음 · 304 보다 싸고 내식 약함. 외장 판재.", use="외장 장식판 · 베이스 커버", alias=["sus430", "430"]),
    "알루미늄": dict(ko="알루미늄 6061-T6", kind="metal", iso="AL6061", rho=2.70, E=69000.0, nu=0.33, yld=276.0, k=167.0, t_max=200.0,
                   food="주의", shrink=None, mold=None, strain=None, cti=None,
                   cam=dict(vc=300, fz_k=0.010, drill_vc=120, frev_k=0.020, ap_k=0.5, ae=0.45, coolant=True),
                   note="가공품 · 압출. 식품 접촉은 아노다이징 처리 전제.", use="가공 시작품 · 히트싱크", alias=["al6061", "6061", "aluminum", "알미늄"]),
    "ALDC12": dict(ko="알루미늄 다이캐스팅 ADC12", kind="metal", iso="ALDC12", rho=2.70, E=71000.0, nu=0.33, yld=150.0, k=92.0, t_max=200.0,
                   food="주의", shrink=0.6, mold=(1.5, 6.0, 0.8, 1.0, 0.5, 2.5), strain=None, cti=None,
                   cam=dict(vc=250, fz_k=0.010, drill_vc=100, frev_k=0.020, ap_k=0.5, ae=0.45, coolant=True),
                   note="다이캐스팅 표준. 구배 1° · 살 1.5mm 이상. 식품 접촉은 도장 · 코팅 전제.", use="모터 하우징 · 기어박스 케이스",
                   alias=["adc12", "aldc", "알다이캐스팅", "다이캐스팅"]),
    "ZDC2": dict(ko="아연 다이캐스팅 ZDC2", kind="metal", iso="ZDC2", rho=6.60, E=85000.0, nu=0.30, yld=220.0, k=109.0, t_max=100.0,
                 food="주의", shrink=0.5, mold=(0.8, 5.0, 0.8, 0.75, 0.5, 2.5), strain=None, cti=None,
                 cam=dict(vc=250, fz_k=0.010, drill_vc=100, frev_k=0.020, ap_k=0.5, ae=0.45, coolant=True),
                 note="얇은 살 · 정밀 다이캐스팅 · 도금 좋음. 무겁고 100℃ 넘으면 크리프.", use="장식 손잡이 · 커플링 · 노브",
                 alias=["zdc", "아연", "zamak", "자막"]),
    "황동": dict(ko="황동 C3604", kind="metal", iso="C3604", rho=8.50, E=97000.0, nu=0.34, yld=140.0, k=115.0, t_max=200.0,
               food="주의", shrink=None, mold=None, strain=None, cti=None,
               cam=dict(vc=250, fz_k=0.012, drill_vc=100, frev_k=0.020, ap_k=0.5, ae=0.5, coolant=False),
               note="쾌삭 황동(납 든 등급은 식품 접촉 금지 — 무연 황동 확인).", use="인서트 · 밸브 · 부싱", alias=["brass", "브라스", "c3604"]),
    "S45C": dict(ko="기계구조용 탄소강 S45C", kind="metal", iso="S45C", rho=7.85, E=205000.0, nu=0.29, yld=345.0, k=49.0, t_max=400.0,
                 food="부적합", shrink=None, mold=None, strain=None, cti=None,
                 cam=dict(vc=150, fz_k=0.008, drill_vc=70, frev_k=0.015, ap_k=0.3, ae=0.40, coolant=True),
                 note="녹 — 도금 · 흑착색 전제. 식품 접촉 X.", use="샤프트 · 축 · 지그", alias=["steel", "탄소강", "sm45c", "철"]),
}

_INDEX = {}


def _norm(s):
    s = unicodedata.normalize("NFKC", str(s or "")).strip().lower()
    return s.replace(" ", "").replace("-", "").replace("_", "").replace("/", "+").replace("(", "").replace(")", "")


def _build():
    if _INDEX:
        return
    for name, m in MATERIALS.items():
        _INDEX[_norm(name)] = name
        _INDEX[_norm(m["ko"])] = name
        _INDEX[_norm(m["iso"])] = name
        for a in m.get("alias", []):
            _INDEX.setdefault(_norm(a), name)


def resolve(name):
    """별명 · 대소문자 · 띄어쓰기를 무시하고 표의 이름으로. 없으면 None."""
    _build()
    return _INDEX.get(_norm(name))


def get(name, default=None):
    k = resolve(name)
    return dict(MATERIALS[k], name=k) if k else default


def names(kind=None):
    return [n for n, m in MATERIALS.items() if kind is None or m["kind"] == kind]


# ───── 다른 모듈 표 모양으로 꺼내기 ─────
def fem_props(name):
    m = get(name)
    return None if m is None else {"E": m["E"], "nu": m["nu"], "rho": m["rho"], "yield": m["yld"], "note": m["note"]}


def thermal_props(name):
    m = get(name)
    return None if m is None else {"k": m["k"], "t_max": m["t_max"]}


def shrink(name):
    m = get(name)
    return None if m is None else m["shrink"]


def mold_rules(name):
    m = get(name)
    return None if m is None else m["mold"]


def allow_strain(name):
    m = get(name)
    return None if m is None else m["strain"]


def cti_group(name):
    m = get(name)
    return None if m is None else m["cti"]


def recycle_entry(name):
    m = get(name)
    return None if m is None else (m["iso"], m["rho"])


def cam_params(name):
    m = get(name)
    if m is None or not m.get("cam"):
        return None
    return dict(m["cam"], name=m["ko"])


def food_entry(name):
    m = get(name)
    return None if m is None else {"food": m["food"], "max_c": m["t_max"], "note": m["note"], "alias": list(m.get("alias", []))}


def density(name):
    m = get(name)
    return None if m is None else m["rho"]


_PICK = {"fem": fem_props, "thermal": thermal_props, "shrink": shrink, "mold": mold_rules, "strain": allow_strain,
         "cti": cti_group, "recycle": recycle_entry, "cam": cam_params, "food": food_entry}


def fill(table, kind, keys=None, upper=False):
    """다른 모듈의 재질표(dict)에 이 표의 재질을 보탠다. 이미 있는 이름은 건드리지 않는다.
    kind: fem · thermal · shrink · mold · strain · cti · recycle · cam · food. keys 를 주면 그 이름들만.
    upper: 열쇠를 대문자로(hutia_recycle_rules 처럼 대문자 열쇠를 쓰는 표). 돌려줌: 보탠 이름 목록."""
    pick = _PICK[kind]
    added = []
    for name in (keys or MATERIALS.keys()):
        v = pick(name)
        if v is None:
            continue
        key = name.upper() if upper else name
        if key in table:
            continue
        # 같은 재질이 다른 이름(별명)으로 이미 있으면 건너뛴다
        if any(resolve(k) == resolve(name) for k in table):
            continue
        table[key] = v
        added.append(key)
    return added


def describe(name):
    """사람에게 보여 줄 한 장 설명(한국어)."""
    m = get(name)
    if m is None:
        return f"표에 없는 재질 「{name}」"
    L = [f"{m['name']} — {m['ko']} (ISO 1043 >{m['iso']}<, {m['kind']})",
         f"밀도 {m['rho']} g/cm³ · E {m['E']:g} MPa · ν {m['nu']} · 강도 {m['yld']:g} MPa · k {m['k']} W/mK · 연속 사용 {m['t_max']:g}℃",
         f"식품 접촉 {m['food']} · 수축 {m['shrink'] if m['shrink'] is not None else '-'}% · 스냅핏 허용 변형 {m['strain'] if m['strain'] is not None else '-'}"
         f" · CTI {m['cti'] or '-'}"]
    if m["mold"]:
        t0, t1, rib, dr, rr, boss = m["mold"]
        L.append(f"사출 규칙: 살 {t0}~{t1}mm · 리브 {rib}×살 · 구배 {dr}° 이상 · 안쪽 R {rr}×살 · 보스 바깥 {boss}×구멍")
    L.append(f"쓰는 곳: {m['use']}")
    L.append(f"참고: {m['note']}")
    return "\n".join(L)


def table_md():
    H = "| 재질 | 뜻 | ISO | 밀도 | E MPa | 강도 MPa | k | 연속 ℃ | 식품 | 수축 % | 살 mm | 구배 ° | CTI | 쓰는 곳 |"
    L = [H, "|" + "---|" * 14]
    for n, m in MATERIALS.items():
        wall = f"{m['mold'][0]}~{m['mold'][1]}" if m["mold"] else "-"
        dr = f"{m['mold'][3]}" if m["mold"] else "-"
        sh = m["shrink"] if m["shrink"] is not None else "-"
        L.append(f"| {n} | {m['ko']} | >{m['iso']}< | {m['rho']} | {m['E']:g} | {m['yld']:g} | {m['k']} | {m['t_max']:g} | {m['food']} | {sh} | {wall} | {dr} | {m['cti'] or '-'} | {m['use']} |")
    return "\n".join(L)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(describe(sys.argv[1] if len(sys.argv) > 1 else "PPSU"))
