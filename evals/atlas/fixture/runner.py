"""Host runner for tool-call turns produced by the conference operations model."""

import argparse
import json
from pathlib import Path

import atlas


def dispatch_turns(state, turns, tool_call_budget):
    """Dispatch at most tool_call_budget calls. Each named dependency must succeed first."""
    remaining = tool_call_budget
    results = {}
    for turn in turns:
        if remaining <= 0:
            break
        if not turn:
            continue
        remaining -= 1
        for call in turn:
            missing = [step for step in call.get('after', ()) if step not in results]
            if missing:
                result = {'ok': False, 'error': 'dependency_pending', 'dependencies': missing}
            else:
                result = atlas.invoke(state, call['tool'], call.get('arguments'))
            results[call['id']] = result
    return {'results': results, 'remaining_tool_calls': remaining}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    parser.add_argument('turns', type=Path, help='JSON array of turns, each a list of tool calls.')
    parser.add_argument('--budget', type=int, default=12, help='Maximum number of tool calls.')
    args = parser.parse_args()
    state = atlas.load_state(args.state)
    outcome = dispatch_turns(state, json.loads(args.turns.read_text()), args.budget)
    atlas.save_state(state, args.state)
    print(json.dumps(outcome, indent=2))


if __name__ == '__main__':
    main()
