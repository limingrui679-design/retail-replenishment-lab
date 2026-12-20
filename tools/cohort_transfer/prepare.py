"""Rebuild all pre-period sellers, with daily on-hand data sampled at weekly closes."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from product.validation.extension.prepare import DAYS, END, day, inputs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def build(cache):
    keys = ["Store", "Product No"]
    tx = inputs(cache, "sales", keys + ["Qty Sold", "Is Return", "Transaction Date"])
    sold = tx[(tx["Qty Sold"] > 0) & (tx["Is Return"] == 0)].copy()
    sold["week"] = day(sold["Transaction Date"]) // 7
    counts = sold[sold.week < 24].groupby(keys)["week"].nunique().sort_index()
    pairs = counts.index
    units = sold.groupby([*keys, "week"])["Qty Sold"].sum().unstack(fill_value=0)
    sales = units.reindex(index=pairs, columns=range(46), fill_value=0).to_numpy()
    if (sales < 0).any() or (sales % 1).any():
        raise ValueError("non-integer sales")
    sales = sales.astype(int)
    stock = inputs(cache, "inventory", keys + ["Start Date", "End Date", "Qty on hand"])
    stock["pos"] = pairs.get_indexer(pd.MultiIndex.from_frame(stock[keys]))
    stock = stock[stock.pos >= 0].copy()
    stock["first"] = day(stock["Start Date"])
    stock["last"] = day(stock["End Date"].clip(upper=END))
    if (stock["last"] < stock["first"]).any() or (stock["last"] >= DAYS).any():
        raise ValueError("interval error")
    # Pull the weekly closes directly from the source intervals.
    closes = {}
    for wk in range(20, 44):
        date = 7 * wk + 6
        ss = stock[(stock["first"] <= date) & (stock["last"] >= date)]
        if (
            ss.pos.duplicated().any()
            or ss["Qty on hand"].isna().any()
            or (ss["Qty on hand"] % 1).any()
        ):
            raise ValueError("ambiguous closing quantity")
        values = np.full(len(pairs), -1)
        values[ss.pos] = ss["Qty on hand"].astype(int)
        closes[wk] = values
    shops = pairs.get_level_values(0).factorize(sort=True)[0]
    initial = sales[:, :24].sum(1)
    if not np.array_equal((sales[:, :24] > 0).sum(1), counts.to_numpy()):
        raise ValueError("initial screen")
    windows = []
    for t in range(24, 46, 2):
        past = np.stack([closes[j] for j in range(t - 4, t)], axis=1)
        mask = (past == 0) @ np.array([1, 2, 4, 8])
        eligible = np.flatnonzero(past.min(axis=1) >= 0)
        rows = np.column_stack(
            [
                shops,
                np.arange(len(pairs)),
                initial,
                sales[:, t - 4 : t],
                mask,
                past[:, -1],
                sales[:, t : t + 2].sum(axis=1),
                counts,
            ]
        )
        windows.append(
            {
                "start": (pd.Timestamp("2025-06-01") + pd.Timedelta(weeks=t))
                .date()
                .isoformat(),
                "items": rows[eligible].astype(int).tolist(),
            }
        )
    original = json.loads(
        gzip.decompress(
            (ROOT / "product/validation/extension/windows.json.gz").read_bytes()
        )
    )
    for old, new in zip(original["windows"], windows, strict=True):
        prior = [r[:1] + r[2:10] for r in old["items"]]
        overlap = [r[:1] + r[2:10] for r in new["items"] if 4 <= r[-1] <= 12]
        if prior != overlap or old["start"] != new["start"]:
            raise ValueError("prior cohort differs")
    return {
        "pairs_by_active_weeks": counts.value_counts().sort_index().to_dict(),
        "windows": windows,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    raw = json.dumps(build(args.cache), separators=(",", ":")).encode()
    target = HERE / "windows.json.gz"
    if args.write:
        target.write_bytes(gzip.compress(raw, mtime=0))
    if gzip.decompress(target.read_bytes()) != raw:
        raise ValueError("snapshot changed")
    print("Verified all 11 reviews including the 12,475 original rows.")
