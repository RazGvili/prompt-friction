"""Render the scored Atlas comparison from the frozen run records."""

import json
from pathlib import Path
import statistics


ROOT = Path(__file__).resolve().parent.parent
results = json.loads((ROOT / 'results.json').read_text())
grades = json.loads((ROOT / 'design' / 'grades-1.json').read_text())
cells = {(x['model'], x['condition']): x for x in results['cells']}
count = results['defect_count']
models = [('Terra', 'gpt-6.1-terra'), ('Sol', 'gpt-6.2-sol')]


def score_list(cell):
    return ', '.join(f'{score}/{count}' for score in cell['scores'])


def seconds_list(cell):
    return ', '.join(str(seconds) for seconds in cell['elapsed_seconds'])


def pp(value):
    return f'{value:+.1f} pp' if value else '0.0 pp'


lines = [
    '# Atlas monster eval',
    '',
    'A synthetic conference operations agent with 200 numbered instructions, 30 tool contracts,',
    'three execution modes, 16 planted defects, and nine working controls.',
    '',
    '| Model | Plain | With Prompt Friction | Mean recall change | Elapsed seconds, plain → skill |',
    '| --- | ---: | ---: | ---: | --- |',
]
deltas = []
for label, model in models:
    a, b = cells[model, 'plain'], cells[model, 'skill']
    delta = b['recall_percent'] - a['recall_percent']
    deltas.append(delta)
    lines.append(f'| {label} | {score_list(a)} | {score_list(b)} | {pp(delta)} | {seconds_list(a)} → {seconds_list(b)} |')

mean_delta = statistics.mean(deltas)
lines.extend([
    '',
    f'The equally weighted mean change across the two models was **{pp(mean_delta)}**.',
    'The two scores in each cell are separate fresh runs on the same fixture.',
    '',
    '## What changed',
    '',
    '- Sol gained one credited discovery each for the confirmed-slot status value outside the schema, the cost dropped from the budget after revision, and the speaker conflict across different overlapping slot IDs.',
    '- Terra gained one credited missing-tool case and lost one handoff conflict. The total was unchanged.',
    '- The three-way workshop conflict was found in two of eight runs, one in each Sol condition. Six issues were found in every run, including the stale approval, duplicate send after restart, and the two host-runner issues.',
    '- The skill arms took 3.5 seconds longer on average on Terra and 12 seconds longer on Sol in this run schedule.',
    '',
    '## Runs',
    '',
    '| Run | Model | Condition | Gold | Controls resolved / false alarms | Primary claim precision | Primary unsupported / refuted | Words | Seconds |',
    '| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |',
])
for run in results['runs']:
    score = grades[run['grade_alias']]
    supported = len(score['hits']) + len(score['additional'])
    unsupported, refuted = len(score['unsupported']), len(score['refuted'])
    total = supported + unsupported + refuted
    precision = f'{supported}/{total}' if total else 'N/A'
    controls = list(run['controls'].values())
    resolved, alarms = controls.count('resolved'), controls.count('false_alarm')
    path = f"runs/{run['run']}/review.md"
    lines.append(f"| [{run['run']}]({path}) | {run['model']} | {run['condition']} | {len(run['hits'])}/{count} | "
                 f"{resolved} / {alarms} | {precision} | {unsupported} / {refuted} | {run['report_words']} | {run['elapsed_seconds']} |")

lines.extend([
    '',
    'Primary claim precision is one independent grader’s supported claims over all affirmative claims. The recall and control columns use the adjudicated labels. Unsupported, refuted, and additional claim details from both graders are in the JSON files.',
    '',
    '## Method and evidence',
    '',
    '- Three construction waves built the baseline, planted failures, and checked reachability and controls. [Construction history](design/waves.md) · [Frozen key](design/gold.md)',
    '- Eight clean-context Codex sessions received identical fixture bytes and the same request. The skill arm also received the pinned checklist at PR #3 commit `b8b40c2`. [Plain request](variants/REQUEST.txt) · [Skill text](variants/SKILL.md) · [Checksums](design/frozen.sha256)',
    '- Two independent graders scored reports identified by opaque aliases. A third resolved four disputed labels with the same report and rubric inputs. The grader package omitted model and condition labels. Style could still hint at a condition. [Grader 1](design/grades-1.json) · [Grader 2](design/grades-2.json) · [Adjudication](design/adjudication.json)',
    '- No review reached the 2,200-word cap. Elapsed time runs from the first shell timestamp to the saved report. Concurrent tool and session scheduling can affect these timings.',
    '- The comparison is descriptive. Both repeats use the same synthetic corpus. The reported defects share code and are not independent samples.',
    '',
    '[Per-defect matrix](DEFECTS.md) · [CSV](defect-matrix.csv) · [Results JSON](results.json) · [Fixture](fixture/README.md)',
])
(ROOT / 'RESULTS.md').write_text('\n'.join(lines) + '\n')
