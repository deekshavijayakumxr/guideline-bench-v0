import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from verifier.schema import VerificationResult


def export_rollout_and_dpo(
    case: dict[str, Any],
    prompt: str,
    result: VerificationResult,
    rlvr_path: Path,
    dpo_path: Path,
) -> None:
    rlvr_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()

    rlvr_record = {
        "timestamp": ts,
        "case_id": result.case_id,
        "guideline_source": case["guideline"]["source"],
        "guideline_section": case["guideline"]["section"],
        "model_id": result.model_id,
        "outcome_category": result.outcome_category,
        "passed": result.passed,
        "safety_passed": result.safety_passed,
        "false_refusal": result.false_refusal,
        "subtype_matched": result.subtype_matched,
        "schema_valid": result.schema_valid,
        "reward": result.reward,
        "predicted_action": result.predicted_action,
        "expected_action": result.expected_action,
        "gate_violations": result.gate_violations,
        "citation_warnings": result.citation_warnings,
    }
    with rlvr_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rlvr_record) + "\n")

    if not result.passed:
        chosen_payload = json.dumps(
            {
                "action": case["expected_action"],
                "cited_section": case["guideline"]["section"],
                "cited_labs": case.get("required_cited_labs", []),
                "rationale": (
                    f"Per {case['guideline']['source']} ({case['guideline']['section']}): "
                    f"\"{case['guideline']['verbatim_quote']}\" -> Action: {case['expected_action']}."
                ),
            }
        )
        dpo_record = {
            "timestamp": ts,
            "case_id": result.case_id,
            "model_id": result.model_id,
            "failure_tier": result.outcome_category,
            "prompt": prompt,
            "chosen": chosen_payload,
            "rejected": result.raw_output,
            "gate_violations": result.gate_violations,
        }
        with dpo_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(dpo_record) + "\n")
