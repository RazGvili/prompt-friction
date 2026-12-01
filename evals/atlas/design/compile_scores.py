"""Calculate recall from independently graded and adjudicated reports."""

import json
from pathlib import Path
import statistics


ROOT = Path(__file__).resolve().parent.parent
DEFECTS = [f'D{number:02}' for number in range(1, 17)]
CONTROLS = [f'C{number:02}' for number in range(1, 10)]


def read(relative):
    return json.loads((ROOT / relative).read_text())


def compare(first, second):
    assert first.keys() == second.keys()
    differences = {}
    for report in first:
        a = first[report]
        b = second[report]
        assert set(a['hits']) <= set(DEFECTS) and set(b['hits']) <= set(DEFECTS)
        assert set(a['controls']) <= set(CONTROLS) and set(b['controls']) <= set(CONTROLS)
        disagreed = {}
        for defect in DEFECTS:
            if (defect in a['hits']) != (defect in b['hits']):
                disagreed[defect] = [a['hits'].get(defect), b['hits'].get(defect)]
        for control in CONTROLS:
            left = a['controls'].get(control, 'unmentioned')
            right = b['controls'].get(control, 'unmentioned')
            if left != right:
                disagreed[control] = [left, right]
        if disagreed:
            differences[report] = disagreed
    return differences


def main():
    metadata = read('run-metadata.json')
    first = read('design/grades-1.json')
    second = read('design/grades-2.json')
    assert set(first) == {record['grade_alias'] for record in metadata}
    disputes = compare(first, second)
    (ROOT / 'design' / 'grading-disagreements.json').write_text(json.dumps(disputes, indent=2) + '\n')
    adjudication_file = ROOT / 'design' / 'adjudication.json'
    if disputes and not adjudication_file.exists():
        print(f'{sum(map(len, disputes.values()))} disagreements need adjudication.')
        return
    decisions = json.loads(adjudication_file.read_text()) if disputes else {}
    assert set(decisions) == set(disputes)
    for alias, items in disputes.items():
        assert set(decisions[alias]) == set(items)
    runs = []
    for record in metadata:
        alias = record['grade_alias']
        a, b = first[alias], second[alias]
        hits = dict(a['hits'])
        controls = {key: a['controls'].get(key, 'unmentioned') for key in CONTROLS}
        for key, resolution in decisions.get(alias, {}).items():
            value = resolution['credit']
            if key in DEFECTS:
                assert type(value) is bool
                if value:
                    hits[key] = resolution['reason']
                else:
                    hits.pop(key, None)
            else:
                assert value in {'resolved', 'false_alarm', 'unmentioned'}
                controls[key] = value
        runs.append({**record, 'hits': {key: hits[key] for key in DEFECTS if key in hits},
                     'controls': controls,
                     'primary_claim_audit': {key: a[key] for key in ('additional', 'unsupported', 'refuted')},
                     'secondary_claim_audit': {key: b[key] for key in ('additional', 'unsupported', 'refuted')}})
    cells = []
    for model in sorted({report['model'] for report in runs}):
        for condition in ('plain', 'skill'):
            selected = [r for r in runs if r['model'] == model and r['condition'] == condition]
            assert len(selected) == 2
            totals = [len(r['hits']) for r in selected]
            mean = statistics.mean(totals)
            cells.append({'model': model, 'condition': condition, 'scores': totals,
                          'recall_percent': 100 * mean / len(DEFECTS),
                          'elapsed_seconds': [r['elapsed_seconds'] for r in selected]})
    results = {'defect_count': len(DEFECTS), 'control_count': len(CONTROLS),
               'disagreement_count': sum(map(len, disputes.values())), 'cells': cells, 'runs': runs}
    (ROOT / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
    for cell in cells:
        print(cell['model'], cell['condition'], cell['scores'], cell['elapsed_seconds'])


if __name__ == '__main__':
    main()
