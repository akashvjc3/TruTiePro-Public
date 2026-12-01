# Reproducibility

## Benchmark design

FinExplainBench contains 1,000 synthetic financial cases
representing the January 2026 accounting period.

The formal AI experiment used:

500 distinct cases x 4 AI models x 2 prompting conditions
= 4,000 outputs.

Actual experiment execution: December 1, 2026 UTC.

## Frozen research commit

1ae3d24c18fc9497f5abb20a9f236b5107d98cab

## Model configurations

- OpenAI: gpt-6.2-sol
- Anthropic: claude-sonnet-5-5
- Google: gemini-4-argon
- Ollama: qwen3:8b

## Previously completed private replay

- 4,000 archived outputs replayed
- 4,000 request-body hashes reproduced
- Aggregate statistics reproduced
- 2,000 bootstrap replicates reproduced
- Deterministic comparator reproduced
- Zero additional AI generation requests

## Complete benchmark replay

The portable private replay package contains the synthetic
cases, archived model texts, evaluation scripts, prompts
and expected statistical results.

After distribution clearance, the supported replay workflow
will use Python 3.12.8 and the pinned research dependencies:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-research.txt
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe replay_candidate.py

Replay recomputes evaluation results from archived responses.
It does not guarantee identical future model generations
or authenticate original provider responses independently.

## Public benchmark location

Pending publication.

## Independent validation

Pending. Automated replay is not independent human validation.
