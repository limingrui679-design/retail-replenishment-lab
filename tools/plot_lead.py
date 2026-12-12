"""Draw the documented review scenario from its published inventory results."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MultipleLocator

ROOT = Path(__file__).resolve().parents[1]
with (ROOT / "results/lead-summary.csv").open() as stream:
    rows = sorted(
        (
            row
            for row in csv.DictReader(stream)
            if (row["lead_weeks"], row["cap_percent"], row["penalty"])
            == ("2", "100", "19")
        ),
        key=lambda row: -int(row["filled"]),
    )
labels = {
    "recent": "Recent sales",
    "marginal": "Marginal allocation",
    "protected": "Lead-adjusted quantile",
    "two_week": "Two-week quantile",
}
ink, green, slate, paper = "#1c3930", "#18574c", "#a5b9a9", "#f8f6ef"
fig, ax = plt.subplots(figsize=(11.6, 4.25), facecolor=paper, layout=None)
fig.subplots_adjust(left=0.235, right=0.91, top=0.72, bottom=0.16)
ax.set_facecolor(paper)
fig.text(
    0.052,
    0.885,
    "What can the same purchase allowance fulfil?",
    color=ink,
    fontfamily="DejaVu Serif",
    fontsize=23,
)
fig.text(
    0.054,
    0.801,
    "UK retail  /  2-week supplier lead time  /  12,252 units per review  /  19:1 shortage penalty",
    color=green,
    fontsize=10,
)
for i, row in enumerate(rows):
    units = int(row["filled"])
    ax.barh(i, units, color=green if row["rule"] == "recent" else slate, height=0.51)
    ax.text(units + 1500, i, f"{units:,}", va="center", fontsize=10, color=ink)
ax.set_yticks(range(len(rows)), [labels[r["rule"]] for r in rows])
ax.set_xlim(0, 115000)
ax.invert_yaxis()
ax.set_axisbelow(True)
ax.grid(axis="x", color="#d7ddd1", linewidth=0.6)
ax.xaxis.set_major_locator(MultipleLocator(25000))
ax.xaxis.set_major_formatter(
    FuncFormatter(lambda x, _: f"{x / 1000:.0f}k" if x else "0")
)
ax.spines[:].set_visible(False)
ax.tick_params(colors=ink, length=0, pad=8)
fig.text(
    0.054,
    0.047,
    "Filled units across eight reviews of the same 1,084 products. All four rules purchased 98,016 units.",
    fontsize=9,
    color=green,
)
fig.savefig(ROOT / "results/lead-allocation.png", dpi=160, facecolor=paper)
