# -*- coding: utf-8 -*-
"""
Глава 3, подраздел 3.1. Верификация метода.
  - RBTS Bus 2: общий алгоритм категорий (2.4)-(2.7) на графе, сравнение с опубликованными данными;
  - сравнение распределения SAIDI (К4, БПФ) с хронологическим моделированием;
  - оценка допущения о сохранении перевода (п. 2.2.1) на тестовой сети Бухар-Жырауского РЭС.
Запуск: python glava3.py  -> рисунки 3.1-3.3 в ./fig, таблицы 3.1-3.4 в консоли.
Нужен glava2.py в той же папке (для п. 3.1.5).
"""
import os
import numpy as np
import networkx as nx
import matplotlib.pyplot as plt
from scipy import stats
from matplotlib.ticker import FuncFormatter

os.makedirs("fig", exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
COMMA = FuncFormatter(lambda v, p: f"{v:g}".replace(".", ","))
def fmt(x, n=2): return f"{x:.{n}f}".replace(".", ",")
H = 8760

# ------------------------------------------------------------ ДАННЫЕ RBTS BUS 2
# Allan R.N., Billinton R. et al. IEEE Trans. Power Systems, 1991, 6(2), 813-820.
LEN = {}
for s in (2, 6, 10, 14, 17, 21, 25, 28, 30, 34): LEN[s] = 0.60
for s in (1, 4, 7, 9, 12, 16, 19, 22, 24, 27, 29, 32, 35): LEN[s] = 0.75
for s in (3, 5, 8, 11, 13, 15, 18, 20, 23, 26, 31, 33, 36): LEN[s] = 0.80
LAM_LINE, R_LINE = 0.065, 5.0          # 1/(км·год), ч
LAM_TR, R_TR = 0.015, 200.0            # трансформатор 11/0,415 кВ (ремонт, не замена)
T_SW = 1.0                             # время переключений, ч

LP = {}                                # узел: (потребители, P_ср, МВт)
for i in (1, 2, 3, 10, 11): LP[i] = (210, 0.535)
for i in (12, 17, 18, 19): LP[i] = (200, 0.450)
LP[8] = (1, 1.000); LP[9] = (1, 1.150)
for i in (4, 5, 13, 14, 20, 21): LP[i] = (1, 0.566)
for i in (6, 7, 15, 16, 22): LP[i] = (10, 0.454)

# Структура фидеров: последовательность (участок, 'M' - магистраль / 'L' - отпайка).
# Отпайка присоединяется к узлу после последнего участка магистрали.
# F1, F2 - по схеме [Allan 1991]; F3, F4 - восстановлены по опубликованным показателям.
FEEDERS = {
    "F1": ([(1, "M"), (2, "L"), (3, "L"), (4, "M"), (5, "L"), (6, "L"), (7, "M"), (8, "L"),
            (9, "L"), (10, "M"), (11, "L")], [1, 2, 3, 4, 5, 6, 7], True),
    "F2": ([(12, "M"), (13, "L"), (14, "M"), (15, "L")], [8, 9], False),
    "F3": ([(16, "M"), (17, "L"), (18, "L"), (19, "L"), (20, "L"), (21, "L"), (22, "M"),
            (23, "M"), (24, "L"), (25, "M")], [10, 11, 12, 13, 14, 15], True),
    "F4": ([(26, "M"), (27, "L"), (28, "L"), (29, "M"), (30, "L"), (31, "L"), (32, "L"),
            (33, "L"), (34, "M"), (35, "M"), (36, "L")], [16, 17, 18, 19, 20, 21, 22], True),
}
TIES = [("F1", "F2"), ("F3", "F4")]
PUBLISHED = {"F1": (0.248, 3.623), "F2": (0.140, 0.522), "F3": (0.250, 3.62), "F4": (0.247, 3.61),
             "Сеть": (0.248, 3.61)}

# ------------------------------------------------------------ ПОСТРОЕНИЕ ГРАФА
def build_rbts():
    """Граф (2.1): элементы и коммутационные аппараты - отдельные рёбра (2.3)."""
    G = nx.Graph(); elems = {}
    def add_elem(name, a, b, lam, r):
        G.add_edge(a, b, kind="elem", name=name); elems[name] = (lam, r, (a, b))
    def add_dev(a, b, kind, closed=True):
        G.add_edge(a, b, kind=kind, closed=closed)
    last = {}
    for f, (pattern, lps, trafo) in FEEDERS.items():
        node = "BUS"; j = 0; lp_iter = iter(lps); first = True
        for s, t in pattern:
            if t == "M":
                a = f"{f}_n{j}_out"
                add_dev(node, a, "Q" if first else "QS")      # выключатель или разъединитель
                j += 1; b = f"{f}_n{j}"
                add_elem(f"L{s}", a, b, LAM_LINE * LEN[s], R_LINE)
                node = b; first = False
            else:
                lp = next(lp_iter)
                a = f"LP{lp}_fuse"
                add_dev(node, a, "Q")                         # предохранитель отпайки
                add_elem(f"L{s}", a, f"LP{lp}_lat", LAM_LINE * LEN[s], R_LINE)
                if trafo:
                    add_elem(f"T{lp}", f"LP{lp}_lat", f"LP{lp}", LAM_TR, R_TR)
                else:
                    add_dev(f"LP{lp}_lat", f"LP{lp}", "wire")
        last[f] = node
    for f1, f2 in TIES:
        add_dev(last[f1], last[f2], "T", closed=False)
    return G, elems

def comp_nodes(G, elem_edge, cut):
    """comp(k; G \\ cut) - вершины компоненты связности, содержащей элемент (2.4)-(2.5)."""
    H_ = nx.Graph((u, v, d) for u, v, d in G.edges(data=True) if not cut(d))
    H_.add_nodes_from(G.nodes)
    return nx.node_connected_component(H_, elem_edge[0])

def supplied(G, removed, tie_closed):
    H_ = nx.Graph((u, v) for u, v, d in G.edges(data=True)
                  if (d["kind"] != "T" or tie_closed) and u not in removed and v not in removed)
    return nx.node_connected_component(H_, "BUS") if "BUS" in H_ else set()

def categories(G, elems):
    """Категории узлов (2.7) для каждого отказа по правилам (2.4)-(2.6)."""
    cat = {}
    for name, (lam, r, edge) in elems.items():
        ZQ = comp_nodes(G, edge, lambda d: d["kind"] in ("Q",) or (d["kind"] == "T" and not d["closed"]))
        ZS = comp_nodes(G, edge, lambda d: d["kind"] in ("Q", "QS", "T"))
        s1 = supplied(G, ZQ, False); s2 = supplied(G, ZS, False); s3 = supplied(G, ZS, True)
        c = {}
        for i in LP:
            n = f"LP{i}"
            c[i] = "C0" if n in s1 else "C1" if n in s2 else "C2" if n in s3 else "C3"
        cat[name] = c
    return cat

def indices(cat, elems, pi=1.0):
    """Классические показатели узлов (2.8), (2.19) при детерминированных τ и r."""
    res = {}
    for i in LP:
        lam_i = U_i = 0.0
        for name, (lam, r, _) in elems.items():
            c = cat[name][i]
            if c == "C0": continue
            dur = {"C1": T_SW, "C2": pi * T_SW + (1 - pi) * r, "C3": r}[c]
            lam_i += lam; U_i += lam * dur
        res[i] = (lam_i, U_i)
    return res

def system(res, lps):
    N = sum(LP[i][0] for i in lps)
    saifi = sum(res[i][0] * LP[i][0] for i in lps) / N
    saidi = sum(res[i][1] * LP[i][0] for i in lps) / N
    ens = sum(res[i][1] * LP[i][1] for i in lps)
    return saifi, saidi, saidi / saifi, 1 - saidi / H, ens

# ------------------------------------------------ К4 (БПФ) и хронологическое моделирование
def lognorm(mean, cv):
    s2 = np.log(1 + cv ** 2)
    return stats.lognorm(s=np.sqrt(s2), scale=np.exp(np.log(mean) - s2 / 2))

CV = {"L": 1.0, "T": 0.8}

def event_severity(cat, name, D):
    """Вклад одного отказа в SAIDI при длительности ремонта D (векторно)."""
    N = sum(v[0] for v in LP.values())
    s = np.zeros_like(D)
    for i, c in cat[name].items():
        if c == "C0": continue
        r = np.minimum(T_SW, D) if c in ("C1", "C2") else D
        s += LP[i][0] * r / N
    return s

def k4_fft(cat, elems, dx=0.01, ng=2 ** 14, n=20000, seed=1):
    rng = np.random.default_rng(seed)
    L = sum(v[0] for v in elems.values()); fz = np.zeros(ng)
    for name, (lam, r, _) in elems.items():
        D = lognorm(r, CV[name[0]]).rvs(n, random_state=rng)
        s = event_severity(cat, name, D)
        fz += lam / L * np.bincount(np.minimum(np.round(s / dx).astype(int), ng - 1), minlength=ng) / n
    pmf = np.clip(np.real(np.fft.ifft(np.exp(L * (np.fft.fft(fz) - 1)))), 0, None)
    return np.arange(ng) * dx, pmf

def chrono_mc(cat, elems, years=20000, seed=7):
    """Хронологическое моделирование: чередование работы (эксп.) и ремонта (логнорм.)
    каждого элемента; элемент не может отказать во время своего ремонта."""
    rng = np.random.default_rng(seed)
    saidi = np.zeros(years)
    T_end = years * H
    for name, (lam, r, _) in elems.items():
        D_dist = lognorm(r, CV[name[0]])
        t = 0.0
        mtbf = H / lam
        while True:
            t += rng.exponential(mtbf)
            if t >= T_end: break
            D = float(D_dist.rvs(random_state=rng))
            saidi[int(t // H)] += float(event_severity(cat, name, np.array([D]))[0])
            t += D
    return saidi

# ------------------------------------------------------------ РИСУНКИ
def fig_3_1(G):
    """Рисунок 3.1 - Расчётная схема RBTS Bus 2 (фидеры F1, F2)"""
    fig, ax = plt.subplots(figsize=(12, 5))
    y0 = {"F1": 3.0, "F2": 0.0}
    for f in ("F1", "F2"):
        pattern, lps, trafo = FEEDERS[f]
        x = 0; lp_it = iter(lps); y = y0[f]; nlat = 0; xs = 0
        ax.plot([0, 0], [y - .3, y + .3], "k", lw=3)
        for s, t in pattern:
            if t == "M":
                ax.plot([x, x + 2], [y, y], "k", lw=2)
                ax.text(x + 1, y + .12, str(s), ha="center", fontsize=9)
                ax.plot(x + .15, y, "s", ms=6, mfc="white", mec="k")      # Q или QS
                xs = x; x += 2; nlat = 0
            else:
                lp = next(lp_it); xl = x - .75 + .45 * nlat; nlat += 1
                yy = y - 1.0 if f == "F1" else y + 1.0
                ax.plot([xl, xl], [y, yy], "k", lw=1)
                ax.text(xl + .07, (y + yy) / 2, str(s), fontsize=8)
                ax.plot(xl, yy, "v" if f == "F1" else "^", ms=7, color="tab:blue")
                ax.text(xl, yy + (-.3 if f == "F1" else .18), f"LP{lp}", ha="center", fontsize=8)
        ax.text(-.2, y, f, ha="right", va="center", fontsize=11, weight="bold")
        if f == "F1": xe = x
        else: x2 = x
    ax.plot([xe, xe, x2], [3.0, 0.0, 0.0], "--", color="tab:red")
    ax.text(xe + .1, 1.5, "н.р.", color="tab:red")
    ax.text(0, 4.0, "□ – головной выключатель или разъединитель; ▼ – узел нагрузки (отпайка с предохранителем, "
            "в F1 – с ТП 11/0,4 кВ); 1…15 – номера участков", fontsize=9)
    ax.axis("off"); ax.set_xlim(-1, xe + 1)
    fig.savefig("fig/ris_3_1_rbts.png", dpi=200, bbox_inches="tight")

def fig_3_2(x, pmf, mc):
    """Рисунок 3.2 - Функция превышения SAIDI RBTS Bus 2: БПФ и хронологическое моделирование"""
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.plot(x, 1 - np.cumsum(pmf), lw=2, label="К4: составной пуассоновский закон (БПФ)")
    xs = np.sort(mc); ax.step(xs, 1 - np.arange(1, len(xs) + 1) / len(xs), "--", color="tab:orange",
                              label="хронологическое моделирование, 20 000 лет")
    ax.set_xlim(0, 14); ax.set_ylim(0, 1)
    ax.set_xlabel("SAIDI за год, ч"); ax.set_ylabel("P(SAIDI > s)")
    ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA)
    ax.grid(alpha=.3); ax.legend(fontsize=9)
    fig.savefig("fig/ris_3_2_rbts_raspr.png", dpi=200, bbox_inches="tight")

# ------------------------------------------------ П. 3.1.5: проверка допущения о переводе
def strict_vs_basic(n=200000, seed=3):
    import importlib.util
    spec = importlib.util.spec_from_file_location("g2", os.path.join(os.path.dirname(os.path.abspath(__file__)), "glava2.py"))
    g2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(g2)
    rng = np.random.default_rng(seed); out = {}
    for (i, k) in [(10, 7), (14, 11), (10, 5), (14, 6)]:
        lam, ED, cv = g2.ELEM[k]
        D = g2.lognorm(ED, cv).rvs(n, random_state=rng)
        tau = g2.TAU.rvs(n, random_state=rng)
        h0 = rng.integers(0, H, n)
        d = g2.DELTA[k][i].astype(float); d2 = np.concatenate([d, d[:400]])
        basic = np.where(d[h0] == 1, np.minimum(tau, D), D)
        # строгий вариант: после переключений узел питается только в часы с δ = 1
        strict = np.minimum(tau, D).copy()
        for j in range(n):
            if D[j] > tau[j]:
                t0 = h0[j] + tau[j]; t1 = h0[j] + D[j]
                hrs = np.arange(int(np.floor(t0)), int(np.ceil(t1)))
                w = np.minimum(hrs + 1, t1) - np.maximum(hrs, t0)
                strict[j] += float(np.sum(w * (1 - d2[hrs])))
        out[(i, k)] = (lam, basic.mean(), strict.mean(), g2.PI[(i, k)])
    return out, g2

def fig_3_3(res):
    """Рисунок 3.3 - Средняя длительность перерыва: базовое допущение и строгий вариант"""
    labels = [f"узел {i},\nотказ [{k}]" for (i, k) in res]
    b = [v[1] for v in res.values()]; s = [v[2] for v in res.values()]
    x = np.arange(len(labels)); w = .35
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.bar(x - w / 2, b, w, label="допущение п. 2.2.1")
    ax.bar(x + w / 2, s, w, label="строгий вариант (проверка каждого часа ремонта)")
    ax.set_xticks(x); ax.set_xticklabels(labels); ax.set_ylabel("E[r], ч")
    ax.yaxis.set_major_formatter(COMMA); ax.grid(axis="y", alpha=.3); ax.legend(fontsize=9)
    fig.savefig("fig/ris_3_3_dopushenie.png", dpi=200, bbox_inches="tight")

# ============================================================ ЗАПУСК
if __name__ == "__main__":
    G, elems = build_rbts()
    cat = categories(G, elems)
    res = indices(cat, elems)
    print("Табл. 3.2  Сравнение с опубликованными значениями:")
    allp = []
    for f, (pattern, lps, _) in FEEDERS.items():
        s = system(res, lps); allp += lps
        p = PUBLISHED[f]
        print(f"  {f}: SAIFI {s[0]:.4f} (опубл. {p[0]})  SAIDI {s[1]:.3f} (опубл. {p[1]})  "
              f"δ = {100 * (s[0] / p[0] - 1):+.2f} % / {100 * (s[1] / p[1] - 1):+.2f} %")
    s = system(res, allp); p = PUBLISHED["Сеть"]
    print(f"  Сеть: SAIFI {s[0]:.4f} SAIDI {s[1]:.3f} CAIDI {s[2]:.2f} ASAI {s[3]:.5f} ENS {s[4]:.2f} МВт·ч")
    print("Табл. 3.3  Узлы F1, F2:")
    for i in range(1, 10):
        print(f"  LP{i}: λ={res[i][0]:.4f}  r={res[i][1] / res[i][0]:.2f}  U={res[i][1]:.4f}")
    x, pmf = k4_fft(cat, elems)
    mc = chrono_mc(cat, elems)
    cdf = np.cumsum(pmf)
    q90 = x[np.searchsorted(cdf, .9)]; mean_f = (x * pmf).sum()
    print(f"Табл. 3.4  БПФ: mean {mean_f:.3f} sd {np.sqrt(((x - mean_f) ** 2 * pmf).sum()):.3f} "
          f"q90 {q90:.2f} P>5 {1 - cdf[int(5 / 0.01)]:.4f}")
    print(f"           MC : mean {mc.mean():.3f} sd {mc.std():.3f} q90 {np.quantile(mc, .9):.2f} "
          f"P>5 {(mc > 5).mean():.4f}")
    F_mc = np.searchsorted(np.sort(mc), x + 0.005, side="right") / len(mc)   # граница ячейки сетки
    sel = x > 0.05
    print(f"           Колмогоров D = {np.max(np.abs(cdf[sel] - F_mc[sel])):.4f}")
    fig_3_1(G); fig_3_2(x, pmf, mc)
    r35, g2 = strict_vs_basic()
    print("Табл. 3.5  допущение:")
    for (i, k), (lam, b, s_, pi) in r35.items():
        print(f"  узел {i}, отказ {k}: π={pi:.3f}  E[r] базовый {b:.3f}  строгий {s_:.3f}  "
              f"Δ={100 * (s_ / b - 1):+.1f} %  ΔU={lam * (s_ - b):+.4f}")
    print("Рисунки 3.1-3.3 сохранены в ./fig")


# =====================================================================
#      ПОДРАЗДЕЛ 3.2: выключатели в модели и байесовская оценка параметров
# =====================================================================
def load_g2():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "g2", os.path.join(os.path.dirname(os.path.abspath(__file__)), "glava2.py"))
    g2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(g2)
    return g2

T_OBS, N_OBS, N_OBS_TR = 10.0, 3, 0          # 10 лет, 3 отказа, из них трансформаторов - 0
LAM_Q10, R_Q10 = 0.010, 10.0                 # выключатель 10 кВ: λ, 1/год; ремонт, ч [литература]
LAM_Q110, R_Q110 = 0.010, 20.0               # выключатель 110 кВ

def add_breakers(g2):
    """Выключатели как отказывающие элементы (табл. 3.6). Категории по правилам (2.4)-(2.7)."""
    N = list(g2.NODES)
    B = {201: ("Q-10 Ф-1", LAM_Q10, R_Q10, {8: "C2", 10: "C2", 12: "C0", 14: "C0"}, 5),
         202: ("Q-10 Ф-2", LAM_Q10, R_Q10, {8: "C0", 10: "C0", 12: "C2", 14: "C2"}, 6),
         203: ("Q-10 ввод 1", LAM_Q10, R_Q10, {8: "C1", 10: "C1", 12: "C0", 14: "C0"}, None),
         204: ("Q-10 ввод 2", LAM_Q10, R_Q10, {8: "C0", 10: "C0", 12: "C1", 14: "C1"}, None),
         205: ("СВ-10", LAM_Q10, R_Q10, dict.fromkeys(N, "C1"), None),
         206: ("Q-110 ТР1", LAM_Q110, R_Q110, dict.fromkeys(N, "C1"), None),
         207: ("Q-110 ТР2", LAM_Q110, R_Q110, dict.fromkeys(N, "C1"), None)}
    for k, (name, lam, r, cat, alias) in B.items():
        g2.ELEM[k] = (lam, r, 0.8); g2.CAT[k] = cat; g2.NAMES[k] = name
        if alias is not None:
            g2.DELTA[k] = g2.DELTA[alias]
    return B

GROUPS = {"ВЛ-10 кВ": [7, 9, 11, 13], "Выключатели": [201, 202, 203, 204, 205, 206, 207],
          "Трансформаторы 110/10 кВ": [3, 4], "Прочие (шины, источник, КТП)": [1, 2, 5, 6, 8, 10, 12, 14]}
A_PRIOR = {"ВЛ-10 кВ": 2.0, "Выключатели": 2.0, "Трансформаторы 110/10 кВ": 2.0,
           "Прочие (шины, источник, КТП)": 2.0}

def bayes_posterior(g2, n_draw=400000, seed=11):
    """Апостериорное распределение множителей θ_g (3.5)-(3.6) методом выборки по значимости."""
    rng = np.random.default_rng(seed)
    lam_lit = {g: sum(g2.ELEM[k][0] for k in ks) for g, ks in GROUPS.items()}
    th = {g: rng.gamma(A_PRIOR[g], 1 / A_PRIOR[g], n_draw) for g in GROUPS}
    lt = T_OBS * th["Трансформаторы 110/10 кВ"] * lam_lit["Трансформаторы 110/10 кВ"]
    lo = T_OBS * sum(th[g] * lam_lit[g] for g in GROUPS if g != "Трансформаторы 110/10 кВ")
    logw = stats.poisson.logpmf(N_OBS_TR, lt) + stats.poisson.logpmf(N_OBS - N_OBS_TR, lo)
    w = np.exp(logw - logw.max()); w /= w.sum()
    idx = rng.choice(n_draw, size=4000, p=w)
    post = {g: th[g][idx] for g in GROUPS}
    ess = 1 / np.sum(w ** 2)
    return post, lam_lit, ess

def k4_scaled(g2, w, sev, lam_y, theta, ng=None, dx=None):
    """К4 при масштабированных интенсивностях: смесь по погодным годам (2.38)."""
    ng = ng or g2.NG; dx = dx or g2.DX
    pmf = np.zeros(ng)
    for y in range(g2.YEARS):
        lams = [lam_y[k][y] * theta[k] for k in sev]
        pmf += g2.compound_pmf(lams, [sev[k][y] for k in sev], dx, ng)
    return pmf / g2.YEARS

def run_3_2():
    g2 = load_g2(); add_breakers(g2)
    w = g2.weather_series(); p = w.mean(); Wy = w.reshape(g2.YEARS, H)
    rng = np.random.default_rng(0)
    elems = [k for k in g2.CAT]
    sev, lam_y = {}, {}
    for k in elems:
        lam_y[k] = g2.lam_hourly(k, w, p, g2.Q_BAD).reshape(g2.YEARS, H).sum(1)
        sev[k] = [g2.severity_samples(k, Wy[y], p, g2.Q_BAD, g2.M_BAD, n=3000, rng=rng)[0]
                  for y in range(g2.YEARS)]
    grp_of = {k: g for g, ks in GROUPS.items() for k in ks}
    post, lam_lit, ess = bayes_posterior(g2)
    print(f"\n=== 3.2 ===  эффективный объём выборки {ess:.0f}")
    print("Табл. 3.7  θ_g: литература λ, апостериорное среднее, 90 % интервал, апостериорная λ")
    for g in GROUPS:
        t = post[g]
        print(f"  {g:32s} λлит={lam_lit[g]:.3f}  θ={t.mean():.3f} [{np.quantile(t, .05):.3f}; "
              f"{np.quantile(t, .95):.3f}]  λ={lam_lit[g] * t.mean():.3f}")
    tot = sum(lam_lit[g] * post[g] for g in GROUPS)
    print(f"  Всего: λ лит {sum(lam_lit.values()):.3f}, апост. {tot.mean():.3f} 1/год "
          f"[{np.quantile(tot, .05):.3f}; {np.quantile(tot, .95):.3f}]")
    st = lambda pmf: g2.stats_from_pmf(pmf)
    one = {k: 1.0 for k in elems}
    lit_noQ = {k: (0.0 if k > 200 else 1.0) for k in elems}
    s_lit0 = st(k4_scaled(g2, w, sev, lam_y, lit_noQ))
    s_lit = st(k4_scaled(g2, w, sev, lam_y, one))
    th_mean = {k: post[grp_of[k]].mean() for k in elems}
    s_plug = st(k4_scaled(g2, w, sev, lam_y, th_mean))
    pred = np.zeros(g2.NG); R_draws = []
    for j in range(200):
        th = {k: post[grp_of[k]][j] for k in elems}
        pm = k4_scaled(g2, w, sev, lam_y, th); pred += pm
        R_draws.append(st(pm)["R"])
    pred /= 200; s_pred = st(pred); R_draws = np.array(R_draws)
    print("Табл. 3.8  литература без выкл.:", {k: round(v, 3) for k, v in s_lit0.items()})
    print("           литература + выкл.: ", {k: round(v, 3) for k, v in s_lit.items()})
    print("           апост. среднее θ:   ", {k: round(v, 3) for k, v in s_plug.items()})
    print("           прогнозное (байес): ", {k: round(v, 3) for k, v in s_pred.items()})
    print(f"           R по выборкам θ: 5 % {np.quantile(R_draws, .05):.3f}  "
          f"медиана {np.median(R_draws):.3f}  95 % {np.quantile(R_draws, .95):.3f}")
    fig_3_3(post, lam_lit)
    fig_3_4(g2, pred, k4_scaled(g2, w, sev, lam_y, one), s_pred)
    return post

def fig_3_3(post, lam_lit):
    """Рисунок 3.3 - Априорные и апостериорные распределения интенсивности отказов групп"""
    fig, axs = plt.subplots(1, 2, figsize=(11, 4))
    for ax, g, lab in zip(axs, ["ВЛ-10 кВ", "Выключатели"], ["а)", "б)"]):
        x = np.linspace(0, 3 * lam_lit[g], 300)
        a = A_PRIOR[g]
        ax.plot(x, stats.gamma(a, scale=lam_lit[g] / a).pdf(x), "--", color="grey", label="априорное (литература)")
        ax.hist(post[g] * lam_lit[g], bins=60, density=True, alpha=.6, label="апостериорное")
        ax.axvline(lam_lit[g], color="grey", ls=":")
        ax.set_title(f"{lab} {g}", fontsize=11); ax.set_xlabel("Интенсивность отказов группы, 1/год")
        ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA); ax.legend(fontsize=9)
    axs[0].set_ylabel("Плотность вероятности")
    fig.savefig("fig/ris_3_3_bayes.png", dpi=200, bbox_inches="tight")

def fig_3_4(g2, pred, lit, s_pred):
    """Рисунок 3.4 - Функция превышения SAIDI: литературные и уточнённые параметры"""
    x = np.arange(g2.NG) * g2.DX
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.plot(x, 1 - np.cumsum(lit), "--", color="grey", label="литературные параметры (с выключателями)")
    ax.plot(x, 1 - np.cumsum(pred), lw=2, label="байесовский прогноз (3 отказа за 10 лет)")
    ax.axvline(g2.S_NORM, color="tab:red", ls=":")
    ax.text(g2.S_NORM + .1, .6, f"норматив 3,7 ч\nR = {fmt(s_pred['R'], 3)}", color="tab:red", fontsize=9)
    ax.set_xlim(0, 12); ax.set_ylim(0, 1); ax.grid(alpha=.3); ax.legend(fontsize=9)
    ax.set_xlabel("SAIDI за год, ч"); ax.set_ylabel("P(SAIDI > s)")
    ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA)
    fig.savefig("fig/ris_3_4_SAIDI_bayes.png", dpi=200, bbox_inches="tight")

if __name__ == "__main__":
    run_3_2()


# =====================================================================
#             ПОДРАЗДЕЛЫ 3.3-3.4: оценка сети, чувствительность, мероприятия
# =====================================================================
THETA = {"ВЛ-10 кВ": 0.247, "Выключатели": 0.900, "Трансформаторы 110/10 кВ": 0.873,
         "Прочие (шины, источник, КТП)": 0.919}       # апостериорные средние (табл. 3.7)
BOOST = {"value": 0.0}                                  # вольтодобавка на перемычке, о.е.

def make_model(measures=(), ov=None):
    """Модель фрагмента с уточнёнными параметрами, мероприятиями и изменёнными параметрами."""
    ov = ov or {}
    g2 = load_g2()
    for key in ("Q_BAD", "M_BAD", "U_BUS", "U_MIN", "TAU_MEAN"):
        if key in ov: setattr(g2, key, ov[key])
    if "TAU_MEAN" in ov: g2.TAU = g2.lognorm(ov["TAU_MEAN"], g2.TAU_CV)
    boost = 0.1 if "M2" in measures else 0.0
    if boost or "U_BUS" in ov or "U_MIN" in ov:
        orig = g2.chain_flow
        def chain_flow(path, loads):
            # вольтодобавочный трансформатор на перемычке [15]: +boost к напряжению за ней
            if not boost: return orig(path, loads)
            n = len(path); V = np.full(n, g2.U_BUS + 0j)
            for _ in range(6):
                I_node = [np.conj(loads.get(nd, 0) / (np.sqrt(3) * V[j])) for j, (_, nd) in enumerate(path)]
                I_seg = np.cumsum(I_node[::-1])[::-1]; v = g2.U_BUS + 0j
                for j, (ln, _) in enumerate(path):
                    L, r0, x0, _i = g2.LINES[ln]
                    v = v - np.sqrt(3) * I_seg[j] * (r0 + 1j * x0) * L
                    if ln == 15: v = v * (1 + boost)
                    V[j] = v
            il = max(abs(I_seg[j]) / g2.LINES[ln][3] for j, (ln, _) in enumerate(path))
            return np.abs(V).min() / g2.U_NOM, np.abs(V).max() / g2.U_NOM, il
        g2.chain_flow = chain_flow
        g2.DELTA = {k: g2.delta_series(k) for k in g2.TRANSFER}
    add_breakers(g2)
    if "M1" in measures:          # разъединители на концах участков [9] и [13] у перемычки
        g2.CAT[9][10] = "C2"; g2.DELTA.setdefault(9, {})[10] = g2.DELTA[7][10]
        g2.CAT[13][14] = "C2"; g2.DELTA.setdefault(13, {})[14] = g2.DELTA[11][14]
    if "M3" in measures:          # реклоузеры вместо разъединителей у узлов 8 и 12
        g2.CAT[9][8] = "C0"; g2.CAT[13][12] = "C0"
    if "M5" in measures:          # ВЛЗ на головных участках [7], [11]
        for k in (7, 11): g2.ELEM[k] = (g2.ELEM[k][0] * 0.3,) + g2.ELEM[k][1:]
    if "M6" in measures:          # вакуумные выключатели 10 кВ
        for k in (201, 202, 203, 204, 205): g2.ELEM[k] = (g2.ELEM[k][0] * 0.4,) + g2.ELEM[k][1:]
    if "cv" in ov:
        for k in (7, 9, 11, 13): g2.ELEM[k] = g2.ELEM[k][:2] + (ov["cv"],)
    th = dict(THETA); th.update(ov.get("theta", {}))
    for g, ks in GROUPS.items():
        for k in ks: g2.ELEM[k] = (g2.ELEM[k][0] * th[g],) + g2.ELEM[k][1:]
    g2.PI = {(i, k): float(np.mean(g2.DELTA[k][i])) for k in g2.CAT for i, c in g2.CAT[k].items()
             if c == "C2" and k in g2.DELTA and i in g2.DELTA[k]}
    if "M4" in measures:          # автоматический пункт АВР в точке размыкания: τ ≈ 3 мин для C2
        orig_sev = g2.severity_samples
        def sev_auto(k, w_year, p, q, m, n=4000, rng=None, use_weather=True):
            saved = dict(g2.CAT[k])
            sd1, sf1 = orig_sev(k, w_year, p, q, m, n=n, rng=np.random.default_rng(1), use_weather=use_weather)
            g2.CAT[k] = {i: ("C1" if c == "C2" else c) for i, c in saved.items()}
            t_saved = g2.TAU; g2.TAU = g2.lognorm(0.05, 0.5)
            sd2, sf2 = orig_sev(k, w_year, p, q, m, n=n, rng=np.random.default_rng(1), use_weather=use_weather)
            g2.CAT[k] = saved; g2.TAU = t_saved
            # для узлов C2 при δ=1 время перевода 0,05 ч, иначе - как прежде
            if not any(c == "C2" for c in saved.values()): return sd1, sf1
            ok = np.zeros(n, bool)
            lam = g2.lam_hourly(k, w_year, p, q) if use_weather else np.ones(H)
            hrs = np.random.default_rng(1).choice(H, size=n, p=lam / lam.sum())
            for i, c in saved.items():
                if c == "C2" and k in g2.DELTA and i in g2.DELTA[k]: ok |= g2.DELTA[k][i][hrs]
            return np.where(ok, np.minimum(sd1, sd2), sd1), sf1
        g2.severity_samples = sev_auto
    return g2

def evaluate(measures=(), ov=None, year=2025, full=False):
    g2 = make_model(measures, ov)
    w = g2.weather_series()
    pd_, pf_, _ = g2.k4_distribution(w, year=year)
    s = g2.stats_from_pmf(pd_); s["SAIFI"] = g2.stats_from_pmf(pf_, 0.001)["mean"]
    if full:
        return s, g2, w, pd_
    return s

def run_3_3():
    print("\n=== 3.3 ===")
    s, g2, w, pd_ = evaluate(full=True)
    r1, rf = g2.node_indices("pi1"), g2.node_indices("fact")
    r0 = g2.node_indices("pi0")
    print("Табл. 3.9  узлы (уточнённые параметры):")
    for i in g2.NODES:
        den = r0[i]["U"] - r1[i]["U"]
        kr = (r0[i]["U"] - rf[i]["U"]) / den if den > 1e-6 else float("nan")
        print(f"  узел {i}: λ={rf[i]['lam']:.3f}  U класс={r1[i]['U']:.3f}  U={rf[i]['U']:.3f}  "
              f"r={rf[i]['r']:.2f}  Кр={kr:.2f}  MAIFI={rf[i]['MAIFI']:.4f}  ENS={g2.ens_node(i, 'fact'):.3f}")
    N = g2.N_TOT
    for lab, res in (("класс", r1), ("метод", rf)):
        saifi = sum(res[i]["lam"] * g2.NODES[i]["N"] for i in g2.NODES) / N
        saidi = sum(res[i]["U"] * g2.NODES[i]["N"] for i in g2.NODES) / N
        print(f"  сеть {lab}: SAIFI={saifi:.3f} SAIDI={saidi:.3f} CAIDI={saidi / saifi:.2f} ASAI={1 - saidi / H:.6f}")
    print("  К4:", {k: round(v, 3) for k, v in s.items()})
    # вклад элементов в риск
    base_R = s["R"]; dR = {}
    for k in list(g2.CAT):
        pdk = g2.k4_distribution(w, exclude=k)[0]
        dR[k] = base_R - g2.stats_from_pmf(pdk)["R"]
    print("  ΔR:", {g2.NAMES.get(k, k): round(v, 4) for k, v in sorted(dR.items(), key=lambda z: -z[1])[:8]})
    fig_3_5(g2, dR)
    print("Табл. 3.10  прогноз:")
    for yr in (2025, 2030, 2035, 2040):
        sy = g2.stats_from_pmf(g2.k4_distribution(w, year=yr)[0])
        print(f"  {yr}: mean {sy['mean']:.2f}  q90 {sy['q90']:.2f}  R {sy['R']:.3f}")
    # чувствительность
    tests = [("θ ВЛ (0,07–0,49)", {"theta": {"ВЛ-10 кВ": 0.068}}, {"theta": {"ВЛ-10 кВ": 0.494}}),
             ("θ выключателей (0,15–2,17)", {"theta": {"Выключатели": 0.152}}, {"theta": {"Выключатели": 2.167}}),
             ("q (0,3–0,7)", {"Q_BAD": 0.3}, {"Q_BAD": 0.7}),
             ("m (1,5–3,0)", {"M_BAD": 1.5}, {"M_BAD": 3.0}),
             ("ν ремонта ВЛ (0,5–1,5)", {"cv": 0.5}, {"cv": 1.5}),
             ("τ, ч (0,5–2,0)", {"TAU_MEAN": 0.5}, {"TAU_MEAN": 2.0}),
             ("U шин 10 кВ (1,00–1,10 о.е.)", {"U_BUS": 10.0}, {"U_BUS": 11.0})]
    tor = []
    for name, lo, hi in tests:
        a, b = evaluate(ov=lo)["R"], evaluate(ov=hi)["R"]
        tor.append((name, a, b)); print(f"  {name}: R {a:.4f} / {b:.4f}")
    fig_3_6(tor, base_R)
    return base_R

def fig_3_5(g2, dR):
    """Рисунок 3.5 - Вклад элементов в риск при уточнённых параметрах"""
    items = sorted(dR.items(), key=lambda z: z[1])[-10:]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh([g2.NAMES.get(k, str(k)) for k, _ in items], [v for _, v in items], color="tab:blue")
    for j, (_, v) in enumerate(items):
        ax.text(v + .0005, j, fmt(v, 4), va="center", fontsize=9)
    ax.set_xlim(0, 1.2 * max(v for _, v in items))
    ax.set_xlabel(r"$\Delta R_k$"); ax.xaxis.set_major_formatter(COMMA); ax.grid(axis="x", alpha=.3)
    fig.savefig("fig/ris_3_5_dR.png", dpi=200, bbox_inches="tight")

def fig_3_6(tor, base):
    """Рисунок 3.6 - Чувствительность риска R к параметрам модели"""
    tor = sorted(tor, key=lambda t: abs(t[2] - t[1]))
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    for j, (n, a, b) in enumerate(tor):
        ax.barh(j, a - base, left=base, color="tab:green", alpha=.7)
        ax.barh(j, b - base, left=base, color="tab:red", alpha=.7)
    ax.axvline(base, color="k", lw=1)
    ax.set_yticks(range(len(tor))); ax.set_yticklabels([t[0] for t in tor])
    ax.set_xlabel("R"); ax.xaxis.set_major_formatter(COMMA); ax.grid(axis="x", alpha=.3)
    ax.text(.99, .02, "зелёный – нижнее значение параметра; красный – верхнее", transform=ax.transAxes,
            ha="right", fontsize=8)
    fig.savefig("fig/ris_3_6_tornado.png", dpi=200, bbox_inches="tight")

MEASURES = {"M1": ("Разъединители у перемычки на участках [9], [13]", 2, 1.0),
            "M2": ("Вольтодобавочный трансформатор 10 кВ на перемычке", 1, 20.0),
            "M3": ("Реклоузеры вместо разъединителей у КТП-101, КТП-201", 2, 10.0),
            "M4": ("Пункт АВР в точке размыкания перемычки", 1, 12.0),
            "M5": ("Защищённый провод (ВЛЗ) на головных участках [7], [11], 9,5 км", 9.5, 4.0),
            "M6": ("Вакуумные выключатели 10 кВ", 5, 6.0)}

def run_3_4(base):
    print("\n=== 3.4 ===")
    b = evaluate()
    rows = []
    for mk, (name, qty, unit) in MEASURES.items():
        s = evaluate((mk,))
        c = qty * unit
        rows.append((mk, name, c, b["mean"] - s["mean"], b["R"] - s["R"], s))
        print(f"  {mk}: c={c:.1f}  ΔSAIDI={b['mean'] - s['mean']:.4f}  ΔR={b['R'] - s['R']:.4f}  "
              f"ΔSAIDI/c={(b['mean'] - s['mean']) / c:.5f}  ΔR/c={(b['R'] - s['R']) / c:.5f}  R={s['R']:.4f}")
    print("  ранг по ΔR/c:   ", [r[0] for r in sorted(rows, key=lambda r: -r[4] / r[2])])
    print("  ранг по ΔSAIDI/c:", [r[0] for r in sorted(rows, key=lambda r: -r[3] / r[2])])
    for prog in (("M1", "M4"), ("M1", "M4", "M2"), ("M1", "M4", "M2", "M5")):
        s = evaluate(prog)
        print(f"  программа {prog}: c={sum(MEASURES[m][1] * MEASURES[m][2] for m in prog):.1f} "
              f"SAIDI={s['mean']:.3f} q90={s['q90']:.2f} R={s['R']:.4f}")
    fig_3_7(rows, b)

def fig_3_7(rows, b):
    """Рисунок 3.7 - Эффект мероприятий: снижение среднего SAIDI и снижение риска R"""
    fig, ax = plt.subplots(figsize=(8, 5))
    xs = np.array([r[3] for r in rows]); ys = np.array([r[4] for r in rows])
    k = ys.sum() / xs.sum()
    xx = np.linspace(0, xs.max() * 1.1, 10)
    ax.plot(xx, k * xx, ":", color="grey", label="среднее отношение ΔR / ΔSAIDI")
    for r in rows:
        ax.plot(r[3], r[4], "o", ms=8, color="tab:red" if r[4] / r[3] > k else "tab:blue")
        ax.annotate(r[0], (r[3], r[4]), textcoords="offset points", xytext=(6, 4), fontsize=10)
    ax.set_xlabel("Снижение среднего SAIDI, ч"); ax.set_ylabel("Снижение риска R")
    ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA)
    ax.grid(alpha=.3); ax.legend(fontsize=9)
    ax.text(.98, .03, "красный – выше линии: риск снижается сильнее среднего", transform=ax.transAxes,
            ha="right", fontsize=8)
    fig.savefig("fig/ris_3_7_meropriyatiya.png", dpi=200, bbox_inches="tight")

if __name__ == "__main__":
    run_3_4(run_3_3())
