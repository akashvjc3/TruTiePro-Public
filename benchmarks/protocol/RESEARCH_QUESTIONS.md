# FinExplainBench — research questions (draft)
Companion to BENCHMARK_PROTOCOL.md. No formal outcomes have been observed. All hypotheses are testable, not guaranteed.

| ID | Question | Comparison / endpoint |
|---|---|---|
| RQ1 | How often are AI explanations inaccurate, unsupported, incomplete or invalid? | A; per-model and pooled counts with denominators |
| RQ2 | Does requesting evidence improve explanations? | Paired A versus B on the same case/model; baseline exact accuracy and combined error rate |
| RQ3 | Does verification improve the reliability of accepted explanations? | C on A and B separately; accepted precision, coverage, retention, false acceptance and rejection |
| RQ4 | Does AI add value beyond deterministic reconciliation? | D versus A/B/C on matched evidence; completeness, correctness, evidence-gap reporting, and optionally latency/cost |

Hypotheses: B may reduce errors versus A; C may improve accepted precision but reduce coverage; D may perform as well as or better than AI on supported observations. Null and negative findings are valid. C is a selection gate, not a change to generation accuracy. Any post-gate repair or extra evidence is a separate experiment. No claim about prevalence in actual banks follows from the designed synthetic case mix.

Primary scope: typed financial claims on 1,000 held-out synthetic cases; four model families and two prompt conditions; 8,000 scheduled responses. January 2026 can be the simulated accounting period, never the execution date of a new run. The unrecovered historical results cannot be reconstructed as authenticated historical measurements.
