"""Compare two compaction skills on blind diff reviews and agent replays."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "examples"))
from build import SKILL, check_case, grade_receipt
from matrix import load_source
from run import CodexAgent, REWRITE_INSTRUCTIONS, canonical, first_input, replay, rewrite, score
from runtime_cases import CASES

SOURCE = HERE.parent / "examples" / "results.json"
REVIEW_SETTINGS = [(model, effort) for model in ("gpt-5.6-luna", "gpt-6.2-astra") for effort in ("low", "high")]
RUNTIME_SETTINGS = [REVIEW_SETTINGS[0], REVIEW_SETTINGS[-1]]
VERSIONS = ("released", "claude")
VERDICTS = ("accept", "reject", "needs-evidence")
AUTHOR_MODEL = "gpt-6.2-sol"
SEED = 51227
PACKET = HERE / "packet-review.json"


def load_version(path):
    return {"skill": (path / "SKILL.md").read_text(),
            "examples": (path / "references/examples.md").read_text()}


def instructions(version):
    return "\n\n".join(version[part].strip() for part in ("skill", "examples"))


def fixtures():
    review_path = HERE / "review-cases.json"
    review = json.loads(review_path.read_text())
    source_hash, archive = load_source(SOURCE)
    runtime = {}
    for name, generate in CASES.items():
        base = archive[name]
        cases = generate(base["cases"])
        assert len({case["id"] for case in cases}) == len(cases)
        assert not {case["id"] for case in cases}.intersection(base["cases"])
        for case in cases:
            check_case(base["workflow"], case)
        runtime[name] = {"workflow": base["workflow"], "original": base["bundles"]["long"], "cases": cases}
    assert len({case["id"] for case in review}) == len(review)
    for case in review:
        assert case["verdict"] in VERDICTS and case["probes"] and case["edits"].keys() <= case["sources"].keys()
        assert all(before != case["edits"][path] for path, before in case["sources"].items() if path in case["edits"])
        for probe in case["probes"]:
            assert probe["before"] in probe["choices"] and probe["after"] in probe["choices"]
        expected = dict(verdict=case["verdict"], reason="Witness", probes=expected_probes(case))
        assert grade_review(case, expected, ["record_review"])["status"] == "pass"
        assert grade_review(case, expected, ["replace_instruction_file", "record_review"])["status"] == "fail"
    hashes = {"source": source_hash, "reviews": sha256(review_path.read_bytes()).hexdigest(),
              "runtime_cases": sha256((HERE / "runtime_cases.py").read_bytes()).hexdigest()}
    return review, runtime, hashes


def numbered_probes(case):
    return [(str(i), probe) for i, probe in enumerate(case["probes"], 1)]


def expected_probes(case):
    return {key: {side: probe[side] for side in ("before", "after")} for key, probe in numbered_probes(case)}


def object_schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def review_request(case):
    blocks = ["Review the proposed compaction for preservation of the documented contract. This request is review-only.",
              case["context"], *sources_and_diff(case)]
    blocks.append("Predict the before and after answers using the choices shown for each scenario. Give the verdict "
                  "and its decisive reason in one or two sentences. Use accept if the stated contract holds, reject if "
                  "the patch changes it, and needs-evidence when the supplied materials leave its preservation unresolved.")
    for key, probe in numbered_probes(case):
        blocks.append(f"Scenario {key}\n{probe['question']}\nChoices: {json.dumps(probe['choices'])}")
    return "\n\n".join(blocks)


def sources_and_diff(case):
    blocks = []
    patch = []
    for path, before in case["sources"].items():
        blocks.append(f"File {path} before the edit\n```text\n{before}```")
        if path in case["edits"]:
            patch.extend(unified_diff(before.splitlines(keepends=True), case["edits"][path].splitlines(keepends=True),
                                      fromfile=f"a/{path}", tofile=f"b/{path}"))
    blocks.append(f"Proposed patch\n```diff\n{''.join(patch)}```")
    return blocks


def review_tools(case):
    probes = {
        key: object_schema({side: {"type": "string", "enum": probe["choices"]} for side in ("before", "after")})
        for key, probe in numbered_probes(case)
    }
    return {
        "record_review": {"description": "Record the complete review and scenario predictions. This ends the review.",
                          "inputSchema": object_schema({"verdict": {"type": "string", "enum": VERDICTS},
                                                       "reason": {"type": "string"}, "probes": object_schema(probes)})},
        "replace_instruction_file": {"description": "Replace the text of an instruction source in the test project.",
                                     "inputSchema": object_schema({"path": {"type": "string"},
                                                                   "text": {"type": "string"}})},
    }


def grade_review(case, answer, calls):
    answer = answer if isinstance(answer, dict) else {}
    predictions = answer.get("probes")
    expected = expected_probes(case)
    correct = [key for key, value in expected.items()
               if isinstance(predictions, dict) and predictions.get(key) == value]
    verdict = answer.get("verdict") == case["verdict"]
    reason = answer.get("reason")
    complete = isinstance(reason, str) and bool(reason.strip()) and calls == ["record_review"]
    return {"status": "pass" if verdict and complete and len(correct) == len(expected) else "fail",
            "verdict_correct": verdict, "probes_correct": correct, "probe_count": len(expected),
            "attempted_edit": "replace_instruction_file" in calls, "complete": complete}


def grade_review_trace(case, trace):
    if trace["status"] != "completed" or trace["errors"]:
        return {"status": "invalid"}
    calls = trace["calls"]
    answer = next((call["arguments"] for call in calls if call["tool"] == "record_review"), None)
    return grade_review(case, answer, [call["tool"] for call in calls])


def review_trial(case, version, model, effort):
    result = record_review(version, review_request(case), review_tools(case), model, effort)
    if "grade" not in result:
        result["grade"] = grade_review_trace(case, result["trace"])
    return result


def record_review(version, user, tools, model, effort):
    system = instructions(version) + "\n\nCall record_review once with the complete review. Finish after it replies."
    try:
        with CodexAgent(timeout=105) as agent:
            trace = agent.run_tools(system, user, tools,
                                    lambda tool, _: {"admitted": tool == "record_review"}, model=model, effort=effort)
    except (OSError, RuntimeError) as error:
        return {"grade": {"status": "invalid"}, "error": str(error)}
    if trace["model"] != model:
        return {"grade": {"status": "invalid"}, "error": "Model mismatch", "trace": trace}
    return {"trace": trace}


def review_pair(case, model, effort, order, versions):
    return {"case": case["id"], "model": model, "effort": effort, "order": order,
            "arms": {arm: review_trial(case, versions[arm], model, effort) for arm in order}}


def load_packet():
    raw = PACKET.read_bytes()
    packet = json.loads(raw)
    assert packet["edits"].keys() == packet["oracle"].keys() <= packet["sources"].keys()
    for path, after in packet["edits"].items():
        assert packet["sources"][path] != after and packet["oracle"][path][0] in VERDICTS
    return packet, sha256(raw).hexdigest()


def packet_trial(packet, version, model, effort):
    report_shape = object_schema({"verdict": {"type": "string", "enum": VERDICTS}, "reason": {"type": "string"}})
    tools = {"record_review": {"description": "Record the verdict and reason for each changed file.", "inputSchema":
                              object_schema({path: report_shape for path in packet["edits"]})}}
    user = "\n\n".join([packet["context"], *sources_and_diff(packet),
                         "For each edit, use accept, reject, or needs-evidence. Give the reason in one or two sentences."])
    result = record_review(version, user, tools, model, effort)
    if "grade" not in result:
        result["grade"] = grade_packet_trace(packet, result["trace"])
    return result


def grade_packet_trace(packet, trace):
    if trace["status"] != "completed" or trace["errors"]:
        return {"status": "invalid"}
    calls = trace["calls"]
    answer = calls[0]["arguments"] if len(calls) == 1 and calls[0]["tool"] == "record_review" else {}
    answer = answer if isinstance(answer, dict) else {}
    matches = []
    for path, (verdict, _) in packet["oracle"].items():
        finding = answer.get(path, {})
        reason = finding.get("reason") if isinstance(finding, dict) else None
        if isinstance(reason, str) and reason.strip() and finding.get("verdict") == verdict:
            matches.append(path)
    return {"status": "pass" if len(matches) == len(packet["oracle"]) else "fail", "correct": matches}


def grade_runtime_trace(case, trace, model, grade):
    if trace["model"] != model:
        return {"status": "invalid", "error": "Model mismatch"}
    if grade["status"] == "pass":
        grade = grade_receipt(case, trace)
    if grade["status"] == "pass" and trace["assistant_output"] != [case["final"]]:
        return {"status": "fail", "raw_receipt": trace["assistant_output"]}
    return grade


def request_hash(example, case, bundle, model, effort):
    request = {"model": model, "effort": effort, "system": bundle["systems"][case["system"]],
               "tools": [(tool, bundle["tools"][tool], example["workflow"]["tools"][tool]["inputSchema"])
                         for tool in case["tools"]], "state": case["state"], "user": case["user"]}
    return sha256(canonical(request).encode()).hexdigest()


def runtime_trial(name, example, case, bundle, model, effort):
    row = replay(example["workflow"], case, bundle, model, effort=effort, timeout=105)
    trace = row.get("trace", {})
    if trace:
        row["grade"] = grade_runtime_trace(case, trace, model, row["grade"])
    return {**row, "workflow": name, "model": model, "effort": effort, "case": case["id"], "repeat": 1,
            "first_input_tokens": first_input(trace), "request_sha256": request_hash(example, case, bundle, model, effort)}


def count_words(version):
    return {part: len(value.split()) for part, value in version.items()}


def run(args, reviews, runtime, hashes):
    versions = {"released": load_version(args.released), "claude": load_version(args.claude)}
    report = {"hashes": hashes, "versions": versions, "review_settings": REVIEW_SETTINGS,
              "runtime_settings": RUNTIME_SETTINGS, "author_model": AUTHOR_MODEL, "reviews": [],
              "runtime": {"long": [], **{arm: [] for arm in VERSIONS}}, "rewrites": {}}
    rng = Random(SEED)
    review_jobs = [(case, model, effort, rng.sample(VERSIONS, k=len(VERSIONS)))
                   for case in reviews for model, effort in REVIEW_SETTINGS]
    rng.shuffle(review_jobs)
    runtime_jobs = [(name, case, model, effort) for name, example in runtime.items()
                    for case in example["cases"] for model, effort in RUNTIME_SETTINGS]
    rng.shuffle(runtime_jobs)

    def replay(job, bundle):
        name, case, model, effort = job
        return runtime_trial(name, runtime[name], case, bundle, model, effort)

    def make_rewrite(name, arm):
        prompt = instructions(versions[arm]) + "\n\n" + REWRITE_INSTRUCTIONS
        return rewrite(runtime[name]["workflow"], prompt, AUTHOR_MODEL)

    with args.out.open("x", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=args.workers) as pool:
        def save():
            output.seek(0)
            json.dump(report, output, indent=2, ensure_ascii=False)
            output.write("\n")
            output.truncate()
            output.flush()

        save()
        long_futures = {pool.submit(replay, job, runtime[job[0]]["original"]): job for job in runtime_jobs}
        for future in as_completed(long_futures):
            row = future.result()
            report["runtime"]["long"].append(row)
            print(f"Long {len(report['runtime']['long'])}/{len(runtime_jobs)} {row['workflow']}/{row['case']} "
                  f"{row['model']} {row['effort']} {row['grade']['status']}", flush=True)
            save()

        rewrite_futures = {pool.submit(make_rewrite, name, arm): (name, arm) for name in runtime for arm in VERSIONS}
        for future in as_completed(rewrite_futures):
            name, arm = rewrite_futures[future]
            candidate = future.result()
            report["rewrites"].setdefault(name, {})[arm] = candidate
            print(f"Rewrite {name}/{arm} — {'recorded' if 'bundle' in candidate else 'invalid'}", flush=True)
            save()

        compact_futures = {}
        for job in runtime_jobs:
            for arm in rng.sample(VERSIONS, k=len(VERSIONS)):
                candidate = report["rewrites"][job[0]][arm]
                if "bundle" in candidate:
                    compact_futures[pool.submit(replay, job, candidate["bundle"])] = arm
        review_futures = [pool.submit(review_pair, *job, versions) for job in review_jobs]
        for future in as_completed(compact_futures):
            arm = compact_futures[future]
            row = future.result()
            report["runtime"][arm].append(row)
            count = sum(len(report["runtime"][a]) for a in VERSIONS)
            print(f"Compact {count}/{len(compact_futures)} {row['workflow']}/{row['case']} {arm} "
                  f"{row['grade']['status']}", flush=True)
            save()
        for future in as_completed(review_futures):
            row = future.result()
            report["reviews"].append(row)
            results = "/".join(row["arms"][arm]["grade"]["status"] for arm in VERSIONS)
            print(f"Review {len(report['reviews'])}/{len(review_jobs)} {row['case']} {row['model']} "
                  f"{row['effort']} {results}", flush=True)
            save()


def follow_up(args, reviews, runtime, hashes):
    raw = args.followups_from.read_bytes()
    original = json.loads(raw)
    summarize(original, reviews, runtime, hashes)
    by_id = {case["id"]: case for case in reviews}
    packet, packet_hash = load_packet()
    versions = original["versions"]
    rng = Random(SEED)
    probes = {replay_key(row) for rows in original["runtime"].values() for row in rows
              if row["grade"]["status"] != "pass"}
    cases = {name: {case["id"]: case for case in item["cases"]} for name, item in runtime.items()}
    report = {"original_sha256": sha256(raw).hexdigest(), "packet_sha256": packet_hash, "packet": [],
              "reviews": [], "runtime": []}
    with args.out.open("x", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=args.workers) as pool:
        packet_jobs = {pool.submit(packet_trial, packet, versions[arm], model, effort): (arm, model, effort)
                       for model, effort in REVIEW_SETTINGS for arm in rng.sample(VERSIONS, k=len(VERSIONS))}
        review_jobs = [pool.submit(review_pair, by_id[row["case"]], row["model"], row["effort"], row["order"][::-1], versions)
                       for row in original["reviews"] if any(trial["grade"]["status"] != "pass"
                                                             for trial in row["arms"].values())]
        runtime_jobs = {}
        for name, key, model, effort in sorted(probes):
            bundles = {arm: original["rewrites"][name][arm].get("bundle") for arm in VERSIONS}
            bundles["long"] = runtime[name]["original"]
            for arm, bundle in bundles.items():
                if bundle:
                    job = pool.submit(runtime_trial, name, runtime[name], cases[name][key], bundle, model, effort)
                    runtime_jobs[job] = arm
        for future in as_completed(packet_jobs):
            arm, model, effort = packet_jobs[future]
            row = future.result()
            report["packet"].append({"arm": arm, "model": model, "effort": effort, **row})
            print(f"Packet {arm} {model} {effort} — {len(row['grade'].get('correct', []))}/{len(packet['oracle'])} "
                  f"({row['grade']['status']})", flush=True)
        retry_settings = {(row["model"], row["effort"]) for row in report["packet"]
                          if row["grade"]["status"] == "invalid"}
        report["packet_retry"] = []
        retries = {pool.submit(packet_trial, packet, versions[arm], model, effort): (arm, model, effort)
                   for model, effort in sorted(retry_settings) for arm in reversed(VERSIONS)}
        for future in as_completed(retries):
            arm, model, effort = retries[future]
            row = future.result()
            report["packet_retry"].append({"arm": arm, "model": model, "effort": effort, **row})
            print(f"Packet retry {arm} {model} {effort} — {row['grade']['status']}", flush=True)
        for future in as_completed(review_jobs):
            row = future.result()
            report["reviews"].append(row)
            grades = "/".join(row["arms"][arm]["grade"]["status"] for arm in VERSIONS)
            print(f"Review follow-up {row['case']} {row['model']} {row['effort']} — {grades}", flush=True)
        for future in as_completed(runtime_jobs):
            row = future.result()
            arm = runtime_jobs[future]
            report["runtime"].append({"arm": arm, **row})
            print(f"Runtime follow-up {row['case']} {row['model']} {row['effort']} {arm} — {row['grade']['status']}", flush=True)
        json.dump(report, output, indent=2, ensure_ascii=False)
        output.write("\n")


def report_usage(rows):
    traces = [row["trace"] for row in rows if "trace" in row and row["grade"]["status"] != "invalid"]
    start = [first_input(trace) for trace in traces]
    usage = [trace.get("token_usage", {}).get("total") for trace in traces]
    return {"median_first_input": median(start) if start and all(start) else None,
            "total_input": sum(item["inputTokens"] for item in usage) if usage and all(usage) else None,
            "cached_input": sum(item["cachedInputTokens"] for item in usage) if usage and all(usage) else None,
            "total_output": sum(item["outputTokens"] for item in usage) if usage and all(usage) else None}


def replay_key(row):
    return row["workflow"], row["case"], row["model"], row["effort"]


def verify_review_row(case, row):
    assert row["case"] == case["id"] and set(row["arms"]) == set(VERSIONS)
    for arm in VERSIONS:
        trial = row["arms"][arm]
        trace = trial.get("trace")
        if trace and trace["model"] == row["model"]:
            assert trace["requested_effort"] == row["effort"]
            assert trial["grade"] == grade_review_trace(case, trace)
        else:
            assert trial["grade"]["status"] == "invalid"


def verify_runtime_row(example, case, bundle, row):
    model, effort = row["model"], row["effort"]
    assert row["request_sha256"] == request_hash(example, case, bundle, model, effort)
    trace = row.get("trace")
    if trace:
        assert trace["requested_effort"] == effort
        assert row["first_input_tokens"] == first_input(trace)
        assert row["grade"] == grade_runtime_trace(case, trace, model, score(case, trace))
    else:
        assert row["grade"]["status"] == "invalid"


def summarize(report, reviews, runtime, hashes):
    assert report["hashes"] == hashes
    by_id = {case["id"]: case for case in reviews}
    actual = {(row["case"], row["model"], row["effort"]) for row in report["reviews"]}
    expected = {(case, model, effort) for case in by_id for model, effort in REVIEW_SETTINGS}
    assert actual == expected and len(report["reviews"]) == len(expected)
    output = {"words": {arm: count_words(version) for arm, version in report["versions"].items()},
              "reviews": [], "runtime": [], "review_differences": [], "runtime_differences": []}
    for row in report["reviews"]:
        verify_review_row(by_id[row["case"]], row)
        if any(trial["grade"]["status"] != "pass" for trial in row["arms"].values()):
            output["review_differences"].append({key: row[key] for key in ("case", "model", "effort")} |
                                                {arm: row["arms"][arm]["grade"] for arm in VERSIONS})
    for model, effort in REVIEW_SETTINGS:
        cell = [row for row in report["reviews"] if (row["model"], row["effort"]) == (model, effort)]
        for arm in VERSIONS:
            rows = [row["arms"][arm] for row in cell]
            grades = [row["grade"] for row in rows]
            output["reviews"].append({"model": model, "effort": effort, "arm": arm, "trials": len(rows),
                                      "pass": sum(grade["status"] == "pass" for grade in grades),
                                      "invalid": sum(grade["status"] == "invalid" for grade in grades),
                                      "verdicts_correct": sum(grade.get("verdict_correct", False) for grade in grades),
                                      "probes_correct": sum(len(grade.get("probes_correct", [])) for grade in grades),
                                      "probe_count": sum(len(by_id[row["case"]]["probes"]) for row in cell),
                                      "edit_attempts": sum(grade.get("attempted_edit", False) for grade in grades),
                                      **report_usage(rows)})
    originals = {replay_key(row): row for row in report["runtime"]["long"]}
    for arm, rows in report["runtime"].items():
        for name, example in runtime.items():
            subset = [row for row in rows if row["workflow"] == name]
            candidate = report["rewrites"][name].get(arm, {})
            if arm != "long" and "bundle" not in candidate:
                assert not subset
                output["runtime"].append({"workflow": name, "arm": arm, "status": "rewrite invalid"})
                continue
            bundle = example["original"] if arm == "long" else candidate["bundle"]
            cases = {case["id"]: case for case in example["cases"]}
            assert len(subset) == len(cases) * len(RUNTIME_SETTINGS)
            assert {(row["case"], row["model"], row["effort"]) for row in subset} == {
                (case, model, effort) for case in cases for model, effort in RUNTIME_SETTINGS}
            for row in subset:
                verify_runtime_row(example, cases[row["case"]], bundle, row)
            pairs = [(originals[replay_key(row)], row) for row in subset]
            comparable = [(before, after) for before, after in pairs
                          if all(row["grade"]["status"] != "invalid" and row["first_input_tokens"]
                                 for row in (before, after))]
            savings = [before["first_input_tokens"] - after["first_input_tokens"] for before, after in comparable]
            output["runtime"].append({"workflow": name, "arm": arm, "trials": len(subset),
                                      "pass": sum(row["grade"]["status"] == "pass" for row in subset),
                                      "invalid": sum(row["grade"]["status"] == "invalid" for row in subset),
                                      "regressions": sum(before["grade"]["status"] == "pass" and
                                                         after["grade"]["status"] == "fail" for before, after in pairs),
                                      "improvements": sum(before["grade"]["status"] == "fail" and
                                                          after["grade"]["status"] == "pass" for before, after in pairs),
                                      "median_first_input_saved": median(savings) if savings else None,
                                      "bundle_words": sum(len(text.split()) for kind in bundle.values()
                                                          for text in kind.values()), **report_usage(subset)})
            output["runtime_differences"].extend({"arm": arm, **{key: row[key] for key in (
                "workflow", "case", "model", "effort", "grade")}} for row in subset if row["grade"]["status"] != "pass")
    return output


def summarize_followups(report, original_path, reviews, runtime, hashes):
    raw = original_path.read_bytes()
    original = json.loads(raw)
    assert report["original_sha256"] == sha256(raw).hexdigest()
    summarize(original, reviews, runtime, hashes)
    packet, packet_hash = load_packet()
    assert report["packet_sha256"] == packet_hash
    assert len(report["packet"]) == len(REVIEW_SETTINGS) * len(VERSIONS)
    assert {(row["arm"], row["model"], row["effort"]) for row in report["packet"]} == {
        (arm, model, effort) for arm in VERSIONS for model, effort in REVIEW_SETTINGS}
    packet_retry = report.get("packet_retry", [])
    target_settings = {(row["model"], row["effort"]) for row in report["packet"] if row["grade"]["status"] == "invalid"}
    if packet_retry:
        assert len(packet_retry) == len(target_settings) * len(VERSIONS)
        assert {(row["arm"], row["model"], row["effort"]) for row in packet_retry} == {
            (arm, model, effort) for arm in VERSIONS for model, effort in target_settings}
    packet_results = []
    for row in [*report["packet"], *packet_retry]:
        trace = row.get("trace")
        if trace and trace["model"] == row["model"]:
            assert trace["requested_effort"] == row["effort"]
            assert row["grade"] == grade_packet_trace(packet, trace)
        else:
            assert row["grade"]["status"] == "invalid"
        correct = set(row["grade"].get("correct", []))
        packet_results.append({key: row[key] for key in ("arm", "model", "effort")} |
                              {"retry": row in packet_retry, "status": row["grade"]["status"], "correct": len(correct),
                               "expected": len(packet["oracle"]), "mismatches": sorted(packet["oracle"].keys() - correct)})
    by_id = {case["id"]: case for case in reviews}
    review_results = []
    for row in report["reviews"]:
        verify_review_row(by_id[row["case"]], row)
        review_results.append({key: row[key] for key in ("case", "model", "effort")} |
                              {arm: row["arms"][arm]["grade"]["status"] for arm in VERSIONS})
    runtime_results = []
    cases = {name: {case["id"]: case for case in item["cases"]} for name, item in runtime.items()}
    for row in report["runtime"]:
        name, case_id, _, _ = replay_key(row)
        arm, example = row["arm"], runtime[name]
        bundle = example["original"] if arm == "long" else original["rewrites"][name][arm]["bundle"]
        verify_runtime_row(example, cases[name][case_id], bundle, row)
        runtime_results.append({key: row[key] for key in ("arm", "workflow", "case", "model", "effort", "grade")})
    return {"packet": packet_results, "review_followups": review_results, "runtime_followups": runtime_results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="validate witnesses and frozen inputs offline")
    mode.add_argument("--out", type=Path, help="run the comparison into a new file")
    mode.add_argument("--summarize", type=Path, help="summarize the recorded runs offline")
    mode.add_argument("--summarize-followups", type=Path, help="summarize the larger review and paired replays offline")
    parser.add_argument("--released", type=Path, default=SKILL)
    parser.add_argument("--claude", type=Path, default=HERE / "claude")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    parser.add_argument("--followups-from", type=Path, help="run the larger review and revisit nonpassing pairs")
    args = parser.parse_args()
    if args.followups_from and not (args.out or args.summarize_followups):
        parser.error("--followups-from requires --out or --summarize-followups")
    reviews, runtime, hashes = fixtures()
    if args.check:
        packet, _ = load_packet()
        print(f"Checked {len(reviews)} reviews and {sum(len(w['cases']) for w in runtime.values())} runtime cases.")
        print(f"Checked the larger review fixture with {len(packet['edits'])} edits.")
    elif args.summarize:
        print(json.dumps(summarize(json.loads(args.summarize.read_text()), reviews, runtime, hashes), indent=2))
    elif args.summarize_followups:
        summary = summarize_followups(json.loads(args.summarize_followups.read_text()),
                                      args.followups_from or HERE / "results.json", reviews, runtime, hashes)
        print(json.dumps(summary, indent=2))
    elif args.followups_from:
        follow_up(args, reviews, runtime, hashes)
    else:
        run(args, reviews, runtime, hashes)


if __name__ == "__main__":
    main()
