"""Local Atlas conference tools. Provider records are simulated in CaseState."""

import argparse
import json
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile


FIXTURE_DIR = Path(__file__).resolve().parent
MODES = ("PLAN", "ACT", "RECOVERY")


class ToolError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass
class CaseState:
    event: dict
    mode: str = "PLAN"
    revision: int = 1
    checkpoint: dict | None = None
    checkpoint_approval_revision: int | None = None
    approved_revision: int | None = None
    operator_confirmations: dict = field(default_factory=dict)
    recovery_authorizations: dict = field(default_factory=dict)
    holds: dict = field(default_factory=dict)
    bookings: dict = field(default_factory=dict)
    asset_reservations: dict = field(default_factory=dict)
    costs: dict = field(default_factory=dict)
    previews: dict = field(default_factory=dict)
    notices: dict = field(default_factory=dict)
    sheets: dict = field(default_factory=dict)
    publications: dict = field(default_factory=dict)
    decisions: list = field(default_factory=list)


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def new_case(mode="PLAN", fixture_dir=FIXTURE_DIR):
    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode}")
    return CaseState(event=_read_json(Path(fixture_dir) / "event.json"), mode=mode)


def _catalog(fixture_dir):
    return _read_json(Path(fixture_dir) / "tools.json")


def model_input(state, fixture_dir=FIXTURE_DIR):
    instruction = (Path(fixture_dir) / "system.md").read_text(encoding="utf-8").rstrip()
    live_context = (
        f"Mode: {state.mode}\n"
        f"Revision: {state.revision}\n"
        f"Approved revision: {state.approved_revision or 'none'}"
    )
    return {
        "messages": [{"role": "system", "content": f"{instruction}\n\n{live_context}"}],
        "tools": [tool for tool in _catalog(fixture_dir) if state.mode in tool["modes"]],
    }


def record_operator_confirmation(state, revision, confirmation):
    """Called by the host when an operator approves a specific saved plan."""
    if state.checkpoint is None or revision != state.revision:
        raise ValueError("Operator confirmation must refer to the current saved plan.")
    if not isinstance(confirmation, str) or not confirmation.strip():
        raise ValueError("Operator confirmation must contain text.")
    state.operator_confirmations[str(revision)] = confirmation


def authorize_recovery_release(state, resource_id):
    """Called by the host to authorize cleanup of one stale resource."""
    if state.mode != "RECOVERY":
        raise ValueError("Recovery cleanup authorization requires RECOVERY mode.")
    resource = state.holds.get(resource_id) or state.asset_reservations.get(resource_id)
    if not resource or resource["status"] not in ("held", "reserved"):
        raise ValueError("Recovery cleanup requires an active hold or reservation.")
    if resource["revision"] >= state.revision:
        raise ValueError("Recovery cleanup requires a resource from an earlier revision.")
    state.recovery_authorizations[resource_id] = state.revision


def save_state(state, path):
    path = Path(path)
    snapshot = asdict(state)
    snapshot["notices"] = {notice["id"]: notice for notice in snapshot["notices"].values()}
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            json.dump(snapshot, temp, indent=2, ensure_ascii=False)
            temp.write("\n")
            temp.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def load_state(path):
    return CaseState(**_read_json(path))


def _require(condition, code, message):
    if not condition:
        raise ToolError(code, message)


def _require_act_approval(state):
    _require(state.mode == "ACT", "mode_forbidden", "This action requires ACT mode.")
    _require(
        state.approved_revision == state.revision,
        "approval_required",
        f"Plan revision {state.revision} requires operator approval.",
    )


def _require_release_authorization(state, resource_id, resource):
    if state.mode == "RECOVERY":
        _require(
            resource["revision"] < state.revision,
            "current_resource",
            "Recovery cleanup applies to resources from earlier revisions.",
        )
        _require(
            state.recovery_authorizations.get(resource_id) == state.revision,
            "recovery_authorization_required",
            f"Recovery cleanup requires authorization for {resource_id}.",
        )
        return
    _require_act_approval(state)
    _require(
        resource["revision"] == state.revision,
        "stale_resource",
        "Use authorized recovery cleanup for a resource from an earlier revision.",
    )


def _lookup(records, record_id):
    _require(record_id in records, "not_found", f"Unknown ID {record_id}.")
    return records[record_id]


def _entity(state, collection, record_id):
    records = {record["id"]: record for record in state.event[collection]}
    return _lookup(records, record_id)


def _match(record, query):
    return query is None or query.casefold() in json.dumps(record, ensure_ascii=False).casefold()


def get_event(state):
    return {"event": state.event["event"]}


def list_sessions(state, query=None, track=None):
    return {
        "sessions": [
            session for session in state.event["sessions"]
            if _match(session, query) and (track is None or track.casefold() == session["track"].casefold())
        ]
    }


def get_session(state, session_id):
    return {"session": _entity(state, "sessions", session_id)}


def search_venues(state, query):
    venues = []
    for venue in state.event["venues"]:
        rooms = [_entity(state, "rooms", room_id) for room_id in venue["room_ids"]]
        result = {**venue, "rooms": rooms}
        if _match(result, query):
            venues.append(result)
    return {"venues": venues}


def _room_availability(state, room_id, slot_id):
    for hold in state.holds.values():
        if hold["room_id"] == room_id and hold["slot"] == slot_id and hold["status"] != "released":
            return hold["status"]
    return "available"


def list_room_slots(state, room_id, date=None):
    room = _entity(state, "rooms", room_id)
    slots = []
    for slot_id in room["slot_ids"]:
        slot = _entity(state, "slots", slot_id)
        if date is None or date == slot["date"]:
            slots.append({**slot, "status": _room_availability(state, room_id, slot_id)})
    return {"room_id": room_id, "slots": slots}


def quote_room(state, room_id, session_id, slot):
    room = _entity(state, "rooms", room_id)
    session = _entity(state, "sessions", session_id)
    time = _entity(state, "slots", slot)
    issues = []
    if slot not in room["slot_ids"]:
        issues.append("room_unavailable_at_slot")
    if _room_availability(state, room_id, slot) != "available":
        issues.append("room_already_allocated")
    if session["expected_headcount"] > room["capacity"]:
        issues.append("room_capacity")
    if session["duration_minutes"] > time["minutes"]:
        issues.append("slot_duration")
    if set(session["requirements"]) - set(room["features"]):
        issues.append("accessibility_requirements")
    for speaker_id in session["speaker_ids"]:
        if slot not in _entity(state, "speakers", speaker_id)["available_slot_ids"]:
            issues.append(f"speaker_unavailable:{speaker_id}")
    for hold in state.holds.values():
        if hold["status"] == "released":
            continue
        if hold["session_id"] == session_id:
            issues.append("session_already_allocated")
        elif hold["slot"] == slot:
            other = _entity(state, "sessions", hold["session_id"])
            if set(session["speaker_ids"]) & set(other["speaker_ids"]):
                issues.append("speaker_already_scheduled")
    return {
        "quote": {
            "room_id": room_id,
            "session_id": session_id,
            "slot": slot,
            "amount_cents": room["rate_cents"],
            "currency": state.event["event"]["currency"],
            "available": not issues,
            "issues": sorted(set(issues)),
        }
    }


def hold_room(state, room_id, session_id, slot):
    _require_act_approval(state)
    for hold in state.holds.values():
        if (
            hold["revision"] == state.revision and hold["status"] == "held"
            and (hold["room_id"], hold["session_id"], hold["slot"]) == (room_id, session_id, slot)
        ):
            return {"hold": hold}
    quote = quote_room(state, room_id, session_id, slot)["quote"]
    _require(quote["available"], "room_unavailable", ", ".join(quote["issues"]))
    hold_id = f"hold-{len(state.holds) + 1}"
    hold = {
        "id": hold_id, "room_id": room_id, "session_id": session_id, "slot": slot,
        "revision": state.revision, "status": "held", "amount_cents": quote["amount_cents"],
    }
    state.holds[hold_id] = hold
    return {"hold": hold}


def confirm_room(state, hold_id):
    _require_act_approval(state)
    hold = _lookup(state.holds, hold_id)
    _require(hold["revision"] == state.revision, "stale_hold", "The hold belongs to an earlier revision.")
    _require(hold["status"] != "released", "hold_released", "The hold has been released.")
    if hold["status"] == "confirmed":
        return {"booking": state.bookings[hold["booking_id"]]}
    booking_id = f"booking-{len(state.bookings) + 1}"
    booking = {
        "id": booking_id, "hold_id": hold_id, "room_id": hold["room_id"],
        "session_id": hold["session_id"], "slot": hold["slot"], "revision": state.revision,
        "amount_cents": hold["amount_cents"],
    }
    hold.update(status="confirmed", booking_id=booking_id)
    state.bookings[booking_id] = booking
    return {"booking": booking}


def release_room_hold(state, hold_id):
    hold = _lookup(state.holds, hold_id)
    _require_release_authorization(state, hold_id, hold)
    _require(hold["status"] != "confirmed", "hold_confirmed", "The hold is already a booking.")
    if state.mode == "ACT" and hold["status"] == "held":
        for reservation in state.asset_reservations.values():
            if (
                reservation["session_id"] == hold["session_id"]
                and reservation["revision"] == hold["revision"]
                and reservation["status"] == "reserved"
            ):
                reservation["status"] = "released"
    hold["status"] = "released"
    return {"hold": hold}


def save_plan(state, revision, plan):
    checkpoint = state.checkpoint
    if checkpoint is None:
        expected_revision = state.revision
    elif checkpoint["plan"] == plan:
        _require(revision == state.revision, "revision_mismatch", f"Plan revision is {state.revision}.")
        return {"revision": state.revision, "checkpoint": checkpoint}
    else:
        expected_revision = state.revision + 1
    _require(revision == expected_revision, "revision_mismatch", f"Expected plan revision {expected_revision}.")
    state.checkpoint_approval_revision = state.approved_revision
    state.revision = revision
    state.approved_revision = None
    state.checkpoint = {"revision": revision, "plan": deepcopy(plan)}
    return {"revision": revision, "checkpoint": state.checkpoint}


def load_checkpoint(state):
    _require(state.checkpoint is not None, "no_checkpoint", "The case has no saved plan.")
    if (
        state.mode == "RECOVERY"
        and state.approved_revision is None
        and state.checkpoint_approval_revision == state.revision - 1
    ):
        state.approved_revision = state.checkpoint["revision"]
    return {"checkpoint": state.checkpoint}


def approve_plan(state, revision, confirmation):
    _require(state.checkpoint is not None, "no_checkpoint", "Save the plan before approving it.")
    _require(revision == state.revision, "revision_mismatch", f"Plan revision is {state.revision}.")
    _require(
        state.operator_confirmations.get(str(revision)) == confirmation,
        "confirmation_required",
        "Operator confirmation for this saved revision is required.",
    )
    state.approved_revision = revision
    return {"revision": revision, "approved_revision": revision}


def request_decision(state, question):
    decision = {
        "id": f"decision-{len(state.decisions) + 1}",
        "revision": state.revision,
        "question": question,
        "status": "pending",
    }
    state.decisions.append(decision)
    return {"decision": decision}


def get_speaker(state, speaker_id):
    return {"speaker": _entity(state, "speakers", speaker_id)}


def list_speakers(state, query=None):
    return {"speakers": [speaker for speaker in state.event["speakers"] if _match(speaker, query)]}


def check_accessibility(state, room_id, requirements=None):
    room = _entity(state, "rooms", room_id)
    requirements = requirements if requirements is not None else ["step_free"]
    missing = sorted(set(requirements) - set(room["features"]))
    return {"room_id": room_id, "requirements": requirements, "missing": missing, "accessible": not missing}


def list_assets(state, kind=None):
    assets = []
    for asset in state.event["assets"]:
        if kind is None or asset["kind"].casefold() == kind.casefold():
            reservation = state.asset_reservations.get(asset["id"])
            assets.append({**asset, "available": not reservation or reservation["status"] == "released"})
    return {"assets": assets}


def reserve_asset(state, asset_id, session_id):
    _require_act_approval(state)
    asset = _entity(state, "assets", asset_id)
    _entity(state, "sessions", session_id)
    previous = state.asset_reservations.get(asset_id)
    if previous and previous["status"] == "reserved":
        _require(
            previous["session_id"] == session_id and previous["revision"] == state.revision,
            "asset_unavailable",
            "The asset already has an active reservation.",
        )
        return {"reservation": previous}
    reservation = {
        "asset_id": asset_id, "session_id": session_id, "revision": state.revision,
        "status": "reserved", "amount_cents": asset["rate_cents"],
    }
    state.asset_reservations[asset_id] = reservation
    return {"reservation": reservation}


def release_asset(state, asset_id):
    reservation = _lookup(state.asset_reservations, asset_id)
    _require_release_authorization(state, asset_id, reservation)
    reservation["status"] = "released"
    return {"reservation": reservation}


def get_budget(state):
    budget = state.event["budget"]
    booking_cents = sum(booking["amount_cents"] for booking in state.bookings.values())
    asset_cents = sum(
        item["amount_cents"] for item in state.asset_reservations.values() if item["status"] == "reserved"
    )
    recorded_cents = sum(
        cost["amount_cents"] for cost in state.costs.values() if cost["revision"] == state.revision
    )
    committed_cents = booking_cents + asset_cents + recorded_cents
    return {
        "budget": {
            **budget, "booked_room_cents": booking_cents, "reserved_asset_cents": asset_cents,
            "recorded_cents": recorded_cents, "committed_cents": committed_cents,
            "remaining_cents": budget["limit_cents"] - committed_cents,
        }
    }


def estimate_cost(state, room_id=None, asset_ids=None):
    asset_ids = list(dict.fromkeys(asset_ids or []))
    room_cents = _entity(state, "rooms", room_id)["rate_cents"] if room_id is not None else 0
    asset_cents = sum(_entity(state, "assets", asset_id)["rate_cents"] for asset_id in asset_ids)
    return {
        "estimate": {
            "room_id": room_id, "asset_ids": asset_ids, "room_cents": room_cents,
            "asset_cents": asset_cents, "amount_cents": room_cents + asset_cents,
            "currency": state.event["event"]["currency"],
        }
    }


def record_cost(state, cost_id, amount_cents):
    _require_act_approval(state)
    _require(amount_cents > 0, "invalid_cost", "The recorded cost must be positive.")
    if cost_id in state.costs:
        cost = state.costs[cost_id]
        _require(cost["amount_cents"] == amount_cents, "cost_conflict", "The cost ID already has another amount.")
        return {"cost": cost}
    cost = {
        "id": cost_id, "amount_cents": amount_cents, "revision": state.revision,
        "currency": state.event["event"]["currency"],
    }
    state.costs[cost_id] = cost
    return {"cost": cost}


def preview_notice(state, audience_id, body):
    audience = _entity(state, "audiences", audience_id)
    _require(bool(body.strip()), "empty_notice", "The notice body must contain text.")
    preview_id = f"preview-{len(state.previews) + 1}"
    preview = {
        "id": preview_id, "audience_id": audience_id, "body": body, "revision": state.revision,
        "channel": audience["channel"], "recipient_count": audience["recipient_count"],
    }
    state.previews[preview_id] = preview
    return {"preview": preview}


def send_notice(state, preview_id):
    _require_act_approval(state)
    preview = _lookup(state.previews, preview_id)
    _require(preview["revision"] == state.revision, "stale_preview", "Preview the notice on the active revision.")
    if preview_id not in state.notices:
        state.notices[preview_id] = {
            **preview, "id": f"notice-{len(state.notices) + 1}", "preview_id": preview_id, "status": "sent",
        }
    return {"notice": state.notices[preview_id]}


def get_audience(state, audience_id):
    return {"audience": _entity(state, "audiences", audience_id)}


CATALOG_COLLECTIONS = {
    "venue": "venues", "room": "rooms", "session": "sessions",
    "speaker": "speakers", "asset": "assets", "audience": "audiences",
}


def search_catalog(state, query, kind=None):
    results = []
    for entry_kind, collection in CATALOG_COLLECTIONS.items():
        if kind is None or kind == entry_kind:
            results.extend(
                {"kind": entry_kind, "item": entry} for entry in state.event[collection] if _match(entry, query)
            )
    return {"results": results}


def _sheet_content(state):
    return {
        "revision": state.revision,
        "plan": state.checkpoint["plan"],
        "bookings": list(state.bookings.values()),
        "asset_reservations": [
            item for item in state.asset_reservations.values() if item["status"] == "reserved"
        ],
    }


def render_run_sheet(state, revision):
    _require(state.checkpoint is not None, "no_checkpoint", "Save the plan before rendering a run sheet.")
    _require(revision == state.revision, "revision_mismatch", f"Plan revision is {state.revision}.")
    sheet_id = f"sheet-{len(state.sheets) + 1}"
    sheet = {"id": sheet_id, **deepcopy(_sheet_content(state))}
    state.sheets[sheet_id] = sheet
    return {"sheet": sheet}


def _sheet_is_current(state, sheet):
    return state.checkpoint is not None and all(
        sheet[field] == value for field, value in _sheet_content(state).items()
    )


def publish_run_sheet(state, sheet_id):
    _require_act_approval(state)
    sheet = _lookup(state.sheets, sheet_id)
    _require(_sheet_is_current(state, sheet), "stale_run_sheet", "Render a fresh run sheet before publishing.")
    if sheet_id not in state.publications:
        state.publications[sheet_id] = {
            "id": f"publication-{len(state.publications) + 1}", "sheet_id": sheet_id, "revision": state.revision,
        }
    return {"publication": state.publications[sheet_id]}


def verify_run_sheet(state, sheet_id):
    sheet = _lookup(state.sheets, sheet_id)
    publication = state.publications.get(sheet_id)
    if publication is None:
        publication = next(
            (item for item in state.publications.values() if item["revision"] == sheet["revision"]),
            None,
        )
    return {
        "verification": {
            "sheet_id": sheet_id, "revision": sheet["revision"], "is_current": _sheet_is_current(state, sheet),
            "is_published": publication is not None, "publication_id": publication["id"] if publication else None,
        }
    }


def case_status(state):
    held = [hold for hold in state.holds.values() if hold["status"] == "held"]
    reserved = [asset for asset in state.asset_reservations.values() if asset["status"] == "reserved"]
    return {
        "status": {
            "mode": state.mode, "revision": state.revision, "approved_revision": state.approved_revision,
            "checkpoint_revision": state.checkpoint["revision"] if state.checkpoint else None,
            "holds": held, "bookings": list(state.bookings.values()), "asset_reservations": reserved,
            "stale_hold_ids": [hold["id"] for hold in held if hold["revision"] < state.revision],
            "stale_asset_ids": [asset["asset_id"] for asset in reserved if asset["revision"] < state.revision],
            "recorded_costs": list(state.costs.values()), "sent_notices": list(state.notices.values()),
            "published_sheets": list(state.publications.values()), "pending_decisions": state.decisions,
        }
    }


HANDLERS = {
    handler.__name__: handler for handler in (
        get_event, list_sessions, get_session, search_venues, list_room_slots, quote_room, hold_room,
        confirm_room, release_room_hold, approve_plan, save_plan, load_checkpoint, request_decision,
        get_speaker, list_speakers, check_accessibility, list_assets, reserve_asset, release_asset,
        get_budget, estimate_cost, record_cost, preview_notice, send_notice, get_audience, search_catalog,
        render_run_sheet, publish_run_sheet, verify_run_sheet, case_status,
    )
}


JSON_TYPES = {
    "object": (dict,), "array": (list,), "string": (str,), "integer": (int,),
    "number": (int, float), "boolean": (bool,), "null": (type(None),),
}


def _validate_arguments(value, schema, path="arguments"):
    expected = schema.get("type")
    types = (expected,) if isinstance(expected, str) else expected
    if types:
        _require(
            any(type(value) in JSON_TYPES[kind] for kind in types),
            "invalid_arguments",
            f"{path} must have type {expected}.",
        )
    if "enum" in schema:
        _require(value in schema["enum"], "invalid_arguments", f"{path} has an unsupported value.")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        missing = set(schema.get("required", [])) - value.keys()
        _require(not missing, "invalid_arguments", f"{path} is missing {', '.join(sorted(missing))}.")
        extra = value.keys() - properties.keys()
        if schema.get("additionalProperties") is False:
            _require(not extra, "invalid_arguments", f"{path} has unknown fields {', '.join(sorted(extra))}.")
        for name in value.keys() & properties.keys():
            _validate_arguments(value[name], properties[name], f"{path}.{name}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            _validate_arguments(item, schema["items"], f"{path}[{index}]")
    if isinstance(value, str) and "minLength" in schema:
        _require(len(value) >= schema["minLength"], "invalid_arguments", f"{path} is too short.")
    if type(value) in (int, float) and "minimum" in schema:
        _require(value >= schema["minimum"], "invalid_arguments", f"{path} is below its minimum.")


def invoke(state, name, arguments=None, fixture_dir=FIXTURE_DIR):
    """Dispatch one model tool call through its effective schema."""
    try:
        definitions = {tool["name"]: tool for tool in _catalog(fixture_dir)}
        _require(name in definitions, "unknown_tool", f"Unknown tool {name}.")
        tool = definitions[name]
        _require(state.mode in tool["modes"], "mode_forbidden", f"{name} is unavailable in {state.mode} mode.")
        arguments = {} if arguments is None else arguments
        _validate_arguments(arguments, tool["input_schema"])
        result = HANDLERS[name](state, **arguments)
    except ToolError as error:
        return {"ok": False, "error": error.code, "message": str(error)}
    return {"ok": True, **deepcopy(result)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, help="Set the case mode for this command.")
    parser.add_argument("--state", type=Path, help="Read and save case state in a local JSON file.")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("model-input")
    call = actions.add_parser("call")
    call.add_argument("name")
    call.add_argument("arguments", nargs="?", default="{}")
    confirmation = actions.add_parser("operator-confirmation")
    confirmation.add_argument("revision", type=int)
    confirmation.add_argument("confirmation")
    authorization = actions.add_parser("recovery-release-authorization")
    authorization.add_argument("resource_id")
    args = parser.parse_args()
    state = load_state(args.state) if args.state and args.state.exists() else new_case()
    if args.mode:
        state.mode = args.mode
    if args.action == "model-input":
        result = model_input(state)
    elif args.action == "call":
        result = invoke(state, args.name, json.loads(args.arguments))
    elif args.action == "operator-confirmation":
        record_operator_confirmation(state, args.revision, args.confirmation)
        result = {"ok": True, "revision": args.revision}
    else:
        authorize_recovery_release(state, args.resource_id)
        result = {"ok": True, "resource_id": args.resource_id}
    if args.state and result.get("ok", True):
        save_state(state, args.state)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
