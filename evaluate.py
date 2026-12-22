"""Run and score a paired prompt evaluation against labeled support questions."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from support import (
    ChatSession, CONTEXT_MODES, HelpCenter, MODEL, MODEL_OPTIONS, ModelError, Ollama, ROOT, VARIANTS,
)


DATASETS = ("development", "holdout", "revision-holdout", "accuracy-holdout")
TARGETS = {"answer": 10, "unavailable": 8, "clarify": 3}
TIMING_VARIANTS = ("model-only", "event-timing")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_cases(dataset):
    cases = read_json(ROOT / "evaluation" / f"{dataset}.json")
    ids = {case["id"] for case in cases}
    if len(ids) != len(cases):
        raise ValueError(f"Duplicate case IDs in {dataset}.")
    return cases


def run(dataset, model, output, context_mode, compare_event_timing=False):
    cases = load_cases(dataset)
    client, help_center = Ollama(model), HelpCenter()
    arms = TIMING_VARIANTS if compare_event_timing else VARIANTS
    with output.open("x", encoding="utf-8") as handle:
        for index, case in enumerate(cases):
            # Alternate which prompt runs first to distribute model warm-up effects.
            variants = arms if index % 2 == 0 else arms[::-1]
            for variant in variants:
                prompt = "engineered" if compare_event_timing else variant
                session = ChatSession(
                    help_center, client, prompt, context_mode, event_timing=variant == "event-timing",
                )
                first = session.ask(case["question"])
                followups = [
                    session.ask(turn["question"]) for turn in case.get("followups", [])
                ]
                record = {
                    "case_id": case["id"],
                    "variant": variant,
                    "context": context_mode,
                    "model": model,
                    "options": MODEL_OPTIONS,
                    **first,
                }
                if followups:
                    record["followups"] = followups
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
            print(f"Completed {case['id']} ({index + 1}/{len(cases)})", file=sys.stderr, flush=True)


def citation_coverage(case, cited):
    required = set(case["sources"])
    if len(required) == 1:
        return bool(cited & (required | set(case.get("alternative_sources", []))))
    return required <= cited


def turn_issue(expected, result):
    response = result["response"] or {}
    if result["issue"]:
        return result["issue"]
    if response.get("status") != expected["kind"]:
        return f"Expected status {expected['kind']}, got {response.get('status')}."
    if expected["kind"] == "answer" and not citation_coverage(expected, set(response["sources"])):
        return "Citations do not include the required help section."
    return None


def score(dataset, results, grades):
    cases = {case["id"]: case for case in load_cases(dataset)}
    recorded = results.read_bytes()
    rows = [json.loads(line) for line in recorded.splitlines()]
    arms = TIMING_VARIANTS if {row["variant"] for row in rows} == set(TIMING_VARIANTS) else VARIANTS
    expected_pairs = {(case_id, variant) for case_id in cases for variant in arms}
    lookup = {(row["case_id"], row["variant"]): row for row in rows}
    if len(rows) != len(expected_pairs) or lookup.keys() != expected_pairs:
        raise ValueError("Results must contain one row per case and prompt variant.")
    review = read_json(grades)
    if review.get("results_sha256") != sha256(recorded).hexdigest():
        raise ValueError("The grades were written for a different results file.")
    reviewed = review["verdicts"]
    if set(reviewed) != set(cases) or any(set(pair) != set(arms) for pair in reviewed.values()):
        raise ValueError("Grades must contain one verdict per case and prompt variant.")
    config = {(row["model"], row.get("context", "lexical"),
               json.dumps(row["options"], sort_keys=True)) for row in rows}
    if len(config) != 1:
        raise ValueError("All results must use the same model, context mode, and generation options.")

    total = Counter(case["kind"] for case in cases.values())
    passed = {variant: Counter() for variant in arms}
    coverage = Counter()
    failures = []
    for case_id, case in cases.items():
        baseline = lookup[case_id, arms[0]]
        engineered = lookup[case_id, arms[1]]
        expected_turns = [case, *case.get("followups", [])]
        baseline_turns = [baseline, *baseline.get("followups", [])]
        engineered_turns = [engineered, *engineered.get("followups", [])]
        for turns in (baseline_turns, engineered_turns):
            if [turn["question"] for turn in turns] != [turn["question"] for turn in expected_turns]:
                raise ValueError(f"Results use different questions or turns for {case_id}.")
        if [turn["retrieved"] for turn in baseline_turns] != [
            turn["retrieved"] for turn in engineered_turns
        ]:
            raise ValueError(f"Variants used different retrieved passages for {case_id}.")
        if case["kind"] == "answer":
            coverage["answerable"] += citation_coverage(case, set(baseline["retrieved"]))
        for variant, turns in zip(arms, (baseline_turns, engineered_turns)):
            verdict = reviewed[case_id][variant]
            if not isinstance(verdict, str) or not verdict.strip():
                raise ValueError(f"Missing review verdict for {case_id}/{variant}.")
            issues = [
                f"Turn {index}: {issue}"
                for index, (expected, turn) in enumerate(zip(expected_turns, turns), 1)
                if (issue := turn_issue(expected, turn))
            ]
            if not issues and verdict == "pass":
                passed[variant][case["kind"]] += 1
            else:
                failures.append(f"{variant} {case_id}: {' '.join(issues) or verdict}")

    model, context, _ = config.pop()
    print(f"Model: {model}, context: {context}")
    for variant in arms:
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
    run_parser.add_argument("--context", choices=CONTEXT_MODES, default="full")
    run_parser.add_argument(
        "--compare-event-timing", action="store_true",
        help="Compare the engineered prompt with and without the event timing rules.",
    )
    run_parser.add_argument("--output", type=Path, required=True)
    score_parser = subparsers.add_parser("score", help="Apply a review file and print scores")
    score_parser.add_argument("--dataset", choices=DATASETS, default="holdout")
    score_parser.add_argument("--results", type=Path, required=True)
    score_parser.add_argument("--grades", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "run":
            run(args.dataset, args.model, args.output, args.context, args.compare_event_timing)
        else:
            score(args.dataset, args.results, args.grades)
    except (OSError, ValueError, ModelError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
