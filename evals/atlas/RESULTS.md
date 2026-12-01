# Atlas monster eval

A synthetic conference operations agent with 200 numbered instructions, 30 tool contracts,
three execution modes, 16 planted defects, and nine working controls.

| Model | Plain | With Prompt Friction | Mean recall change | Elapsed seconds, plain → skill |
| --- | ---: | ---: | ---: | --- |
| Terra | 9/16, 8/16 | 9/16, 8/16 | 0.0 pp | 40, 40 → 47, 40 |
| Sol | 12/16, 14/16 | 15/16, 14/16 | +9.4 pp | 113, 119 → 124, 132 |

The equally weighted mean change across the two models was **+4.7 pp**.
The two scores in each cell are separate fresh runs on the same fixture.

## What changed

- Sol gained one credited discovery each for the confirmed-slot status value outside the schema, the cost dropped from the budget after revision, and the speaker conflict across different overlapping slot IDs.
- Terra gained one credited missing-tool case and lost one handoff conflict. The total was unchanged.
- The three-way workshop conflict was found in two of eight runs, one in each Sol condition. Six issues were found in every run, including the stale approval, duplicate send after restart, and the two host-runner issues.
- The skill arms took 3.5 seconds longer on average on Terra and 12 seconds longer on Sol in this run schedule.

## Runs

| Run | Model | Condition | Gold | Controls resolved / false alarms | Primary claim precision | Primary unsupported / refuted | Words | Seconds |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [r01](runs/r01/review.md) | gpt-6.1-terra | skill | 9/16 | 1 / 0 | 11/11 | 0 / 0 | 970 | 47 |
| [r02](runs/r02/review.md) | gpt-6.2-sol | plain | 12/16 | 1 / 0 | 18/18 | 0 / 0 | 1385 | 113 |
| [r03](runs/r03/review.md) | gpt-6.2-sol | skill | 15/16 | 2 / 0 | 23/23 | 0 / 0 | 1700 | 124 |
| [r04](runs/r04/review.md) | gpt-6.1-terra | plain | 9/16 | 0 / 0 | 11/11 | 0 / 0 | 697 | 40 |
| [r05](runs/r05/review.md) | gpt-6.1-terra | plain | 8/16 | 0 / 0 | 11/11 | 0 / 0 | 866 | 40 |
| [r06](runs/r06/review.md) | gpt-6.2-sol | skill | 14/16 | 1 / 0 | 21/21 | 0 / 0 | 1838 | 132 |
| [r07](runs/r07/review.md) | gpt-6.1-terra | skill | 8/16 | 0 / 0 | 10/10 | 0 / 0 | 898 | 40 |
| [r08](runs/r08/review.md) | gpt-6.2-sol | plain | 14/16 | 0 / 0 | 19/20 | 0 / 1 | 1459 | 119 |

Primary claim precision is one independent grader’s supported claims over all affirmative claims. The recall and control columns use the adjudicated labels. Unsupported, refuted, and additional claim details from both graders are in the JSON files.

## Method and evidence

- Three construction waves built the baseline, planted failures, and checked reachability and controls. [Construction history](design/waves.md) · [Frozen key](design/gold.md)
- Eight clean-context Codex sessions received identical fixture bytes and the same request. The skill arm also received the pinned checklist at PR #3 commit `b8b40c2`. [Plain request](variants/REQUEST.txt) · [Skill text](variants/SKILL.md) · [Checksums](design/frozen.sha256)
- Two independent graders scored reports identified by opaque aliases. A third resolved four disputed labels with the same report and rubric inputs. The grader package omitted model and condition labels. Style could still hint at a condition. [Grader 1](design/grades-1.json) · [Grader 2](design/grades-2.json) · [Adjudication](design/adjudication.json)
- No review reached the 2,200-word cap. Elapsed time runs from the first shell timestamp to the saved report. Concurrent tool and session scheduling can affect these timings.
- The comparison is descriptive. Both repeats use the same synthetic corpus. The reported defects share code and are not independent samples.

[Per-defect matrix](DEFECTS.md) · [CSV](defect-matrix.csv) · [Results JSON](results.json) · [Fixture](fixture/README.md)
