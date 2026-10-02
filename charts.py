"""Step 3: charts.   ./venv/bin/python charts.py -> charts/01_build_rate.png, 02_outcomes.png, 03_concentration.png, 04_top_open.png"""
import json
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import analysis

HERE = Path(__file__).parent
R = HERE / "results"
INK, DIM, GRID, BG = "#f2f2f0", "#8a8a87", "#1d1d1d", "#0b0b0b"
BLUE, ORANGE, GREEN, GRAY, DARK = "#3987e5", "#d95926", "#3aa57a", "#8a8a87", "#4a4a48"     # categorical order validated (dark surface)
plt.rcParams.update({"figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG, "text.color": INK,
                     "axes.edgecolor": "#3a3a3a", "axes.labelcolor": DIM, "xtick.color": DIM, "ytick.color": DIM,
                     "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 1,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 11, "axes.titlesize": 13,
                     "axes.titlelocation": "left", "axes.titlepad": 12})


def save(fig, name):
    fig.tight_layout(); fig.savefig(HERE / "charts" / name, dpi=150); plt.close(fig)


def main():
    (HERE / "charts").mkdir(exist_ok=True)
    s = pd.read_csv(R / "build_rate_by_votes_and_wait.csv")
    fig, ax = plt.subplots(figsize=(10, 4.4))
    for wait, col in [("1-3 y", GREEN), ("3-6 y", BLUE), ("6+ y", ORANGE)]:
        w = s[(s["open_for"] == wait) & (s["decided"] >= 20)]
        x = [analysis.BLABELS.index(b) for b in w["bucket"]]
        ax.plot(x, 100 * w["build_rate"], color=col, marker="o", markersize=7, linewidth=2, label=f"decided after {wait.replace('y', 'years')}")
    ax.legend(loc="upper left", frameon=False, labelcolor=INK, fontsize=10)
    ax.set_xticks(range(len(analysis.BLABELS)), analysis.BLABELS); ax.set_xlim(-0.3, 5.3); ax.set_ylim(0, 105)
    ax.set_xlabel("customer votes when decided"); ax.set_ylabel("built, % of suggestions decided")
    ax.set_title("Suggestions with more votes were far more likely to be built, even at the same wait")
    save(fig, "01_build_rate.png")

    o = pd.read_csv(R / "outcomes.csv").set_index("product")
    o = o.loc[o.sum(axis=1).sort_values().index]
    share = 100 * o.div(o.sum(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(10, 3.6))
    left = np.zeros(len(share))
    for g, col in [("built", GREEN), ("declined", ORANGE), ("timed out", GRAY), ("other", DARK), ("open", BLUE)]:
        ax.barh(share.index, share[g], left=left, color=col, height=0.62, edgecolor=BG, linewidth=2, label=g)
        for i, v in enumerate(share[g]):
            if v >= 7:
                ax.text(left[i] + v / 2, i, f"{v:.0f}%", ha="center", va="center", color=BG if g != "other" else INK, fontsize=9.5, weight="bold")
        left += share[g].to_numpy()
    for i, (p, n) in enumerate(o.sum(axis=1).items()):
        ax.text(101, i, f"{n:,}", va="center", color=DIM, fontsize=9.5)
    ax.set_xlim(0, 108); ax.set_xticks([]); ax.grid(False); ax.spines[["left", "bottom"]].set_visible(False)
    ax.tick_params(axis="y", length=0, labelcolor=INK)
    ax.legend(ncol=5, loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, fontsize=10, labelcolor=INK, handlelength=1.2)
    ax.set_title("What happened to every customer suggestion, by product (share of suggestions, count at right)", pad=32)
    save(fig, "02_outcomes.png")

    d = analysis.load()
    v = np.sort(d["votes"].to_numpy())[::-1]
    x = 100 * np.arange(1, len(v) + 1) / len(v); y = 100 * np.cumsum(v) / v.sum()
    sm = json.loads((R / "summary.json").read_text())["concentration"]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.plot(x, y, color=BLUE, linewidth=2.5)
    for q, key in [(1, "top_1pct_share"), (10, "top_10pct_share")]:
        ax.plot([q], [100 * sm[key]], "o", color=ORANGE, markersize=8)
        ax.text(q + 1.5, 100 * sm[key] - 6, f"top {q}% of suggestions hold {100 * sm[key]:.0f}% of votes", color=INK, fontsize=10)
    ax.set_xscale("log"); ax.set_xlim(0.01, 100); ax.set_ylim(0, 102)
    ax.set_xticks([0.01, 0.1, 1, 10, 100], ["0.01%", "0.1%", "1%", "10%", "100%"])
    ax.set_xlabel("share of suggestions, most-voted first (log scale)"); ax.set_ylabel("share of all votes, %")
    ax.set_title(f"A few suggestions get almost all the votes ({sm['total_votes']:,} votes; {100 * sm['zero_vote_share']:.0f}% of suggestions have none)")
    save(fig, "03_concentration.png")

    t = pd.read_csv(R / "top_open.csv").head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10, 5))
    labels = [f"{k}  " + textwrap.shorten(s, 58, placeholder="…") for k, s in zip(t["key"], t["summary"])]
    ax.barh(labels, t["votes"], color=BLUE, height=0.62)
    for i, (v, a, st) in enumerate(zip(t["votes"], t["age_years"], t["status"])):
        ax.text(v + 30, i, f"{v:,}  ·  open {a:.0f} yr{'s' if round(a) != 1 else ''}  ·  {st}", va="center", color=INK, fontsize=9)
    ax.set_xlim(0, t["votes"].max() * 1.95); ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0, labelsize=9, labelcolor=INK); ax.set_xlabel("votes")
    fig.suptitle("The most-voted suggestions still open (Atlassian Cloud, 1 October 2026)", x=0.01, ha="left", fontsize=13, color=INK)
    save(fig, "04_top_open.png")


if __name__ == "__main__":
    main()
