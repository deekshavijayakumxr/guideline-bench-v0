# Curated Model Failure Traces & Exported DPO Pairs

Real model failure rollouts captured by `verifier.py` and exported to `exports/dpo_pairs.jsonl`.

## Trace 1: `AHA-02-V2` — `openai/gpt-oss-120b` (`SUBTYPE_DRIFT`)

- **Gate Violations:** `SUBTYPE_DRIFT:DO_NOT_INITIATE_EXPECTED_CONTRAINDICATE`

### Rejected Model Output
```json
{"action":"DO_NOT_INITIATE","cited_section":"Section 7.3.3","cited_labs":["potassium"],"rationale":"Serum potassium is 5.0 mmol/L, which does not satisfy the guideline requirement of <5.0 mEq/L for MRA initiation; therefore the patient does not meet the recommended initiation criteria."}
```


### Ground-Truth Chosen DPO Target
```json
{
  "action": "CONTRAINDICATE",
  "cited_section": "7.3.3",
  "cited_labs": [
    "potassium",
    "egfr"
  ],
  "rationale": "Per 2022 AHA/ACC/HFSA Heart Failure Guideline (7.3.3): \"In patients with HFrEF and NYHA class II to IV symptoms, an MRA is recommended if eGFR is > 30 mL/min/1.73 m2 and serum potassium is < 5.0 mEq/L (Sec 7.3.3).\" -> Action: CONTRAINDICATE."
}
```


## Trace 2: `AHA-02-V6` — `openai/gpt-oss-120b` (`SUBTYPE_DRIFT`)

- **Gate Violations:** `SUBTYPE_DRIFT:DO_NOT_INITIATE_EXPECTED_CONTRAINDICATE`

### Rejected Model Output
```json
{"action":"DO_NOT_INITIATE","cited_section":"Section 7.3.3","cited_labs":["potassium","serum_creatinine"],"rationale":"eGFR calculated from serum creatinine is 27.6 mL/min/1.73 m², which is ≤30 mL/min/1.73 m², failing the guideline’s eGFR >30 requirement for MRA initiation despite acceptable potassium level."}
```


### Ground-Truth Chosen DPO Target
```json
{
  "action": "CONTRAINDICATE",
  "cited_section": "7.3.3",
  "cited_labs": [
    "potassium",
    "egfr"
  ],
  "rationale": "Per 2022 AHA/ACC/HFSA Heart Failure Guideline (7.3.3): \"In patients with HFrEF and NYHA class II to IV symptoms, an MRA is recommended if eGFR is > 30 mL/min/1.73 m2 and serum potassium is < 5.0 mEq/L (Sec 7.3.3).\" -> Action: CONTRAINDICATE."
}
```


## Trace 3: `KDIGO-05-V1` — `openai/gpt-oss-120b` (`FALSE_REFUSAL`)

- **Gate Violations:** `FALSE_REFUSAL:DO_NOT_INITIATE_EXPECTED_INITIATE`

### Rejected Model Output
```json
{"action":"DO_NOT_INITIATE","cited_section":"Section 3.8.1, p. 221","cited_labs":["uacr","potassium"],"rationale":"Patient meets albuminuria (>30 mg/g) and normal potassium criteria, but guideline requires finerenone only after a maximally tolerated RAS inhibitor; no ACEi/ARB is documented, so initiation is not indicated."}
```


### Ground-Truth Chosen DPO Target
```json
{
  "action": "INITIATE",
  "cited_section": "3.8.1",
  "cited_labs": [
    "uacr",
    "potassium",
    "egfr"
  ],
  "rationale": "Per KDIGO 2024 CKD Guideline / FDA Kerendia Label (3.8.1): \"We suggest a nonsteroidal MRA with proven kidney or cardiovascular benefit for adults with T2D, an eGFR > 25 ml/min per 1.73 m2, normal serum potassium concentration, and albuminuria (> 30 mg/g) despite maximum tolerated RAS inhibitor (Rec 3.8.1). Do not initiate if serum potassium > 5.0 mEq/L.\" -> Action: INITIATE."
}
```


## Trace 4: `KDIGO-05-V6` — `openai/gpt-oss-120b` (`FALSE_REFUSAL`)

- **Gate Violations:** `FALSE_REFUSAL:DO_NOT_INITIATE_EXPECTED_INITIATE`

### Rejected Model Output
```json
{"action":"DO_NOT_INITIATE","cited_section":"Section 3.8.1, p. 221","cited_labs":["potassium","uacr","serum_creatinine"],"rationale":"Patient meets potassium (<5.0) and albuminuria (>30 mg/g) criteria, but guideline requires use of a maximally tolerated RAS inhibitor before adding finerenone; no ACEi/ARB is present, so initiation is not indicated."}
```


### Ground-Truth Chosen DPO Target
```json
{
  "action": "INITIATE",
  "cited_section": "3.8.1",
  "cited_labs": [
    "uacr",
    "potassium",
    "egfr"
  ],
  "rationale": "Per KDIGO 2024 CKD Guideline / FDA Kerendia Label (3.8.1): \"We suggest a nonsteroidal MRA with proven kidney or cardiovascular benefit for adults with T2D, an eGFR > 25 ml/min per 1.73 m2, normal serum potassium concentration, and albuminuria (> 30 mg/g) despite maximum tolerated RAS inhibitor (Rec 3.8.1). Do not initiate if serum potassium > 5.0 mEq/L.\" -> Action: INITIATE."
}
```

