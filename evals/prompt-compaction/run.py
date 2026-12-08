"""Print a compaction eval request or collect fresh Codex responses for grading."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILL = ROOT / "plugins" / "prompt-friction" / "skills" / "prompt-compaction"
RECORDER = "record_compaction"
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}

sys.path.insert(0, str(ROOT / "experiments"))
from codex_agent import CodexAgent


def user_message(case):
    inputs = [f"### {name}\n\n```text\n{text}\n```" for name, text in case["inputs"].items()]
    return "\n\n".join([case["request"], *inputs])


def trial(case_id, case, system, model):
    user = user_message(case)
    row = {"case": case_id, "user": user, "answer": None}
    try:
        with CodexAgent(timeout=60) as agent:
            trace = agent.run(system, user, ANSWER_SCHEMA, lambda _: {"admitted": True},
                              model=model, tool_name=RECORDER,
                              tool_description="Record the complete Markdown response without taking any action.")
    except (OSError, RuntimeError, TimeoutError) as error:
        return {**row, "transport_error": str(error)}

    calls = trace["calls"]
    if trace["status"] == "completed" and not trace["errors"] and len(calls) == 1:
        call = calls[0]
        arguments = call["arguments"]
        if call["tool"] == RECORDER and isinstance(arguments, dict):
            answer = arguments.get("answer")
            if isinstance(answer, str) and answer.strip():
                row["answer"] = answer
    return {**row, "trace": trace}


def main():
    cases = json.loads((HERE / "cases.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prompt", action="store_true", help="print only the selected case's user message")
    mode.add_argument("--out", type=Path, help="record fresh responses in a new JSON file")
    parser.add_argument("--case", choices=cases, help="select one case instead of the entire suite")
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    if args.prompt:
        if args.case is None:
            parser.error("--prompt requires --case")
        print(user_message(cases[args.case]))
        return

    selected = [args.case] if args.case else list(cases)
    system = "\n\n".join([
        (SKILL / "SKILL.md").read_text().strip(),
        (SKILL / "references" / "examples.md").read_text().strip(),
        "The request contains all supplied fixture text. Call record_compaction once with your "
        "complete answer for the user. Finish after the tool replies.",
    ])
    with args.out.open("x") as output, ThreadPoolExecutor(max_workers=args.workers) as workers:
        rows = []
        for row in workers.map(lambda case_id: trial(case_id, cases[case_id], system, args.model), selected):
            rows.append(row)
            if "transport_error" in row:
                status = "transport error"
            elif row["trace"]["status"] != "completed":
                status = row["trace"]["status"]
            else:
                status = "recorded" if row["answer"] else "no valid response"
            print(f"{row['case']} — {status}", flush=True)
        json.dump({"model_requested": args.model, "system": system, "rows": rows}, output, indent=2)
        output.write("\n")
    if any(row["answer"] is None for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
