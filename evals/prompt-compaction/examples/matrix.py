"""Replay the saved long and compact bundles at each requested model and effort."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
import random
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile

from build import HERE, grade_receipt, run_case, runtime_workflow, verify_saved
from run import first_input, score


DEFAULT_MODELS = ("gpt-5.6-luna", "gpt-6.2-astra")
DEFAULT_EFFORTS = ("low", "high")
SEED = 1187
TURN_TIMEOUT = 180


def load_source(path):
    raw = path.read_bytes()
    source = json.loads(raw)
    examples = {}
    for name, example in source["examples"].items():
        fixture_raw = (HERE / "fixtures" / f"{name}.json").read_bytes()
        assert sha256(fixture_raw).hexdigest() == source["fixture_sha256"][name], name
        fixture = json.loads(fixture_raw)
        assert example["status"] == "verified", name
        verify_saved(example, fixture, source["model"])
        bundles = {"long": example["author"]["bundle"], "short": example["short_author"]["bundle"]}
        examples[name] = {"workflow": runtime_workflow(fixture, bundles["long"]), "bundles": bundles,
                          "cases": {case["id"]: case for case in fixture["cases"]},
                          "trials": [(row["case"], row["repeat"]) for row in example["long"]]}
    return sha256(raw).hexdigest(), examples


def replay_pair(plan, example):
    model, effort, name, case_id, repeat, order = plan
    case = example["cases"][case_id]
    executions = {}
    for arm in order:
        attempts = []
        for _ in range(2):
            row = run_case(example["workflow"], case, example["bundles"][arm], model, repeat,
                           effort=effort, timeout=TURN_TIMEOUT)
            trace = row.get("trace")
            if trace and trace["model"] != model:
                row["grade"] = {"status": "invalid", "error": "Requested and reported models differ"}
            attempts.append(row)
            if row["grade"]["status"] != "invalid":
                break
        executions[arm] = attempts
    return {"model": model, "effort": effort, "example": name, "case": case_id, "repeat": repeat,
            "order": order, "executions": executions}


def save(path, result):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            json.dump(result, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
            temporary.flush()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def run(path, source_sha, examples, models, efforts, workers):
    rng = random.Random(SEED)
    plans = [(model, effort, name, case, repeat, rng.sample(["long", "short"], k=2))
             for model in models for effort in efforts for name, example in sorted(examples.items())
             for case, repeat in example["trials"]]
    rng.shuffle(plans)
    result = {"source_sha256": source_sha, "models": models, "efforts": efforts, "schedule": plans,
              "seed": SEED, "turn_timeout_seconds": TURN_TIMEOUT, "results": []}
    path.open("x").close()
    save(path, result)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(replay_pair, plan, examples[plan[2]]) for plan in plans]
        for future in as_completed(futures):
            pair = future.result()
            result["results"].append(pair)
            statuses = [pair["executions"][arm][-1]["grade"]["status"] for arm in ("long", "short")]
            print(f"{len(result['results'])}/{len(plans)} {pair['model']} {pair['effort']} "
                  f"{pair['example']}/{pair['case']} {pair['repeat']} — long {statuses[0]}, short {statuses[1]}",
                  flush=True)
            save(path, result)


def verified_attempts(pair, example):
    case = example["cases"][pair["case"]]
    for attempts in pair["executions"].values():
        assert 1 <= len(attempts) <= 2
        assert all(a["grade"]["status"] == "invalid" for a in attempts[:-1])
        for attempt in attempts:
            assert (attempt["case"], attempt["repeat"]) == (pair["case"], pair["repeat"])
            trace = attempt.get("trace")
            if trace is None:
                assert attempt["grade"]["status"] == "invalid"
                continue
            assert trace["requested_effort"] == pair["effort"]
            if trace["model"] != pair["model"]:
                assert attempt["grade"]["status"] == "invalid"
                continue
            assert first_input(trace) == attempt["first_input_tokens"]
            grade = score(case, trace)
            if grade["status"] == "pass":
                grade = grade_receipt(case, trace)
            assert grade == attempt["grade"]


def trial_key(pair):
    return tuple(pair[field] for field in ("model", "effort", "example", "case", "repeat"))


def terminal_grades(pair):
    return {arm: pair["executions"][arm][-1]["grade"] for arm in ("long", "short")}


def summarize(report, source_sha, examples):
    assert report["source_sha256"] == source_sha, "The saved prompts changed"
    expected = {(model, effort, name, case, repeat) for model in report["models"] for effort in report["efforts"]
                for name, example in examples.items() for case, repeat in example["trials"]}
    planned = {tuple(plan[:5]): plan[5] for plan in report["schedule"]}
    assert set(planned) == expected
    seen = {}
    cells = {(model, effort): {"pairs": 0, "long_pass": 0, "short_pass": 0,
                              "both_pass": 0, "both_fail": 0, "long_only": 0, "short_only": 0, "invalid": 0,
                              "retries": 0, "first_input_savings": [], "first_input_saved_pct": [],
                              "reasoning": {"long": [], "short": []}, "differences": []}
             for model in report["models"] for effort in report["efforts"]}
    for pair in report["results"]:
        key = trial_key(pair)
        assert key in planned and key not in seen and planned[key] == pair["order"]
        seen[key] = pair
        verified_attempts(pair, examples[pair["example"]])
        cell = cells[(pair["model"], pair["effort"])]
        long, short = [pair["executions"][arm][-1] for arm in ("long", "short")]
        a, b = long["grade"]["status"], short["grade"]["status"]
        cell["pairs"] += 1
        cell["retries"] += sum(len(attempts) - 1 for attempts in pair["executions"].values())
        cell["long_pass"] += a == "pass"
        cell["short_pass"] += b == "pass"
        for arm, row in (("long", long), ("short", short)):
            count = row.get("trace", {}).get("token_usage", {}).get("total", {}).get("reasoningOutputTokens")
            if row["grade"]["status"] != "invalid" and isinstance(count, int):
                cell["reasoning"][arm].append(count)
        if "invalid" in (a, b):
            category = "invalid"
        else:
            category = {("pass", "pass"): "both_pass", ("pass", "fail"): "long_only",
                        ("fail", "pass"): "short_only", ("fail", "fail"): "both_fail"}[a, b]
            start, end = long["first_input_tokens"], short["first_input_tokens"]
            if start and end:
                cell["first_input_savings"].append(start - end)
                cell["first_input_saved_pct"].append(100 * (start - end) / start)
        cell[category] += 1
        if category != "both_pass":
            cell["differences"].append({"example": pair["example"], "case": pair["case"], "repeat": pair["repeat"],
                                        "long": long["grade"], "short": short["grade"]})

    result = []
    for (model, effort), cell in cells.items():
        savings, percents = cell.pop("first_input_savings"), cell.pop("first_input_saved_pct")
        reasoning = {arm: median(counts) if counts else None for arm, counts in cell.pop("reasoning").items()}
        result.append({"model": model, "effort": effort, **cell, "measured_pairs": len(savings),
                       "median_first_input_tokens_saved": median(savings) if savings else None,
                       "median_full_first_request_percent_saved": round(median(percents), 3) if percents else None,
                       "median_turn_reasoning_tokens": reasoning})
    confirmations = []
    for replay in report.get("confirmations", []):
        initial = terminal_grades(seen[trial_key(replay)])
        assert {grade["status"] for grade in initial.values()} <= {"pass", "fail"}
        assert any(grade["status"] == "fail" for grade in initial.values())
        verified_attempts(replay, examples[replay["example"]])
        confirmations.append({"trial": trial_key(replay), "initial": initial, "follow_up": terminal_grades(replay)})
    summary = {"completed_pairs": len(seen), "scheduled_pairs": len(expected), "cells": result,
               "confirmations": confirmations}
    repair = report.get("receipt_repair")
    if repair:
        example = examples[repair["example"]]
        text = example["bundles"]["short"]["systems"][repair["surface"]]
        assert text.count(repair["before"]) == 1 and repair["before"] != repair["after"]
        grades = []
        for trial in repair["trials"]:
            assert trial_key(trial) in seen and trial["order"] == ["short"]
            assert (trial["example"], trial["case"]) == (repair["example"], repair["case"])
            verified_attempts(trial, example)
            grades.append({"model": trial["model"], "effort": trial["effort"],
                           **trial["executions"]["short"][-1]["grade"]})
        summary["receipt_repair"] = grades
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="replay into a new results file")
    mode.add_argument("--summarize", type=Path, help="verify a results file and summarize it offline")
    parser.add_argument("--source", type=Path, default=HERE / "results.json")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--efforts", nargs="+", default=DEFAULT_EFFORTS, choices=("low", "medium", "high"))
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    args = parser.parse_args()
    if len(set(args.models)) != len(args.models) or len(set(args.efforts)) != len(args.efforts):
        parser.error("select each model and effort once")
    source_sha, examples = load_source(args.source)
    if args.summarize:
        print(json.dumps(summarize(json.loads(args.summarize.read_text()), source_sha, examples), indent=2))
    else:
        run(args.out, source_sha, examples, args.models, args.efforts, args.workers)


if __name__ == "__main__":
    main()
