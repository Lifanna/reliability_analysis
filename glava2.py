# -*- coding: utf-8 -*-
"""
Глава 2. Расчётная модель, компоненты К1–К3 и рисунки 2.1–2.9.
Запуск:  python glava2.py   -> рисунки PNG в папке ./fig и таблицы в консоли.

Данные тестовой сети взяты из elements.csv, switches.csv, load_points.csv,
component_reliability.csv, method_params.toml (с дополнением табл. 2.2).
Графики нагрузки и параметры распределений - СИНТЕТИЧЕСКИЕ (типовые),
заменить на данные РЭС / методических указаний при наличии.
"""
import os
import numpy as np
import matplotlib.pyplot as plt
import networkx as nx
from scipy import stats, integrate

os.makedirs("fig", exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
H = 8760
from matplotlib.ticker import FuncFormatter
COMMA = FuncFormatter(lambda v, p: f"{v:g}".replace(".", ","))   # десятичная запятая
def fmt(x, n=2): return f"{x:.{n}f}".replace(".", ",")

# ---------------------------------------------------------------- ДАННЫЕ
NODES = {8: dict(N=420, Pavg=0.85, Pmax=1.40, grp="быт"),
         10: dict(N=180, Pavg=1.20, Pmax=1.95, grp="сх"),
         12: dict(N=510, Pavg=0.95, Pmax=1.55, grp="быт"),
         14: dict(N=290, Pavg=1.10, Pmax=1.80, grp="кб")}
TG_PHI = np.tan(np.arccos(0.9))
U_NOM, U_BUS = 10.0, 10.5                   # кВ; шины 10 кВ при РПН = 1,05 о.е.
U_MIN, U_MAX = 0.9, 1.1                     # о.е.
# линии: L, км; r0, x0, Ом/км; Iдоп, кА   (табл. 2.5)
LINES = {7: (4.5, .306, .34, .330), 9: (6.2, .422, .35, .265),
         11: (5.0, .306, .34, .330), 13: (7.1, .422, .35, .265),
         15: (1.5, .422, .35, .265)}
TAU_MEAN, TAU_CV = 1.0, 0.5                 # время переключений, ч
# элементы: λ, 1/год (для ВЛ λ0*L); E[D], ч; CV(D)
LAM0_LINE = 0.065
ELEM = {1: (.001, 4, .8), 2: (.005, 2, .8), 3: (.015, 35, .8), 4: (.015, 35, .8),
        5: (.005, 2, .8), 6: (.005, 2, .8)}
for k, (L, *_r) in LINES.items():
    if k != 15:
        ELEM[k] = (LAM0_LINE * L, 5, 1.0)
for n in NODES:
    ELEM[n] = (.01, 4, .8)                  # отказ КТП
# категории узлов (табл. 2.3): 'A' - C1 через АВР (кратковременный)
CAT = {1: dict.fromkeys(NODES, "C3"), 2: dict.fromkeys(NODES, "C3"),
       3: {8: "A", 10: "A", 12: "C0", 14: "C0"}, 4: {8: "C0", 10: "C0", 12: "A", 14: "A"},
       5: {8: "C2", 10: "C2", 12: "C0", 14: "C0"}, 6: {8: "C0", 10: "C0", 12: "C2", 14: "C2"},
       7: {8: "C3", 10: "C2", 12: "C0", 14: "C0"}, 9: {8: "C1", 10: "C3", 12: "C0", 14: "C0"},
       11: {8: "C0", 10: "C0", 12: "C3", 14: "C2"}, 13: {8: "C0", 10: "C0", 12: "C1", 14: "C3"}}
for n in NODES:
    CAT[n] = {m: ("C3" if m == n else "C0") for m in NODES}
# путь питания после перевода (от шин резервной секции) и порядок узлов C2 от перемычки
TRANSFER = {5: ([(11, 12), (13, 14), (15, 10), (9, 8)], [10, 8]),
            6: ([(7, 8), (9, 10), (15, 14), (13, 12)], [14, 12]),
            7: ([(11, 12), (13, 14), (15, 10)], [10]),
            11: ([(7, 8), (9, 10), (15, 14)], [14])}

# ------------------------------------------------- ГРАФИКИ НАГРУЗКИ (2.9)
def daily_profiles():
    """Нормированные суточные графики, зима (рабочий день). Синтетика."""
    w = {"быт": [.45, .40, .38, .37, .38, .45, .60, .75, .70, .60, .55, .55,
                 .55, .55, .55, .60, .70, .85, .95, 1.0, .98, .90, .75, .55],
         "кб":  [.35, .33, .32, .32, .33, .40, .55, .70, .90, .95, 1.0, 1.0,
                 .95, .95, 1.0, .95, .90, .80, .80, .75, .65, .55, .45, .40],
         "сх":  [.30, .30, .30, .30, .32, .40, .60, .85, .95, 1.0, 1.0, .95,
                 .90, .95, 1.0, .95, .85, .70, .55, .50, .45, .40, .35, .32]}
    summer_k = {"быт": .72, "кб": .80, "сх": 1.05}
    weekend_k = {"быт": 1.05, "кб": .80, "сх": .60}
    out = {}
    for g, prof in w.items():
        wi = np.array(prof)
        su = np.roll(wi, 1) * summer_k[g]          # летом вечерний пик позже
        out[g] = (wi, su, weekend_k[g])
    return out

def kappa(group):
    wi, su, wk = daily_profiles()[group]
    day = np.arange(H) // 24
    hour = np.arange(H) % 24
    s = 0.5 * (1 + np.cos(2 * np.pi * (day - 15) / 365))   # 1 - январь, 0 - июль
    k = s * wi[hour] + (1 - s) * su[hour]
    k = np.where(day % 7 >= 5, k * wk, k)
    return k

def load_curve(node):
    """Формула (2.9): сохраняет P_ср и P_max узла."""
    d = NODES[node]
    k = kappa(d["grp"])
    b = (d["Pmax"] - d["Pavg"]) / (k.max() - k.mean())
    a = d["Pavg"] - b * k.mean()
    return a + b * k

P = {n: load_curve(n) for n in NODES}

# ----------------------------------------------- РАСЧЁТ РЕЖИМА (К1)
def chain_flow(path, loads):
    """Радиальная цепочка, итерационный метод (обратный-прямой ход).
    path: [(линия, узел в конце)], loads: {узел: S, МВ·А, комплекс}.
    Возвращает (Umin, о.е.; max I/Iдоп)."""
    n = len(path)
    V = np.full(n, U_BUS + 0j)
    for _ in range(6):
        I_node = [np.conj(loads.get(nd, 0) / (np.sqrt(3) * V[j])) for j, (_, nd) in enumerate(path)]
        I_seg = np.cumsum(I_node[::-1])[::-1]
        v = U_BUS + 0j
        for j, (ln, _) in enumerate(path):
            L, r0, x0, _i = LINES[ln]
            v = v - np.sqrt(3) * I_seg[j] * (r0 + 1j * x0) * L
            V[j] = v
    umin = np.abs(V).min() / U_NOM
    umax = np.abs(V).max() / U_NOM
    iload = max(abs(I_seg[j]) / LINES[ln][3] for j, (ln, _) in enumerate(path))
    return umin, umax, iload

def delta_series(k):
    """δ_ik(h): 1 - узел i переведён в час h. Частичный перевод по участкам:
    берётся наибольший допустимый набор узлов, ближайших к перемычке."""
    path, order = TRANSFER[k]
    fed_by_reserve_own = [nd for _, nd in path if nd not in order]
    delta = {i: np.zeros(H, dtype=bool) for i in order}
    for h in range(H):
        for m in range(len(order), 0, -1):
            take = set(order[:m]) | set(fed_by_reserve_own)
            sub = [seg for seg in path if seg[1] in take]
            loads = {nd: P[nd][h] * (1 + 1j * TG_PHI) for nd in take}
            umin, umax, il = chain_flow(sub, loads)
            if umin >= U_MIN and umax <= U_MAX and il <= 1.0:
                for i in order[:m]:
                    delta[i][h] = True
                break
    return delta

DELTA = {k: delta_series(k) for k in TRANSFER}
# π_ik = Σ w(h) δ(h) / Σ w(h); здесь w(h)=1 (К3 вводится в 2.3)
PI = {(i, k): DELTA[k][i].mean() for k in DELTA for i in DELTA[k]}

# ---------------------------------------- ВРЕМЯ ПЕРЕРЫВА (К2)
def lognorm(mean, cv):
    s2 = np.log(1 + cv ** 2)
    return stats.lognorm(s=np.sqrt(s2), scale=np.exp(np.log(mean) - s2 / 2))

TAU = lognorm(TAU_MEAN, TAU_CV)

def e_min(D):
    """E[min(τ,D)] = ∫ S_τ(t) S_D(t) dt   (формула 2.16)"""
    return integrate.quad(lambda t: TAU.sf(t) * D.sf(t), 0, np.inf, limit=200)[0]

def r_ik(cat, k, pi):
    lam, ED, cv = ELEM[k]
    D = lognorm(ED, cv)
    if cat == "C0" or cat == "A":
        return 0.0
    if cat == "C1":
        return e_min(D)
    if cat == "C2":
        return pi * e_min(D) + (1 - pi) * ED
    return ED

def node_indices(mode):
    """mode: 'pi0' (U⁰), 'pi1' (U¹), 'fact' (U)."""
    res = {}
    for i in NODES:
        lam_i = U_i = maifi = 0.0
        for k, cats in CAT.items():
            c = cats[i]
            lam = ELEM[k][0]
            if c == "A":
                maifi += lam
                continue
            if c == "C0":
                continue
            pi = {"pi0": 0.0, "pi1": 1.0}.get(mode, PI.get((i, k), 0.0))
            lam_i += lam
            U_i += lam * r_ik(c, k, pi)
        res[i] = dict(lam=lam_i, U=U_i, r=U_i / lam_i, MAIFI=maifi)
    return res

def network(res):
    Nt = sum(d["N"] for d in NODES.values())
    saifi = sum(res[i]["lam"] * NODES[i]["N"] for i in NODES) / Nt
    saidi = sum(res[i]["U"] * NODES[i]["N"] for i in NODES) / Nt
    return saifi, saidi

# ---------------------------------- НЕДООТПУСК: свёртка с графиком (2.18)
def ens_conv(Pi, X, J=400):
    """E ∫_0^X P(h+t)dt для каждого часа h отказа, X - случ. длительность."""
    s = X.sf(np.arange(J) + 0.5) if X is not None else None
    Pc = np.concatenate([Pi, Pi[:J]])
    return np.array([np.dot(Pc[h:h + J], s) for h in range(H)])

class MinTD:                              # распределение min(τ,D)
    def __init__(self, D): self.D = D
    def sf(self, t): return TAU.sf(t) * self.D.sf(t)

def ens_node(i, mode):
    tot = 0.0
    for k, cats in CAT.items():
        c = cats[i]
        if c in ("C0", "A"):
            continue
        lam, ED, cv = ELEM[k]
        D = lognorm(ED, cv)
        w = lam / H                                  # равномерно по часам (без К3)
        eD = ens_conv(P[i], D)
        if c == "C3":
            tot += w * eD.sum()
            continue
        eT = ens_conv(P[i], MinTD(D))
        if c == "C1":
            tot += w * eT.sum()
            continue
        if mode == "pi0": d = np.zeros(H)
        elif mode == "pi1": d = np.ones(H)
        else: d = DELTA[k][i].astype(float)
        tot += w * (d * eT + (1 - d) * eD).sum()
    return tot

# ============================================================ РИСУНКИ
def fig_2_1():
    """Рисунок 2.1 - Расчётная схема тестовой сети 110/10 кВ"""
    G = nx.Graph()
    pos = {"1": (2, 6), "2": (2, 5), "5": (1, 3.5), "6": (3, 3.5),
           "8": (1, 2.2), "10": (1, 0.8), "12": (3, 2.2), "14": (3, 0.8)}
    edges = [("1", "2", "", "-"), ("2", "5", "ТР1 [3]", "-"), ("2", "6", "ТР2 [4]", "-"),
             ("5", "8", "[7] 4,5 км", "-"), ("8", "10", "[9] 6,2 км", "-"),
             ("6", "12", "[11] 5,0 км", "-"), ("12", "14", "[13] 7,1 км", "-"),
             ("10", "14", "[15] 1,5 км (н.р.)", "--"), ("5", "6", "QB (н.о., АВР)", ":")]
    fig, ax = plt.subplots(figsize=(7, 7))
    for a, b, lab, ls in edges:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        ax.plot([x1, x2], [y1, y2], ls, color="k", lw=1.6)
        if y1 == y2:   # горизонтальные связи - подпись под линией
            ax.text((x1 + x2) / 2, y1 - .25, lab, fontsize=9, ha="center")
        else:
            ax.text((x1 + x2) / 2 + .08, (y1 + y2) / 2, lab, fontsize=9, va="center")
    names = {"1": "Источник 110 кВ", "2": "Шины 110 кВ", "5": "Секция 10 кВ №1",
             "6": "Секция 10 кВ №2", "8": "КТП-101", "10": "КТП-102",
             "12": "КТП-201", "14": "КТП-202"}
    for n, (x, y) in pos.items():
        load = int(n) in NODES
        ax.plot(x, y, "o" if load else "s", ms=11, color="white", mec="k", mew=1.5)
        ax.text(x - .1, y + .18, f"({n}) {names[n]}" if load else f"[{n}] {names[n]}",
                fontsize=9, ha="right")
    for x, y, t in [(1, 3.2, "Q"), (3, 3.2, "Q"), (1, 1.95, "QS"), (3, 1.95, "QS"),
                    (1.15, .9, "T")]:
        ax.text(x + .05, y, t, fontsize=8, color="tab:red")
    ax.set_xlim(-.6, 4.4); ax.axis("off")
    fig.savefig("fig/ris_2_1_shema.png", dpi=200, bbox_inches="tight")

def fig_2_2():
    """Рисунок 2.2 - Состояния графа G(1), G(2), G(3) при отказе участка [7]"""
    pos = {5: (1, 3), 6: (3, 3), 8: (1, 2), 10: (1, 1), 12: (3, 2), 14: (3, 1)}
    segs = {7: (5, 8), 9: (8, 10), 11: (6, 12), 13: (12, 14), 15: (10, 14)}
    states = [("G⁽¹⁾: действие защиты", {7, 9}, set(), {8, 10}),
              ("G⁽²⁾: локализация", {7, 9}, set(), {8, 10}),
              ("G⁽³⁾: перевод на резерв", {7}, {15}, {8})]
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.2))
    for ax, (title, off, closed_tie, dead) in zip(axs, states):
        for s, (a, b) in segs.items():
            (x1, y1), (x2, y2) = pos[a], pos[b]
            if s == 15:
                st = dict(ls="-" if 15 in closed_tie else "--", color="tab:green" if 15 in closed_tie else "grey")
            elif s == 9 and 15 in closed_tie:
                st = dict(ls="-", color="tab:green")
            elif s == 7:
                st = dict(ls="-", color="tab:red", lw=3)
            else:
                st = dict(ls="-", color="lightgrey" if s in off else "k")
            ax.plot([x1, x2], [y1, y2], **{"lw": 2, **st})
        for n, (x, y) in pos.items():
            col = "tab:red" if n in dead else ("white" if n in (5, 6) else "tab:green")
            ax.plot(x, y, "o", ms=13, color=col, mec="k")
            ax.text(x + .12, y, str(n), va="center")
        ax.text(1.05, 2.5, "✕ отказ [7]", color="tab:red", fontsize=9)
        if not title.startswith("G⁽¹⁾"):
            ax.text(1.08, 1.8, "QS отключён", fontsize=9)
        ax.set_title(title, fontsize=11); ax.set_xlim(.5, 3.7); ax.axis("off")
    fig.text(.5, .02, "зелёный - узел питается; красный - без питания; "
             "пунктир - перемычка отключена", ha="center", fontsize=9)
    fig.savefig("fig/ris_2_2_sostoyaniya.png", dpi=200, bbox_inches="tight")

def fig_2_3():
    """Рисунок 2.3 - Нормированные суточные графики нагрузки групп потребителей"""
    names = {"быт": "Бытовые", "кб": "Коммунально-бытовые, социальные",
             "сх": "С/х и производственные"}
    fig, axs = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for g, (wi, su, _) in daily_profiles().items():
        axs[0].step(range(24), wi, where="post", label=names[g])
        axs[1].step(range(24), su, where="post", label=names[g])
    for ax, t in zip(axs, ["а) зимний рабочий день", "б) летний рабочий день"]):
        ax.set_title(t); ax.set_xlabel("Час суток"); ax.set_xticks(range(0, 25, 3))
        ax.grid(alpha=.3)
    axs[0].set_ylabel("κ, о.е."); axs[0].legend(fontsize=9)
    axs[0].yaxis.set_major_formatter(COMMA)
    fig.savefig("fig/ris_2_3_grafiki.png", dpi=200, bbox_inches="tight")

def fig_2_4():
    """Рисунок 2.4 - Алгоритм определения вероятности перевода π_ik"""
    steps = ["Отказ k, час h; набор узлов C₂ (упорядочен от перемычки)",
             "Схема G⁽³⁾ₖ: перевод m узлов (сначала m = |C₂|)",
             "Расчёт режима: нагрузки Pᵢ(h), Qᵢ(h)",
             "U_min ≥ 0,9 ∧ U_max ≤ 1,1 ∧ I ≤ I_доп ?",
             "δᵢₖ(h) = 1 для переведённых узлов",
             "Следующий час h; по окончании\nπᵢₖ = Σ w(h)·δᵢₖ(h) / Σ w(h)"]
    fig, ax = plt.subplots(figsize=(7, 8)); ax.axis("off")
    ys = np.linspace(.92, .08, len(steps))
    for j, (s, y) in enumerate(zip(steps, ys)):
        box = "round,pad=.4" if j != 3 else "round4,pad=.4"
        ax.text(.5, y, s, ha="center", va="center", fontsize=10,
                bbox=dict(boxstyle=box, fc="white", ec="k"))
        if j < len(steps) - 1:
            ax.annotate("", (.5, ys[j + 1] + .045), (.5, y - .045),
                        arrowprops=dict(arrowstyle="->"))
    ax.text(.53, (ys[3] + ys[4]) / 2, "да", fontsize=9)
    ax.annotate("", (.93, ys[1]), (.93, ys[3]), arrowprops=dict(arrowstyle="->"))
    ax.plot([.82, .93], [ys[3], ys[3]], "k", lw=.8)
    ax.text(.94, (ys[1] + ys[3]) / 2, "нет:\nm = m − 1", fontsize=9)
    ax.set_xlim(0, 1.1); ax.set_ylim(0, 1)
    fig.savefig("fig/ris_2_4_algoritm.png", dpi=200, bbox_inches="tight")

def fig_2_6(k=7, i=10):
    """Рисунок 2.6 - Доля дней с допустимым переводом по месяцам и часам"""
    d = DELTA[k][i].astype(float)
    day = np.arange(H) // 24
    month = np.minimum((day / 30.42).astype(int), 11)
    M = np.zeros((12, 24))
    for m in range(12):
        M[m] = d[month == m].reshape(-1, 24).mean(axis=0)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    im = ax.imshow(M, aspect="auto", cmap="RdYlGn", vmin=0, vmax=1)
    ax.set_yticks(range(12)); ax.set_yticklabels(["янв", "фев", "мар", "апр", "май", "июн",
                                                  "июл", "авг", "сен", "окт", "ноя", "дек"])
    ax.set_xticks(range(0, 24, 2)); ax.set_xlabel("Час суток")
    cb = fig.colorbar(im, label="Доля дней с δ = 1"); cb.ax.yaxis.set_major_formatter(COMMA)
    fig.savefig("fig/ris_2_6_pi_karta.png", dpi=200, bbox_inches="tight")

def fig_2_5():
    """Рисунок 2.5 - Функции выживания τ, D и min(τ, D) для отказа ВЛ-10 кВ"""
    D = lognorm(5, 1.0)
    t = np.linspace(0, 15, 400)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(t, TAU.sf(t), label="S_τ(t),  E[τ] = 1,0 ч")
    ax.plot(t, D.sf(t), label="S_D(t), E[D] = 5,0 ч")
    ax.fill_between(t, TAU.sf(t) * D.sf(t), alpha=.3, color="tab:green",
                    label=f"S_min(t),  E[min(τ,D)] = {fmt(e_min(D))} ч")
    ax.set_xlabel("t, ч"); ax.set_ylabel("Вероятность P(X > t)")
    ax.legend(); ax.grid(alpha=.3)
    ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA)
    fig.savefig("fig/ris_2_5_vyzhivanie.png", dpi=200, bbox_inches="tight")

def fig_2_7(r0, r1, rf, kr):
    """Рисунок 2.7 - Годовая продолжительность перерывов U⁰, U, U¹ по узлам"""
    x = np.arange(len(NODES)); w = .27
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for j, (res, lab) in enumerate([(r0, "U⁰ (резерв не работает)"),
                                    (rf, "U (по режиму)"), (r1, "U¹ (идеальный резерв)")]):
        ax.bar(x + (j - 1) * w, [res[i]["U"] for i in NODES], w, label=lab)
    for j, i in enumerate(NODES):
        if kr[i] is not None:
            top = max(r0[i]["U"], rf[i]["U"], r1[i]["U"])
            ax.text(j, top + .12, f"Кр = {fmt(kr[i])}", ha="center", fontsize=10)
    ax.set_ylim(0, 1.35 * max(r0[i]["U"] for i in NODES))
    ax.set_xticks(x); ax.set_xticklabels([f"Узел {i}" for i in NODES])
    ax.set_ylabel("U, ч/год"); ax.legend(fontsize=9, ncol=3, loc="upper center"); ax.grid(axis="y", alpha=.3)
    ax.yaxis.set_major_formatter(COMMA)
    fig.savefig("fig/ris_2_7_U_Kr.png", dpi=200, bbox_inches="tight")

# ============================================================ ЗАПУСК
if __name__ == "__main__":
    print("Табл. 2.7  π_ik:")
    for (i, k), v in sorted(PI.items(), key=lambda z: z[0][1]):
        print(f"  узел {i:2d}, отказ [{k:2d}]: π = {v:.3f}")
    r0, r1, rf = node_indices("pi0"), node_indices("pi1"), node_indices("fact")
    kr = {}
    print("\nТабл. 2.8  Показатели узлов:")
    for i in NODES:
        den = r0[i]["U"] - r1[i]["U"]
        kr[i] = (r0[i]["U"] - rf[i]["U"]) / den if den > 1e-9 else None
        e0, e1, ef = ens_node(i, "pi0"), ens_node(i, "pi1"), ens_node(i, "fact")
        print(f"  узел {i}: λ={rf[i]['lam']:.3f} 1/год  U⁰={r0[i]['U']:.2f}  U={rf[i]['U']:.2f}"
              f"  U¹={r1[i]['U']:.2f} ч/год  Кр={kr[i]:.2f}  "
              f"ENS⁰={e0:.2f} ENS={ef:.2f} ENS¹={e1:.2f} МВт·ч  "
              f"ENS_класс={rf[i]['U'] * NODES[i]['Pavg']:.2f}  MAIFI={rf[i]['MAIFI']:.3f}")
    for lab, res in [("U⁰", r0), ("U ", rf), ("U¹", r1)]:
        s1, s2 = network(res)
        print(f"  сеть {lab}: SAIFI={s1:.3f}  SAIDI={s2:.2f} ч")
    s0, s1, sf = network(r0)[1], network(r1)[1], network(rf)[1]
    print(f"  Кр сети = {(s0 - sf) / (s0 - s1):.2f}")
    print("\nE[min(τ,D)], ч:", {k: round(e_min(lognorm(ELEM[k][1], ELEM[k][2])), 3)
                              for k in (1, 3, 5, 7)})
    fig_2_1(); fig_2_2(); fig_2_3(); fig_2_4(); fig_2_5(); fig_2_6(); fig_2_7(r0, r1, rf, kr)
    print("Рисунки сохранены в ./fig")


# =====================================================================
#                       ПОДРАЗДЕЛ 2.3  (К3, n-2, погода)
# =====================================================================
from scipy.signal import fftconvolve

YEARS = 25                     # длина метеоряда, лет
P_BAD = 0.02                   # доля часов неблагоприятной погоды
Q_BAD = 0.50                   # доля отказов ВЛ, приходящаяся на непогоду
M_BAD = 2.0                    # во сколько раз дольше ремонт в непогоду
D_BAD = 12.0                   # средняя длительность эпизода непогоды, ч
ALPHA = 0.02                   # темп старения, 1/год
BASE_YEAR = 2025

def weather_series(years=YEARS, p=P_BAD, d=D_BAD, seed=1):
    """Синтетический почасовой ряд w(h) ∈ {0,1} (1 - непогода).
    Двухсостоянийная марковская цепь с сезонностью (максимум - зима).
    ЗАМЕНИТЬ на ряд из реанализа ERA5 для Бухар-Жырауского района."""
    rng = np.random.default_rng(seed)
    n = years * H
    day = (np.arange(n) // 24) % 365
    season = 1 + 0.6 * np.cos(2 * np.pi * (day - 30) / 365)
    a = p / ((1 - p) * d) * season            # вероятность входа в непогоду за час
    b = 1.0 / d                               # вероятность выхода
    w = np.zeros(n, dtype=np.int8)
    u = rng.random(n)
    for h in range(1, n):
        w[h] = (u[h] < a[h]) if w[h - 1] == 0 else (u[h] >= b)
    return w

ELEM[15] = (LAM0_LINE * LINES[15][0], 5, 1.0)     # перемычка: участвует только в наложениях
# пример для сети 110 кВ: ПС питается по двум ВЛ-110 кВ по 30 км (иллюстрация, не исходные данные)
LAM0_110, L_110, R_110 = 0.008, 30.0, 10.0
ELEM[101] = (LAM0_110 * L_110, R_110, 1.0)
ELEM[102] = (LAM0_110 * L_110, R_110, 1.0)
WEATHER_EL = set(LINES) | {101, 102}

def qm(k, q, m):
    """Погода влияет на ВЛ; для оборудования ПС принято q = p (g = 1) и m = 1."""
    return (q, m) if k in LINES else (None, 1.0)

def g_two_state(w, p, q):
    """Погодный множитель (2.25): g = q/p в непогоду, (1-q)/(1-p) - иначе."""
    return np.where(w == 1, q / p, (1 - q) / (1 - p))

def lam_hourly(k, w, p, q, year=BASE_YEAR):
    """Формула (2.24): λk(h) = λ̄k·A(год)·g(w(h))/C, 1/ч."""
    A = 1 + ALPHA * (year - BASE_YEAR)
    if k not in WEATHER_EL:
        return np.full(len(w), ELEM[k][0] / H * A)
    g = g_two_state(w, p, q)
    return ELEM[k][0] / H * A * g / g.mean()

def repair_dists(k, q, m):
    """Время ремонта при нормальной погоде и в непогоду (2.26) с калибровкой среднего."""
    lam, ED, cv = ELEM[k]
    if k not in WEATHER_EL:
        return lognorm(ED, cv), lognorm(ED, cv)
    r0 = ED / (1 - q + q * m)
    return lognorm(r0, cv), lognorm(r0 * m, cv)

def p_in_repair(k, w, p, q, m, J=600):
    """Вероятность нахождения элемента в ремонте в час h (2.28)."""
    lam = lam_hourly(k, w, p, q)
    Dn, Db = repair_dists(k, q, m)
    t = np.arange(J) + 0.5
    return (fftconvolve(lam * (w == 0), Dn.sf(t))[:len(w)] +
            fftconvolve(lam * (w == 1), Db.sf(t))[:len(w)])

def overlap_freq(j, k, w, p, q, m):
    """Частота наложений (2.27), 1/год, и та же частота по классической формуле."""
    f = (np.sum(lam_hourly(k, w, p, q) * p_in_repair(j, w, p, q, m)) +
         np.sum(lam_hourly(j, w, p, q) * p_in_repair(k, w, p, q, m))) / (len(w) / H)
    lj, rj, _ = ELEM[j]; lk, rk, _ = ELEM[k]
    f0 = lj * lk * (rj + rk) / H
    return f, f0

def overlap_duration(j, k, w, p, q, m, t_max=400):
    """Средняя длительность наложения (2.29): до окончания ремонта любого из двух.
    E[min(Rj, Dk)] = ∫ S_Rj(t)·S_Dk(t) dt, S_R - функция выживания остаточного времени ремонта."""
    t = np.linspace(0, t_max, 4001); dt = t[1] - t[0]
    def r_of(Dj, Dk):
        Sj = Dj.sf(t); SR = (np.cumsum(Sj[::-1])[::-1] * dt) / Dj.mean()
        return float(np.sum(SR * Dk.sf(t)) * dt)
    Djn, Djb = repair_dists(j, q, m); Dkn, Dkb = repair_dists(k, q, m)
    lam_k = lam_hourly(k, w, p, q); Pj = p_in_repair(j, w, p, q, m)
    share_b = float(np.sum((lam_k * Pj)[w == 1]) / np.sum(lam_k * Pj))
    r_w = share_b * r_of(Djb, Dkb) + (1 - share_b) * r_of(Djn, Dkn)
    Dj0 = lognorm(ELEM[j][1], ELEM[j][2]); Dk0 = lognorm(ELEM[k][1], ELEM[k][2])
    return r_w, r_of(Dj0, Dk0), share_b

def kw_analytic(p, q, m):
    """Коэффициент общей причины при длительных эпизодах непогоды (2.30)."""
    return (q * q * m / p + (1 - q) ** 2 / (1 - p)) / (1 - q + q * m)

def pi_weighted(k, i, w, p, q):
    """Формула (2.14) с весами λk(h) по 25-летнему ряду."""
    lam = lam_hourly(k, w, p, q).reshape(-1, H)
    d = DELTA[k][i].astype(float)
    return float((lam * d).sum() / lam.sum())

# ---------------------------------------------------------- РИСУНКИ 2.8-2.9
def fig_2_8(w):
    """Рисунок 2.8 - Сезонность непогоды и интенсивности отказов ВЛ"""
    W = w.reshape(YEARS, -1)[:, :365 * 24].reshape(YEARS, 365, 24)
    day_share = W.mean(axis=(0, 2))
    month = np.minimum((np.arange(365) / 30.42).astype(int), 11)
    ps = np.array([day_share[month == mm].mean() for mm in range(12)])
    g = g_two_state(w, P_BAD, Q_BAD)
    lam_m = []
    G = g.reshape(YEARS, -1)[:, :365 * 24].reshape(YEARS, 365, 24).mean(axis=(0, 2))
    lam_m = np.array([G[month == mm].mean() for mm in range(12)]) / g.mean()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(12)
    ax.bar(x, ps * 100, color="tab:blue", alpha=.7, label="Доля часов непогоды, %")
    ax.set_ylabel("Доля часов непогоды, %")
    ax2 = ax.twinx()
    ax2.plot(x, lam_m, "o-", color="tab:red", label="λ(месяц) / λ̄")
    ax2.axhline(1, color="tab:red", ls=":", lw=1)
    ax2.set_ylabel("Относительная интенсивность отказов")
    ax.set_xticks(x); ax.set_xticklabels(["янв", "фев", "мар", "апр", "май", "июн",
                                          "июл", "авг", "сен", "окт", "ноя", "дек"])
    for a_ in (ax, ax2): a_.yaxis.set_major_formatter(COMMA)
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper center", fontsize=9)
    fig.savefig("fig/ris_2_8_sezonnost.png", dpi=200, bbox_inches="tight")

def fig_2_9(kw_num):
    """Рисунок 2.9 - Коэффициент общей причины K_w в зависимости от p и q"""
    p = np.linspace(0.005, 0.1, 200)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for q in (0.3, 0.5, 0.7):
        ax.plot(p * 100, kw_analytic(p, q, M_BAD), label=f"формула (2.34), q = {fmt(q, 1)}")
    ax.plot(P_BAD * 100, kw_num, "ks", ms=8, label=f"расчёт по ряду (q = 0,5): {fmt(kw_num, 1)}")
    ax.set_yscale("log"); ax.set_xlabel("Доля часов непогоды p, %")
    ax.set_ylabel(r"$K_w$"); ax.grid(alpha=.3, which="both"); ax.legend(fontsize=9)
    ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA)
    fig.savefig("fig/ris_2_9_Kw.png", dpi=200, bbox_inches="tight")

def run_2_3():
    w = weather_series()
    print(f"\n=== 2.3 ===  доля непогоды по ряду: {w.mean():.4f}")
    print("Табл. 2.10  K_w: аналитика (2.30) =", round(kw_analytic(P_BAD, Q_BAD, M_BAD), 2))
    for d in (3, 6, 12, 24, 48):
        wd = weather_series(d=d, seed=2)
        f, f0 = overlap_freq(7, 11, wd, wd.mean(), Q_BAD, M_BAD)
        print(f"   эпизод {d:2d} ч: K_w = {f / f0:.2f}")
    f, f0 = overlap_freq(7, 11, w, w.mean(), Q_BAD, M_BAD)
    kw_num = f / f0
    print("Табл. 2.11  пары (f, f0, 1/год):")
    for j, k in [(7, 11), (7, 13), (9, 11), (7, 15), (11, 15), (3, 4)]:
        f, f0 = overlap_freq(j, k, w, w.mean(), Q_BAD, M_BAD)
        print(f"   ({j},{k}): f = {f:.2e}  f0 = {f0:.2e}  K = {f / f0:.1f}")
    for j, k in [(7, 11), (101, 102)]:
        f, f0 = overlap_freq(j, k, w, w.mean(), Q_BAD, M_BAD)
        r_w, r0, sb = overlap_duration(j, k, w, w.mean(), Q_BAD, M_BAD)
        print(f"   ДЛИТ ({j},{k}): r = {r_w:.2f} ч (класс. {r0:.2f}), доля в непогоду {sb:.2f};"
              f"  U = {f * r_w:.2e} (класс. {f0 * r0:.2e}) ч/год, f={f:.2e} f0={f0:.2e}")
    print("Табл. 2.12  π с весами λ(h):")
    for (i, k) in [(10, 7), (14, 11), (10, 5)]:
        print(f"   узел {i}, отказ {k}: π = {PI[(i, k)]:.3f} -> {pi_weighted(k, i, w, w.mean(), Q_BAD):.3f}")
    fig_2_8(w); fig_2_9(kw_num)
    return w

if __name__ == "__main__":
    run_2_3()


# =====================================================================
#              ПОДРАЗДЕЛ 2.4  (К4: распределение SAIFI/SAIDI, R, ΔR)
# =====================================================================
S_NORM = 3.7                       # нормативное значение SAIDI, ч
N_TOT = sum(d["N"] for d in NODES.values())
DX = 0.005                         # шаг сетки SAIDI, ч
NG = 2 ** 13                       # длина сетки (0 ... 41 ч)

def severity_samples(k, w_year, p, q, m, n=4000, rng=None, use_weather=True):
    """Выборка «тяжестей» одного отказа элемента k в году:
    вклад в SAIDI (ч) и в SAIFI (о.е.) - формулы (2.8), (2.35)."""
    rng = rng or np.random.default_rng(0)
    lam = lam_hourly(k, w_year, p, q) if use_weather else np.ones(H)
    hrs = rng.choice(H, size=n, p=lam / lam.sum())
    bad = (w_year[hrs] == 1) if use_weather else np.zeros(n, bool)
    Dn, Db = repair_dists(k, q, m) if use_weather else (lognorm(ELEM[k][1], ELEM[k][2]),) * 2
    D = np.where(bad, Db.rvs(n, random_state=rng), Dn.rvs(n, random_state=rng))
    tau = TAU.rvs(n, random_state=rng)
    sd = np.zeros(n); sf = np.zeros(n)
    for i, c in CAT[k].items():
        if c in ("C0", "A"):
            continue
        if c == "C1":
            r = np.minimum(tau, D)
        elif c == "C2":
            ok = DELTA[k][i][hrs] if (k in DELTA and i in DELTA[k]) else np.zeros(n, bool)
            r = np.where(ok, np.minimum(tau, D), D)
        else:
            r = D
        sd += NODES[i]["N"] * r / N_TOT
        sf += NODES[i]["N"] / N_TOT
    return sd, sf

def compound_pmf(lams, sevs, dx, ng):
    """Составной пуассоновский закон через БПФ (2.38): ψ = exp(Λ(φ_Z − 1))."""
    L = sum(lams)
    fz = np.zeros(ng)
    for lam_k, s in zip(lams, sevs):
        idx = np.minimum(np.round(s / dx).astype(int), ng - 1)
        fz += lam_k / L * np.bincount(idx, minlength=ng) / len(s)
    pmf = np.real(np.fft.ifft(np.exp(L * (np.fft.fft(fz) - 1))))
    return np.clip(pmf, 0, None)

def k4_distribution(w, year=BASE_YEAR, exclude=None, use_weather=True, seed=0):
    """Смешанное распределение годового SAIDI и SAIFI по Y погодным годам (2.36)-(2.38)."""
    rng = np.random.default_rng(seed)
    elems = [k for k in CAT if k != exclude]
    p = w.mean()
    Wy = w.reshape(YEARS, H)
    A = 1 + ALPHA * (year - BASE_YEAR)
    pd_ = np.zeros(NG); pf_ = np.zeros(NG)
    lam_years = []
    for y in range(YEARS if use_weather else 1):
        lams, sd_all, sf_all = [], [], []
        for k in elems:
            if use_weather:
                lam_y = lam_hourly(k, w, p, Q_BAD).reshape(YEARS, H)[y].sum() * A
            else:
                lam_y = ELEM[k][0] * A
            sd, sf = severity_samples(k, Wy[y], p, Q_BAD, M_BAD, rng=rng, use_weather=use_weather)
            lams.append(lam_y); sd_all.append(sd); sf_all.append(sf)
        lam_years.append(sum(lams))
        pd_ += compound_pmf(lams, sd_all, DX, NG)
        pf_ += compound_pmf(lams, sf_all, 0.001, NG)
    n = YEARS if use_weather else 1
    return pd_ / n, pf_ / n, np.array(lam_years)

def stats_from_pmf(pmf, dx=DX):
    x = np.arange(NG) * dx
    cdf = np.cumsum(pmf)
    mean = float((x * pmf).sum()); sd = float(np.sqrt(((x - mean) ** 2 * pmf).sum()))
    q90 = float(x[np.searchsorted(cdf, 0.9)])
    R = float(1 - cdf[int(round(S_NORM / dx))])
    return dict(mean=mean, sd=sd, q90=q90, R=R)

def mc_check(w, years_mc=20000, seed=5):
    """Проверка БПФ имитационным моделированием (прямое суммирование событий)."""
    rng = np.random.default_rng(seed)
    p = w.mean(); Wy = w.reshape(YEARS, H)
    pools = {}
    for y in range(YEARS):
        for k in CAT:
            lam_y = lam_hourly(k, w, p, Q_BAD).reshape(YEARS, H)[y].sum()
            pools[(y, k)] = (lam_y, severity_samples(k, Wy[y], p, Q_BAD, M_BAD, n=3000, rng=rng)[0])
    out = np.zeros(years_mc)
    for t in range(years_mc):
        y = rng.integers(YEARS)
        for k in CAT:
            lam_y, s = pools[(y, k)]
            nk = rng.poisson(lam_y)
            if nk: out[t] += rng.choice(s, nk).sum()
    return dict(mean=out.mean(), q90=np.quantile(out, .9), R=(out > S_NORM).mean())

# ---------------------------------------------------------- РИСУНКИ 2.10-2.11
def fig_2_10(pd_w, pd_0, st_w):
    """Рисунок 2.10 - Функция превышения годового SAIDI"""
    x = np.arange(NG) * DX
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.plot(x, 1 - np.cumsum(pd_0), "--", color="grey", label="без учёта погоды (простой пуассоновский поток)")
    ax.plot(x, 1 - np.cumsum(pd_w), color="tab:blue", lw=2, label="с учётом погоды (К3 + К4)")
    ax.axvline(S_NORM, color="tab:red", ls=":", lw=1.5)
    ax.text(S_NORM + .1, .72, f"норматив {fmt(S_NORM, 1)} ч\nR = {fmt(st_w['R'])}", color="tab:red", fontsize=9)
    ax.axvline(st_w["q90"], color="tab:green", ls=":", lw=1.5)
    ax.text(st_w["q90"] + .1, .45, f"SAIDI₉₀ = {fmt(st_w['q90'], 1)} ч", color="tab:green", fontsize=9)
    ax.set_xlim(0, 12); ax.set_ylim(0, 1)
    ax.set_xlabel("SAIDI за год, ч"); ax.set_ylabel("P(SAIDI > s)")
    ax.xaxis.set_major_formatter(COMMA); ax.yaxis.set_major_formatter(COMMA)
    ax.grid(alpha=.3); ax.legend(fontsize=9)
    fig.savefig("fig/ris_2_10_SAIDI_raspr.png", dpi=200, bbox_inches="tight")

NAMES = {1: "Источник 110 кВ", 2: "Шины 110 кВ", 3: "ТР1", 4: "ТР2", 5: "Секция 10 кВ №1",
         6: "Секция 10 кВ №2", 7: "ВЛ Ф-1, уч. 1", 9: "ВЛ Ф-1, уч. 2", 11: "ВЛ Ф-2, уч. 1",
         13: "ВЛ Ф-2, уч. 2", 8: "КТП-101", 10: "КТП-102", 12: "КТП-201", 14: "КТП-202"}

def fig_2_11(dR):
    """Рисунок 2.11 - Вклад элементов в риск ΔR_k"""
    items = sorted(dR.items(), key=lambda z: z[1])
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh([NAMES[k] for k, _ in items], [v for _, v in items], color="tab:blue")
    for j, (_, v) in enumerate(items):
        ax.text(v + .003, j, fmt(v, 3), va="center", fontsize=9)
    ax.set_xlabel(r"$\Delta R_k$ – снижение риска при абсолютной надёжности элемента")
    ax.set_xlim(0, 1.15 * max(dR.values()))
    ax.xaxis.set_major_formatter(COMMA); ax.grid(axis="x", alpha=.3)
    fig.savefig("fig/ris_2_11_dR.png", dpi=200, bbox_inches="tight")

def run_2_4(w):
    print("\n=== 2.4 ===")
    pd_w, pf_w, lam_years = k4_distribution(w)
    pd_0, pf_0, _ = k4_distribution(w, use_weather=False)
    st_w, st_0 = stats_from_pmf(pd_w), stats_from_pmf(pd_0)
    sf_w, sf_0 = stats_from_pmf(pf_w, 0.001), stats_from_pmf(pf_0, 0.001)
    print(f"Λ по годам: среднее {lam_years.mean():.3f}, мин {lam_years.min():.3f}, макс {lam_years.max():.3f}")
    print("Табл. 2.13  SAIDI без погоды:", {k: round(v, 3) for k, v in st_0.items()})
    print("            SAIDI с погодой: ", {k: round(v, 3) for k, v in st_w.items()})
    print("            SAIFI без погоды: mean %.3f q90 %.3f sd %.3f" % (sf_0["mean"], sf_0["q90"], sf_0["sd"]))
    print("            SAIFI с погодой:  mean %.3f q90 %.3f sd %.3f" % (sf_w["mean"], sf_w["q90"], sf_w["sd"]))
    for yr in (2030, 2035, 2040):
        s = stats_from_pmf(k4_distribution(w, year=yr)[0])
        print(f"   год {yr}: mean {s['mean']:.2f}  q90 {s['q90']:.2f}  R {s['R']:.3f}")
    print("Проверка Монте-Карло:", {k: round(float(v), 3) for k, v in mc_check(w).items()})
    dR = {}
    for k in CAT:
        dR[k] = st_w["R"] - stats_from_pmf(k4_distribution(w, exclude=k)[0])["R"]
    print("Табл. 2.14  ΔR:", {k: round(v, 3) for k, v in sorted(dR.items(), key=lambda z: -z[1])})
    fig_2_10(pd_w, pd_0, st_w); fig_2_11(dR)

if __name__ == "__main__":
    run_2_4(weather_series())
