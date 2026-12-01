# Step 4B — Draft reference, multiplicity, GL mapping and cutoff checks

This is an additive development slice. It reuses the Step 3 claim schema and the Step 4A registry and amount evaluator. It does not replace any previously committed file. The new entry point is `trutiepro.verification_step4b`; the old Step 4A entry point remains available unchanged.

## Input contract additions

The original Step 4A case contract remains valid. The following optional top-level lists are added:
- `reference_rules`: objects with `id`, `reference`, `expected_source_count`, `expected_target_count`. A rule is declared authoritative for same-reference matching and expected positive integer multiplicity in the supplied accounting scope. Rules are evidence inputs, not inferred from the model's claims. Missing or ambiguous rules block verification.
- `account_mappings`: objects with `id`, `source_account`, `target_account`, `effective_from`, `effective_to`. Dates are inclusive ISO dates; mapping applicability is evaluated on the source transaction date. Exactly one effective mapping is required.
All IDs must be unique across records, groups, policy and these additional evidence entries. Complete snapshots must be explicitly declared. The cutoff is inclusive; records after the cutoff are outside the accounting scope. Snapshot completeness and authorized group evidence are assumptions supplied by the case, not independently authenticated by the tool.

## Supported checks

- `MISSING_TARGET` and `MISSING_SOURCE`: require complete source and target snapshots, a unique authoritative reference rule, correct in-scope present-side IDs and expected multiplicity, and no in-scope counterpart. Absence is scoped to the accounting cutoff, not an assertion that the record never existed. Cross-reference group conflicts block verification.
- `DUPLICATE_TARGET`: require distinct record IDs, matching business reference, complete snapshots, a unique positive expected-count rule, correct present source count and all in-scope target IDs; actual target count must be at least two and exceed the expected count. Legitimate split counts are not duplicates. A group authorizing more targets than the count rule supports blocks verification rather than resolving contradictory evidence.
- `ACCOUNT_MISMATCH`: require complete snapshots, a unique explicitly authorized one-to-one group, in-scope source and target dates, one effective mapping, and independently check expected and actual accounts.
- `AFTER_CUTOFF`: bounded to one source row for the reference across the supplied snapshot, a unique same-reference rule and complete snapshots. Source date must be strictly after the inclusive cutoff and no matching target may be in scope. `target_ids` must identify all supplied same-reference target records, including any late rows. This is a scoped cutoff observation, not a causal diagnosis.
- `AMOUNT_MISMATCH` and `WITHIN_TOLERANCE`: delegate to the unchanged Step 4A evaluator, with its existing scope.

References must resolve to real records on the correct side. Supplied citations must be relevant. Uncertain evidence prevents verification; explicit contradictions are flagged. Unimplemented types return `NOT_IMPLEMENTED_IN_STEP_4B`, which is a development limitation, not a measured AI error.

## Current limitations

The five new types only support the declared reference/one-to-one account/cutoff semantics above. No general many-to-many inference, partial settlements, FX, transformations, causal verification or full explanation completeness yet. Reference rules and mapping fixtures are synthetic and not independent reference labels. `accepted=false` and `completeness_evaluated=false` remain intentional. Do not conduct the formal AI benchmark using this slice. No API calls are made.

## Run from project root (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m trutiepro.verification_step4b --case benchmarks/examples/step4b/missing_target_case.json --response benchmarks/examples/step4b/missing_target_response.json
.\.venv\Scripts\python.exe -m trutiepro.verification_step4b --case benchmarks/examples/step4b/missing_source_case.json --response benchmarks/examples/step4b/missing_source_response.json
.\.venv\Scripts\python.exe -m trutiepro.verification_step4b --case benchmarks/examples/step4b/duplicate_target_case.json --response benchmarks/examples/step4b/duplicate_target_response.json
.\.venv\Scripts\python.exe -m trutiepro.verification_step4b --case benchmarks/examples/step4b/account_mismatch_case.json --response benchmarks/examples/step4b/account_mismatch_response.json
.\.venv\Scripts\python.exe -m trutiepro.verification_step4b --case benchmarks/examples/step4b/after_cutoff_case.json --response benchmarks/examples/step4b/after_cutoff_response.json
```

All five examples are handcrafted valid claims and should return `VERIFIED`. Negative and evidence-gap cases are covered by the automated tests. Full-explanation acceptance is disabled. The original archive checksums remain unchanged.
