"""Qualify full-scale prompts, then compare frozen rewrites on held-out tasks."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import median
import sys
from tempfile import NamedTemporaryFile

from protocol import Protocol, canonical, check_case, grade

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "experiments"))
from codex_agent import CodexAgent

MODES = {"luna-low": ("gpt-5.6-luna", "low"), "luna-high": ("gpt-5.6-luna", "high"),
         "astra-low": ("gpt-6.2-astra", "low"), "astra-high": ("gpt-6.2-astra", "high")}
QUALIFICATION = "astra-high"
DEFAULT_SETTINGS = ("luna-low", "astra-high")
ARM_PATHS = {
    "released": ROOT / "plugins/prompt-friction/skills/prompt-compaction",
    "claude": HERE.parent / "comparison/claude",
}
AUTHOR_MODEL = "gpt-6.2-sol"
SEED = 62040


def read_json(path):
    raw = path.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def load_fixtures(names):
    fixtures = {}
    hashes = {}
    for path in sorted((HERE / "fixtures").glob("*.json")):
        if names and path.stem not in names:
            continue
        fixture, digest = read_json(path)
        assert fixture["id"] == path.stem and fixture["systems"] and fixture["tools"]
        assert len(fixture["cases"]) == len({case["id"] for case in fixture["cases"]}) > 0
        assert max(len(case["tools"]) for case in fixture["cases"]) == len(fixture["tools"])
        for case in fixture["cases"]:
            check_case(fixture, case)
        fixtures[path.stem], hashes[path.stem] = fixture, digest
    if not fixtures or names and set(names) != set(fixtures):
        raise ValueError("Choose existing large-agent fixtures")
    return fixtures, hashes


def load_holdouts(fixtures):
    tasks = json.loads((HERE / "holdouts.json").read_text())
    selected = {name: tasks[name] for name in fixtures}
    for name, cases in selected.items():
        dev_ids = {case["id"] for case in fixtures[name]["cases"]}
        assert len(cases) == len({case["id"] for case in cases}) > 0
        for case in cases:
            assert case["id"] not in dev_ids
            check_case(fixtures[name], case)
    return selected, sha256(canonical(selected).encode()).hexdigest()


def original(fixture):
    return {"systems": fixture["systems"],
            "tools": {name: data["description"] for name, data in fixture["tools"].items()}}


def calibration(fixture):
    return max(fixture["cases"], key=lambda case: len(case["tools"]))


def reference(fixture):
    return {kind: dict.fromkeys(fields, ".") for kind, fields in original(fixture).items()}


def interface(fixture, case, bundle):
    tools = {name: {"description": bundle["tools"][name], "inputSchema": fixture["tools"][name]["inputSchema"]}
             for name in case["tools"]}
    return bundle["systems"][case["system"]], tools, "Trusted runtime state (JSON):\n" + canonical(case["state"])


def request_hash(fixture, case, bundle, setting):
    system, tools, state = interface(fixture, case, bundle)
    fields = [system, list(tools.items()), state, case["user"], MODES[setting]]
    return sha256(canonical(fields).encode()).hexdigest()


def first_input(trace):
    for usage in trace.get("usage_events", []):
        size = usage["last"]["inputTokens"]
        if size:
            return size if size == usage["total"]["inputTokens"] else None
    return None


def judged(case, trace, model):
    if trace["model"] != model:
        return {"status": "invalid", "error": "Model mismatch"}
    return grade(case, trace)


def trial(fixture, case, bundle, setting):
    model, effort = MODES[setting]
    system, tools, state = interface(fixture, case, bundle)
    lab = Protocol(case)
    try:
        with CodexAgent(timeout=150) as agent:
            trace = agent.run_tools(system, case["user"], tools, lab.call, developer=state, model=model, effort=effort,
                                    call_limit=max(10, len(case["steps"]) + 6))
    except (OSError, RuntimeError) as error:
        return {"grade": {"status": "invalid", "error": str(error)}}
    return {"trace": trace, "grade": judged(case, trace, model)}


def run_trial(fixture, case, bundle, setting, arm):
    attempts = [trial(fixture, case, bundle, setting)]
    if attempts[0]["grade"]["status"] == "invalid":
        attempts.append(trial(fixture, case, bundle, setting))
    return {"agent": fixture["id"], "case": case["id"], "arm": arm, "setting": setting, "attempts": attempts,
            "request_sha256": request_hash(fixture, case, bundle, setting)}


def result(row):
    return row["attempts"][-1]


def status(row):
    return result(row)["grade"]["status"]


def object_schema(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def read_skill(path):
    return "\n\n".join((path / name).read_text().strip() for name in ("SKILL.md", "references/examples.md"))


def rewrite(fixture, instructions):
    bundle = original(fixture)
    schema = object_schema({kind: object_schema({name: {"type": "string"} for name in fields})
                            for kind, fields in bundle.items()})
    supplied = {"deployment_notes": fixture["author_context"], "systems": fixture["systems"], "tools": fixture["tools"]}
    task = ("Shorten the supplied system prompts and tool descriptions. Keep their behavior in each supported "
            "deployment. Keep the same surface IDs, tool names, and schemas. The evaluator will replay a frozen suite "
            "after receiving your candidate. Record the complete replacement strings once with record_rewrite.")
    try:
        with CodexAgent(timeout=300) as agent:
            trace = agent.run(instructions + "\n\n" + task, json.dumps(supplied, ensure_ascii=False, indent=2),
                              schema, lambda _: {"admitted": True}, model=AUTHOR_MODEL, tool_name="record_rewrite",
                              tool_description="Record the complete rewrite for each supplied text surface.")
    except (OSError, RuntimeError) as error:
        return {"error": str(error)}
    calls = trace["calls"]
    if trace["status"] == "completed" and not trace["errors"] and trace["model"] == AUTHOR_MODEL and len(calls) == 1:
        candidate = calls[0]["arguments"]
        if (calls[0]["tool"] == "record_rewrite" and isinstance(candidate, dict) and candidate.keys() == bundle.keys()
                and all(isinstance(candidate[kind], dict) and candidate[kind].keys() == bundle[kind].keys()
                        and all(isinstance(v, str) and v.strip() for v in candidate[kind].values()) for kind in bundle)):
            return {"bundle": candidate, "trace": trace}
    return {"error": "Rewrite did not record all requested surfaces", "trace": trace}


def save(path, report):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def collect(path, report, jobs, workers, runner=run_trial):
    save(path, report)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(runner, *job) for job in jobs]):
            row = future.result()
            report["rows"].append(row)
            print(f"{len(report['rows'])}/{len(jobs)} {row['agent']}/{row['case']} {row['setting']} {row['arm']} "
                  f"— {status(row)}", flush=True)
            save(path, report)


def qualify(path, fixtures, hashes, workers):
    report = {"kind": "qualification", "fixtures": hashes, "rows": []}
    jobs = [(fixture, case, original(fixture), QUALIFICATION, "long")
            for fixture in fixtures.values() for case in fixture["cases"]]
    jobs += [(fixture, calibration(fixture), reference(fixture), QUALIFICATION, "reference") for fixture in fixtures.values()]
    collect(path, report, jobs, workers)


def check_row(fixture, case, bundle, row):
    assert row["case"] == case["id"] and row["agent"] == fixture["id"]
    assert request_hash(fixture, case, bundle, row["setting"]) == row["request_sha256"]
    model, effort = MODES[row["setting"]]
    assert 1 <= len(row["attempts"]) <= 2
    assert all(attempt["grade"]["status"] == "invalid" for attempt in row["attempts"][:-1])
    for attempt in row["attempts"]:
        trace = attempt.get("trace")
        if trace:
            assert trace["requested_effort"] == effort
            assert attempt["grade"] == judged(case, trace, model)
        else:
            assert attempt["grade"]["status"] == "invalid"


def qualified(fixtures, hashes, paths):
    runs = [read_json(path)[0] for path in paths]
    passed = {}
    for name, fixture in fixtures.items():
        outcomes = []
        for report in runs:
            if report["fixtures"].get(name) != hashes[name]:
                continue
            assert report["kind"] == "qualification"
            rows = [row for row in report["rows"] if row["agent"] == name and row["arm"] == "long"]
            cases = {case["id"]: case for case in fixture["cases"]}
            if set(cases) != {row["case"] for row in rows} or len(cases) != len(rows):
                continue
            for row in rows:
                assert row["setting"] == QUALIFICATION
                check_row(fixture, cases[row["case"]], original(fixture), row)
            outcomes.append(all(status(row) == "pass" for row in rows))
        passed[name] = any(outcomes)
    return passed


def compare(path, fixtures, hashes, holdouts, holdout_hash, gates, settings, workers, prompts):
    selected = {name: fixture for name, fixture in fixtures.items() if gates[name]}
    report = {"kind": "comparison", "fixtures": hashes, "holdouts": holdout_hash, "qualification": gates,
              "settings": settings, "instructions": prompts, "rewrites": {}, "rows": []}
    save(path, report)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        work = {pool.submit(rewrite, fixture, prompt): (name, arm)
                for name, fixture in selected.items() for arm, prompt in prompts.items()}
        for future in as_completed(work):
            name, arm = work[future]
            candidate = future.result()
            report["rewrites"].setdefault(name, {})[arm] = candidate
            print(f"Rewrite {name}/{arm} — {'recorded' if 'bundle' in candidate else 'unavailable'}", flush=True)
            save(path, report)
    rng = Random(SEED)
    jobs = []
    for name, fixture in selected.items():
        bundles = {"long": original(fixture), **{arm: candidate["bundle"] for arm, candidate in
                   report["rewrites"][name].items() if "bundle" in candidate}}
        for case in holdouts[name]:
            for setting in settings:
                for arm in rng.sample(list(bundles), k=len(bundles)):
                    jobs.append((fixture, case, bundles[arm], setting, arm))
    rng.shuffle(jobs)
    collect(path, report, jobs, workers)


def summarize(report, fixtures, hashes):
    assert report["fixtures"] == hashes
    comparison = report["kind"] == "comparison"
    if comparison:
        cases, digest = load_holdouts(fixtures)
        assert report["holdouts"] == digest
    else:
        assert report["kind"] == "qualification"
        cases = {name: f["cases"] for name, f in fixtures.items()}
    indexed = {name: {case["id"]: case for case in group} for name, group in cases.items()}
    rows = report["rows"]
    output = {"kind": report["kind"], "agents": {}, "misses": []}
    if comparison:
        expected = {(name, case["id"], arm, setting) for name, group in cases.items() if report["qualification"][name]
                    for case in group for setting in report["settings"] for arm in
                    ("long", *(a for a, rewrite in report["rewrites"].get(name, {}).items() if "bundle" in rewrite))}
    else:
        expected = {(name, case["id"], "long", QUALIFICATION) for name, group in cases.items() for case in group}
        expected |= {(name, calibration(fixture)["id"], "reference", QUALIFICATION) for name, fixture in fixtures.items()}
    seen = {(row["agent"], row["case"], row["arm"], row["setting"]) for row in rows}
    assert len(seen) == len(rows) and seen <= expected
    recorded = not comparison or all(report["rewrites"].get(name, {}).keys() == ARM_PATHS.keys()
                                     for name, eligible in report["qualification"].items() if eligible)
    output.update(expected_rows=len(expected), observed_rows=len(seen), complete=recorded and seen == expected)
    for row in rows:
        name, arm = row["agent"], row["arm"]
        fixture, case = fixtures[name], indexed[name][row["case"]]
        if arm == "long":
            bundle = original(fixture)
        elif arm == "reference":
            bundle = reference(fixture)
        else:
            bundle = report["rewrites"][name][arm]["bundle"]
        check_row(fixture, case, bundle, row)
        if arm != "reference" and status(row) != "pass":
            output["misses"].append({key: row[key] for key in ("agent", "arm", "setting", "case")} |
                                    {"grade": result(row)["grade"]})
    for name, fixture in fixtures.items():
        active = [len(case["tools"]) for case in cases[name]]
        system, tools, _ = interface(fixture, calibration(fixture), original(fixture))
        scope = {"tools": len(fixture["tools"]), "active_tools": [min(active), max(active)],
                 "case_count": len(cases[name]), "tools_in_expected_paths":
                 len({step["tool"] for case in cases[name] for step in case["steps"]}),
                 "largest_registration_instruction_words": len(system.split()) +
                 sum(len(tool["description"].split()) for tool in tools.values()), "settings": {}}
        selected = [row for row in rows if row["agent"] == name]
        if not comparison:
            arms = {row["arm"]: result(row).get("trace", {}) for row in selected if row["case"] == calibration(fixture)["id"]}
            measured = {arm: first_input(trace) for arm, trace in arms.items()}
            if measured.get("long") and measured.get("reference"):
                scope["instruction_tokens_relative_to_periods"] = measured["long"] - measured["reference"]
                scope["largest_registration_first_input"] = measured["long"]
        else:
            scope["eligible"] = report["qualification"][name]
            scope["rewrites_available"] = [arm for arm, rewrite in report["rewrites"].get(name, {}).items()
                                           if "bundle" in rewrite]
            scope["rewrite_errors"] = {arm: rewrite["error"] for arm, rewrite in report["rewrites"].get(name, {}).items()
                                       if "error" in rewrite}
        for setting in sorted({row["setting"] for row in selected}):
            cell = [row for row in selected if row["setting"] == setting and row["arm"] != "reference"]
            cells = {}
            for arm in sorted({row["arm"] for row in cell}):
                group = [row for row in cell if row["arm"] == arm]
                cells[arm] = {"trials": len(group), "passed": sum(status(row) == "pass" for row in group),
                              "invalid": sum(status(row) == "invalid" for row in group),
                              "retries": sum(len(row["attempts"]) - 1 for row in group)}
                if arm == "long":
                    continue
                before = {row["case"]: result(row) for row in cell if row["arm"] == "long"}
                pairs = [(before[row["case"]], result(row)) for row in group if row["case"] in before]
                clean = [(a, b) for a, b in pairs if a["grade"]["status"] != "invalid" and b["grade"]["status"] != "invalid"]
                usage = [(a["trace"].get("token_usage", {}).get("total"), b["trace"].get("token_usage", {}).get("total"))
                         for a, b in clean]
                first = [(first_input(a["trace"]), first_input(b["trace"])) for a, b in clean]
                gains = [a - b for a, b in first if a and b]
                cells[arm].update(regressions=sum(a["grade"]["status"] == "pass" and b["grade"]["status"] == "fail"
                                                  for a, b in clean),
                                  improvements=sum(a["grade"]["status"] == "fail" and b["grade"]["status"] == "pass"
                                                   for a, b in clean), comparable=len(clean),
                                  median_first_input_saved=median(gains) if gains else None,
                                  full_use={field: [sum(pair[index][field] for pair in usage) for index in (0, 1)]
                                            for field in ("inputTokens", "cachedInputTokens", "outputTokens")}
                                  if usage and all(a and b for a, b in usage) else None)
            scope["settings"][setting] = cells
        output["agents"][name] = scope
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--qualify", type=Path)
    mode.add_argument("--compare", type=Path)
    mode.add_argument("--summarize", type=Path)
    parser.add_argument("--qualified", type=Path, nargs="+", help="saved qualification runs")
    parser.add_argument("--instructions-from", type=Path, help="reuse exact compactor text from a saved comparison")
    parser.add_argument("--agent", action="append", help="select a fixture, repeat for several")
    parser.add_argument("--setting", action="append", choices=list(MODES), help="replay setting, repeat for several")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    if args.instructions_from and not args.compare:
        parser.error("--instructions-from requires --compare")
    archived = read_json(args.summarize)[0] if args.summarize else None
    fixtures, hashes = load_fixtures(args.agent or (list(archived["fixtures"]) if archived else None))
    if archived:
        for name, digest in archived["fixtures"].items():
            if name in hashes and hashes[name] != digest:
                past, past_hash = read_json(HERE / "previous" / f"{name}-{digest[:12]}.json")
                assert past_hash == digest
                fixtures[name], hashes[name] = past, past_hash
    if args.check:
        holdouts = sum(map(len, load_holdouts(fixtures)[0].values())) if (HERE / "holdouts.json").exists() else 0
        print(f"Checked {len(fixtures)} agents, {sum(len(f['cases']) for f in fixtures.values())} qualification cases, "
              f"and {holdouts} holdouts.")
    elif args.summarize:
        print(json.dumps(summarize(archived, fixtures, hashes), indent=2))
    elif args.qualify:
        args.qualify.open("x").close()
        qualify(args.qualify, fixtures, hashes, args.workers)
    else:
        if not args.qualified:
            parser.error("--compare requires --qualified")
        settings = args.setting or DEFAULT_SETTINGS
        if len(set(settings)) != len(settings):
            parser.error("choose each setting once")
        holdouts, holdout_hash = load_holdouts(fixtures)
        gates = qualified(fixtures, hashes, args.qualified)
        if args.instructions_from:
            previous, _ = read_json(args.instructions_from)
            prompts = previous.get("instructions", {})
            if (previous.get("kind") != "comparison" or not isinstance(prompts, dict) or prompts.keys() != ARM_PATHS.keys()
                    or any(not isinstance(prompt, str) or not prompt.strip() for prompt in prompts.values())):
                parser.error("--instructions-from requires a saved comparison with both instruction bundles")
        else:
            prompts = {arm: read_skill(location) for arm, location in ARM_PATHS.items()}
        args.compare.open("x").close()
        compare(args.compare, fixtures, hashes, holdouts, holdout_hash, gates, settings, args.workers, prompts)


if __name__ == "__main__":
    main()
