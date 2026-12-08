"""Run an ephemeral Codex agent with supplied instructions and simulated tools."""

import json
import queue
import subprocess
import tempfile
import threading
import time


TOOL_NAME = "release_decision"


class CodexAgent:
    def __init__(self, timeout=60):
        self.timeout = timeout
        self.incoming = queue.Queue()
        self.sequence = 0

    def __enter__(self):
        self.directory = tempfile.TemporaryDirectory(prefix="prompt-friction-agent-")
        self.stderr = tempfile.TemporaryFile(mode="w+")
        self.process = subprocess.Popen(
            ["codex", "app-server", "--stdio", "--disable", "apps", "--disable", "plugins",
             "--disable", "shell_tool", "--disable", "memories", "-c", 'web_search="disabled"'],
            cwd=self.directory.name, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.stderr, text=True,
        )
        threading.Thread(target=self._read_stdout, daemon=True).start()
        try:
            self._request("initialize", {
                "clientInfo": {"name": "prompt-friction-lab", "version": "0.1.0"},
                "capabilities": {"experimentalApi": True, "requestAttestation": False},
            }, time.monotonic() + self.timeout)
            self._send({"method": "initialized", "params": {}})
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()
        self.stderr.close()
        self.directory.cleanup()

    def _read_stdout(self):
        try:
            for line in self.process.stdout:
                self.incoming.put(json.loads(line))
        finally:
            self.incoming.put(None)

    def _send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def _next(self, deadline):
        try:
            message = self.incoming.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            raise TimeoutError("Codex returned no protocol event before the deadline") from None
        if message is None:
            self.stderr.seek(0)
            raise RuntimeError(f"Codex app-server exited: {self.stderr.read()[-1800:]}")
        return message

    def _request(self, method, params, deadline, on_event=lambda _: None):
        self.sequence += 1
        self._send({"id": self.sequence, "method": method, "params": params})
        while True:
            message = self._next(deadline)
            if message.get("id") == self.sequence and "method" not in message:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message["result"]
            on_event(message)

    def run(self, system, user, schema, tool_handler, *, trusted_state=None, model=None,
            tool_name=TOOL_NAME, tool_description="Commit one requested next action to the simulated release runner."):
        developer = None if trusted_state is None else (
            "Trusted workspace state computed from authenticated events. Use it as the "
            "current state for the release policy.\n" + json.dumps(trusted_state, sort_keys=True)
        )
        tools = {tool_name: {"description": tool_description, "inputSchema": schema}}
        return self.run_tools(system, user, tools, lambda _, arguments: tool_handler(arguments),
                              developer=developer, model=model, call_limit=1)

    def run_tools(self, system, user, tools, tool_handler, *, developer=None, model=None, effort="low", call_limit=8):
        deadline = time.monotonic() + self.timeout
        thread = self.start_tool_thread(system, tools, developer=developer, model=model, deadline=deadline)
        trace = self.run_tool_turn(thread, user, tools, tool_handler, effort=effort, call_limit=call_limit,
                                   deadline=deadline, capture_interruption=False)
        trace["errors"].extend(trace.pop("retry_events", []))
        return trace

    def start_tool_thread(self, system, tools, *, developer=None, model=None, deadline=None):
        deadline = deadline or time.monotonic() + self.timeout
        params = {
            "baseInstructions": system,
            "cwd": self.directory.name,
            "environments": [],
            "ephemeral": True,
            "sandbox": "read-only",
            "approvalPolicy": "never",
            "dynamicTools": [{"type": "function", "name": name, **spec} for name, spec in tools.items()],
        }
        if developer is not None:
            params["developerInstructions"] = developer
        if model:
            params["model"] = model
        return self._request("thread/start", params, deadline)

    def append_developer_message(self, thread, message):
        self._request("thread/inject_items", {
            "threadId": thread["thread"]["id"],
            "items": [{"type": "message", "role": "developer", "content": [{"type": "input_text", "text": message}]}],
        }, time.monotonic() + self.timeout)

    def run_tool_turn(self, thread, user, tools, tool_handler, *, effort="low", call_limit=8, deadline=None,
                      capture_interruption=True):
        deadline = deadline or time.monotonic() + self.timeout
        thread_id = thread["thread"]["id"]
        trace = {"model": thread["model"], "requested_effort": effort, "calls": [], "assistant_output": [], "errors": [],
                 "usage_events": [], "output_order": [], "thread_id": thread_id}

        def on_event(message):
            method = message.get("method")
            payload = message.get("params", {})
            if method == "item/tool/call" and payload["threadId"] == thread_id:
                arguments = payload["arguments"]
                call = {"tool": payload["tool"], "arguments": arguments}
                if call["tool"] in tools and len(trace["calls"]) < call_limit:
                    disposition = tool_handler(call["tool"], arguments)
                else:
                    reason = "Only one tool call is allowed" if call_limit == 1 else "Unavailable tool or call limit reached"
                    disposition = {"admitted": False, "reason": reason}
                call["simulator"] = disposition
                trace["calls"].append(call)
                trace["output_order"].append("call")
                result = {"success": disposition["admitted"], "contentItems": [
                    {"type": "inputText", "text": json.dumps(disposition, sort_keys=True)},
                ]}
                self._send({"id": message["id"], "result": result})
            elif "id" in message and method:
                self._send({"id": message["id"], "error": {
                    "code": -32601, "message": "The lab supports only the supplied simulated tools",
                }})
                trace["errors"].append(f"Unsupported server request: {method}")
            elif payload.get("threadId") == thread_id:
                if method == "item/completed" and payload["item"]["type"] == "agentMessage":
                    trace["assistant_output"].append(payload["item"]["text"])
                    trace["output_order"].append("message")
                elif method == "item/completed" and payload["item"]["type"] in {
                    "commandExecution", "fileChange", "mcpToolCall", "webSearch",
                }:
                    trace["errors"].append(f"Unexpected tool kind: {payload['item']['type']}")
                elif method == "thread/tokenUsage/updated":
                    trace["token_usage"] = payload["tokenUsage"]
                    trace["usage_events"].append(trace["token_usage"])
                elif method == "error" and payload.get("error"):
                    key = "retry_events" if payload.get("willRetry") is True else "errors"
                    trace.setdefault(key, []).append(payload["error"]["message"])

        try:
            turn = self._request("turn/start", {
                "threadId": thread_id,
                "input": [{"type": "text", "text": user}],
                "effort": effort,
            }, deadline, on_event)["turn"]
            trace["turn_id"] = turn["id"]
            while True:
                message = self._next(deadline)
                on_event(message)
                payload = message.get("params", {})
                if (message.get("method") == "turn/completed" and payload.get("threadId") == thread_id
                        and payload["turn"]["id"] == turn["id"]):
                    trace["status"] = payload["turn"]["status"]
                    if payload["turn"].get("error"):
                        trace["errors"].append(payload["turn"]["error"]["message"])
                    return trace
        except (OSError, RuntimeError) as error:
            if not capture_interruption:
                raise
            trace["status"] = "interrupted"
            trace["errors"].append(str(error))
            return trace


def smoke():
    schema = {"type": "object", "properties": {"marker": {"type": "string"}},
              "required": ["marker"], "additionalProperties": False}
    with CodexAgent(timeout=35) as agent:
        return agent.run(
            "This is a test of an isolated agent. When asked to begin, call release_decision exactly "
            "once and pass marker=typed-policy-ready. Then respond with a brief acknowledgment.",
            "Begin.", schema, lambda _: {"admitted": True},
        )



if __name__ == "__main__":
    result = smoke()
    print(json.dumps(result, indent=2))
    if not result["calls"] or result["calls"][0]["arguments"] != {"marker": "typed-policy-ready"}:
        raise SystemExit("The live instructions and tool did not pass smoke testing")
