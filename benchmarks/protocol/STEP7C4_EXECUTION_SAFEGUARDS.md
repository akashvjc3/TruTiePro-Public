# Step 7C.4 — Development execution journal and estimated cost safeguards

This step checks the existing 8,000-job draft schedule offline, and introduces an execution journal on the separate Step 6 development case only (two A/B jobs per provider). It cannot execute the 1,000-case formal corpus. The simulation is intentionally malformed mock model output; it is not research evidence. Optional `--live` is a real development-only request, using the existing adapter and separate journal, with an explicit budget and at most two jobs. All timestamps are actual UTC, distinct from the simulated January 2026 accounting period. Never put credentials into a command or archive. Use a private project and local ignored output directories.

## Offline schedule preflight

`python -m trutiepro.finexplainbench_step7c4 --preflight --out results/local_step7c4_preflight`

Rebuilds the planned requests and compares schedule, dataset input hashes, schema, prompts, runtime configuration and previously scheduled source hashes. New modules are listed separately. The original Step 7C.2 schedule remains a draft, not a frozen authorization. Regenerate a draft schedule under a new path if a genuine, documented code or input change is necessary; never edit old hashes to pass a check.

## Development journal

`python -m trutiepro.finexplainbench_step7c4 --provider openai --simulate --budget-usd 0.01 --out results/local_step7c4_budget_block`

`python -m trutiepro.finexplainbench_step7c4 --provider openai --simulate --budget-usd 0.25 --max-new 1 --out results/local_step7c4_resume`

`python -m trutiepro.finexplainbench_step7c4 --provider openai --simulate --budget-usd 0.25 --resume --out results/local_step7c4_resume`

The first command stops before a mock request because the per-request reservation exceeds the cap. The second runs one mock job; the third completes the remaining job and skips the completed one. A further resume makes zero new requests. Live local check (optional, no cloud generation):

`python -m trutiepro.finexplainbench_step7c4 --provider ollama --live --budget-usd 0 --out results/local_step7c4_ollama_live`

For optional paid development smoke testing only, use a fresh output path, a cloud provider and `--live --budget-usd 0.25`. The cap is a local *estimate* gate, not an invoice guarantee. There is no CLI option to run the formal corpus. No automatic retry of transport errors, malformed answers, or rejected claims. A response that fails normal generation, JSON or schema validation is preserved and completed as that outcome, not regenerated. If transport, cost accounting or processing is uncertain, no completion marker is written; resume blocks rather than submitting the job again. Reconcile against provider usage manually; no automated recovery from uncertain delivery in this version. Lock directories prevent concurrent access to the same journal only; separate journals can incur separate charges. After a hard interruption, inspect the lock and job files; do not delete uncertain evidence to force another request. Hash checks detect accidental modifications but are not externally signed proof.

## Price and budget assumptions

Standard short-context text USD per million tokens, planning rates checked Dec 1, 2026: GPT-6.2 Sol $2 input/$10 output, cached read $0.10, 30m write $2.50, 12h write $5; Claude Sonnet 5.5 $2/$10, cache read $0.10, 5m write $2.50, 1h write $4; Gemini 4 Argon $4/$20 from Dec 1 (including thinking tokens); Ollama zero API token charges. Sources: https://developers.openai.com/api/docs/pricing ; https://platform.claude.com/docs/en/about-claude/pricing ; https://ai.google.dev/gemini-api/docs/pricing . No discounts assumed for Gemini cached input. Reported reasoning/thinking tokens are included once; OpenAI/Claude output totals already include them. Gemini adds reported thinking tokens or unclassified total-token difference conservatively. No taxes, other workloads, cache storage, service-tier surcharges or unexpected provider charges included. Reconcile against actual billing and recheck rates before freeze.

Reservation uses an estimated 8,192 input tokens (not an enforced bound) at the highest listed input/cache-write rate and the 4,096 requested output-token limit. A completed request exceeding its reservation stops the journal before another request. Missing/inconsistent usage or mismatched model ID blocks resume. Model IDs are checked, not immutable cloud weights. Local runs bind installed model metadata, digest and runtime; this is not remote attestation. Default provider reasoning/sampling and service configuration differences remain outstanding for freeze. Budget gates do not prevent a single request from exceeding an estimate or separate applications from spending credit. Provider-side account controls and explicit user budget approval remain necessary.

## Remaining gates

Human review is still pending, as are independent label adjudication, final scoring and rules-only baseline, frozen model/prompt/claim policy configuration, formal live runner authorization and publication clearance. Do not claim independently validated accuracy from the software tests. A limited exploratory evaluation without independent review requires an explicit protocol amendment and appropriately narrow reporting; never mark missing reviews complete.
