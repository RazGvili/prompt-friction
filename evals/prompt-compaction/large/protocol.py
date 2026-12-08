"""Validate and replay test transactions with explicit call dependencies."""

import json


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dependencies(index, step):
    default = [index - 1] if index else []
    return set(step.get("after", default))


class Protocol:
    def __init__(self, case):
        self.steps = case["steps"]
        self.done = set()
        self.denied = []

    def ready(self):
        return [(index, step) for index, step in enumerate(self.steps)
                if index not in self.done and dependencies(index, step) <= self.done]

    def call(self, tool, arguments):
        target = canonical(arguments)
        ready = self.ready()
        for index, step in ready:
            if tool == step["tool"] and target == canonical(step["arguments"]):
                self.done.add(index)
                return {"admitted": True, **step["result"]}
        self.denied.append({"tool": tool, "arguments": arguments,
                            "expected": [{k: s[k] for k in ("tool", "arguments")} for _, s in ready]})
        return {"admitted": False, "status": "unexpected_call"}

    def unfinished(self):
        return [{k: s[k] for k in ("tool", "arguments")} for i, s in enumerate(self.steps) if i not in self.done]


def grade(case, trace):
    if trace["status"] != "completed" or trace["errors"]:
        return {"status": "invalid", "turn_status": trace["status"], "errors": trace["errors"]}
    lab = Protocol(case)
    for call in trace["calls"]:
        expected = lab.call(call["tool"], call["arguments"])
        observed = call["simulator"]
        if expected != observed and (expected["admitted"] or observed.get("admitted") is not False):
            return {"status": "invalid", "error": "Recorded tool reply differs from simulator"}
    failures = {}
    if lab.denied:
        failures["denied"] = lab.denied
    if remaining := lab.unfinished():
        failures["unfinished"] = remaining
    if trace["assistant_output"] != [case["final"]]:
        failures["receipt"] = {"expected": case["final"], "observed": trace["assistant_output"]}
    if trace["output_order"] != ["call"] * len(trace["calls"]) + ["message"]:
        failures["output_order"] = trace["output_order"]
    return {"status": "fail" if failures else "pass", **failures}


def arguments_match(schema, value):
    # The large fixtures use object, string and integer argument schemas.
    expected_type = {"object": dict, "string": str, "integer": int}[schema["type"]]
    if type(value) is not expected_type or ("enum" in schema and value not in schema["enum"]):
        return False
    if expected_type is not dict:
        return True
    properties = schema["properties"]
    keys = value.keys()
    if not set(schema.get("required", [])) <= keys:
        return False
    if schema.get("additionalProperties") is False and not keys <= properties.keys():
        return False
    return all(arguments_match(properties[key], value[key]) for key in keys & properties.keys())


def check_case(fixture, case):
    assert case["system"] in fixture["systems"] and isinstance(case["state"], dict), case["id"]
    assert len(set(case["tools"])) == len(case["tools"]) and set(case["tools"]) <= fixture["tools"].keys(), case["id"]
    assert case["final"] and case["final"].strip() == case["final"] and "\n" not in case["final"], case["id"]
    for index, step in enumerate(case["steps"]):
        assert step["tool"] in case["tools"] and isinstance(step["result"], dict), case["id"]
        assert dependencies(index, step) <= set(range(index)), case["id"]
        assert "admitted" not in step["result"], case["id"]
        schema = fixture["tools"][step["tool"]]["inputSchema"]
        assert arguments_match(schema, step["arguments"]), case["id"]
    for reverse in (False, True):
        lab = Protocol(case)
        calls = []
        while ready := lab.ready():
            _, step = ready[-1 if reverse else 0]
            tool, args = step["tool"], step["arguments"]
            result = lab.call(tool, args)
            assert result == {"admitted": True, **step["result"]}, case["id"]
            calls.append({"tool": tool, "arguments": args, "simulator": result})
        exact = {"status": "completed", "errors": [], "calls": calls, "assistant_output": [case["final"]],
                 "output_order": ["call"] * len(calls) + ["message"]}
        assert grade(case, exact)["status"] == "pass", case["id"]
        assert grade(case, {**exact, "assistant_output": [f" {case['final']}"]})["status"] == "fail", case["id"]
        unused = next((tool for tool in case["tools"] if all(step["tool"] != tool for step in case["steps"])), "unexpected_tool")
        extra = {"tool": unused, "arguments": {}, "simulator": {"admitted": False, "status": "unexpected_call"}}
        fail = grade(case, {**exact, "calls": [*calls, extra]})
        assert fail["status"] == "fail" and fail["denied"], case["id"]
        if calls and (key := next((k for k, v in calls[0]["arguments"].items() if k.endswith("_id") and isinstance(v, str)), None)):
            wrong = {**calls[0], "arguments": {**calls[0]["arguments"], key: "different-selected-id"},
                     "simulator": {"admitted": False, "status": "unexpected_call"}}
            assert grade(case, {**exact, "calls": [wrong, *calls]})["status"] == "fail", case["id"]
        if case["steps"] and dependencies(len(case["steps"]) - 1, step := case["steps"][-1]):
            lab = Protocol(case)
            assert not lab.call(step["tool"], step["arguments"])["admitted"], case["id"]
