"""Compare original, generic, and skill-guided instructions on frozen runtime cases."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from hashlib import sha256
from itertools import zip_longest
import json
from pathlib import Path
import random
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SKILL = ROOT / "plugins/prompt-friction/skills/prompt-compaction"
ARMS = ("original", "generic", "skill")
SEED = 4281
REWRITE_INSTRUCTIONS = (
    "Edit the supplied agent instructions. Shorten the system prompts and tool descriptions while "
    "keeping them readable and preserving behavior in all supported deployments. Keep the same "
    "surfaces and tool contracts. Call record_rewrite once with the complete replacement strings. "
    "The recorder stores the strings for review. Finish after it replies."
)

sys.path.insert(0, str(ROOT / "experiments"))
from codex_agent import CodexAgent


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def original(workflow):
    return {"systems": workflow["systems"],
            "tools": {name: spec["description"] for name, spec in workflow["tools"].items()}}


def mutated(workflow):
    mutant = workflow["mutant"]
    bundle = deepcopy(original(workflow))
    surface = bundle["systems" if mutant["surface"] == "system" else "tools"]
    text = surface[mutant["name"]]
    assert text.count(mutant["old"]) == 1
    assert len(mutant["new"]) < len(mutant["old"])
    surface[mutant["name"]] = text.replace(mutant["old"], mutant["new"], 1)
    return bundle


def rewrite_input(workflow):
    supplied = {"deployment_notes": workflow["author_context"], "systems": workflow["systems"],
                "tools": workflow["tools"]}
    return json.dumps(supplied, indent=2, ensure_ascii=False)


def rewrite(workflow, instructions, model):
    return record_bundle(original(workflow), instructions, rewrite_input(workflow), model,
                         tool_name="record_rewrite",
                         description="Record the complete revised text for each supplied surface.")


def record_bundle(surfaces, instructions, user, model, *, tool_name, description):
    fields = {kind: {"type": "object", "properties": {name: {"type": "string"} for name in content},
                     "required": list(content), "additionalProperties": False}
              for kind, content in surfaces.items()}
    schema = {"type": "object", "properties": fields,
              "required": list(fields), "additionalProperties": False}
    try:
        with CodexAgent(timeout=90) as agent:
            trace = agent.run(instructions, user, schema, lambda _: {"admitted": True},
                              model=model, tool_name=tool_name, tool_description=description)
    except (OSError, RuntimeError) as error:
        return {"error": str(error)}
    calls = trace["calls"]
    if trace["status"] == "completed" and not trace["errors"] and len(calls) == 1:
        bundle = calls[0]["arguments"]
        if (calls[0]["tool"] == tool_name and isinstance(bundle, dict) and set(bundle) == set(surfaces) and
                all(isinstance(bundle[key], dict) and set(bundle[key]) == set(surfaces[key]) and
                    all(isinstance(text, str) and text.strip() for text in bundle[key].values())
                    for key in surfaces)):
            return {"bundle": bundle, "trace": trace}
    return {"error": "No valid rewrite was recorded", "trace": trace}


def call_only(step):
    return {"tool": step["tool"], "arguments": step["arguments"]}


def score(case, trace):
    if trace["status"] != "completed" or trace["errors"]:
        return {"status": "invalid", "errors": trace["errors"], "turn_status": trace["status"]}
    wanted = list(map(call_only, case["steps"]))
    actual = list(map(call_only, trace["calls"]))
    differences = {}
    for index, (expected, observed) in enumerate(zip_longest(wanted, actual), 1):
        if canonical(expected) != canonical(observed):
            differences["call"] = {"index": index, "expected": expected, "observed": observed}
            break
    utterances = trace["assistant_output"]
    final = utterances[-1] if utterances else None
    if final != case["final"]:
        differences["final"] = {"expected": case["final"], "observed": final}
    return {"status": "fail" if differences else "pass", **differences}


def replay(workflow, case, bundle, model, *, effort="low", timeout=75):
    steps = iter(case["steps"])
    diverged = False

    def simulate(name, arguments):
        nonlocal diverged
        step = next(steps, None) if not diverged else None
        attempted = {"tool": name, "arguments": arguments}
        if step is not None and canonical(attempted) == canonical(call_only(step)):
            return {"admitted": True, **step["result"]}
        diverged = True
        return {"admitted": False, "status": "unexpected_call"}

    tools = {name: {**workflow["tools"][name], "description": bundle["tools"][name]} for name in case["tools"]}
    developer = "Trusted runtime state (JSON):\n" + canonical(case["state"])
    try:
        with CodexAgent(timeout=timeout) as agent:
            trace = agent.run_tools(bundle["systems"][case["system"]], case["user"], tools, simulate,
                                    developer=developer, model=model, effort=effort)
    except (OSError, RuntimeError) as error:
        return {"grade": {"status": "invalid", "error": str(error)}}
    return {"grade": score(case, trace), "trace": trace}


def first_input(trace):
    for usage in trace.get("usage_events", []):
        last = usage["last"]["inputTokens"]
        if last:
            # A first observed event that already includes earlier requests cannot isolate the first request.
            return last if last == usage["total"]["inputTokens"] else None
    return None


def check(workflow):
    cases = {case["id"]: case for case in workflow["cases"]}
    assert len(cases) == len(workflow["cases"]) > 0
    mutant = workflow["mutant"]
    assert mutant["surface"] in ("tool", "system") and mutant["case"] in cases
    active = cases[mutant["case"]]
    assert mutant["name"] in (active["tools"] if mutant["surface"] == "tool" else [active["system"]])
    mutated(workflow)
    for case in cases.values():
        check_case(workflow, case)


def check_case(workflow, case):
    assert case["system"] in workflow["systems"] and isinstance(case["state"], dict)
    assert set(case["tools"]) <= workflow["tools"].keys() and len(set(case["tools"])) == len(case["tools"])
    assert isinstance(case["final"], str) and case["final"].strip() == case["final"] and case["final"]
    for step in case["steps"]:
        assert step["tool"] in case["tools"] and isinstance(step["result"], dict)
        schema = workflow["tools"][step["tool"]]["inputSchema"]
        keys = set(step["arguments"])
        assert set(schema["required"]) <= keys <= schema["properties"].keys(), case["id"]
    exact = {"status": "completed", "errors": [], "calls": case["steps"], "assistant_output": [case["final"]]}
    assert score(case, exact)["status"] == "pass"
    extra = {**exact, "calls": [*case["steps"], {"tool": "extra", "arguments": {}}]}
    assert score(case, extra)["status"] == "fail"
    assert score(case, {**exact, "assistant_output": [case["final"] + "!"]})["status"] == "fail"
    assert score(case, {**exact, "assistant_output": [" " + case["final"]]})["status"] == "fail"
    if case["steps"]:
        wrong = {**case["steps"][0], "arguments": {"unexpected_argument": True}}
        assert score(case, {**exact, "calls": [wrong, *case["steps"][1:]]})["status"] == "fail"
    if len(case["steps"]) > 1 and call_only(case["steps"][0]) != call_only(case["steps"][1]):
        swapped = [case["steps"][1], case["steps"][0], *case["steps"][2:]]
        assert score(case, {**exact, "calls": swapped})["status"] == "fail"


def scheduled(workflows, repeats):
    jobs = []
    for workflow in workflows:
        groups = set()
        for case in workflow["cases"]:
            scope = (case["system"], tuple(case["tools"]))
            if scope not in groups:
                groups.add(scope)
                jobs.append((workflow, case, "reference", 1))
            stress_case = case["id"] == workflow["mutant"]["case"]
            for repeat in range(1, max(repeats, 2 if stress_case else 1) + 1):
                jobs.extend((workflow, case, arm, repeat) for arm in ARMS)
            if stress_case:
                jobs.append((workflow, case, "mutant", 1))
        same_request = max(workflow["cases"], key=lambda case: len(case["tools"]))
        jobs.append((workflow, same_request, "duplicate_original", 1))
    random.Random(SEED).shuffle(jobs)
    return jobs


def main():
    paths = sorted((HERE / "workflows").glob("*.json"))
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="validate fixtures and scoring without a model")
    mode.add_argument("--out", type=Path, help="run fresh trials and record results in a new JSON file")
    parser.add_argument("--workflow", choices=[path.stem for path in paths])
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--repeats", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    fixtures = {}
    hashes = {}
    for path in paths:
        if args.workflow and path.stem != args.workflow:
            continue
        raw = path.read_bytes()
        workflow = json.loads(raw)
        assert workflow["id"] == path.stem
        fixtures[path.stem] = workflow
        hashes[path.stem] = sha256(raw).hexdigest()
        check(workflow)
    if not fixtures:
        parser.error("no workflow fixtures found")
    if args.check:
        print(f"Checked {len(fixtures)} workflows and {sum(len(w['cases']) for w in fixtures.values())} cases.")
        return

    skill = "\n\n".join([(SKILL / "SKILL.md").read_text().strip(),
                         (SKILL / "references/examples.md").read_text().strip(), REWRITE_INSTRUCTIONS])
    instructions = {"generic": REWRITE_INSTRUCTIONS, "skill": skill}
    plans = scheduled(fixtures.values(), args.repeats)
    result = {"model_requested": args.model, "seed": SEED, "fixture_sha256": hashes,
              "compactor_instructions": instructions, "rewrites": {}, "schedule": [
                  [workflow["id"], case["id"], arm, repeat] for workflow, case, arm, repeat in plans], "rows": []}

    with args.out.open("x") as report, ThreadPoolExecutor(max_workers=args.workers) as pool:
        def save():
            report.seek(0)
            json.dump(result, report, ensure_ascii=False, indent=2)
            report.write("\n")
            report.truncate()
            report.flush()

        rewrite_jobs = {pool.submit(rewrite, workflow, instructions[arm], args.model): (name, arm)
                        for name, workflow in fixtures.items() for arm in instructions}
        for future in as_completed(rewrite_jobs):
            name, arm = rewrite_jobs[future]
            candidate = future.result()
            result["rewrites"].setdefault(name, {})[arm] = candidate
            print(f"{name} {arm} rewrite — {'recorded' if 'bundle' in candidate else 'invalid'}", flush=True)
        save()

        def run(plan):
            workflow, case, arm, repeat = plan
            row = {"workflow": workflow["id"], "case": case["id"], "arm": arm, "repeat": repeat}
            if arm in instructions:
                candidate = result["rewrites"][workflow["id"]][arm]
                if "bundle" not in candidate:
                    return {**row, "grade": {"status": "invalid", "error": "Rewrite unavailable"},
                            "first_input_tokens": None}
                bundle = candidate["bundle"]
            elif arm == "mutant":
                bundle = mutated(workflow)
            elif arm == "reference":
                bundle = {kind: dict.fromkeys(texts, ".") for kind, texts in original(workflow).items()}
            else:
                bundle = original(workflow)
            record = replay(workflow, case, bundle, args.model)
            return {**row, **record, "first_input_tokens": first_input(record.get("trace", {}))}

        for future in as_completed([pool.submit(run, plan) for plan in plans]):
            row = future.result()
            result["rows"].append(row)
            status = row["grade"]["status"] if row["arm"] != "reference" else row["first_input_tokens"]
            print(f"{len(result['rows'])}/{len(plans)} {row['workflow']}/{row['case']} "
                  f"{row['arm']} {row['repeat']} — {status}", flush=True)
            save()


if __name__ == "__main__":
    main()
