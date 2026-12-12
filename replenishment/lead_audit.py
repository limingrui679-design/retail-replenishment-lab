"""Reconstruct every period using an order calendar, direct windows and independent allocators."""

from collections import Counter
from datetime import timedelta
from functools import cache
from itertools import product
from math import ceil

from .stock_audit import read_keyed, reference_orders
from .verify import ROOT, read_panel, require


def verify():
    first, weeks, items = read_panel(ROOT / "data")
    base = sum(sum(x[:24]) for x in items.values()) // 12
    keys = ("lead_weeks", "cap_percent", "penalty", "rule")
    totals = read_keyed(ROOT / "results/lead-summary.csv", keys)
    paths = read_keyed(ROOT / "results/lead-periods.csv", (*keys, "date"))

    @cache
    def sample(origin, length):
        return {
            s: sorted(sum(x[end - length : end]) for end in range(length, origin + 1))
            for s, x in items.items()
        }

    for lead, cap_pct, penalty, rule in product(
        (0, 2, 4),
        (50, 100, 150),
        (4, 19),
        ("recent", "two_week", "protected", "marginal"),
    ):
        cap = base * cap_pct // 100
        key = tuple(map(str, (lead, cap_pct, penalty, rule)))
        inventory = Counter()
        calendar = {}
        sums = Counter()
        for i in range(24, weeks - 1, 2):
            effective = "recent" if i < 36 else rule
            opening = inventory.total()
            due = calendar.pop(i, {})
            inventory.update(due)
            pos = inventory.copy()
            for orders in calendar.values():
                pos.update(orders)
            width = 2 if effective == "two_week" else lead + 2
            if effective == "recent":
                target = {
                    s: (sum(x[i - 4 : i]) * width + 2) // 4 for s, x in items.items()
                }
                hist = None
            else:
                hist = sample(i, width)
                target = {
                    s: v[ceil(len(v) * penalty / (penalty + 1)) - 1]
                    for s, v in hist.items()
                }
            order = reference_orders(effective, cap, target, pos, hist)
            if lead:
                calendar[i + lead] = order
            else:
                due = order
                inventory.update(due)
            demand = lost = 0
            for s, x in items.items():
                quantity = x[i] + x[i + 1]
                lost += max(0, quantity - inventory[s])
                inventory[s] = max(0, inventory[s] - quantity)
                demand += quantity
            if i < 36:
                continue
            pending = sum(sum(o.values()) for o in calendar.values())
            bought, received, end = (
                sum(order.values()),
                sum(due.values()),
                inventory.total(),
            )
            date = (first + timedelta(weeks=i)).isoformat()
            fields = {
                "purchased": bought,
                "received": received,
                "filled": demand - lost,
                "lost": lost,
                "cost": end + penalty * lost,
                "demand": demand,
            }
            check_fields(
                paths.pop((*key, date)),
                dict(
                    **fields,
                    opening=opening,
                    ending=end,
                    pipeline=pending,
                    unit_cap=cap,
                ),
            )
            sums.update(fields)
            if i == 36:
                sums.update(
                    opening=opening, opening_pipeline=pending - bought + received
                )
        check_fields(
            totals.pop(key), dict(**sums, ending=end, pipeline=pending, unit_cap=cap)
        )
    require(not paths and not totals, "unknown inventory scenario")
    print(
        "Independent buyer reconstructed all 576 reviews from the weekly observations."
    )


def check_fields(row, expected):
    require(
        all(int(row[k]) == v for k, v in expected.items()),
        f"period reconciliation {row}",
    )


if __name__ == "__main__":
    verify()
