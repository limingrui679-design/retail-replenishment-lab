"""Optimal prefixes of a quantity-preserving change to a proposed item mix."""

import argparse
import csv
import gzip
import io
import json
from collections import defaultdict

from tools.store_quotas.audit import (
    HERE,
    SOURCE,
    allocations,
    coverage,
    ordered,
    signals,
)

CAPS = (0, 1, 2, 4, 8, 16, 32, 64, None)


def steps(start, end, weight):
    """Rank removable and receivable units separately by their marginal costs.

    The level is the numbered copy lost or gained. Prices, stock and sales after
    the decision do not enter this calculation. Both endpoints are fixed.
    """
    n = sum(start)
    total = sum(weight)
    if (
        n != sum(end)
        or (n and not total)
        or not start
        or any(q < 0 for seq in (start, end, weight) for q in seq)
    ):
        raise ValueError("invalid endpoints")
    remove = []
    add = []
    for i, (old, new, w) in enumerate(zip(start, end, weight, strict=True)):
        # Distances to n*w/total are scaled by total, preserving exact ties.
        for level in range(old, new, -1):
            remove.append((n * w - level * total, i, level))
        for level in range(old + 1, new + 1):
            add.append(((level - 1) * total - n * w, i, level))
    remove.sort(key=lambda r: (r[0], -r[1]))
    add.sort(key=lambda r: (r[0], r[1]))
    for lost, gained in zip(remove, add, strict=True):
        if lost[0] + gained[0] + total > 0:
            raise ValueError("step increases squared tracking error")
    return remove, add


def impacts(path, limit, y):
    """Count useful units in a prefix and bound every tie across its cutoff."""
    if not 0 <= limit <= len(path):
        raise ValueError("bad edit limit")

    def hit(r):
        return int(r[2] <= y[r[1]])

    count = sum(hit(r) for r in path[:limit])
    if not limit or limit == len(path) or path[limit - 1][0] != path[limit][0]:
        return count, count, count
    cutoff = path[limit][0]
    left = sum(r[0] < cutoff for r in path)
    group = [hit(r) for r in path if r[0] == cutoff]
    take = limit - left
    certain = sum(hit(r) for r in path[:left])
    return (
        count,
        certain + max(0, take - (len(group) - sum(group))),
        certain + min(take, sum(group)),
    )


def effect(paths, b, y):
    loss, low_loss, high_loss = impacts(paths[0], b, y)
    gain, low_gain, high_gain = impacts(paths[1], b, y)
    return gain - loss, low_gain - high_loss, high_gain - low_loss


def records(window):
    prior = [r[:9] for r in window["items"]]
    _, weights = signals(prior)
    plans = allocations(prior)
    for mode, shops in plans.items():
        for shop, index, _, neutral, local, _ in shops:
            a, b = ordered(neutral), ordered(local)
            paths = steps(a, b, [weights[i] for i in index])
            y = [max(0, window["items"][i][9] - prior[i][8]) for i in index]
            if effect(paths, len(paths[0]), y)[0] != coverage(b, y) - coverage(a, y):
                raise ValueError("endpoint coverage differs")
            for cap in CAPS:
                q = len(paths[0]) if cap is None else min(cap, len(paths[0]))
                yield mode, cap, shop, window["start"], q, *effect(paths, q, y)


def report():
    panels = json.loads(gzip.decompress((SOURCE / "windows.json.gz").read_bytes()))
    ref = json.loads((HERE / "results.json").read_text())
    groups = defaultdict(list)
    for w in panels["windows"]:
        for mode, cap, *data in records(w):
            groups[mode, cap].append(data)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "mode",
            "limit_per_review_per_store",
            "moves",
            "gain",
            "min_gain",
            "max_gain",
            "improved",
            "same",
            "worsened",
            "omit_one_review_min",
            "omit_one_review_max",
        ]
    )
    for (mode, cap), rows in groups.items():
        stores = defaultdict(int)
        reviews = defaultdict(int)
        for z, t, _, diff, _, _ in rows:
            stores[z] += diff
            reviews[t] += diff
        edits, gain, lo, hi = [sum(c) for c in list(zip(*rows, strict=True))[2:]]
        if (
            len(stores) != 40
            or len(reviews) != 11
            or len(rows) != 440
            or not lo <= gain <= hi
        ):
            raise ValueError("invalid comparison")
        if cap is None and (
            gain != ref[mode]["gain"]["within_store"]
            or edits != ref[mode]["within_store_moves"]
        ):
            raise ValueError("endpoint differs from store audit")
        w.writerow(
            [
                mode,
                cap if cap is not None else "all",
                edits,
                gain,
                lo,
                hi,
                sum(v > 0 for v in stores.values()),
                sum(v == 0 for v in stores.values()),
                sum(v < 0 for v in stores.values()),
                gain - max(reviews.values()),
                gain - min(reviews.values()),
            ]
        )
    return buf.getvalue()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    text = report()
    path = HERE / "moves.csv"
    if p.parse_args().write:
        path.write_text(text)
    if path.read_text() != text:
        raise ValueError("movement comparison changed")
    print("Verified all 18 movement policies and both endpoints.")
