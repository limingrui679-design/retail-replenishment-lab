"""Exact effects of largest-remainder ties in the recorded-stock replay."""

import argparse
import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "product/validation/extension"
INPUT_SHA256 = "b9fa618934afbd11039ddeabb9f721b19a3c876aec637df514791ef744550f35"
RULES = ("sales", "rounded", "fractional")
MEASURES = ("original", "min", "max")


@dataclass(frozen=True)
class Plan:
    """Guaranteed units, positions sharing the cutoff and units still to award."""

    fixed: tuple[int, ...]
    tied: tuple[int, ...]
    seats: int


def apportion(weights, units):
    """Use integer quotas. A stable sort keeps the published row order within ties."""
    if units < 0 or not weights or min(weights) < 0:
        raise ValueError("invalid allocation")
    if not units:
        return Plan((0,) * len(weights), (), 0)
    total = sum(weights)
    if not total:
        raise ValueError("positive order with no eligible need")
    base, rem = zip(*(divmod(units * w, total) for w in weights))
    extra = units - sum(base)
    if extra == 0:
        return Plan(base, (), 0)
    rank = sorted(range(len(weights)), key=lambda i: -rem[i])
    # A tie matters only if it straddles the final award.
    if rem[rank[extra - 1]] != rem[rank[extra]]:
        winners = set(rank[:extra])
        return Plan(tuple(n + (i in winners) for i, n in enumerate(base)), (), 0)
    cutoff = rem[rank[extra - 1]]
    fixed = tuple(n + (r > cutoff) for n, r in zip(base, rem))
    tied = tuple(i for i, r in enumerate(rem) if r == cutoff)
    return Plan(fixed, tied, units - sum(fixed))


def freeze(rows):
    """Only the nine decision-time fields enter the six allocations."""
    weights = {name: [] for name in RULES}
    initial = 0
    for _, _, prior, a, b, c, d, mask, stock in rows:
        initial += prior
        # All three signals share a denominator of 24. Half units round up.
        for name, floor in zip(RULES, (0, 24 * ((prior + 12) // 24), prior)):
            signal = sum(
                max(24 * q, floor) if mask & (1 << week) else 24 * q
                for week, q in enumerate((a, b, c, d))
            )
            weights[name].append(max(0, signal - 24 * stock))
    fixed = initial // 12
    limits = {"fixed": fixed, "capped": min(fixed, sum(weights["sales"]) // 24)}
    return {
        mode: (units, {k: apportion(w, units) for k, w in weights.items()})
        for mode, units in limits.items()
    }


def score(plan, demand):
    """Only here do outcomes enter. Each tied item can gain at most one fill."""
    baseline = sum(min(q, y) for q, y in zip(plan.fixed, demand, strict=True))
    useful = [demand[i] > plan.fixed[i] for i in plan.tied]
    hits = sum(useful)
    return {
        "original": baseline + sum(useful[: plan.seats]),
        "min": baseline + max(0, plan.seats - (len(useful) - hits)),
        "max": baseline + min(plan.seats, hits),
        "tied_items": len(useful),
        "seats": plan.seats,
        "useful_items": hits,
    }


def contrast(fills):
    """Policies may break ties independently. A shared ordering is a subset."""
    sales = fills["sales"]
    return {
        name: {
            "original": result["original"] - sales["original"],
            "min": result["min"] - sales["max"],
            "max": result["max"] - sales["min"],
        }
        for name, result in fills.items()
        if name != "sales"
    }


def review(window):
    rows = window["items"]
    plans = freeze([row[:9] for row in rows])
    # Score only after fixing all plans. The future availability flag is unused.
    demand = [max(0, r[9] - r[8]) for r in rows]
    result = {"start": window["start"], "rows": len(rows), "excess_sales": sum(demand)}
    for mode, (units, by_rule) in plans.items():
        fills = {k: score(p, demand) for k, p in by_rule.items()}
        result[mode] = {"units": units, "fills": fills, "minus_sales": contrast(fills)}
    return result


def aggregate(periods, mode):
    # Each review resets to recorded stock. Earlier tie choices cannot affect later plans.
    rows = [period[mode] for period in periods]
    fills = {
        k: {m: sum(r["fills"][k][m] for r in rows) for m in MEASURES} for k in RULES
    }
    return {
        "units": sum(r["units"] for r in rows),
        "fills": fills,
        "minus_sales": contrast(fills),
    }


def check_reference(periods, reference):
    """Fail even if two inconsistent reviews happen to cancel in the total."""
    for mode, expected in [
        ("fixed", reference["plans"]["100"]),
        ("capped", reference["limit_to_signal"]),
    ]:
        for p, r in zip(periods, expected["by_review"], strict=True):
            if (
                p["start"],
                p["rows"],
                p["excess_sales"],
                p[mode]["units"],
                [p[mode]["fills"][k]["original"] for k in RULES],
            ) != (r["start"], r["n"], r["eligible_future"], r["units"], r["fills"]):
                raise ValueError(f"recorded allocation drift at {p['start']} ({mode})")
        totals = aggregate(periods, mode)
        if (
            totals["units"] != expected["units"]
            or [totals["fills"][k]["original"] for k in RULES] != expected["fills"]
        ):
            raise ValueError(f"recorded total drift ({mode})")


def replay():
    data = gzip.decompress((SOURCE / "windows.json.gz").read_bytes())
    if hashlib.sha256(data).hexdigest() != INPUT_SHA256:
        raise ValueError("unexpected uncompressed window digest")
    periods = [review(w) for w in json.loads(data)["windows"]]
    # Reference scores are read only after all decisions and scoring are complete.
    check_reference(
        periods, json.loads((SOURCE / "results.json").read_bytes())["details"]
    )
    return {
        "uncompressed_sha256": INPUT_SHA256,
        "bounds": "Tie recipients may vary independently by review and rule.",
        "reviews": len(periods),
        "rows": sum(p["rows"] for p in periods),
        "excess_sales": sum(p["excess_sales"] for p in periods),
        "fixed": aggregate(periods, "fixed"),
        "capped": aggregate(periods, "capped"),
        "by_review": periods,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = cli.parse_args()
    out = replay()
    path = HERE / "results.json"
    raw = (json.dumps(out, indent=2, allow_nan=False) + "\n").encode()
    if args.write:
        path.write_bytes(raw)
    elif path.read_bytes() != raw:
        raise SystemExit("tie sensitivity results differ from the recorded replay")
    for name in ("fixed", "capped"):
        print(
            name,
            out[name]["units"],
            "units, differences from sales:",
            out[name]["minus_sales"],
        )


if __name__ == "__main__":
    main()
