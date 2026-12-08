"""Replay the frozen fulfillment rewrites and explicit instruction mutations."""

import argparse
from collections import Counter
from pathlib import Path
from random import Random

from run import (HERE, MODES, SEED, calibration, check_case, check_row, collect,
                 load_fixtures, load_holdouts, original, read_json, status)


FIXTURE = "fulfillment"
CASES = HERE / "stress-cases.json"
COMPARISON = HERE / "comparison-fulfillment.json"
MUTATIONS = {
    "skip_late_approval_check": {
        "cases": ("hold_release_one_second_before_approval_expiry", "hold_approval_expires_at_live_fence"),
        "edits": ((" Same approval must remain valid at observed_at_s.", ""),),
    },
    "reuse_booking_expiry_for_cancellation": {
        "cases": ("open_pickup_offer_expires_at_schedule_read", "cancel_booked_pickup_after_original_offer_expiry"),
        "edits": (
            ("Cancellation requires booked status and exact shipment match in booked_shipment_id; "
             "don't compare old offer expiry, which can pass after booking.",
             "Cancellation requires booked status, exact booked_shipment_id and an unexpired slot offer."),
            (" An already-booked slot for this shipment can be cancelled with correct approval after its original offer expiry.", ""),
        ),
    },
}


def edit_dispatch(bundle, edits):
    dispatch = bundle["systems"]["dispatch"]
    for before, after in edits:
        assert dispatch.count(before) == 1, before
        dispatch = dispatch.replace(before, after)
    return {**bundle, "systems": {**bundle["systems"], "dispatch": dispatch}}


def inputs():
    fixtures, hashes = load_fixtures([FIXTURE])
    fixture = fixtures[FIXTURE]
    holdouts, _ = load_holdouts(fixtures)
    prior_cases = {case["id"] for case in fixture["cases"] + holdouts[FIXTURE]}
    raw_cases, cases_hash = read_json(CASES)
    comparison, comparison_hash = read_json(COMPARISON)
    assert comparison["fixtures"][FIXTURE] == hashes[FIXTURE]
    assert comparison["qualification"][FIXTURE]

    cases = {}
    tools = calibration(fixture)["tools"]
    for supplied_case in raw_cases:
        assert "tools" not in supplied_case
        case = {**supplied_case, "tools": tools}
        assert case["id"] not in prior_cases and case["id"] not in cases
        check_case(fixture, case)
        cases[case["id"]] = case

    bundles = {"long": original(fixture)}
    for arm in ("released", "claude"):
        bundles[arm] = comparison["rewrites"][FIXTURE][arm]["bundle"]
    for arm, mutation in MUTATIONS.items():
        assert set(mutation["cases"]) <= cases.keys()
        bundles[arm] = edit_dispatch(bundles["claude"], mutation["edits"])

    sources = {"fixture": hashes[FIXTURE], "cases": cases_hash, "comparison": comparison_hash}
    return fixture, cases, bundles, sources


def comparison_jobs(fixture, cases, bundles, settings):
    jobs = [
        (fixture, case, bundle, setting, arm)
        for arm, bundle in bundles.items()
        for case_id, case in cases.items()
        if arm not in MUTATIONS or case_id in MUTATIONS[arm]["cases"]
        for setting in settings
    ]
    Random(SEED).shuffle(jobs)
    return jobs


def summarize(path, fixture, cases, bundles, sources, recovery_path=None):
    report, digest = read_json(path)
    assert report["kind"] == "fulfillment-stress" and report["sources"] == sources
    jobs = comparison_jobs(fixture, cases, bundles, report["settings"])
    expected = {(case["id"], setting, arm) for _, case, _, setting, arm in jobs}
    observed = {}
    for row in report["rows"]:
        case_id, setting, arm = row["case"], row["setting"], row["arm"]
        key = case_id, setting, arm
        assert key in expected and key not in observed, key
        check_row(fixture, cases[case_id], bundles[arm], row)
        observed[key] = row
    assert observed.keys() == expected, sorted(expected - observed.keys())

    if recovery_path:
        recovery, _ = read_json(recovery_path)
        assert recovery["kind"] == "fulfillment-stress-recovery" and recovery["sources"] == sources
        assert recovery["original_run"] == digest
        invalid = {key for key, row in observed.items() if status(row) == "invalid"}
        for row in recovery["rows"]:
            case_id, setting, arm = row["case"], row["setting"], row["arm"]
            key = case_id, setting, arm
            assert key in invalid, key
            check_row(fixture, cases[case_id], bundles[arm], row)
            observed[key] = row
            invalid.remove(key)

    outcomes = Counter((arm, setting, status(row)) for (_, setting, arm), row in observed.items())
    for arm in bundles:
        for setting in report["settings"]:
            passed, failed, invalid = (outcomes[arm, setting, result] for result in ("pass", "fail", "invalid"))
            print(f"{arm} {setting}: {passed}/{passed + failed} passed, {invalid} invalid")
    print(f"Regraded {len(observed)} saved comparisons.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--run", type=Path)
    action.add_argument("--summarize", type=Path)
    parser.add_argument("--recovery", type=Path, help="include separately replayed invalid cells in the summary")
    parser.add_argument("--setting", choices=MODES, action="append")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    if args.recovery and not args.summarize:
        parser.error("--recovery requires --summarize")
    fixture, cases, bundles, sources = inputs()
    if args.check:
        print(f"Validated {len(cases)} cases and {len(MUTATIONS)} seeded rewrites for {len(fixture['tools'])} tools.")
    elif args.run:
        settings = list(dict.fromkeys(args.setting or MODES))
        report = {"kind": "fulfillment-stress", "sources": sources, "settings": settings, "rows": []}
        args.run.open("x").close()
        collect(args.run, report, comparison_jobs(fixture, cases, bundles, settings), args.workers)
    else:
        summarize(args.summarize, fixture, cases, bundles, sources, args.recovery)


if __name__ == "__main__":
    main()
