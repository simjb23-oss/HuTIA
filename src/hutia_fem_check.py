# 휴티아 해석 판정표 — 담당: 김호철. 구조 · 진동 · 열 결과(dict)를 받아 「합격 · 주의 · 불합격」 한 장으로 묶는다.
#   구조   max_vm(MPa) ↔ 재질 항복(σy) → 안전율 = σy / max_vm. 2 이상 합격 · 1.2~2 주의 · 1.2 아래 불합격.
#   진동   resonance(겹친 가진 차수)가 있으면 불합격. 가장 가까운 가진과의 여유 %(±band 밖이어도 band×1.5 안이면 주의).
#   열     max_T ↔ t_limit. 한계 - 10°C 아래 합격 · 한계까지 주의 · 넘으면 불합격.
#   재질 · 열량 같은 입력이 가정값이면(res["assumed"] = ["열량 3 W(짐작)", …]) 합격 · 불합격 대신 「보류(가정값)」 — 까닭에 무엇을 가정했는지 적는다(곽두팔 2026-12-10).
#   결과가 없는 칸은 「안 함」. 판정은 해석 결과만 본다(실물 시험 대신이 아님 — 사람이 승인 때 같이 본다).
#   PLM 승인 흐름에 붙이기: attach(part, rows) → part["plm"]["analysis"] (승인본 사진에 같이 남는다).
import hutia_fem as F

SF_OK, SF_WARN = 2.0, 1.2
T_MARGIN = 10.0
YIELD = {"스테인리스": 205.0, "알루미늄": 95.0, "PP": 30.0, "트라이탄": 44.0, "POM": 62.0, "ABS": 40.0, "PC": 62.0, "PET": 55.0, "PBT": 50.0,
         "실리콘": 6.0, "강": 250.0}


def _yield(material, res):
    for k in ("yield", "sy", "sigma_y"):
        if res.get(k):
            return float(res[k])
    try:
        m = F.MATERIALS.get(material) if hasattr(F, "MATERIALS") else None
        if m and m.get("yield"):
            return float(m["yield"])
    except Exception:
        pass
    for k, v in YIELD.items():
        if material and k in str(material):
            return v
    return None


def structural(res):
    if not res:
        return {"kind": "구조", "verdict": "안 함", "why": "구조 해석 결과 없음"}
    vm = float(res.get("max_vm") or res.get("max_vm_MPa") or 0.0)
    sy = _yield(res.get("material"), res)
    if sy is None or vm <= 0:
        return {"kind": "구조", "verdict": "주의", "why": f"항복 강도를 모름({res.get('material')}) — 사람이 확인", "max_vm": vm}
    sf = sy / vm
    v = "합격" if sf >= SF_OK else ("주의" if sf >= SF_WARN else "불합격")
    return {"kind": "구조", "verdict": v, "why": f"최대 응력 {vm:.2f} MPa · 항복 {sy:g} MPa · 안전율 {sf:.2f}(기준 {SF_OK:g})", "sf": round(sf, 3)}


def vibration(res):
    if not res:
        return {"kind": "진동", "verdict": "안 함", "why": "진동 해석 결과 없음"}
    if res.get("resonance"):
        h = res["resonance"][0]
        return {"kind": "진동", "verdict": "불합격",
                "why": f"{h['mode']}차 {h['f_hz']:g} Hz 가 {h['source']} {h['rpm']:g} rpm × {h['order']}차({h['f_exc_hz']:g} Hz)와 {h['gap_pct']:+.1f}%",
                "hits": len(res["resonance"])}
    band = float(res.get("band", 0.15))
    best = None
    for s in res.get("sources") or []:
        f0 = float(s["rpm"]) / 60.0
        for k in (1, 2, 3):
            fe = f0 * k
            for i, f in enumerate(res.get("freqs_hz") or []):
                g = abs(f - fe) / fe if fe > 0 else 9e9
                if best is None or g < best[0]:
                    best = (g, i + 1, f, s, k, fe)
    if best is None:
        return {"kind": "진동", "verdict": "합격", "why": f"가진원 없음 — 1차 {res['freqs_hz'][0]:g} Hz" if res.get("freqs_hz") else "가진원 없음"}
    g, i, f, s, k, fe = best
    v = "주의" if g <= band * 1.5 else "합격"
    return {"kind": "진동", "verdict": v, "why": f"가장 가까운: {i}차 {f:.1f} Hz ↔ {s['name']} × {k}차 {fe:.1f} Hz, 여유 {100 * g:.1f}%(기준 ±{100 * band:.0f}%)",
            "margin_pct": round(100 * g, 2)}


def thermal(res):
    if not res:
        return {"kind": "열", "verdict": "안 함", "why": "열 해석 결과 없음"}
    t, lim = float(res["max_T"]), res.get("t_limit")
    if not lim:
        return {"kind": "열", "verdict": "주의", "why": f"최고 {t:.1f}°C — 재질 사용 한계를 모름"}
    v = "합격" if t <= lim - T_MARGIN else ("주의" if t <= lim else "불합격")
    return {"kind": "열", "verdict": v, "why": f"최고 {t:.1f}°C · 한계 {lim:g}°C · 여유 {lim - t:.1f}°C(기준 {T_MARGIN:g}°C)", "margin_C": round(lim - t, 2)}


HOLD = "보류(가정값)"
ORDER = {"불합격": 0, HOLD: 1, "주의": 2, "합격": 3, "안 함": 4}


def _hold(row, res):
    """입력에 가정값이 있으면 판정을 보류로 바꾸고 원래 계산 결과는 까닭 뒤에 남긴다."""
    a = (res or {}).get("assumed")
    if not a or row["verdict"] == "안 함":
        return row
    a = [a] if isinstance(a, str) else list(a)
    return {**row, "verdict": HOLD, "why": f"가정: {' · '.join(a)} — 계산값 {row['why']}(가정대로면 {row['verdict']})", "assumed": a}


def verdict(struct=None, modal=None, therm=None):
    """{"overall": 불합격|보류|주의|합격|안 함, "rows": [...]} — 하나라도 불합격이면 불합격, 그다음 가정값 칸이 있으면 보류."""
    rows = [_hold(structural(struct), struct), _hold(vibration(modal), modal), _hold(thermal(therm), therm)]
    done = [r["verdict"] for r in rows if r["verdict"] != "안 함"]
    overall = min(done, key=ORDER.get) if done else "안 함"
    if overall == HOLD:
        overall = "보류"
    return {"overall": overall, "rows": rows}


def attach(part, v):
    """판정을 부품 PLM 기록에 붙인다(승인 때 같이 보도록)."""
    part.setdefault("plm", {})["analysis"] = {"overall": v["overall"], "rows": [{k: r[k] for k in ("kind", "verdict", "why")} for r in v["rows"]]}
    return part["plm"]["analysis"]


def lines(v):
    return [f"[{v['overall']}] 해석 판정"] + [f"  {r['kind']}: {r['verdict']} — {r['why']}" for r in v["rows"]]
