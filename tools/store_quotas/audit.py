"""Separate within-store assortment changes from reallocating stock between stores."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

from tools.tie_sensitivity.audit import apportion, freeze, score

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "cohort_transfer"
MODES = ("fixed", "capped")
STORES = tuple(range(40))


def ordered(plan):
    extra = set(plan.tied[: plan.seats])
    return tuple(q + (i in extra) for i, q in enumerate(plan.fixed))


def signals(rows):
    """Reconstruct the relative priorities in integer twenty-fourths of a unit."""
    sales, floor = [], []
    for _, _, prior, q1, q2, q3, q4, out, stock in rows:
        if min(prior, q1, q2, q3, q4, out, stock) < 0 or out > 15:
            raise ValueError("bad sales, stock or availability mask")
        recent = q1 + q2 + q3 + q4
        correction = sum(
            max(0, prior - 24 * q)
            for i, q in enumerate((q1, q2, q3, q4))
            if out & (1 << i)
        )
        sales.append(24 * max(0, recent - stock))
        floor.append(max(0, 24 * (recent - stock) + correction))
    return sales, floor


def allocations(rows):
    """Freeze all quantities using only the nine fields available at the review."""
    owners = defaultdict(list)
    for i, r in enumerate(rows):
        owners[r[0]].append(i)
    if len({r[1] for r in rows}) != len(rows):
        raise ValueError("duplicate store-item")
    a, b = signals(rows)
    out = {}
    for mode, (units, plans) in freeze(rows).items():
        if plans["sales"] != apportion(a, units) or plans["fractional"] != apportion(
            b, units
        ):
            raise ValueError("unconstrained weights do not recover the original plans")
        base, free = ordered(plans["sales"]), ordered(plans["fractional"])
        frozen = []
        for shop, idx in sorted(owners.items()):
            old = [base[i] for i in idx]
            unlocked = [free[i] for i in idx]
            cap = sum(old)
            neutral = apportion([a[i] for i in idx], cap)
            local = apportion([b[i] for i in idx], cap)
            if not cap == sum(ordered(neutral)) == sum(ordered(local)):
                raise ValueError("store quota changed")
            frozen.append((shop, idx, old, neutral, local, unlocked))
        out[mode] = frozen
    return out


def coverage(order, actual):
    return sum(min(q, x) for q, x in zip(order, actual, strict=True))


def movements(a, b):
    """Each displaced unit changes one assignment, counting the recipient once."""
    if sum(a) != sum(b):
        raise ValueError("unbalanced change")
    return sum(max(0, x - y) for x, y in zip(a, b, strict=True))


def evaluate(window):
    decisions = allocations([r[:9] for r in window["items"]])
    actual = [max(0, r[9] - r[8]) for r in window["items"]]
    for mode in MODES:
        for shop, idx, old, neutral, local, unlocked in decisions[mode]:
            y = [actual[i] for i in idx]
            a, b = score(neutral, y), score(local, y)
            yield {
                "start": window["start"],
                "mode": mode,
                "store": shop,
                "items": len(idx),
                "excess_sales": sum(y),
                "quota": sum(old),
                "unlocked_units": sum(unlocked),
                "sales": coverage(old, y),
                "local_sales": a["original"],
                "local_floor": b["original"],
                "unlocked_floor": coverage(unlocked, y),
                "min_gain": b["min"] - a["max"],
                "max_gain": b["max"] - a["min"],
                "within_store_moves": movements(ordered(neutral), ordered(local)),
            }


def effects(r):
    # The sum of the three changes must recover the original unconstrained contrast.
    return (
        r["local_sales"] - r["sales"],
        r["local_floor"] - r["local_sales"],
        r["unlocked_floor"] - r["local_floor"],
    )


def summarize(rows, reference):
    def total(field):
        return sum(r[field] for r in rows)

    expected = reference["fills"]
    starts = sorted({r["start"] for r in rows})
    if (
        len(starts) != 11
        or len(rows) != 440
        or {(r["start"], r["store"]) for r in rows}
        != {(s, z) for s in starts for z in STORES}
    ):
        raise ValueError("incomplete paired store calendar")
    if (
        total("quota") != reference["units"]
        or total("sales") != expected["sales"]["original"]
        or total("unlocked_floor") != expected["fractional"]["original"]
    ):
        raise ValueError("original benchmark changed")
    for s, g in zip(starts, reference["review_gains"], strict=True):
        group = [r for r in rows if r["start"] == s]
        if (
            sum(r["quota"] - r["unlocked_units"] for r in group) != 0
            or sum(sum(effects(r)) for r in group) != g
        ):
            raise ValueError("review quantity or reference gain mismatch")
    changes = [sum(part) for part in zip(*(effects(r) for r in rows), strict=True)]
    if sum(changes) != total("unlocked_floor") - total("sales"):
        raise ValueError("decomposition failed")
    by_store = [sum(effects(r)[1] for r in rows if r["store"] == z) for z in STORES]
    by_review = [sum(effects(r)[1] for r in rows if r["start"] == s) for s in starts]
    minimum, maximum = total("min_gain"), total("max_gain")
    if not minimum <= changes[1] <= maximum:
        raise ValueError("violated tie range")
    return {
        "store_reviews": len(rows),
        "orders": total("quota"),
        "items": total("items"),
        "excess_sales": total("excess_sales"),
        "covered": {
            k: total(k)
            for k in ("sales", "local_sales", "local_floor", "unlocked_floor")
        },
        "gain": {
            "reapportion": changes[0],
            "within_store": changes[1],
            "release_quotas": changes[2],
            "total": sum(changes),
        },
        "within_store_tie_bounds": [minimum, maximum],
        "within_store_moves": total("within_store_moves"),
        "units_changing_store": movements(
            [r["quota"] for r in rows], [r["unlocked_units"] for r in rows]
        ),
        "stores_better_even_worse": [
            sum(v > 0 for v in by_store),
            by_store.count(0),
            sum(v < 0 for v in by_store),
        ],
        "within_store_by_review": by_review,
        "exclude_one_store": [changes[1] - max(by_store), changes[1] - min(by_store)],
        "exclude_one_review": [
            changes[1] - max(by_review),
            changes[1] - min(by_review),
        ],
    }


def replay():
    raw = gzip.decompress((SOURCE / "windows.json.gz").read_bytes())
    baseline = json.loads((SOURCE / "results.json").read_text())
    if hashlib.sha256(raw).hexdigest() != baseline["source_sha256"]:
        raise ValueError("window digest differs")
    rows = [r for w in json.loads(raw)["windows"] for r in evaluate(w)]
    result = {
        mode: summarize(
            [r for r in rows if r["mode"] == mode], baseline["bands"]["full"][mode]
        )
        for mode in MODES
    }
    ledger = io.StringIO()
    writer = csv.DictWriter(ledger, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return {
        "ledger.csv": ledger.getvalue(),
        "results.json": json.dumps(result, indent=2, sort_keys=True) + "\n",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    for fname, text in replay().items():
        path = HERE / fname
        if args.write:
            path.write_text(text)
        if path.read_text() != text:
            raise ValueError(f"{fname} disagrees with store replay")
    print("Paired store allocations and all 22 review totals verified.")
