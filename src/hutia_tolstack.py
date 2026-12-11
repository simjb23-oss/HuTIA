# 휴티아 조립 공차 누적 분석(카티아 3D FTA / TolAnalyst 같은 것) — 1D 치수 고리 + 2D/3D 벡터 고리 간단판
#   Link(이름, 공칭, 위 공차, 아래 공차, 방향 ±1, 분포 "normal"|"uniform"|"triangular")
#   analyze(links, lsl, usl, n=100000, seed=1)  → 최악 조건(WC) · RSS · 몬테카를로(평균 · σ · Cp/Cpk · ppm · 고리별 기여도 %)
#   analyze_vec(vlinks, target, radius)          → 2D/3D 벡터 고리(성분마다 독립 1D) + 결과 벡터가 목표에서 벗어난 거리(MC)
#   from_fta_stack(st)                           → hutia_fta.stackup() 결과(rows: mean, half)를 고리로
#   from_fta_dim(a, direction, radius=False)     → hutia_fta 치수 주석 한 줄(value, tol)을 고리로
#   juicer_example() · plot_histogram(res, 경로) · report_lines(res)
# 분포 σ 규칙(공차 반폭 a = (위-아래)/2, 중앙 = 공칭 + (위+아래)/2):
#   정규 σ = a/k (k = 3, 공차 폭 = ±3σ) · 균일 σ = a/√3 · 삼각(대칭) σ = a/√6
import math
import os
from dataclasses import dataclass, field

import numpy as np

DISTS = ("normal", "uniform", "triangular")
OUT_DIR = r"C:\hutia_run\hu-cad\out\tolstack"
N_MC = 100_000
SEED = 20261211


@dataclass
class Link:
    name: str
    nominal: float
    upper: float = 0.0          # 위 편차(예: +0.1)
    lower: float = 0.0          # 아래 편차(예: -0.05), 위 ≥ 아래
    direction: int = 1          # +1 = 틈을 키움, -1 = 틈을 줄임
    dist: str = "normal"
    k: float = 3.0              # 정규 분포에서 공차 반폭 = k·σ
    source: str = ""            # FTA 주석 id 등

    def __post_init__(self):
        if self.direction not in (1, -1):
            raise ValueError(f"{self.name}: 방향은 +1 또는 -1")
        if self.dist not in DISTS:
            raise ValueError(f"{self.name}: 분포는 {DISTS} 중 하나")
        if self.upper < self.lower:
            raise ValueError(f"{self.name}: 위 공차가 아래 공차보다 작습니다")
        if self.k <= 0:
            raise ValueError(f"{self.name}: k > 0")

    @classmethod
    def sym(cls, name, nominal, tol, direction=1, dist="normal", **kw):
        return cls(name, nominal, abs(tol), -abs(tol), direction, dist, **kw)

    @property
    def mid(self):   # 공차 중앙값(비대칭이면 공칭과 다름)
        return self.nominal + (self.upper + self.lower) / 2

    @property
    def half(self):
        return (self.upper - self.lower) / 2

    @property
    def sigma(self):
        a = self.half
        if self.dist == "normal":
            return a / self.k
        if self.dist == "uniform":
            return a / math.sqrt(3)
        return a / math.sqrt(6)

    def sample(self, rng, n):
        m, a = self.mid, self.half
        if a == 0:
            return np.full(n, m)
        if self.dist == "normal":
            return rng.normal(m, a / self.k, n)
        if self.dist == "uniform":
            return rng.uniform(m - a, m + a, n)
        return rng.triangular(m - a, m, m + a, n)


def _norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _cp(mu, sd, lsl, usl):
    if sd <= 0:
        return None, None
    cp = (usl - lsl) / (6 * sd) if lsl is not None and usl is not None else None
    c = []
    if usl is not None:
        c.append((usl - mu) / (3 * sd))
    if lsl is not None:
        c.append((mu - lsl) / (3 * sd))
    return cp, (min(c) if c else None)


def worst_case(links):
    nom = sum(l.direction * l.nominal for l in links)
    mid = sum(l.direction * l.mid for l in links)
    w = sum(l.half for l in links)
    return {"nominal": nom, "mid": mid, "half": w, "min": mid - w, "max": mid + w}


def rss(links):
    mid = sum(l.direction * l.mid for l in links)
    h = math.sqrt(sum(l.half ** 2 for l in links))
    sd = math.sqrt(sum(l.sigma ** 2 for l in links))
    return {"mid": mid, "half": h, "min": mid - h, "max": mid + h, "sigma": sd, "min3s": mid - 3 * sd, "max3s": mid + 3 * sd}


def monte_carlo(links, n=N_MC, seed=SEED):
    rng = np.random.default_rng(seed)
    terms = np.stack([l.direction * l.sample(rng, n) for l in links])  # (고리, n)
    return terms.sum(axis=0), terms


def analyze(links, lsl=None, usl=None, n=N_MC, seed=SEED, name="치수 고리"):
    """1D 치수 고리 분석. lsl/usl = 결과(틈) 규격 아래/위 한계(None 허용)."""
    links = list(links)
    if not links:
        raise ValueError("고리가 비었습니다")
    wc, rs = worst_case(links), rss(links)
    y, terms = monte_carlo(links, n, seed)
    mu, sd = float(y.mean()), float(y.std(ddof=1))
    out = np.zeros(n, bool)
    if lsl is not None:
        out |= y < lsl
    if usl is not None:
        out |= y > usl
    ppm = float(out.mean() * 1e6)
    th_ppm = None
    if rs["sigma"] > 0:
        p = 0.0
        if lsl is not None:
            p += _norm_cdf((lsl - rs["mid"]) / rs["sigma"])
        if usl is not None:
            p += 1 - _norm_cdf((usl - rs["mid"]) / rs["sigma"])
        th_ppm = p * 1e6
    cp, cpk = _cp(mu, sd, lsl, usl)
    var_th = sum(l.sigma ** 2 for l in links)
    wsum = sum(l.half for l in links)
    tv = terms.var(axis=1, ddof=1)
    rows = []
    for i, l in enumerate(links):
        rows.append({"name": l.name, "nominal": l.nominal, "upper": l.upper, "lower": l.lower, "dir": l.direction,
                     "dist": l.dist, "mid": l.mid, "half": l.half, "sigma": l.sigma, "source": l.source,
                     "pct_wc": 100 * l.half / wsum if wsum else 0.0,
                     "pct_rss": 100 * l.sigma ** 2 / var_th if var_th else 0.0,
                     "pct_mc": 100 * float(tv[i] / tv.sum()) if tv.sum() > 0 else 0.0})
    return {"name": name, "links": rows, "lsl": lsl, "usl": usl, "n": n, "seed": seed,
            "wc": wc, "rss": rs, "mc": {"mean": mu, "std": sd, "min": float(y.min()), "max": float(y.max()),
                                        "cp": cp, "cpk": cpk, "ppm": ppm, "ppm_theory": th_ppm},
            "samples": y}


# ───────── 2D/3D 벡터 고리(간단판: 성분마다 독립) ─────────
@dataclass
class VecLink:
    name: str
    nominal: tuple                       # (x, y) 또는 (x, y, z)
    tol: tuple = ()                      # 성분마다 ± 숫자 또는 (위, 아래)
    direction: int = 1
    dist: str = "normal"
    k: float = 3.0

    def components(self):
        d = len(self.nominal)
        tol = list(self.tol) + [0.0] * (d - len(self.tol))
        out = []
        for i, (v, t) in enumerate(zip(self.nominal, tol[:d])):
            up, lo = (float(t[0]), float(t[1])) if isinstance(t, (tuple, list)) else (abs(t), -abs(t))
            out.append(Link(f"{self.name}[{'xyz'[i]}]", float(v), up, lo, self.direction, self.dist, self.k))
        return out


def analyze_vec(vlinks, target=None, radius=None, n=N_MC, seed=SEED, name="벡터 고리"):
    """성분(x, y[, z])마다 1D 분석 + 결과 점이 target 에서 벗어난 거리 |Δ| (MC). radius = 허용 반경(위치도 Ø/2)."""
    vlinks = list(vlinks)
    dim = len(vlinks[0].nominal)
    if any(len(v.nominal) != dim for v in vlinks):
        raise ValueError("벡터 차원이 다릅니다")
    comps = [v.components() for v in vlinks]
    axes = []
    ys = []
    for i in range(dim):
        r = analyze([c[i] for c in comps], n=n, seed=seed + i, name=f"{name} {'xyz'[i]}")
        axes.append(r); ys.append(r["samples"])
    P = np.stack(ys, axis=1)
    mid = np.array([a["rss"]["mid"] for a in axes])
    tgt = mid if target is None else np.asarray(target, float)
    dev = np.linalg.norm(P - tgt, axis=1)
    sig = np.array([a["rss"]["sigma"] for a in axes])
    wc_half = np.array([a["wc"]["half"] for a in axes])
    res = {"name": name, "dim": dim, "axes": axes, "target": tgt.tolist(), "mid": mid.tolist(),
           "wc_radius": float(np.linalg.norm(mid - tgt) + np.linalg.norm(wc_half)),   # 모든 성분이 동시에 최악일 때
           "sigma": sig.tolist(), "dev_mean": float(dev.mean()), "dev_std": float(dev.std(ddof=1)),
           "dev_p99865": float(np.quantile(dev, 0.99865)), "radius": radius, "dev": dev}
    if radius is not None:
        res["ppm"] = float((dev > radius).mean() * 1e6)
    return res


# ───────── hutia_fta 데이터 받기 ─────────
def from_fta_stack(st, dist="normal"):
    """hutia_fta.stackup() 결과 → 고리 목록. 각 줄의 mean(반경 기여, 부호 포함) ± half 를 그대로 쓴다(방향 +1).
    WC 결과 = st["worst_min"/"worst_max"], RSS 반폭 = √Σhalf² 와 같아진다."""
    out = []
    for r in st["rows"]:
        out.append(Link(r["name"], float(r["mean"]), float(r["half"]), -float(r["half"]), 1, r.get("dist", dist),
                        source=r.get("fta", "")))
    return out


def from_fta_dim(a, direction=1, radius=False, dist="normal", name=None):
    """hutia_fta 치수 주석 한 줄 {"value", "tol"(± 숫자 | [위, 아래] | None), "text", "id"} → Link. radius=True 면 지름을 반경으로(÷2)."""
    t = a.get("tol")
    if t is None:
        import hutia_drawing_auto as DA   # 일반 공차(2768-m) — 필요할 때만
        t = DA.lin_tol(a["value"])
    up, lo = (float(t[0]), float(t[1])) if isinstance(t, (list, tuple)) else (abs(float(t)), -abs(float(t)))
    s = 0.5 if radius else 1.0
    return Link(name or a.get("text") or a.get("key", "치수"), a["value"] * s, up * s, lo * s, direction, dist,
                source=a.get("id", ""))


# ───────── 원액기 예제: 스크류 ↔ 드럼 틈(반경) ─────────
def juicer_links():
    return [
        Link("드럼 안지름 Ø73 +0.10/0 (반경)", 36.5, 0.05, 0.0, +1, "normal"),
        Link("스크류 바깥지름 Ø72 0/-0.08 (반경)", 36.0, 0.0, -0.04, -1, "normal"),
        Link("축 흔들림 TIR 0.05 → 편심 0~0.025", 0.0, 0.025, 0.0, -1, "uniform"),
        Link("베어링 반경 틈 0~0.02", 0.0, 0.02, 0.0, -1, "triangular"),
        Link("드럼-스크류 조립 동축 ±0.03", 0.0, 0.03, -0.03, -1, "normal"),
    ]


JUICER_SPEC = (0.47, 0.62)   # 반경 틈 규격(mm): 너무 좁으면 닿음·마모, 너무 넓으면 착즙률 떨어짐


def juicer_example(n=N_MC, seed=SEED):
    return analyze(juicer_links(), *JUICER_SPEC, n=n, seed=seed, name="원액기 스크류-드럼 반경 틈")


# ───────── 출력 ─────────
def _f(x, p=4):
    return "-" if x is None else f"{x:.{p}f}"


def report_lines(res):
    wc, rs, mc = res["wc"], res["rss"], res["mc"]
    out = [f"[{res['name']}] 고리 {len(res['links'])}개 · 규격 {_f(res['lsl'])} ~ {_f(res['usl'])}",
           "고리 | 공칭 | 위/아래 | 방향 | 분포 | σ | 기여 WC% | RSS% | MC%"]
    for r in res["links"]:
        out.append(f"{r['name']} | {r['nominal']:g} | {r['upper']:+g}/{r['lower']:+g} | {r['dir']:+d} | {r['dist']} | "
                   f"{r['sigma']:.4f} | {r['pct_wc']:.1f} | {r['pct_rss']:.1f} | {r['pct_mc']:.1f}")
    out.append(f"공칭 {wc['nominal']:.4f} · 중앙 {wc['mid']:.4f}")
    out.append(f"WC  {wc['min']:.4f} ~ {wc['max']:.4f} (±{wc['half']:.4f})")
    out.append(f"RSS {rs['min']:.4f} ~ {rs['max']:.4f} (±{rs['half']:.4f}) · 통계 σ {rs['sigma']:.4f} → ±3σ {rs['min3s']:.4f} ~ {rs['max3s']:.4f}")
    out.append(f"MC(N={res['n']}, seed={res['seed']}) 평균 {mc['mean']:.4f} · σ {mc['std']:.4f} · Cp {_f(mc['cp'], 3)} · "
               f"Cpk {_f(mc['cpk'], 3)} · 불량 {mc['ppm']:.0f} ppm (정규 이론 {_f(mc['ppm_theory'], 0)} ppm)")
    return out


def _font(plt):
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def plot_histogram(res, path=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _font(plt)
    path = path or os.path.join(OUT_DIR, "tolstack_hist.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    y, mc, wc, rs = res["samples"], res["mc"], res["wc"], res["rss"]
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(13, 5.2), gridspec_kw={"width_ratios": [1.6, 1]})
    ax.hist(y, bins=120, density=True, color="#9db4d6", edgecolor="none", label=f"MC N={res['n']:,}")
    xs = np.linspace(min(y.min(), wc["min"]), max(y.max(), wc["max"]), 400)
    s = rs["sigma"]
    if s > 0:
        ax.plot(xs, np.exp(-0.5 * ((xs - rs["mid"]) / s) ** 2) / (s * math.sqrt(2 * math.pi)), color="#1f3b70", lw=1.4, label="RSS 정규 근사")
    for x, c, ls, lab in ((wc["min"], "#c0392b", ":", "WC"), (wc["max"], "#c0392b", ":", None),
                          (rs["min3s"], "#7d3c98", "--", "RSS ±3σ"), (rs["max3s"], "#7d3c98", "--", None),
                          (res["lsl"], "black", "-", "규격"), (res["usl"], "black", "-", None)):
        if x is not None:
            ax.axvline(x, color=c, ls=ls, lw=1.3, label=lab)
    ax.set_title(f"{res['name']}\n평균 {mc['mean']:.4f} · σ {mc['std']:.4f} · Cpk {_f(mc['cpk'], 2)} · {mc['ppm']:.0f} ppm", fontsize=11)
    ax.set_xlabel("결과 치수 (mm)"); ax.set_ylabel("확률 밀도"); ax.legend(fontsize=8, frameon=False)
    names = [r["name"] for r in res["links"]][::-1]
    pc = [r["pct_mc"] for r in res["links"]][::-1]
    bx.barh(names, pc, color="#3a6ea5")
    for i, v in enumerate(pc):
        bx.text(v + 0.5, i, f"{v:.1f}%", va="center", fontsize=8)
    bx.set_xlim(0, max(pc) * 1.2 + 1); bx.set_xlabel("분산 기여도 (%)"); bx.set_title("고리별 기여도(MC)", fontsize=11)
    bx.tick_params(axis="y", labelsize=8)
    for a in (ax, bx):
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(path, dpi=130); plt.close(fig)
    return path


def plot_vec(res, path=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _font(plt)
    path = path or os.path.join(OUT_DIR, "tolstack_vec.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 5))
    x, y = res["axes"][0]["samples"][:5000], res["axes"][1]["samples"][:5000]
    ax.scatter(x, y, s=2, alpha=0.3, color="#3a6ea5")
    if res["radius"]:
        t = np.linspace(0, 2 * np.pi, 200)
        ax.plot(res["target"][0] + res["radius"] * np.cos(t), res["target"][1] + res["radius"] * np.sin(t), "k-", lw=1.2, label="허용 영역")
        ax.legend(fontsize=8, frameon=False)
    ax.set_aspect("equal"); ax.set_title(f"{res['name']} — XY 점 (5000개)", fontsize=11)
    bx.hist(res["dev"], bins=100, color="#9db4d6")
    if res["radius"]:
        bx.axvline(res["radius"], color="black", lw=1.2)
    bx.set_title(f"목표에서 거리 |Δ| · 평균 {res['dev_mean']:.4f} · {res.get('ppm', 0):.0f} ppm", fontsize=11)
    bx.set_xlabel("mm")
    fig.tight_layout(); fig.savefig(path, dpi=120); plt.close(fig)
    return path


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    r = juicer_example()
    print("\n".join(report_lines(r)))
    print(plot_histogram(r))
