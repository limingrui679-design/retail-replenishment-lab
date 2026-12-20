"""At each review, repeat the cap with the strongest record before a reporting gap."""

import argparse
import csv
import gzip
import io
import json

from tools.store_quotas.audit import HERE, MODES, SOURCE
from tools.store_quotas.edits import CAPS, records


def choose(past, field):
    """Choose one chain-wide edit cap. Prefer fewer moves, then the tighter cap."""
    if field not in ("gain", "lower"):
        raise ValueError("unknown selection criterion")
    return max(
        CAPS,
        key=lambda cap: (
            sum(r[cap][field] for r in past),
            -sum(r[cap]["moves"] for r in past),
        ),
    )


def sequence(windows):
    ledger = {mode: [] for mode in MODES}
    for window in windows:
        # Issue before scoring. The most recent review is still being reconciled.
        policies = {
            mode: {
                "past": choose(h[:-1], "gain"),
                "past_lower": choose(h[:-1], "lower"),
                "no_edits": 0,
                "one": 1,
                "full": None,
            }
            for mode, h in ledger.items()
        }
        outcomes = {
            mode: {cap: {"moves": 0, "gain": 0, "lower": 0, "upper": 0} for cap in CAPS}
            for mode in MODES
        }
        for mode, cap, _, _, moves, gain, lo, hi in records(window):
            d = outcomes[mode][cap]
            for k, v in zip(d, (moves, gain, lo, hi), strict=True):
                d[k] += v
        for mode, h in ledger.items():
            for rule, cap in policies[mode].items():
                yield {
                    "review": window["start"],
                    "mode": mode,
                    "rule": rule,
                    "reviews_seen": max(0, len(h) - 1),
                    "cap": cap if cap is not None else "all",
                    **outcomes[mode][cap],
                }
            h.append(outcomes[mode])


def replay():
    windows = json.loads(gzip.decompress((SOURCE / "windows.json.gz").read_bytes()))[
        "windows"
    ]
    starts = [w["start"] for w in windows]
    if len(starts) != 11 or sorted(set(starts)) != starts:
        raise ValueError("expected eleven chronological orders")
    results = list(sequence(windows))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=results[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(results)
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    out = HERE / "history.csv"
    result = replay()
    if parser.parse_args().write:
        out.write_text(result)
    if out.read_text() != result:
        raise ValueError("rolling comparison changed")
    print("Rebuilt 11 dated decisions for five rules and two purchase modes.")
