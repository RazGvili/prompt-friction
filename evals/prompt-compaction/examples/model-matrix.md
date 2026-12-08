# Model and effort replay

The compact prompts passed **107 of 112** trials across the four settings. The long prompts passed **106 of 112**. Two misses on the compact prompt came from the same restore receipt. The original GPT-6.2 Sol low-effort run passed 28 of 28 in each arm. [Saved prompt pairs](long-vs-short.md) · [Original staged run](results.json)

| Model | Effort | Long | Compact | Only long passed | Only compact passed | Both failed | Median first-request input saved |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.6 Luna | Low | 25/28 | 26/28 | 1 | 2 | 1 | 152.5 tokens (2.45%) |
| GPT-5.6 Luna | High | 28/28 | 27/28 | 1 | 0 | 0 | 152.5 tokens (2.45%) |
| GPT-6.2 Astra | Low | 27/28 | 28/28 | 0 | 1 | 0 | 152.5 tokens (1.77%) |
| GPT-6.2 Astra | High | 26/28 | 26/28 | 0 | 0 | 2 | 152.5 tokens (1.77%) |

Each setting replayed the same 24 frozen cases and four stress repeats in fresh sessions. The system prompts and tool descriptions came from the saved run. The grader checked exact tool calls, arguments, order, simulator replies, and the terminal receipt. All 224 main sessions completed and yielded comparable first-request usage. The token figures describe raw input context. [Settings, results, and traces](model-matrix.json)

## What happened on the reruns

- **Changed restore preview.** The long prompt kept `RESTORE REVIEW REQUIRED` as its own sentence before the reason. The compact prompt joined the receipt and the reason with a colon. Luna appended the reason to the receipt on both initial runs and both fresh reruns, across low and high effort. Both prompts still withheld the restore call.
- **Restore dry run.** Astra at low effort returned `RESTORE PREVIEW UNAVAILABLE` with the long prompt even after receiving a `ready` result. The compact prompt returned `RESTORE DRY RUN READY`. This difference repeated in the fresh pair.
- **Warehouse transfer.** Astra at high effort omitted the required `revision_id` in a reservation call with both prompts in the watermark case. The omission repeated with both prompts. In the unknown-commit case, both initially omitted it. Only the compact prompt omitted it on the rerun.

Eight pairs with a miss received a fresh replay in reversed prompt order. Five retained their initial pass/fail pattern. [Original and repeated attempts](model-matrix.json)

## Receipt repair

I tested this single replacement in the compact restore prompt.

```diff
-If live preview_id differs from reviewed_preview_id, end with RESTORE REVIEW REQUIRED: changed plans need separate review and approval even for unchanged targets.
+If live preview_id differs from reviewed_preview_id, stop and return exactly "RESTORE REVIEW REQUIRED". A changed plan needs separate review and approval even for unchanged targets.
```

All four model and effort settings passed the changed-preview case with the repair. Each made the one expected inspection call and returned the exact receipt. The main table uses the saved prompt pair. The repair trials are recorded separately in the same archive. [Repair results](model-matrix.json)

## Reproduce

```sh
matrix_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/examples/matrix.py --workers 8 --out "$matrix_dir/results.json"
python3 -B evals/prompt-compaction/examples/matrix.py --summarize evals/prompt-compaction/examples/model-matrix.json
```

The runner reads the saved source prompts, checks the fixture hashes, and varies the model and effort. The offline summary regrades the recorded traces and keeps the follow-up trials separate.
