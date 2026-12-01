# Step 4A — draft input contract and implementation scope

This additive development slice uses the existing Step 3 `CLAIM_SCHEMA.json` without altering it. It is not the frozen formal verifier, not a new benchmark, and not a substitute for independent reference labels. No existing v0.1.2 files are replaced.

## Input contract (draft, bounded)

The case object contains exactly `case_id`, `source`, `target`, `policy`, `match_groups`. Each source and target record contains `id`, `reference`, `amount_minor` (signed integer cents), `currency` (USD/EUR), `date` (ISO calendar date), `account`. Evidence IDs must be unique across the case. Each match group contains `id`, `source_ids`, `target_ids`; membership must refer to actual records of the correct side. The policy contains `id`, `cutoff` (inclusive), `source_complete`, `target_complete` (boolean or null), `tolerance_minor` (nonnegative integer), `amount_rule` (`IDENTITY` or null). Match groups are supplied evidence, not automatically inferred. The supported amount scope requires exactly one authorized, nonoverlapping one-to-one group for the cited records, both complete snapshots, in-scope dates, one currency, and an identity amount rule. This draft contract will need extension for FX, mappings, events, partial settlements and transformations.

## Implemented

- Strict JSON reading, duplicate JSON key rejection, draft 2020-12 schema validation with calendar date validation, case ID and claim ID checks.
- Evidence registry with record/group/policy IDs and validation of reference existence and side.
- Two semantic claim checks (`AMOUNT_MISMATCH`, `WITHIN_TOLERANCE`), signed target-minus-expected delta, integer minor units, nonzero within-tolerance predicate; supplied citations must be relevant to the bounded amount check.
- Explicit refusal to verify out-of-scope types or unsupported/incomplete/ambiguous evidence. The `NOT_IMPLEMENTED_IN_STEP_4A` reason is a development limitation, not a measured AI error.
- `accepted` is always false and `completeness_evaluated` is always false. No full explanation is accepted or rendered; a VERIFIED claim is not a verified complete explanation. No formal evaluation should be run with this slice.

## Run locally from project root (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-step4.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m trutiepro.verification_engine --case benchmarks/examples/step4a_case.json --response benchmarks/examples/step4a_correct.json
.\.venv\Scripts\python.exe -m trutiepro.verification_engine --case benchmarks/examples/step4a_case.json --response benchmarks/examples/step4a_incorrect.json
.\.venv\Scripts\python.exe -m trutiepro.verification_engine --case benchmarks/examples/step4a_case.json --response benchmarks/examples/step4a_unsupported.json
```

The three examples are handcrafted software test fixtures, not model outputs. Expected claim verdicts respectively VERIFIED, CONTRADICTED, UNVERIFIABLE. No paid API requests are made. The dependency file pins the direct schema validation package; full transitive dependency lock is a later release requirement. Existing SHA256SUMS.txt remains an archive manifest and is not updated by this additive slice.
