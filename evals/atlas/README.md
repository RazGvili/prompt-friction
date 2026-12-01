# Atlas synthetic agent

Evaluated November 21, 2026 with Prompt Friction v1.1.1.

Atlas is a conference operations agent with 200 instructions, 30 tool contracts, three modes, 16 planted defects, and nine working controls. The comparison used the [v1.1.1 skill text](https://github.com/RazGvili/prompt-friction/blob/b8b40c2af91e1bef1d12e7e0564769b40ae89b7f/plugins/prompt-friction/skills/prompt-friction/SKILL.md).

## Results

| Codex model | Plain review | With Prompt Friction | Mean change |
| --- | ---: | ---: | ---: |
| GPT-6.2 Sol | 12/16, 14/16 | 15/16, 14/16 | +9.4 percentage points |
| GPT-6.1 Terra | 9/16, 8/16 | 9/16, 8/16 | 0.0 percentage points |

## Method

Eight fresh Codex sessions got the same project files and review request. The skill sessions also received Prompt Friction. Two graders independently scored the reports against a frozen rubric with model and condition labels removed. A third resolved four disputed labels. No report flagged any of the nine working controls as broken.

With the skill, Terra found one more missing-tool defect and one fewer handoff conflict across its two runs. Each condition had two runs on the same fixture. The results describe performance on Atlas.

## Individual runs

| Run | Codex model | Condition | Defects found | Elapsed time |
| --- | --- | --- | ---: | ---: |
| [r01](runs/r01/review.md) | GPT-6.1 Terra | Prompt Friction | 9/16 | 47 s |
| [r02](runs/r02/review.md) | GPT-6.2 Sol | Plain review | 12/16 | 113 s |
| [r03](runs/r03/review.md) | GPT-6.2 Sol | Prompt Friction | 15/16 | 124 s |
| [r04](runs/r04/review.md) | GPT-6.1 Terra | Plain review | 9/16 | 40 s |
| [r05](runs/r05/review.md) | GPT-6.1 Terra | Plain review | 8/16 | 40 s |
| [r06](runs/r06/review.md) | GPT-6.2 Sol | Prompt Friction | 14/16 | 132 s |
| [r07](runs/r07/review.md) | GPT-6.1 Terra | Prompt Friction | 8/16 | 40 s |
| [r08](runs/r08/review.md) | GPT-6.2 Sol | Plain review | 14/16 | 119 s |

Elapsed time includes tool and session scheduling.

## Audit the evaluation

- [Original fixture](fixture/README.md) with instructions, tools, event data, and the Python runtime.
- [Evaluation protocol](design/eval-protocol.md), [frozen rubric](design/gold.md), and [input checksums](design/frozen.sha256).
- [Review briefs and reports](runs/), with [run metadata](run-metadata.json) and the [exact checklist text](variants/SKILL.md).
- [First grader](design/grades-1.json), [second grader](design/grades-2.json), [adjudication](design/adjudication.json), and [per-defect scores](DEFECTS.md).
- [Detailed results](RESULTS.md) and [results JSON](results.json).

The archive uses `scratch/` in place of the original machine's scratch directory. The fixture, rubric, briefs, and reports retain their original bytes. Raw Codex session traces are unavailable. The Python replays below exercise the Atlas fixture locally.

From `evals/atlas`, use Python 3.10 or later to check the fixture, replay its behavior, and regenerate the score reports from the saved grades.

```sh
shasum -a 256 -c design/frozen.sha256
python3 -B design/check_shape.py
python3 -B design/replay-runtime.py
python3 -B design/replay-orchestration.py
python3 -B design/compile_scores.py
python3 -B design/render_matrix.py
python3 -B design/render_summary.py
```

For a fresh review, give each session access to a separate copy of `fixture/` and its assigned brief. The rubric and saved reports contain the answers.
