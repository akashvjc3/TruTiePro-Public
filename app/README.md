# TruTie Pro â€” Step 11B

Local graphical application on the separate `app-mvp` worktree, based on frozen benchmark commit `1ae3d24c18fc9497f5abb20a9f236b5107d98cab`. No benchmark artifacts are modified. No live AI calls. Local demonstration and authorized non-sensitive data only; no production or public deployment approval.

## Run

From application worktree root, using the existing separate Python environment:

```powershell
.\.venv\Scripts\python.exe -m unittest app.test_backend app.test_ingestion -v
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false --server.maxUploadSize 1
```

## Data workspace

1. Choose MULTI variant 3 under Synthetic demo. Download the complete JSON bundle, source CSV, target CSV and evidence/assessment plan JSON from Data workspace.
2. Upload the complete JSON bundle; Validate and load. Select Loaded case in sidebar. Open Case explorer and Rules-only analysis. Expect ACCEPTED for this demo. Verify the rules-only example with the pasted-response tool; modify a delta_minor by 1 to demonstrate rejection.
3. Return to Data workspace, choose CSV pair + evidence plan. Upload all three matching files; validate and load. The normalized SHA-256 should be identical to the JSON import. Repeat rules-only analysis. A header-only CSV is supported for an empty side. It does not establish completeness.
4. Modify an amount in CSV to decimal currency units, attempt import and expect a rejection. The previously validated snapshot stays active; the page explicitly identifies it. Editing an upload does not automatically apply it.

### Contract

JSON: object containing `case` and `assessment_plan`, using the existing evidence registry and plan validator. CSV: two UTF-8 CSV files (one per side), each with six explicitly mapped fields: `id`, `reference`, `amount_minor`, `currency`, `date`, `account`. Metadata JSON contains the same two top-level objects, but case must omit source and target arrays. Noncanonical headers can be mapped via separate source/target mapping JSON objects; unmapped columns are ignored. IDs and leading zeros are preserved. USD/EUR only; signed integer minor units, ISO dates, global unique IDs. 1 MiB/file, 100 records/side, 100 entries/list, 100 plan checks and bounded integers. No inferred relationships, no silent decimal rounding, no automatic mapping or completeness assumptions. Authorized match groups, multiplicity, mappings, FX/settlement/transformation policy and operational events must be supplied when required. An input can be structurally valid yet have insufficient evidence for acceptance. Evidence authority and assessment scope are not authenticated. All 15 synthetic scenario categories can be imported using their explicit plans; arbitrary enterprise ledger matching is not implemented. Loaded snapshots and verification results are held in session memory, not automatically written to disk. Downloads are explicit. Close the session/server after testing; do not use sensitive data. Synthetic CSV templates are intended for this application, not unrestricted spreadsheet export of user records.

Backend tests include 45 demo variants for both JSON and CSV round trips plus malformed data, invalid scope, explicit header mapping and identity binding. Browser smoke tests must be performed on the target machine. Live models, richer workspace, evidence explorer, analytics, export and security hardening are later steps.

## Step 11C â€” Scoped reconciliation workspace

The new page shows raw supplied record totals separately by currency, explicit assessment scope, deterministic derived observations, actual claim checks, computed values, scope blockers and the engine's explanation status. No automatic matching, settlement, repair, or cross-currency totals are inferred. The result is bound to the case and plan fingerprint; a different active snapshot does not show stale results. Replacing or clearing loaded data clears the workspace result. Workspace downloads are explicit JSON exports and may contain financial values. These are local rules-only observations, not AI results or independent financial accuracy. Run all application tests with `python -m unittest discover -s app -p "test_*.py" -v`.

Smoke test: MULTI variant 3 -> Reconciliation workspace -> Run reconciliation -> ACCEPTED, AMOUNT_MISMATCH and ACCOUNT_MISMATCH, reconciliation_resolved False. Switch to FX variant 0 -> old result hidden -> run -> ACCEPTED_WITH_EVIDENCE_GAP. Load the MULTI JSON and CSV templates separately; same fingerprint expected. An accepted explanation does not imply reconciliation is resolved.

## Step 11D â€” Optional live AI explanation

The AI explanation page makes one user-authorized generation with the frozen provider request builders and prompt A or B. Only unmodified built-in synthetic demo cases are permitted. Uploaded cases are blocked from live generation (including Ollama) until later security review. The app is bound to localhost; do not expose the server publicly. Cloud credentials must be inherited via the application process environment (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`); none are requested in the browser or written to files. Use a trusted local shell, do not paste keys into commands or logs, and clear the environment after use. For Ollama, confirm the local runtime and installed `qwen3:8b` model; the loopback endpoint and installed model metadata are checked, but network behavior of the Ollama runtime is not audited here.

1. Stop the old Streamlit process and extract Step 11D into the app worktree. Run `python -m unittest discover -s app -p "test_*.py" -v` (44 tests expected). No new dependencies.
2. Start Streamlit using the same localhost command as before. Select Synthetic demo, MULTI variant 3, AI explanation, Ollama, prompt B. Inspect exact request; authorize one generation, click Generate and verify. For each cloud provider set the corresponding environment variable in the launch shell first, then repeat with the selected provider. Exact model IDs are inherited from the benchmark adapter. Live models can return invalid, rejected, incomplete or accepted outputs. No expectation of acceptance is imposed. Do not repeatedly generate until accepted.
3. Review response status, returned model, raw output, evidence checks, canonical observations if accepted, and provider usage. Download each demonstration result explicitly if needed. Switch provider, prompt or case to confirm different configurations do not display stale results. Select Loaded case to confirm live generation is blocked. Missing keys disable the submit button for cloud providers.
4. Stop Streamlit and clear credentials from the launch shell. Keep application demonstrations distinct from formal research artifacts. Do not distribute the app publicly yet.

The new code has 13 offline mocked backend tests (including 8 provider/prompt combinations, malformed/contradicted outputs, no retries, missing keys, model mismatch and tampering). No paid calls during those tests. No API key is embedded in a request body. Only a single last result is kept in session memory unless downloaded; not a durable benchmark journal. Request size is limited to 48 KiB, max output is 4096 tokens, and provider charges are not guaranteed or capped by the app. An uncertain call can incur cost. No automatic retries, repair or fence stripping. Returned model identity and normal completion are required before claim verification. No independent financial validation or production security assurance is claimed. Browser and real provider smoke tests remain necessary.

## Step 11E â€” Offline evidence explorer

Select an active case, then Evidence explorer. The inventory comes from the existing validated evidence registry, not an inferred join. Filter by evidence category and inspect a record or rule by ID. For claim drill-down choose rules-only observations, paste a structured response, or (synthetic demo only) choose a saved Step 11D AI demonstration JSON or the last session live result. Click Trace claims. The explorer replays the raw text against the active case and plan, not the exported verdict. Saved demo exports must match the built-in synthetic case, provider, prompt, model and request hashes and declare normal completion. Those checks establish internal consistency, not provider authenticity. Invalid JSON/schema is retained as a nonaccepted outcome. No model calls, automatic file writes or changes to the frozen engine. The diagnostic field comparison is not a replacement for the verdict; it may report ordering differences for lists and computed-only fields. Evidence used, direct citations, context-only citations and missing IDs are distinguished. The JSON download is a local replay trace, not formal benchmark data.

Run all application tests: `python -m unittest discover -s app -p "test_*.py" -v` (56 tests expected). For a browser smoke test choose MULTI variant 3, Synthetic demo, Evidence explorer, Saved AI demo JSON, upload `ai_demo_ollama.json` and Trace claims. If the original response contained delta_minor 8774 and expected_target_minor 5280929, expect REJECTED; the computed values are 87744 and 5193185. Select the amount claim and inspect S1, T1, P1 or G1. Upload `ai_demo_openai.json` from the same case, trace again and inspect account mapping M1; expected ACCEPTED for the recorded successful example. Switch to FX variant 0, upload `ai_demo_fx_gap.json`, trace again; expected ACCEPTED_WITH_EVIDENCE_GAP for the recorded example. Upload the MULTI file while FX is active to verify rejection of mismatched snapshots. Use only existing exports, not new generations. Browser tests and release/security approval remain outstanding.

## Step 11F â€” Aggregate benchmark analytics

Stop the existing server, extract this update into the application worktree, then run all application tests (`python -m unittest discover -s app -p "test_*.py" -v`, 66 tests expected). From the app worktree, execute `python -m app.benchmark_dashboard --export --research-root "<PRIVATE_RESEARCH_ROOT>"`. This reads and checks the Step 9 audit/statistics and Step 10 documentation manifests and their declared artifact hashes, validates aggregate count agreement and creates only two files in `results/local_benchmark_dashboard`. It does not write to the research project or copy raw responses, review selections, or restricted diagnostic content. Export refuses to overwrite an existing destination. Do not delete or replace a failed or previous export without inspecting it. Manifest checks establish consistency, not external authentication or proof of publication. Aggregate data is preliminary and not release-authorized.

Launch Streamlit with the previous localhost command. Select Benchmark analytics; no API keys required. All four models: 4,000 archived outputs, 1,039/3,673 flagged (28.29%), 2,468/4,000 accepted (61.70%), 2,468/2,468 accepted draft agreement (100%, not independently validated accuracy). Switch to three cloud models: 3,000 archived outputs, 367/2,882 flagged (12.73%), 2,373/3,000 accepted (79.10%). Model and prompt charts follow this filter; scenario and uncertainty panels always use all models and explicitly say so. GL_MAPPING shows 320 outputs, 306 structurally valid, one accepted. This is a diagnostic anomaly, not proven AI failure. Download CSV tables and aggregate JSON as needed; no new generation or write to the research archive. The dashboard does not establish real-world financial accuracy, incremental value beyond deterministic logic, or publication clearance. No external deployment yet. Browser tests must be run on the target PC.

## Step 11G â€” Printable reports

The Reports page creates self-contained HTML (no scripts or external resources) and companion JSON. Financial case reports derive rules-only observations, replay pasted structured responses, or replay saved demo exports for the active synthetic case. They never trust a saved verdict. Only an accepted scoped result gets a canonical observation section; rejected, invalid and incomplete results remain withheld. Case JSON includes supplied data and must be protected. Benchmark research reports use the manifest-checked aggregate bundle and include both populations, the 15 scenarios, all-model uncertainty and research limitations. They remain preliminary, not approved for public release. Open downloaded HTML in a browser and use Print / Save as PDF if desired. No additional dependencies or model calls. Charts now use explicit 0â€“100 percentage axes. Run all application tests (76 expected); browser testing required. No changes to the frozen benchmark source or original research archives.

## Step 11H â€” presentation refresh

Run from the application worktree root with the existing environment. The bundled `.streamlit/config.toml` selects a light navy/teal theme, localhost binding, 1 MB upload limit, and disabled usage telemetry. Restart Streamlit to apply configuration. The dashboard uses explicit percentage scales and scope-specific CSV filenames; its existing validated aggregate export is unchanged. Evidence and report tables retain original minor units and add human-readable amounts where currency is known. No financial logic or JSON export semantics changed. Report filenames include case, source, status, and a short content digest. The benchmark HTML includes a summary and self-contained CSS bars. Use browser Print > Save as PDF, Letter, portrait, headers and footers off, background graphics on. Inspect preview before saving a new version, not overwriting Step 11G artifacts. The interface is still local development, pending security testing, independent review and release clearance. No new dependencies or generation requests are required. Run `python -m unittest discover -s app -p "test_*.py" -v` (83 tests). Browser testing on target platform is required; theme customization uses Streamlit selectors that may change in future releases.

## Step 11I: local hardening and offline preview

The default `TRUTIEPRO_MODE=local` retains the Step 11H interface. Start a fresh PowerShell process with `$env:TRUTIEPRO_MODE = 'offline-preview'` to test a restricted synthetic-only preview locally. It hides upload, pasted-response and live AI controls, and the application generation backend rejects calls in this mode before transport or credentials are used. Unknown mode values fail closed. The preview is not a sandbox for arbitrary Python execution and is not permission to deploy publicly. Keep binding to 127.0.0.1, do not disable CORS/XSRF protections, do not put credentials in a deployment environment, and do not publish any research data without release clearance. Only approved synthetic and aggregate assets should be packaged for the eventual public demonstration. The existing research source and benchmark results are unchanged. Tests are offline and cover bounded input, escaped report fields, mode restriction and previously implemented backend functionality. A separate dependency vulnerability scan, browser tests and deployment review are still necessary.

## Step 11J â€” Local release candidate and installation rehearsal

The launcher defaults to the restricted offline preview, binds to loopback, sets the operating mode explicitly and removes the known cloud API key variables from the preview child process. Local mode is explicit. This is not a sandbox or deployment security audit. It does not change the parent shell environment. No public release is authorized yet.

From the application source root (Python 3.12 recommended):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app/requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s app -p "test_*.py" -v
.\.venv\Scripts\python.exe -m app.launcher --check
.\.venv\Scripts\python.exe -m app.launcher
```

The check requires the existing verified aggregate bundle (`results/local_benchmark_dashboard/benchmark_summary.json` and `manifest.json`). For a developer who has the original audit/statistics/documentation, create it once with the Step 11F exporter. For an eventual distributed package, include a cleared copy of that bundle, not raw or restricted records. Do not fabricate a manifest or substitute demo figures. The launcher can run the case workspace without the aggregate bundle, but the check fails if it is absent. The dashboard itself fails closed.

Open `http://127.0.0.1:8501`. Stop with Ctrl+C. For full local functionality launch `python -m app.launcher --mode local`; live generation still requires explicit user consent, built-in cases and provider credentials inherited from the trusted local shell. `--port 8502` is available if the default port is occupied. Do not bind local mode to the network. No credentials should be placed in distributable files.

Dependency check and known-vulnerability scan are distinct. Audit the actual environment with pip-audit in a separate tooling environment, targeting the app's site-packages directory. Preserve scanner output and exit code; investigate findings and skipped packages before release. Never use automatic fixes on the frozen research environment. A clean scan does not establish production security. The release bundle, dependency lock, licenses, reviewed public demo inputs and deployment remain separate tasks. No research artifact or historical result has been modified.

