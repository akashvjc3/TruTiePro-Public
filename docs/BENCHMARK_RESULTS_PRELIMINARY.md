# TruTie Pro | Preliminary benchmark results

Status: **Preliminary automated findings; independent human validation pending.**

Prepared at 2026-12-01T16:07:58.890374+00:00 (UTC).

FinExplainBench: 500 synthetic financial cases, 4000 outputs, 15 scenario categories. Actual generation: 2026-12-01T06:00:26.303522+00:00 to 2026-12-01T15:44:47.477560+00:00. Accounting period represented: January 2026.

| Metric | Count | Denominator | Rate |
| --- | --- | --- | --- |
| Normally completed outputs | 4000 | 4000 | 100.00% |
| Schema-valid outputs | 3673 | 4000 | 91.83% |
| JSON-invalid outputs | 132 | 4000 | 3.30% |
| Schema-invalid outputs | 195 | 4000 | 4.88% |
| Contradicted claim present (observed) | 366 | 4000 | 9.15% |
| Unverifiable claim present (observed) | 747 | 4000 | 18.68% |
| Either claim verdict (observed) | 1039 | 4000 | 25.98% |
| Either verdict, structurally valid subset | 1039 | 3673 | 28.29% |
| Draft-content exact | 2642 | 4000 | 66.05% |
| Accepted including evidence gaps | 2468 | 4000 | 61.70% |
| Accepted with evidence gap | 123 | 4000 | 3.08% |
| Incomplete under verifier | 166 | 4000 | 4.15% |
| Accepted and draft-exact | 2468 | 2468 | 100.00% |
| Retained draft-exact outputs | 2468 | 2642 | 93.41% |
| Strict policy accepted | 2255 | 4000 | 56.38% |
| Not accepted | 1532 | 4000 | 38.30% |

Contradicted and unverifiable categories overlap; their union counts responses once. The 327 structurally invalid outputs were not assigned financial claim verdicts. Observed all-output flag rates are lower bounds for the automated outcome under the assumption that unknown invalid outputs might also be flagged; they are not bounds on independent semantic error. The verifier withholds outputs rather than repairing them. Draft agreement ignores claim IDs and citations; citation quality is separately checked.

## Model comparison

| Exact model ID | Outputs | Schema valid | Draft exact | Flagged / valid | Accepted | Accepted / draft exact | API estimate (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3:8b | 1000 | 79.10% | 11.70% | 84.96% | 9.50% | 100.00% | 0.00 |
| gpt-6.2-sol | 1000 | 99.80% | 84.20% | 15.23% | 82.00% | 100.00% | 11.26 |
| claude-sonnet-5-5 | 1000 | 88.40% | 79.30% | 13.01% | 71.70% | 100.00% | 17.31 |
| gemini-4-argon | 1000 | 100.00% | 89.00% | 10.00% | 83.60% | 100.00% | 20.05 |

## Prompt comparison (paired by case and model)

| Group | A draft agreement | B draft agreement | B−A (pp) | 95% bootstrap interval (pp) |
| --- | --- | --- | --- | --- |
| openai | 91.00% | 77.40% | -13.6 | -16.00 to -11.00 |
| anthropic | 73.00% | 85.60% | 12.6 | 9.80 to 15.80 |
| gemini | 87.40% | 90.60% | 3.2 | 1.60 to 4.80 |
| ollama | 13.60% | 9.80% | -3.8 | -6.80 to -0.60 |
| All | 66.25% | 65.85% | -0.4 | -1.65 to 0.95 |

## Scenario results

| Scenario | Outputs | Schema valid | Draft exact | Accepted | Flagged / valid |
| --- | --- | --- | --- | --- | --- |
| AMOUNT | 400 | 396 | 290 | 259 | 34.60% |
| CUTOFF | 280 | 252 | 217 | 214 | 15.08% |
| DUPLICATE_TARGET | 280 | 253 | 204 | 204 | 19.37% |
| ETL | 240 | 208 | 188 | 186 | 2.88% |
| FX | 280 | 266 | 197 | 197 | 25.94% |
| GL_MAPPING | 320 | 306 | 8 | 1 | 53.27% |
| MANY_TO_MANY | 200 | 190 | 125 | 125 | 34.21% |
| MATCHED | 240 | 223 | 188 | 182 | 18.39% |
| MISSING_SOURCE | 240 | 162 | 151 | 133 | 17.90% |
| MISSING_TARGET | 320 | 285 | 264 | 238 | 13.68% |
| MULTI | 240 | 238 | 182 | 182 | 23.53% |
| ONE_TO_MANY | 240 | 206 | 131 | 131 | 36.41% |
| PARTIAL | 240 | 216 | 164 | 164 | 24.07% |
| TOLERANCE | 240 | 240 | 162 | 104 | 56.67% |
| TRANSFORM | 240 | 232 | 171 | 148 | 36.21% |

## Sensitivity analysis

| Scope | Outputs | Draft agreement | Acceptance | Flagged / valid |
| --- | --- | --- | --- | --- |
| all | 4000 | 66.05% | 61.70% | 28.29% |
| cloud_only | 3000 | 84.17% | 79.10% | 12.73% |
| without_recovered_cases | 3968 | 66.03% | 61.79% | 28.14% |
| without_GL_MAPPING_exploratory | 3680 | 71.58% | 67.04% | 26.02% |

The analysis excluding GL mapping is exploratory and does not replace the primary results. Excluding recovered cases is a sensitivity check, not grounds to discard them.

## Conditional statistical uncertainty

| Metric | Estimate (%) | 95% percentile interval (%) |
| --- | --- | --- |
| all.draft_exact_pct | 66.05 | 65.20 to 66.90 |
| all.acceptance_pct | 61.7 | 60.48 to 62.92 |
| all.flagged_pct_schema_valid | 28.2875 | 26.82 to 29.80 |

Scenario-stratified case-cluster percentile bootstrap; same resampled case across all eight model/prompt cells. Conditional on synthetic design and observed models; not population of banks or independent accuracy. Exploratory multiple comparisons, no multiplicity adjustment. These intervals are not independent-review confidence intervals.

## Deterministic comparator

| Scope | Cases | Draft exact |
| --- | --- | --- |
| rules_only_all | 1000 | 1000 |
| rules_only_matched_500 | 500 | 500 |

The comparator and verifier share financial rules and construction assumptions; perfect agreement is not independent accuracy. Incremental AI utility over the deterministic comparator is not established.

Sources: Step 9 audit summary, statistical summary, bootstrap, and diagnostic files, all bound by the Step 10 manifest.
