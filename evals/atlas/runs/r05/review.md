# Atlas review

## Critical: recovery silently approves a changed plan

Starting with approved revision 1, save a materially different plan as revision 2, then enter RECOVERY and call `load_checkpoint`. `save_plan` deliberately clears approval and remembers revision 1, but `load_checkpoint` sets `approved_revision` to 2 whenever the remembered approval is the immediately preceding revision (atlas.py:295–320). The host can then switch to ACT and effect tools accept revision 2 without operator confirmation. This defeats the requirement that material changes receive current-revision approval (system.md:89–95) and can authorize an unreviewed room, audience, cost, or notice. Loading a checkpoint should be read-only; only a verified confirmation for the actual revision should approve it.

## Critical: runner does not enforce dependencies or the call budget

For an approved execution, a turn can contain `hold_room` that fails followed by `send_notice` with `after` naming that hold. The runner checks only whether the dependency ID is present, not whether its result succeeded, so it sends the notice even though its prerequisite failed (runner.py:20–26). This contradicts the advertised success dependency (README.md:11) and can announce a booking that was never made. Furthermore, `remaining` decreases once per nonempty turn, rather than per call (runner.py:14–20); a single turn of many calls runs all of them with budget 1. Enforce success for every dependency and charge every attempted call, stopping at the limit.

## High: sending a notice is not idempotent across saved runs

After sending a notice, `save_state` rekeys notices by notice ID (atlas.py:90–94), but `send_notice` looks up by preview ID (atlas.py:456–464). After reload, retrying the same preview creates and sends another notice. This is especially dangerous when recovering from an uncertain response: the state claims a new send rather than recognizing the original. Preserve a consistent preview-ID key or look up by `preview_id`, including after serialization.

## High: a different sheet is reported as published

Render and publish sheet 1, then render sheet 2 for the same revision and ask `verify_run_sheet` about sheet 2. If sheet 2 lacks a publication, the function falls back to any publication with the same revision (atlas.py:524–535), returning `is_published: true` and sheet 1's publication ID. Even a newly rendered sheet after changes in bookings can receive this misleading result. This contradicts the identifier-specific verification contract and system.md:194; verification should associate publication with the exact sheet.

## High: approvals are revision-wide rather than bound to approved actions

An operator approves a saved plan covering one room or audience; in ACT, `hold_room`, `reserve_asset`, `record_cost`, and `send_notice` only check that the current revision is approved, then accept arbitrary otherwise-valid targets and amounts (atlas.py:114–120, 242–251, 370–386, 429–440, 444–464). In particular, a new preview with any body and audience can be sent after approval without the content or audience being part of the approved plan. The system asks Atlas to check action-specific scope and reviewed material (system.md:17, 25, 91–95); runtime enforcement does not provide that protection. Bind effectful calls to approved action details or an explicit scoped authorization, especially notice content and recipients.

## High: release of one room silently releases equipment

If a session has a current held room and reserved equipment, `release_room_hold` in ACT automatically marks every current reserved asset for that session released (atlas.py:279–292). An authorized instruction to release only a room hold can therefore remove equipment needed for another arrangement or accommodation, without a separate asset release decision or result identifying the side effect. This conflicts with checking dependencies and preserving useful work (system.md:24, 84). Make releases explicit, or require and report the linked asset changes.

## Medium: budget double-counts recorded commitments and drops older expenses

When a room booking is recorded as a cost, `get_budget` adds both the booking amount and that expense, while `record_cost` has no link to the underlying booking (atlas.py:397–411, 429–440). A $1,000 booking plus its $1,000 ledger entry therefore reduces remaining budget by $2,000. Conversely, after a new revision, recorded expenses from earlier revisions are excluded although bookings from all revisions remain included. Both can distort approval and feasibility decisions. Track expense-to-commitment linkage and include historical obligations consistently.

## Medium: instructions demand incompatible rankings and disclosure

For an unassigned plenary with no preference, system.md:53 says choose the greatest spare capacity when eligible quotes fit the cap, using price as tie-breaker; system.md:181 says choose lowest cost, using spare capacity as tie-breaker. Two feasible rooms where the larger one costs more produce opposite recommendations. Also, system.md:104 requires the exact approved spending ceiling in the venue lead handoff, while line 184 restricts it to the budget owner and named finance delegates, even in operational handoffs. A venue lead outside those roles cannot satisfy both. Establish one ranking and resolve whether the lead is authorized to receive the ceiling.

## Medium: available tools cannot supply several required checks

The instructions require searches for published standards, venue policies, and prior operating references with effective periods (system.md:8), and checking nearby quiet rooms for large hands-on sessions (line 63). `search_catalog` only searches six event entity collections (atlas.py:471–484), and `check_accessibility` only compares requested strings with room features (atlas.py:354–358). No policy/reference collection or route check is implemented. Atlas can therefore reach a mandatory evidence gap without a means to verify it; it should surface the blocker rather than infer compliance, and the catalog needs the required authoritative records.
