# TruTie Pro — Evidence-verified AI explanations for financial reconciliation

## FinExplainBench: draft formal benchmark protocol

Status: DRAFT FOR REVIEW. Not preregistered or frozen. No formal benchmark results are reported here. This protocol supplements the original BENCHMARK_PLAN.md without modifying the archived prototype or historical results.

### 1. Research questions

- How often do AI-generated financial reconciliation explanations contain inaccurate, unsupported, incomplete or malformed claims on the specified dataset?
- Does evidence-oriented prompting reduce these errors compared with standard prompting?
- Does the TruTie Pro verification gate improve the precision of accepted explanations while preserving useful coverage and retaining correct explanations?
- How does the combined system compare with a rules-only reconciliation baseline? Does AI add explanatory value beyond the rules?

No minimum AI error rate or positive improvement is assumed. Report null and negative findings as well as favorable findings.

### 2. Experimental design

Use 1,000 new synthetic held-out financial cases, separate from the existing 1,000 development cases and 40-case pilot. Target one exact model version from each of four families: OpenAI, Anthropic, Google Gemini, and an open-weight local model. Model versions, settings, budget and availability are pending. For each case and model, obtain one response under each of two conditions:

- A: Standard explanation prompt with a common structured response schema.
- B: Evidence-oriented prompt requiring supporting evidence references and explicit acknowledgment of evidence gaps, using the same response schema and financial evidence as A.
- C: Apply the same frozen independent verifier to responses from A and B without changing their claims or silently repairing errors.
- D: Run the rules-only baseline once per case and independently assess its supported observations and completeness.

Target 8,000 scheduled model responses (1,000 cases x 4 models x 2 prompts), not 8,000 independent financial cases. Use independent model sessions without access to ground truth or prior responses; no feedback from the verifier during generation. If optional repair or additional-evidence experiments are conducted, report them separately. Record any protocol changes before inspecting formal outcomes.

### 3. Proposed case distribution

| Primary scenario | Cases |
|---|---:|
| Missing target transactions | 80 |
| Missing source transactions | 60 |
| Duplicate transactions | 70 |
| Incorrect amounts | 100 |
| Incorrect GL mapping | 80 |
| FX discrepancies | 70 |
| Accounting cutoff | 70 |
| Rounding and tolerance | 60 |
| Partial settlements | 60 |
| One-to-many matching | 60 |
| Many-to-many matching | 50 |
| ETL failures with supporting evidence | 60 |
| Transformation errors | 60 |
| Multiple simultaneous discrepancies | 60 |
| Correctly reconciled transactions | 60 |
| Total | 1000 |

Use secondary tags for missing evidence, ambiguity and combinations of discrepancies. Record generator seeds, data schema, primary scenario and tags. Vary amounts, identifiers, record order and evidence quality. Include negative controls, ambiguous matches, misleading but irrelevant logs and missing evidence. Case mix is designed for testing, not an estimate of the prevalence of these problems in banks.

All records are synthetic unless separately documented and authorized. January 2026 may be used as the simulated accounting reference period. It is not the date of this new experiment. The reported earlier January 2026 experiment lacks recoverable records; these new results cannot establish its numbers. Preserve actual UTC execution and publication dates.

### 4. Claims and verification

Define a finite set of supported claim types before the final experiment. Each typed claim specifies the relevant entity or transaction IDs, applicable amounts and units, rule or cause, and evidence references where applicable. Use integer minor units for money and explicit currency, cutoff and tolerance rules. Independently recompute amounts and validate record membership, mappings and evidence references. A missing record is not proof of a particular ETL failure. Causal claims require evidence that connects the event to the specific observed discrepancy. Do not infer a unique cause from ambiguous evidence.

Primary reference verdicts: VERIFIED (supported), CONTRADICTED (inconsistent with evidence), UNVERIFIABLE (insufficient evidence). Separately flag incomplete explanations, unsupported claim types and invalid responses. Correct statements explicitly identifying evidence gaps can be verified; asserting an unproven cause is not the same as acknowledging an evidence gap. Accept an explanation only if all material claims are verified and required material observations are covered. An unsupported claim type must not be silently accepted. Any human-readable text shown as verified must be derived from verified typed claims or independently checked; free-form unverified prose is outside the verified scope.

### 5. Independent reference assessment

Create expected observations and admissible evidence conditions independently of the implementation of the verifier, using scenario specifications and separate calculations or review. Review cases and labels before freezing the formal dataset. Do not use the verifier's output as its own reference answer. Keep expected answers out of model requests.

Use an independent financial/data-engineering reviewer, blinded to verifier verdicts and model identity where practical, to assess a preselected stratified sample of responses and disagreements. The review sample must include accepted and rejected outputs, both prompts, all models and all scenarios; do not select only successful cases. Establish the sample size and selection seed before formal scoring. Document reviewer qualifications, agreement, adjudication and unresolved items. Use separately implemented reference scoring for supported structured claims where possible, plus independent human review for unexpected or ambiguous claims. Report which outputs are independently adjudicated and which are automatically scored; do not describe all 8,000 as independently human-reviewed unless they actually are. If a representative independent review cannot be secured, explicitly limit claims and report the study as a development evaluation rather than independent validation. Report any sample-only estimates with their denominators and sampling uncertainty.

### 6. Primary metrics

Let N be the count of completed model responses, including malformed responses. Let C be the number of independently assessed fully correct and complete responses; A the number accepted by the verifier; TP the number accepted and independently correct; FP the number accepted and independently defective; TN the number rejected and independently defective; FN the number rejected and independently correct. Use these full-response counts only where reference labels are available, explicitly report any missing labels, and distinguish transport failures from response-level errors.

| Metric | Formula |
|---|---|
| Baseline exact accuracy | C / N |
| Inaccurate response rate | Responses with at least one contradicted claim / N |
| Unverifiable response rate | Responses with at least one unsupported claim / N |
| Combined error rate | Unique responses with either or both / N |
| Accepted precision | TP / A |
| Acceptance coverage | A / N |
| False acceptance rate | FP / (FP + TN) |
| Defective response rejection rate | TN / (TN + FP) |
| Correct retention rate | TP / (TP + FN) |
| Incomplete response rate | Responses missing material observations / N |
| Invalid response rate | Malformed/unusable responses / N |
| Execution failure rate | Scheduled requests without completed responses / scheduled requests |

Report counts, denominators and percentages; report undefined ratios as N/A, not zero or 100%. Inaccuracy and unverifiability may overlap. Incomplete and invalid outputs are separately counted and not silently removed. Report claim-level metrics separately with explicit claim denominators. Where labels are missing, report exact metrics for labeled outputs and distinguish them from estimates for the full population. Compare the paired A and B results and before/after acceptance on the same cases. Report model/scenario breakdowns and uncertainty using case-level clustering or paired case bootstrap as appropriate; do not treat repeated responses for the same case as independent. Report rules-only correctness and completeness on the same evidence. Precision among accepted outputs is not overall accuracy and does not imply improved generation accuracy.

### 7. Execution and reproducibility

Before the formal run freeze the dataset, ground truth, schema, exact prompts, verifier and baseline versions, provider/model IDs, decoding parameters, model artifact hash where possible, retry policy, cost cap, independent-review design and scoring code. Record the Git commit and SHA-256 hashes. Store raw model requests and responses, case and condition identifiers, actual timestamps, response IDs if available, errors, token use, costs and latency. Exclude credentials and confidential information. Use a resumable runner with unique case/model/condition keys; record all attempts and use a predefined selection rule for transport retries. Do not retry substantive incorrect answers to obtain a preferred response.

Keep frozen raw outputs immutable. Preserve a documented exact rescoring command and a separate fresh replication procedure. Fresh generations may differ because of model nondeterminism and availability. Any changes after the freeze must be recorded as amendments or separately identified exploratory runs, not silent replacements.

### 8. Release and article deliverables

Produce a media fact sheet with actual execution dates, case and response counts, measured error rates, verification precision, coverage, correct retention, independent assessment method and limitations. Include a plain-English description of checks against source and target records. Supply a working demo, public versioned GitHub repository, benchmark archive/DOI and reproduction instructions, subject to licensing, trademark and employment/IP clearance. Private sharing or embargo only by agreement. Do not claim real-bank validation or historical public availability from synthetic or newly generated data. Report genuine contributions and AI assistance. The existing development results are not a formal measurement of model error rates.

### 9. Open decisions before freeze

- Exact model versions, API budget, and local model configuration.
- Final claim schema, causal evidence rules and rules-only baseline implementation.
- Dataset construction and independent label review design, reviewer availability and annotation budget.
- Independent response review sample size, sampling seed and adjudication procedures.
- Retry limits, timeout policy, confidence interval method and planned reporting tables.
- Publication permissions, licenses and brand clearance.

Do not begin formal model execution until these decisions and the test/pilot gates are complete. The draft is a planning document, not proof of a completed experiment.
