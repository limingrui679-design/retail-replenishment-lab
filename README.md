# Retail Replenishment Lab

**[Live Demo · Purchase desk](https://retail-replenishment.limingrui2.chatgpt.site/#buy)**  ·  [Source](product/public/)  ·  [Architecture & walkthrough](product/README.md)  ·  [Test runs](https://github.com/limingrui679-design/retail-replenishment-lab/actions/workflows/product.yml)

Build a purchase order under a fixed unit cap. Follow receipts, stockouts and unfilled demand into the cost ledger.

[Compare one edit with a full rewrite](https://retail-replenishment.limingrui2.chatgpt.site/?view=orders#buy). Under a purchase ceiling, one unit switch per store and review covered seven more units of recorded sales. Full changes covered seven fewer.

[Try the companion delivery study](https://retail-replenishment.limingrui2.chatgpt.site/?view=allowance#deliver). An Olist replay compares the time added to customer promises with the number of historically late orders covered. This delivery example uses separate data from the store ledger.

<details>
<summary>Preview on desktop and mobile</summary>

[![Retail Replenishment Lab · Purchase desk on desktop](product/screens/desktop.png)](https://retail-replenishment.limingrui2.chatgpt.site/#buy)

[Mobile view](product/screens/mobile.png) · [Reproduce these results](product/README.md#verification)

</details>

When purchase capacity is tight and stock takes two weeks to arrive, which items should the buyer replenish? This lab replays recorded UK sales for **1,084 intermittently selling products** and follows each buying rule's stock on hand and in transit. [Open the interactive purchase planner →](https://limingrui679-design.github.io/retail-replenishment-lab/)

[![Filled units under the primary two-week lead-time scenario. Recent sales 101,078, marginal allocation 96,985, two-week quantile 90,068 and lead-adjusted quantile 86,478.](results/lead-allocation.png)](https://limingrui679-design.github.io/retail-replenishment-lab/)

## How sensitive is the result to the product screen?

Across 30,193 store–item pairs, the fractional floor covered 49 extra units of observed sales under a fixed order quantity. With a purchase ceiling it covered four fewer. [Inspect the full screen, the 27,904 sparse pairs and every marginal tie](tools/cohort_transfer/).

## How far should a store revise its order?

Hold store quotas fixed under a purchase ceiling. Switching at most one unit per store and review covered seven more units than the local recent-sales order. Switching the full mix covered seven fewer. A rule using only past reviews gained four. [Compare nine edit limits, tie bounds and dated decisions](tools/store_quotas/).

## Which purchasing decision matters?

At a two-week supplier lead time, a **12,252-unit allowance** per review and a **19:1** shortage penalty, every rule purchased 98,016 units. Changing the rationing of the same lead-adjusted quantile targets from proportional to marginal allocation filled **10,507 additional units**. A recent-sales target with proportional allocation filled another **4,093**. Expanding the quantile horizon alone lowered fulfilment by 3,590 units relative to the fixed two-week quantile. [All 72 scenarios](results/lead-summary.csv) · [Review-level order ledger](results/lead-periods.csv)

| Compare | What varies | Evidence |
| --- | --- | --- |
| Supplier timing | Immediate, two-week or four-week arrival. Matched starting stock and pending orders across policies within each scenario. | [Purchase planner](https://limingrui679-design.github.io/retail-replenishment-lab/) |
| Allocation under scarcity | Global marginal value versus proportional rationing across six purchasing allowances with immediate supply. | [Original capacity experiment](INVENTORY.md#allocating-the-purchase-allowance) |
| Forecast quality | Historical and pooled quantiles, recent four-week sales and zero orders. Six calibration periods precede eight evaluation periods. | [Forecast comparisons](INVENTORY.md#choosing-a-stock-target) |

## Would you put the winning rule into service?

In the 18 held-out handovers, early selection improved on recent sales twice, tied it fourteen times and lost twice. With immediate receipts, a 150% allowance and 19:1 shortage cost, it selected marginal allocation and incurred 63,318 more cost units over the final four reviews. [Inspect the comparison](https://limingrui679-design.github.io/retail-replenishment-lab/#decision-audit) · [Reproduce](replenishment/policy_transfer.py)

## Can a tie change which rule wins?

In a replay of 11 reviews across 40 stores at a second retailer, we used the historical weekly average as a demand floor for weeks ending with zero stock. Keeping that average unrounded covered **13–15 more units** of recorded sales than the recent-sales rule when the buyer ordered a fixed quantity. Capping orders at recent-sales need reversed the result to **1–18 fewer units**. The direction held for every way of awarding the last units to tied items.

[See the exact bounds and a worked example](tools/tie_sensitivity/README.md) · [Review-level results](tools/tie_sensitivity/results.json)

## Follow a purchase

Every two weeks, due shipments enter stock. The buyer sees recorded sales through the previous week and computes each SKU's target, subtracting on-hand and in-transit units. Orders compete for one shared allowance. The replay then reveals sales, fulfils what it can and carries remaining stock into the next review. The eight evaluated reviews follow six common warm-up reviews. The allowance comes from the first 24 weeks of sales.

The source supplies invoice dates, products and quantities. Supplier lead times, starting inventory, purchase constraints and costs are model assumptions. The measured outcomes are simulated fulfilment of recorded sales and costs in penalty units. [Evaluation protocol](PROTOCOL.md) · [UCI data and CC BY 4.0 attribution](data/README.md)

## Reproduce

```sh
make verify PYTHON=python3
```

Python 3.12 and Make run the experiments offline. An independent implementation uses a dated order calendar, direct historical windows, exact proportional quotas and a global sort of marginal units to verify all **576 lead-time reviews**. The original audits check **69,376 forecast records** and **69,376 SKU-level purchasing decisions**. [Independent replay](replenishment/lead_audit.py) · [Source reconstruction](data/README.md) · [Code licence](LICENSE)
