# How many changes should a store make to a purchase order?

**The first edit and the full rewrite can point in opposite directions.** Under a purchase ceiling, allowing one unit to change items per store and review covered seven more units of recorded sales than a local recent-sales order. Applying the entire proposed mix covered seven fewer. Across the 40 stores, the one-edit result came from seven gains and 33 ties.

| Maximum units switched per store and review | Fixed purchase · units moved | Extra sales covered | Ceiling · units moved | Extra sales covered |
| --- | ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | 0 | 0 |
| 1 | 391 | +8 [6, 10] | 269 | +7 [4, 7] |
| 4 | 1,334 | +11 [10, 14] | 804 | +3 [2, 4] |
| 8 | 2,266 | +15 [14, 18] | 1,192 | −5 [−6, −2] |
| Full change | 6,971 | +45 | 1,553 | −7 |

Brackets give exact ranges under ties in edit priority, conditional on the starting and ending orders. Each edit assigns one unit of a proposed purchase to another item in the same store. These comparisons use observed sales above opening inventory, with an immediate replenishment and a reset to observed stock at each review. They do not identify unmet demand or realised incremental sales.

[All 18 comparisons](moves.csv) · [Dated choices](history.csv) · [880 store records](ledger.csv) · [Decomposition and sensitivity](results.json)

## Separating the product mix from store quotas

Start with the [full screen](../cohort_transfer/) of 132,472 eligible store–item windows, 11 reviews and 563 units of recorded sales above opening stock. Fix each store's quota at its share of the published recent-sales order. Reapply largest remainders within each store as a rounding control. Change only the item weights to the fractional historical floor on weeks with zero closing stock. Finally let the chain pool its order again.

| Scenario | Original sales | Reallocated locally, same signal | Local floor | Pooled floor |
| --- | ---: | ---: | ---: | ---: |
| Fixed · 22,688 units | 272 | 272 | 317 | 321 |
| Ceiling · 9,154 units | 261 | 261 | 254 | 257 |

With fixed purchasing, 45 of the 49 extra units are present with store quotas held constant. Moving to the pooled floor shifts 2,038 units of ordering capacity between stores and adds four covered units. With a ceiling the corresponding changes are −7 locally, then +3 when pooling. These are sequential contrasts, so the final step also includes fresh rounding.

With independent tie choices for the two local orders, the full within-store difference ranges from +32 to +59 under fixed purchasing and −17 to −2 under the ceiling. This wider check varies the endpoints themselves. Dropping any one store from the published scoring gives +40 to +45 and −8 to −3, respectively.

## How to make a limited number of changes

Let the local quota be Q, the fractional weights be w and their sum be W. The ideal order for item i is Qwᵢ/W. Start at the recent-sales integer order and move toward its largest-remainder floor counterpart. For each allowed number of replacements, minimise the sum of squared deviations from the ideal mix.

Rank every removable unit by its excess over target and every incoming unit by its shortfall. Each successive removal or addition for an item has a smaller marginal benefit. The two lists use disjoint items, so taking the first b entries of both minimises loss for b moves along the path. Integer arithmetic preserves ties. The code checks that the objective never increases. Sales outcomes only score a path after it is fixed. The small-order test enumerates all four-item orders with one to four units and 80 nonzero weight vectors, checking both the optimal objective and the exact conditional tie bounds.

## Choosing from earlier reviews

The sweep is exploratory. A separate replay chooses the cap with the highest cumulative gain on earlier reviews, skipping the most recent review to allow for reporting. Ties favour fewer moves and then smaller caps. The first two orders therefore stay unchanged. A second rule uses the lower tie bound as its score.

| Scenario | Selection by past gains | Selection by past lower bounds | One edit every time | Full change every time |
| --- | ---: | ---: | ---: | ---: |
| Fixed | +20 | +20 | +8 | +45 |
| Ceiling | +4 | +3 | +7 | −7 |

The lagged policies can miss early opportunities. Both choose the full change for all nine later fixed orders. The first two reviews alone account for 25 of the 45 units gained by always changing the full order. This is a time-ordered replay on the same retailer. An additional retailer would be needed to test the generality of the edit limit.

## Reproduce

From the repository root, `make verify PYTHON=python` runs all three comparisons and the enumeration. To rebuild the linked source panel, install pandas and NumPy and run `python -m tools.cohort_transfer.prepare --cache .cache/stock`. [Jimmy Smith, Retail Transactions and Stocks Data, v1, CC BY 4.0](https://data.mendeley.com/datasets/27x8mjm8k4/1). Only anonymous store numbers and aggregates appear in the new ledger.
