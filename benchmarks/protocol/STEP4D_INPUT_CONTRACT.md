# Step 4D — Causal evidence, transformations and explicit evidence gaps (draft)

Additive development module `trutiepro.verification_step4d` reuses the unchanged Step 3 claim schema and Steps 4A–4C. It verifies typed claims against supplied evidence, not arbitrary free-form text. No hidden ground truth is read. Full-explanation completeness, acceptance and no-discrepancy checks remain Step 4E work.

## Evidence additions

Optional top-level lists, with globally unique evidence IDs within each case:

- `transformation_rules`: objects with `id`, `group_id`, `operation` (`ADD_FIXED_MINOR`), `offset_minor` (signed integer), `effective_from`, `effective_to`. The group must exist. Effective dates are inclusive, evaluated on the source date. Only same-currency, exact authorized one-to-one groups with chronological records and complete snapshots are supported. The generic `amount_rule` must be null and no FX or settlement policy may conflict. Expected target = source amount + fixed offset. A mismatch requires absolute target-minus-expected delta greater than tolerance.
- `operational_events`: objects with `id`, `source_id`, `target_id`, `event_date`, `outcome`, `rule_id`, `applied_offset_minor`. The source must exist. Outcomes are `LOAD_FAILED_FINAL`, `LOAD_SUCCEEDED`, `TRANSFORM_APPLIED`. For load events, target_id, rule_id and applied_offset_minor are null. For applied transformation traces, target must exist, rule_id is a nonempty ID (the referenced rule may be absent from the supplied evidence), and applied_offset_minor is an integer. All dates are ISO calendar dates. A final load failure is assumed to describe the terminal transaction-level disposition in the scoped load pipeline, not merely a failed job or retry. Event authenticity, completeness of logs and authority of supplied policies are input assumptions, not externally verified by this prototype.

## Causal claims

- `ETL_FAILURE`: first establish the missing target using the Step 4B reference/cutoff and snapshot rules. Require exactly one linked terminal load event between source date and inclusive cutoff, and a matching claimed event_id. A terminal success contradicts the failure assertion. Missing, unrelated, late, repeated or conflicting events cannot verify a cause.
- `TRANSFORMATION_ERROR`: require unique effective transformation rule, one linked applied trace between source and target dates, matching rule and event IDs, and arithmetic showing that the applied offset yields the actual target amount while the required rule yields a materially different amount. A mismatch alone is not proof of cause. These are bounded causal checks conditional on the supplied trace semantics, not general root-cause discovery.
- `MANUAL_ENTRY_ERROR`, `SYSTEM_OUTAGE`, `ACCOUNT_MAPPING_REJECTION`, `OTHER` remain unsupported and are returned as UNVERIFIABLE with a development reason; do not count this implementation limitation as measured model error. Final formal scope must be frozen accordingly.

## Evidence gaps

`EVIDENCE_GAP` checks a nonempty record scope and an explicitly supported gap category, with `missing_evidence_id: null` for a category-level gap. A fabricated specific missing ID is not proof of required missing evidence. Supported categories: missing effective FX rate (explicit FX policy), missing effective account mapping (one-to-one account-mapping check), missing linked terminal ETL event (established missing target), missing transformation rule (unique linked trace establishes expected rule), overlapping authorized group membership, and incomplete/unknown snapshot completeness. Gaps are scoped to the supplied evidence, not claims that the information does not exist anywhere. Multiple ambiguous rates/mappings/rules or conflicting logs are not simply missing evidence. OTHER remains unsupported. Verified gaps and unsupported causal assertions include evidence-to-review guidance; this is not a guarantee that obtaining those records will prove a cause.

Generic amount, tolerance, group, FX and settlement checks must not silently override a supplied transformation rule for the same scope. Other supported earlier checks delegate to Step 4C. Whole-case cross-rule completeness and consistency are still pending. USD/EUR and the earlier scope limits remain. All examples are synthetic and handcrafted. No AI calls were made.

## Run from project root (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
foreach ($name in @('etl_failure','unsupported_cause','etl_gap','transformation_mismatch','transformation_cause','transformation_gap','fx_gap')) {
    .\.venv\Scripts\python.exe -m trutiepro.verification_step4d --case "benchmarks/examples/step4d/${name}_case.json" --response "benchmarks/examples/step4d/${name}_response.json"
}
```

Six example claims return VERIFIED; unsupported_cause returns UNVERIFIABLE because no linked terminal event is available. `status: DEVELOPMENT_ONLY`, `accepted: false` and `completeness_evaluated: false` are intentional. A verified gap is not a resolved reconciliation. Do not run the formal benchmark until Step 4E and the remaining research stages are complete.
