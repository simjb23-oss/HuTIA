# 휴티아 피로 해석(김호철 2026-12-11) — 카티아 GPS 에는 없고 ANSYS · Abaqus fe-safe 쪽 기능. 칼날 · 스크류 · 커플링 수명을 본다.
# 정적 구조 해석(hutia_fem.run · run_part) 결과의 최대 응력에 「하중이 어떻게 되풀이되나」를 곱해 수명을 낸다(응력-수명 S-N 법).
#
#   sn_curve(material, surface="molded"|"machined"|"polished", size=0.9, rel=0.868)  → S-N 곡선 dict
#       금속: S(1e3) = 0.9 Su, 피로 한도 Se = 0.5 Su(강 · 스테인리스, Su 1400 넘으면 700) at 1e6 에서 꺾임(그 아래는 무한 수명).
#       알루미늄 · 플라스틱: 꺾임 없음 — 표의 피로 강도(알루미늄 5e8, 플라스틱 1e7)를 지나 같은 기울기로 계속 내려간다.
#       Se 에 표면 · 크기 · 신뢰도 계수(Marin)를 곱한다. 기계가공 금속 표면 계수 = 4.51 Su^-0.265(Shigley), 사출 · 연마 1.0.
#   cycles_to_failure(curve, sa, sm)   진폭 sa · 평균 sm(MPa) → 견디는 횟수. 평균 응력은 Goodman 으로 바꿈: Sar = sa / (1 − sm/Su).
#   life(curve, blocks, target_years)  blocks = [{"name", "smax", "smin", "per_year"}…] → Miner 누적 손상 · 수명(년) · 판정
#   from_fem(res, preset 또는 blocks, ...) 정적 해석 결과(res["max_vm"] 또는 "vm_p99")를 기준 응력으로 써서 위를 한 번에.
#   PRESETS: 「원액기 스크류」 「믹서기 칼날」 「커플링」 — 사용 조건 가정값(회전수 · 쓰는 시간 · 횟수 · 목표 연수). 실측 · 연구소 값이 오면 바꾼다.
#   plot(report, path)  S-N 곡선과 하중 블록 점 PNG.
#   install()  구조 해석 패널(hutia_fem_ui.FemPanel) 아래에 「피로 수명(Fatigue)」 묶음을 더한다.
#
# 재질 값(FATIGUE)은 공개 자료표 · 교재의 대표값이다(표 note 에 출처 꼴). 표에 없는 재질은 항복 강도로 추정하고 「추정」이라고 적는다.
import math

import hutia_fem as F

# Su = 인장 강도(MPa), Sf = 피로 강도(MPa) at Nf, knee = 피로 한도에서 꺾이나(강 · 스테인리스)
FATIGUE = {
    "스테인리스": {"Su": 515.0, "Sf": 257.5, "Nf": 1e6, "kind": "metal", "knee": True, "note": "STS304 — Se'=0.5Su"},
    "STS316":    {"Su": 515.0, "Sf": 257.5, "Nf": 1e6, "kind": "metal", "knee": True, "note": "STS316 — Se'=0.5Su"},
    "알루미늄":   {"Su": 310.0, "Sf": 96.5, "Nf": 5e8, "kind": "metal", "knee": False, "note": "6061-T6 — 5e8 회 피로 강도"},
    "POM":       {"Su": 70.0, "Sf": 31.0, "Nf": 1e7, "kind": "plastic", "knee": False, "note": "호모폴리머 POM — 1e7 회(자료표 대표값)"},
    "PEI":       {"Su": 105.0, "Sf": 22.0, "Nf": 1e7, "kind": "plastic", "knee": False, "note": "ULTEM 1000 — 1e7 회(자료표 대표값)"},
    "PP":        {"Su": 33.0, "Sf": 11.0, "Nf": 1e7, "kind": "plastic", "knee": False, "note": "호모 PP — 1e7 회(대표값, Su 의 약 1/3)"},
    "ABS":       {"Su": 40.0, "Sf": 13.0, "Nf": 1e7, "kind": "plastic", "knee": False, "note": "범용 ABS — 1e7 회(대표값)"},
    "트라이탄":   {"Su": 53.0, "Sf": 15.0, "Nf": 1e7, "kind": "plastic", "knee": False, "note": "Tritan TX1001 — 추정(Su 의 약 0.28)"},
}
SURFACE = ("molded", "machined", "polished")
SURFACE_KO = {"molded": "사출 · 그대로", "machined": "기계 가공", "polished": "연마"}

# 사용 조건 가정(휴롬 가전) — 블록마다 「기준 응력에 대한 최대 · 최소 비」와 「한 번 쓸 때 몇 번」.
#   per_use 가 "rev" 면 회전수 × 분, 숫자면 한 번 쓸 때 그 횟수.
PRESETS = {
    "원액기 스크류": {"rpm": 43.0, "minutes": 15.0, "uses_per_day": 1.0, "years": 10.0, "material": "PEI",
                 "blocks": [{"name": "시작 · 멈춤(0 → 최대)", "kmax": 1.0, "kmin": 0.0, "per_use": 2},
                            {"name": "걸림 풀기 역회전(최대 ↔ -최대)", "kmax": 1.0, "kmin": -1.0, "per_use": 1},
                            {"name": "한 바퀴마다 씹는 하중 흔들림(0.4 ~ 1.0)", "kmax": 1.0, "kmin": 0.4, "per_use": "rev"}],
                 "why": "하루 1번 15분 · 43rpm · 10년. 기준 응력 = 최대 비틀림(정격 토크) 해석 값"},
    "믹서기 칼날": {"rpm": 20000.0, "minutes": 1.0, "uses_per_day": 2.0, "years": 7.0, "material": "스테인리스",
                "blocks": [{"name": "시작 · 펄스(0 → 최대)", "kmax": 1.0, "kmin": 0.0, "per_use": 10},
                           {"name": "회전 중 날 떨림(0.8 ~ 1.0)", "kmax": 1.0, "kmin": 0.8, "per_use": "rev"}],
                "why": "하루 2번 1분 · 20,000rpm · 7년 · 한 번에 펄스 10번. 기준 응력 = 얼음 · 언 과일 갈 때 날 뿌리 굽힘 해석 값"},
    "커플링": {"rpm": 43.0, "minutes": 15.0, "uses_per_day": 1.0, "years": 10.0, "material": "POM",
            "blocks": [{"name": "시작 · 멈춤(0 → 최대)", "kmax": 1.0, "kmin": 0.0, "per_use": 2},
                       {"name": "역회전(최대 ↔ -최대)", "kmax": 1.0, "kmin": -1.0, "per_use": 1},
                       {"name": "한 바퀴 흔들림(0.7 ~ 1.0)", "kmax": 1.0, "kmin": 0.7, "per_use": "rev"}],
            "why": "원액기 모터 ↔ 스크류 사이. 하루 1번 15분 · 43rpm · 10년"},
}


class FatigueError(ValueError):
    pass


def material_data(material):
    """피로 값 — 표에 있으면 그대로, 없으면 해석 재질표의 항복 강도로 추정(est=True)."""
    if isinstance(material, dict):
        d = dict(material); d.setdefault("est", False); return d
    if material in FATIGUE:
        return dict(FATIGUE[material], name=material, est=False)
    m = F.MATERIALS.get(material)
    if m is None:
        raise FatigueError(f"재질 없음: {material}")
    metal = m["E"] > 20000
    Su = m["yield"] * (1.6 if metal else 1.1)
    return {"name": material, "Su": Su, "Sf": (0.5 if metal else 0.25) * Su, "Nf": 1e6 if metal else 1e7, "kind": "metal" if metal else "plastic",
            "knee": metal, "est": True, "note": f"표에 없어 추정(항복 {m['yield']:.0f} MPa 기준)"}


def sn_curve(material, surface="molded", size=0.9, rel=0.868):
    md = material_data(material)
    if surface not in SURFACE:
        raise FatigueError(f"표면은 {' · '.join(SURFACE)}")
    Su = md["Su"]
    k_s = min(1.0, 4.51 * Su ** -0.265) if (surface == "machined" and md["kind"] == "metal") else 1.0
    Sf = md["Sf"]
    if md["kind"] == "metal" and md["knee"] and Su > 1400:
        Sf = 700.0
    Se = Sf * k_s * size * rel
    S1 = (0.9 if md["kind"] == "metal" else 0.75) * Su
    if Se >= S1:
        raise FatigueError("피로 강도가 1,000 회 강도보다 큽니다 — 재질 값을 확인하세요")
    b = math.log10(Se / S1) / math.log10(md["Nf"] / 1e3)
    return {"material": md.get("name", "직접"), "Su": Su, "Se": Se, "Ne": md["Nf"], "S1000": S1, "b": b, "knee": md["knee"],
            "kind": md["kind"], "k_surface": k_s, "k_size": size, "k_rel": rel, "surface": surface, "est": md["est"], "note": md["note"]}


def strength_at(curve, N):
    """N 회에서 견디는 진폭(완전 반복) MPa."""
    if N <= 1e3:
        return curve["S1000"]
    if curve["knee"] and N >= curve["Ne"]:
        return curve["Se"]
    return curve["S1000"] * (N / 1e3) ** curve["b"]


def equivalent(curve, sa, sm):
    """Goodman: 평균 응력 sm 이 있는 진폭 sa → 같은 손상의 완전 반복 진폭. 인장 평균만 깎고 압축 평균은 0 으로(보수적)."""
    sm = max(sm, 0.0)
    if sm >= curve["Su"]:
        return math.inf
    return abs(sa) / (1 - sm / curve["Su"])


def cycles_to_failure(curve, sa, sm=0.0):
    s = equivalent(curve, sa, sm)
    if s <= 0:
        return math.inf
    if s >= curve["Su"]:
        return 0.0
    if s >= curve["S1000"]:     # 1e3 회 아래 — 정적 파괴 쪽(1 ~ 1e3 로그 직선)
        return 10 ** (3 * math.log10(curve["Su"] / s) / math.log10(curve["Su"] / curve["S1000"]))
    if curve["knee"] and s <= curve["Se"]:
        return math.inf
    return 1e3 * (s / curve["S1000"]) ** (1 / curve["b"])


def usage_blocks(preset, s_ref, rpm=None, minutes=None, uses_per_day=None):
    """PRESETS 하나 → 해마다 되풀이 수가 붙은 블록. s_ref = 기준(최대) 응력 MPa."""
    p = PRESETS[preset] if isinstance(preset, str) else preset
    rpm = p["rpm"] if rpm is None else rpm; minutes = p["minutes"] if minutes is None else minutes
    upd = p["uses_per_day"] if uses_per_day is None else uses_per_day
    out = []
    for b in p["blocks"]:
        per_use = rpm * minutes if b["per_use"] == "rev" else float(b["per_use"])
        out.append({"name": b["name"], "smax": s_ref * b["kmax"], "smin": s_ref * b["kmin"], "per_year": per_use * upd * 365.0})
    return out


def life(curve, blocks, target_years=10.0):
    """Miner 누적 손상. 돌려줌: 블록별 (진폭 · 평균 · 등가 · 견디는 횟수 · 해마다 손상) · 수명(년) · 무한 수명 안전율 · 판정."""
    rows = []; dy = 0.0; nf_min = math.inf
    for b in blocks:
        sa = (b["smax"] - b["smin"]) / 2; sm = (b["smax"] + b["smin"]) / 2
        N = cycles_to_failure(curve, sa, sm)
        d = 0.0 if N == math.inf else (math.inf if N == 0 else b["per_year"] / N)
        dy += d
        se_ = curve["Se"]
        nf = 1 / (abs(sa) / se_ + max(sm, 0) / curve["Su"]) if (sa or sm > 0) else math.inf   # Goodman 무한 수명 안전율
        nf_min = min(nf_min, nf)
        rows.append({"name": b["name"], "sa": sa, "sm": sm, "s_eq": equivalent(curve, sa, sm), "N": N, "per_year": b["per_year"],
                     "damage_per_year": d})
    years = math.inf if dy == 0 else 1 / dy
    ratio = years / target_years if target_years else math.inf
    verdict = "통과" if ratio >= 2.0 else ("주의" if ratio >= 1.0 else "부족")
    worst = max(rows, key=lambda r: r["damage_per_year"]) if rows else None
    return {"curve": curve, "blocks": rows, "damage_per_year": dy, "life_years": years, "target_years": target_years,
            "life_ratio": ratio, "verdict": verdict, "nf_infinite": nf_min, "worst": worst and worst["name"],
            "damage_target": dy * target_years}


def from_fem(res, preset=None, blocks=None, material=None, stress="max_vm", surface="molded", target_years=None, **use):
    """정적 해석 결과 res(hutia_fem.run · run_part) → 피로 보고. stress = "max_vm" | "vm_p99"(격자 뾰족점 피하기)."""
    s_ref = float(res[stress])
    mat = material or res.get("material")
    p = PRESETS.get(preset) if isinstance(preset, str) else preset
    if blocks is None:
        if p is None:
            raise FatigueError("사용 조건(preset)이나 하중 블록을 주세요")
        blocks = usage_blocks(p, s_ref, **use)
    curve = sn_curve(mat, surface)
    rep = life(curve, blocks, target_years or (p["years"] if p else 10.0))
    rep.update(s_ref=s_ref, stress=stress, preset=preset if isinstance(preset, str) else None, why=(p or {}).get("why", ""))
    return rep


def table(rep):
    """결과 표 줄 [(이름, 값)] — 화면 · 보고서에."""
    c = rep["curve"]; f = lambda x: "∞" if x == math.inf else (f"{x:.3g}" if x < 1e4 else f"{x:.2e}")
    out = [("재질 · 표면", f"{c['material']} · {SURFACE_KO[c['surface']]}" + (" (추정)" if c["est"] else "")),
           ("기준 응력", f"{rep['s_ref']:.3g} MPa ({'최대' if rep['stress'] == 'max_vm' else '99%'})"),
           ("피로 한도 Se(보정)", f"{c['Se']:.3g} MPa @ {c['Ne']:.0e} 회"),
           ("수명", ("∞" if rep["life_years"] == math.inf else f"{rep['life_years']:.3g} 년") + f" (목표 {rep['target_years']:g} 년)"),
           ("판정", f"{rep['verdict']} — 목표의 {f(rep['life_ratio'])} 배"),
           ("무한 수명 안전율(Goodman)", f(rep["nf_infinite"])),
           ("가장 해로운 하중", rep["worst"] or "—")]
    for b in rep["blocks"]:
        out.append((f"  {b['name']}", f"진폭 {b['sa']:.3g} · 평균 {b['sm']:.3g} → 견딤 {f(b['N'])} 회 · 해마다 {b['per_year']:.3g} 회"))
    return out


def plot(rep, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for fn in ("Malgun Gothic", "맑은 고딕"):
        if any(fn in f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = fn; break
    plt.rcParams["axes.unicode_minus"] = False
    c = rep["curve"]
    Ns = [10 ** (3 + k * 0.05) for k in range(0, 141)]
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=120)
    ax.plot(Ns, [strength_at(c, n) for n in Ns], color="#1f4e79", lw=2, label=f"S-N {c['material']}")
    ax.axhline(c["Se"], color="#888", ls="--", lw=1)
    ax.text(Ns[0], c["Se"] * 1.03, f"Se {c['Se']:.3g} MPa", color="#555", fontsize=8)
    for b in rep["blocks"]:
        x = b["per_year"] * rep["target_years"]
        ax.plot([x], [b["s_eq"]], "o", ms=7, color="#c0392b" if b["N"] < x else "#2e9b4f")
        ax.annotate(b["name"], (x, b["s_eq"]), textcoords="offset points", xytext=(6, 4), fontsize=7)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("되풀이 횟수 N"); ax.set_ylabel("등가 진폭 MPa")
    ax.set_title(f"피로 수명 — {rep['verdict']} · " + ("∞" if rep["life_years"] == math.inf else f"{rep['life_years']:.3g} 년"), fontsize=10)
    ax.grid(True, which="both", alpha=0.25); ax.legend(fontsize=8, loc="lower left")
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return path


# ───────── 화면: 구조 해석 패널 아래 묶음 ─────────
def install():
    import hutia_fem_ui as FU
    from PySide6.QtWidgets import QGroupBox, QFormLayout, QComboBox, QDoubleSpinBox, QPushButton, QLabel, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
    P = FU.FemPanel
    if getattr(P, "_fatigue_installed", False):
        return
    P._fatigue_installed = True
    o_init = P.__init__

    def spin(lo, hi, v, dec=1):
        s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(v); return s

    def __init__(self, app):
        o_init(self, app)
        g = QGroupBox("피로 수명(Fatigue) — 해석 응력 × 되풀이 하중"); g.setObjectName("fem_fatigue_box")
        fl = QFormLayout(g)
        self.fat_preset = QComboBox()
        for k in PRESETS:
            self.fat_preset.addItem(k, k)
        self.fat_surface = QComboBox()
        for k in SURFACE:
            self.fat_surface.addItem(SURFACE_KO[k], k)
        self.fat_stress = QComboBox(); self.fat_stress.addItem("최대 응력", "max_vm"); self.fat_stress.addItem("99% 응력(뾰족점 빼기)", "vm_p99")
        self.fat_rpm = spin(1, 50000, 43, 0); self.fat_min = spin(0.1, 600, 15); self.fat_upd = spin(0.1, 50, 1); self.fat_years = spin(1, 50, 10)
        for lab, w in (("사용 조건", self.fat_preset), ("표면", self.fat_surface), ("기준 응력", self.fat_stress), ("회전수 rpm", self.fat_rpm),
                       ("한 번 쓰는 분", self.fat_min), ("하루 쓰는 번", self.fat_upd), ("목표 연수", self.fat_years)):
            fl.addRow(lab, w)
        self.fat_btn = QPushButton("피로 수명 보기"); self.fat_btn.setObjectName("fem_fatigue"); fl.addRow(self.fat_btn)
        self.fat_msg = QLabel("먼저 [해석] 을 돌린 뒤 누르세요"); self.fat_msg.setWordWrap(True); fl.addRow(self.fat_msg)
        self.fat_table = QTableWidget(0, 2); self.fat_table.setHorizontalHeaderLabels(["항목", "값"]); self.fat_table.verticalHeader().hide()
        self.fat_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.fat_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.fat_table.setMinimumHeight(220); fl.addRow(self.fat_table)
        self.fat_preset.currentIndexChanged.connect(lambda _i: _load_preset(self))
        self.fat_btn.clicked.connect(lambda: run_panel(self))
        self.table.parentWidget().layout().addWidget(g)
        _load_preset(self)
    P.__init__ = __init__

    def _load_preset(self):
        p = PRESETS[self.fat_preset.currentData()]
        self.fat_rpm.setValue(p["rpm"]); self.fat_min.setValue(p["minutes"]); self.fat_upd.setValue(p["uses_per_day"]); self.fat_years.setValue(p["years"])
        self.fat_preset.setToolTip(p["why"])

    def run_panel(self):
        if not self.last:
            self.fat_msg.setText("먼저 [해석] 을 돌리세요 — 피로는 해석 응력을 기준으로 봅니다"); return None
        try:
            rep = from_fem(self.last, self.fat_preset.currentData(), stress=self.fat_stress.currentData(), surface=self.fat_surface.currentData(),
                           target_years=self.fat_years.value(), rpm=self.fat_rpm.value(), minutes=self.fat_min.value(), uses_per_day=self.fat_upd.value())
        except FatigueError as e:
            self.fat_msg.setText(f"✗ {e}"); return None
        rows = table(rep)
        self.fat_table.setRowCount(len(rows))
        for r, (a, b) in enumerate(rows):
            self.fat_table.setItem(r, 0, QTableWidgetItem(a)); self.fat_table.setItem(r, 1, QTableWidgetItem(b))
        self.fat_msg.setText(f"{rep['verdict']} — 수명 " + ("∞" if rep["life_years"] == math.inf else f"{rep['life_years']:.3g} 년")
                             + f" (목표 {rep['target_years']:g} 년) · 가정: {rep['why']}")
        try:   # 부품에 적어 두기(.hutia 에 저장)
            fem = self.part().setdefault("fem", {})
            fem["fatigue"] = {"preset": rep["preset"], "surface": self.fat_surface.currentData(), "stress": rep["stress"],
                              "life_years": None if rep["life_years"] == math.inf else rep["life_years"], "verdict": rep["verdict"],
                              "target_years": rep["target_years"]}
        except Exception:
            pass
        self.fat_last = rep
        return rep
    P.fatigue_run = run_panel
