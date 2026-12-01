"""Step 4B additive draft: reference, multiplicity, account and cutoff checks.

This evaluator is development-only. It does not assess whole-explanation
completeness, infer matching from totals, or read hidden reference labels.
"""
import argparse
import json

from .claim_validation import load_json, make_validator, response_errors
from .evidence_registry import EvidenceRegistry, require, valid_id, valid_date
from .verification_engine import check_claim as check_4a, SUPPORTED_TYPES as TYPES_4A

TYPES_4B = frozenset(("MISSING_TARGET", "MISSING_SOURCE", "DUPLICATE_TARGET",
                     "ACCOUNT_MISMATCH", "AFTER_CUTOFF"))


class Step4BRegistry(EvidenceRegistry):
    def __init__(self, case):
        require(isinstance(case, dict), "Case must be an object")
        extra = {"reference_rules", "account_mappings"}
        super().__init__({k: v for k, v in case.items() if k not in extra})
        self.reference_rules = case.get("reference_rules", [])
        self.account_mappings = case.get("account_mappings", [])
        require(isinstance(self.reference_rules, list), "reference_rules must be a list")
        require(isinstance(self.account_mappings, list), "account_mappings must be a list")
        for rule in self.reference_rules:
            require(isinstance(rule, dict) and set(rule) == {
                "id", "reference", "expected_source_count", "expected_target_count"
            }, "Invalid reference rule fields")
            require(valid_id(rule["reference"]), "Invalid reference rule reference")
            require(all(type(rule[k]) is int and rule[k] > 0 for k in (
                "expected_source_count", "expected_target_count")), "Expected counts must be positive integers")
            self.add("reference_rule", rule)
        for mapping in self.account_mappings:
            require(isinstance(mapping, dict) and set(mapping) == {
                "id", "source_account", "target_account", "effective_from", "effective_to"
            }, "Invalid account mapping fields")
            require(valid_id(mapping["source_account"]) and valid_id(mapping["target_account"]),
                    "Invalid mapping account")
            require(valid_date(mapping["effective_from"]) and valid_date(mapping["effective_to"])
                    and mapping["effective_from"] <= mapping["effective_to"], "Invalid mapping effective dates")
            self.add("account_mapping", mapping)


def result_for(claim):
    return {"claim_id": claim["claim_id"], "claim_type": claim["claim_type"],
            "verdict": "UNVERIFIABLE", "reason": "", "computed": None,
            "citation_errors": [], "evidence_used": []}


def unresolved(result, reason):
    result["reason"] = reason
    return result


def finish(result, claim, computed, used, predicate=True, extra_wrong=()):
    used = list(dict.fromkeys(used))
    wrong = [key for key, value in computed.items() if key in claim and claim[key] != value]
    wrong += list(extra_wrong)
    unrelated = [key for key in claim.get("evidence_refs", []) if key not in used]
    result.update(computed=computed, evidence_used=used,
                  citation_errors=[f"Unrelated citation: {key}" for key in unrelated])
    if wrong or not predicate:
        result.update(verdict="CONTRADICTED",
                      reason="Incorrect fields: " + ", ".join(wrong) if wrong
                      else "Claim predicate conflicts with the scoped evidence")
    elif unrelated:
        result["reason"] = "Unrelated evidence citation blocks verification"
    else:
        result.update(verdict="VERIFIED", reason="Typed claim matches the declared scoped evidence")
    return result


def rows_for(reg, side, reference, in_scope=True):
    cutoff = reg.case["policy"]["cutoff"]
    return [row for row in reg.case[side] if row["reference"] == reference
            and (not in_scope or row["date"] <= cutoff)]


def ids(rows):
    return [row["id"] for row in rows]


def complete(reg):
    p = reg.case["policy"]
    return p["source_complete"] is True and p["target_complete"] is True


def relevant_groups(reg, source_ids, target_ids):
    return [group for group in reg.case["match_groups"]
            if set(source_ids).intersection(group["source_ids"])
            or set(target_ids).intersection(group["target_ids"])]


def reference_scope_conflict(reg, reference):
    s = ids(rows_for(reg, "source", reference, False))
    t = ids(rows_for(reg, "target", reference, False))
    groups = relevant_groups(reg, s, t)
    return any(not set(g["source_ids"]).issubset(s)
               or not set(g["target_ids"]).issubset(t) for g in groups)


def check_reference(reg, claim, result):
    ref = claim["reference"]
    p = reg.case["policy"]
    selected = [reg.get(key, side) for side in ("source", "target") for key in claim[side+"_ids"]]
    if any(row["reference"] != ref for row in selected):
        return finish(result, claim, {}, ids(selected), extra_wrong=("reference",))
    if not complete(reg):
        return unresolved(result, "Complete source and target snapshots required")
    rules = [r for r in reg.reference_rules if r["reference"] == ref]
    if len(rules) != 1:
        return unresolved(result, "Unique authoritative reference multiplicity rule required")
    rule = rules[0]
    if reference_scope_conflict(reg, ref):
        return unresolved(result, "Declared group conflicts with same-reference matching scope")
    s, t = rows_for(reg, "source", ref), rows_for(reg, "target", ref)
    used = ids(s)+ids(t)+[p["id"], rule["id"]]+[g["id"] for g in relevant_groups(reg, ids(s), ids(t))]
    if any(row["date"] > p["cutoff"] for row in selected):
        return finish(result, claim, {}, used+ids(selected), extra_wrong=("out-of-scope record",))
    typ = claim["claim_type"]
    computed = {"reference": ref, "eligible_source_ids": ids(s), "eligible_target_ids": ids(t),
                "observed_source_count": len(s), "observed_target_count": len(t)}
    if typ == "MISSING_TARGET":
        if len(s) != rule["expected_source_count"]:
            return unresolved(result, "Present-side multiplicity does not establish expected source scope")
        wrong = ["source_ids"] if set(claim["source_ids"]) != set(ids(s)) else []
        return finish(result, claim, computed, used, bool(s) and not t, wrong)
    if typ == "MISSING_SOURCE":
        if len(t) != rule["expected_target_count"]:
            return unresolved(result, "Present-side multiplicity does not establish expected target scope")
        wrong = ["target_ids"] if set(claim["target_ids"]) != set(ids(t)) else []
        return finish(result, claim, computed, used, bool(t) and not s, wrong)
    if len(s) != rule["expected_source_count"]:
        return unresolved(result, "Source multiplicity does not establish expected duplicate scope")
    for g in relevant_groups(reg, ids(s), ids(t)):
        if len(g["target_ids"]) > rule["expected_target_count"]:
            return unresolved(result, "Authorized group size conflicts with expected target multiplicity")
    computed.update(observed_count=len(t), expected_count=rule["expected_target_count"])
    wrong = [side+"_ids" for side, rows in (("source", s), ("target", t))
             if set(claim[side+"_ids"]) != set(ids(rows))]
    return finish(result, claim, computed, used,
                  len(t) >= 2 and len(t) > rule["expected_target_count"], wrong)


def check_account(reg, claim, result):
    p = reg.case["policy"]
    sids, tids = claim["source_ids"], claim["target_ids"]
    if len(sids) != 1 or len(tids) != 1 or not complete(reg):
        return unresolved(result, "Complete snapshots and one-to-one account scope required")
    groups = relevant_groups(reg, sids, tids)
    if len(groups) != 1 or groups[0]["source_ids"] != sids or groups[0]["target_ids"] != tids:
        return unresolved(result, "Unique authorized one-to-one group required")
    s, t = reg.get(sids[0], "source"), reg.get(tids[0], "target")
    if s["date"] > p["cutoff"] or t["date"] > p["cutoff"]:
        return unresolved(result, "Record outside declared cutoff")
    mappings = [m for m in reg.account_mappings if m["source_account"] == s["account"]
                and m["effective_from"] <= s["date"] <= m["effective_to"]]
    if len(mappings) != 1:
        return unresolved(result, "Unique effective mapping on source transaction date required")
    m = mappings[0]
    return finish(result, claim,
                  {"expected_account": m["target_account"], "target_account": t["account"]},
                  [s["id"], t["id"], p["id"], groups[0]["id"], m["id"]],
                  m["target_account"] != t["account"])


def check_cutoff(reg, claim, result):
    p = reg.case["policy"]
    if len(claim["source_ids"]) != 1 or not complete(reg):
        return unresolved(result, "Complete snapshots and one source record required")
    s = reg.get(claim["source_ids"][0], "source")
    ref = s["reference"]
    if len(rows_for(reg, "source", ref, False)) != 1 or reference_scope_conflict(reg, ref):
        return unresolved(result, "Unambiguous same-reference cutoff scope required")
    rules = [r for r in reg.reference_rules if r["reference"] == ref]
    if len(rules) != 1:
        return unresolved(result, "Unique authoritative reference rule required for cutoff scope")
    targets = rows_for(reg, "target", ref, False)
    wrong = ["target_ids"] if set(claim["target_ids"]) != set(ids(targets)) else []
    computed = {"source_date": s["date"], "cutoff_date": p["cutoff"],
                "in_scope_target_ids": ids(rows_for(reg, "target", ref))}
    return finish(result, claim, computed, [s["id"], p["id"], rules[0]["id"]]+ids(targets)+[g["id"] for g in relevant_groups(reg, [s["id"]], ids(targets))],
                  s["date"] > p["cutoff"] and not computed["in_scope_target_ids"], wrong)


def check_claim(reg, claim):
    if claim["claim_type"] in TYPES_4A:
        return check_4a(reg, claim)
    result = result_for(claim)
    errors = reg.reference_errors(claim)
    if errors:
        result["citation_errors"] = errors
        return unresolved(result, "Unresolved or wrong-side record/citation reference")
    typ = claim["claim_type"]
    if typ in {"MISSING_TARGET", "MISSING_SOURCE", "DUPLICATE_TARGET"}:
        return check_reference(reg, claim, result)
    if typ == "ACCOUNT_MISMATCH":
        return check_account(reg, claim, result)
    if typ == "AFTER_CUTOFF":
        return check_cutoff(reg, claim, result)
    return unresolved(result, "NOT_IMPLEMENTED_IN_STEP_4B")


def evaluate(case, response, validator):
    reg = Step4BRegistry(case)
    errors = response_errors(response, case["case_id"], validator)
    return {"case_id": case["case_id"], "status": "INVALID_RESPONSE" if errors else "DEVELOPMENT_ONLY",
            "structural_errors": errors, "checks": [] if errors else [check_claim(reg,c) for c in response["claims"]],
            "accepted": False, "completeness_evaluated": False,
            "reason": "Full-explanation acceptance and completeness not implemented in Step 4B"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--response", required=True)
    parser.add_argument("--schema", default="benchmarks/protocol/CLAIM_SCHEMA.json")
    args = parser.parse_args()
    try:
        result = evaluate(load_json(args.case), load_json(args.response), make_validator(args.schema))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Input/JSON error: {exc}\n")
    print(json.dumps(result, indent=2))
    return 1 if result["status"] == "INVALID_RESPONSE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
