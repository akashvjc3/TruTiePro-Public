# Step 7B — Candidate citation policy and multi-scenario development pilot

Status: development-only, not frozen, not independently validated. Original Step 4E and Step 6 archives remain unchanged.

## Candidate citation policy

Direct support is evidence consumed by the existing deterministic check. Contextual support is limited here to a unique, consistent reference multiplicity rule for a complete, authorized same-reference one-to-one relationship, where the expected and observed eligible counts are one on each side. It can support record identity but cannot prove the financial arithmetic or account mapping. This applies only to AMOUNT_MISMATCH, WITHIN_TOLERANCE and ACCOUNT_MISMATCH. Unknown, unrelated or conflicting references still block the response under the existing checks. No numeric, causal, structural or completeness requirement is relaxed. The candidate evaluator removes only qualifying contextual citations in an in-memory projection for the existing check; it records original response and projection hashes, original citations, direct and contextual citations, strict verdict and candidate verdict. It never edits the original response. Citations remain optional for both conditions. Context-only and omitted citations are reported separately from claims with direct citations; direct presence is not a complete attribution score. Undefined gap OTHER still fails closed and is flagged as an implementation limitation; independent scoring must distinguish unsupported assertions from unsupported claim categories. This is a narrow proposed policy, not a claim that all relevant context is recognized. Review against broader evidence before freeze, including false acceptance and false rejection.

## Pilot design

22 separate deterministic synthetic development cases, seed 761904, all 15 primary scenario families plus seven specified gap/boundary cases; 5 cases with evidence gaps. Same financial evidence, scope and schema in A and B, original Step 6 prompts and provider request settings unchanged. A/B execution order alternates by case. Four existing models, 44 requests each, 176 total, no retries; stop a provider run on first transport/processing error or unexpected returned model ID. No formal 1,000-case dataset read; generator family is shared, so this is not a test of external generalization. Reference observations remain construction-time labels, not independent ground truth. Output locations must be unique ignored results/local_step7b_* directories. Original strict and candidate reports are saved separately from raw provider objects via per-response fields. No secret headers saved. Error messages can contain unexpected sensitive data; inspect before sharing. Request count cap, not monetary cap; establish provider budgets independently. No automatic formal execution.

## Execution

```
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m trutiepro.finexplainbench_step7b --replay --out results/local_step7b_replay
.\.venv\Scripts\python.exe -m trutiepro.finexplainbench_step7b --provider ollama --out results/local_step7b_dry
.\.venv\Scripts\python.exe -m trutiepro.finexplainbench_step7b --provider ollama --live --out results/local_step7b_ollama
```

After checking local summary, run the same provider command for openai, anthropic, gemini with distinct output directories. Preserve failed executions, no rerun solely for substantive model errors. The expected replay based on archived logs is 5 accepted/3 rejected strict, 7 accepted/1 rejected candidate. Claude B remains rejected due to OTHER. New multi-scenario model outcomes are unknown. Formal benchmark requires a separate resume-capable runner, independent scoring, review of scope and citation policy, model version/decoding decisions, prompt leakage audit and protocol freeze. January 2026 is the simulated cutoff; actual execution dates are recorded in UTC.
