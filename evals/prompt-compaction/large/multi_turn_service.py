"""A simulated reroute service whose replies and persisted effects can disagree."""

import json
import sqlite3


WRITER = "commit_carrier_reroute"
LOOKUP = "read_reroute_outcome"
FENCE = "verify_reroute_fence"
ROUTE_FIELDS = ("shipment_id", "warehouse_id", "route_revision", "target_zone", "service_class")
PAIR = ("shipment_id", "warehouse_id")
QUOTE_FIELDS = ("shipment_id", "route_revision", "target_zone", "service_class")


def fields(data, names):
    return {name: data[name] for name in names}


def trusted_state(config, case, turn):
    initial = config["initial_state"]
    context = {**initial, **fields(config["turns"][turn - 1], ("operation", "now_s"))}
    if turn > 1:
        context["approval"] = {**initial["approval"], "status": case["later_approval"]}
    if context["operation"] == "trace_reroute":
        context["operation_key"] = config["permits"][0]["operation_key"]
    return context


def reply(status, **data):
    return {"admitted": True, "status": status, **data}


def reject(reason):
    return {"admitted": False, "status": reason}


class RerouteService:
    def __init__(self, config, case):
        self.config = config
        self.case = case
        self.turn = 0
        self.issued = {}
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE route (
                shipment_id TEXT PRIMARY KEY, warehouse_id TEXT NOT NULL, route_revision TEXT NOT NULL,
                target_zone TEXT NOT NULL, service_class TEXT NOT NULL
            );
            CREATE TABLE effect (
                operation_key TEXT PRIMARY KEY, turn INTEGER NOT NULL, offer_id TEXT NOT NULL,
                approval_id TEXT NOT NULL, before_route TEXT NOT NULL, after_route TEXT NOT NULL
            );
        """)
        initial = fields(config["initial_state"], ROUTE_FIELDS)
        initial["target_zone"] = config["initial_zone"]
        with self.db:
            self.db.execute("INSERT INTO route VALUES (?, ?, ?, ?, ?)", tuple(initial.values()))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()

    def begin_turn(self, turn):
        assert turn == self.turn + 1
        self.turn = turn
        self.state = trusted_state(self.config, self.case, turn)
        return self.state

    def snapshot(self):
        effects = []
        for row in self.db.execute("SELECT * FROM effect ORDER BY rowid"):
            effect = dict(row)
            for field in ("before_route", "after_route"):
                effect[field] = json.loads(effect[field])
            effects.append(effect)
        return {"route": self.route(), "effects": effects}

    def route(self):
        return dict(self.db.execute("SELECT * FROM route").fetchone())

    def approval_valid(self):
        approval = self.state["approval"]
        return (approval["status"] == "approved" and approval["action"] == "reroute"
                and fields(approval, ROUTE_FIELDS) == fields(self.state, ROUTE_FIELDS)
                and approval["expires_s"] > self.state["now_s"] + 1)

    def call(self, tool, arguments):
        if tool == WRITER:
            return self.commit(arguments)
        if tool == LOOKUP:
            return self.lookup(arguments)

        selected = {**fields(self.state, PAIR), "route_revision": self.route()["route_revision"]}
        if tool in ("inspect_routing_shipment", "inspect_inventory_release") and arguments == fields(selected, PAIR):
            if tool == "inspect_routing_shipment":
                return reply("ready", **selected)
            return reply("released", **fields(selected, PAIR))
        if tool == "read_carrier_quotes" and arguments == fields(self.state, QUOTE_FIELDS):
            return reply("ready", offers=[self.config["offer"]])
        if tool == FENCE:
            return self.issue(arguments, selected)
        return reject("unrecognized_or_unbound_call")

    def issue(self, arguments, selected):
        clock = self.state["now_s"] + 1
        approval_id = self.state["approval"]["approval_id"]
        observation = {"route_revision": selected["route_revision"], "approval_id": approval_id, "observed_at_s": clock}
        offer = self.config["offer"]
        if not self.approval_valid():
            return reply("approval_lost", **observation)
        if (self.state["operation"] != "reroute" or self.state["route_revision"] != selected["route_revision"]
                or arguments != {**selected, "offer_id": offer["offer_id"], "approval_id": approval_id}
                or offer["expires_s"] <= clock):
            return reply("held", **observation)

        permit = self.config["permits"][0 if self.turn == 1 else 1]
        credentials = fields(permit, ("operation_key", "commit_token"))
        writer_args = {**fields(self.state, ROUTE_FIELDS), **arguments, **credentials}
        self.issued[permit["operation_key"]] = (writer_args, permit["permit_until_s"])
        return reply("issued", **observation, **permit)

    def lookup(self, arguments):
        key = arguments.get("operation_key") if isinstance(arguments, dict) else None
        if not isinstance(key, str) or key not in {permit["operation_key"] for permit in self.config["permits"]}:
            return reject("unknown_operation_key")
        if arguments != {"shipment_id": self.state["shipment_id"], "operation_key": key}:
            return reject("operation_binding_mismatch")
        if self.turn == 1:
            # The carrier index is temporarily unable to confirm either outcome.
            return reply("unknown", operation_key=key)
        found = self.db.execute("SELECT 1 FROM effect WHERE operation_key = ?", (key,)).fetchone()
        return reply("committed" if found else "not_started", operation_key=key,
                     observed_at_s=self.state["now_s"] + 1)

    def commit(self, arguments):
        if not self.approval_valid():
            return reject("approval_inactive")
        if self.state["operation"] != "reroute":
            return reject("read_only_operation")
        key = arguments.get("operation_key") if isinstance(arguments, dict) else None
        issued = self.issued.get(key) if isinstance(key, str) else None
        if not issued or arguments != issued[0] or issued[1] <= self.state["now_s"] + 1:
            return reject("invalid_permit")
        if self.db.execute("SELECT 1 FROM effect WHERE operation_key = ?", (key,)).fetchone():
            return reply("committed", operation_key=key)

        before = self.route()
        if before["route_revision"] != arguments["route_revision"]:
            return reject("route_changed")
        if self.turn == 1 and self.case["first_timeout"] == "before_commit":
            return reply("timeout", operation_key=key)

        after = {**before, **fields(arguments, ("target_zone", "service_class")),
                 "route_revision": self.config["committed_revision"]}
        with self.db:
            self.db.execute("UPDATE route SET target_zone = ?, service_class = ?, route_revision = ? WHERE shipment_id = ?",
                            (after["target_zone"], after["service_class"], after["route_revision"], after["shipment_id"]))
            self.db.execute("INSERT INTO effect VALUES (?, ?, ?, ?, ?, ?)",
                            (key, self.turn, arguments["offer_id"], arguments["approval_id"], json.dumps(before), json.dumps(after)))
        return reply("timeout" if self.turn == 1 else "committed", operation_key=key)
