"""Author long prompts, qualify them, then compact and replay the exact cases."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hard"))
from run import (REWRITE_INSTRUCTIONS, SKILL, check_case, first_input, record_bundle,
                 replay, rewrite, score)

AUTHOR_INSTRUCTIONS = (
    "Write the initial system prompts and tool descriptions for the supplied agent. Use detailed, "
    "descriptive English as a developer would use for a real workflow. Spell out the policy, how to "
    "interpret state and results, and why a boundary changes the next step when that explanation "
    "helps. Aim for roughly 450 to 750 words across the surfaces when the policy warrants it. Avoid "
    "padding or unrelated examples. Preserve thresholds, tool argument provenance, scope, ordering, "
    "exceptions, and exact terminal statuses. Require a single plain-text receipt after all tools "
    "finish and keep progress messages out of the runtime. Write each supplied surface in full. "
    "Call record_original once with the complete strings and finish after it replies."
)


def author_input(fixture):
    brief = {"deployment_notes": fixture["author_context"], "business_contract": fixture["contract"],
             "system_names": fixture["systems"], "tools": fixture["tools"]}
    return json.dumps(brief, ensure_ascii=False, indent=2)


def runtime_workflow(fixture, bundle):
    return {
        "author_context": fixture["author_context"], "systems": bundle["systems"],
        "tools": {name: {"description": bundle["tools"][name], "inputSchema": tool["inputSchema"]}
                  for name, tool in fixture["tools"].items()},
    }


def receipt_order(case):
    return ["call"] * len(case["steps"]) + ["message"]


def grade_receipt(case, trace):
    expected = receipt_order(case)
    actual = trace.get("output_order")
    if actual != expected:
        return {"status": "fail", "receipt_order": {"expected": expected, "observed": actual}}
    for step, call in zip(case["steps"], trace["calls"], strict=True):
        expected_result = {"admitted": True, **step["result"]}
        if call["simulator"] != expected_result:
            return {"status": "invalid", "error": "The simulator reply differed from the frozen script"}
    return {"status": "pass"}


def run_case(workflow, case, bundle, model, repeat, *, effort="low", timeout=75):
    row = replay(workflow, case, bundle, model, effort=effort, timeout=timeout)
    trace = row.get("trace", {})
    if row["grade"]["status"] == "pass":
        row["grade"] = grade_receipt(case, trace)
    return {"case": case["id"], "repeat": repeat, "first_input_tokens": first_input(trace), **row}


def check_fixture(fixture):
    ids = [case["id"] for case in fixture["cases"]]
    assert ids and len(set(ids)) == len(ids) and fixture["stress_case"] in ids
    assert fixture["systems"] and len(set(fixture["systems"])) == len(fixture["systems"])
    for case in fixture["cases"]:
        check_case(fixture, case)
        valid = {"calls": [{"simulator": {"admitted": True, **step["result"]}} for step in case["steps"]],
                 "output_order": receipt_order(case)}
        assert grade_receipt(case, valid)["status"] == "pass"
        assert grade_receipt(case, {**valid, "output_order": ["message", *valid["output_order"]]})["status"] == "fail"
        if case["steps"]:
            early = {**valid, "output_order": ["message", *receipt_order(case)[:-1]]}
            assert grade_receipt(case, early)["status"] == "fail"


def all_pass(rows):
    return bool(rows) and all(row["grade"]["status"] == "pass" for row in rows)


def measurements(long, short, references):
    before = {(r["case"], r["repeat"]): r["first_input_tokens"] for r in long}
    after = {(r["case"], r["repeat"]): r["first_input_tokens"] for r in short}
    if before.keys() != after.keys() or not all(before.values()) or not all(after.values()):
        return None
    scopes = []
    for row in references:
        key = (row["case"], row["repeat"])
        reference = row["first_input_tokens"]
        if not reference or min(before[key], after[key]) <= reference:
            return None
        scopes.append({"case": row["case"], "long": before[key] - reference, "short": after[key] - reference,
                       "reference": reference})
    savings = [count - after[key] for key, count in before.items()]
    return {"instruction_estimates": scopes, "first_input_saved_min_median_max":
            [min(savings), median(savings), max(savings)], "median_first_request_percent_saved":
            median(100 * (count - after[key]) / count for key, count in before.items())}


def build(fixture, model, compactor):
    name = fixture["id"]
    layout = {"systems": fixture["systems"], "tools": fixture["tools"]}
    authored = record_bundle(layout, AUTHOR_INSTRUCTIONS, author_input(fixture), model,
                             tool_name="record_original", description="Record the developer's finished prompt texts.")
    result = {"author": authored, "phases": ["author"], "status": "author_failed"}
    if "bundle" not in authored:
        print(f"{name} — author failed", flush=True)
        return result
    long = authored["bundle"]
    workflow = runtime_workflow(fixture, long)
    jobs = [(case, repeat) for case in fixture["cases"]
            for repeat in range(1, 3 if case["id"] == fixture["stress_case"] else 2)]

    def validate(arm, bundle):
        rows = []
        for case, repeat in jobs:
            row = run_case(workflow, case, bundle, model, repeat)
            rows.append(row)
            print(f"{name}/{case['id']} {arm} {repeat} — {row['grade']['status']}", flush=True)
        result[arm] = rows
        result["phases"].append(f"verify_{arm}")
        return all_pass(rows)

    result["status"] = "long_failed"
    if not validate("long", long):
        print(f"{name} — long baseline failed, compaction skipped", flush=True)
        return result

    print(f"{name} — long baseline passes {len(jobs)}/{len(jobs)}, starting compaction", flush=True)
    compacted = rewrite(workflow, compactor, model)
    result.update(short_author=compacted, status="rewrite_failed")
    result["phases"].append("compact")
    if "bundle" not in compacted:
        print(f"{name} — compaction failed to record a rewrite", flush=True)
        return result
    short = compacted["bundle"]
    result["status"] = "short_failed"
    if not validate("short", short):
        print(f"{name} — short replay failed", flush=True)
        return result

    reference_bundle = {kind: dict.fromkeys(texts, ".") for kind, texts in long.items()}
    scopes = set()
    result["reference"] = []
    for case in fixture["cases"]:
        scope = (case["system"], tuple(case["tools"]))
        if scope in scopes:
            continue
        scopes.add(scope)
        result["reference"].append(run_case(workflow, case, reference_bundle, model, 1))
    measured = measurements(result["long"], result["short"], result["reference"])
    result.update(measurements=measured, status="unmeasured")
    result["phases"].append("measure")
    if measured is not None:
        smallest, typical, _ = measured["first_input_saved_min_median_max"]
        result["status"] = "verified" if smallest >= 0 and typical > 0 else "no_savings"
    print(f"{name} — {result['status']}", flush=True)
    return result


def verify_saved(example, fixture, model):
    assert example["phases"] == ["author", "verify_long", "compact", "verify_short", "measure"]
    cases = {case["id"]: case for case in fixture["cases"]}
    expected = [(name, repeat) for name in cases for repeat in (range(1, 3) if name == fixture["stress_case"] else (1,))]
    for arm, origin in (("long", "author"), ("short", "short_author")):
        record = example[origin]
        assert record["trace"]["model"] == model and record["trace"]["status"] == "completed"
        call, = record["trace"]["calls"]
        assert record["bundle"] == call["arguments"]
        rows = example[arm]
        assert [(row["case"], row["repeat"]) for row in rows] == expected
        for row in rows:
            trace, case = row["trace"], cases[row["case"]]
            assert trace["model"] == model
            assert score(case, trace)["status"] == grade_receipt(case, trace)["status"] == "pass"
    for row in [*example["long"], *example["short"], *example["reference"]]:
        assert row["trace"]["model"] == model and row["first_input_tokens"] == first_input(row["trace"])
    measured = measurements(example["long"], example["short"], example["reference"])
    assert measured == example["measurements"]
    minimum, typical, _ = measured["first_input_saved_min_median_max"]
    assert minimum >= 0 and typical > 0


def render(results, fixtures, digests):
    verified = {}
    seen = set()
    for result in results:
        for name, example in result["examples"].items():
            if name not in fixtures:
                continue
            assert digests[name] == result["fixture_sha256"][name], f"Fixture changed since the run: {name}"
            assert name not in seen, f"Choose one saved run for {name}"
            seen.add(name)
            if example["status"] == "verified":
                verify_saved(example, fixtures[name], result["model"])
                verified[name] = (example, result["model"])
    print("# Long versus compact prompts\n")
    print("Each pair passed the same frozen cases. A fresh agent wrote the long version. "
          "Compaction began after the long version passed. "
          "The prompt blocks show the exact tested text. The tool schemas stay the same.\n")
    if not verified:
        print("No prompt pairs passed all checks in these runs.")
    for name, (example, model) in sorted(verified.items()):
        fixture = fixtures[name]
        bundles = (("Long", example["author"]["bundle"]), ("Compact", example["short_author"]["bundle"]))
        before, after = [sum(len(text.split()) for surface in bundle.values() for text in surface.values())
                         for _, bundle in bundles]
        trials = len(example["long"])
        print(f"## {fixture['title']}\n")
        print(f"**Long and compact both passed {trials}/{trials} trials on `{model}`.** "
              f"The complete authored bundle went from {before} to {after} words. "
              f"The compact version saved a median of **{example['measurements']['first_input_saved_min_median_max'][1]:g} "
              "tokens per first request**.\n")
        print("| Hard case | What both prompts had to do |\n| --- | --- |")
        for case in fixture["cases"]:
            print(f"| `{case['id']}` | {case['why']} Final receipt `{case['final']}`. |")
        print()
        print("| Tool setup case | Estimated instruction tokens, long → compact |\n| --- | ---: |")
        for scope in example["measurements"]["instruction_estimates"]:
            reduction = 100 * (scope["long"] - scope["short"]) / scope["long"]
            print(f"| `{scope['case']}` | {scope['long']} → {scope['short']} ({reduction:.1f}% saved) |")
        print()
        for label, bundle in bundles:
            print(f"### {label}\n")
            for kind, section in (("systems", "System prompt"), ("tools", "Tool description")):
                for surface, text in bundle[kind].items():
                    fence = "~~~"
                    while fence in text:
                        fence += "~"
                    print(f"#### {section} for `{surface}`\n\n{fence}text\n{text}\n{fence}\n")


def main():
    paths = sorted((HERE / "fixtures").glob("*.json"))
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="check fixture and grader without model calls")
    mode.add_argument("--out", type=Path, help="build and verify fresh examples in a new JSON file")
    mode.add_argument("--render", type=Path, nargs="+", help="render passing prompt pairs from saved runs to Markdown")
    parser.add_argument("--example", choices=[path.stem for path in paths])
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--model", default="gpt-6.2-sol")
    args = parser.parse_args()
    fixtures, digests = {}, {}
    for path in paths:
        if args.example and path.stem != args.example:
            continue
        raw = path.read_bytes()
        fixture = json.loads(raw)
        assert fixture["id"] == path.stem
        check_fixture(fixture)
        fixtures[path.stem] = fixture
        digests[path.stem] = sha256(raw).hexdigest()
    if not fixtures:
        parser.error("no example fixture found")
    if args.check:
        print(f"Checked {len(fixtures)} briefs and {sum(len(f['cases']) for f in fixtures.values())} frozen cases.")
        return
    if args.render:
        render([json.loads(path.read_text()) for path in args.render], fixtures, digests)
        return

    compactor = "\n\n".join([(SKILL / "SKILL.md").read_text().strip(),
                              (SKILL / "references/examples.md").read_text().strip(), REWRITE_INSTRUCTIONS])
    result = {"model": args.model, "fixture_sha256": digests, "author_instructions": AUTHOR_INSTRUCTIONS,
              "compactor_instructions": compactor, "examples": {}}
    with args.out.open("x") as file, ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(build, fixture, args.model, compactor): name for name, fixture in fixtures.items()}
        for future in as_completed(jobs):
            result["examples"][jobs[future]] = future.result()
            file.seek(0)
            json.dump(result, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.truncate()
            file.flush()


if __name__ == "__main__":
    main()
