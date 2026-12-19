# Evaluation design

A planner reviews products every two weeks. Recorded positive UK sales supply the demand proxy. The observations contain realized transactions. Stockout demand, inventory positions, supplier constraints and inventory costs are unavailable. All stock decisions and cost weights below belong to the replay.

1. Use every complete Monday–Sunday week. Select merchandise SKUs with 4–12 positive-sales weeks during the first 24 weeks. Keep these SKUs for all subsequent comparisons, including products that later stop selling.
2. At each origin estimate the distribution of two-week sales from all adjacent two-week windows ending before that origin. Compare a zero target, a short trailing mean, an item-specific empirical quantile and a mixture with other products' scale-normalized demand. The item is excluded from its peer pool. Select the smallest integer sufficient to reach the target cumulative probability.
3. Use the next six non-overlapping periods for weight selection. Select peer weights separately at 80% and 95% using the grid 0, 25, 50, 75 and 100 percent. Prefer the lower weight on ties. Evaluate on all remaining complete two-week periods. New observations may update distributions only once their weeks have passed. Pair every method on the same SKU and period.
4. Score underage and overage per unit using ratios 4:1 and 19:1. Report the two components separately and the paired comparison by period. The periods share a cohort and training history.
5. For a separate purchasing experiment, start each policy with zero stock at the first evaluation origin. Replenishment arrives immediately. Fill recorded sales up to available stock, carry surplus forward, and record unfilled units as lost. Charge one cost unit for each unit carried at period end and the stated penalty for each unit short. Cap purchases per period at the floor of mean aggregate two-week sales over the initial 24 weeks (total cohort units divided by 12). This cap remains fixed.
6. Use item-only targets for all purchasing policies. Compare unconstrained top-up, proportional allocation by requested top-up (largest remainders, SKU breaks ties), and highest expected marginal shortage cost saved per unit. Limit both capped rules to identical available units and per-item top-ups at their respective stock levels. Solve a one-period planning objective at every review. Compare simulated multi-period costs on later observed sales. Unit capacity is a deliberate simplification of physical procurement.

The source snapshot, all evaluated periods, negative results and simple baselines are retained.

## Follow-up sensitivity checks

After inspecting the source calendar, remove the two historical windows touching the all-source empty week of 27 December 2010, keep the original cohort and test dates, and repeat all weight selection on calibration periods. A separate purchasing sensitivity scales the primary cap to 50%, 75%, 125%, 150% and 200%, rounded down to whole units. All original settings and results remain in the primary comparison.

## Operational comparison added in the portfolio review

Apply the existing trailing-four-week mean to the purchasing experiment as a practical baseline. Use proportional allocation, identical opening conditions and the same six purchase allowances. This follow-up tests whether a simple rule that tracks recent demand is competitive after inventory carries forward. No rule parameters are refit using the evaluation weeks. For context, compute the maximum cumulative excess of recorded demand over purchasing capacity at any date. Every feasible policy must leave at least that many units of sales unfilled. When demand exceeds the cap in every period, a planner with perfect foresight can attain that bound with zero holding cost by purchasing exactly the right products each period.

## What happens when a purchase takes weeks to arrive?

Fix this comparison before scoring. A buyer reviews stock every two weeks and orders against a unit cap. Lead times of zero, two and four weeks are scenarios; invoices provide actual recorded sales and dates. Evaluate 50%, 100% and 150% of the original unit allowance at shortage penalties of 4 and 19. For each combination compare four plans:

* Recent sales projected across the review interval plus lead time, allocated proportionally.
* Historical two-week quantiles, allocated proportionally while tracking orders in transit.
* Historical quantiles over the review interval plus lead time, allocated proportionally.
* The same lead-adjusted quantiles with empirical marginal allocation.

All rules track the position in each SKU (available stock plus outstanding purchases). Receipts arrive before that period's demand. For each lead/cap combination, start empty at week 24 and use the same recent-sales plan for six warm-up reviews, including its in-transit orders. Fork each rule from precisely this state at week 36. Measure only the final eight periods and report purchased units, receipts, fill, ending stock, terminal pipeline and cumulative shortage-plus-holding cost. Period-end holding is charged on on-hand units. The final purchase can arrive beyond observation and its quantity is disclosed. Compare within the same lead, allowance and penalty. No tuning on the evaluation weeks.

The simulation uses a shipment pipeline and an explicit within-period sequence. Stockpyl's periodic-review tutorial gives a related treatment of timing and distinguishes information available before a purchase from receipts and fulfilment. Here, previously due shipments enter available stock first, new purchases are placed before the review period's sales are visible, and only zero-delay purchases arrive the same day. [Stockpyl simulation reference](https://stockpyl.readthedocs.io/en/latest/tutorial/tutorial_sim.html)

## Sensitivity to ties in recorded-stock allocations

This follow-up revisits the [40-store study](product/validation/extension/README.md) using its original 11 review dates and 12,475 eligible store–item windows. Each review starts from recorded stock and assumes immediate receipt. Its outcome is the number of recorded sales above opening stock that the order could cover in the next 14 days.

Freeze the original fixed quantity and the separate quantity capped by recent-sales need. For each quantity, apply proportional largest-remainder allocation to recent sales, a rounded historical floor and a fractional floor. Preserve the published store and item order for the reference result. Compute the minimum and maximum coverage achievable by varying only the recipients tied for the last units. The model fixes all six plans before revealing later sales. Each review resets, so its extremes can be added across dates.

For comparisons with recent sales, allow independent tie orders by rule and review. This produces exact bounds under that convention and conservative bounds when the same priority order must apply to every rule. The intervals describe allocation choices on these records. They do not measure sampling uncertainty. [Derivation and reproduction](tools/tie_sensitivity/README.md) · [Results by review](tools/tie_sensitivity/results.json)
