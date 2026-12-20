"""Change the frequency screen, keeping the stock logic, caps and tie rules frozen."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from tools.tie_sensitivity.audit import aggregate, review

HERE = Path(__file__).resolve().parent
BANDS = {
    "one": (1, 1),
    "two": (2, 2),
    "three": (3, 3),
    "sparse": (1, 3),
    "original": (4, 12),
    "full": (1, 24),
}


def slice_window(window, low, high):
    rows = [r for r in window["items"] if low <= r[10] <= high]
    if len(rows) != len({r[1] for r in rows}):
        raise ValueError("duplicate item in store")
    if any(len(r) != 11 or not (0 <= r[7] <= 15) or min(r[2:]) < 0 for r in rows):
        raise ValueError("invalid sales or stock")
    return {"start": window["start"], "items": rows}


def analyze(data):
    counts = data["pairs_by_active_weeks"]
    if sum(counts.values()) != 30193 or len(data["windows"]) != 11:
        raise ValueError("panel mismatch")
    result = {}
    for name, (low, high) in BANDS.items():
        pairs = sum(n for k, n in counts.items() if low <= int(k) <= high)
        periods = [review(slice_window(w, low, high)) for w in data["windows"]]
        entry = {
            "pairs": pairs,
            "possible_windows": pairs * len(periods),
            "window_count": sum(r["rows"] for r in periods),
            "excess_sales": sum(r["excess_sales"] for r in periods),
        }
        for mode in ("fixed", "capped"):
            s = aggregate(periods, mode)
            seq = [p[mode]["minus_sales"]["fractional"]["original"] for p in periods]
            s["review_gains"] = seq
            s["excluding_one_review"] = [sum(seq) - max(seq), sum(seq) - min(seq)]
            entry[mode] = s
        result[name] = entry
    ref = json.loads((HERE.parent / "tie_sensitivity/results.json").read_text())
    for mode in ("fixed", "capped"):
        for metric in ("fills", "units", "minus_sales"):
            if result["original"][mode][metric] != ref[mode][metric]:
                raise ValueError("original panel no longer agrees")
    for metric in ("window_count", "pairs", "excess_sales"):
        if result["sparse"][metric] != sum(
            result[k][metric] for k in ("one", "two", "three")
        ):
            raise ValueError("partition mismatch")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    raw = gzip.decompress((HERE / "windows.json.gz").read_bytes())
    result = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "bands": analyze(json.loads(raw)),
    }
    out = HERE / "results.json"
    if p.parse_args().write:
        out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    if json.loads(out.read_text()) != result:
        raise ValueError("replay mismatch")
    print(
        "Verified the full panel, four sparse-cohort replays and the original controls."
    )
