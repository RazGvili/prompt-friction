"""Report paired behavior and provider input counts from a completed hard eval."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from run import ARMS, HERE, first_input, score


def is_pass(row):
    return row["grade"]["status"] == "pass"


def measure(pairs, arm):
    deltas, percents, total_deltas = [], [], []
    for pair in pairs:
        original, candidate = pair["original"], pair[arm]
        before, after = original.get("first_input_tokens"), candidate.get("first_input_tokens")
        if before and after:
            deltas.append(before - after)
            percents.append(100 * (before - after) / before)
        if is_pass(original) and is_pass(candidate):
            before_usage, after_usage = [row["trace"].get("token_usage", {}).get("total", {}).get("inputTokens")
                                         for row in (original, candidate)]
            if before_usage and after_usage:
                total_deltas.append(before_usage - after_usage)
    return {
        "measured_first_input_pairs": len(deltas),
        "first_input_tokens_saved_min_median_max": [min(deltas), median(deltas), max(deltas)] if deltas else None,
        "median_first_request_percent_saved": round(median(percents), 3) if percents else None,
        "jointly_passing_turns_with_usage": len(total_deltas),
        "median_all_turn_input_tokens_saved_on_joint_passes": median(total_deltas) if total_deltas else None,
    }


def summarize(result):
    rows = {(r["workflow"], r["case"], r["arm"], r["repeat"]): r for r in result["rows"]}
    assert len(rows) == len(result["rows"]) and set(rows) == set(map(tuple, result["schedule"])), "incomplete run"
    for row in rows.values():
        assert row.get("first_input_tokens") == first_input(row.get("trace", {}))
        if "trace" in row:
            assert row["trace"]["model"] == result["model_requested"], "model mismatch"
    summary = {"model": result["model_requested"], "workflows": {}}
    blockers = []
    all_pairs = []
    for name, digest in result["fixture_sha256"].items():
        raw = (HERE / "workflows" / f"{name}.json").read_bytes()
        assert sha256(raw).hexdigest() == digest, f"fixture has changed: {name}"
        fixture = json.loads(raw)
        cases = {case["id"]: case for case in fixture["cases"]}
        for (workflow, case, arm, _), row in rows.items():
            if workflow == name and "trace" in row:
                assert row["grade"] == score(cases[case], row["trace"]), (name, case, arm)
        inputs = {(key[1], key[3]) for key in rows if key[0] == name and key[2] == "original"}
        pairs = [{arm: rows[name, case, arm, repeat] for arm in ARMS} for case, repeat in sorted(inputs)]
        all_pairs.extend(pairs)
        failures = [{"case": case, "repeat": repeat, "arm": arm, **row["grade"]}
                    for (workflow, case, arm, repeat), row in rows.items()
                    if workflow == name and arm in ARMS and not is_pass(row)]
        passes = {arm: sum(is_pass(pair[arm]) for pair in pairs) for arm in ARMS}
        if any(failure["arm"] in ("original", "skill") for failure in failures):
            blockers.append(f"{name}: original or skill missed a required trace or could not complete it")

        reference_estimates = {}
        for (workflow, case, arm, _), row in rows.items():
            if workflow != name or arm != "reference":
                continue
            reference = row["first_input_tokens"]
            request = {key: rows[name, case, key, 1].get("first_input_tokens") for key in ARMS}
            footprint = ({key: count - reference for key, count in request.items()}
                         if reference and all(request.values()) else None)
            reference_estimates[case] = {"system": cases[case]["system"], "tools": cases[case]["tools"],
                                         "reference_first_input": reference, "first_input": request,
                                         "instruction_tokens_above_reference": footprint}

        widest = max(fixture["cases"], key=lambda case: len(case["tools"]))["id"]
        baseline = rows[name, widest, "original", 1].get("first_input_tokens")
        duplicate = rows[name, widest, "duplicate_original", 1].get("first_input_tokens")
        guided = rows[name, widest, "skill", 1].get("first_input_tokens")
        savings = baseline - guided if baseline and guided else None
        if not baseline or duplicate != baseline:
            blockers.append(f"{name}: byte-identical request counts did not verify")
        if savings is None or savings < 25:
            blockers.append(f"{name}: the widest tested registration did not verify 25 tokens saved")
        measurements = {arm: measure(pairs, arm) for arm in ("generic", "skill")}
        skill = measurements["skill"]
        if (skill["measured_first_input_pairs"] != len(pairs) or
                skill["first_input_tokens_saved_min_median_max"][0] < 0):
            blockers.append(f"{name}: skill first-input count was larger or unmeasured in a matched trial")

        mutant_grade = rows[name, fixture["mutant"]["case"], "mutant", 1]["grade"]
        if mutant_grade["status"] != "fail":
            blockers.append(f"{name}: the targeted mutation did not produce a scored failure")
        summary["workflows"][name] = {
            "matched_cases_including_repeats": len(pairs), "passes": passes, "failures": failures,
            "input_savings": measurements, "instruction_estimates": reference_estimates,
            "widest_case": widest, "widest_case_skill_tokens_saved": savings,
            "original_duplicate_first_input": [baseline, duplicate], "mutant": mutant_grade,
        }
    cache_ranges = {}
    for arm in ARMS:
        cached_counts = []
        for pair in all_pairs:
            first = next((event["last"] for event in pair[arm].get("trace", {}).get("usage_events", [])
                          if event["last"]["inputTokens"]), {})
            if isinstance(first.get("cachedInputTokens"), int):
                cached_counts.append(first["cachedInputTokens"])
        cache_ranges[arm] = [min(cached_counts), max(cached_counts)] if cached_counts else None
    summary["combined_input_savings"] = {arm: measure(all_pairs, arm) for arm in ("generic", "skill")}
    summary["first_request_cached_tokens_min_max"] = cache_ranges
    summary["pilot_acceptance"] = {"met": not blockers, "blockers": blockers}
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(json.loads(args.results.read_text())), indent=2))
