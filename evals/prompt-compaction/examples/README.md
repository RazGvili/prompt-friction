# Verified long versus compact prompts

These are detailed prompts written by a fresh authoring agent from production-style workflow contracts. Each example follows the same order. Write the long version, run the frozen cases, compact only after the long version passes, then replay the same cases. [Exact long and compact prompts](long-vs-short.md)

Both versions passed **28/28 on GPT-6.2 Sol**, with 24 distinct cases and four repeated stress cases. The savings column estimates tokens in the active system prompt and tool descriptions. Across the complete first request, the median saving was **152.5 tokens (1.77%)**. [Authored prompts, intermediate stages, and recorded traces](results.json)

The same pairs also ran on GPT-5.6 Luna and GPT-6.2 Astra at low and high effort. The replay found an exact-receipt regression that the Sol run had missed. [Model and effort results](model-matrix.md)

| Example | Hard behavior preserved | Whole authored bundle, words | Estimated instruction savings |
| --- | --- | ---: | ---: |
| [Enterprise report export](fixtures/export.json) | Keep permission checks, redaction, and snapshot-bound approval intact when a partner tool runs under another system prompt. | 722 → 641 | 6.8%–8.2% |
| [Tenant snapshot restore](fixtures/restore.json) | Respect expiry, stop on a changed preview, and look up the prior attempt before replaying. | 620 → 449 | 21.2% |
| [Canary rollout](fixtures/rollout.json) | At the exact error limit, revert once there are enough samples. Keep an unknown settlement unconfirmed. | 604 → 389 | 30.5% |
| [Warehouse transfer](fixtures/warehouse.json) | Match duplicate-SKU reservations by line ID, retry only confirmed unheld lines, and post only the confirmed hold IDs. | 663 → 533 | 15.7% |

## What earns a place in the corpus

- The author sees the business contract, deployment notes, and tool schemas. The compactor sees the verified long system and tool text, deployment notes, and the same schemas. Both work in fresh sessions. The case inputs and expected traces stay outside both sessions.
- The runner checks every attempted tool call, full arguments, order, simulator reply, and the single final receipt after the calls. It repeats one stress case in both versions. A failed long version stops before compaction. A failed compact version stays in the run record.
- A pair enters the long-versus-compact list when both versions pass every trial and the compact version reduces measured first-request input in the median without increasing it in any matched trial. A reference request with periods in the instruction fields estimates active instruction tokens for each tool setup. These are simulated workflow checks on the model recorded in each run.

## Run or add an example

Place a new JSON brief in `fixtures` with a business contract, separate case inputs and expected traces, and one named stress case. Use another fixture as the template. Leave the long and compact wording to the two authoring sessions.

```sh
python3 -B evals/prompt-compaction/examples/build.py --check
example_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/examples/build.py --workers 4 --out "$example_dir/results.json"
python3 -B evals/prompt-compaction/examples/build.py --render "$example_dir/results.json" > "$example_dir/long-vs-short.md"
```

The live run uses a signed-in Codex CLI. Use `--example` with a fixture name to run it by itself. Give `--render` the saved JSON runs for different fixtures to build a combined list. It verifies archived traces and fixture hashes as it renders the exact prompt pairs.
