"""Build portable score tables from the final, adjudicated results."""

import csv
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent.parent
results = json.loads((ROOT / 'results.json').read_text())
rubric = (ROOT / 'design' / 'gold.md').read_text()
names = dict(re.findall(r'^\| (D\d\d) \| \*\*(.*?)\.\*\*', rubric, re.MULTILINE))
assert len(names) == results['defect_count']

runs = results['runs']
with (ROOT / 'defect-matrix.csv').open('w', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(['defect', 'description', *(run['run'] for run in runs)])
    for key, title in names.items():
        writer.writerow([key, title, *(int(key in run['hits']) for run in runs)])

lines = [
    '# Atlas scores by defect',
    '',
    'Each entry is the number of credited reviews out of two for that model and condition.',
    '',
    '| Defect | Terra plain | Terra skill | Sol plain | Sol skill |',
    '| --- | ---: | ---: | ---: | ---: |',
]
conditions = [('terra', 'plain'), ('terra', 'skill'), ('sol', 'plain'), ('sol', 'skill')]
for key, title in names.items():
    cells = []
    for model, arm in conditions:
        selected = [run for run in runs if run['model'].endswith(model) and run['condition'] == arm]
        assert len(selected) == 2
        cells.append(f'{sum(key in run["hits"] for run in selected)}/2')
    lines.append('| ' + ' | '.join([f'{key}. {title}', *cells]) + ' |')

(ROOT / 'DEFECTS.md').write_text('\n'.join(lines) + '\n')
