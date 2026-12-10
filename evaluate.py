"""Run and score a paired prompt evaluation against labeled support questions."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from support import HelpCenter, MODEL, MODEL_OPTIONS, ModelError, Ollama, ROOT, VARIANTS


DATASETS = ("development", "holdout")
TARGETS = {"answer": 10, "unavailable": 8, "clarify": 3}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_cases(dataset):
    cases = read_json(ROOT / "evaluation" / f"{dataset}.json")
    ids = {case["id"] for case in cases}
    if len(ids) != len(cases):
        raise ValueError(f"Duplicate case IDs in {dataset}.")
    return cases


def run(dataset, model, output):
    cases = load_cases(dataset)
    client, help_center = Ollama(model), HelpCenter()
    with output.open("x", encoding="utf-8") as handle:
        for index, case in enumerate(cases):
            question = case["question"]
            passages = help_center.retrieve(question)
            # Alternate which prompt runs first to distribute model warm-up effects.
            variants = VARIANTS if index % 2 == 0 else VARIANTS[::-1]
            for variant in variants:
                result = client.answer(question, passages, variant)
                record = {
                    "case_id": case["id"],
                    "variant": variant,
                    "question": question,
                    "retrieved": [passage.id for passage in passages],
                    "model": model,
                    "options": MODEL_OPTIONS,
                    **result,
                }
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
            print(f"Completed {case['id']} ({index + 1}/{len(cases)})", file=sys.stderr, flush=True)


def citation_coverage(case, cited):
    required = set(case["sources"])
    if len(required) == 1:
        return bool(cited & (required | set(case.get("alternative_sources", []))))
    return required <= cited


def score(dataset, results, grades):
    cases = {case["id"]: case for case in load_cases(dataset)}
    expected_pairs = {(case_id, variant) for case_id in cases for variant in VARIANTS}
    recorded = results.read_bytes()
    rows = [json.loads(line) for line in recorded.splitlines()]
    lookup = {(row["case_id"], row["variant"]): row for row in rows}
    if len(rows) != len(expected_pairs) or lookup.keys() != expected_pairs:
        raise ValueError("Results must contain one row per case and prompt variant.")
    review = read_json(grades)
    if review.get("results_sha256") != sha256(recorded).hexdigest():
        raise ValueError("The grades were written for a different results file.")
    reviewed = review["verdicts"]
    if set(reviewed) != set(cases) or any(set(pair) != set(VARIANTS) for pair in reviewed.values()):
        raise ValueError("Grades must contain one verdict per case and prompt variant.")
    if len({(row["model"], json.dumps(row["options"], sort_keys=True)) for row in rows}) != 1:
        raise ValueError("All results must use the same model and generation options.")

    total = Counter(case["kind"] for case in cases.values())
    passed = {variant: Counter() for variant in VARIANTS}
    coverage = Counter()
    failures = []
    for case_id, case in cases.items():
        baseline = lookup[case_id, "baseline"]
        engineered = lookup[case_id, "engineered"]
        if baseline["retrieved"] != engineered["retrieved"]:
            raise ValueError(f"Variants used different retrieved passages for {case_id}.")
        if case["kind"] == "answer":
            coverage["answerable"] += citation_coverage(case, set(baseline["retrieved"]))
        for variant in VARIANTS:
            row = lookup[case_id, variant]
            verdict = reviewed[case_id][variant]
            if row["question"] != case["question"]:
                raise ValueError(f"Results use a different question for {case_id}.")
            if not isinstance(verdict, str) or not verdict.strip():
                raise ValueError(f"Missing review verdict for {case_id}/{variant}.")
            response = row["response"] or {}
            issue = row["issue"]
            if not issue and response.get("status") != case["kind"]:
                issue = f"Expected status {case['kind']}, got {response.get('status')}."
            if not issue and case["kind"] == "answer":
                if not citation_coverage(case, set(response["sources"])):
                    issue = "Citations do not include the required help section."
            if not issue and verdict == "pass":
                passed[variant][case["kind"]] += 1
            else:
                failures.append(f"{variant} {case_id}: {issue or verdict}")

    print(f"Model: {rows[0]['model']}")
    for variant in VARIANTS:
        counts = passed[variant]
        breakdown = ", ".join(f"{kind} {counts[kind]}/{total[kind]}" for kind in TARGETS)
        latency = median(row["latency_ms"] for row in rows if row["variant"] == variant)
        print(f"{variant}: {sum(counts.values())}/{sum(total.values())} ({breakdown}), "
              f"median request {latency:.0f} ms")
        if dataset == "holdout":
            met = all(counts[kind] >= target for kind, target in TARGETS.items())
            print("  Acceptance targets:", "met" if met else "missed")
    print(f"Answerable cases with required evidence retrieved: {coverage['answerable']}/{total['answer']}")
    for failure in failures:
        print(failure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Write actual model responses as JSON Lines")
    run_parser.add_argument("--dataset", choices=DATASETS, default="holdout")
    run_parser.add_argument("--model", default=MODEL)
    run_parser.add_argument("--output", type=Path, required=True)
    score_parser = subparsers.add_parser("score", help="Apply a review file and print scores")
    score_parser.add_argument("--dataset", choices=DATASETS, default="holdout")
    score_parser.add_argument("--results", type=Path, required=True)
    score_parser.add_argument("--grades", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "run":
            run(args.dataset, args.model, args.output)
        else:
            score(args.dataset, args.results, args.grades)
    except (OSError, ValueError, ModelError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
