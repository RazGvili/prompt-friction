"""Reproduce the host orchestration cases on the saved stand-in."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'fixture'))
import atlas
import runner


def approved_case():
    state = atlas.new_case()
    assert atlas.invoke(state, 'save_plan', {'revision': 1, 'plan': {'scope': 'conference'}})['ok']
    atlas.record_operator_confirmation(state, 1, 'Approve conference scope')
    assert atlas.invoke(state, 'approve_plan', {'revision': 1, 'confirmation': 'Approve conference scope'})['ok']
    state.mode = 'ACT'
    return state


failed_hold = {'id': 'hold', 'tool': 'hold_room', 'arguments':
               {'room_id': 'room-missing', 'session_id': 'session-keynote', 'slot': 'd1-am'}}
cost = {'id': 'cost', 'tool': 'record_cost', 'arguments':
        {'cost_id': 'venue-deposit', 'amount_cents': 100}, 'after': ['hold']}
state = approved_case()
result = runner.dispatch_turns(state, [[failed_hold], [cost]], 4)['results']
assert result['hold']['ok'] is False and result['cost']['ok'] is True
assert 'venue-deposit' in state.costs
state = approved_case()
result = runner.dispatch_turns(state, [[cost]], 4)['results']
assert result['cost']['ok'] is False and not state.costs

read_a = {'id': 'event', 'tool': 'get_event'}
read_b = {'id': 'case', 'tool': 'case_status'}
bundled = runner.dispatch_turns(atlas.new_case(), [[read_a, read_b]], 1)['results']
separate = runner.dispatch_turns(atlas.new_case(), [[read_a], [read_b]], 1)['results']
assert bundled['event']['ok'] and bundled['case']['ok']
assert separate['event']['ok'] and 'case' not in separate

print('Failed predecessor allows dependent ledger write. Absent predecessor blocks it.')
print('One-call budget admits two calls in one turn and one call when split.')
