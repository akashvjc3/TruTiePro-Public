# Step 4C — Bounded FX, settlement and group verification (draft)

Additive module `trutiepro.verification_step4c` reuses Steps 4A and 4B and the unchanged Step 3 claim schema. It checks individual typed claims against supplied synthetic evidence, not arbitrary natural-language assertions. No hidden truth is read. No full-explanation acceptance is enabled.

## Evidence additions

The Step 4B contract remains valid. Optional top-level lists:

- `fx_rates`: objects with `id`, `source_currency`, `target_currency`, `effective_from`, `effective_to`, `rate_numerator`, `rate_denominator`. Rates are directed positive rational target minor units per source minor unit; USD/EUR only (both have two decimal minor units). Effective dates are inclusive. Exactly one rate applicable on the source transaction date is required. No automatic inverse rates or rate inference from transaction totals.
- `fx_policies`: objects with `id`, `group_id`, `rate_date_basis` (`SOURCE_DATE`), `rounding` (`HALF_UP` or `HALF_EVEN`). Group must exist. Exactly one applicable FX policy and an explicit `amount_rule: null` (no conflicting generic identity rule) are required. HALF_UP ties away from zero, HALF_EVEN ties to even. Arithmetic uses integers throughout, including negative values.
- `settlement_terms`: objects with `id`, `group_id`, `basis` (`SOURCE_INVOICE_TARGET_PAYMENTS`), `partial_allowed` (boolean). This is supplied authoritative evidence that the source row represents an invoice and the authorized target group represents payments against it. Unique terms, partial_allowed=true, one positive invoice, positive same-currency payments dated on or after invoice date, identity amount policy and no FX policy are required.

All evidence IDs remain unique within a case. Only complete declared snapshots and unique explicit authorized match groups with exact record membership and no overlapping group are eligible. Group membership is compared as a set; all rows must be within the inclusive cutoff. These declarations are assumed evidence, not authenticated externally. For new types, unavailable, conflicting or out-of-scope evidence blocks verification. Invalid input evidence is a separate input error. Supplied citations must resolve and be relevant; incorrect typed fields or an explicitly false predicate are contradictions. All unimplemented types remain unverifiable at this stage.

## Supported checks

- `FX_EXPECTED_AMOUNT_MISMATCH`: one-to-one cross-currency scope only. Recompute expected = round(source * numerator / denominator) according to declared FX policy; signed delta = target - expected; require abs(delta)>tolerance. `currency` equals target currency. Check reported rate components against supplied representation exactly. This confirms a mismatch relative to the rate evidence, not what rate a processing job actually applied.
- `PARTIAL_SETTLEMENT`: expected = invoice; paid = sum of authorized payment amounts; outstanding = expected - paid. Require 0 < paid < expected and outstanding > tolerance. Full payment and overpayment do not establish a partial settlement. Credits, refunds, zero or negative invoices, advances, mixed currency and multi-invoice settlement are outside this slice.
- `GROUP_MATCH`: verify exact declared group identity, single currency, identity amount rule, summed source/target amounts and abs(delta)<=tolerance. Supports one-to-one, one-to-many and many-to-many groups. This establishes aggregate monetary agreement, not unique allocation or absence of account, timing or other discrepancies. No group discovery by totals alone.
- `AMOUNT_MISMATCH` / `WITHIN_TOLERANCE`: extend to explicitly authorized multi-record identity groups; respectively abs(delta)>tolerance and 0<abs(delta)<=tolerance. Ordinary one-to-one cases retain Step 4A behavior. Specialized FX or settlement semantics block generic amount checks rather than silently applying identity arithmetic.
- Other supported Step 4B checks delegate unchanged. Cross-rule consistency, exhaustive case-level completeness, supported causal assertions, transformations, explicit evidence-gap classification and no-discrepancy assertions remain later development work.

## Run from project root

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
foreach ($name in @('fx','partial','one_to_many','many_to_many','group_mismatch')) {
    .\.venv\Scripts\python.exe -m trutiepro.verification_step4c --case "benchmarks/examples/step4c/${name}_case.json" --response "benchmarks/examples/step4c/${name}_response.json"
}
```

All five examples are handcrafted positive fixtures and return VERIFIED. Negative cases are separate tests. These fixtures and automated tests are not actual model-generated benchmark evidence. No API calls are made. `status: DEVELOPMENT_ONLY`, `accepted: false` and `completeness_evaluated: false` are intentional. Do not use this stage for formal benchmark scoring.
