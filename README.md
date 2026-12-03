# Retail Replenishment Lab

**When several products compete for the same replenishment budget, where should the next unit go?** This project replays eight two-week purchasing decisions for 1,084 intermittent-selling products from a UK online retailer. It compares stock forecasts first, then gives competing allocation rules the same purchase allowance and lets unsold stock carry forward.

At the historical purchasing cap, both rules bought **98,016 units**. When a shortage cost 19 times as much as a unit held, marginal allocation filled **92,182 units** of recorded sales against **79,406** under proportional allocation. Simulated cost fell **7.55%**. At a 4:1 penalty, that advantage shrank to **0.58%** and reversed under two looser caps. [Inventory results](results/stock-summary.csv) · [Capacity sensitivity](results/capacity-sensitivity.csv)

![Change in simulated inventory cost against the proportional allocation at six purchasing caps](results/capacity.png)

## Choosing a stock target

The first 24 weeks identify products that sold in 4–12 separate weeks. Six subsequent two-week periods tune the share of information borrowed from other products. The last eight periods contain **288,580 units of recorded sales** and **8,672 product-periods**. Each method sees only sales recorded before the purchase date.

| Two-week target | Loss at 4:1 | Loss at 19:1 |
| --- | ---: | ---: |
| Order zero | 1,154,320 | 5,483,020 |
| Recent four-week mean, scaled to two weeks | **553,029** | 2,330,829 |
| Product's historical quantile | 772,497 | **1,881,616** |
| Quantile with information borrowed from other products | 764,393 | 1,889,629 |

Loss charges a penalty for each unit short and one for each excess unit. For the pooled estimate, a peer's two-week sales are rescaled to the focal product's historical volume. The focal product is excluded from its own peer pool. A sorted cumulative distribution and exact integer comparisons return an order quantity without enumerating every product pair. [Method](replenishment/backtest.py) · [Calibration](results/calibration.csv) · [Held-out comparisons](results/summary.csv)

One entire week in the source has no transactions. Omitting historical two-week examples that touch it changes the selected peer weight from 25% to zero at the 4:1 penalty. At 19:1 the selected weight stays at 50%. The winning method in each column stays the same. [Source audit](data/README.md) · [Missing-week sensitivity](results/gap-sensitivity.csv) · [Leave-one-period-out comparisons](results/paired-origins.csv)

## Allocating the purchase allowance

Both capped rules use the same product-level quantiles. Proportional allocation scales each requested top-up by the available allowance. Marginal allocation compares the expected value of one more unit for each product. For a product that would have stock `s`, buying one unit saves the shortage penalty when demand exceeds `s` and costs one unit of holding otherwise. As stock rises, this expected gain falls. A priority queue allocates units in batches up to the next historical demand breakpoint. At each purchase date an exchange check verifies that moving one unit between products cannot improve the empirical one-period objective.

The primary allowance of **12,252 units per period** is the cohort's mean two-week sales during the initial 24 weeks, rounded down. Simulated inventory starts at zero, orders arrive immediately, unfilled demand is lost, and surplus carries forward. Both capped policies exhaust the allowance in all eight primary periods. With a sufficiently loose cap they can buy different totals because their earlier purchases leave them with different stock.

| Shortage to holding penalty | Proportional cost | Marginal cost | Extra units filled by marginal rule |
| --- | ---: | ---: | ---: |
| 4:1 | 846,733 | 841,808 | 400 |
| 19:1 | 4,097,288 | 3,787,778 | 12,776 |

Follow one product through the [SKU stock ledger](results/stock-ledger.csv.gz), or inspect the [period totals](results/stock-path.csv). The UCI invoices measure recorded sales. Supplier lead times, stock on hand, and costs are assumptions of the replay. Cost units express the specified trade-off and have no currency denomination.

## Reproduce

With Python 3.12 and Make, the full check runs offline using the standard library.

```sh
make verify PYTHON=python3
```

This checks the frozen data, recomputes every forecast and inventory result, and independently verifies the 69,376 method-by-target predictions. The allocation tests compare the priority queue against exhaustive integer search on 200 small cases. The [evaluation design](PROTOCOL.md) gives the split and denominators. The [data guide](data/README.md) explains how to reconstruct the weekly panel from the original workbook. To redraw the optional figure, install Matplotlib and run `python tools/plot_capacity.py`.

Code is available under the [MIT License](LICENSE). The weekly data are adapted from Daqing Chen's *Online Retail*, distributed under CC BY 4.0. [Dataset and attribution](data/README.md)
