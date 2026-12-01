# Step 4E — Scoped explanation acceptance and audit reporting (development draft)

New entry point: `trutiepro.verification_step4e`. Existing code and archived fixtures remain unchanged. All 14 typed claim families have bounded checks. This is not a general-purpose financial reconciliation system or an independent accuracy study.

## Inputs and scope

- `--case`: existing Step 4D case contract. All records and policies are supplied evidence. The software does not authenticate their origin or assert external completeness.
- `--response`: the existing Step 3 response schema. Free-form explanation text is not accepted as a verified claim.
- `--plan`: a separate, authoritative assessment plan, not a model output or a ground-truth file. Object fields: `case_id`, `checks` (1–100 entries). Each entry consists solely of `family`, `source_ids`, `target_ids`. All supplied records, including cutoff rows, must be covered. A scope has nonempty combined record membership, valid side-specific IDs and no repeated IDs; repeated identical family/scopes are rejected. The plan declares which financial questions are in scope, not the expected answers. It must be independently reviewed for completeness of applicable dimensions, created before model outputs and frozen with the protocol. Covering every record does not guarantee every applicable rule has been considered. An amount-only plan does not assert that account, cutoff, cause or other checks were performed. The prototype does not automatically discover all relevant assessment families. Do not use outcome-dependent plan selection. Plan details given to models must be equivalent across conditions and must not leak reference answers.

| Family | Required observation derived from evidence |
|---|---|
| IDENTITY_AMOUNT | Material mismatch, nonzero within-tolerance amount, or exact monetary group match |
| REFERENCE | Missing source/target or excess target multiplicity; exact eligible same-reference scope required |
| CUTOFF | Supported after-cutoff observation including all supplied counterpart rows |
| ACCOUNT | Effective account mismatch or supported missing mapping; no material observation if mapping matches |
| FX | FX expected-amount mismatch or supported missing FX rate |
| SETTLEMENT | Supported partial settlement |
| TRANSFORMATION | Transformation mismatch or supported missing transformation rule |
| ETL_CAUSE | Supported linked terminal ETL failure or supported missing link |
| TRANSFORMATION_CAUSE | Supported incorrect applied transformation trace |
| SNAPSHOT | Supported incomplete snapshot gap |
| MATCHING | Supported ambiguous matching gap |
| FULL_MATCH | Strict NO_DISCREPANCY for one-to-one same-reference identity group |

The FULL_MATCH contract requires complete snapshots, unique exact authorized group, unique same-reference one-to-one multiplicity rule, in-scope equal monetary amounts and currencies, chronological source/target dates, unique effective matching account mapping, and no conflicting specialized rules or linked operational events. A mere GROUP_MATCH is not evidence of all these dimensions. Cases with unsupported scope, unavailable evidence without a supported gap representation, overlapping or conflicting alternatives, or no derivable required observations fail closed. E.g., exact FX matches and some other specialized normal states do not yet have a canonical observation; they must not be counted as model errors. `OTHER`, unsupported causes and specific missing evidence IDs are flagged as implementation-scope limitations. Step 5 must design and independently review the dataset and assessment plans; Step 7 must audit unresolved scope and freeze rules before the formal run. The plans are not independent labels, and required observations are derived with the same verifier, not suitable as its own independent reference score.

## Acceptance and outputs

- INVALID_RESPONSE: response fails schema/ID checks.
- SCOPE_UNRESOLVED: assessment family could not derive a supported observation, or no required observations established. This is a coverage limitation, not automatically an AI error.
- REJECTED: a claim is contradicted, unverifiable, has citation errors, or falls outside the declared exact record scopes.
- INCOMPLETE: supplied claims verify but a required scoped observation is omitted.
- ACCEPTED / ACCEPTED_WITH_EVIDENCE_GAP: every supplied claim is verified, citations if present are relevant, and all required scoped observations are included. Duplicate equivalent claims cannot replace distinct observations. Additional verified claims within exact declared scopes may be included. No unchecked narrative is released; only typed canonical claims are provided on acceptance. An accepted gap or an accepted discrepancy explanation is not a repaired reconciliation. `reconciliation_resolved` is narrowly true only when all accepted claims are NO_DISCREPANCY within the reviewed plan. Claims outside the supported contracts may be reported but cannot be automatically accepted.

The report contains the actual UTC evaluation time, SHA-256 of canonical JSON case/response/plan/schema, claim verdicts, evidence used, scope blockers, required and missing observations, acceptance and canonical claims. `--out` creates a new report and refuses overwrites. `--prior-report` links a prior report's canonical SHA-256 and prior evidence hash and requires identical case ID, response, plan, schema and evaluator version. Evidence may change; the original report is not edited. This is local audit linkage, not a digital signature, independent timestamp, or proof of evidence authenticity. A changed response/plan is a separate evaluation. For formal reproducibility compare semantic fields, not newly generated evaluation timestamps.

All examples are synthetic, handcrafted development fixtures. No model requests were made. This module cannot substitute for separate reference scoring or independent human review. Original archive checksums and controlled benchmark remain unchanged.
