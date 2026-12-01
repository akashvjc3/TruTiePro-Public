# FinExplainBench — evaluation rules (draft)

## Input/evidence contract to implement in Step 4–5
Each case has a unique case_id, source and target records with unique evidence IDs (duplicate business references may share a reference but never an evidence ID), declared accounting scope, completeness of each snapshot, cutoff, mappings, tolerance and rounding policy, FX reference rates, documented match groups, settlement terms, transformation rules and operational events as relevant. All evidence IDs are unique within a case; policy/rate/rule/log IDs must be resolvable. The model receives only case evidence and schema, not scenario labels or expected answers. Hidden truth and independent reference labels are separate files. Case schema and exact evidence structures remain implementation tasks.

## Structural validation
Use CLAIM_SCHEMA.json (JSON Schema 2020-12 with date validation). Reject wrong case IDs, repeated claim IDs, unknown claim types, missing mandatory fields, extra fields or invalid JSON. Validate uniqueness of IDs and real calendar dates in runtime as well. Evidence_refs is optional for both A and B to keep identical response structure; B explicitly requests citations. If supplied, each citation must resolve and actually support the claim; an invalid citation blocks acceptance. Score missing citations separately; independent verification still requires actual underlying evidence. Do not treat a missing citation alone as a factual contradiction. Unverified arbitrary text cannot be displayed as verified; render canonical text from verified typed fields only.

## Common semantic rules
Money is signed integer minor units, USD/EUR only in initial scope. delta_minor = target_amount_minor - expected_target_minor (consistent with prototype), not source minus target. For FX, expected target = source amount times supplied rational FX rate, rounded by declared policy; currency must match target_currency. Rate numerator/denominator must match the applicable evidence. Non-FX calculations use one currency; never aggregate across currencies without a declared conversion rule. For GROUP_MATCH use only explicitly authorized group membership; don't infer a unique match from totals alone. Negative amounts are allowed; partial settlements require documented settlement semantics, not merely unequal amounts. Treat unknown or incomplete evidence as insufficient, never as proof of absence or of a particular cause.

| Type | Minimum semantic verification |
|---|---|
| MISSING_TARGET / MISSING_SOURCE | Confirm eligible reference, complete relevant snapshot, appropriate cutoff, and absence; unknown completeness means unverifiable |
| DUPLICATE_TARGET | Verify distinct evidence IDs, business reference and expected multiplicity; legitimate splits are not duplicates |
| AMOUNT_MISMATCH | Recompute expected target and signed delta, verify amounts/currency, abs(delta)>tolerance |
| ACCOUNT_MISMATCH | Check effective mapping against actual account; missing mapping is insufficient evidence |
| FX_EXPECTED_AMOUNT_MISMATCH | Verify rate, effective date, rounding, currencies, expected target and delta beyond tolerance; not proof that wrong FX was applied |
| AFTER_CUTOFF | Verify source date exceeds documented inclusive cutoff and relevant target state |
| WITHIN_TOLERANCE | Verify nonzero abs(delta)<=tolerance; does not prove rounding caused discrepancy |
| PARTIAL_SETTLEMENT | Verify terms and matching payments, expected balance, outstanding=expected-target; distinguish partial payments from mismatches |
| GROUP_MATCH | Verify group membership, permitted matching rule and recomputed totals, delta within tolerance; ambiguous group is not uniquely verified |
| CAUSE_ASSERTION | Verify event, transaction/group link, temporal consistency and causal mechanism; unrelated failure log is insufficient; OTHER unsupported until rule exists |
| TRANSFORMATION_MISMATCH | Recompute declared rule against linked input/output; mismatch does not automatically establish cause |
| EVIDENCE_GAP | Verify the specific required evidence is absent/inadequate; OTHER requires defined support or stays unverifiable |
| NO_DISCREPANCY | Verify complete coverage of applicable checks for the claimed group; no unresolved material gaps or mismatches |

Each claim receives VERIFIED, CONTRADICTED or UNVERIFIABLE against independent reference evidence. Missing evidence is not a contradiction; contradict only when available evidence establishes inconsistency. Track structural invalidity, citation errors and completeness separately. Duplicate semantically equivalent claims do not satisfy missing distinct observations. Accept only if every material claim is verified and required observations are covered. A correct evidence-gap claim can be accepted as a description of the gap, not as proof that the financial discrepancy was resolved.

## Example
Source S1 USD 5,000.00, target T1 USD 4,500.00, identity amount rule and zero tolerance. Expected target 500000 cents, target 450000 cents, delta -50000 cents. AMOUNT_MISMATCH with these fields can be verified. A CAUSE_ASSERTION of ETL_FAILURE without transaction-linked evidence is unverifiable. It must not be accepted merely because the amount mismatch is correct.

## Implementation boundaries
The v0.1.2 reason-code verifier does not implement this schema or new multi-record rules. Step 4 must implement them and unit tests; Step 5 must produce evidence and independently derived reference observations. Unsupported scenario types must be explicitly reported or removed by documented protocol amendment before formal testing, never silently treated as successful. Do not begin paid formal execution now.
