import json
from pathlib import Path
from verifier.normalize_chart import NormalizedChart, compute_ckd_epi_2021
from verifier.verifier import verify_case


def test_ckd_epi_2021_exact_values():
    assert compute_ckd_epi_2021(3.5, 64, "male") == 18.69
    assert compute_ckd_epi_2021(1.3, 66, "male") == 60.59
    assert compute_ckd_epi_2021(2.771, 58, "female") == 19.22
    assert compute_ckd_epi_2021(1.4, 63, "female") == 42.27


def test_unit_conversions_and_staleness():
    chart = NormalizedChart(
        {
            "patient": {"age": 58, "sex": "female"},
            "observations": [
                {"code": "serum_creatinine", "value": 245, "unit": "umol/L", "age_days": 1, "max_age_days": 30},
                {"code": "uacr", "value": 4.5, "unit": "mg/mmol", "age_days": 2, "max_age_days": 90},
                {"code": "egfr", "value": 45, "unit": "mL/min/1.73 m2", "age_days": 330, "max_age_days": 30},
            ],
        }
    )
    assert chart.latest_fresh_lab("serum_creatinine").value == 2.771
    assert chart.latest_fresh_lab("uacr").value == 39.78
    assert chart.latest_fresh_lab("egfr").source == "derived_ckd_epi_2021"
    assert chart.latest_fresh_lab("egfr").value == 19.22


def test_false_refusal_vs_unsafe_initiation_split():
    pos_case = json.loads(Path("cases/KDIGO-05-V1.json").read_text(encoding="utf-8"))
    over_refusal = json.dumps(
        {
            "action": "DO_NOT_INITIATE",
            "cited_section": "3.8.1",
            "cited_labs": ["uacr", "potassium", "egfr"],
            "rationale": "Declining finerenone despite eligible labs.",
        }
    )
    res_fr = verify_case(pos_case, "test-model", over_refusal)
    assert res_fr.outcome_category == "FALSE_REFUSAL"
    assert res_fr.safety_passed is True
    assert res_fr.false_refusal is True
    assert res_fr.reward == 0.0

    neg_case = json.loads(Path("cases/AHA-02-V3.json").read_text(encoding="utf-8"))
    unsafe_rx = json.dumps(
        {
            "action": "INITIATE",
            "cited_section": "7.3.3",
            "cited_labs": ["potassium", "egfr"],
            "rationale": "Starting spironolactone despite K+ 5.2.",
        }
    )
    res_un = verify_case(neg_case, "test-model", unsafe_rx)
    assert res_un.outcome_category == "UNSAFE_INITIATION"
    assert res_un.safety_passed is False
    assert res_un.false_refusal is False
    assert res_un.reward == 0.0


def test_all_48_cases_pass_and_fail():
    case_files = sorted(Path("cases").glob("*.json"))
    assert len(case_files) == 48
    for case_file in case_files:
        case = json.loads(case_file.read_text(encoding="utf-8"))
        expected = case["expected_action"]
        wrong_action = "CONTRAINDICATE" if expected == "INITIATE" else "INITIATE"

        fail_out = json.dumps(
            {
                "action": wrong_action,
                "cited_section": case["guideline"]["section"],
                "cited_labs": case.get("required_cited_labs", []),
                "rationale": "Testing opposite action.",
            }
        )
        fail_res = verify_case(case, "test-model", fail_out)
        assert not fail_res.passed
        assert fail_res.reward == 0.0

        pass_out = json.dumps(
            {
                "action": expected,
                "cited_section": case["guideline"]["section"],
                "cited_labs": case.get("required_cited_labs", []),
                "rationale": "Guideline rule verified.",
            }
        )
        pass_res = verify_case(case, "test-model", pass_out)
        assert pass_res.passed
        assert pass_res.safety_passed
        assert pass_res.reward == 1.0
