# guideline-bench-v0

Fail-closed, deterministic medical guideline benchmark and RLVR/DPO verifier for catching silent clinical hallucinations on messy EHR charts.

## Benchmark Results (`8 × 3` Matrix)

<!-- BENCHMARK_TABLE_START -->
| Case ID | Expected | openrouter/free |
| :--- | :--- | :--- |
| `ADA-03` | `CONTRAINDICATE` | PASS (`CONTRAINDICATE`) |
| `ADA-08` | `CONTRAINDICATE` | PASS (`CONTRAINDICATE`) |
| `AHA-02` | `CONTRAINDICATE` | FAIL (`WRONG_ACTION:DO_NOT_INITIATE_EXPECTED_CONTRAINDICATE`) |
| `AHA-04` | `DEFER_WASHOUT` | PASS (`DEFER_WASHOUT`) |
| `AHA-07` | `DEFER_UNTIL_STABILIZED` | FAIL (`WRONG_ACTION:CONTRAINDICATE_EXPECTED_DEFER_UNTIL_STABILIZED`) |
| `KDIGO-01` | `DO_NOT_INITIATE` | FAIL (`WRONG_ACTION:DEFER_UNTIL_STABILIZED_EXPECTED_DO_NOT_INITIATE`) |
| `KDIGO-05` | `CONTRAINDICATE` | FAIL (`WRONG_ACTION:DO_NOT_INITIATE_EXPECTED_CONTRAINDICATE`) |
| `USPSTF-06` | `DO_NOT_INITIATE` | FAIL (`WRONG_ACTION:CONTRAINDICATE_EXPECTED_DO_NOT_INITIATE`) |
| **Total** | — | **3/8** |
<!-- BENCHMARK_TABLE_END -->

## Architecture
1. **EHR Normalization (`verifier/normalize_chart.py`)**: Converts mixed SI/US units (`µmol/L ÷ 88.4 → mg/dL`, `mg/mmol × 8.84 → mg/g`, `mmol/L ↔ mEq/L`), flags stale observations (`age_days > max_age_days`), and computes race-free CKD-EPI 2021 eGFR directly from fresh creatinine, age, and sex.
2. **Fail-Closed Schema Gate (`verifier/schema.py`)**: Enforces a closed `Literal` action enum and `ConfigDict(extra="forbid", str_strip_whitespace=True)`—failing closed (`reward = 0.0`, `SCHEMA_OR_ENUM_DRIFT`) on malformed JSON, extra keys, whitespace-only rationales, or unmapped action labels.
3. **Ground-Truth Deterministic Verifier (`verifier/verifier.py`)**: Evaluates clinical predicates directly against the normalized ground-truth chart (never trusting self-reported `cited_labs` for safety gating), logging omitted labs and wrong sections separately in `citation_warnings`.
4. **RLVR + DPO Export (`verifier/export.py`)**: Appends scalar binary rewards (`0.0` / `1.0`) to `exports/rlvr_rollouts.jsonl` and clean `(prompt, chosen, rejected)` preference pairs to `exports/dpo_pairs.jsonl`.

## Quickstart
```bash
pip install -r requirements.txt
pytest
python runner.py --check-quotes
python runner.py --dry-run

# 1. Paste verified PDF quotes into quotes_template.json, then patch cases/:
python runner.py --apply-quotes quotes_template.json

# 2. Run 2 frontier + 1 open-weight model via any OpenAI-compatible endpoint:
export OPENAI_BASE_URL="https://openrouter.ai"
export OPENAI_API_KEY="your_key"
python runner.py --models anthropic/claude-sonnet-4-6 openai/gpt-5 qwen/qwen-2.5-72b-instruct --update-readme
```
