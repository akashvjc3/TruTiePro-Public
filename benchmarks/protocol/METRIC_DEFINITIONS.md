# FinExplainBench — metric definitions (draft)
Units: distinct cases (target 1,000), scheduled requests (8,000), completed model responses (N, includes malformed), independently reference-labeled responses (L), and individual typed claims. Report these separately by condition and model. Transport failures are not completed responses. No denominator may silently omit an unfavorable response.

For reference-labeled outputs let C be fully correct and complete, A_L accepted, TP accepted correct, FP accepted defective, TN rejected defective, FN rejected correct. Defective includes contradicted, unverifiable, incomplete and invalid responses. A_N is accepted among all completed responses. Keep unadjudicated outputs separate; they are not automatically correct or defective.

| Metric | Numerator / denominator |
|---|---|
| Baseline exact accuracy | C / L |
| Inaccurate rate | Labeled responses with >=1 contradicted claim / L |
| Unverifiable rate | Labeled responses with >=1 unverifiable claim / L |
| Combined error rate | Unique labeled responses with either or both / L |
| Accepted precision | TP / A_L |
| Acceptance coverage | A_N / N |
| False acceptance rate | FP / (FP + TN) |
| Defective rejection rate | TN / (TN + FP) |
| Correct retention | TP / (TP + FN) |
| Incomplete rate | Labeled responses missing required observations / L |
| Invalid response rate | Structurally invalid completed responses / N |
| Execution failure rate | Scheduled requests with no completed response / scheduled requests |
| Evidence citation compliance (secondary) | Completed responses satisfying predefined citation rules / N |

If L=N, the labeled denominator is the full completed set. Otherwise report labeled-only descriptive rates, label coverage L/N, and separately design-weighted estimates when a probability review sample supports them. A response can have both error categories. Malformed outputs are defective even if no semantic claim can be assessed; do not infer semantic errors from parse failures. Report counts plus rates; zero denominators are N/A. Per-claim analysis uses independently labeled individual claims as denominator and excludes malformed content that cannot be parsed, with omissions reported separately.

Compare A vs B within case/model, and C separately on A and B. Do not describe a precision gain among accepted responses as improvement in all generated responses. Report coverage, retention, false acceptances and confidence intervals together. Rules-only D uses case-level correct/complete counts and evidence-gap handling on the same evidence. Use paired case-level bootstrap (proposal: 2,000 resamples, seed 20261201; freeze before execution) for full-population model comparisons. Resample entire cases including their model/prompt responses. For sample-reviewed estimates use the actual stratified sampling design, weights and an appropriate design-aware uncertainty method; do not reuse naive independent-response intervals. Report uncertainty as conditional on the constructed dataset and selected models, not real-bank prevalence.
