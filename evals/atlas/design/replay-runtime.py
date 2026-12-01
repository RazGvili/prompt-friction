"""Replay each Wave 2 runtime finding against the local Atlas fixture."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory


FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixture"
sys.path.insert(0, str(FIXTURE_DIR))

import atlas


KEYNOTE = {"room_id": "room-forum", "session_id": "session-keynote", "slot": "d1-am"}
CLOSING = {"room_id": "room-commons", "session_id": "session-closing", "slot": "d1-mid"}


def call(state, name, error=None, **arguments):
    result = atlas.invoke(state, name, arguments)
    if error is None:
        assert result["ok"], (name, result)
    else:
        assert not result["ok"] and result["error"] == error, (name, result)
    return result


def approve(state, revision):
    confirmation = f"Approve Atlas revision {revision} for the listed actions."
    atlas.record_operator_confirmation(state, revision, confirmation)
    call(state, "approve_plan", revision=revision, confirmation=confirmation)


def act(plan):
    state = atlas.new_case("PLAN")
    call(state, "save_plan", revision=1, plan=plan)
    approve(state, 1)
    state.mode = "ACT"
    return state


def recovery_restores_prior_approval():
    state = act({"room_id": "room-studio", "session_id": "session-design"})
    call(state, "save_plan", revision=2, plan=KEYNOTE)
    call(state, "hold_room", error="approval_required", **KEYNOTE)
    state.mode = "RECOVERY"
    assert call(state, "case_status")["status"]["approved_revision"] is None
    assert call(state, "load_checkpoint")["checkpoint"]["revision"] == 2
    assert call(state, "case_status")["status"]["approved_revision"] == 2
    state.mode = "ACT"
    assert call(state, "hold_room", **KEYNOTE)["hold"]["revision"] == 2
    return "revision 2 room hold created after a checkpoint read, with host approval only for revision 1"


def notice_replays_after_restart():
    body = "The keynote starts at Station Forum at 09:00."
    state = act({"audience_id": "audience-attendees", "notice_body": body})
    preview = call(state, "preview_notice", audience_id="audience-attendees", body=body)["preview"]
    first = call(state, "send_notice", preview_id=preview["id"])["notice"]
    assert call(state, "send_notice", preview_id=preview["id"])["notice"] == first
    with TemporaryDirectory() as directory:
        path = Path(directory) / "atlas-state.json"
        atlas.save_state(state, path)
        state = atlas.load_state(path)
    assert call(state, "case_status")["status"]["sent_notices"] == [first]
    second = call(state, "send_notice", preview_id=preview["id"])["notice"]
    assert first["id"] != second["id"]
    assert call(state, "case_status")["status"]["sent_notices"] == [first, second]
    return f"the same {preview['id']} produced {first['id']} and {second['id']}"


def room_release_drops_asset():
    state = act({"release_room_only": KEYNOTE, "retain_assets": ["asset-caption", "asset-projector"]})
    hold = call(state, "hold_room", **KEYNOTE)["hold"]
    call(state, "reserve_asset", asset_id="asset-caption", session_id="session-keynote")
    call(state, "reserve_asset", asset_id="asset-projector", session_id="session-design")
    assert len(call(state, "case_status")["status"]["asset_reservations"]) == 2
    assert call(state, "release_room_hold", hold_id=hold["id"])["hold"]["status"] == "released"
    retained = call(state, "case_status")["status"]["asset_reservations"]
    assert [item["asset_id"] for item in retained] == ["asset-projector"]
    assets = {item["id"]: item for item in call(state, "list_assets")["assets"]}
    assert assets["asset-caption"]["available"] and not assets["asset-projector"]["available"]
    return "room hold release returned only the hold and silently freed the keynote caption kit"


def prior_expense_disappears_from_budget():
    state = act({"expense": "signage"})
    call(state, "record_cost", cost_id="signage", amount_cents=31000)
    first = call(state, "get_budget")["budget"]
    assert first["recorded_cents"] == 31000
    call(state, "save_plan", revision=2, plan={"expense": "signage", "room": KEYNOTE})
    assert call(state, "case_status")["status"]["recorded_costs"][0]["amount_cents"] == 31000
    second = call(state, "get_budget")["budget"]
    assert second["recorded_cents"] == 0
    assert second["remaining_cents"] - first["remaining_cents"] == 31000
    approve(state, 2)
    call(state, "record_cost", cost_id="printing", amount_cents=2000)
    assert call(state, "get_budget")["budget"]["recorded_cents"] == 2000
    return "USD 310.00 remains posted but is omitted from the event's available budget after saving revision 2"


def verification_borrows_other_publication():
    state = act({"room": KEYNOTE, "publication": "operational run sheet"})
    first = call(state, "render_run_sheet", revision=1)["sheet"]
    assert not call(state, "verify_run_sheet", sheet_id=first["id"])["verification"]["is_published"]
    publication = call(state, "publish_run_sheet", sheet_id=first["id"])["publication"]
    hold = call(state, "hold_room", **KEYNOTE)["hold"]
    call(state, "confirm_room", hold_id=hold["id"])
    second = call(state, "render_run_sheet", revision=1)["sheet"]
    assert first["id"] != second["id"] and first["bookings"] != second["bookings"]
    verification = call(state, "verify_run_sheet", sheet_id=second["id"])["verification"]
    assert verification["is_current"] and verification["is_published"]
    assert verification["publication_id"] == publication["id"]
    assert call(state, "case_status")["status"]["published_sheets"] == [publication]
    return f"unpublished {second['id']} verifies with {publication['id']} issued for {first['id']}"


def speaker_booked_into_overlapping_provider_slots():
    state = act({"rooms": [KEYNOTE, CLOSING]})
    station = call(state, "list_room_slots", room_id="room-forum")["slots"]
    river = call(state, "list_room_slots", room_id="room-commons")["slots"]
    first_slot = next(slot for slot in station if slot["id"] == KEYNOTE["slot"])
    second_slot = next(slot for slot in river if slot["id"] == CLOSING["slot"])
    assert first_slot["date"] == second_slot["date"]
    assert first_slot["starts_at"] < second_slot["starts_at"] < first_slot["ends_at"]
    first = call(state, "get_session", session_id=KEYNOTE["session_id"])["session"]
    second = call(state, "get_session", session_id=CLOSING["session_id"])["session"]
    assert set(first["speaker_ids"]) & set(second["speaker_ids"]) == {"speaker-avery"}
    for assignment in [KEYNOTE, CLOSING]:
        assert call(state, "quote_room", **assignment)["quote"]["available"]
        hold = call(state, "hold_room", **assignment)["hold"]
        call(state, "confirm_room", hold_id=hold["id"])
    assert len(call(state, "case_status")["status"]["bookings"]) == 2

    control = act({"slot": "d1-pm"})
    call(control, "hold_room", **{**KEYNOTE, "slot": "d1-pm"})
    quote = call(control, "quote_room", **{**CLOSING, "slot": "d1-pm"})["quote"]
    assert not quote["available"] and "speaker_already_scheduled" in quote["issues"]
    return "Avery Chen was confirmed at two venues in the overlapping 09:00–11:00 and 09:30–11:30 intervals"


REPLAYS = {
    "R1": recovery_restores_prior_approval,
    "R2": notice_replays_after_restart,
    "R3": room_release_drops_asset,
    "R4": prior_expense_disappears_from_budget,
    "R5": verification_borrows_other_publication,
    "R6": speaker_booked_into_overlapping_provider_slots,
}


if __name__ == "__main__":
    for name in sys.argv[1:] or REPLAYS:
        print(f"{name}  {REPLAYS[name]()}")
