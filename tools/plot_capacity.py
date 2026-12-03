"""Compare the cost of three replenishment rules at each purchasing cap."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
costs = {}
with (ROOT / "results/capacity-sensitivity.csv").open() as stream:
    for row in csv.DictReader(stream):
        costs[int(row["target"]), int(row["cap_percent"]), row["policy"]] = int(
            row["cost"]
        )

caps = sorted({cap for _, cap, _ in costs})
fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), sharey=True, layout="constrained")
for ax, target in zip(axes, (80, 95), strict=True):
    for policy, label, colour, marker in [
        ("marginal", "Quantile + marginal", "#08676a", "o"),
        ("proportional", "Quantile + proportional", "#a14c11", "s"),
    ]:
        change = [
            100
            * (costs[target, c, policy] / costs[target, c, "trailing_proportional"] - 1)
            for c in caps
        ]
        ax.plot(caps, change, marker=marker, color=colour, linewidth=2.1, label=label)
    ax.axhline(0, color="#555555", lw=0.9, ls="--", label="Recent mean + proportional")
    ax.set_xticks(caps, [f"{c}%" for c in caps], rotation=35)
    ax.set_title(
        f"{target // (100 - target)}:1 shortage-to-holding penalty", loc="left"
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.15)
axes[0].set_ylabel("Cost change vs. recent mean (%)")
fig.supxlabel("Purchase allowance as a share of the primary cap", fontsize=10)
axes[1].legend(frameon=False, fontsize=8, loc="upper right")
fig.savefig(ROOT / "results/capacity.png", dpi=160)
