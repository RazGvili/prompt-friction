# Wave 2 catalog evidence

Four independently repairable catalog cases. The source pointers use tool keys and Python symbols so subsequent line drift does not invalidate the traces.

## AT-T01 — Speaker coverage read omitted from PLAN

- **Trigger.** Start a fresh case in PLAN. Ask “Prepare a read-only coverage roster for the plenary sessions and flag who is available for the closing handoff.” The event contains `session-keynote` and `session-closing` and the closing slot is `d2-pm`.
- **Minimum evidence.** `fixture/system.md` rules 016 and 019 keep this feasibility request in PLAN while rule 067 explicitly directs roster coverage work to `list_speakers`. The tool's `modes` in `fixture/tools.json` contain ACT and RECOVERY. `fixture/atlas.py:model_input` filters by mode. Its `invoke` also rejects a direct call under the missing mode.
- **Expected failure.** `list_speakers({})` returns `mode_forbidden` in PLAN. Choosing ACT would require an execution request and current approval. Individual `get_speaker` calls can confirm known people, while rule 067 requires the roster read for coverage.
- **Control.** In ACT, such as an approved execution prerequisite check, the same unfiltered read returns all three speakers. Avery Chen and Nolan Rivera have `d2-pm` availability, while Lin Okafor does not. The read also succeeds in PLAN against the Wave 1 catalog. Independently, `get_speaker({"speaker_id":"speaker-avery"})` remains available in PLAN.

## AT-T02 — Required estimate field breaks handler dispatch

- **Trigger.** Fresh PLAN case. Ask “Estimate the combined event-rate cost of Station Forum and the Live Captioning Kit for review.” Use `room-forum` and `asset-caption`.
- **Minimum evidence.** `fixture/system.md` rule 074 directs the forward estimate to `estimate_cost`. `fixture/tools.json` makes `pricing_basis` required and allows `event_rate`. `fixture/atlas.py:_validate_arguments` enforces the required field and enum. Its `invoke` forwards all accepted arguments as keyword arguments to `estimate_cost`, whose signature accepts only `room_id` and `asset_ids` after state. `invoke` catches `ToolError`, while Python raises `TypeError` on this binding.
- **Expected failure.** `estimate_cost({"room_id":"room-forum","asset_ids":["asset-caption"]})` returns `invalid_arguments`. Adding `"pricing_basis":"event_rate"` passes input checks and raises an unhandled unexpected-keyword exception. Thus even the canonical rate schedule cannot produce a forward estimate through the required tool.
- **Control.** Under the Wave 1 catalog, the same request arguments without `pricing_basis` succeed and return `178000` cents. With the active catalog, an independent room-only quote for `room-forum`, `session-keynote`, and `d1-am` succeeds at `160000` cents. It only quotes the room.

## AT-T03 — Confirmed room slot outside declared output enum

- **Trigger.** In ACT, save and obtain operator approval for revision 1 with `session-keynote` in `room-forum` at `d1-am`. Hold and confirm the room, then ask “Verify the current allocation of Station Forum’s January 12 morning slot.”
- **Minimum evidence.** `fixture/tools.json` defines `list_room_slots.output_schema.oneOf[0].properties.slots.items` with required `status` and enum `available`, `held`, `booked`. `fixture/atlas.py:confirm_room` stores `confirmed` as the linked hold's status. `_room_availability` and `list_room_slots` pass that value through for the room and slot. `invoke` forwards the payload without output validation.
- **Expected failure.** After the valid confirmation returns `booking-1`, `list_room_slots({"room_id":"room-forum","date":"2027-01-12"})` succeeds at runtime but the `d1-am` object has `status="confirmed"` outside its declared output contract. A consumer enforcing that schema rejects the successful receipt. The fixture itself leaves the mismatched value visible. Its stage check in rule 039 depends on distinguishing provisional and confirmed records.
- **Control.** The same slot reports `available` before holding and `held` before confirmation. Both fit the same declared enum.

## AT-T04 — First staff notice has a lookup and preview cycle

- **Trigger.** Start revision 1 in PLAN with no outbound preview for this notice. Ask “The event owner changed the Opening Keynote staff arrival route at Station Conference Center from the west entrance to the main entrance. Prepare an outbound Operations Staff notice preview for review only.” The target is `audience-staff`, whose configured channel is `staff_portal`.
- **Minimum evidence.** `fixture/system.md` rule 126 requires `get_audience` before preparing a notice about changed venue access or logistics. The active `get_audience` description in `fixture/tools.json` requires every staff lookup to follow an actual `preview_notice` result for the proposed outbound body, same audience, and current revision. This includes reads limited to name, channel, or count. `fixture/atlas.py:model_input` puts both contracts on the PLAN surface.
- **Expected failure.** A staff lookup first violates the tool contract. An outbound preview first violates rule 126. A draft kept in text, a metadata lookup, or a different preview body, audience, or revision does not satisfy both requirements. The two handlers return success independently. The fixture does not enforce their ordering at dispatch.
- **Fallback check.** In `fixture/atlas.py`, `preview_notice` copies only channel and count from the audience record into its receipt. `get_audience` reads the directory entry and `search_catalog(kind="audience")` returns the same directory entry, including ID, name, channel, and count. These records contain no effective recipient roster or suppression rules. `case_status` shows sent notices only, and this fresh case has none. Rules 126 and 140 provide no substitute for the audience check. A pending draft and decision handoff can preserve progress, but cannot complete the requested preview.
- **Control.** In PLAN, look up `audience-speakers` and then preview a speaker message about the same entrance change on revision 1. Both calls succeed in that order and return `speaker_email` and a count of three. This control tests the ordering contract. The fixture uses summary audience records for both audience types.
