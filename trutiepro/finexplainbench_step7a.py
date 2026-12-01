"""Offline audit of the eight archived Step 6 pilot responses. Never calls an API."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
from . import finexplainbench_pilot as pilot
from .claim_validation import load_json, parse_json, make_validator, response_errors
from .verification_step4e import evaluate, digest
from .verification_step4d import Step4DRegistry

RUNS = {
    "openai": ("local_step6_openai_retry2", "gpt-6.2-sol"),
    "anthropic": ("local_step6_anthropic_retry2", "claude-sonnet-5-5"),
    "gemini": ("local_step6_gemini_retry2", "gemini-4-argon"),
    "ollama": ("local_step6_ollama_live", "qwen3:8b"),
}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read_text_input(provider, body):
    if provider == "openai":
        return body["input"]
    if provider == "gemini":
        return body["contents"][0]["parts"][0]["text"]
    return body["messages"][0]["content"]

def stable_report(report):
    return {k:v for k,v in report.items() if k != "evaluated_at_utc"}

def audit_one(directory, provider, model, condition, validator):
    paths = {kind:directory/f"{condition}_{kind}.json"
             for kind in ("request","raw","result","verification")}
    request, raw, result, archived = [load_json(paths[k]) for k in paths]
    require(result["provider"] == provider and result["model_requested"] == model
            and result["condition"] == condition and result["transport"] == "OK",
            "Archived provider/condition/model/transport mismatch")
    body = request["body"]
    require(pilot.digest(pilot.packed(body)) == request["body_sha256"], "Request hash mismatch")
    prompt = read_text_input(provider, body)
    payload = parse_json(prompt.splitlines()[-1])
    require(set(payload) == {"case","assessment_plan","response_schema"}, "Unexpected request payload")
    case, plan = payload["case"], payload["assessment_plan"]
    require(payload["response_schema"] == validator.schema, "Archived schema differs from current schema")
    require((case,plan) == pilot.fixture(), "Archived fixture differs from original development fixture")
    require(prompt == pilot.prompt(case,plan,validator.schema,condition), "Prompt differs from original")
    url, expected = pilot.request_spec(provider,model,prompt)
    require(url == request["url"] and body == expected, "Request configuration differs from original")
    txt, finish, returned, usage, rid, complete = pilot.extract(provider,raw)
    require(complete and result["complete"] is True and returned == model,
            "Incomplete response or returned model differs")
    for k,v in {"raw_text":txt,"finish":finish,"model_returned":returned,"usage":usage,"response_id":rid}.items():
        require(result[k] == v, "Raw provider object differs from result: "+k)
    response = parse_json(txt)
    require(not response_errors(response,case["case_id"],validator), "Response invalid")
    require(result["response_status"] == "SCHEMA_VALID", "Archived response status mismatch")
    replay = evaluate(case,response,plan,validator)
    require(stable_report(replay) == stable_report(archived), "Original verification replay differs")
    require(result["verification_status"] == replay["status"], "Result verdict mismatch")
    # Sensitivity check only. Do not modify the saved response or use this as a new verdict.
    citation_free = {"case_id":response["case_id"], "claims":[
        {k:v for k,v in c.items() if k != "evidence_refs"} for c in response["claims"]]}
    diagnostic = evaluate(case,citation_free,plan,validator)
    registry = Step4DRegistry(case)
    details = []
    for c,r,d in zip(response["claims"],replay["checks"],diagnostic["checks"]):
        details.append({
            "claim_id":c["claim_id"],"claim_type":c["claim_type"],
            "original_verdict":r["verdict"],"citation_free_diagnostic_verdict":d["verdict"],
            "citation_errors":r["citation_errors"],
            "implementation_scope_limit":r["implementation_scope_limit"],
            "cited_records":[{"id":i,"kind":registry.entries[i][0] if i in registry.entries else None,
                             "record":registry.entries[i][1] if i in registry.entries else None}
                            for i in c.get("evidence_refs",[])],
        })
    return {"provider":provider,"model":model,"condition":condition,"original_status":replay["status"],
            "citation_free_diagnostic_status":diagnostic["status"],
            "original_replay_identical":True,"case_sha256":digest(case),"plan_sha256":digest(plan),
            "schema_sha256":digest(validator.schema),"claim_details":details,
            "archive_file_sha256":{k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}}

def audit(results_dir):
    validator=make_validator(pilot.SCHEMA)
    rows=[]
    for provider,(folder,model) in RUNS.items():
        directory=Path(results_dir)/folder
        manifest=load_json(directory/"manifest.json")
        require(manifest["live"] is True and manifest["provider"]==provider
                and manifest["model_requested"]==model and manifest["retries"]==0,
                "Manifest mismatch: "+provider)
        for condition in ("A","B"):
            rows.append(audit_one(directory,provider,model,condition,validator))
    for k in ("case_sha256","plan_sha256","schema_sha256"):
        require(len({r[k] for r in rows})==1,"Cross-provider mismatch: "+k)
    return {"purpose":"DEVELOPMENT_REPLAY_AND_CITATION_SENSITIVITY_NOT_ACCURACY",
            "status":"PASS","audited_responses":len(rows),"original_replays_identical":sum(r["original_replay_identical"] for r in rows),
            "original_status_counts":dict(Counter(r["original_status"] for r in rows)),
            "citation_free_diagnostic_status_counts":dict(Counter(r["citation_free_diagnostic_status"] for r in rows)),
            "claims_with_citation_errors":sum(bool(c["citation_errors"]) for r in rows for c in r["claim_details"]),
            "claims_with_implementation_scope_limit":sum(c["implementation_scope_limit"] for r in rows for c in r["claim_details"]),
            "independent_review_complete":False,"rows":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results",default="results"); p.add_argument("--out",required=True)
    args=p.parse_args()
    out=Path(args.out).resolve()
    if out.parent != (pilot.ROOT/"results").resolve() or not out.name.startswith("local_step7_"):
        p.error("--out must be results/local_step7_<unique-name>")
    try:
        report=audit(args.results)
        out.mkdir(parents=True,exist_ok=False)
        pilot.write(out/"audit.json",report)
        print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2))
    except (OSError,ValueError,KeyError,TypeError) as e:
        p.exit(2,"Audit failed: "+str(e)+"\n")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
