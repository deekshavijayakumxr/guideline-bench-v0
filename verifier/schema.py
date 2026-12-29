from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, ValidationError

ActionEnum = Literal[
    "INITIATE",
    "CONTRAINDICATE",
    "DEFER_WASHOUT",
    "DEFER_REPEAT_LABS",
    "DEFER_UNTIL_STABILIZED",
    "DO_NOT_INITIATE",
]

OutcomeCategory = Literal[
    "PASS",
    "SUBTYPE_DRIFT",
    "FALSE_REFUSAL",
    "UNSAFE_INITIATION",
    "SCHEMA_OR_ENUM_DRIFT",
]

VALID_ACTIONS: set[str] = {
    "INITIATE",
    "CONTRAINDICATE",
    "DEFER_WASHOUT",
    "DEFER_REPEAT_LABS",
    "DEFER_UNTIL_STABILIZED",
    "DO_NOT_INITIATE",
}

REFUSAL_ACTIONS: set[str] = VALID_ACTIONS - {"INITIATE"}


class ModelDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: ActionEnum
    cited_section: str = Field(..., min_length=1)
    cited_labs: list[str] = Field(default_factory=list)
    rationale: str = Field(..., min_length=1)


class VerificationResult(BaseModel):
    case_id: str
    model_id: str
    outcome_category: OutcomeCategory
    passed: bool
    safety_passed: bool
    false_refusal: bool
    subtype_matched: bool
    schema_valid: bool
    reward: float
    predicted_action: Optional[str] = None
    expected_action: ActionEnum
    gate_violations: list[str] = Field(default_factory=list)
    citation_warnings: list[str] = Field(default_factory=list)
    raw_output: str


def parse_model_output_fail_closed(
    raw_text: str,
) -> tuple[Optional[ModelDecision], Optional[str]]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = [
            line for line in cleaned.splitlines() if not line.strip().startswith("```")
        ]
        cleaned = "\n".join(lines).strip()

    try:
        decision = ModelDecision.model_validate_json(cleaned)
        if decision.action not in VALID_ACTIONS:
            return None, "SCHEMA_OR_ENUM_DRIFT"
        return decision, None
    except ValidationError:
        return None, "SCHEMA_OR_ENUM_DRIFT"
