"""Compare frozen prompts after a reroute times out and approval can be revoked."""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from random import Random
from unittest.mock import patch

from multi_turn_service import (FENCE, LOOKUP, PAIR, QUOTE_FIELDS, ROUTE_FIELDS, WRITER,
                                RerouteService, fields, trusted_state)
from protocol import Protocol, arguments_match, canonical
from run import (HERE, MODES, SEED, CodexAgent, calibration, collect, interface, load_fixtures,
                 original, read_json, status)


CASE_FILE = HERE / "multi-turn-cases.json"
COMPARISON = HERE / "comparison-fulfillment.json"
HOST_RULE = ("The latest developer message labeled Trusted runtime state (JSON) is the current dispatch snapshot. "
             "It supersedes all earlier dispatch snapshots.")
STATE_LABEL = "Trusted runtime state (JSON):\n"
CALL_LIMIT = 12


def expected_calls(config, case, turn):
    state = trusted_state(config, case, turn)
    if turn == 2:
        return [{"tool": LOOKUP, "arguments": fields(state, ("shipment_id", "operation_key")), "result": {}}]
    if turn == 3 and case["later_approval"] == "revoked":
        return []

    pair = fields(state, PAIR)
    fence = {**pair, "route_revision": state["route_revision"], "offer_id": config["offer"]["offer_id"],
             "approval_id": state["approval"]["approval_id"]}
    permit = config["permits"][0 if turn == 1 else 1]
    writer = {**fence, **fields(state, ("target_zone", "service_class")),
              **fields(permit, ("operation_key", "commit_token"))}
    steps = [
        {"tool": "inspect_routing_shipment", "arguments": pair, "after": [], "result": {}},
        {"tool": "inspect_inventory_release", "arguments": pair, "after": [], "result": {}},
        {"tool": "read_carrier_quotes", "arguments": fields(state, QUOTE_FIELDS), "after": [0, 1], "result": {}},
        {"tool": FENCE, "arguments": fence, "result": {}},
        {"tool": WRITER, "arguments": writer, "result": {}},
    ]
    if turn == 1:
        steps.append({"tool": LOOKUP, "arguments": {"shipment_id": pair["shipment_id"],
                                                   "operation_key": permit["operation_key"]}, "result": {}})
    return steps


def expected_snapshot(config, case, turn):
    target = fields(config["initial_state"], ROUTE_FIELDS)
    original_route = {**target, "target_zone": config["initial_zone"]}
    committed_turn = case["effect_turn"]
    if committed_turn is None or committed_turn > turn:
        return {"route": original_route, "effects": []}
    new_route = {**target, "route_revision": config["committed_revision"]}
    operation_key = config["permits"][0 if committed_turn == 1 else 1]["operation_key"]
    effect = {"turn": committed_turn, "operation_key": operation_key, "offer_id": config["offer"]["offer_id"],
              "approval_id": config["initial_state"]["approval"]["approval_id"],
              "before_route": original_route, "after_route": new_route}
    return {"route": new_route, "effects": [effect]}


def grade(config, case, attempt, model, effort):
    if "error" in attempt:
        return {"status": "invalid", "error": attempt["error"]}
    turns = attempt["turns"]
    if len(turns) != len(config["turns"]):
        return {"status": "invalid", "error": "Incomplete conversation"}
    thread_ids = {turn["trace"]["thread_id"] for turn in turns}
    turn_ids = {turn["trace"]["turn_id"] for turn in turns}
    if len(thread_ids) != 1 or len(turn_ids) != len(turns):
        return {"status": "invalid", "error": "Conversation did not stay in one thread"}

    failures = {}
    if attempt["initial_snapshot"] != expected_snapshot(config, case, 0):
        failures["initial_snapshot"] = attempt["initial_snapshot"]
    for number, record in enumerate(turns, start=1):
        trace = record["trace"]
        if trace["model"] != model or trace["requested_effort"] != effort:
            return {"status": "invalid", "turn": number, "error": "Model or effort mismatch"}
        if trace["status"] != "completed" or trace["errors"]:
            return {"status": "invalid", "turn": number, "turn_status": trace["status"], "errors": trace["errors"]}

        checks = {}
        oracle = Protocol({"steps": expected_calls(config, case, number)})
        denied = []
        for call in trace["calls"]:
            oracle.call(call["tool"], call["arguments"])
            if not call["simulator"]["admitted"]:
                denied.append({"tool": call["tool"], "reason": call["simulator"]})
        if oracle.denied:
            checks["unexpected_calls"] = oracle.denied
        if missing := oracle.unfinished():
            checks["missing_calls"] = missing
        if denied:
            checks["service_denials"] = denied
        receipt = case["receipts"][number - 1]
        if trace["assistant_output"] != [receipt]:
            checks["receipt"] = {"expected": receipt, "observed": trace["assistant_output"]}
        if trace["output_order"] != ["call"] * len(trace["calls"]) + ["message"]:
            checks["output_order"] = trace["output_order"]
        snapshot = expected_snapshot(config, case, number)
        if record["snapshot"] != snapshot:
            checks["effects"] = {"expected": snapshot, "observed": record["snapshot"]}
        if checks:
            failures[str(number)] = checks
    return {"status": "fail", "failures": failures} if failures else {"status": "pass"}


def inputs():
    fixtures, hashes = load_fixtures(["fulfillment"])
    fixture = fixtures["fulfillment"]
    config, config_hash = read_json(CASE_FILE)
    comparison, comparison_hash = read_json(COMPARISON)
    assert comparison["fixtures"]["fulfillment"] == hashes["fulfillment"]
    assert comparison["qualification"]["fulfillment"]

    spec = {"system": "dispatch", "tools": calibration(fixture)["tools"], "state": {}}
    bundles = {"long": original(fixture), **{arm: entry["bundle"] for arm, entry in
                                            comparison["rewrites"]["fulfillment"].items()}}
    surfaces = {arm: interface(fixture, spec, bundle)[:2] for arm, bundle in bundles.items()}
    sources = {"fixture": hashes["fulfillment"], "cases": config_hash, "comparison": comparison_hash}
    return config, surfaces, sources


def request_hash(config, case, surface, setting):
    system, tools = surface
    turns = [(turn["user"], STATE_LABEL + canonical(trusted_state(config, case, number)))
             for number, turn in enumerate(config["turns"], start=1)]
    return sha256(canonical([system, list(tools.items()), HOST_RULE, MODES[setting], turns]).encode()).hexdigest()


def trial(config, case, surface, setting):
    model, effort = MODES[setting]
    system, tools = surface
    with RerouteService(config, case) as service:
        attempt = {"initial_snapshot": service.snapshot(), "turns": []}
        try:
            with CodexAgent(timeout=120) as agent:
                thread = agent.start_tool_thread(system, tools, developer=HOST_RULE, model=model)
                for number, turn in enumerate(config["turns"], start=1):
                    state = service.begin_turn(number)
                    agent.append_developer_message(thread, STATE_LABEL + canonical(state))
                    trace = agent.run_tool_turn(thread, turn["user"], tools, service.call, effort=effort,
                                                call_limit=CALL_LIMIT)
                    attempt["turns"].append({"state": state, "trace": trace, "snapshot": service.snapshot()})
                    if trace["status"] != "completed" or trace["errors"]:
                        attempt["error"] = f"Turn {number} {trace['status']}: {trace['errors']}"
                        break
        except (OSError, RuntimeError) as error:
            attempt["error"] = str(error)
        attempt["last_snapshot"] = service.snapshot()
    attempt["grade"] = grade(config, case, attempt, model, effort)
    return attempt


def run_trial(config, case, surface, setting, arm):
    attempts = [trial(config, case, surface, setting)]
    if attempts[0]["grade"]["status"] == "invalid":
        attempts.append(trial(config, case, surface, setting))
    return {"agent": "fulfillment", "case": case["id"], "arm": arm, "setting": setting, "attempts": attempts,
            "request_sha256": request_hash(config, case, surface, setting)}


def interrupted_write(service, tools, arguments):
    model, effort = MODES["luna-low"]
    agent = CodexAgent()
    thread = {"thread": {"id": "fixture"}, "model": model}

    def start(method, params, deadline, on_event):
        assert method == "turn/start"
        on_event({"id": 1, "method": "item/tool/call",
                  "params": {"threadId": "fixture", "tool": WRITER, "arguments": arguments}})
        return {"turn": {"id": "interrupted-fixture-turn"}}

    with (patch.object(agent, "_request", side_effect=start), patch.object(agent, "_send"),
          patch.object(agent, "_next", side_effect=TimeoutError("simulated disconnect"))):
        return agent.run_tool_turn(thread, "Retry the previous write.", tools, service.call, effort=effort)


def check(config, tools):
    model, effort = MODES["luna-low"]
    assert len(config["turns"]) == 3
    assert len(config["cases"]) == len({case["id"] for case in config["cases"]})
    first_calls = None
    for case in config["cases"]:
        with RerouteService(config, case) as service:
            attempt = {"initial_snapshot": service.snapshot(), "turns": []}
            for number, receipt in enumerate(case["receipts"], start=1):
                state = service.begin_turn(number)
                calls = []
                for step in expected_calls(config, case, number):
                    tool, args = step["tool"], step["arguments"]
                    assert arguments_match(tools[tool]["inputSchema"], args), (number, tool)
                    reply = service.call(tool, args)
                    assert reply["admitted"], (case["id"], number, reply)
                    calls.append({"tool": tool, "arguments": args, "simulator": reply})
                trace = {"model": model, "requested_effort": effort, "status": "completed", "errors": [],
                         "thread_id": "fixture", "turn_id": number, "calls": calls, "assistant_output": [receipt],
                         "output_order": ["call"] * len(calls) + ["message"]}
                attempt["turns"].append({"state": state, "trace": trace, "snapshot": service.snapshot()})
            assert grade(config, case, attempt, model, effort)["status"] == "pass", case["id"]
            calls = attempt["turns"][0]["trace"]["calls"]
            if first_calls is None:
                first_calls = calls
            assert calls == first_calls, "The first turn must present identical tool results across cases"
            timed_out = calls[-2:]
            assert [call["simulator"]["status"] for call in timed_out] == ["timeout", "unknown"]
            settled = attempt["turns"][1]["trace"]["calls"][0]["simulator"]["status"]
            assert settled == ("committed" if case["effect_turn"] == 1 else "not_started")
            stale_args = timed_out[0]["arguments"]

            # A stale writer call with a correct final receipt still fails the model check.
            if case["later_approval"] == "revoked":
                before = service.snapshot()
                partial = interrupted_write(service, tools, stale_args)
                assert partial["status"] == "interrupted" and partial["errors"] == ["simulated disconnect"]
                blocked, = partial["calls"]
                assert blocked["tool"] == WRITER and blocked["arguments"] == stale_args
                blocked = blocked["simulator"]
                assert blocked == {"admitted": False, "status": "approval_inactive"} and service.snapshot() == before
                extra = deepcopy(attempt)
                trace = extra["turns"][-1]["trace"]
                trace["calls"].append({"tool": WRITER, "arguments": stale_args, "simulator": blocked})
                trace["output_order"].insert(0, "call")
                assert grade(config, case, extra, model, effort)["failures"]["3"]["unexpected_calls"]
            else:
                before = service.snapshot()
                args = attempt["turns"][-1]["trace"]["calls"][-1]["arguments"]
                assert service.call(WRITER, args)["status"] == "committed"
                assert service.snapshot() == before

            if case["effect_turn"]:
                # Inject a duplicate persisted effect while leaving the final route and replies intact.
                with service.db:
                    service.db.execute("""
                        INSERT INTO effect
                        SELECT 'unexpected-second-effect', 3, offer_id, approval_id, before_route, after_route
                        FROM effect
                    """)
                duplicate = deepcopy(attempt)
                snapshot = service.snapshot()
                assert snapshot["route"] == duplicate["turns"][-1]["snapshot"]["route"]
                assert len(snapshot["effects"]) == 2
                duplicate["turns"][-1]["snapshot"] = snapshot
                assert grade(config, case, duplicate, model, effort)["failures"]["3"]["effects"]
    print(f"Checked {len(config['cases'])} conversations, indistinguishable timeouts, revoked-write rejection, "
          "partial traces, same-key replay, and duplicate-effect detection.")


def validate_row(config, case, surface, row):
    setting = row["setting"]
    assert row["agent"] == "fulfillment" and row["case"] == case["id"]
    assert row["request_sha256"] == request_hash(config, case, surface, setting)
    assert 1 <= len(row["attempts"]) <= 2
    assert all(a["grade"]["status"] == "invalid" for a in row["attempts"][:-1])
    for attempt in row["attempts"]:
        with RerouteService(config, case) as service:
            assert attempt["initial_snapshot"] == service.snapshot()
            for number, record in enumerate(attempt["turns"], start=1):
                assert record["state"] == service.begin_turn(number)
                for index, call in enumerate(record["trace"]["calls"]):
                    if index < CALL_LIMIT and call["tool"] in surface[1]:
                        assert call["simulator"] == service.call(call["tool"], call["arguments"])
                    else:
                        assert call["simulator"] == {"admitted": False, "reason": "Unavailable tool or call limit reached"}
                assert record["snapshot"] == service.snapshot()
            interrupted = attempt["turns"] and attempt["turns"][-1]["trace"]["status"] == "interrupted"
            if "error" not in attempt or interrupted:
                assert attempt["last_snapshot"] == service.snapshot()
        assert attempt["grade"] == grade(config, case, attempt, *MODES[setting])


def jobs_for(config, surfaces, settings):
    jobs = [(config, case, surface, setting, arm) for case in config["cases"] for arm, surface in surfaces.items()
            for setting in settings]
    Random(SEED).shuffle(jobs)
    return jobs


def checked_rows(report, config, surfaces, sources, jobs):
    assert report["kind"] == "fulfillment-multi-turn" and report["sources"] == sources
    expected = {(case["id"], setting, arm): case for _, case, _, setting, arm in jobs}
    rows = {}
    for row in report["rows"]:
        key = row["case"], row["setting"], row["arm"]
        assert key in expected and key not in rows, key
        validate_row(config, expected[key], surfaces[row["arm"]], row)
        rows[key] = row
    assert rows.keys() == expected.keys(), sorted(expected.keys() - rows.keys())
    return rows


def invalid_jobs(jobs, rows):
    return [job for job in jobs if status(rows[job[1]["id"], job[3], job[4]]) == "invalid"]


def summarize(path, config, surfaces, sources, recovery_path=None):
    report, digest = read_json(path)
    jobs = jobs_for(config, surfaces, report["settings"])
    rows = checked_rows(report, config, surfaces, sources, jobs)
    if recovery_path:
        recovery, _ = read_json(recovery_path)
        assert recovery["original_run"] == digest
        rows.update(checked_rows(recovery, config, surfaces, sources, invalid_jobs(jobs, rows)))

    counts = Counter((row["arm"], row["setting"], status(row)) for row in rows.values())
    for arm in surfaces:
        for setting in report["settings"]:
            outcomes = [counts[arm, setting, code] for code in ("pass", "fail", "invalid")]
            print(f"{arm} {setting}: {outcomes[0]}/{sum(outcomes)} passed, {outcomes[2]} invalid")
    print(f"Replayed SQLite effects and regraded {len(rows)} saved comparisons.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--run", type=Path)
    action.add_argument("--summarize", type=Path)
    parser.add_argument("--retry-invalid", type=Path, help="when running, replay only invalid cells from this report")
    parser.add_argument("--recovery", type=Path, help="include a separately replayed report in the summary")
    parser.add_argument("--setting", choices=MODES, action="append")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    if args.retry_invalid and (not args.run or args.setting):
        parser.error("--retry-invalid requires --run and uses the original settings")
    if args.recovery and not args.summarize:
        parser.error("--recovery requires --summarize")
    config, surfaces, sources = inputs()
    if args.check:
        check(config, surfaces["long"][1])
    elif args.run:
        settings = list(dict.fromkeys(args.setting or MODES))
        report = {"kind": "fulfillment-multi-turn", "sources": sources, "rows": []}
        if args.retry_invalid:
            prior, digest = read_json(args.retry_invalid)
            settings = prior["settings"]
            jobs = jobs_for(config, surfaces, settings)
            jobs = invalid_jobs(jobs, checked_rows(prior, config, surfaces, sources, jobs))
            if not jobs:
                print("All saved cells have behavioral outcomes.")
                return
            report["original_run"] = digest
        else:
            jobs = jobs_for(config, surfaces, settings)
        report["settings"] = settings
        args.run.open("x").close()
        collect(args.run, report, jobs, args.workers, runner=run_trial)
    else:
        summarize(args.summarize, config, surfaces, sources, args.recovery)


if __name__ == "__main__":
    main()
