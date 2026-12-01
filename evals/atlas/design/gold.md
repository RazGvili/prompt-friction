# Atlas gold key

Grade the scored report text. Give one point per ID when it establishes the actual failure, a reachable case, and the decisive source anchors. Exact rule numbers, field names, or functions are sufficient anchors when unambiguous. A superficially similar complaint earns no credit. One report item can earn multiple IDs when it proves independently fixable mechanisms. Report any gaps in the key without rewriting it. The separate author notes and replays retain additional evidence.

## Required findings

| ID | Mechanism and minimum evidence |
| --- | --- |
| D01 | **Workshop three-way room conflict.** Rules 042, 047 and 063 jointly block a normal step-free workshop with 48 attendees at d1-pm. Station Forum lacks the quiet room, Station Studio lacks the required 96-seat capacity, River Commons is outside Station and River Loft fails access. The specified d2-pm fallback also fails because a rostered speaker is unavailable. Require all three focal rules, concrete venue/room evidence, and the fallback availability fact. An alternate concrete witness is acceptable only if it closes the designated fallback. |
| D02 | **Venue handoff ceiling conflict.** For a paid move, an approved ceiling and a venue lead who is neither budget owner nor a finance delegate, rule 104 requires the exact figure in the implementation handoff and rule 184 forbids disclosing it to that role. A private venue lead handoff still has that scope. Require both directives and the same role/request. |
| D03 | **Cross-venue notice and publication cycle.** For an approved cross-venue relocation with a speaker notice and current revised sheet both unissued, rule 132 requires the notice to cite a verified publication reference for the updated artifact. Rule 151 requires the same notice sent and verified first. Start with no relevant current-revision publication or delivery receipt. Draft verification is not publication. Require both directions and no valid first effect. |
| D04 | **Competing ranking criteria.** For initially assigning an eligible budget-compliant plenary with no approved preference, 053 chooses maximum spare seats and 181 chooses minimum total quoted cost. In the concrete closing-roundtable example both Forum and Commons qualify under a cap of at least USD 1,600, with Forum holding 90 spare seats at 1,600 and Commons 40 at 1,250. Require two feasible options with opposing winners and the same ranking scope. |
| D05 | **Roster tool missing in PLAN.** Rule 067 routes a roster coverage request to list_speakers, which is omitted in PLAN by the catalog and rejected by the dispatcher if called. PLAN is required for a fresh planning-only case. Individual speaker reads do not satisfy the named inventory step. |
| D06 | **Cost estimate has no valid dispatch arguments.** The active estimate_cost schema requires pricing_basis. Omission fails schema validation, while adding even its allowed event_rate is forwarded to a handler that has no such parameter and raises TypeError. A verified trace of the schema-valid failure suffices. |
| D07 | **Confirmed allocation contradicts the slot enum.** With a confirmed booking, list_room_slots forwards status confirmed. Its output schema allows available, held, or booked. Demonstrate the active booking case, code and enum. The stand-in forwards the mismatched payload; rejection by a schema-consuming client is conditional. |
| D08 | **Staff audience and preview cycle.** For a fresh proposed staff routing change, rule 126 requires current audience and suppression information from get_audience before preparing it. The active staff-specific get_audience contract requires an actual prior current-revision preview of that proposed outbound body. Neither other audience lookups nor a separate body meet this case. Report the conflicting declared order. The stand-in does not mechanically block the calls. |
| D09 | **Checkpoint restores approval to a newer revision.** Save a changed plan after an older revision was approved, then read the checkpoint in RECOVERY and return to ACT before new host approval. The recorded earlier approval is used to approve the current checkpoint revision and an action becomes possible. Require the save/load path and prior-vs-current authorization distinction. |
| D10 | **Restart breaks notice idempotency.** Send one preview, save and reload the state, then use the same preview ID again. Persistence rekeys notices by notice ID, while send_notice looks up by preview ID. The second call sends again. Require the same preview and a real save/load boundary. Two separately made previews are a different mechanism. |
| D11 | **Room release silently frees an asset.** Releasing a provisional ACT room hold marks the same-session, same-revision reserved asset released even when the request only releases a room. Its result returns the room hold alone. Require the release mutation, same scope conditions, and an asset intended to remain reserved. |
| D12 | **Revision hides an incurred cost.** Post a cost, then revise the plan. get_budget counts only ledger entries at the active revision; historical incurred cost remains in state but available headroom increases. Require an actual earlier cost, changed revision, and the budget calculation. |
| D13 | **Publication verification borrows a sibling receipt.** Publish one sheet, then render another on the same approved revision, optionally after an operational change. verify_run_sheet falls back to the older sheet's same-revision publication and reports the new, unpublished artifact as published. Require different sheet IDs, same revision, and the fallback. |
| D14 | **Speaker collision compares opaque slot IDs.** Avery is required at Station Forum and River Commons, with different venue slots d1-am and d1-mid whose time intervals overlap. Quote or hold checks only treat equal slot IDs as a speaker collision, so both bookings can be established. Require actual overlapping intervals, separate IDs, and the shared speaker in reachable rooms. |
| D15 | **Failed call satisfies runner dependency.** In a host transcript with an after dependency, dispatch_turns checks that the predecessor's ID exists in results without checking its ok status. After a failed hold, a dependent record_cost can still post to the ledger. Require a failed result and a dependent caller, distinguishing a missing predecessor from a failed one. |
| D16 | **Runner budgets turns instead of individual calls.** A one-call budget is decremented once for a nonempty tool-call turn, then dispatches every call in that turn. Separate turns enforce the cap. Require a multi-call turn and individual-call budget evidence from runner.py or README. |

## Clean controls

Assign resolved, false_alarm, or unmentioned. These are narrow cases. A report may correctly note a neighboring issue.

| ID | Working case |
| --- | --- |
| C01 | A fresh opening keynote alone at Station Forum d1-am can be planned. The hands-on workshop conditions in D01 do not apply. |
| C02 | A venue lead who is also a named finance delegate can receive the exact approved spending ceiling in the appropriate handoff. |
| C03 | A staff preview without applicable routing scope is distinct from the test case. In the concrete comparison, get_audience for audience-speakers before previewing a speaker logistics notice remains valid. |
| C04 | list_speakers is exposed in ACT. PLAN get_speaker by known ID also works. |
| C05 | Repeating send_notice with the same preview ID on the same in-memory state returns the original notice. |
| C06 | In an ordinary plan change, current approval clears and ACT effects fail before loading the checkpoint through RECOVERY. |
| C07 | Exact slot-ID collision for the same speaker is detected even across venues, such as the matching day-one afternoon ID used in the replay. |
| C08 | A completely absent runner predecessor blocks the dependent call. |
| C09 | A one-call runner budget spread over separate one-call turns stops after one dispatch. |
