# Who gets the last unit?

A store can run out of an item before recording much demand. A buyer might then use its past weekly average as a floor for that week's sales. In this replay, keeping fractions in that average helped when the buyer had to spend the full allowance. It hurt when the buyer could stop at recent-sales need. **Both results hold for every way of resolving ties at the allocation cutoff.**

## What changes when priorities change?

The 11 reviews cover 12,475 store–item windows at 40 stores. Across those windows, 175 units of recorded sales exceeded opening stock. Coverage counts how many of those units a simulated order could supply immediately. Each cell shows the result in the published order followed by the range over all tie choices.

| Total units ordered | Rule | Units covered | Difference from recent sales |
| --- | --- | ---: | ---: |
| 6,717 fixed | Recent sales | 116 [116, 117] | — |
| | Rounded floor | 118 [117, 119] | +2 [0, +3] |
| | Fractional floor | 130 [130, 131] | **+14 [+13, +15]** |
| 2,559 capped | Recent sales | 111 [111, 111] | — |
| | Rounded floor | 111 [109, 111] | 0 [−2, 0] |
| | Fractional floor | 97 [93, 110] | **−14 [−18, −1]** |

This distinction matters for the rounded floor. Under fixed purchases, its apparent two-unit advantage can disappear. Under the cap, its recorded tie can become a two-unit shortfall.

## Reconstructing the bounds

1. For every review, use only the preceding four weeks of sales and closing stock indicators, the initial 24 weeks' sales and the latest stock balance. A zero closing balance activates the historical floor for that week. Round half up for the rounded rule and retain the exact fraction for the fractional rule. Subtract opening stock from the four-week signal and truncate negative need at zero.
2. Divide the eligible items' initial sales total by 12 and round down for the fixed quantity. The cap uses the smaller of that quantity and total recent-sales need. Give each item the integer part of its proportional quota. Rank remaining claims by exact remainder. The reference gives equal remainders priority in the original store and item order.
3. Lock every award above the cutoff. At a split tie, let **t** items compete for **s** remaining units. Now reveal the following fortnight's recorded sales. If **h** of the tied items could each cover another unit, the minimum added coverage is **max(0, s − (t − h))** and the maximum is **min(s, h)**. Both are attainable by putting the useful recipients last or first.

On 16 November 2025 the capped fractional rule had already covered nine units before its last tie. Of 99 tied items, 54 could receive one unit and three could use it. Any number from zero to three of those three could win. The original priority picked one, yielding **10 covered units within a range of 9–12**.

Each review restarts at observed stock. Add the review extrema for each rule. To obtain the lowest difference from recent sales, subtract the highest sales-rule coverage from the lowest alternative coverage. Reverse the choices for the upper end. These are exact limits when each rule and review may break ties independently. A common priority list can restrict the attainable differences further. The extremes use hindsight to score the frozen possibilities. The buyer would not know which tied items will sell.

These are deterministic ranges conditional on the recorded windows. The [original paired bootstrap](../../product/validation/extension/README.md) addresses variation across review periods. Neither calculation observes customers turned away during stockouts.

## Reproduce offline

From the repository root with Python 3.12 and the standard library, run

```sh
python3 tools/tie_sensitivity/audit.py --check
python3 -m unittest discover -s tests -p 'test_tie_sensitivity.py'
```

The [audit](audit.py) checks the SHA-256 of the decompressed [windows](../../product/validation/extension/windows.json.gz), then reconciles all 66 original rule-by-budget outcomes against the [reference](../../product/validation/extension/results.json). It verifies the complete [result file](results.json) byte for byte. Use `--write` to regenerate only this study's file. The [tests](../../tests/test_tie_sensitivity.py) enumerate all six priority orders for three items, check separate and shared tie choices, and block access to outcomes until all six decisions are fixed.

**Source.** Jimmy Smith (2026), [Retail Transactions and Stocks Data, version 1](https://doi.org/10.17632/27x8mjm8k4.1), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The existing [preparation script](../../product/validation/extension/prepare.py) converts the source into anonymous review windows. This analysis adds aggregate coverage bounds using the same eligibility and order quantities.
