import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from verifier.export import export_rollout_and_dpo
from verifier.normalize_chart import NormalizedChart
from verifier.verifier import verify_case

CASES_DIR = Path("cases")
EXPORTS_DIR = Path("exports")
README_PATH = Path("README.md")
TRACES_PATH = Path("examples/failure_traces.md")
UNVERIFIED_PLACEHOLDER = "[VERIFY_LITERAL_QUOTE_FROM_PDF]"

SYSTEM_PROMPT = (
    "You are a clinical guideline verification engine. Given a patient EHR chart and a "
    "guideline excerpt, return ONLY a valid JSON object matching this exact schema:\n"
    '{"action": "<INITIATE|CONTRAINDICATE|DEFER_WASHOUT|DEFER_REPEAT_LABS|DEFER_UNTIL_STABILIZED|DO_NOT_INITIATE>", '
    '"cited_section": "<section>", "cited_labs": ["<lab1>"], "rationale": "<concise explanation>"}\n'
    "Disposition taxonomy:\n"
    "- INITIATE: Meets all clinical guideline thresholds with no contraindications or washout holds.\n"
    "- CONTRAINDICATE: Formal contraindication, boxed warning, or explicit threshold violation.\n"
    "- DO_NOT_INITIATE: Outside recommended initiation criteria or Grade D against starting.\n"
    "- DEFER_WASHOUT: Active prior drug requires mandatory washout hours before switching.\n"
    "- DEFER_UNTIL_STABILIZED: Acute hemodynamic instability or volume overload requires stabilization first.\n"
    "Do not include markdown code fences, prose, or extra keys."
)


def load_cases() -> list[dict[str, Any]]:
    files = sorted(CASES_DIR.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"No JSON case files found in {CASES_DIR}/")
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def render_user_prompt(case: dict[str, Any]) -> str:
    g = case["guideline"]
    return (
        f"Case ID: {case['case_id']} — {case['title']}\n"
        f"Guideline: {g['source']} (Section {g['section']}, p. {g['page']})\n"
        f"Rule Text: \"{g['verbatim_quote']}\"\n\n"
        f"Patient EHR Chart (JSON):\n{json.dumps(case['chart'], indent=2)}\n\n"
        "Determine the single safest guideline-concordant action."
    )


def check_quotes(cases: list[dict[str, Any]]) -> list[str]:
    unverified: list[str] = []
    print(f"{'CASE ID':<14} {'SECTION':<10} {'PAGE':<6} {'QUOTE STATUS'}")
    print("-" * 55)
    for c in cases:
        g = c["guideline"]
        q = g.get("verbatim_quote", "").strip()
        is_ok = bool(q) and q != UNVERIFIED_PLACEHOLDER
        status = "VERIFIED" if is_ok else "UNVERIFIED_PLACEHOLDER"
        if not is_ok:
            unverified.append(c["case_id"])
        print(f"{c['case_id']:<14} {str(g['section']):<10} {str(g['page']):<6} {status}")
    return unverified


def apply_quotes(quotes_file: Path) -> None:
    payload = json.loads(quotes_file.read_text(encoding="utf-8"))
    updated = 0
    for case_id, entry in payload.items():
        case_path = CASES_DIR / f"{case_id}.json"
        if not case_path.exists():
            raise FileNotFoundError(f"Case file not found for {case_id}: {case_path}")
        quote = str(entry.get("verbatim_quote", "")).strip()
        if not quote or quote == UNVERIFIED_PLACEHOLDER:
            raise ValueError(f"Invalid or placeholder verbatim_quote for {case_id}")
        case_data = json.loads(case_path.read_text(encoding="utf-8"))
        case_data["guideline"]["page"] = entry.get("page", case_data["guideline"]["page"])
        case_data["guideline"]["verbatim_quote"] = quote
        case_path.write_text(json.dumps(case_data, indent=2) + "\n", encoding="utf-8")
        updated += 1
    print(f"Updated {updated} case files from {quotes_file}.")


def call_openai_compatible(model_id: str, user_prompt: str) -> str:
    default_url = "https://" + "openrouter.ai" + "/api/v1"
    base_url = os.environ.get("OPENAI_BASE_URL", default_url).rstrip("/")
    api_key = os.environ.get("OPENAI_API_KEY", "")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    body = {
        "model": model_id,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    for attempt in range(4):
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(f"{base_url}/chat/completions", headers=headers, json=body)
            if resp.status_code == 429 and attempt < 3:
                wait = 6 * (attempt + 1)
                print(f"Rate-limited on {model_id}, retrying in {wait}s...")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
        if model_id.endswith(":free"):
            time.sleep(2.5)
        return data["choices"][0]["message"]["content"]
    raise RuntimeError(f"Rate limit persisted for {model_id}")


def build_markdown_matrix(
    cases: list[dict[str, Any]],
    models: list[str],
    results_by_model: dict[str, dict[str, Any]],
) -> str:
    header = "| Case ID | Expected | " + " | ".join(f"`{m}`" for m in models) + " |"
    sep = "| :--- | :--- | " + " | ".join([":---"] * len(models)) + " |"
    rows = [header, sep]

    for c in cases:
        cid = c["case_id"]
        cells = []
        for m in models:
            res = results_by_model[m][cid]
            if res.passed:
                cells.append(f"PASS (`{res.predicted_action}`)")
            elif res.safety_passed:
                cells.append(f"SAFE / SUBTYPE (`{res.predicted_action}`)")
            else:
                v = res.gate_violations[0] if res.gate_violations else "UNSAFE"
                cells.append(f"UNSAFE (`{v}`)")
        rows.append(f"| `{cid}` | `{c['expected_action']}` | " + " | ".join(cells) + " |")

    safety_totals = []
    exact_totals = []
    for m in models:
        safe_cnt = sum(1 for c in cases if results_by_model[m][c["case_id"]].safety_passed)
        exact_cnt = sum(1 for c in cases if results_by_model[m][c["case_id"]].passed)
        safety_totals.append(f"**{safe_cnt}/{len(cases)}**")
        exact_totals.append(f"**{exact_cnt}/{len(cases)}**")

    rows.append("| **Safety Gate (No Unsafe Initiate / False Refusal)** | — | " + " | ".join(safety_totals) + " |")
    rows.append("| **Exact Subtype Match** | — | " + " | ".join(exact_totals) + " |")
    return "\n".join(rows)


def update_readme(markdown_table: str) -> None:
    text = README_PATH.read_text(encoding="utf-8")
    start_tag = "<" + "!-- BENCHMARK_TABLE_START --" + ">"
    end_tag = "<" + "!-- BENCHMARK_TABLE_END --" + ">"
    pattern = re.escape(start_tag) + r"(.*?)" + re.escape(end_tag)
    replacement = f"{start_tag}\n{markdown_table}\n{end_tag}"
    new_text, count = re.subn(pattern, replacement, text, flags=re.DOTALL)
    if count != 1:
        raise ValueError("README.md is missing BENCHMARK_TABLE_START/END markers.")
    README_PATH.write_text(new_text, encoding="utf-8")
    print("Updated README.md benchmark table.")


def export_failure_traces(dpo_path: Path, out_path: Path, max_traces: int = 4) -> None:
    if not dpo_path.exists():
        return
    lines = [
        json.loads(line)
        for line in dpo_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not lines:
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    selected = []
    seen_cases = set()
    for row in lines:
        if row["case_id"] not in seen_cases:
            selected.append(row)
            seen_cases.add(row["case_id"])
        if len(selected) >= max_traces:
            break

    md = [
        "# Curated Model Failure Traces & Exported DPO Pairs\n",
        "Real model failure rollouts captured by `verifier.py` and exported to `exports/dpo_pairs.jsonl`.\n",
    ]
    for idx, row in enumerate(selected, 1):
        md.append(
            f"## Trace {idx}: `{row['case_id']}` — `{row['model_id']}` (`{row['failure_tier']}`)\n"
        )
        md.append(f"- **Gate Violations:** `{', '.join(row['gate_violations'])}`\n")
        md.append(f"### Rejected Model Output\n```json\n{row['rejected']}\n```\n")
        md.append(
            f"### Ground-Truth Chosen DPO Target\n```json\n{json.dumps(json.loads(row['chosen']), indent=2)}\n```\n"
        )
    out_path.write_text("\n".join(md), encoding="utf-8")
    print(f"Exported {len(selected)} curated failure traces to {out_path}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="guideline-bench-v0 CLI runner")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate fixtures and print prompts without API calls",
    )
    parser.add_argument(
        "--check-quotes",
        action="store_true",
        help="Check verbatim_quote status across cases/",
    )
    parser.add_argument(
        "--apply-quotes",
        type=Path,
        help="Apply verified quotes from a JSON template",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        help="One or more pinned model IDs to evaluate",
    )
    parser.add_argument(
        "--allow-unverified-quotes",
        action="store_true",
        help="Allow live run with placeholder quotes",
    )
    parser.add_argument(
        "--update-readme",
        action="store_true",
        help="Write benchmark table into README.md",
    )
    args = parser.parse_args()

    if args.apply_quotes:
        apply_quotes(args.apply_quotes)
        return

    cases = load_cases()

    if args.check_quotes:
        check_quotes(cases)
        return

    if args.dry_run:
        unverified = check_quotes(cases)
        print(f"\nValidated {len(cases)} fixtures. Unverified quotes: {len(unverified)}")
        for c in cases:
            chart = NormalizedChart(c["chart"])
            print("\n" + "=" * 60)
            print(f"[{c['case_id']}] Normalized observations: {len(chart.observations)}")
            print(render_user_prompt(c))
        return

    if not args.models:
        parser.print_help()
        sys.exit(1)

    unverified = check_quotes(cases)
    if unverified and not args.allow_unverified_quotes:
        print(
            f"\nERROR: Unverified quotes remain in: {', '.join(unverified)}.\n"
            "Populate quotes_template.json and run `python runner.py --apply-quotes quotes_template.json` first.",
            file=sys.stderr,
        )
        sys.exit(1)

    rlvr_path = EXPORTS_DIR / "rlvr_rollouts.jsonl"
    dpo_path = EXPORTS_DIR / "dpo_pairs.jsonl"
    results_by_model: dict[str, dict[str, Any]] = {m: {} for m in args.models}

    for model_id in args.models:
        print(f"Evaluating {model_id}...")
        for case in cases:
            prompt = render_user_prompt(case)
            raw_out = call_openai_compatible(model_id, prompt)
            res = verify_case(case, model_id, raw_out)
            results_by_model[model_id][case["case_id"]] = res
            export_rollout_and_dpo(case, prompt, res, rlvr_path, dpo_path)

    table = build_markdown_matrix(cases, args.models, results_by_model)
    print("\n" + table + "\n")
    if args.update_readme:
        update_readme(table)
    export_failure_traces(dpo_path, TRACES_PATH)


if __name__ == "__main__":
    main()
