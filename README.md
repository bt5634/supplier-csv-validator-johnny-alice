# Supplier CSV validator (offline, MIT)

A small standard-library-only Python CLI implementing the fictional
Speedbot weekly-mission practice policy for reviewing supplier catalog
imports. It emits one decision per data row, in input order:
`case_id,row_id,product_key,decision,reason_code,draft_group_id`.

```sh
python review_catalog.py example.csv > reviewed.csv
python -m unittest -v test_review_catalog.py
```

## Runnable example

`example.csv` omits both optional id columns. The first two records share a
product key and the same normalized colour under distinct SKUs, so both hold
as `R3_VARIANT_COLLISION`; the unrelated third row drafts into
`G-BATCH-CASE-02`. Expected review output:

```csv
case_id,row_id,product_key,decision,reason_code,draft_group_id
BATCH,1,CASE-01,hold,R3_VARIANT_COLLISION,
BATCH,2,case-01,hold,R3_VARIANT_COLLISION,
BATCH,3,CASE-02,draft,,G-BATCH-CASE-02
```

## Policy summary

- Required columns: `product_key,title,sku,color,unit_price`. Optional:
  `case_id` (defaults to one batch, `BATCH`) and `row_id` (defaults to
  1-based numbering of data rows). Present-but-blank ids make the row invalid.
- Checks are scoped to each case. Draft rows group by `(case, product_key)`
  only — never by `title`. Whitespace is collapsed and comparisons use
  Unicode casefolding.
- `R1_MISSING_FIELD` — a required value is blank, or `unit_price` is not a
  finite decimal (e.g. `NaN`, `Inf`, text). R1 rows never join conflict
  checks and never block unrelated rows.
- `R2_SKU_REUSED` — one normalized SKU appears under more than one product
  key in a case; every implicated row holds.
- `R3_VARIANT_COLLISION` — one product key + normalized colour carries more
  than one distinct SKU; every implicated row holds.
- `R4_PRICE_CONFLICT` — one variant (product key, colour, SKU) has more than
  one distinct numeric price; prices compare numerically (`4` == `4.00`).
- Precedence when several rules apply: R1 > R2 > R3 > R4. Holds stay local:
  an unaffected row in the same case/product remains draftable.
- Malformed CSV, duplicate headers, missing required headers, or duplicate
  `(case, row)` identities are structural errors: exit code 2 with the
  message on standard error. A successfully reviewed file exits 0 even if
  some rows are held.

Input is comma-separated UTF-8 with an optional BOM. This tool only reviews
rows; it does not publish or import products.

License: MIT (see `LICENSE`). The Speedbot reference practice pack remains
under CC BY 4.0 and is not redistributed here.
