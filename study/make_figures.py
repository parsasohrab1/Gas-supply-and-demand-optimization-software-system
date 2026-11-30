"""Seven figures of the three-zone offtake study from the cached series, predictions and results.json."""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from gasbalance import offtake_study as o  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "results", "offtake")
FIG = os.path.join(OUT, "figs")
B, O_, G, GR = "#1f6f8b", "#c2703d", "#999999", "#6a994e"
SHORT = {"Netherlands (L-gas)": "NL", "Belgium (H-gas)": "BE", "Italy": "IT"}


def _save(fig, n):
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, n + ".png"), dpi=130)
    plt.close(fig)


def load():
    res = json.load(open(os.path.join(OUT, "results.json")))
    data = {}
    for name, z in o.ZONES.items():
        y = pd.read_csv(os.path.join(OUT, f"series_{z['point']}.csv"), index_col=0, parse_dates=True).iloc[:, 0]
        t = pd.read_csv(os.path.join(OUT, f"temp_{z['point']}.csv"), index_col=0, parse_dates=True).iloc[:, 0]
        p = pd.read_csv(os.path.join(OUT, f"preds_{z['point']}.csv"), index_col=0, parse_dates=True)
        data[name] = (y, t, p)
    return res, data


def make_all():
    os.makedirs(FIG, exist_ok=True)
    res, data = load()
    zs = list(o.ZONES)
    fig, ax = plt.subplots(3, 1, figsize=(6.4, 6.2), sharex=True)
    for a, z in zip(ax, zs):
        y, t, _ = data[z]
        a.plot(y.index, y, color=B, lw=.7)
        a.set_ylabel("GWh/day")
        a.set_title(z, fontsize=9)
        a2 = a.twinx()
        a2.plot(t.index, t, color=G, lw=.4, alpha=.7)
        a2.invert_yaxis()
        a2.set_ylabel("°C", color=G)
        a.axvline(pd.Timestamp("2024-01-01"), color="k", ls="--", lw=.8)
    _save(fig, "f1")
    fig, ax = plt.subplots(1, 3, figsize=(6.6, 2.6))
    for a, z in zip(ax, zs):
        y, t, _ = data[z]
        j = pd.concat([y, t], axis=1).dropna()
        a.scatter(j.iloc[:, 1], j.iloc[:, 0], s=3, color=B, alpha=.4)
        a.set_title(f"{SHORT[z]}  r = {np.corrcoef(j.iloc[:, 1], j.iloc[:, 0])[0, 1]:.2f}", fontsize=9)
        a.set_xlabel("°C")
    ax[0].set_ylabel("GWh/day")
    _save(fig, "f2")
    fig = plt.figure(figsize=(6.4, 2.4))
    a = fig.gca()
    a.axis("off")
    steps = ["ENTSOG daily\nexit flow +\nNASA POWER\ntemperature", "Quality checks\n(latest update,\noutlier rule)", "Features:\nlags, season,\ntemperature", "Monthly refit:\nridge, forest,\nboosting", "Margin:\n95th pct of last\n90 errors"]
    for i, s in enumerate(steps):
        a.add_patch(FancyBboxPatch((i * 0.2 + .005, .2), .17, .6, boxstyle="round,pad=0.01", fc="#e8f0f3", ec=B))
        a.text(i * 0.2 + .09, .5, s, ha="center", va="center", fontsize=7)
        if i:
            a.annotate("", xy=(i * 0.2, .5), xytext=(i * 0.2 - .02, .5), arrowprops=dict(arrowstyle="->"))
    _save(fig, "f3")
    fig = plt.figure(figsize=(6.4, 3.4))
    a = fig.gca()
    ms = ["previous day", "previous week", "ridge", "random forest", "gradient boosting"]
    for j, m in enumerate(ms):
        a.bar(np.arange(3) + j * .16, [res[z]["models"][m]["mape"] for z in zs], .15, label=m)
    a.set_xticks(np.arange(3) + .32)
    a.set_xticklabels([SHORT[z] for z in zs])
    a.set_ylabel("MAPE, %")
    a.legend(fontsize=7)
    _save(fig, "f4")
    fig, ax = plt.subplots(3, 1, figsize=(6.4, 5.6), sharex=True)
    for a, z in zip(ax, zs):
        p = data[z][2]
        b = res[z]["best"]
        a.plot(p.index, p["truth"], color="k", lw=.7, label="Measured")
        a.plot(p.index, p[b], color=O_, lw=.7, label=b)
        a.set_title(z, fontsize=9)
        a.set_ylabel("GWh/day")
    ax[0].legend(fontsize=7)
    _save(fig, "f5")
    fig = plt.figure(figsize=(6.4, 3.4))
    a = fig.gca()
    for j, s in enumerate(o.INPUT_SETS):
        a.bar(np.arange(3) + j * .2, [res[z]["inputs"][s] / res[z]["inputs"]["full"] for z in zs], .19, label=s)
    a.axhline(1, color="k", lw=.6)
    a.set_xticks(np.arange(3) + .3)
    a.set_xticklabels([SHORT[z] for z in zs])
    a.set_ylabel("MAE relative to the full input set")
    a.legend(fontsize=6)
    _save(fig, "f6")
    fig, ax = plt.subplots(2, 1, figsize=(6.4, 5), sharex=True)
    for z, c in zip(zs, [B, O_, GR]):
        p = data[z][2]
        best = res[z]["best"]
        err = (p[best] - p["truth"]).abs()
        marg = err.shift(1).rolling(90).quantile(.95)
        ax[0].plot(marg.index, marg, color=c, lw=.8, label=SHORT[z])
        cov = (err <= marg).where(marg.notna()).rolling(90).mean() * 100
        ax[1].plot(cov.index, cov, color=c, lw=.8)
    ax[1].axhline(95, color="k", ls="--", lw=.8)
    ax[0].set_ylabel("Margin, GWh/day")
    ax[1].set_ylabel("Coverage, last 90 days, %")
    ax[0].legend(fontsize=7)
    _save(fig, "f7")


if __name__ == "__main__":
    make_all()
