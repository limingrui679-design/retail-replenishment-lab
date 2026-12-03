# Weekly sales data

Daqing Chen's *Online Retail* dataset covers invoices from one UK-based online retailer between 1 December 2010 and 9 December 2011. Many customers were wholesalers. The dataset is distributed under CC BY 4.0. This repository adapts the invoice lines into weekly UK stock-code totals. The University of California, Irvine hosts the original archive. [UCI catalogue](https://archive.ics.uci.edu/dataset/352/online+retail) · [Dataset DOI](https://doi.org/10.24432/C5BW33) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [UCI download](https://archive.ics.uci.edu/static/public/352/online+retail.zip)

## Unit of observation

Each row in `weekly.csv.gz` contains an ISO Monday date, a normalized stock code and gross units across qualifying invoice lines. We keep original line multiplicities and include orders from customers with missing customer IDs. An SKU-week absent from the file has zero *recorded qualifying sales*. The source supplies invoice transactions and provides no stock-on-hand, lost-sale, order lead-time or purchase-cost observations. A positive sale followed by a cancellation still contributes its positive quantity. This distinction matters for interpreting a simulated service target.

There are 52 calendar weeks from Monday 6 December 2010 through Sunday 4 December 2011. UCI recorded no transactions anywhere in the week beginning **27 December 2010**. The calendar keeps this week in its original position. The data do not identify why it is empty.

## Selection

A line is allocated to its first applicable exclusion below. “Country” is the customer's country in the source. We trim and uppercase invoice and stock codes. The stock code rule includes a conventional optional letter suffix and omits codes for entries such as postage and manual adjustments.

| Disposition | Source lines |
| --- | ---: |
| Customer outside the UK | 46,431 |
| Cancellation invoice (C prefix) | 7,856 |
| Other invoice outside the six-digit sales convention | 3 |
| Stock code outside the five-digit, optional single-letter format | 1,501 |
| Nonpositive or missing quantity | 1,322 |
| Nonpositive or missing unit price | 1,146 |
| Qualifying sale in a partial boundary week | 25,703 |
| Included | 457,947 |
| **All source lines** | **541,909** |

The **457,947** included lines aggregate to **4,347,361 units** in **93,528** nonzero SKU-weeks across **3,769** stock codes. The archived run was also checked using the Calamine workbook reader and a separate pandas group-by. The decompressed CSV agrees byte for byte.

## Reproduce

Run these commands from the repository root. The standard-library check verifies the decompressed file digest, row ordering, key uniqueness, positive units, week range, empty weeks and count totals.

```sh
python -m replenishment.prepare
```

Source reconstruction additionally uses openpyxl. The command below fetches the archive into a local cache, verifies its SHA-256, reconstructs every SKU-week and compares the panel and manifest to the release.

```sh
python -m pip install 'openpyxl>=3.1,<4'
python -m replenishment.prepare --fetch
```

Use `--raw /path/to/online-retail.zip` for a previously downloaded archive. To write a separate copy, append `--write --data-dir /path/to/rebuild`. The full workbook stays outside the published panel. [Source archive and workbook hashes, calendar and row accounting](source.json)
