# TruTie Pro
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24733420.svg)](https://doi.org/10.5281/zenodo.24733420)

**Benchmark and replay package:** [FinExplainBench on Zenodo](https://doi.org/10.5281/zenodo.24733420) · Software v0.1.0-preview · Benchmark v1.0.0-preliminary

> **Note:** January 2026 is the *synthetic accounting period* of the benchmark cases. The formal experiment ran on December 1, 2026 (UTC).
> 
**Evidence-verified AI explanations for financial reconciliation**

Every Explanation Backed by Evidence.

## Overview

TruTie Pro is a research software prototype designed to verify
structured AI-generated explanations of financial reconciliation
discrepancies against underlying transaction records and supporting evidence.

The verification engine evaluates individual factual claims and
withholds explanations that fail its evidence or completeness checks.

## Capabilities

- Source-to-target financial transaction verification
- Amount discrepancy and tolerance checks
- Missing and duplicate transaction detection
- Accounting cutoff verification
- General ledger account mapping verification
- Foreign exchange verification
- Partial settlement verification
- One-to-many and many-to-many reconciliation
- ETL and data transformation evidence verification
- Claim-level evidence and citation validation
- Interactive local research demonstration

## FinExplainBench

The preliminary benchmark evaluates synthetic financial records
representing the January 2026 accounting period.

Actual experiment execution date: December 1, 2026 UTC.

- Synthetic dataset: 1,000 financial cases
- Distinct AI-tested cases: 500
- Financial scenario categories: 15
- AI models: 4
- Prompting conditions: 2
- Archived AI-generated outputs: 4,000

## Preliminary benchmark results

| Metric | Result |
|---|---:|
| Structurally valid outputs | 3,673 |
| Structurally invalid outputs | 327 |
| Outputs containing contradicted claims | 366 |
| Outputs containing unverifiable claims | 747 |
| Outputs containing either verdict | 1,039 |
| Flagged rate among structurally valid outputs | 28.29% |
| Baseline agreement with constructed references | 66.05% |
| Accepted outputs | 2,468 |
| Accepted with verified evidence gaps | 123 |
| Strict-policy accepted outputs | 2,255 |
| Cloud-only flagged rate among valid outputs | 12.73% |
| Withheld outputs | 1,532 |
| Acceptance coverage | 61.70% |
| Accepted-output agreement with constructed references | 100% |

Contradicted and unverifiable categories overlap.
The verifier withholds explanations rather than correcting them.

These are preliminary automated findings on synthetic financial
data. Independent human validation remains pending.

Agreement with constructed references does not establish
independent financial accuracy or real-world banking performance.

Incremental AI utility over the deterministic comparator has
not yet been established.

## Local installation

Tested environment: Windows, Python 3.12.8.

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-windows-rehearsal.txt
    .\.venv\Scripts\python.exe -m pip check

## Run application tests

    $env:TRUTIEPRO_MODE = "offline-preview"
    .\.venv\Scripts\python.exe -m unittest discover -s app -p "test_*.py" -v

## Launch local demonstration

    .\.venv\Scripts\python.exe -m app.launcher --check
    .\.venv\Scripts\python.exe -m app.launcher --port 8503

Open http://127.0.0.1:8503 in your browser.

The launcher defaults to offline-preview mode.
No paid AI requests are necessary for the offline demonstration.

## Reproducibility

The software includes the verification engine and aggregate
benchmark documentation.

The complete archived benchmark has been successfully replayed
privately. Public availability of full replay materials is
subject to separate distribution and review clearance.

Some research-only scripts require separately maintained
benchmark artifacts. The application tests and launcher are
the supported entry points for this software snapshot.

See REPRODUCIBILITY.md for additional information.

## Research limitations

See docs/LIMITATIONS.md and
docs/BENCHMARK_RESULTS_PRELIMINARY.md.

This is research-preview software, not a production-certified
financial reconciliation system. Do not expose the local
application publicly or submit confidential financial records.

## Author

Akash Vijayrao Chaudhari

## License

See LICENSE and LICENSE_SCOPE.md for applicable licensing terms.

