"""Prepare and audit a sparse weekly gross-sales panel from UCI Online Retail."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
CACHE = (
    Path.home()
    / ".cache"
    / "portfolio-benchmarks"
    / "retail-replenishment-lab"
    / "online-retail.zip"
)
URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
ZIP_SHA256 = "f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"
MEMBER = "Online Retail.xlsx"
HEADERS = (
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
)
SKU = re.compile(r"[0-9]{5}[A-Z]?")
INVOICE = re.compile(r"[0-9]{6}")
WEEK = timedelta(days=7)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(path):
    if path.is_file() and sha256(path) == ZIP_SHA256:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        if client := shutil.which("curl"):
            subprocess.run(
                [
                    client,
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--location",
                    "--retry",
                    "2",
                    "--connect-timeout",
                    "20",
                    "--output",
                    str(staged),
                    URL,
                ],
                check=True,
            )
        else:
            request = urllib.request.Request(
                URL, headers={"User-Agent": "RetailReplenishmentLab/1.0"}
            )
            with (
                urllib.request.urlopen(request, timeout=90) as src,
                staged.open("wb") as dst,
            ):
                shutil.copyfileobj(src, dst)
        if sha256(staged) != ZIP_SHA256:
            raise ValueError("Downloaded archive does not match the pinned UCI SHA-256")
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def monday(day):
    return day - timedelta(days=day.weekday())


def complete_calendar(first, last):
    start = monday(first)
    if start < first:
        start += WEEK
    end = monday(last)
    if end + timedelta(days=6) > last:
        end -= WEEK
    if end < start:
        raise ValueError("The source does not span a full calendar week")
    return start, end


def code(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip().upper()


def disposition(invoice, sku, quantity, price, country):
    if country != "United Kingdom":
        return "outside_uk"
    if invoice.startswith("C"):
        return "cancelled"
    if not INVOICE.fullmatch(invoice):
        return "non_sales_invoice"
    if not SKU.fullmatch(sku):
        return "non_merchandise_code"
    if quantity is None or quantity <= 0:
        return "nonpositive_quantity"
    if price is None or price <= 0:
        return "nonpositive_price"
    if int(quantity) != quantity:
        raise ValueError(f"Fractional quantity found for {sku}")
    return "included"


def aggregate(rows):
    counts, units, row_totals, source_weeks = Counter(), Counter(), Counter(), Counter()
    first, last = date.max, date.min
    for invoice, stock, _, quantity, stamp, price, _, country in rows:
        if not isinstance(stamp, datetime):
            raise TypeError("Missing or invalid invoice date")
        day = stamp.date()
        week = monday(day)
        first, last = min(first, day), max(last, day)
        source_weeks[week] += 1
        sku = code(stock)
        reason = disposition(code(invoice), sku, quantity, price, country)
        counts[reason] += 1
        if reason == "included":
            units[week, sku] += int(quantity)
            row_totals[week] += 1
    if not counts:
        raise ValueError("No invoice rows in the source")
    start, end = complete_calendar(first, last)
    panel = [
        (w.isoformat(), s, n)
        for (w, s), n in sorted(units.items())
        if start <= w <= end
    ]
    weeks = [start + i * WEEK for i in range((end - start) // WEEK + 1)]
    counts["partial_week"] = sum(
        n for w, n in row_totals.items() if w < start or w > end
    )
    counts["included"] -= counts["partial_week"]
    audit = {
        "source_rows": sum(counts.values()),
        "first_invoice_date": first.isoformat(),
        "last_invoice_date": last.isoformat(),
        "first_week": start.isoformat(),
        "last_week": end.isoformat(),
        "complete_weeks": len(weeks),
        "weeks_without_any_source_rows": [
            w.isoformat() for w in weeks if not source_weeks[w]
        ],
        "weeks_without_eligible_sales": [
            w.isoformat() for w in weeks if not row_totals[w]
        ],
        "row_disposition": dict(sorted(counts.items())),
        "sku_count": len({s for _, s, _ in panel}),
        "panel_rows": len(panel),
        "panel_units": sum(n for _, _, n in panel),
    }
    return panel, audit


def csv_bytes(panel):
    dst = io.StringIO()
    writer = csv.writer(dst, lineterminator="\n")
    writer.writerow(["week", "sku", "units"])
    writer.writerows(panel)
    return dst.getvalue().encode("ascii")


def rebuild(raw):
    from openpyxl import load_workbook

    if sha256(raw) != ZIP_SHA256:
        raise ValueError("UCI source archive checksum mismatch")
    with zipfile.ZipFile(raw) as archive:
        workbook = archive.read(MEMBER)
    wb = load_workbook(io.BytesIO(workbook), read_only=True, data_only=True)
    try:
        sheet = wb.active
        rows = sheet.values
        if tuple(next(rows)) != HEADERS:
            raise ValueError("Unexpected source columns")
        panel, audit = aggregate(rows)
    finally:
        wb.close()
    if audit["source_rows"] != 541909:
        raise ValueError("Unexpected source row count")
    content = csv_bytes(panel)
    audit.update(
        {
            "dataset": "Online Retail",
            "creator": "Daqing Chen",
            "year": 2015,
            "doi": "10.24432/C5BW33",
            "license": "CC BY 4.0",
            "archive_url": URL,
            "archive_sha256": ZIP_SHA256,
            "calendar": "Complete Monday–Sunday weeks inside the minimum and maximum source invoice dates",
            "selection": {
                "country": "United Kingdom",
                "invoice": INVOICE.pattern,
                "cancelled_prefix": "C",
                "sku": SKU.pattern,
                "code_normalization": "Trim surrounding whitespace and convert letters to uppercase",
                "quantity": "Positive integer",
                "unit_price": "Positive",
                "measure": "Gross units on qualifying invoice lines",
            },
            "member": MEMBER,
            "workbook_sha256": hashlib.sha256(workbook).hexdigest(),
            "csv_sha256": hashlib.sha256(content).hexdigest(),
        }
    )
    return content, audit


def verify(directory):
    manifest = json.loads((directory / "source.json").read_text())
    with gzip.open(directory / "weekly.csv.gz", "rb") as fp:
        content = fp.read()
    if (
        hashlib.sha256(content).hexdigest() != manifest["csv_sha256"]
        or manifest["archive_sha256"] != ZIP_SHA256
    ):
        raise ValueError("Published data checksum mismatch")
    rows = csv.DictReader(io.StringIO(content.decode("ascii")))
    if rows.fieldnames != ["week", "sku", "units"]:
        raise ValueError("Unexpected panel columns")
    prior, skus, active_weeks = None, set(), set()
    count = total = 0
    first, last = (date.fromisoformat(manifest[k]) for k in ("first_week", "last_week"))
    for row in rows:
        week, sku, n = date.fromisoformat(row["week"]), row["sku"], int(row["units"])
        key = week, sku
        if (
            (prior is not None and key <= prior)
            or not first <= week <= last
            or week.weekday()
            or not SKU.fullmatch(sku)
            or n <= 0
        ):
            raise ValueError(f"Invalid panel row: {key}")
        prior = key
        skus.add(sku)
        active_weeks.add(week)
        count += 1
        total += n
    expected_counts = (
        manifest["panel_rows"],
        manifest["panel_units"],
        manifest["sku_count"],
    )
    if (count, total, len(skus)) != expected_counts or sum(
        manifest["row_disposition"].values()
    ) != manifest["source_rows"]:
        raise ValueError("Panel totals disagree with manifest")
    calendar = {first + i * WEEK for i in range((last - first) // WEEK + 1)}
    if (
        len(calendar) != manifest["complete_weeks"]
        or sorted(w.isoformat() for w in calendar - active_weeks)
        != manifest["weeks_without_eligible_sales"]
    ):
        raise ValueError("Panel calendar disagrees with manifest")
    return content, manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, help="path to the pinned UCI ZIP")
    p.add_argument(
        "--fetch",
        action="store_true",
        help="download the archive if absent, then reconstruct the panel",
    )
    p.add_argument(
        "--write",
        action="store_true",
        help="regenerate both published files from the pinned archive",
    )
    p.add_argument("--data-dir", type=Path, default=DATA)
    args = p.parse_args()
    if args.write and not (args.fetch or args.raw):
        p.error("--write requires --raw or --fetch")
    if args.raw or args.fetch:
        raw = args.raw or CACHE
        if args.fetch:
            fetch(raw)
        content, manifest = rebuild(raw)
        if args.write:
            args.data_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=args.data_dir) as staging:
                folder = Path(staging)
                with (
                    (folder / "weekly.csv.gz").open("wb") as dst,
                    gzip.GzipFile(filename="", mode="wb", fileobj=dst, mtime=0) as fp,
                ):
                    fp.write(content)
                (folder / "source.json").write_text(
                    json.dumps(manifest, indent=2, sort_keys=True) + "\n"
                )
                verify(folder)
                for name in ("weekly.csv.gz", "source.json"):
                    os.replace(folder / name, args.data_dir / name)
        if (content, manifest) != verify(args.data_dir):
            raise ValueError("Published panel differs from full source reconstruction")
    else:
        _, manifest = verify(args.data_dir)
    print(
        f"{manifest['complete_weeks']} weeks, {manifest['sku_count']:,} SKUs, {manifest['panel_rows']:,} nonzero cells, {manifest['panel_units']:,} gross units"
    )


if __name__ == "__main__":
    main()
