#!/usr/bin/env python3
"""Offline supplier CSV validator (Speedbot weekly-mission practice policy).

Reads a supplier CSV and emits one decision per data row, in input order:
draft or hold, a reason code for holds, and a draft group id for drafts.

Policy (fictional practice rules, scoped per case):
  * Required columns: product_key, title, sku, color, unit_price.
    Optional: case_id (default one batch "BATCH"), row_id (default 1-based
    numbering of data rows). Present-but-blank ids are invalid rows.
  * Normalization: surrounding/internal whitespace collapsed, Unicode
    casefolded. Grouping is by (case, product_key) only -- never by title.
  * R1_MISSING_FIELD: any required value blank after trimming, or unit_price
    not a finite decimal. Such rows never join conflict checks and never
    block unrelated rows.
  * R2_SKU_REUSED: one normalized SKU appears under more than one product
    key within a case -> every implicated row held.
  * R3_VARIANT_COLLISION: one product key + normalized colour carries more
    than one distinct SKU -> every implicated row held.
  * R4_PRICE_CONFLICT: one (product key, colour, SKU) variant has more than
    one distinct numeric price -> every implicated row held. Prices compare
    numerically (4 and 4.00 are equal).
  * Precedence when several apply: R1 > R2 > R3 > R4.
  * Unrelated rows of the same case/product stay draftable: holds are local
    to the implicated rows.
  * Malformed CSV, duplicate headers, missing required headers, or duplicate
    (case, row) identities are structural errors: exit 2, message on stderr.
    A reviewed file exits 0 even when rows are held.

Usage: python review_catalog.py input.csv > reviewed.csv
Stdlib only. Input: comma-separated UTF-8, optional BOM.
"""
import csv
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation

REQUIRED = ("product_key", "title", "sku", "color", "unit_price")
OUTPUT = ("case_id", "row_id", "product_key", "decision", "reason_code", "draft_group_id")


def norm(text):
    return " ".join(text.split()).casefold()


def parse_price(text):
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def load_rows(stream):
    reader = csv.DictReader(stream, strict=True)
    headers = reader.fieldnames or []
    if len(headers) != len(set(headers)):
        raise ValueError("duplicate header names")
    missing = [c for c in REQUIRED if c not in headers]
    if missing:
        raise ValueError("missing required columns: " + ",".join(missing))
    rows, seen = [], set()
    for n, raw in enumerate(reader, 1):
        if None in raw or None in raw.values():
            raise ValueError(f"data row {n}: wrong number of fields")
        case = (raw.get("case_id") or "BATCH").strip()
        row_id = raw.get("row_id", str(n)).strip()
        key = (norm(case), norm(row_id))
        if all(key):
            if key in seen:
                raise ValueError(f"data row {n}: duplicate case/row identity")
            seen.add(key)
        vals = {c: norm(raw[c]) for c in REQUIRED}
        price = parse_price(raw["unit_price"])
        bad = (not all(key)) or (not all(vals.values())) or price is None
        rows.append({
            "case_label": case, "row_id": row_id, "product_label": raw["product_key"].strip(),
            "case": key[0], "product": vals["product_key"], "sku": vals["sku"],
            "color": vals["color"], "price": price, "bad": bad,
        })
    return rows


def assign_group_ids(display):
    """Readable G-<case>-<product> ids; suffix '~N' when two scopes would
    render the same display string (e.g. case 'A' product 'B-C' vs case
    'A-B' product 'C')."""
    taken = set()
    out = {}
    for scope, label in display.items():
        gid, suffix = label, 2
        while gid in taken:
            gid = f"{label}~{suffix}"
            suffix += 1
        out[scope] = gid
        taken.add(gid)
    return out


def review(rows):
    by_sku, by_color, by_variant, display = defaultdict(set), defaultdict(set), defaultdict(set), {}
    for r in rows:
        if r["bad"]:
            continue
        by_sku[(r["case"], r["sku"])].add(r["product"])
        by_color[(r["case"], r["product"], r["color"])].add(r["sku"])
        by_variant[(r["case"], r["product"], r["color"], r["sku"])].add(r["price"])
        display.setdefault((r["case"], r["product"]), f"G-{r['case_label']}-{r['product_label']}")
    groups = assign_group_ids(display)
    for r in rows:
        if r["bad"]:
            reason = "R1_MISSING_FIELD"
        elif len(by_sku[(r["case"], r["sku"])]) > 1:
            reason = "R2_SKU_REUSED"
        elif len(by_color[(r["case"], r["product"], r["color"])]) > 1:
            reason = "R3_VARIANT_COLLISION"
        elif len(by_variant[(r["case"], r["product"], r["color"], r["sku"])]) > 1:
            reason = "R4_PRICE_CONFLICT"
        else:
            reason = ""
        yield (r["case_label"], r["row_id"], r["product_label"],
               "hold" if reason else "draft", reason,
               "" if reason else groups[(r["case"], r["product"])])


def main(argv):
    if len(argv) != 2:
        print("usage: python review_catalog.py input.csv", file=sys.stderr)
        return 2
    try:
        with open(argv[1], encoding="utf-8-sig", newline="") as fh:
            rows = load_rows(fh)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"review_catalog: {exc}", file=sys.stderr)
        return 2
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(OUTPUT)
    out.writerows(review(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
