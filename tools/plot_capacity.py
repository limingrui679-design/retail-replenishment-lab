"""Plot the cost advantage of marginal allocation at each purchasing cap."""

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
fig, ax = plt.subplots(figsize=(8.6, 3.6), layout="constrained")
for target, colour, symbol in [(95, "#08676a", "o"), (80, "#a14c11", "s")]:
    values = [
        100 * (1 - costs[target, c, "marginal"] / costs[target, c, "proportional"])
        for c in caps
    ]
    penalty = target // (100 - target)
    ax.plot(
        caps,
        values,
        marker=symbol,
        color=colour,
        linewidth=2.3,
        label=f"{penalty}:1 shortage-to-holding penalty",
    )
ax.axhline(0, color="#555555", lw=0.8)
ax.set_xticks(caps, [f"{c}%" for c in caps])
ax.set_xlabel("Purchase allowance as a share of the primary cap")
ax.set_ylabel("Cost reduction vs. proportional (%)")
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, loc="upper left")
ax.grid(axis="y", alpha=0.15)
fig.savefig(ROOT / "results/capacity.png", dpi=160)
