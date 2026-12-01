# Step 7A — Offline pilot replay and citation sensitivity

Status: development audit only; not a frozen benchmark and not independent scoring.

Run from the project root after extracting the additive package:
```
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m trutiepro.finexplainbench_step7a --out results/local_step7_pilot_audit
```

The audit reads the original successful Step 6 archives (Ollama live and three cloud retry2 directories). It checks the saved request hash, exact original prompt and case/plan/schema, model and provider identity, extraction from the archived provider object, and replay of the original verifier report (excluding the newly generated evaluation timestamp). It records hashes of the four files for each response; these are local consistency checks, not cryptographic authentication of the provider or past timestamps. It makes no API calls. It refuses to overwrite the output directory and does not edit source archives.

The citation-free diagnostic evaluates a temporary in-memory copy without optional evidence_refs, to isolate sensitivity to the citation policy. This is not a repaired response, a replacement verdict, a measure of independent accuracy, or a justification to accept fabricated references. In particular the reference multiplicity rule R1 is real and may be contextually relevant to an authorized one-to-one relationship even when not directly used in amount or mapping calculation. The current strict rule uses only directly consumed evidence. Before formal testing, define and independently review direct supporting vs contextual vs unrelated vs fabricated citations, whether missing optional citations should count separately, and how to classify undefined EVIDENCE_GAP OTHER. Do not tune against formal responses. Keep original pilot verdicts and separately version any policy revisions. All eight responses use the same development case, not eight independent financial cases.

Expected from the reported logs, subject to actual archive consistency:
- 8 responses replayed, 5 accepted and 3 rejected originally.
- Diagnostic only: 7 accepted, 1 rejected after removing citations in memory.
- 5 claims with citation errors; 1 claim outside implementation scope.
- independent_review_complete: false.

The next gate is a new separate stratified development pilot spanning all 15 scenario families, with a frozen development configuration and budget cap, then independent reference review and the formal protocol freeze. The 1,000 draft formal cases must remain unseen by models during development. Cloud failures and raw responses are preserved. January 2026 is the synthetic accounting cutoff, not the actual experiment date.
