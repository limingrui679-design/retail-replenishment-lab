# Does the floor help products that rarely sell?

The earlier study chose merchandise with sales in four to twelve of the first 24 weeks. We extended the screen to every store–item pair with a positive sale in that starting window. **Keeping the full purchase allowance helps the fractional floor. Treating it as a ceiling changes the conclusion.** Under a ceiling, the new sparse group can land on either side of zero depending on tie order.

| Active weeks | Pairs | Eligible windows | Sales above opening stock | Fixed order gain [tie range] | Capped order gain [tie range] |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 16,500 | 75,914 | 144 | +5 [+2, +8] | 0 [0, +1] |
| 2 | 8,255 | 31,223 | 138 | +17 [+7, +32] | +1 [−1, +6] |
| 3 | 3,149 | 12,807 | 96 | +12 [+5, +15] | −3 [−3, 0] |
| 1–3 together | 27,904 | 119,944 | 378 | +33 [+16, +48] | +2 [−2, +8] |
| 4–12, original | 2,280 | 12,475 | 175 | +14 [+13, +15] | −14 [−18, −1] |
| 1–24 together | 30,193 | 132,472 | 563 | +49 [+29, +65] | −4 [−7, 0] |

Gains count additional units of recorded sales that the simulated order could cover compared with recent sales at the same purchase quantity. Each row runs its own allocation. The rows overlap, so adding gains across rows would give a different answer. The nine pairs above twelve active weeks enter the full screen only.

Across the full panel, fixed purchasing ordered 22,688 units under both rules and covered 321 versus 272 units above opening inventory. With a ceiling, each ordered 9,154 units and covered 257 versus 261. Leaving out any one review under the original tie order gives +31 to +49 with fixed purchasing and −6 to −1 when capped. Tie ranges compare all marginal choices under each rule at each review. They are deterministic bounds.

## Scope and checks

The 40-store data supply 132,472 eligible windows out of 332,123 potential ones. Each needs four nonnegative weekly closing quantities. Missing stock excludes a window. A zero at a weekly close activates the historical floor, computed without rounding until rationing. As in the [original experiment](../../product/validation/extension/), every two-week review resets to recorded stock. The allocator sees only prior information. Recorded sales can omit unserved demand, and the scenarios do not estimate actual incremental revenue.

The new extractor looks up weekly closes directly from inclusive date intervals. It reconciles the original 12,475 rows before the new comparison, then replays the original tie bounds and checks that the three sparse groups partition the combined sparse panel.

[Counts, tie bounds and review changes](results.json) · [Allocation algorithm](../tie_sensitivity/audit.py) · [Jimmy Smith, Retail Transactions and Stocks Data, v1, CC BY 4.0](https://data.mendeley.com/datasets/27x8mjm8k4/1). The derived anonymous store–item records retain weekly counts and flags. No source customer or transaction IDs are included.

```sh
python -m tools.cohort_transfer.audit
python -m unittest discover -s tests -p test_cohort_transfer.py
python -m pip install numpy pandas
python -m tools.cohort_transfer.prepare --cache .cache/stock
```

The first two commands use the standard library. The last one reads or downloads the publisher's files, verifies both source digests and compares the full table with the bundled extract.
